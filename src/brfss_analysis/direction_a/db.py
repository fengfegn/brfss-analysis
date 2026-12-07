"""MySQL 访问层：读取事实表、维表，写回结果表。

职责边界：
- 本模块只负责「数据库 <-> pandas DataFrame」的搬运和类型清洗；
- 不包含任何统计/加权/建模逻辑，那些在分析层；
- 读用 query_df，写用 write_*，写操作一律「先清空、再批量插入、最后提交」，
  保证结果表是全量覆盖而不是追加。
"""

from __future__ import annotations

# 延迟求值类型注解：注解在运行时不被解析，兼容性更好，也避免循环导入问题。
# 本项目里主要让 `tuple | None` 这种写法在旧版本 Python 下也能作为注解存在。

import pandas as pd
import pymysql

# 数据库连接参数从项目配置读取，不把 host/user/password 硬编码在本文件。
from brfss_analysis.direction_a.config import db_params

# 事实表 fact_obesity 需要读取的列清单。
# 用常量集中管理、显式列出列名，而不是 SELECT *：
#   1) 减少无关列的网络传输和内存占用；
#   2) 列结构变化时这里能一眼看到影响面；
#   3) 分析层依赖的列名有单一出处。
# 列大致分三类：
#   - 标识/分层列：state_code, urban_rural, income_level, edu_level, age_group,
#     age_group6, sex, race_code, stratum, psu
#   - 权重与结果：weight, bmi, bmi_cat, obese
#   - 行为/健康协变量：no_exercise, current_smoker, binge_drink, fruit_low,
#     veg_low, sleep_hours, gen_health, diabetes, mihd
FACT_COLUMNS = [
    "state_code", "urban_rural", "income_level", "edu_level", "age_group",
    "age_group6", "sex", "race_code", "weight", "stratum", "psu", "bmi",
    "bmi_cat", "obese", "no_exercise", "current_smoker", "binge_drink",
    "fruit_low", "veg_low", "sleep_hours", "gen_health", "diabetes", "mihd",
]


def connect():
    """新建一个 MySQL 连接。

    每次调用都新建连接，没有连接池。对本项目「读一次事实表、写几张结果表」
    的批处理场景足够；如果以后高频调用，可替换为 SQLAlchemy 引擎或连接池。
    """
    return pymysql.connect(**db_params())


def query_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    """执行查询并把结果转成 DataFrame。

    - params 走 pymysql 的参数化占位符（%s），避免 SQL 注入和手工拼接；
    - 用 try/finally 保证无论查询是否抛异常，连接都会被关闭；
    - 只读查询不需要 commit；
    - 注意 fetchall() 会把结果全部拉进内存，数据量再大要考虑分批读取。
    """
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
            # cursor.description 是 (name, type_code, ...) 的序列，第 0 位是列名。
            columns = [d[0] for d in cur.description]
    finally:
        # 放在 finally 里：即使 execute/fetchall 抛异常，连接也会释放。
        conn.close()
    return pd.DataFrame(rows, columns=columns)


def load_fact() -> pd.DataFrame:
    """读取事实表全部分析列，并做数值类型清洗。

    MySQL 驱动返回的 DECIMAL 可能是 Decimal 对象、NULL 是 None，
    直接进 pandas 后列 dtype 可能是 object；这里统一转成数值，
    转不了的（脏数据/空值）用 errors="coerce" 变成 NaN，而不是抛异常中断。
    """
    cols = ", ".join(FACT_COLUMNS)
    df = query_df(f"SELECT {cols} FROM fact_obesity")

    # 把标识列、分类列、行为/健康列统一转数值。
    # 这些列在库里可能是 DECIMAL/字符串，分析层期望的是可参与计算的数值。
    for col in df.columns:
        if col in ("psu", "stratum", "state_code", "age_group", "age_group6",
                   "sex", "race_code", "income_level", "edu_level", "urban_rural",
                   "bmi_cat", "obese", "no_exercise", "current_smoker",
                   "binge_drink", "fruit_low", "veg_low", "sleep_hours",
                   "gen_health", "diabetes", "mihd"):
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # weight 和 bmi 是加权计算的核心数值列，上面循环里其实已覆盖，
    # 这里再显式转换一次，强调它们必须为数值；重复但无害。
    df["weight"] = pd.to_numeric(df["weight"], errors="coerce")
    df["bmi"] = pd.to_numeric(df["bmi"], errors="coerce")
    return df


def load_dims() -> dict[str, pd.DataFrame]:
    """一次读出五张维表，返回 {维表名: DataFrame}。

    分析层用 dims["state"] 这类方式取标签做合并，
    避免在事实表里重复存中文名/英文名，保持事实表精简。
    """
    return {
        # 州维表：FIPS、缩写、中英文名、区域、是否属地
        "state": query_df(
            "SELECT state_code, state_abbr, state_name_cn, state_name_en, region, "
            "is_territory FROM dim_state"
        ),
        # 收入档位维表：level + 中英文标签 + 排序号
        "income": query_df(
            "SELECT income_level, label_cn, label_en, sort_order FROM dim_income"
        ),
        # 教育档位维表
        "edu": query_df("SELECT edu_level, label_cn, label_en FROM dim_edu"),
        # 种族维表
        "race": query_df("SELECT race_code, label_cn, label_en FROM dim_race"),
        # 年龄组维表
        "age": query_df("SELECT age_group, label_cn, label_en FROM dim_age"),
    }


def write_state_rates(df: pd.DataFrame) -> int:
    """覆盖写入 result_state_rate，返回写入行数。

    「覆盖」的实现：同一事务里先 DELETE 全表、再 executemany 批量插入、最后 commit。
    - 如果插入中途抛异常，不会 commit；finally 关闭连接时未提交事务回滚，
      旧数据保持不变（要求表引擎是 InnoDB，支持事务）。
    - itertuples() 比 iterrows() 快，适合批量写。
    - _f() 把 NaN/None 转成 SQL NULL，避免把 nan 写进库。
    """
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM result_state_rate")
            cur.executemany(
                "INSERT INTO result_state_rate (state_code, n, rate, ci_lo, ci_hi) "
                "VALUES (%s, %s, %s, %s, %s)",
                [
                    # n 是样本量，转 int；rate/ci 用 _f 处理空值后写库
                    (int(r.state_code), int(r.n), _f(r.rate), _f(r.ci_lo), _f(r.ci_hi))
                    for r in df.itertuples()
                ],
            )
        # 只有全部插入成功才提交，保证结果表要么全量更新、要么保持旧值。
        conn.commit()
    finally:
        conn.close()
    return len(df)


def write_gradients(df: pd.DataFrame) -> int:
    """覆盖写入 result_gradient，返回写入行数。

    与 write_state_rates 同构，区别是这张表用 dimension 字段区分
    是收入梯度、教育梯度还是城乡对比，所以一行多一个 dimension 列。
    """
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM result_gradient")
            cur.executemany(
                "INSERT INTO result_gradient (dimension, level, n, rate, ci_lo, ci_hi) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    (r.dimension, int(r.level), int(r.n), _f(r.rate), _f(r.ci_lo), _f(r.ci_hi))
                    for r in df.itertuples()
                ],
            )
        conn.commit()
    finally:
        conn.close()
    return len(df)


def _f(value):
    """写库前的空值归一化：NaN / None -> SQL NULL，其余转 float。

    pandas 的 NaN 不是 None，pymysql 不会自动把它当 NULL；
    统一在这里转成 None，让数据库写入真正的 NULL，
    避免出现字符串 'nan' 或异常数值。
    """
    if value is None or pd.isna(value):
        return None
    return float(value)
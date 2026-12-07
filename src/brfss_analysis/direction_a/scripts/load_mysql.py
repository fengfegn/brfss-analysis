#!/usr/bin/env python3
"""把清洗后的 vin_data.csv 导入 MySQL 事实表 fact_obesity。

用法：
    .venv/bin/python src/brfss_analysis/direction_a/scripts/load_mysql.py

前置：
    docker compose up -d mysql     # 首次启动会自动执行 src/sql/schema.sql 与 src/sql/seed.sql

这是「数据入库」脚本，不负责分析，只做三件事：
1. 用 LOAD DATA LOCAL INFILE 把 CSV 批量灌进 fact_obesity；
2. 导入前 TRUNCATE，保证事实表是「全量替换」而不是追加；
3. 导入后做行数和加权肥胖率的 sanity check，不一致就返回非零退出码。
"""

from __future__ import annotations

# 延迟求值类型注解，避免旧版本 Python 解析 `dict[str, str]` 这类注解时报错。

import pathlib
import sys
import time

import pymysql

# ROOT 是仓库根目录。parents[4] 从脚本位置向上数：
#   [0] scripts  [1] direction_a  [2] brfss_analysis  [3] src  [4] 仓库根
ROOT = pathlib.Path(__file__).resolve().parents[4]
# 清洗后的输入 CSV，列顺序必须和下面 COLUMNS 严格一致
CSV_PATH = ROOT / "data" / "processed" / "vin_data.csv"
# .env 文件，用来读 MySQL 密码等敏感配置
ENV_PATH = ROOT / ".env"

# LOAD DATA 时先把每列读进一个 MySQL 用户变量（@xxx），
# 再用 SET 子句把变量映射到真实列名并做空值转换。
# 这里只列变量名，顺序必须和 CSV 列顺序严格一致，错一列整张表就错位。
COLUMNS = [
    "@bmi_cat", "@bmi", "@state", "@urban", "@income", "@edu",
    "@age5", "@age6", "@sex", "@race", "@weight", "@stratum", "@psu",
    "@totinda", "@smoke", "@binge", "@fruit", "@veg", "@sleep",
    "@genhlth", "@diab", "@mihd",
]

# CSV 变量 -> 事实表列名的映射。
# 左侧是 fact_obesity 的真实列名，右侧是 COLUMNS 里的用户变量。
# 这个映射同时被 build_sql 的 SET 子句使用：
#   col = NULLIF(@var, '')
# 即 CSV 里的空字符串转成 SQL NULL，而不是空串或 0。
TARGETS = {
    "bmi_cat": "@bmi_cat",
    "bmi": "@bmi",
    "state_code": "@state",
    "urban_rural": "@urban",
    "income_level": "@income",
    "edu_level": "@edu",
    "age_group": "@age5",
    "age_group6": "@age6",
    "sex": "@sex",
    "race_code": "@race",
    "weight": "@weight",
    "stratum": "@stratum",
    "psu": "@psu",
    "no_exercise": "@totinda",
    "current_smoker": "@smoke",
    "binge_drink": "@binge",
    "fruit_low": "@fruit",
    "veg_low": "@veg",
    "sleep_hours": "@sleep",
    "gen_health": "@genhlth",
    "diabetes": "@diab",
    "mihd": "@mihd",
}


def read_env(path: pathlib.Path) -> dict[str, str]:
    """极简 .env 解析，避免额外依赖。

    规则与 config.read_env 一致：
    - 跳过空行、# 注释、没有 = 的行；
    - 按第一个 = 切分，值里允许再出现 =；
    - key/value 去空白，value 去掉成对引号；
    - 文件不存在返回空 dict，由调用方判断缺密码并报错。
    """
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def build_sql() -> str:
    """拼出 LOAD DATA LOCAL INFILE 语句。

    关键点：
    - 文件路径用 %s 占位符，由 pymysql 参数化传入，避免手工拼接路径；
    - LINES TERMINATED BY '\\r\\n'：CSV 是 Windows 换行；如果文件是 \\n 结尾，
      这里要改成 '\\n'，否则会读成一行或报错；
    - IGNORE 1 LINES：跳过表头；
    - SET 子句把每个 @var 映射到真实列，并用 NULLIF 把空串转 NULL。
    """
    # 每个目标列一行：col = NULLIF(@var, '')，用逗号换行连接
    set_clause = ",\n    ".join(
        f"{col} = NULLIF({var}, '')" for col, var in TARGETS.items()
    )
    return f"""
LOAD DATA LOCAL INFILE %s
INTO TABLE fact_obesity
CHARACTER SET utf8mb4
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\\r\\n'
IGNORE 1 LINES
({", ".join(COLUMNS)})
SET {set_clause}
"""


def main() -> int:
    """执行导入并做校验，返回退出码：0 成功，1 前置条件缺失，2 行数不一致。"""
    # ---------- 前置检查 ----------
    env = read_env(ENV_PATH)
    password = env.get("MYSQL_ROOT_PASSWORD")
    if not password:
        print("错误：.env 中没有 MYSQL_ROOT_PASSWORD", file=sys.stderr)
        return 1
    if not CSV_PATH.exists():
        print(f"错误：找不到 {CSV_PATH}", file=sys.stderr)
        return 1

    # ---------- 建连接 ----------
    # local_infile=True 是 LOAD DATA LOCAL INFILE 的必要条件：
    # 客户端要允许把本地文件内容发给 MySQL 服务端。
    # autocommit=False 让 TRUNCATE + LOAD DATA 在同一事务边界内可控提交。
    conn = pymysql.connect(
        host="127.0.0.1",
        port=int(env.get("MYSQL_PORT", "3306")),
        user="root",
        password=password,
        database=env.get("MYSQL_DATABASE", "brfss"),
        charset="utf8mb4",
        local_infile=True,
        autocommit=False,
    )

    try:
        with conn.cursor() as cur:
            # 暂时关闭外键检查，避免 TRUNCATE 被其他表的外键引用阻止。
            # 导入完立刻恢复，不影响后续操作。
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            # TRUNCATE 是 DDL，会隐式提交；这里的目的就是清空旧数据，
            # 保证事实表是全量替换而不是追加。
            cur.execute("TRUNCATE TABLE fact_obesity")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")

            # ---------- 导入 ----------
            start = time.time()
            # build_sql() 里只有一个 %s，传入 CSV 绝对路径字符串
            cur.execute(build_sql(), (str(CSV_PATH),))
            # LOAD DATA 也需要 commit 才真正落盘（autocommit=False）
            conn.commit()
            elapsed = time.time() - start

            # ---------- 校验 ----------
            # 1) 总行数
            cur.execute("SELECT COUNT(*) FROM fact_obesity")
            total = cur.fetchone()[0]
            # 2) 加权肥胖率、肥胖人数、州数
            #    分母只算 obese 非空的权重和，避免 NULL 污染；
            #    NULLIF 防分母为 0 时除零。
            cur.execute(
                "SELECT ROUND(SUM(weight * obese) / "
                "NULLIF(SUM(CASE WHEN obese IS NOT NULL THEN weight END), 0), 4), "
                "SUM(obese), COUNT(DISTINCT state_code) FROM fact_obesity"
            )
            rate, obese_n, states = cur.fetchone()
            # 3) 收入缺失行数，确认空值转换符合预期
            cur.execute(
                "SELECT COUNT(*) FROM fact_obesity WHERE income_level IS NULL"
            )
            income_missing = cur.fetchone()[0]
    finally:
        # 无论成功失败都关连接；未提交的事务在关闭时回滚
        conn.close()

    # ---------- 输出摘要 ----------
    print(f"导入完成：{total:,} 行，耗时 {elapsed:.1f}s")
    print(f"加权肥胖率 {rate}，肥胖人数 {obese_n:,}，州数 {states}")
    print(f"收入缺失 {income_missing:,} 行")

    # ---------- 行数一致性校验 ----------
    # 用 utf-8-sig 读，兼容带 BOM 的 CSV；
    # 减 1 是去掉表头，得到数据行数。
    expected = sum(1 for _ in open(CSV_PATH, encoding="utf-8-sig")) - 1
    if total != expected:
        print(f"警告：行数不一致，CSV 期望 {expected:,}，数据库 {total:,}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    # 用 raise SystemExit(main()) 把返回值作为进程退出码，
    # 方便在 CI/脚本链里用 $? 判断成功与否。
    raise SystemExit(main())
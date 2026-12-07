"""项目路径与数据库配置。

这个模块是项目的「配置中心」，只做两件事：
1. 计算并创建项目里常用的绝对路径（数据目录、结果目录、可视化目录、SQL 目录、.env）；
2. 读取 .env 并把数据库连接参数整理成 dict，供访问层（如 db.py）直接使用。

设计取舍：
- 路径全部基于 ROOT 推导，不写死绝对路径，换机器/换目录也能跑；
- .env 自己解析，不引入 python-dotenv，减少依赖；
- 目录在 import 时就 mkdir，保证后续写文件不会因为目录不存在而失败。
"""

from __future__ import annotations

# 延迟求值类型注解：让 dict[str, str] / dict[str, object] 这类注解
# 在旧版本 Python 下也能作为注解存在，且不产生运行时开销。

import pathlib

# ROOT 指向仓库根目录。
# __file__ 是当前文件路径，.resolve() 转成绝对路径并解析符号链接；
# parents[3] 表示向上 4 层：
#   parents[0] = config 所在目录（direction_a）
#   parents[1] = brfss_analysis
#   parents[2] = src
#   parents[3] = 仓库根目录
ROOT = pathlib.Path(__file__).resolve().parents[3]

# 数据目录：放原始数据和清洗后的 CSV
DATA_DIR = ROOT / "data"
# 已经处理好的方向 A 输入数据（清洗后的 CSV），分析代码从这里读
PROCESSED_CSV = DATA_DIR / "processed" / "vin_data.csv"
PARQUET_PATH = DATA_DIR / "processed" / "vin_data.parquet"

# 分析结果输出目录：表格、图、可视化交付数据都落在 reports 下
RESULTS_DIR = ROOT / "reports" / "direction_a"
# 可视化同学要用的数据包（state_rate.csv、kpi.json 等）放在 viz 子目录
VIZ_DIR = RESULTS_DIR / "viz"
# SQL 脚本目录：建表、导入、校验 SQL 放这里
SQL_DIR = ROOT / "src" / "sql"
# .env 文件路径：放数据库密码等敏感配置，不进版本库
ENV_FILE = ROOT / ".env"

# 在 import 阶段就创建结果目录，做到「幂等」：
# parents=True 表示父目录不存在也一起建；exist_ok=True 表示已存在不报错。
# 这样后续分析代码直接写文件即可，不用每次都判断目录是否存在。
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
VIZ_DIR.mkdir(parents=True, exist_ok=True)


def read_env() -> dict[str, str]:
    """读取 .env，避免引入额外依赖。

    解析规则很朴素，够用即可：
    - 跳过空行和 # 开头的注释行；
    - 只处理含 = 的行，按第一个 = 切分，值里允许再出现 =；
    - key/value 去首尾空白，value 再去掉成对的单双引号；
    - .env 不存在时返回空 dict，而不是抛异常，方便在 CI 里跑没有 .env 的场景。

    这是「最小可用」的 .env 解析器，不支持 export 前缀、多行值、变量插值等
    高级语法；如果以后需要，再换 python-dotenv。
    """
    env: dict[str, str] = {}
    # 文件不存在时静默返回空配置，调用方用默认值兜底。
    if not ENV_FILE.exists():
        return env

    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        # 跳过空行、注释行、以及没有 = 的无效行
        if not line or line.startswith("#") or "=" not in line:
            continue
        # 只按第一个 = 切分，保证值里带 = 时不被截断
        key, value = line.split("=", 1)
        # 去掉 key 的空白；value 再去掉可能包裹的引号（支持 "x" 和 'x'）
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def db_params() -> dict[str, object]:
    """整理 pymysql.connect() 需要的连接参数。

    约定：
    - 主机、用户、字符集固定，减少配置面；
    - 端口、密码、库名允许通过 .env 覆盖，没配就用默认值；
    - local_infile=True 允许 LOAD DATA LOCAL INFILE，导入 CSV 时需要。
    """
    env = read_env()
    return {
        "host": "127.0.0.1",
        # 端口从 .env 读，读不到用 MySQL 默认 3306；int() 失败会抛异常，
        # 这是有意为之：端口配置错误应该尽早暴露，而不是静默回退。
        "port": int(env.get("MYSQL_PORT", "3306")),
        "user": "root",
        # 密码优先取 .env；没有 .env 时为空字符串，交给 MySQL 认证报错。
        "password": env.get("MYSQL_ROOT_PASSWORD", ""),
        # 库名默认 brfss，允许 .env 覆盖
        "database": env.get("MYSQL_DATABASE", "brfss"),
        # utf8mb4 支持完整 Unicode（含 emoji、部分生僻字），避免中文乱码
        "charset": "utf8mb4",
        # 允许客户端本地文件导入，配合 LOAD DATA LOCAL INFILE 使用
        "local_infile": True,
    }
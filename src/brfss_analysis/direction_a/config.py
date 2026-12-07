"""项目路径与数据库配置。"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data"
PROCESSED_CSV = DATA_DIR / "processed" / "vin_data.csv"
RESULTS_DIR = ROOT / "reports" / "results" / "direction_a"
VIZ_DIR = RESULTS_DIR / "viz"
SQL_DIR = ROOT / "src" / "sql"
ENV_FILE = ROOT / ".env"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
VIZ_DIR.mkdir(parents=True, exist_ok=True)


def read_env() -> dict[str, str]:
    """读取 .env，避免引入额外依赖。"""
    env: dict[str, str] = {}
    if not ENV_FILE.exists():
        return env
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def db_params() -> dict[str, object]:
    env = read_env()
    return {
        "host": "127.0.0.1",
        "port": int(env.get("MYSQL_PORT", "3306")),
        "user": "root",
        "password": env.get("MYSQL_ROOT_PASSWORD", ""),
        "database": env.get("MYSQL_DATABASE", "brfss"),
        "charset": "utf8mb4",
        "local_infile": True,
    }

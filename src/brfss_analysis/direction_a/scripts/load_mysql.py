#!/usr/bin/env python3
"""把清洗后的 vin_data.csv 导入 MySQL 事实表 fact_obesity。

用法：
    PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.load_mysql

前置：
    docker compose up -d --wait     # 首次启动会自动执行 src/sql/schema.sql 与 src/sql/seed.sql
"""

from __future__ import annotations

import pathlib
import sys
import time

import pymysql

ROOT = pathlib.Path(__file__).resolve().parents[4]
CSV_PATH = ROOT / "data" / "processed" / "vin_data.csv"
ENV_PATH = ROOT / ".env"

# 与 vin_data.csv 列顺序严格一致
COLUMNS = [
    "@bmi_cat", "@bmi", "@state", "@urban", "@income", "@edu",
    "@age5", "@age6", "@sex", "@race", "@weight", "@stratum", "@psu",
    "@totinda", "@smoke", "@binge", "@fruit", "@veg", "@sleep",
    "@genhlth", "@diab", "@mihd",
]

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
    """极简 .env 解析，避免额外依赖。"""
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
    env = read_env(ENV_PATH)
    password = env.get("MYSQL_ROOT_PASSWORD")
    if not password:
        print("错误：.env 中没有 MYSQL_ROOT_PASSWORD", file=sys.stderr)
        return 1
    if not CSV_PATH.exists():
        print(f"错误：找不到 {CSV_PATH}", file=sys.stderr)
        return 1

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
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            cur.execute("TRUNCATE TABLE fact_obesity")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")

            start = time.time()
            cur.execute(build_sql(), (str(CSV_PATH),))
            conn.commit()
            elapsed = time.time() - start

            cur.execute("SELECT COUNT(*) FROM fact_obesity")
            total = cur.fetchone()[0]
            cur.execute(
                "SELECT ROUND(SUM(weight * obese) / "
                "NULLIF(SUM(CASE WHEN obese IS NOT NULL THEN weight END), 0), 4), "
                "SUM(obese), COUNT(DISTINCT state_code) FROM fact_obesity"
            )
            rate, obese_n, states = cur.fetchone()
            cur.execute(
                "SELECT COUNT(*) FROM fact_obesity WHERE income_level IS NULL"
            )
            income_missing = cur.fetchone()[0]
    finally:
        conn.close()

    print(f"导入完成：{total:,} 行，耗时 {elapsed:.1f}s")
    print(f"加权肥胖率 {rate}，肥胖人数 {obese_n:,}，州数 {states}")
    print(f"收入缺失 {income_missing:,} 行")

    expected = sum(1 for _ in open(CSV_PATH, encoding="utf-8-sig")) - 1
    if total != expected:
        print(f"警告：行数不一致，CSV 期望 {expected:,}，数据库 {total:,}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

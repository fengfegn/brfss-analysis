"""MySQL 访问层：读取事实表、维表，写回结果表。"""

from __future__ import annotations

import pandas as pd
import pymysql

from brfss_analysis.direction_a.config import db_params

FACT_COLUMNS = [
    "state_code", "urban_rural", "income_level", "edu_level", "age_group",
    "age_group6", "sex", "race_code", "weight", "stratum", "psu", "bmi",
    "bmi_cat", "obese", "no_exercise", "current_smoker", "binge_drink",
    "fruit_low", "veg_low", "sleep_hours", "gen_health", "diabetes", "mihd",
]


def connect():
    return pymysql.connect(**db_params())


def query_df(sql: str, params: tuple | None = None) -> pd.DataFrame:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description]
    finally:
        conn.close()
    return pd.DataFrame(rows, columns=columns)


def load_fact() -> pd.DataFrame:
    """读取事实表全部分析列。"""
    cols = ", ".join(FACT_COLUMNS)
    df = query_df(f"SELECT {cols} FROM fact_obesity")
    for col in df.columns:
        if col in ("psu", "stratum", "state_code", "age_group", "age_group6",
                   "sex", "race_code", "income_level", "edu_level", "urban_rural",
                   "bmi_cat", "obese", "no_exercise", "current_smoker",
                   "binge_drink", "fruit_low", "veg_low", "sleep_hours",
                   "gen_health", "diabetes", "mihd"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["weight"] = pd.to_numeric(df["weight"], errors="coerce")
    df["bmi"] = pd.to_numeric(df["bmi"], errors="coerce")
    return df


def load_dims() -> dict[str, pd.DataFrame]:
    return {
        "state": query_df(
            "SELECT state_code, state_abbr, state_name_cn, state_name_en, region, "
            "is_territory FROM dim_state"
        ),
        "income": query_df(
            "SELECT income_level, label_cn, label_en, sort_order FROM dim_income"
        ),
        "edu": query_df("SELECT edu_level, label_cn, label_en FROM dim_edu"),
        "race": query_df("SELECT race_code, label_cn, label_en FROM dim_race"),
        "age": query_df("SELECT age_group, label_cn, label_en FROM dim_age"),
    }


def write_state_rates(df: pd.DataFrame) -> int:
    """覆盖写入 result_state_rate。"""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM result_state_rate")
            cur.executemany(
                "INSERT INTO result_state_rate (state_code, n, rate, ci_lo, ci_hi) "
                "VALUES (%s, %s, %s, %s, %s)",
                [
                    (int(r.state_code), int(r.n), _f(r.rate), _f(r.ci_lo), _f(r.ci_hi))
                    for r in df.itertuples()
                ],
            )
        conn.commit()
    finally:
        conn.close()
    return len(df)


def write_gradients(df: pd.DataFrame) -> int:
    """覆盖写入 result_gradient。"""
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
    """NaN / None 统一为 NULL。"""
    if value is None or pd.isna(value):
        return None
    return float(value)

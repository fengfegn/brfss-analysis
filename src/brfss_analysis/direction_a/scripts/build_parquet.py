#!/usr/bin/env python3
"""把清洗后的 CSV 转成 Parquet，并做一次读写校验与性能对比。

运行：
    PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.build_parquet

产物：
    data/processed/vin_data.parquet
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from brfss_analysis.direction_a.config import PARQUET_PATH, PROCESSED_CSV
from brfss_analysis.direction_a.fields import CSV_TO_FACT, FACT_COLUMNS


def human_mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def main() -> None:
    if not PROCESSED_CSV.exists():
        raise SystemExit(f"找不到 {PROCESSED_CSV}")

    print("[1/4] 读取 CSV ...")
    t0 = time.perf_counter()
    df = pd.read_csv(PROCESSED_CSV, encoding="utf-8-sig", low_memory=False)
    df = df.rename(columns=CSV_TO_FACT)
    # 与数据库生成列保持一致：bmi_cat = 4 为肥胖，缺失保持缺失
    df["obese"] = np.where(df["bmi_cat"] == 4, 1.0,
                           np.where(df["bmi_cat"].isna(), np.nan, 0.0))
    df = df[FACT_COLUMNS]
    t_csv = time.perf_counter() - t0
    print(f"      {len(df):,} 行 × {len(df.columns)} 列，耗时 {t_csv:.2f}s")

    print("[2/4] 写出 Parquet ...")
    t0 = time.perf_counter()
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, PARQUET_PATH, compression="snappy")
    t_write = time.perf_counter() - t0
    print(f"      耗时 {t_write:.2f}s")

    print("[3/4] 回读校验 ...")
    t0 = time.perf_counter()
    back = pd.read_parquet(PARQUET_PATH)
    t_pq = time.perf_counter() - t0

    assert len(back) == len(df), "行数不一致"
    assert list(back.columns) == list(df.columns), "列不一致"
    assert abs(back["weight"].sum() - df["weight"].sum()) < 1e-6, "权重和不一致"
    for col in df.columns:
        if df[col].isna().sum() != back[col].isna().sum():
            raise AssertionError(f"{col} 缺失数不一致")
    print(f"      行数、列顺序、权重和、各列缺失数均一致；回读耗时 {t_pq:.2f}s")

    print("[4/4] 体积与速度对比")
    csv_size = PROCESSED_CSV.stat().st_size
    pq_size = PARQUET_PATH.stat().st_size
    print(f"      CSV     {human_mb(csv_size):>9}  读取 {t_csv:.2f}s")
    print(f"      Parquet {human_mb(pq_size):>9}  读取 {t_pq:.2f}s")
    print(f"      体积压缩 {csv_size / pq_size:.1f}×，读取加速 {t_csv / t_pq:.1f}×")


if __name__ == "__main__":
    main()

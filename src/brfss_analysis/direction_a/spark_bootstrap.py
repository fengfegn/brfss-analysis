#!/usr/bin/env python3
"""用 Spark 并行计算州级加权肥胖率的 PSU 集群自助法置信区间。

思路：
1. Spark 读取 Parquet，按 州 × PSU × 分层 聚合出加权和（约 2 万行）；
2. 把这份很小的 PSU 表收集到 driver；
3. 把 500 次重抽样拆成 16 个分片，交给 Spark 的 16 个 task 并行计算；
4. driver 汇总各分片结果，取 2.5% / 97.5% 分位数。

运行：
    JAVA_HOME=$PWD/.jdk/jdk-17.0.21.1+2 \
    PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.spark_bootstrap --reps 2000
"""

from __future__ import annotations

import argparse
import os
import time

import numpy as np
import pandas as pd

from brfss_analysis.direction_a.config import PARQUET_PATH, RESULTS_DIR


def build_psu_table(spark):
    """Spark 端聚合到 PSU 级别（数据量从 32 万行降到约 2 万行）。"""
    from pyspark.sql import functions as F

    df = (
        spark.read.parquet(str(PARQUET_PATH))
        .select("state_code", "psu", "stratum", "weight", "obese")
        .dropna()
    )
    agg = (
        df.groupBy("state_code", "psu", "stratum")
        .agg(
            F.sum("weight").alias("w"),
            F.sum(F.col("weight") * F.col("obese")).alias("s"),
        )
    )
    return agg.collect()


def make_runner(psu_stratum, members, state_idx, w, s, n_states, chunk, seed0):
    """返回一个可被 Spark 序列化的函数：输入分片编号，输出若干次重抽的州级率。"""

    def run(chunk_id: int):
        rng = np.random.default_rng(seed0 + chunk_id)
        out = np.empty((chunk, n_states), dtype=float)
        n_psu = len(psu_stratum)
        for r in range(chunk):
            mult = np.zeros(n_psu, dtype=float)
            for idx in members:
                k = idx.size
                mult[idx] = np.bincount(rng.integers(0, k, size=k), minlength=k)
            num = np.bincount(state_idx, weights=mult * s, minlength=n_states)
            den = np.bincount(state_idx, weights=mult * w, minlength=n_states)
            with np.errstate(invalid="ignore", divide="ignore"):
                out[r] = np.where(den > 0, num / den, np.nan)
        return out

    return run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=2000)
    parser.add_argument("--slices", type=int, default=16)
    parser.add_argument("--serial", action="store_true", help="同时跑一次串行基线做对比")
    args = parser.parse_args()

    from pyspark.sql import SparkSession

    t0 = time.perf_counter()
    spark = (
        SparkSession.builder.master(f"local[{args.slices}]")
        .appName("brfss-bootstrap")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", str(args.slices))
        .config("spark.driver.memory", "4g")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")

    rows = build_psu_table(spark)
    print(f"PSU 聚合完成：{len(rows):,} 行，耗时 {time.perf_counter() - t0:.1f}s")

    states = sorted({int(r["state_code"]) for r in rows})
    state_pos = {s: i for i, s in enumerate(states)}
    n_states = len(states)

    # 每个 PSU 一行；PSU 在数据中唯一
    psu_stratum = np.array([r["stratum"] for r in rows], dtype=np.int32)
    state_idx = np.array([state_pos[int(r["state_code"])] for r in rows], dtype=np.int32)
    w = np.array([float(r["w"]) for r in rows], dtype=float)
    s = np.array([float(r["s"]) for r in rows], dtype=float)

    strata = np.unique(psu_stratum)
    members = [np.flatnonzero(psu_stratum == st) for st in strata]

    chunk = int(np.ceil(args.reps / args.slices))
    runner = make_runner(psu_stratum, members, state_idx, w, s, n_states, chunk, 42)

    t1 = time.perf_counter()
    parts = spark.sparkContext.parallelize(range(args.slices), args.slices).map(runner).collect()
    rates = np.concatenate(parts, axis=0)[: args.reps]
    spark_time = time.perf_counter() - t1
    total_time = time.perf_counter() - t0
    print(f"Spark 并行 {args.reps} 次重抽：计算 {spark_time:.1f}s，含启动 {total_time:.1f}s")

    point_num = np.bincount(state_idx, weights=s, minlength=n_states)
    point_den = np.bincount(state_idx, weights=w, minlength=n_states)
    point = point_num / point_den
    lo, hi = np.nanpercentile(rates, [2.5, 97.5], axis=0)

    out = pd.DataFrame(
        {"state_code": states, "rate": point, "ci_lo": lo, "ci_hi": hi,
         "reps": args.reps}
    )
    path = RESULTS_DIR / "spark_state_ci.csv"
    out.to_csv(path, index=False)
    print(f"结果写入 {path}")

    # 与串行结果对照
    serial = RESULTS_DIR / "state_rate.csv"
    if serial.exists():
        base = pd.read_csv(serial)[["state_code", "rate"]]
        merged = base.merge(out[["state_code", "rate"]], on="state_code", suffixes=("_serial", "_spark"))
        diff = (merged.rate_serial - merged.rate_spark).abs().max()
        print(f"与串行点估计最大差异：{diff:.2e}")

    if args.serial:
        from brfss_analysis.direction_a.survey import SurveyDesign

        t2 = time.perf_counter()
        df = pd.read_parquet(PARQUET_PATH).dropna(subset=["obese", "weight", "psu", "stratum"])
        design = SurveyDesign(df.reset_index(drop=True))
        design.draw(args.reps, seed=42)
        print(f"串行基线 {args.reps} 次重抽：{time.perf_counter() - t2:.1f}s")

    spark.stop()


if __name__ == "__main__":
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    main()

"""阶段 B：加权估计、集中指数、加权 logistic 与聚类。

运行：
    PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.run_b
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from brfss_analysis.direction_a import db
from brfss_analysis.direction_a.models import cluster_profiles, fit_logit
from brfss_analysis.direction_a.survey import SurveyDesign, weighted_rate
from brfss_analysis.config import RESULTS_DIR

REPS = 500
SEED = 42

URBAN_LABELS = {1: "城市", 2: "农村"}


def _gradient(
    design: SurveyDesign,
    df: pd.DataFrame,
    column: str,
    levels: list,
    labels: list[str],
    counts_matrix: np.ndarray,
) -> pd.DataFrame:
    codes = pd.Categorical(df[column], categories=levels).codes
    table = design.ratio_table(
        labels, codes, df["weight"].to_numpy(), df["obese"].to_numpy(),
        counts_matrix, len(levels),
    )
    table["level"] = levels
    return table[["level", "label", "n", "rate", "ci_lo", "ci_hi"]]


def main() -> None:
    t0 = time.time()
    print("[1/8] 读取数据 ...")
    fact = db.load_fact()
    dims = db.load_dims()

    df = fact.dropna(subset=["obese", "weight", "psu", "stratum"]).reset_index(drop=True)
    df["obese"] = df["obese"].astype(float)
    print(f"      分析样本 {len(df):,} 行，加权肥胖率 {weighted_rate(df['obese'], df['weight']):.4f}")

    print("[2/8] 构建抽样设计并生成自助样本 ...")
    design = SurveyDesign(df)
    counts = design.draw(REPS, seed=SEED)
    print(f"      {design.n_psu:,} 个 PSU，{design.n_strata:,} 层，{REPS} 次重抽")

    # --- 总体 ---
    overall = design.ratio_table(
        ["总体"], np.zeros(len(df), dtype=int), df["weight"].to_numpy(),
        df["obese"].to_numpy(), counts, 1,
    )
    overall.to_csv(RESULTS_DIR / "overall_rate.csv", index=False)
    print(f"      总体加权率 {overall.loc[0,'rate']:.4f} "
          f"[{overall.loc[0,'ci_lo']:.4f}, {overall.loc[0,'ci_hi']:.4f}]")

    # --- 州级 ---
    print("[3/8] 州级加权率 ...")
    state_levels = sorted(df["state_code"].dropna().unique().tolist())
    state_labels = [str(int(s)) for s in state_levels]
    state = design.ratio_table(
        state_labels, pd.Categorical(df["state_code"], categories=state_levels).codes,
        df["weight"].to_numpy(), df["obese"].to_numpy(), counts, len(state_levels),
    )
    state["state_code"] = state_levels
    state = state.merge(dims["state"], on="state_code", how="left")
    state = state[["state_code", "state_abbr", "state_name_cn", "state_name_en",
                   "region", "n", "rate", "ci_lo", "ci_hi"]].sort_values(
        "rate", ascending=False)
    state.to_csv(RESULTS_DIR / "state_rate.csv", index=False)
    print(f"      州数 {len(state)}，最高 {state.iloc[0].state_abbr} "
          f"{state.iloc[0].rate:.3f}，最低 {state.iloc[-1].state_abbr} {state.iloc[-1].rate:.3f}")

    # --- 梯度 ---
    print("[4/8] 阶层与群体梯度 ...")
    income_levels = sorted(dims["income"]["income_level"].tolist())
    edu_levels = sorted(dims["edu"]["edu_level"].tolist())
    race_levels = sorted(dims["race"]["race_code"].tolist())
    age_levels = sorted(dims["age"]["age_group"].tolist())

    frames = []
    for dimension, column, levels, label_map in [
        ("income", "income_level", income_levels,
         dict(zip(dims["income"]["income_level"], dims["income"]["label_cn"]))),
        ("edu", "edu_level", edu_levels,
         dict(zip(dims["edu"]["edu_level"], dims["edu"]["label_cn"]))),
        ("race", "race_code", race_levels,
         dict(zip(dims["race"]["race_code"], dims["race"]["label_cn"]))),
        ("age", "age_group", age_levels,
         dict(zip(dims["age"]["age_group"], dims["age"]["label_cn"]))),
        ("urban", "urban_rural", [1, 2], URBAN_LABELS),
    ]:
        table = _gradient(design, df, column, levels,
                          [label_map[lv] for lv in levels], counts)
        table.insert(0, "dimension", dimension)
        frames.append(table)
    gradients = pd.concat(frames, ignore_index=True)
    gradients.to_csv(RESULTS_DIR / "gradients.csv", index=False)
    print(f"      梯度行数 {len(gradients)}")

    # --- 集中指数 ---
    print("[5/8] 集中指数 ...")
    conc = design.concentration(
        pd.Categorical(df["income_level"], categories=income_levels).codes,
        len(income_levels), df["weight"].to_numpy(), df["obese"].to_numpy(), counts,
    )
    pd.DataFrame([{k: conc[k] for k in ("index", "ci_lo", "ci_hi")}]).to_csv(
        RESULTS_DIR / "concentration.csv", index=False)
    pd.DataFrame({
        "pop_share": conc["pop_share"],
        "obesity_share": conc["obesity_share"],
        "equality": conc["equality"],
    }).to_csv(RESULTS_DIR / "concentration_curve.csv", index=False)
    print(f"      CI = {conc['index']:.4f} [{conc['ci_lo']:.4f}, {conc['ci_hi']:.4f}]")

    # --- 州 × 收入矩阵 ---
    print("[6/8] 州 × 收入矩阵 ...")
    d = df.dropna(subset=["state_code", "income_level"]).copy()
    d["wy"] = d["weight"] * d["obese"]
    g = (
        d.groupby(["state_code", "income_level"])
        .agg(n=("obese", "size"), W=("weight", "sum"), S=("wy", "sum"))
        .reset_index()
    )
    g["rate"] = g["S"] / g["W"]
    g = g.merge(dims["state"][["state_code", "state_abbr"]], on="state_code", how="left")
    g[["state_abbr", "income_level", "n", "rate"]].to_csv(
        RESULTS_DIR / "state_income_matrix.csv", index=False)

    # --- logistic ---
    print("[7/8] 加权 logistic 回归 ...")
    logit, auc, n_model = fit_logit(df)
    logit.to_csv(RESULTS_DIR / "logit.csv", index=False)
    print(f"      样本 {n_model:,}，AUC {auc:.4f}，系数 {len(logit)} 个")

    # --- 聚类 ---
    print("[8/8] K-Means 聚类 ...")
    sil, profile = cluster_profiles(df)
    sil.to_csv(RESULTS_DIR / "silhouette.csv", index=False)
    profile.to_csv(RESULTS_DIR / "cluster_profile.csv", index=False)
    best = sil.loc[sil["silhouette"].idxmax()]
    print(f"      最佳 k={int(best.k)}，轮廓系数 {best.silhouette:.4f}")

    # --- 写回数据库 ---
    n1 = db.write_state_rates(state)
    n2 = db.write_gradients(gradients)
    print(f"      写回 result_state_rate {n1} 行，result_gradient {n2} 行")

    print(f"\n完成，用时 {time.time() - t0:.1f}s，结果在 {RESULTS_DIR}")


if __name__ == "__main__":
    main()

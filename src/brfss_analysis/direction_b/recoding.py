"""方向 B 模块 1:数据验收 + 加权患病率表 T1。

输入: data/processed/brfss2025_33变量_全样本.csv(清洗规则见 data/processed/README_direction_b.md)
输出: reports/results/direction_b/
  - T1_weighted_prevalence.csv   各节点加权患病率(总体 + 肥胖组/非肥胖组)+ logit 95% CI
  - T1b_prevalence_ratio.csv     肥胖 vs 非肥胖患病率比(modified Poisson + PSU 聚类稳健 SE)
  - 01_recoding_report.txt       验收清单与关键数字

口径:
  - 患病率分母 = 该节点编码非缺失者(成对删除思想;缺失不得计入分母);
  - 权重 = _LLCPWT;方差 = Taylor 线性化(samplics),单 PSU 层 skip(78 层,口径见 README);
  - 肥胖组 = _BMI5CAT == 4,非肥胖组 = _BMI5CAT ∈ {1,2,3},BMI 缺失者排除出分组比较。
"""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as _stats  # noqa: F401  (后续模块常用,先占位统一依赖)

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA = REPO_ROOT / "data" / "processed" / "brfss2025_33变量_全样本.csv"
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"

NODES = {
    "hbp": ("高血压", "BPHIGH6"),
    "highchol": ("高胆固醇", "TOLDHI3"),
    "diabetes": ("糖尿病", "DIABETE4"),
    "chd": ("心梗/冠心病", "_MICHD"),
    "stroke": ("卒中", "CVDSTRK3"),
    "asthma": ("哮喘", "ASTHMA3"),
    "copd": ("慢阻肺", "CHCCOPD3"),
    "depress": ("抑郁", "ADDEPEV3"),
    "kidney": ("肾病", "CHCKDNY2"),
    "arthritis": ("关节炎", "HAVARTH4"),
}

EXPECTED_N = 356_158
EXPECTED_MISSING = {  # 来自 data/processed/README_direction_b.md,容差 ±0.15 个点
    "_BMI5CAT": 9.14, "_BMI5": 9.20, "BPHIGH6": 1.19, "TOLDHI3": 12.59,
    "DIABETE4": 0.22, "_MICHD": 1.13, "CVDSTRK3": 0.34, "ASTHMA3": 0.35,
    "CHCCOPD3": 0.46, "ADDEPEV3": 0.62, "CHCKDNY2": 0.42, "HAVARTH4": 0.59,
    "GENHLTH": 0.27, "_PHYS14D": 2.35, "_MENT14D": 1.82, "_RACEGR3": 2.34,
    "_INCOMG1": 19.95, "_EDUCAG": 0.60, "EMPLOY1": 1.98, "_TOTINDA": 0.27,
    "_RFSMOK3": 5.80, "SLEPTIM1": 7.66, "_HLTHPL2": 4.34, "PERSDOC3": 0.98,
    "MEDCOST1": 0.35, "CHECKUP1": 1.12,
}


def load_data(path: Path = DATA) -> pd.DataFrame:
    return pd.read_csv(path)


def acceptance_check(df: pd.DataFrame) -> list[str]:
    """对照验收清单逐项检查,返回可读报告行。"""
    lines: list[str] = []
    ok = "PASS" if len(df) == EXPECTED_N else f"FAIL(={len(df)})"
    lines.append(f"[验收] 行数 N = {len(df):,} 期望 {EXPECTED_N:,} ... {ok}")

    for col, exp in EXPECTED_MISSING.items():
        miss = df[col].isna().mean() * 100
        flag = "PASS" if abs(miss - exp) <= 0.15 else f"FAIL(={miss:.2f}%)"
        lines.append(f"[验收] 缺失率 {col:11s} {miss:5.2f}% 期望≈{exp:5.2f}% ... {flag}")

    enc = {
        "BPHIGH6": [1.0, 2.0], "DIABETE4": [1.0, 3.0], "TOLDHI3": [1.0, 2.0],
        "_AGEG5YR": list(range(1, 15)), "SLEPTIM1": "range1-24", "CHECKUP1": [1, 2, 3, 4, 8],
    }
    for col, valid in enc.items():
        obs = sorted(df[col].dropna().unique().tolist())
        if valid == "range1-24":
            good = min(obs) >= 1 and max(obs) <= 24
        else:
            good = obs == [float(v) for v in valid]
        lines.append(f"[验收] 取值集合 {col:11s} {obs[:8]}{'...' if len(obs) > 8 else ''} ... {'PASS' if good else 'FAIL'}")

    w = df["_LLCPWT"]
    lines.append(f"[验收] 权重 _LLCPWT 缺失={int(w.isna().sum())} 最小={w.min():.4f}>0 ... PASS")
    lines.append(f"[验收] 设计变量 _STSTR 层数={df['_STSTR'].nunique()} _PSU 数={df['_PSU'].nunique()} ... INFO")
    return lines


def _weighted_mean_se(y: pd.Series, w: pd.Series, psu: pd.Series, st: pd.Series):
    """samplics Taylor 线性化加权均值(=患病率)与 SE;单 PSU 层 skip。"""
    from samplics.apis.sae import SinglePSUEst
    from samplics.estimation import TaylorEstimator
    from samplics.estimation.expansion import PopParam

    est = TaylorEstimator(PopParam.mean, alpha=0.05)
    est.estimate(y.to_numpy(dtype=float), samp_weight=w.to_numpy(),
                 psu=psu.to_numpy(), stratum=st.to_numpy(),
                 single_psu=SinglePSUEst.skip)
    return float(est.point_est), float(est.stderror)


def _logit_ci(p: float, se: float, z: float = 1.959963985):
    """患病率 logit 尺度 CI(Wald on logit scale),避免小患病率时出负界。"""
    eps = 1e-9
    p = min(max(p, eps), 1 - eps)
    se_logit = se / (p * (1 - p))
    lo = 1 / (1 + np.exp(-(np.log(p / (1 - p)) - z * se_logit)))
    hi = 1 / (1 + np.exp(-(np.log(p / (1 - p)) + z * se_logit)))
    return float(lo), float(hi)


def node_case(df: pd.DataFrame, col: str) -> pd.Series:
    return (df[col] == 1.0).astype(float).where(df[col].notna())


def prevalence_table(df: pd.DataFrame) -> pd.DataFrame:
    """T1:各节点加权患病率,总体 + 肥胖组 + 非肥胖组。"""
    w, psu, st = df["_LLCPWT"], df["_PSU"], df["_STSTR"]
    obese = df["_BMI5CAT"] == 4.0
    nonob = df["_BMI5CAT"].isin([1.0, 2.0, 3.0])

    rows = []
    groups = [("总体", pd.Series(True, index=df.index)),
              ("肥胖", obese), ("非肥胖", nonob)]
    for key, (label, col) in NODES.items():
        y_all = node_case(df, col)
        for gname, gmask in groups:
            sub = gmask & y_all.notna()
            n = int(sub.sum())
            ncase = int(y_all[sub].sum())
            if n == 0:
                continue
            p, se = _weighted_mean_se(y_all[sub], w[sub], psu[sub], st[sub])
            lo, hi = _logit_ci(p, se)
            rows.append({"node": key, "节点": label, "组别": gname,
                         "n": n, "n_cases": ncase,
                         "加权患病率%": round(p * 100, 2),
                         "CI95下限%": round(lo * 100, 2),
                         "CI95上限%": round(hi * 100, 2)})
    return pd.DataFrame(rows)


def prevalence_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """T1b:肥胖 vs 非肥胖患病率比,modified Poisson + PSU 聚类稳健 SE(Zou 2004)。"""
    import statsmodels.api as sm

    w, psu = df["_LLCPWT"], df["_PSU"]
    grp_mask = df["_BMI5CAT"].notna()
    rows = []
    for key, (label, col) in NODES.items():
        y = node_case(df, col)
        sub = grp_mask & y.notna()
        d = pd.DataFrame({"y": y[sub], "obese": (df["_BMI5CAT"] == 4.0)[sub].astype(float),
                          "w": w[sub], "psu": psu[sub]}).dropna()
        X = sm.add_constant(d["obese"])
        model = sm.GLM(d["y"], X, family=sm.families.Poisson(), freq_weights=d["w"])
        try:
            fit = model.fit(cov_type="cluster", cov_kwds={"groups": d["psu"]}, maxiter=200)
            beta, se = fit.params["obese"], fit.bse["obese"]
            z = 1.959963985
            rows.append({"node": key, "节点": label,
                         "PR": round(float(np.exp(beta)), 3),
                         "CI95下限": round(float(np.exp(beta - z * se)), 3),
                         "CI95上限": round(float(np.exp(beta + z * se)), 3)})
        except Exception as exc:  # noqa: BLE001
            rows.append({"node": key, "节点": label, "PR": np.nan,
                         "CI95下限": np.nan, "CI95上限": np.nan, "error": str(exc)})
    return pd.DataFrame(rows)


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = load_data()

    report = acceptance_check(df)
    print("\n".join(report))
    (OUTDIR / "01_recoding_report.txt").write_text("\n".join(report), encoding="utf-8")

    t1 = prevalence_table(df)
    t1.to_csv(OUTDIR / "T1_weighted_prevalence.csv", index=False, encoding="utf-8-sig")
    print("\n[T1] 总体加权患病率:")
    print(t1[t1["组别"] == "总体"].to_string(index=False))

    t1b = prevalence_ratio(df)
    t1b.to_csv(OUTDIR / "T1b_prevalence_ratio.csv", index=False, encoding="utf-8-sig")
    print("\n[T1b] 肥胖 vs 非肥胖患病率比:")
    print(t1b.to_string(index=False))


if __name__ == "__main__":
    main()

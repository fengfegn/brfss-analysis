"""方向 B 模块 2:加权关联结构(55 对)。

- 节点 = 10 个疾病二值节点 + 自评健康差(fair/poor,GENHLTH>=4),共 11 个;
- 每对节点在成对非缺失样本上计算:
  * 加权 tetrachoric 相关 rho:潜双正态模型,阈值 = 加权边缘患病率的正态分位,
    rho 通过匹配双变量正态象限概率 P(Yj>tau_j, Yk>tau_k) 用 brentq 求解
    (给定边缘分布下等价于 ML);
  * 显著性:Fisher z = atanh(rho)*sqrt(n_eff-3),n_eff 为 Kish 有效样本量
    (加权近似);多重比较 Bonferroni alpha = 0.05/55;
  * lift = P(j∩k) / (P(j)·P(k)),均为加权比例;
  * 加权 phi(Pearson,模块 7 敏感性用)。
输出: reports/results/direction_b/
  - A_tetrachoric.csv / A_lift.csv / A_phi.csv(11x11,中文标签)
  - pairwise_associations.csv(55 行明细)
  - 02_association_summary.txt
"""

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import multivariate_normal, norm

from brfss_analysis.direction_b.recoding import NODES, load_data

REPO_ROOT = Path(__file__).resolve().parents[3]
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"
BONF = 0.05 / 55

NODES_11 = {**NODES, "fairpoor": ("自评健康差", "GENHLTH(fair/poor)")}


def build_node_frame(df: pd.DataFrame) -> pd.DataFrame:
    """11 个二值节点(0/1/NaN);fairpoor 由 GENHLTH>=4 派生。"""
    out = pd.DataFrame(index=df.index)
    for key, (label, col) in NODES.items():
        out[key] = (df[col] == 1.0).astype(float).where(df[col].notna())
    out["fairpoor"] = (df["GENHLTH"] >= 4.0).astype(float).where(df["GENHLTH"].notna())
    return out


def _tetrachoric(p1: float, p2: float, p11: float) -> float:
    """由加权 2x2 表(p1=P(j), p2=P(k), p11=P(二者俱患))求 tetrachoric rho。"""
    eps = 1e-9
    lo_j, lo_k = max(eps, min(1 - eps, p1)), max(eps, min(1 - eps, p2))
    tau_j, tau_k = norm.ppf(1 - lo_j), norm.ppf(1 - lo_k)

    def pred_p11(rho: float) -> float:
        cov = [[1.0, rho], [rho, 1.0]]
        cdf2 = multivariate_normal(mean=[0, 0], cov=cov).cdf([tau_j, tau_k])
        return 1 - (1 - lo_j) - (1 - lo_k) + cdf2

    p11c = min(max(p11, 1e-9), min(lo_j, lo_k) - 1e-9)
    f = lambda r: pred_p11(r) - p11c  # noqa: E731  随 rho 单调递增
    f_lo, f_hi = f(-0.995), f(0.995)
    if f_lo > 0:
        return -0.995
    if f_hi < 0:
        return 0.995
    return float(brentq(f, -0.995, 0.995, xtol=1e-7))


def _kish_neff(w: np.ndarray) -> float:
    return float(w.sum() ** 2 / np.sum(w ** 2))


def pairwise_table(node_df: pd.DataFrame, w: pd.Series) -> pd.DataFrame:
    w = w.to_numpy(dtype=float)
    rows = []
    keys = list(NODES_11.keys())
    for a, b in combinations(keys, 2):
        ya, yb = node_df[a], node_df[b]
        m = ya.notna() & yb.notna()
        n = int(m.sum())
        wa = w[m.to_numpy()]
        sw = wa.sum()
        p1 = float((wa * ya[m]).sum() / sw)
        p2 = float((wa * yb[m]).sum() / sw)
        p11 = float((wa * ya[m] * yb[m]).sum() / sw)

        rho = _tetrachoric(p1, p2, p11)
        neff = _kish_neff(wa)
        z = np.arctanh(max(min(rho, 0.995), -0.995)) * np.sqrt(max(neff - 3, 1))
        p_val = float(2 * (1 - norm.cdf(abs(z))))

        mu = p1 * p2
        phi = (p11 - mu) / np.sqrt(max(p1 * (1 - p1) * p2 * (1 - p2), 1e-12))
        lift = p11 / max(mu, 1e-12)

        rows.append({
            "node_a": a, "node_b": b,
            "节点A": NODES_11[a][0], "节点B": NODES_11[b][0],
            "n_pair": n, "n_eff": round(neff),
            "P_A": round(p1, 5), "P_B": round(p2, 5), "P_双患": round(p11, 5),
            "rho": round(rho, 4), "z": round(z, 1), "p": p_val,
            "Bonferroni显著": bool(p_val < BONF),
            "phi": round(phi, 4), "lift": round(lift, 2),
        })
    return pd.DataFrame(rows)


def to_matrix(tab: pd.DataFrame, value: str) -> pd.DataFrame:
    keys = list(NODES_11.keys())
    lab = {k: v[0] for k, v in NODES_11.items()}
    M = pd.DataFrame(np.eye(len(keys)), index=[lab[k] for k in keys],
                     columns=[lab[k] for k in keys])
    for _, r in tab.iterrows():
        M.loc[lab[r["node_a"]], lab[r["node_b"]]] = r[value]
        M.loc[lab[r["node_b"]], lab[r["node_a"]]] = r[value]
    return M


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = load_data()
    node_df = build_node_frame(df)
    tab = pairwise_table(node_df, df["_LLCPWT"])

    tab.to_csv(OUTDIR / "pairwise_associations.csv", index=False, encoding="utf-8-sig")
    for name, val in [("A_tetrachoric", "rho"), ("A_lift", "lift"), ("A_phi", "phi")]:
        to_matrix(tab, val).to_csv(OUTDIR / f"{name}.csv", encoding="utf-8-sig")

    lines = [
        f"[模块2] 节点数 11,组合数 {len(tab)},Bonferroni alpha = {BONF:.6f}",
        f"[模块2] Bonferroni 显著对数: {int(tab['Bonferroni显著'].sum())}/{len(tab)}",
        "",
        "[模块2] tetrachoric rho 排序(top 12):",
        tab.sort_values("rho", ascending=False).head(12)[
            ["节点A", "节点B", "rho", "lift", "n_pair"]].to_string(index=False),
        "",
        "[模块2] lift 排序(top 8):",
        tab.sort_values("lift", ascending=False).head(8)[
            ["节点A", "节点B", "lift", "rho"]].to_string(index=False),
        "",
        "[模块2] rho 最低 3 对(负/弱关联):",
        tab.sort_values("rho").head(3)[
            ["节点A", "节点B", "rho", "lift"]].to_string(index=False),
    ]
    text = "\n".join(lines)
    print(text)
    (OUTDIR / "02_association_summary.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

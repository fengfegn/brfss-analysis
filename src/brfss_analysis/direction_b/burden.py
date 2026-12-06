"""方向 B 模块 6:网络嵌入度 → 功能负担(回答"网络位置为什么重要")。

负担变量不在 33 列契约内(_PHYS14D/_MENT14D/PHYSHLTH/MENTHLTH),
由原始 LLCP2025.csv 按行位置直读(与 processed 同为 N=356,158、同序),
编码: _PHYS14D/_MENT14D 1=0天 2=1-13天 3=≥14天 9=缺失;
      PHYSHLTH/MENTHLTH 0-30 天,88=无(→0),77/99=拒答(→缺失)。

结局:① 躯体 ≥14 不健康天 ② 心理 ≥14 不健康天 ③ 自评健康差(GENHLTH≥4)
暴露:多病计数(≥9 可观测)、平均共病耦合 load(已患疾病对间 ρ 均值,<2 病=0)、
      肥胖、人口学、行为(运动/吸烟/睡眠)
模型:二项 GLM,freq_weights=_LLCPWT + PSU cluster-robust SE(模块 4 已验证);
      辅助:不健康天数 负二项 GLM(alpha=1)。
输出: reports/results/direction_b/ T6_burden.csv + 06 汇总 txt
图: reports/b_figures/ F5_burden_forest.{png,svg}
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from brfss_analysis.direction_b.association import NODES_11, build_node_frame
from brfss_analysis.direction_b.gateway import build_frame
from brfss_analysis.direction_b.recoding import load_data
from brfss_analysis.direction_b.stratified import NodeMat

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW = REPO_ROOT.parent / "LLCP2025.csv"
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"
FIGDIR = REPO_ROOT / "reports" / "b_figures"

KEYS = [k for k in NODES_11 if k != "fairpoor"]
DEMO_BEHAV = ("C(age) + C(sex) + C(race) + C(income) + C(edu) + C(emp)"
              " + C(act) + C(smoke) + c_sleep")


def load_burden(n: int) -> pd.DataFrame:
    raw = pd.read_csv(RAW, usecols=["_PHYS14D", "_MENT14D", "PHYSHLTH", "MENTHLTH"])
    assert len(raw) == n, "原始文件行数与 processed 不一致"
    b = pd.DataFrame({
        "phys14": raw["_PHYS14D"].where(raw["_PHYS14D"].isin([1.0, 2.0, 3.0])),
        "ment14": raw["_MENT14D"].where(raw["_MENT14D"].isin([1.0, 2.0, 3.0])),
    })
    for src, dst in [("PHYSHLTH", "phys_days"), ("MENTHLTH", "ment_days")]:
        v = raw[src].copy()
        v = v.where(~v.isin([77.0, 99.0]))
        v = v.replace(88.0, 0.0)
        b[dst] = v
    b["phys_bad"] = (b["phys14"] == 3.0).astype(float)
    b["ment_bad"] = (b["ment14"] == 3.0).astype(float)
    return b


def weighted_load(node_df: pd.DataFrame, rho: dict) -> pd.Series:
    """个体平均共病耦合:已患疾病对间 ρ 均值;<2 病 → 0。"""
    cnt = (node_df[KEYS] == 1.0).sum(axis=1)
    obs = node_df[KEYS].notna().sum(axis=1)
    load = pd.Series(0.0, index=node_df.index)
    idx = {k: i for i, k in enumerate(KEYS)}
    R = np.zeros((len(KEYS), len(KEYS)))
    for (a, b_), r in rho.items():
        R[idx[a], idx[b_]] = R[idx[b_], idx[a]] = r
    Y = node_df[KEYS].fillna(0.0).to_numpy()
    num = (Y @ R) * Y          # Σ_k ρ_jk·y_j·y_k
    s = num.sum(axis=1) / 2.0  # 每对计两次
    pairs = (cnt * (cnt - 1) / 2.0).to_numpy()
    out = np.where(pairs >= 1, s / np.maximum(pairs, 1), 0.0)
    return pd.Series(out, index=node_df.index)


def fit(d, y, x, family):
    cols = [y] + x + ["w", "psu"]
    dd = d[cols].dropna()
    m = smf.glm(f"{y} ~ {' + '.join(x)}", data=dd, family=family,
                freq_weights=dd["w"]).fit(
        cov_type="cluster", cov_kwds={"groups": dd["psu"]}, maxiter=200)
    return m, len(dd)


def or_row(m, term, label, y_label):
    b, se = m.params[term], m.bse[term]
    return {"结局": y_label, "暴露": label, "OR": round(float(np.exp(b)), 3),
            "CI": f"[{np.exp(b - 1.96*se):.3f}, {np.exp(b + 1.96*se):.3f}]",
            "p": float(m.pvalues[term])}


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    df = load_data()
    node_df = build_node_frame(df)
    d = build_frame(df, node_df)
    b = load_burden(len(df))
    for c in b.columns:
        d[c] = b[c].values

    # 暴露构造
    d["cnt"] = ((node_df[KEYS] == 1.0)
                .where(node_df[KEYS].notna().sum(axis=1) >= 9)
                .sum(axis=1).astype(float))
    nm = NodeMat(node_df)
    full_rho = nm.rho(df["_LLCPWT"].to_numpy(dtype=float),
                      np.ones(len(df), dtype=bool))
    d["load"] = weighted_load(node_df, full_rho)
    d["fairpoor"] = (df["GENHLTH"] >= 4.0).astype(float)

    X = ["cnt", "load", "obese"] + [c for c in ["age", "sex", "race", "income",
                                                "edu", "emp", "act", "smoke",
                                                "c_sleep"]]
    fits_bin = {}
    for y, lab in [("phys_bad", "躯体≥14不健康天"), ("ment_bad", "心理≥14不健康天"),
                   ("fairpoor", "自评健康差")]:
        m, n = fit(d, y, X, sm.families.Binomial())
        fits_bin[lab] = m
        print(f"[模块6] {lab}: N={n}, 事件率(加权见表)")

    rows = []
    for lab, m in fits_bin.items():
        for term, tlab in [("cnt", "多病计数(+1病)"),
                           ("load", "平均耦合强度(+1)"),
                           ("obese", "肥胖")]:
            rows.append(or_row(m, term, tlab, lab))
    t6 = pd.DataFrame(rows)
    t6.to_csv(OUTDIR / "T6_burden.csv", index=False, encoding="utf-8-sig")

    # VIF(count vs load)
    from numpy.linalg import inv
    Xv = d[["cnt", "load"]].dropna()
    corr = np.corrcoef(Xv.T)[0, 1]
    vif = 1 / (1 - corr ** 2)

    # 辅助:天数负二项
    nb_rows = []
    for y, lab in [("phys_days", "躯体不健康天数"), ("ment_days", "心理不健康天数")]:
        m, n = fit(d, y, X, sm.families.NegativeBinomial(alpha=1.0))
        b_, se = m.params["cnt"], m.bse["cnt"]
        nb_rows.append({"结局": lab, "N": n,
                        "计数IRR": round(float(np.exp(b_)), 3),
                        "IRR_CI": f"[{np.exp(b_ - 1.96*se):.3f}, {np.exp(b_ + 1.96*se):.3f}]"})
    t6b = pd.DataFrame(nb_rows)
    t6b.to_csv(OUTDIR / "T6b_nb_days.csv", index=False, encoding="utf-8-sig")

    # ---- F5 森林图
    fig, ax = plt.subplots(figsize=(9, 5))
    order = [("躯体≥14不健康天", "#c0392b"), ("心理≥14不健康天", "#8e44ad"),
             ("自评健康差", "#2980b9")]
    terms = [("cnt", "多病计数(+1病)"), ("load", "平均耦合强度(+1)"),
             ("obese", "肥胖")]
    ypos, labels, colors = [], [], []
    pos = 0
    for lab, c in order:
        for term, tlab in terms:
            r = t6[(t6["结局"] == lab) & (t6["暴露"] == tlab)].iloc[0]
            orv = r["OR"]
            lo, hi = float(r["CI"].strip("[]").split(",")[0]), float(
                r["CI"].strip("[]").split(",")[1])
            ax.errorbar(orv, pos, xerr=[[orv - lo], [hi - orv]], fmt="o",
                        ms=7, capsize=4, color=c)
            labels.append(f"{lab} | {tlab}")
            colors.append(c)
            ypos.append(pos)
            pos += 1
        pos += 0.6
    ax.axvline(1.0, ls="--", color="gray")
    ax.set_xscale("log")
    ax.set_yticks(ypos)
    ax.set_yticklabels(labels, fontsize=9)
    for tick, c in zip(ax.get_yticklabels(), colors):
        tick.set_color(c)
    ax.set_xlabel("OR / IRR(对数轴,PSU 聚类稳健 95% CI)")
    ax.set_title("功能负担的关联因素:计数、耦合强度、肥胖(三项结局)")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGDIR / "F5_burden_forest.png", dpi=200)
    fig.savefig(FIGDIR / "F5_burden_forest.svg")
    plt.close(fig)

    lines = [
        "[模块6] 负担回归(freq_weights + PSU cluster-robust):",
        t6.to_string(index=False),
        "",
        f"[模块6] cnt 与 load 相关 r={corr:.3f}, VIF={vif:.2f}",
        "",
        "[模块6] 辅助:天数负二项(alpha=1):",
        t6b.to_string(index=False),
    ]
    text = "\n".join(lines)
    print(text)
    (OUTDIR / "06_burden_summary.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

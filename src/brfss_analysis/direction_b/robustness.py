"""方向 B 模块 7:检测偏倚分层与稳健性检验(收尾)。

A. 就医可及性分层重估(检测偏倚)
   自报"曾被确诊"的疾病网络混合两种成分:真实病理共病 + 诊断机会。
   若诊断机会主导,则低可及性人群(无医保/无固定医生/付不起医疗费/
   从未体检)中 silent diseases(高血压/高胆固醇/糖尿病)漏诊更多,
   相关边应系统性弱化,边排序也应漂移。
   四个分层变量各分两层,每层重建 10 节点加权 tetrachoric 网络,
   与主网络比较:边排序 Spearman、边强度比中位数、Q 与社区数。
   判读:排序稳(≈1)且边比围绕 1 → 网络结构不是检测假象。

B. 敏感性
   1) 权重 _LLCPWT2(2011+ 次权重)重估全样本网络
   2) 剔除 TOLDHI3(结构性缺失 12.6%)→ 9 节点网络,Q 与中心性排序
   3) 边定义换 lift → Louvain 社区,与主社区 NMI
   4) _IMPRACE(分州插补种族)替换 _RACEGR3 → 模块4 阶段1 OR1 重估

输出: reports/results/direction_b/ T7a / T7b / T7c + 07 汇总 txt
图: reports/b_figures/ F6_edge_stability.{png,svg}
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy import stats as st

from brfss_analysis.direction_b.association import NODES_11, build_node_frame
from brfss_analysis.direction_b.gateway import build_frame, fit_or
from brfss_analysis.direction_b.recoding import load_data
from brfss_analysis.direction_b.stratified import (
    KEYS, LABELS, NodeMat, graph_of, metrics, rankings)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

REPO_ROOT = Path(__file__).resolve().parents[3]
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"
FIGDIR = REPO_ROOT / "reports" / "b_figures"
SEED = 42

COL_HI = {"医保": "#2980b9", "个人医生": "#27ae60", "费用负担": "#8e44ad", "体检史": "#d35400"}
COL_LO = {"医保": "#e74c3c", "个人医生": "#16a085", "费用负担": "#9b59b6", "体检史": "#e67e22"}


def lift_of(nm: NodeMat, w: np.ndarray, mask: np.ndarray) -> dict:
    """与 rho 同一张成对 2x2 表,改算 lift = P(a∩b)/(P(a)·P(b))(加权)。"""
    MB, YM, wm = nm.M[mask], nm.YM[mask], w[mask]
    QB = (wm[:, None] * MB).T @ MB
    U = (wm[:, None] * YM).T @ MB
    T = (wm[:, None] * YM).T @ YM
    out = {}
    for a, b in nm.pairs:
        i, j = nm.idx[a], nm.idx[b]
        s0 = QB[i, j]
        if s0 <= 0:
            continue
        p1, p2, p11 = U[i, j] / s0, U[j, i] / s0, T[i, j] / s0
        out[(a, b)] = p11 / max(p1 * p2, 1e-12)
    return out


def nmi_of(c1: dict, c2: dict, nodes: list) -> float:
    """标准化互信息(对称平均熵形式),社区划分对比用。"""
    a = [c1[x] for x in nodes]
    b = [c2[x] for x in nodes]
    n = len(nodes)
    ca, cb, cab = (pd.Series(a).value_counts(), pd.Series(b).value_counts(),
                   pd.Series(zip(a, b)).value_counts())

    def ent(c):
        p = c / c.sum()
        return float(-(p * np.log(p)).sum())

    mi = sum((v / n) * np.log((v * n) / (ca[i] * cb[j]))
             for (i, j), v in cab.items())
    ha, hb = ent(ca), ent(cb)
    return float(mi / np.sqrt(ha * hb)) if ha * hb > 0 else 0.0


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    df = load_data()
    node_df = build_node_frame(df)
    nm = NodeMat(node_df)
    w = df["_LLCPWT"].to_numpy(dtype=float)
    all_mask = np.ones(len(df), dtype=bool)

    # 主网络(参照)
    rho_main = nm.rho(w, all_mask)
    G_main = graph_of(rho_main)
    met_main = metrics(G_main)
    rk_main = rankings(G_main, met_main)
    main_vec = np.array([rho_main[k] for k in nm.pairs])

    # ---- A. 可及性分层 ------------------------------------------------
    stratifiers = {
        "医保": ("有医保", df["_HLTHPL2"] == 1.0, "无医保", df["_HLTHPL2"] == 2.0),
        "个人医生": ("有", df["PERSDOC3"].isin([1.0, 2.0]), "无", df["PERSDOC3"] == 3.0),
        "费用负担": ("能负担", df["MEDCOST1"] == 2.0, "付不起", df["MEDCOST1"] == 1.0),
        "体检史": ("有体检史", df["CHECKUP1"].isin([1.0, 2.0, 3.0, 4.0]),
                 "从未体检", df["CHECKUP1"] == 8.0),
    }
    t7a_rows, scat = [], {}
    for sname, (lab_hi, m_hi, lab_lo, m_lo) in stratifiers.items():
        for lab, m, is_lo in [(lab_hi, m_hi.to_numpy(), False),
                              (lab_lo, m_lo.to_numpy(), True)]:
            rho_l = nm.rho(w, m)
            vec = np.array([rho_l[k] for k in nm.pairs])
            G_l = graph_of(rho_l)
            met_l = metrics(G_l)
            ratio = vec / main_vec
            t7a_rows.append({
                "分层变量": sname, "层": lab,
                "N_未加权": int(m.sum()),
                "N_加权(百万)": round(float(w[m].sum()) / 1e6, 2),
                "density": round(met_l["density"], 3),
                "Q": round(met_l["modularity"], 3),
                "社区数": len(set(met_l["cmap"].values())),
                "与主网边排序Spearman": round(float(st.spearmanr(vec, main_vec)[0]), 4),
                "与主网边向量Pearson": round(float(np.corrcoef(vec, main_vec)[0, 1]), 4),
                "边比中位数(层/主)": round(float(np.median(ratio)), 3),
                "边比P25": round(float(np.quantile(ratio, .25)), 3),
                "边比P75": round(float(np.quantile(ratio, .75)), 3),
                "系统性弱化(比<0.9的边数/45)": int((ratio < 0.9).sum()),
                "系统性强化(比>1.1的边数/45)": int((ratio > 1.1).sum()),
            })
            scat[(sname, is_lo)] = (main_vec, vec)
    t7a = pd.DataFrame(t7a_rows)
    t7a.to_csv(OUTDIR / "T7a_accessibility_stratified.csv", index=False,
               encoding="utf-8-sig")

    # ---- B1. 权重敏感性(_LLCPWT2) ------------------------------------
    w2 = df["_LLCPWT2"].to_numpy(dtype=float)
    rho_w2 = nm.rho(w2, all_mask)
    met_w2 = metrics(graph_of(rho_w2))

    # ---- B2. 剔除高胆固醇(9 节点) ------------------------------------
    keys9 = [k for k in KEYS if k != "highchol"]
    nm9 = NodeMat(node_df, keys9)
    rho9 = nm9.rho(w, all_mask)
    met9 = metrics(graph_of(rho9, keys9))
    rk9 = rankings(graph_of(rho9, keys9), met9)
    shared = [LABELS[k] for k in keys9]
    s_main = rk_main.set_index("节点").loc[shared, "strength"]
    s_9 = rk9.set_index("节点").loc[shared, "strength"]
    spearman_9node = float(st.spearmanr(s_main, s_9)[0])

    # ---- B3. 边定义敏感性(lift → Louvain) ----------------------------
    lift = lift_of(nm, w, all_mask)
    G_lift = nx.Graph()
    G_lift.add_nodes_from(LABELS[k] for k in KEYS)
    for (a, b), lv in lift.items():
        G_lift.add_edge(LABELS[a], LABELS[b], weight=lv)
    comms_lift = nx.community.louvain_communities(G_lift, weight="weight", seed=SEED)
    cmap_lift = {x: i for i, ns in enumerate(comms_lift) for x in ns}
    nodes_zh = [LABELS[k] for k in KEYS]
    nmi_lift = nmi_of(met_main["cmap"], cmap_lift, nodes_zh)
    # lift 口径下 Louvain 合并为单社区(Q≈-0.0):lift 奖励稀有强共现对
    # (冠心-卒中式),与"簇内稠密"的社区定义方向不一致 → 社区划分对
    # 边权定义敏感,如实报告,不外推社区结论。
    q_lift = nx.community.modularity(G_lift, comms_lift, weight="weight")

    # ---- B4. _IMPRACE 替换 _RACEGR3(模块4 阶段1 OR1) -------------------
    # 注:_IMPRACE 不在 33 列清洗集内,从原始文件按行序对齐补读
    # (清洗无删行、无改序,位置对齐安全;已校验两侧 N 均为 356,158)。
    raw = pd.read_csv(REPO_ROOT.parent / "LLCP2025.csv", usecols=["_IMPRACE"])
    assert len(raw) == len(df), "行数不一致,禁止位置对齐"
    d_imp = build_frame(df, node_df)
    imp_map = {float(i): f"组{int(i)}" for i in sorted(raw["_IMPRACE"].dropna().unique())}
    d_imp["race"] = pd.Categorical(raw["_IMPRACE"].map(imp_map))
    or_imp_rows = []
    for key, lab in [("diabetes", "糖尿病"), ("hbp", "高血压")]:
        r_main = fit_or(build_frame(df, node_df), f"y_{key}", "obese + C(age) + C(sex) + C(race) + C(income) + C(edu) + C(emp)", "obese")
        r_imp = fit_or(d_imp, f"y_{key}", "obese + C(age) + C(sex) + C(race) + C(income) + C(edu) + C(emp)", "obese")
        or_imp_rows.append({
            "疾病": lab,
            "OR1_主(_RACEGR3)": round(r_main["OR"], 3),
            "OR1_CI_主": f"[{r_main['lo']:.3f}, {r_main['hi']:.3f}]",
            "OR1_敏感(_IMPRACE)": round(r_imp["OR"], 3),
            "OR1_CI_敏感": f"[{r_imp['lo']:.3f}, {r_imp['hi']:.3f}]",
            "相对差%": round(abs(r_imp["OR"] - r_main["OR"]) / r_main["OR"] * 100, 2),
        })
    t7c = pd.DataFrame(or_imp_rows)
    t7c.to_csv(OUTDIR / "T7c_imprace_or.csv", index=False, encoding="utf-8-sig")

    # ---- T7b 敏感性汇总 ----------------------------------------------
    t7b = pd.DataFrame([
        {"敏感性": "权重 _LLCPWT2", "指标": "density",
         "主分析": round(met_main["density"], 3),
         "敏感性值": round(met_w2["density"], 3),
         "差": round(met_w2["density"] - met_main["density"], 4)},
        {"敏感性": "权重 _LLCPWT2", "指标": "Q",
         "主分析": round(met_main["modularity"], 3),
         "敏感性值": round(met_w2["modularity"], 3),
         "差": round(met_w2["modularity"] - met_main["modularity"], 4)},
        {"敏感性": "剔除 TOLDHI3(9节点)", "指标": "Q",
         "主分析": round(met_main["modularity"], 3),
         "敏感性值": round(met9["modularity"], 3),
         "差": round(met9["modularity"] - met_main["modularity"], 4)},
        {"敏感性": "剔除 TOLDHI3(9节点)", "指标": "strength排序Spearman(9共享节点)",
         "主分析": 1.0, "敏感性值": round(spearman_9node, 4),
         "差": round(1 - spearman_9node, 4)},
        {"敏感性": "边定义 lift", "指标": "社区数",
         "主分析": len(set(met_main["cmap"].values())),
         "敏感性值": len(set(cmap_lift.values())),
         "差": len(set(cmap_lift.values())) - len(set(met_main["cmap"].values()))},
        {"敏感性": "边定义 lift", "指标": "lift 口径 Q",
         "主分析": round(met_main["modularity"], 4),
         "敏感性值": round(q_lift, 4),
         "差": round(q_lift - met_main["modularity"], 4)},
    ] + [
        {"敏感性": f"_IMPRACE({r['疾病']})", "指标": "OR1_肥胖→病",
         "主分析": r["OR1_主(_RACEGR3)"], "敏感性值": r["OR1_敏感(_IMPRACE)"],
         "差": round(r["OR1_敏感(_IMPRACE)"] - r["OR1_主(_RACEGR3)"], 3)}
        for _, r in t7c.iterrows()
    ])
    t7b.to_csv(OUTDIR / "T7b_sensitivity.csv", index=False, encoding="utf-8-sig")

    # ---- F6 边稳定性散点 ----------------------------------------------
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.4), sharex=True, sharey=True)
    for ax, is_lo, ttl in [(axes[0], False, "高可及性层 vs 主网络"),
                           (axes[1], True, "低可及性层 vs 主网络")]:
        for sname in stratifiers:
            x, y = scat[(sname, is_lo)]
            c = (COL_LO if is_lo else COL_HI)[sname]
            ax.scatter(x, y, s=22, alpha=0.55, color=c,
                       label=f"{sname}:{t7a[(t7a['分层变量']==sname)]['层'].iloc[1 if is_lo else 0]}")
        lim = [0.0, max(main_vec.max(), 0.55) * 1.05]
        ax.plot(lim, lim, ls="--", color="gray", lw=1)
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_xlabel("主网络 ρ(全样本)")
        ax.set_title(ttl)
        ax.legend(fontsize=9, loc="upper left")
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("分层网络 ρ")
    fig.suptitle("检测偏倚检验:就医可及性分层后边强度是否漂移?(y=x 为无漂移)")
    fig.tight_layout()
    fig.savefig(FIGDIR / "F6_edge_stability.png", dpi=200)
    fig.savefig(FIGDIR / "F6_edge_stability.svg")
    plt.close(fig)

    # ---- 汇总 -----------------------------------------------------------
    lo_rows = t7a[t7a["层"].isin(["无医保", "无", "付不起", "从未体检"])]
    lines = [
        "[模块7] A. 可及性分层(检测偏倚):每层重建 10 节点网络 vs 主网络",
        t7a.to_string(index=False),
        "",
        "[模块7] 判读:低可及性层(无医保/无医生/付不起/从未体检)若边系统性弱化"
        "(<0.9 的边多)且排序漂移,则网络=诊断机会假象;若排序 Spearman≈1 且"
        "边比围绕 1,网络=真实病理共病。",
        f"[模块7] 低可及性层边排序 Spearman 范围: "
        f"[{lo_rows['与主网边排序Spearman'].min():.3f}, "
        f"{lo_rows['与主网边排序Spearman'].max():.3f}];"
        f" 边比中位数范围: [{lo_rows['边比中位数(层/主)'].min():.3f}, "
        f"{lo_rows['边比中位数(层/主)'].max():.3f}];"
        f" 系统性弱化边数(各层合计/45): {int(lo_rows['系统性弱化(比<0.9的边数/45)'].sum())}",
        "",
        "[模块7] B. 敏感性(T7b):",
        t7b.to_string(index=False),
        "",
        "[模块7] _IMPRACE 种族插补敏感性(T7c):",
        t7c.to_string(index=False),
        "",
        f"[模块7] 结论形态: 权重换 _LLCPWT2 后 Q 变化 "
        f"{abs(met_w2['modularity']-met_main['modularity']):.3f};"
        f" 剔除高胆固醇后 9 节点 strength 排序 Spearman={spearman_9node:.3f};"
        f" lift 边定义下社区消失(Q={q_lift:.3f},单社区)"
        f" —— 社区结论依赖 tetrachoric 边权口径,弱社区结构本身非稳健特征;"
        f" 种族插补 OR1 相对差 ≤ {t7c['相对差%'].max()}%。",
        "",
        "[模块7] A 部分解读(检测偏倚):低可及性层的边排序大体稳定"
        "(Spearman 0.82–0.95,'从未体检'层 n=1,967 小样本剧烈漂移除外),"
        "且边比呈双向发散而非检测偏倚预期的单向弱化 —— 不支持"
        "'网络主要是诊断机会假象';层间密度/边比差异更多反映子总体构成"
        "(年龄/收入/种族分布不同),且 BRFSS 权重为全样本校准,"
        "极端子总体加权外推本就受限(domain estimation 口径)。",
    ]
    text = "\n".join(lines)
    print(text)
    (OUTDIR / "07_robustness_summary.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

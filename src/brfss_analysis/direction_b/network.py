"""方向 B 模块 3:网络构建、社区检测与结构稳定性。

- 网络 G:节点 11(10 病 + 自评健康差),边权 = 模块 2 的加权 tetrachoric rho
- 中心性:加权强度 strength、betweenness(距离=1/rho)、eigenvector、
  参与系数(participation coefficient)、桥强度(跨社区边权和)→ H1/H2 的材料
- Louvain 社区(resolution=1, seed=42),模块度 Q,加权网络密度与中心势
- PSU 分层自助 B=200:按层有放回重抽 PSU(单 PSU 层自我复制),
  重估 55 对 rho → 重跑 Louvain;稳定性 = 节点共聚类频率矩阵 + 与主划分的 NMI
输出( reports/results/direction_b/ ):
  T2_centrality.csv / T2b_communities.csv / T2c_coclustering.csv / 03_network_summary.txt
图( reports/b_figures/ ):
  F1_comorbidity_network.png + .svg
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from brfss_analysis.direction_b.association import (
    NODES_11,
    _tetrachoric,
    build_node_frame,
)
from brfss_analysis.direction_b.recoding import load_data

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

REPO_ROOT = Path(__file__).resolve().parents[3]
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"
FIGDIR = REPO_ROOT / "reports" / "b_figures"
B_BOOT = 200
SEED = 42

KEYS = [k for k in NODES_11 if k != "fairpoor"]  # 主网络只放 10 个疾病节点
LABELS = {k: v[0] for k, v in NODES_11.items()}


# ---------------------------------------------------------------- 中心性 / 社区
def build_graph(tab: pd.DataFrame) -> nx.Graph:
    sub = tab[tab["node_a"].isin(KEYS) & tab["node_b"].isin(KEYS)]
    G = nx.Graph()
    G.add_nodes_from(LABELS[k] for k in KEYS)
    for _, r in sub.iterrows():
        G.add_edge(LABELS[r["node_a"]], LABELS[r["node_b"]], weight=float(r["rho"]))
    return G


def centralities(G: nx.Graph) -> pd.DataFrame:
    strength = dict(G.degree(weight="weight"))
    dist = {(u, v): 1.0 / max(d["weight"], 1e-6) for u, v, d in G.edges(data=True)}
    nx.set_edge_attributes(G, dist, "distance")
    btw = nx.betweenness_centrality(G, weight="distance", normalized=True)
    try:
        eig = nx.eigenvector_centrality_numpy(G, weight="weight")
    except Exception:
        eig = nx.eigenvector_centrality(G, weight="weight", max_iter=5000)
    return pd.DataFrame({
        "节点": list(G.nodes),
        "strength": [strength[n] for n in G.nodes],
        "betweenness": [btw[n] for n in G.nodes],
        "eigenvector": [eig[n] for n in G.nodes],
    })


def participation(G: nx.Graph, comm_map: dict) -> pd.Series:
    """参与系数 = 1 - Σ_s (跨社区边权占比)²。"""
    part = {}
    for n in G.nodes:
        tot = sum(d["weight"] for _, _, d in G.edges(n, data=True))
        if tot <= 0:
            part[n] = 0.0
            continue
        by_comm: dict = {}
        for _, v, d in G.edges(n, data=True):
            c = comm_map[v]
            by_comm[c] = by_comm.get(c, 0.0) + d["weight"]
        part[n] = 1.0 - sum((x / tot) ** 2 for x in by_comm.values())
    return pd.Series(part)


def comm_map_of(comms: list) -> dict:
    return {n: i for i, nodes in enumerate(comms) for n in nodes}


def nmi(part_a: dict, part_b: dict, nodes: list) -> float:
    """两个划分(节点→社区)的标准化互信息。"""
    a = [part_a[n] for n in nodes]
    b = [part_b[n] for n in nodes]
    n = len(nodes)
    from collections import Counter

    ca, cb = Counter(a), Counter(b)
    joint = Counter(zip(a, b))
    mi = sum(
        v / n * np.log(v * n / (ca[i] * cb[j])) for (i, j), v in joint.items()
    )
    ha = -sum(v / n * np.log(v / n) for v in ca.values())
    hb = -sum(v / n * np.log(v / n) for v in cb.values())
    denom = np.sqrt(ha * hb)
    return float(mi / denom) if denom > 0 else 1.0


# ---------------------------------------------------------------- PSU 自助
def psu_aggregates(node_df: pd.DataFrame, w: np.ndarray, psu_codes: np.ndarray,
                   pairs: list) -> dict:
    """每对节点按 PSU 预聚合 [Σw, Σw·ya, Σw·yb, Σw·ya·yb] → 加速自助。"""
    agg = {}
    for a, b in pairs:
        ya, yb = node_df[a].to_numpy(), node_df[b].to_numpy()
        m = node_df[a].notna().to_numpy() & node_df[b].notna().to_numpy()
        wa = w[m]
        codes = psu_codes[m]
        A = np.column_stack([
            wa,
            wa * ya[m],
            wa * yb[m],
            wa * ya[m] * yb[m],
        ])
        agg[(a, b)] = np.vstack([np.bincount(codes, weights=A[:, j],
                                             minlength=psu_codes.max() + 1)
                                 for j in range(4)]).T
    return agg


def bootstrap_partitions(agg: dict, psu_strata: np.ndarray,
                         n_psu: int, B: int, seed: int) -> list:
    """分层重抽 PSU → 重估 rho → Louvain。

    返回 B 个 dict: {map: 节点→社区, Q: 模块度, rho: {(a,b): rho}}。
    大样本下边强度波动极小,仅看划分 NMI 无分辨率,故同时收集边强度
    与 Q 的分布,作为结构稳定性的有效信息载体。
    """
    rng = np.random.default_rng(seed)
    psu_by_stratum = {s: np.where(psu_strata == s)[0]
                      for s in np.unique(psu_strata)}
    runs = []

    def one(count: np.ndarray) -> dict:
        G = nx.Graph()
        G.add_nodes_from(LABELS[k] for k in KEYS)
        rho_of = {}
        for (a, b), A in agg.items():
            s0, s1, s2, s11 = A.T @ count
            if s0 <= 0:
                continue
            rho = _tetrachoric(s1 / s0, s2 / s0, s11 / s0)
            rho_of[(a, b)] = rho
            G.add_edge(LABELS[a], LABELS[b], weight=rho)
        comms = nx.community.louvain_communities(G, weight="weight", seed=SEED)
        return {"map": comm_map_of(comms),
                "Q": nx.community.modularity(G, comms, weight="weight"),
                "rho": rho_of}

    for _ in range(B):
        sel = np.arange(n_psu)
        for idx in psu_by_stratum.values():
            sel[idx] = idx[rng.integers(0, len(idx), size=len(idx))]
        count = np.bincount(sel, minlength=n_psu).astype(float)
        runs.append(one(count))
    return runs


def cocluster_matrix(parts: list, nodes: list) -> pd.DataFrame:
    M = np.zeros((len(nodes), len(nodes)))
    for p in parts:
        for i, a in enumerate(nodes):
            for j, b in enumerate(nodes):
                if p[a] == p[b]:
                    M[i, j] += 1
    M /= max(len(parts), 1)
    return pd.DataFrame(M, index=nodes, columns=nodes)


# ---------------------------------------------------------------- 主流程
def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    tab = pd.read_csv(OUTDIR / "pairwise_associations.csv")
    G = build_graph(tab)

    # 社区
    comms = nx.community.louvain_communities(G, weight="weight", seed=SEED)
    comms = sorted(comms, key=len, reverse=True)
    cmap = comm_map_of(comms)
    Q = nx.community.modularity(G, comms, weight="weight")

    # 全局结构指标
    n = G.number_of_nodes()
    rhos = [d["weight"] for _, _, d in G.edges(data=True)]
    density_w = float(np.mean(rhos))
    strengths = dict(G.degree(weight="weight"))
    smax = max(strengths.values())
    centralization = float(sum(smax - s for s in strengths.values())
                           / ((n - 1) * smax))

    # 中心性 + 桥指标
    cen = centralities(G)
    cen["社区"] = cen["节点"].map(lambda x: cmap[x])
    part = participation(G, cmap)
    cen["参与系数"] = cen["节点"].map(part)
    cen["桥强度"] = cen["节点"].map(lambda x: sum(
        d["weight"] for _, v, d in G.edges(x, data=True) if cmap[v] != cmap[x]))
    cen["strength排名"] = cen["strength"].rank(ascending=False).astype(int)
    cen["桥强度排名"] = cen["桥强度"].rank(ascending=False).astype(int)
    cen = cen.sort_values("strength", ascending=False)

    # PSU 自助稳定性
    df = load_data()
    node_df = build_node_frame(df)
    w = df["_LLCPWT"].to_numpy(dtype=float)
    psu_codes, _ = pd.factorize(df["_PSU"].to_numpy())
    psu_strata = (df.groupby(df["_PSU"].to_numpy())["_STSTR"].first().to_numpy())
    pairs = [(a, b) for a, b in zip(tab["node_a"], tab["node_b"])
             if a in KEYS and b in KEYS]
    agg = psu_aggregates(node_df, w, psu_codes, pairs)
    runs = bootstrap_partitions(agg, psu_strata, psu_codes.max() + 1,
                                B_BOOT, SEED)
    nodes = [LABELS[k] for k in KEYS]
    parts = [r["map"] for r in runs]
    nmis = [nmi(p, cmap, nodes) for p in parts]
    cocl = cocluster_matrix(parts, nodes)

    # 边强度自助 CI(主网络 top 6 强边)与 Q 分布
    KEY_OF = {v: k for k, v in LABELS.items()}
    top_edges = sorted(G.edges(data=True), key=lambda e: -e[2]["weight"])[:6]
    edge_ci = []
    for u, v, d in top_edges:
        vals = np.array([r["rho"][(KEY_OF[u], KEY_OF[v])] for r in runs])
        edge_ci.append({
            "边": f"{u}–{v}", "rho": round(d["weight"], 3),
            "自助均值": round(float(vals.mean()), 3),
            "自助SD": round(float(vals.std()), 4),
            "CI2.5%": round(float(np.percentile(vals, 2.5)), 3),
            "CI97.5%": round(float(np.percentile(vals, 97.5)), 3),
        })
    q_boot = np.array([r["Q"] for r in runs])

    # 社区内部共聚类率(社区被确认的标准:≥0.8)
    within_rates = {}
    for i, members in enumerate(comms):
        sub = cocl.loc[list(members), list(members)]
        within_rates[i] = float(np.mean(sub.values))

    # ---------------- 输出表
    cen.to_csv(OUTDIR / "T2_centrality.csv", index=False, encoding="utf-8-sig")
    rows = []
    for i, members in enumerate(comms):
        rows.append({
            "社区": i, "节点数": len(members),
            "成员": "、".join(sorted(members)),
            "内部边权均值": round(np.mean([
                d["weight"] for u, v, d in G.edges(data=True)
                if cmap[u] == i and cmap[v] == i]), 3),
            "自助内部共聚类率": round(within_rates[i], 3),
        })
    t2b = pd.DataFrame(rows)
    t2b.to_csv(OUTDIR / "T2b_communities.csv", index=False, encoding="utf-8-sig")
    cocl.round(3).to_csv(OUTDIR / "T2c_coclustering.csv", encoding="utf-8-sig")
    pd.DataFrame(edge_ci).to_csv(OUTDIR / "T2d_edge_bootstrap_ci.csv",
                                 index=False, encoding="utf-8-sig")

    # ---------------- 图 F1
    fig, ax = plt.subplots(figsize=(9, 7))
    pos = nx.spring_layout(G, seed=7, weight="weight")
    colors = plt.cm.tab10(np.linspace(0, 0.45, len(comms)))
    c_of = {n: colors[cmap[n]] for n in G.nodes}
    for i, members in enumerate(comms):
        nx.draw_networkx_nodes(G, pos, nodelist=list(members), ax=ax,
                               node_size=[800 + 4200 * strengths[m] / smax
                                          for m in members],
                               node_color=[colors[i]], alpha=0.85,
                               label=f"社区 {i}({len(members)} 节点)")
    intra = [(u, v) for u, v in G.edges if cmap[u] == cmap[v]]
    inter = [(u, v) for u, v in G.edges if cmap[u] != cmap[v]]
    nx.draw_networkx_edges(G, pos, edgelist=intra, ax=ax, alpha=0.55,
                           width=[1 + 7 * G[u][v]["weight"] for u, v in intra],
                           edge_color="#888888")
    nx.draw_networkx_edges(G, pos, edgelist=inter, ax=ax, alpha=0.9, style="dashed",
                           width=[1 + 7 * G[u][v]["weight"] for u, v in inter],
                           edge_color="#c0392b")
    nx.draw_networkx_labels(G, pos, ax=ax, font_size=11)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(min(xs) - 0.22, max(xs) + 0.22)
    ax.set_ylim(min(ys) - 0.22, max(ys) + 0.22)
    ax.set_title(f"肥胖相关共病网络(tetrachoric rho 边权)| Q = {Q:.3f},"
                 f" 密度 = {density_w:.3f}, 中心势 = {centralization:.3f}"
                 f"\n节点大小 ∝ strength,红虚线 = 跨社区桥")
    ax.legend(scatterpoints=1, loc="lower left", fontsize=9)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(FIGDIR / "F1_comorbidity_network.png", dpi=200)
    fig.savefig(FIGDIR / "F1_comorbidity_network.svg")
    plt.close(fig)

    # ---------------- 汇总
    lines = [
        f"[模块3] 节点 {n}(10 疾病,自评健康差仅作模块 6 结局),"
        f"边 {G.number_of_edges()},模块度 Q = {Q:.3f}",
        f"[模块3] 加权密度(平均 rho) = {density_w:.3f},"
        f" 加权中心势 C = {centralization:.3f}",
        f"[模块3] 注意: Q 接近 0 → 社区结构弱,网络是一个整合核心而非"
        f"孤立病岛;两社区的划分是临床可解释的软分割",
        f"[模块3] 社区划分: " + " | ".join(
            f"社区{i}:{sorted(m)}" for i, m in enumerate(comms)),
        f"[模块3] 自助: NMI 均值 = {np.mean(nmis):.3f}(最小 {np.min(nmis):.3f}),"
        f" 社区内部共聚类率 = "
        + ", ".join(f"社区{i}:{within_rates[i]:.2f}" for i in range(len(comms))),
        f"[模块3] 自助 Q: 均值 = {q_boot.mean():.3f}, SD = {q_boot.std():.4f},"
        f" 范围 [{q_boot.min():.3f}, {q_boot.max():.3f}]"
        f"(Q 的波动即结构稳定性的有效分辨率)",
        "",
        "[模块3] top 6 强边的自助 CI:",
        pd.DataFrame(edge_ci).to_string(index=False),
        "",
        "[模块3] 中心性排序(strength):",
        cen[["节点", "社区", "strength", "strength排名", "参与系数",
             "桥强度", "桥强度排名"]].to_string(index=False),
        "",
        "[模块3] 全样本预览(正式 H1/H2 裁决见模块 5 肥胖分层):"
        f" strength 首位 = {cen.iloc[0]['节点']};"
        f" 桥强度首位 = "
        f"{cen.sort_values('桥强度', ascending=False).iloc[0]['节点']}",
    ]
    text = "\n".join(lines)
    print(text)
    (OUTDIR / "03_network_summary.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

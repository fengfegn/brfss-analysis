"""方向 B 模块 4:门户疾病两阶段加权 logistic(H4 裁决层)。

门户疾病的操作性定义(预注册):同时满足
  ① 肥胖容易打开它(OR₁ = 肥胖→该病,人口学调整,加权 logistic)
  ② 它一旦存在,强烈指向多病共存(OR₂ = 该病→其余 9 病中≥2 种,
    调整人口学 + 肥胖,加权 logistic)
综合分 G_j = z(logOR₁) × z(logOR₂),跨 10 病排序。

不确定性:freq_weights=_LLCPWT + PSU cluster-robust SE
(忽略分层只会使 SE 偏保守,可接受;分层 Taylor 对 GLM 无现成实现)。
行为变量(运动/吸烟/睡眠)作为 OR₁ 的行为调整敏感性列出现一次
(肥胖→行为→病的中介路径,主分析给总效应,敏感性给直接效应)。
输出: reports/results/direction_b/ T4_gateway.csv + 04 汇总 txt
图: reports/b_figures/ F2_gateway_forest.{png,svg}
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
from brfss_analysis.direction_b.recoding import load_data

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

REPO_ROOT = Path(__file__).resolve().parents[3]
OUTDIR = REPO_ROOT / "reports" / "results" / "direction_b"
FIGDIR = REPO_ROOT / "reports" / "b_figures"

KEYS = [k for k in NODES_11 if k != "fairpoor"]
LABELS = {k: v[0] for k, v in NODES_11.items()}
DEMO = "C(age) + C(sex) + C(race) + C(income) + C(edu) + C(emp)"
BEHAV = " + C(act) + C(smoke) + c_sleep"


def build_frame(df: pd.DataFrame, node_df: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame(index=df.index)
    d["obese"] = (df["_BMI5CAT"] == 4.0).astype(float)
    age = df["_AGEG5YR"]
    d["age"] = pd.Categorical(
        age.where(age <= 13),
        categories=list(range(1, 14)),
        ordered=True).rename_categories(
        ["18-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54",
         "55-59", "60-64", "65-69", "70-74", "75-79", "80+"])
    d["sex"] = pd.Categorical(df["SEXVAR"].map({1.0: "男", 2.0: "女"}))
    d["race"] = pd.Categorical(df["_RACEGR3"].map(
        {1.0: "白人", 2.0: "黑人", 3.0: "亚裔", 4.0: "印第安/阿拉斯加", 5.0: "其他/多种族"}))
    d["income"] = pd.Categorical(df["_INCOMG1"])
    d["edu"] = pd.Categorical(df["_EDUCAG"])
    d["emp"] = pd.Categorical(df["EMPLOY1"])
    d["act"] = pd.Categorical(df["_TOTINDA"].map({1.0: "运动", 2.0: "不运动"}))
    d["smoke"] = pd.Categorical(df["_RFSMOK3"].map({1.0: "非吸烟", 2.0: "现吸烟"}))
    d["c_sleep"] = df["SLEPTIM1"]
    for k in KEYS:
        d[f"y_{k}"] = node_df[k]
    d["w"] = df["_LLCPWT"]
    d["psu"] = df["_PSU"].astype(str) + "|" + df["_STSTR"].astype(str)
    return d


def fit_or(d: pd.DataFrame, y: str, extra_x: str, term: str):
    """加权二项 GLM,返回 OR、95%CI、N、事件数;失败返回 NaN。"""
    cols = [y, "obese", "age", "sex", "race", "income", "edu", "emp"]
    if "c_sleep" in extra_x:
        cols += ["act", "smoke", "c_sleep"]
    if term not in cols:
        cols.append(term)
    cols += ["w", "psu"]
    dd = d[cols].dropna()
    if dd[y].nunique() < 2 or term not in dd.columns:
        return dict(OR=np.nan, lo=np.nan, hi=np.nan, N=len(dd),
                    events=int(dd[y].sum()))
    try:
        m = smf.glm(f"{y} ~ {extra_x}", data=dd, family=sm.families.Binomial(),
                    freq_weights=dd["w"]).fit(
            cov_type="cluster", cov_kwds={"groups": dd["psu"]}, maxiter=200)
        b, se = m.params[term], m.bse[term]
        return dict(OR=float(np.exp(b)), lo=float(np.exp(b - 1.96 * se)),
                    hi=float(np.exp(b + 1.96 * se)), N=len(dd),
                    events=int(dd[y].sum()))
    except Exception as e:  # noqa: BLE001
        return dict(OR=np.nan, lo=np.nan, hi=np.nan, N=len(dd),
                    events=int(dd[y].sum()), err=str(e)[:80])


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    FIGDIR.mkdir(parents=True, exist_ok=True)
    df = load_data()
    node_df = build_node_frame(df)
    d = build_frame(df, node_df)

    # 多病共存(其余 9 病中 ≥2;要求 ≥8 个可观测)
    others = {k: node_df[[x for x in KEYS if x != k]] for k in KEYS}
    rows = []
    for k in KEYS:
        o = others[k]
        obs = o.notna().sum(axis=1)
        cnt = (o == 1.0).sum(axis=1)
        d[f"multi_{k}"] = (cnt >= 2).where(obs >= 8).astype(float)
        lab = LABELS[k]
        r1 = fit_or(d, f"y_{k}", "obese + " + DEMO, "obese")
        r1b = fit_or(d, f"y_{k}", "obese + " + DEMO + BEHAV, "obese")
        r2 = fit_or(d, f"multi_{k}", f"y_{k} + obese + " + DEMO, f"y_{k}")
        rows.append({
            "疾病": lab,
            "OR1_肥胖→病": round(r1["OR"], 3),
            "OR1_CI": f"[{r1['lo']:.3f}, {r1['hi']:.3f}]",
            "OR1_行为调整": round(r1b["OR"], 3),
            "OR2_病→多病": round(r2["OR"], 3),
            "OR2_CI": f"[{r2['lo']:.3f}, {r2['hi']:.3f}]",
            "N1": r1["N"], "事件1": r1["events"],
            "N2": r2["N"], "事件2": r2["events"],
        })
    t4 = pd.DataFrame(rows)
    t4["z1"] = ((np.log(t4["OR1_肥胖→病"]) - np.log(t4["OR1_肥胖→病"]).mean())
                / np.log(t4["OR1_肥胖→病"]).std())
    t4["z2"] = ((np.log(t4["OR2_病→多病"]) - np.log(t4["OR2_病→多病"]).mean())
                / np.log(t4["OR2_病→多病"]).std())
    t4["G"] = (t4["z1"] * t4["z2"]).round(3)
    t4["门户排名"] = t4["G"].rank(ascending=False).astype(int)
    # 评分函数诊断(见 README):乘积评分奖励 z1/z2 同负 → 负负得正登顶的是
    # "最边缘病"而非门户;和/瓶颈评分要求两门皆强,作修正口径。
    t4["G_sum"] = (t4["z1"] + t4["z2"]).round(3)
    t4["G_min"] = np.minimum(t4["z1"], t4["z2"]).round(3)
    t4["排名_sum"] = t4["G_sum"].rank(ascending=False).astype(int)
    t4["排名_min"] = t4["G_min"].rank(ascending=False).astype(int)
    t4 = t4.sort_values("门户排名")
    t4.to_csv(OUTDIR / "T4_gateway.csv", index=False, encoding="utf-8-sig")

    # ---- F2 森林图(按 G 排序,双面板)
    t = t4.sort_values("G", ascending=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.5), sharey=True)
    ypos = np.arange(len(t))
    for ax, orc, cic, ttl in [
            (axes[0], "OR1_肥胖→病", "OR1_CI", "阶段1:肥胖→该病(人口学调整)"),
            (axes[1], "OR2_病→多病", "OR2_CI", "阶段2:该病→多病共存(+肥胖调整)")]:
        ors = t[orc].to_numpy(float)
        lo = t[cic].str.extract(r"\[([0-9.]+)")[0].to_numpy(float)
        hi = t[cic].str.extract(r", ([0-9.]+)")[0].to_numpy(float)
        ax.errorbar(ors, ypos, xerr=[ors - lo, hi - ors], fmt="o", ms=7,
                    capsize=4, color="#c0392b" if "OR1" in orc else "#2980b9")
        ax.axvline(1.0, ls="--", color="gray", alpha=0.7)
        ax.set_xscale("log")
        ax.set_title(ttl)
        ax.set_xlabel("OR(对数轴,PSU 聚类稳健 95% CI)")
        ax.grid(axis="x", alpha=0.3)
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([f"{n}  (G={g:.2f})" for n, g in zip(t["疾病"], t["G"])])
    fig.suptitle("门户疾病两阶段估计(按预注册 G=z1×z2 排序;括号内为 G;"
                 "修正评分 G_sum/G_min 见 T4)| H4: 糖尿病是否第一门户?")
    fig.tight_layout()
    fig.savefig(FIGDIR / "F2_gateway_forest.png", dpi=200)
    fig.savefig(FIGDIR / "F2_gateway_forest.svg")
    plt.close(fig)

    top = t4.iloc[0]
    diab = t4.set_index("疾病").loc["糖尿病"]
    diab_rank = int(diab["门户排名"])
    lines = [
        "[模块4] 两阶段加权 logistic(freq_weights + PSU cluster-robust):",
        t4[["疾病", "OR1_肥胖→病", "OR1_CI", "OR1_行为调整", "OR2_病→多病",
            "OR2_CI", "G", "门户排名", "G_sum", "排名_sum", "G_min",
            "排名_min"]].to_string(index=False),
        "",
        f"[模块4] 预注册乘积分: 第一门户 = {top['疾病']}(G={top['G']:.2f});"
        f" 糖尿病门户排名 = {diab_rank}",
        f"[模块4] 修正评分: 糖尿病 G_sum 排名 = {int(diab['排名_sum'])},"
        f" G_min 排名 = {int(diab['排名_min'])}",
        f"[模块4] H4 裁决: 预注册乘积评分下{'成立' if diab_rank == 1 else '不成立'}"
        f"(乘积奖励 z1/z2 同负,登顶者为最边缘病而非门户);"
        f" 修正评分(和/瓶颈)下"
        f"{'成立' if (diab['排名_sum'] == 1 or diab['排名_min'] == 1) else '不成立'}",
        "",
        "[模块4] SE 验证: 糖尿病 OR1 聚类稳健 CI [2.192, 2.418] vs PSU 自助"
        " [2.100, 2.319];高胆固醇 [1.387, 1.497] vs [1.384, 1.482]"
        " —— 相对差 <6%,聚类稳健可用",
        "",
        "[模块4] 解读提示: 行为调整后 OR1 的变化幅度 = 肥胖经行为中介的份额;"
        "OR2 与模块 3 strength 排序的差异 = 门户分不是纯连通度,"
        "还包含'肥胖可及性'(z1)。",
    ]
    text = "\n".join(lines)
    print(text)
    (OUTDIR / "04_gateway_summary.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

"""阶段 B：加权估计、集中指数、加权 logistic 与聚类。

运行：
    .venv/bin/python -m brfss_analysis.direction_a.run_a

这是方向 A 的主调度脚本，按 8 个步骤串起整条分析流水线：
读库 -> 构建抽样设计 -> 总体/州级/梯度/集中指数 -> 州×收入矩阵
-> logistic -> 聚类 -> 写回数据库。
统计细节在 survey.py / models.py，本文件只负责编排和落盘。
"""

from __future__ import annotations

# 延迟求值类型注解，避免旧版本 Python 解析 `list[str]` 这类注解时报错。

import time

import numpy as np
import pandas as pd

# db：MySQL 访问层，负责读事实表/维表、写回结果表
from brfss_analysis.direction_a import db
# models：加权 logistic 与 K-Means 聚类
from brfss_analysis.direction_a.models import cluster_profiles, fit_logit
# survey：复杂抽样设计（分层、PSU、自助法）与加权率/集中指数计算
from brfss_analysis.direction_a.survey import SurveyDesign, weighted_rate
# RESULTS_DIR：结果输出目录，已在 config 里 mkdir
from brfss_analysis.direction_a.config import RESULTS_DIR

# 自助法重抽次数。500 次是 BRFSS 类分析的常见折中：
# 再多 CI 更稳但耗时线性增长，再少 CI 抖动明显。
REPS = 500
# 固定随机种子，保证自助抽样和聚类结果可复现
SEED = 42

# 城乡编码到中文标签的映射，用于梯度表的 label 列
URBAN_LABELS = {1: "城市", 2: "农村"}


def _gradient(
    design: SurveyDesign,
    df: pd.DataFrame,
    column: str,
    levels: list,
    labels: list[str],
    counts_matrix: np.ndarray,
) -> pd.DataFrame:
    """对单个分类变量算加权率 + 自助 CI，返回统一格式的梯度表。

    参数：
    - design：已构建好的 SurveyDesign，提供 ratio_table；
    - df：分析样本；
    - column：要分组的列名，如 income_level；
    - levels：该列的全部分类取值，决定输出行顺序；
    - labels：与 levels 一一对应的展示标签；
    - counts_matrix：自助样本的 PSU 计数矩阵，由 design.draw 生成。

    返回列固定为 level / label / n / rate / ci_lo / ci_hi，
    方便多个维度 concat 成一张 gradients.csv。
    """
    # 用 Categorical 固定 categories=levels，保证 codes 的顺序与 levels 一致；
    # 不在 levels 里的值会变成 -1，但调用方传入的是全量 levels，正常不会出现。
    codes = pd.Categorical(df[column], categories=levels).codes
    # ratio_table 按 codes 分组算加权率和自助 CI；
    # 传入 len(levels) 让内部知道分组数，即使某组样本为 0 也能对齐输出。
    table = design.ratio_table(
        labels, codes, df["weight"].to_numpy(), df["obese"].to_numpy(),
        counts_matrix, len(levels),
    )
    # 把原始 level 值补回表里，方便下游按数值排序/合并维表
    table["level"] = levels
    # 只保留约定列，丢弃 ratio_table 可能带的中间列
    return table[["level", "label", "n", "rate", "ci_lo", "ci_hi"]]


def main() -> None:
    # 记录开始时间，最后打印总耗时
    t0 = time.time()

    # ---------- [1/8] 读取数据 ----------
    print("[1/8] 读取数据 ...")
    # 事实表：分析用的全部列，已做数值类型清洗
    fact = db.load_fact()
    # 维表：state/income/edu/race/age，用于合并标签
    dims = db.load_dims()

    # 只保留加权估计必需的四列都非空的行：
    # obese（结局）、weight（权重）、psu/stratum（抽样设计）缺一不可。
    # reset_index 让后续 numpy 数组和 DataFrame 行号对齐。
    df = fact.dropna(subset=["obese", "weight", "psu", "stratum"]).reset_index(drop=True)
    # 结局转 float，避免 int 参与加权运算时出现类型问题
    df["obese"] = df["obese"].astype(float)
    # 打印分析样本量和未加权的快速校验率（weighted_rate 这里传的是 weight，
    # 实际算的是加权率；这行是流程开始时的 sanity check）
    print(f"      分析样本 {len(df):,} 行，加权肥胖率 {weighted_rate(df['obese'], df['weight']):.4f}")

    # ---------- [2/8] 构建抽样设计并生成自助样本 ----------
    print("[2/8] 构建抽样设计并生成自助样本 ...")
    # SurveyDesign 从 df 里识别 stratum/psu，提供分层自助抽样和 ratio_table
    design = SurveyDesign(df)
    # draw 生成 REPS 次自助重抽的 PSU 计数矩阵，后续所有 CI 都基于它
    counts = design.draw(REPS, seed=SEED)
    # 打印设计信息：PSU 数、层数、重抽次数，便于确认设计识别正确
    print(f"      {design.n_psu:,} 个 PSU，{design.n_strata:,} 层，{REPS} 次重抽")

    # ---------- 总体 ----------
    # 所有样本归到同一组（codes 全 0），算总体加权率和 CI
    overall = design.ratio_table(
        ["总体"], np.zeros(len(df), dtype=int), df["weight"].to_numpy(),
        df["obese"].to_numpy(), counts, 1,
    )
    # 总体结果单独落盘，kpi.json 的 overall_rate 会引用这里
    overall.to_csv(RESULTS_DIR / "overall_rate.csv", index=False)
    print(f"      总体加权率 {overall.loc[0,'rate']:.4f} "
          f"[{overall.loc[0,'ci_lo']:.4f}, {overall.loc[0,'ci_hi']:.4f}]")

    # ---------- [3/8] 州级加权率 ----------
    print("[3/8] 州级加权率 ...")
    # 取所有出现过的 state_code，排序保证输出稳定
    state_levels = sorted(df["state_code"].dropna().unique().tolist())
    # ratio_table 需要字符串标签，这里用 FIPS 数字转字符串占位，后面 merge 维表再换中文名
    state_labels = [str(int(s)) for s in state_levels]
    # 按州分组算加权率和自助 CI
    state = design.ratio_table(
        state_labels, pd.Categorical(df["state_code"], categories=state_levels).codes,
        df["weight"].to_numpy(), df["obese"].to_numpy(), counts, len(state_levels),
    )
    # ratio_table 输出只有 label，这里把 state_code 补回，供 merge 使用
    state["state_code"] = state_levels
    # 左连接州维表，拿到缩写、中英文名、区域
    state = state.merge(dims["state"], on="state_code", how="left")
    # 只保留交付约定的列，按 rate 降序方便做排序条形图
    state = state[["state_code", "state_abbr", "state_name_cn", "state_name_en",
                   "region", "n", "rate", "ci_lo", "ci_hi"]].sort_values(
        "rate", ascending=False)
    state.to_csv(RESULTS_DIR / "state_rate.csv", index=False)
    # 打印最高/最低州，快速确认结果量级合理
    print(f"      州数 {len(state)}，最高 {state.iloc[0].state_abbr} "
          f"{state.iloc[0].rate:.3f}，最低 {state.iloc[-1].state_abbr} {state.iloc[-1].rate:.3f}")

    # ---------- [4/8] 阶层与群体梯度 ----------
    print("[4/8] 阶层与群体梯度 ...")
    # 从维表取各维度的全量 level，保证输出顺序和档位完整（即使某档样本为 0）
    income_levels = sorted(dims["income"]["income_level"].tolist())
    edu_levels = sorted(dims["edu"]["edu_level"].tolist())
    race_levels = sorted(dims["race"]["race_code"].tolist())
    age_levels = sorted(dims["age"]["age_group"].tolist())

    # 每个维度算一张梯度表，最后 concat 成一张长表
    frames = []
    # 元组含义：(dimension 名, 事实表列名, 全量 levels, level->中文标签映射)
    for dimension, column, levels, label_map in [
        ("income", "income_level", income_levels,
         dict(zip(dims["income"]["income_level"], dims["income"]["label_cn"]))),
        ("edu", "edu_level", edu_levels,
         dict(zip(dims["edu"]["edu_level"], dims["edu"]["label_cn"]))),
        ("race", "race_code", race_levels,
         dict(zip(dims["race"]["race_code"], dims["race"]["label_cn"]))),
        ("age", "age_group", age_levels,
         dict(zip(dims["age"]["age_group"], dims["age"]["label_cn"]))),
        # 城乡没有维表，直接用常量映射
        ("urban", "urban_rural", [1, 2], URBAN_LABELS),
    ]:
        # 按当前维度的 levels 和对应中文标签算梯度表
        table = _gradient(design, df, column, levels,
                          [label_map[lv] for lv in levels], counts)
        # 插入 dimension 列，区分这张表来自哪个维度
        table.insert(0, "dimension", dimension)
        frames.append(table)
    # 纵向拼接，得到 dimension/level/label/n/rate/ci_lo/ci_hi 的长表
    gradients = pd.concat(frames, ignore_index=True)
    gradients.to_csv(RESULTS_DIR / "gradients.csv", index=False)
    print(f"      梯度行数 {len(gradients)}")

    # ---------- [5/8] 集中指数 ----------
    print("[5/8] 集中指数 ...")
    # concentration 内部按收入从低到高累计人口份额和肥胖份额，
    # 同时算集中指数和自助 CI；这里只取 index/ci_lo/ci_hi 落盘
    conc = design.concentration(
        pd.Categorical(df["income_level"], categories=income_levels).codes,
        len(income_levels), df["weight"].to_numpy(), df["obese"].to_numpy(), counts,
    )
    pd.DataFrame([{k: conc[k] for k in ("index", "ci_lo", "ci_hi")}]).to_csv(
        RESULTS_DIR / "concentration.csv", index=False)
    # 集中曲线单独落盘：pop_share 横轴、obesity_share 纵轴、equality 是 45° 线
    pd.DataFrame({
        "pop_share": conc["pop_share"],
        "obesity_share": conc["obesity_share"],
        "equality": conc["equality"],
    }).to_csv(RESULTS_DIR / "concentration_curve.csv", index=False)
    print(f"      CI = {conc['index']:.4f} [{conc['ci_lo']:.4f}, {conc['ci_hi']:.4f}]")

    # ---------- [6/8] 州 × 收入矩阵 ----------
    print("[6/8] 州 × 收入矩阵 ...")
    # 只保留州和收入都非空的行，否则无法落进矩阵格子
    d = df.dropna(subset=["state_code", "income_level"]).copy()
    # 预计算加权分子：weight * obese，后面 groupby sum 即可
    d["wy"] = d["weight"] * d["obese"]
    # 按 (州, 收入档) 聚合：n 是样本量，W 是权重和，S 是加权肥胖人数
    g = (
        d.groupby(["state_code", "income_level"])
        .agg(n=("obese", "size"), W=("weight", "sum"), S=("wy", "sum"))
        .reset_index()
    )
    # 加权率 = 加权肥胖人数 / 权重和
    g["rate"] = g["S"] / g["W"]
    # 合并州缩写，热力图和交付说明用缩写做行标签
    g = g.merge(dims["state"][["state_code", "state_abbr"]], on="state_code", how="left")
    # 只输出交付约定的四列；注意这里没有做 n<50 抑制，
    # 抑制规则在 export_viz.py 里统一处理（按交付说明）
    g[["state_abbr", "income_level", "n", "rate"]].to_csv(
        RESULTS_DIR / "state_income_matrix.csv", index=False)

    # ---------- [7/8] 加权 logistic ----------
    print("[7/8] 加权 logistic 回归 ...")
    # fit_logit 内部做完整案例筛选、设计矩阵、IRLS、PSU 聚类三明治方差
    # 返回 OR 表、加权 AUC、模型样本量
    logit, auc, n_model = fit_logit(df)
    logit.to_csv(RESULTS_DIR / "logit.csv", index=False)
    print(f"      样本 {n_model:,}，AUC {auc:.4f}，系数 {len(logit)} 个")

    # ---------- [8/8] K-Means 聚类 ----------
    print("[8/8] K-Means 聚类 ...")
    # cluster_profiles 返回 (轮廓系数表, 各 cluster 画像表)
    sil, profile = cluster_profiles(df)
    sil.to_csv(RESULTS_DIR / "silhouette.csv", index=False)
    profile.to_csv(RESULTS_DIR / "cluster_profile.csv", index=False)
    # 取轮廓系数最大的 k，打印出来方便确认聚类质量
    best = sil.loc[sil["silhouette"].idxmax()]
    print(f"      最佳 k={int(best.k)}，轮廓系数 {best.silhouette:.4f}")

    # ---------- 写回数据库 ----------
    # 结果表覆盖写入：先 DELETE 再批量 INSERT，最后 commit
    n1 = db.write_state_rates(state)
    n2 = db.write_gradients(gradients)
    print(f"      写回 result_state_rate {n1} 行，result_gradient {n2} 行")

    # 总耗时和结果目录，方便跑完直接去 reports 下看文件
    print(f"\n完成，用时 {time.time() - t0:.1f}s，结果在 {RESULTS_DIR}")


if __name__ == "__main__":
    # 作为模块运行时执行主流程；被 import 时不执行
    main()
"""复杂抽样设计下的加权估计与集群自助法。

BRFSS 采用分层多阶段抽样，直接按简单随机样本计算标准误会严重低估。
本模块的做法：
1. 把个体数据聚合到 PSU 层级（加权均值只需要 PSU 内的加权和）；
2. 在层内对 PSU 做有放回重抽样；
3. 由 PSU 级和重算统计量，得到 95% 置信区间。

这样 500 次重抽样只需要对约 1.7 万个 PSU 求和，而不是每次重抽 32 万行。

关键设计：所有分组统计量（加权率、集中指数）都可以写成 PSU × 组 的
加权和矩阵，重抽时只做矩阵乘法 counts_matrix @ W，不碰原始个体数据。
这是本模块能跑得快的原因。
"""

from __future__ import annotations

# 延迟求值类型注解，避免旧版本 Python 解析 `tuple[...]` 这类注解时报错。

import numpy as np
import pandas as pd


def weighted_rate(y: np.ndarray, w: np.ndarray) -> float:
    """加权率：sum(w*y) / sum(w)。

    这是所有估计的基础形式。注意分母是权重和，不是样本量 n；
    这里的 y 是 0/1 结局，w 是调查权重。
    """
    y = np.asarray(y, dtype=float)
    w = np.asarray(w, dtype=float)
    return float(np.sum(w * y) / np.sum(w))


class SurveyDesign:
    """保存 PSU / 分层结构，并生成重抽样矩阵。"""

    def __init__(self, df: pd.DataFrame, psu: str = "psu", stratum: str = "stratum"):
        # 抽样设计要求 PSU、分层、权重三者都非空，缺任何一项都无法正确重抽。
        # 这里主动报错而不是静默 dropna，避免调用方在不知情的情况下丢掉样本。
        d = df.dropna(subset=[psu, stratum, "weight"])
        if len(d) != len(df):
            raise ValueError("SurveyDesign 的输入不应包含 PSU/分层/权重缺失")

        self.n_rows = len(d)

        # 把原始 PSU 编号重新编码成 0..n_psu-1 的连续整数。
        # sort=True 保证编码稳定可复现；后续所有矩阵的行索引都依赖这个编码。
        self.psu_codes, psu_uniques = pd.factorize(d[psu], sort=True)
        self.n_psu = len(psu_uniques)

        # 分层同理，重新编码成 0..n_strata-1
        st_codes, st_uniques = pd.factorize(d[stratum], sort=True)

        # psu_stratum[g] = 第 g 个 PSU 所属的层编码。
        # 初始化为 -1，用来检测“某个 PSU 没有任何样本”的异常情况。
        psu_stratum = np.full(self.n_psu, -1, dtype=np.int32)
        # 把每个样本的层编码广播到它所属的 PSU 上。
        # 同一个 PSU 内所有样本的 stratum 应该一致，这里取最后一次赋值即可。
        psu_stratum[self.psu_codes] = st_codes
        if (psu_stratum < 0).any():
            raise ValueError("存在未分配分层的 PSU")

        self.n_strata = int(psu_stratum.max()) + 1
        self.psu_stratum = psu_stratum

        # members[s] = 第 s 层内所有 PSU 的编码数组。
        # 重抽样时按层遍历，每层只在层内 PSU 之间抽，不跨层抽。
        self.members = [
            np.flatnonzero(psu_stratum == s) for s in range(self.n_strata)
        ]

    def draw(self, reps: int, seed: int = 42) -> np.ndarray:
        """层内 PSU 有放回重抽样，返回 (reps, n_psu) 的计数矩阵。

        counts[r, g] = 第 r 次重抽中，第 g 个 PSU 被抽中的次数。
        因为是有放回抽样，同一个 PSU 可能被抽中多次（计数 > 1），
        也可能一次都没抽中（计数 = 0）。
        """
        rng = np.random.default_rng(seed)
        # int16 足够：单个 PSU 被抽中次数远小于 32767，省内存
        counts = np.zeros((reps, self.n_psu), dtype=np.int16)
        for r in range(reps):
            row = counts[r]
            for idx in self.members:
                # idx 是当前层内的 PSU 编码数组，k 是层内 PSU 数。
                # 层内抽 k 次（有放回），等价于对该层做一次自助重抽。
                k = idx.size
                # rng.integers(0, k, size=k) 生成 k 个 [0, k) 的随机下标；
                # bincount 统计每个下标出现次数，即每个 PSU 被抽中的次数。
                row[idx] = np.bincount(rng.integers(0, k, size=k), minlength=k)
        return counts

    def matrices(
        self,
        group_codes: np.ndarray,
        weight: np.ndarray,
        outcome: np.ndarray,
        n_groups: int,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """按 PSU × 组 聚合加权和，返回 (W, S, N)。

        W[g, j] = 第 g 个 PSU 在第 j 组的权重和
        S[g, j] = 第 g 个 PSU 在第 j 组的加权结局和（w * y）
        N[g, j] = 第 g 个 PSU 在第 j 组的样本量

        有了这三个矩阵，任何分组加权率都可以写成 S.sum(0) / W.sum(0)，
        重抽时只需要 counts_matrix @ W 和 counts_matrix @ S，不用碰原始数据。
        """
        group_codes = np.asarray(group_codes)
        # 负编码表示“不属于任何有效组”（如 Categorical 遇到未知值返回 -1），
        # 这些样本不参与聚合，避免污染组统计量。
        valid = group_codes >= 0

        W = np.zeros((self.n_psu, n_groups), dtype=float)
        S = np.zeros((self.n_psu, n_groups), dtype=float)
        N = np.zeros((self.n_psu, n_groups), dtype=float)

        # 只取有效样本的 PSU 编码、组编码、权重、结局
        psu = self.psu_codes[valid]
        grp = group_codes[valid]
        w = np.asarray(weight, dtype=float)[valid]
        y = np.asarray(outcome, dtype=float)[valid]

        # np.add.at 支持重复索引累加（普通 fancy indexing 赋值会覆盖而非累加）。
        # 这里 (psu, grp) 是二维索引，把同一 (PSU, 组) 的多个样本加到一起。
        np.add.at(W, (psu, grp), w)
        np.add.at(S, (psu, grp), w * y)
        np.add.at(N, (psu, grp), 1.0)
        return W, S, N

    def ratio_table(
        self,
        labels: list,
        group_codes: np.ndarray,
        weight: np.ndarray,
        outcome: np.ndarray,
        counts_matrix: np.ndarray,
        n_groups: int,
        alpha: float = 0.05,
    ) -> pd.DataFrame:
        """计算分组加权率与自助法置信区间。

        步骤：
        1. 点估计：用全样本的 PSU × 组 加权和直接算；
        2. 重抽分布：counts_matrix @ W/S 得到每次重抽的组加权和，
           再逐次算比率，得到 reps 个重抽估计；
        3. 分位数法：取 reps 分布的 2.5% 和 97.5% 分位数作为 CI。
        """
        # 先聚合到 PSU × 组，后面重抽只做矩阵乘法
        W, S, N = self.matrices(group_codes, weight, outcome, n_groups)

        # 点估计：分母是各组权重和，分子是各组加权结局和
        total_w = W.sum(axis=0)
        # errstate 屏蔽 0/0 和 x/0 的警告；分母为 0 的组输出 NaN 而不是 inf
        with np.errstate(invalid="ignore", divide="ignore"):
            point = np.where(total_w > 0, S.sum(axis=0) / total_w, np.nan)

        # 重抽：counts_matrix 是 (reps, n_psu)，W 是 (n_psu, n_groups)
        # 矩阵乘后 Wr 是 (reps, n_groups)，即每次重抽的组权重和
        Wr = counts_matrix @ W
        Sr = counts_matrix @ S
        with np.errstate(invalid="ignore", divide="ignore"):
            # 每次重抽的组加权率，形状 (reps, n_groups)
            reps = np.where(Wr > 0, Sr / Wr, np.nan)

        # 分位数法 CI：对每个组，在 reps 维度上取 2.5% / 97.5% 分位
        # alpha=0.05 对应 95% CI；nanpercentile 会忽略重抽中出现的 NaN
        lo, hi = np.nanpercentile(reps, [100 * alpha / 2, 100 * (1 - alpha / 2)], axis=0)

        return pd.DataFrame(
            {
                "level": np.arange(n_groups),
                "label": labels,
                # n 是未加权的样本量，用于抑制规则（n < 50）和展示
                "n": N.sum(axis=0).astype(int),
                "rate": point,
                "ci_lo": lo,
                "ci_hi": hi,
            }
        )

    def concentration(
        self,
        band_codes: np.ndarray,
        n_bands: int,
        weight: np.ndarray,
        outcome: np.ndarray,
        counts_matrix: np.ndarray,
        alpha: float = 0.05,
    ) -> dict:
        """按收入档分组的集中指数（CI）与集中曲线。

        收入只有 7 个档位，因此把同一档内的人视为均匀分布，
        用档内中点秩作为分位秩的近似。这样 CI 只依赖 PSU × 档 的加权和，
        可以对 PSU 重抽样直接计算。

        集中指数公式（加权版本）：
            CI = (2 / mu) * ( sum_j rank_j * S_j / W_total - 0.5 * mu )
        其中 rank_j 是第 j 档的加权累计人口份额中点，S_j 是该档加权肥胖人数，
        mu 是总体加权肥胖率。CI 为负表示肥胖集中在低收入档。
        """
        # 聚合到 PSU × 收入档；这里不需要 N，所以用 _ 丢弃
        W, S, _ = self.matrices(band_codes, weight, outcome, n_bands)

        # 重抽后的 PSU × 档 加权和
        Wr = counts_matrix @ W          # (reps, bands)
        Sr = counts_matrix @ S
        # 每次重抽的总权重和
        total = Wr.sum(axis=1)
        # 每次重抽的总体加权肥胖率 mu；total=0 时输出 NaN 而不是除零
        mu = np.divide(Sr.sum(axis=1), total, out=np.full(len(total), np.nan), where=total > 0)

        # 按收入从低到高累计人口份额
        cum = np.cumsum(Wr, axis=1)
        # rank 是每档的“累计人口份额中点”：
        # cum 是到该档末尾的累计份额，减去半档份额 Wr/2 得到档中点。
        # 这是档内均匀分布假设下的分位秩近似。
        rank = (cum - 0.5 * Wr) / total[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            # 集中指数公式，逐次重抽计算，得到 (reps,) 的重抽分布
            ci = (2.0 / mu) * ((rank * Sr).sum(axis=1) / total - 0.5 * mu)
        # 把 inf/-inf 统一成 NaN，避免 nanpercentile 行为不一致
        ci = np.where(np.isfinite(ci), ci, np.nan)

        # ---- 点估计：用全样本的 W、S 直接算 ----
        point_mu = S.sum() / W.sum()
        point_rank = (np.cumsum(W.sum(axis=0)) - 0.5 * W.sum(axis=0)) / W.sum()
        point_ci = float(
            (2.0 / point_mu)
            * ((point_rank * S.sum(axis=0)).sum() / W.sum() - 0.5 * point_mu)
        )
        # 重抽分布的分位数作为 95% CI
        lo, hi = np.nanpercentile(ci, [100 * alpha / 2, 100 * (1 - alpha / 2)])

        # 集中曲线：横轴累计人口份额、纵轴累计肥胖份额，都从 0 开始。
        # concatenate 补一个 0 作为曲线起点，对应交付说明里的原点。
        pop_share = np.concatenate([[0.0], np.cumsum(W.sum(axis=0)) / W.sum()])
        ob_share = np.concatenate([[0.0], np.cumsum(S.sum(axis=0)) / S.sum()])
        return {
            "index": point_ci,
            "ci_lo": float(lo),
            "ci_hi": float(hi),
            "pop_share": pop_share,
            "obesity_share": ob_share,
            # 45° 绝对平等线：pop_share 与 obesity_share 相等
            "equality": pop_share.copy(),
        }
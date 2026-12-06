"""复杂抽样设计下的加权估计与集群自助法。

BRFSS 采用分层多阶段抽样，直接按简单随机样本计算标准误会严重低估。
本模块的做法：
1. 把个体数据聚合到 PSU 层级（加权均值只需要 PSU 内的加权和）；
2. 在层内对 PSU 做有放回重抽样；
3. 由 PSU 级和重算统计量，得到 95% 置信区间。

这样 500 次重抽样只需要对约 1.7 万个 PSU 求和，而不是每次重抽 32 万行。
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def weighted_rate(y: np.ndarray, w: np.ndarray) -> float:
    y = np.asarray(y, dtype=float)
    w = np.asarray(w, dtype=float)
    return float(np.sum(w * y) / np.sum(w))


class SurveyDesign:
    """保存 PSU / 分层结构，并生成重抽样矩阵。"""

    def __init__(self, df: pd.DataFrame, psu: str = "psu", stratum: str = "stratum"):
        d = df.dropna(subset=[psu, stratum, "weight"])
        if len(d) != len(df):
            raise ValueError("SurveyDesign 的输入不应包含 PSU/分层/权重缺失")
        self.n_rows = len(d)
        self.psu_codes, psu_uniques = pd.factorize(d[psu], sort=True)
        self.n_psu = len(psu_uniques)
        st_codes, st_uniques = pd.factorize(d[stratum], sort=True)

        psu_stratum = np.full(self.n_psu, -1, dtype=np.int32)
        psu_stratum[self.psu_codes] = st_codes
        if (psu_stratum < 0).any():
            raise ValueError("存在未分配分层的 PSU")
        self.n_strata = int(psu_stratum.max()) + 1
        self.psu_stratum = psu_stratum
        self.members = [
            np.flatnonzero(psu_stratum == s) for s in range(self.n_strata)
        ]

    def draw(self, reps: int, seed: int = 42) -> np.ndarray:
        """层内 PSU 有放回重抽样，返回 (reps, n_psu) 的计数矩阵。"""
        rng = np.random.default_rng(seed)
        counts = np.zeros((reps, self.n_psu), dtype=np.int16)
        for r in range(reps):
            row = counts[r]
            for idx in self.members:
                k = idx.size
                row[idx] = np.bincount(rng.integers(0, k, size=k), minlength=k)
        return counts

    def matrices(
        self,
        group_codes: np.ndarray,
        weight: np.ndarray,
        outcome: np.ndarray,
        n_groups: int,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """按 PSU × 组 聚合加权和，返回 (W, S, N)。"""
        group_codes = np.asarray(group_codes)
        valid = group_codes >= 0
        W = np.zeros((self.n_psu, n_groups), dtype=float)
        S = np.zeros((self.n_psu, n_groups), dtype=float)
        N = np.zeros((self.n_psu, n_groups), dtype=float)
        psu = self.psu_codes[valid]
        grp = group_codes[valid]
        w = np.asarray(weight, dtype=float)[valid]
        y = np.asarray(outcome, dtype=float)[valid]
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
        """计算分组加权率与自助法置信区间。"""
        W, S, N = self.matrices(group_codes, weight, outcome, n_groups)
        total_w = W.sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            point = np.where(total_w > 0, S.sum(axis=0) / total_w, np.nan)

        Wr = counts_matrix @ W
        Sr = counts_matrix @ S
        with np.errstate(invalid="ignore", divide="ignore"):
            reps = np.where(Wr > 0, Sr / Wr, np.nan)
        lo, hi = np.nanpercentile(reps, [100 * alpha / 2, 100 * (1 - alpha / 2)], axis=0)

        return pd.DataFrame(
            {
                "level": np.arange(n_groups),
                "label": labels,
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
        """
        W, S, _ = self.matrices(band_codes, weight, outcome, n_bands)
        Wr = counts_matrix @ W          # (reps, bands)
        Sr = counts_matrix @ S
        total = Wr.sum(axis=1)
        mu = np.divide(Sr.sum(axis=1), total, out=np.full(len(total), np.nan), where=total > 0)
        cum = np.cumsum(Wr, axis=1)
        rank = (cum - 0.5 * Wr) / total[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            ci = (2.0 / mu) * ((rank * Sr).sum(axis=1) / total - 0.5 * mu)
        ci = np.where(np.isfinite(ci), ci, np.nan)

        point_mu = S.sum() / W.sum()
        point_rank = (np.cumsum(W.sum(axis=0)) - 0.5 * W.sum(axis=0)) / W.sum()
        point_ci = float(
            (2.0 / point_mu)
            * ((point_rank * S.sum(axis=0)).sum() / W.sum() - 0.5 * point_mu)
        )
        lo, hi = np.nanpercentile(ci, [100 * alpha / 2, 100 * (1 - alpha / 2)])

        pop_share = np.concatenate([[0.0], np.cumsum(W.sum(axis=0)) / W.sum()])
        ob_share = np.concatenate([[0.0], np.cumsum(S.sum(axis=0)) / S.sum()])
        return {
            "index": point_ci,
            "ci_lo": float(lo),
            "ci_hi": float(hi),
            "pop_share": pop_share,
            "obesity_share": ob_share,
            "equality": pop_share.copy(),
        }

"""加权 logistic 回归与 K-Means 聚类。"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from scipy.sparse import csr_matrix

BEHAVIOR_FEATURES = [
    "no_exercise", "current_smoker", "binge_drink",
    "fruit_low", "veg_low", "sleep_hours",
]


def _dummy_block(series: pd.Series, prefix: str) -> pd.DataFrame:
    """以最小取值为参照组生成哑变量。"""
    levels = sorted(series.dropna().unique())
    return pd.DataFrame(
        {f"{prefix}_{int(level)}": (series == level).astype(float) for level in levels[1:]},
        index=series.index,
    )


def build_design(df: pd.DataFrame, state_fe: bool = True) -> tuple[np.ndarray, list[str]]:
    """构造加权 logistic 的设计矩阵（收入以最低档为参照）。"""
    blocks = [
        _dummy_block(df["income_level"], "income"),
        _dummy_block(df["edu_level"], "edu"),
        _dummy_block(df["race_code"], "race"),
        _dummy_block(df["age_group"], "age"),
        _dummy_block(df["sex"], "sex"),
        _dummy_block(df["urban_rural"], "urban"),
    ]
    if state_fe:
        blocks.append(_dummy_block(df["state_code"], "state"))
    X = pd.concat([pd.Series(1.0, index=df.index, name="const"), *blocks], axis=1)
    return X.to_numpy(dtype=float), [str(c) for c in X.columns]


def weighted_logit(
    X: np.ndarray, y: np.ndarray, w: np.ndarray, psu_codes: np.ndarray | None = None,
    max_iter: int = 30, tol: float = 1e-8,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """IRLS 求解加权 logistic，返回 (beta, se, 预测概率)。

    psu_codes 不为空时，用按 PSU 聚类的三明治方差估计标准误，
    以反映复杂抽样下的相关性；否则退回模型标准误。
    """
    beta = np.zeros(X.shape[1])
    H = np.eye(X.shape[1])
    for _ in range(max_iter):
        eta = np.clip(X @ beta, -35, 35)
        p = 1.0 / (1.0 + np.exp(-eta))
        v = np.clip(p * (1.0 - p), 1e-10, None)
        W = w * v
        XtW = X.T * W
        H = XtW @ X
        grad = XtW @ (y - p)
        delta = np.linalg.solve(H, grad)
        beta = beta + delta
        if np.max(np.abs(delta)) < tol:
            break
    Hinv = np.linalg.inv(H)
    if psu_codes is None:
        cov = Hinv
    else:
        p = 1.0 / (1.0 + np.exp(-np.clip(X @ beta, -35, 35)))
        score = X * (w * (y - p))[:, None]
        n = X.shape[0]
        n_psu = int(psu_codes.max()) + 1
        G = csr_matrix((np.ones(n), (psu_codes, np.arange(n))), shape=(n_psu, n))
        S = G @ score
        cov = Hinv @ (S.T @ S) @ Hinv
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    eta = np.clip(X @ beta, -35, 35)
    return beta, se, 1.0 / (1.0 + np.exp(-eta))


def weighted_auc(y: np.ndarray, score: np.ndarray, w: np.ndarray) -> float:
    order = np.argsort(score)
    y = y[order]
    w = w[order]
    cum_neg = np.cumsum(w * (1 - y))
    neg_before = cum_neg - w * (1 - y)
    return float(np.sum(w * y * neg_before) / (np.sum(w * y) * np.sum(w * (1 - y))))


def fit_logit(df: pd.DataFrame) -> tuple[pd.DataFrame, float, int]:
    """完整案例加权 logistic，返回 OR 表、AUC、样本量。"""
    cols = ["obese", "weight", "income_level", "edu_level", "race_code",
            "age_group", "sex", "urban_rural", "state_code"]
    d = df.dropna(subset=cols).copy()
    X, names = build_design(d, state_fe=True)
    y = d["obese"].to_numpy(dtype=float)
    w = d["weight"].to_numpy(dtype=float)

    psu_codes = pd.factorize(d["psu"], sort=True)[0]
    beta, se, prob = weighted_logit(X, y, w, psu_codes=psu_codes)
    auc = weighted_auc(y, prob, w)

    z = 1.959963984540054
    table = pd.DataFrame(
        {
            "term": names,
            "coef": beta,
            "se": se,
            "or": np.exp(beta),
            "ci_lo": np.exp(beta - z * se),
            "ci_hi": np.exp(beta + z * se),
        }
    )
    return table, auc, len(d)


def cluster_profiles(df: pd.DataFrame, max_k: int = 10, sample_size: int = 20000):
    """按 6 个行为变量做加权 K-Means，用轮廓系数选 k。"""
    d = df.dropna(subset=BEHAVIOR_FEATURES + ["weight", "obese"]).copy()
    X = d[BEHAVIOR_FEATURES].to_numpy(dtype=float, copy=True)
    # 1/2 编码的风险变量转成 0/1，数值越大风险越高
    for j, name in enumerate(BEHAVIOR_FEATURES):
        if name != "sleep_hours":
            X[:, j] = 2.0 - X[:, j]
    X = StandardScaler().fit_transform(X)
    w = d["weight"].to_numpy(dtype=float)

    rng = np.random.default_rng(42)
    idx = rng.choice(len(d), size=min(sample_size, len(d)), replace=False)
    Xs = X[idx]

    scores = []
    best = None
    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, n_init=3, max_iter=200, random_state=42)
        labels = km.fit_predict(X, sample_weight=w)
        silhouette = silhouette_score(Xs, labels[idx])
        scores.append({"k": k, "silhouette": float(silhouette)})
        if best is None or silhouette > best[1]:
            best = (k, float(silhouette), labels, km)

    k, silhouette, labels, km = best
    d["cluster"] = labels
    rows = []
    total_w = d["weight"].sum()
    for c in range(k):
        g = d[d["cluster"] == c]
        rows.append(
            {
                "cluster": c + 1,
                "n": len(g),
                "weighted_share": float(g["weight"].sum() / total_w),
                "obesity_rate": float(np.average(g["obese"], weights=g["weight"])),
                **{
                    f"mean_{name}": float(np.average(g[name], weights=g["weight"]))
                    for name in BEHAVIOR_FEATURES
                },
            }
        )
    profile = pd.DataFrame(rows).sort_values("obesity_rate", ascending=False)
    profile.insert(1, "silhouette", silhouette)
    return pd.DataFrame(scores), profile

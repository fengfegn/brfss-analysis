"""加权 logistic 回归与 K-Means 聚类。

职责：
- 用 BRFSS 的复杂抽样权重拟合加权 logistic，输出 OR 表；
- 标准误默认按 PSU 聚类（三明治方差），反映分层整群抽样下的相关性；
- 按 6 个行为变量做加权 K-Means，用轮廓系数选 k，输出人群画像。

注意：这是横截面关联分析，OR 不作因果解释。
"""

from __future__ import annotations

# 延迟求值类型注解，避免旧版本 Python 解析 `tuple[...] | None` 这类注解时报错。

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from scipy.sparse import csr_matrix

# 聚类用的 6 个行为/健康变量。
# 其中 5 个是 1/2 编码的风险变量（1=低风险，2=高风险），sleep_hours 是连续变量，
# 所以后面 cluster_profiles 里只对前 5 个做 2-x 翻转，sleep_hours 不动。
BEHAVIOR_FEATURES = [
    "no_exercise", "current_smoker", "binge_drink",
    "fruit_low", "veg_low", "sleep_hours",
]


def _dummy_block(series: pd.Series, prefix: str) -> pd.DataFrame:
    """以最小取值为参照组生成哑变量。

    约定：
    - 参照组是最小 level，不生成列；返回 levels[1:] 对应的 k-1 列，
      这样设计矩阵不会共线（截距 + 全套哑变量会秩亏）。
    - NaN 不进入 levels（dropna），这些行在该 block 上全为 0，
      等价于落在参照组；完整案例筛选在 fit_logit 里统一做。
    - 列名用 f"{prefix}_{int(level)}"，方便 OR 表里直接读。
    """
    levels = sorted(series.dropna().unique())
    return pd.DataFrame(
        {f"{prefix}_{int(level)}": (series == level).astype(float) for level in levels[1:]},
        index=series.index,
    )


def build_design(df: pd.DataFrame, state_fe: bool = True) -> tuple[np.ndarray, list[str]]:
    """构造加权 logistic 的设计矩阵（收入以最低档为参照）。

    - 每个分类变量都走 _dummy_block，参照组是最小 level；
      收入最低档因此成为参照，OR 解释为“相对最低收入档”；
    - state_fe=True 时加州固定效应，吸收州层面不随时间变的差异；
    - 第一列 const 是全 1 截距，和哑变量配合使用；
    - 返回 (X, 列名)，列名用于 OR 表的 term 字段。
    """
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
    # 截距 + 各 block 横向拼接；to_numpy 后交给 numpy 做 IRLS
    X = pd.concat([pd.Series(1.0, index=df.index, name="const"), *blocks], axis=1)
    return X.to_numpy(dtype=float), [str(c) for c in X.columns]


def weighted_logit(
    X: np.ndarray, y: np.ndarray, w: np.ndarray, psu_codes: np.ndarray | None = None,
    max_iter: int = 30, tol: float = 1e-8,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """IRLS 求解加权 logistic，返回 (beta, se, 预测概率)。

    psu_codes 不为空时，用按 PSU 聚类的三明治方差估计标准误，
    以反映复杂抽样下的相关性；否则退回模型标准误。

    数值细节：
    - eta 截断到 [-35, 35]：exp(35) 已接近 float64 上限，再大就溢出；
    - p*(1-p) 截断下限 1e-10：完全分离时 p 会贴 0/1，方差趋 0，H 不可逆；
    - 牛顿步用 solve 而不是显式求逆，数值更稳；H 奇异时会抛 LinAlgError，
      这是有意暴露，不静默回退。
    """
    beta = np.zeros(X.shape[1])
    H = np.eye(X.shape[1])
    for _ in range(max_iter):
        eta = np.clip(X @ beta, -35, 35)
        p = 1.0 / (1.0 + np.exp(-eta))
        # 二项方差 p(1-p)；截断避免完全分离时 H 退化
        v = np.clip(p * (1.0 - p), 1e-10, None)
        W = w * v
        # XtW 是 X^T 乘对角权重 W 的简写；H = X^T W X 是 Fisher 信息/海森矩阵
        XtW = X.T * W
        H = XtW @ X
        grad = XtW @ (y - p)
        # 牛顿步：delta = H^{-1} grad；solve 比 inv(H) @ grad 更稳
        delta = np.linalg.solve(H, grad)
        beta = beta + delta
        if np.max(np.abs(delta)) < tol:
            break

    Hinv = np.linalg.inv(H)
    if psu_codes is None:
        # 模型标准误：cov = H^{-1}
        cov = Hinv
    else:
        # 三明治方差：cov = H^{-1} (Σ_g S_g S_g^T) H^{-1}
        # S_g 是第 g 个 PSU 内所有样本 score 之和，允许 PSU 内相关、PSU 间独立。
        p = 1.0 / (1.0 + np.exp(-np.clip(X @ beta, -35, 35)))
        # 每个样本的 score 向量：X_i * w_i * (y_i - p_i)
        score = X * (w * (y - p))[:, None]
        n = X.shape[0]
        n_psu = int(psu_codes.max()) + 1
        # G 是 PSU 指示矩阵（n_psu × n），G @ score 即按 PSU 求和
        G = csr_matrix((np.ones(n), (psu_codes, np.arange(n))), shape=(n_psu, n))
        S = G @ score
        # 中间项 S^T S 就是 Σ_g S_g S_g^T
        cov = Hinv @ (S.T @ S) @ Hinv

    # 方差数值误差可能出负值，clip 到 0 再开方
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    eta = np.clip(X @ beta, -35, 35)
    return beta, se, 1.0 / (1.0 + np.exp(-eta))


def weighted_auc(y: np.ndarray, score: np.ndarray, w: np.ndarray) -> float:
    """加权 AUC（加权 Mann-Whitney U 统计量）。

    按 score 升序排列后，对每个正样本累加「排在它前面的负样本权重和」，
    再除以正负样本总权重之积。等价于随机取一个正样本和一个负样本，
    正样本得分更高的加权概率。
    """
    order = np.argsort(score)
    y = y[order]
    w = w[order]
    # cum_neg[i] = 前 i 个（含 i）负样本权重和
    cum_neg = np.cumsum(w * (1 - y))
    # 减去自身：只算严格排在当前样本前面的负样本
    neg_before = cum_neg - w * (1 - y)
    return float(np.sum(w * y * neg_before) / (np.sum(w * y) * np.sum(w * (1 - y))))


def fit_logit(df: pd.DataFrame) -> tuple[pd.DataFrame, float, int]:
    """完整案例加权 logistic，返回 OR 表、AUC、样本量。

    - 先 dropna 做完整案例筛选，保证设计矩阵、y、w、psu 行数一致；
    - psu 用 factorize 重新编码成 0..n_psu-1，因为三明治方差要求 PSU 代码
      是连续整数，原始 PSU 可能是任意编号；
    - OR = exp(beta)，95% CI 用正态近似 exp(beta ± 1.96*se)。
    """
    cols = ["obese", "weight", "income_level", "edu_level", "race_code",
            "age_group", "sex", "urban_rural", "state_code"]
    d = df.dropna(subset=cols).copy()
    X, names = build_design(d, state_fe=True)
    y = d["obese"].to_numpy(dtype=float)
    w = d["weight"].to_numpy(dtype=float)

    # sort=True 让 PSU 编码稳定可复现；factorize 返回 (codes, uniques)
    psu_codes = pd.factorize(d["psu"], sort=True)[0]
    beta, se, prob = weighted_logit(X, y, w, psu_codes=psu_codes)
    auc = weighted_auc(y, prob, w)

    # 1.959963984540054 是标准正态 97.5% 分位数，对应 95% 双侧 CI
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
    """按 6 个行为变量做加权 K-Means，用轮廓系数选 k。

    - 完整案例：6 个行为变量 + weight + obese 都不能缺；
    - 1/2 编码的风险变量转成 0/1（2-x），使数值越大风险越高，便于解释均值；
      sleep_hours 是连续变量，不做翻转；
    - StandardScaler 标准化：sleep_hours 的量纲和 0/1 变量差很多，
      不标准化会让距离被 sleep_hours 主导；
    - K-Means 用 sample_weight=w 做加权质心；
    - 轮廓系数在子样本上算：全量 O(n^2) 太慢，20000 条足够稳定比较 k；
    - 选轮廓系数最大的 k，输出每个 cluster 的加权占比、肥胖率和行为均值。
    """
    d = df.dropna(subset=BEHAVIOR_FEATURES + ["weight", "obese"]).copy()
    X = d[BEHAVIOR_FEATURES].to_numpy(dtype=float, copy=True)
    # 1/2 编码的风险变量转成 0/1，数值越大风险越高
    for j, name in enumerate(BEHAVIOR_FEATURES):
        if name != "sleep_hours":
            X[:, j] = 2.0 - X[:, j]
    X = StandardScaler().fit_transform(X)
    w = d["weight"].to_numpy(dtype=float)

    # 固定随机种子，保证轮廓系数比较可复现
    rng = np.random.default_rng(42)
    idx = rng.choice(len(d), size=min(sample_size, len(d)), replace=False)
    Xs = X[idx]

    scores = []
    best = None
    for k in range(2, max_k + 1):
        # n_init=3 控制运行时间；max_iter=200 对行为变量这种低维数据足够
        km = KMeans(n_clusters=k, n_init=3, max_iter=200, random_state=42)
        # 聚类本身用全量加权数据，轮廓系数只在子样本上评估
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
                # 对外展示从 1 开始编号，避免 0 号 cluster 让业务方困惑
                "cluster": c + 1,
                "n": len(g),
                "weighted_share": float(g["weight"].sum() / total_w),
                # 加权肥胖率：cluster 内 obese 的加权均值
                "obesity_rate": float(np.average(g["obese"], weights=g["weight"])),
                # 每个行为变量的加权均值，用于画雷达图/画像表
                **{
                    f"mean_{name}": float(np.average(g[name], weights=g["weight"]))
                    for name in BEHAVIOR_FEATURES
                },
            }
        )
    # 按肥胖率降序排，业务方最关心“哪个 cluster 肥胖率最高”
    profile = pd.DataFrame(rows).sort_values("obesity_rate", ascending=False)
    profile.insert(1, "silhouette", silhouette)
    return pd.DataFrame(scores), profile
# 方向 A：七步分析流程与实现

> 本文只覆盖方向 A 的分析流程。数据由预处理负责人清洗为 `a_data.csv`（355,120 行 × 22 列），
> 分析入口为 `a_data.parquet`；清洗、可视化与报告其他章节不在本文范围内。

## 3. 七步分析流程

每个模块按“做了什么、结果怎么样、得出什么结论”概括，代码后附“为什么这样写”的设计说明。

### 模块 1：接入数据并建立存储

1. **做了什么：**把清洗表导入 MySQL 星型模型（事实表 + 5 张维表 + 2 张结果表），同时转成 Parquet 作为分析入口。
2. **结果怎么样：**事实表 355,120 行；Parquet 从 40.2 MB 压到 5.6 MB，读取从 0.22 秒降到 0.05 秒。
3. **得出什么结论：**列式存储适合反复迭代，关系库负责结构化管理与答辩演示，两条链路并存。

**产出：**`src/storage/schema.sql`、`src/storage/seed.sql`、`a_data.parquet`、`result_state_rate`、`result_gradient`

#### 核心代码摘录与解读

核心代码展示“Parquet 优先、MySQL 兜底”的读取方式，以及转换后的强制校验。

```python
def load_fact() -> pd.DataFrame:
    # 日常迭代走 Parquet：列式读取只需 0.05 秒
    if PARQUET_PATH.exists():
        df = pd.read_parquet(PARQUET_PATH)
    # 没有 Parquet 时回退到 MySQL，保证数据库链路仍可用
    else:
        df = query_df(f"SELECT {cols} FROM fact_obesity")
```

```python
# 写完后立刻回读，防止列顺序错位或缺失值被写成 0
back = pd.read_parquet(PARQUET_PATH)
assert len(back) == len(df)
assert list(back.columns) == list(df.columns)
assert abs(back["weight"].sum() - df["weight"].sum()) < 1e-6
for col in df.columns:
    assert df[col].isna().sum() == back[col].isna().sum()
```

**为什么这样写：**

- Parquet 体积只有 CSV 的 1/7、读取快 4–5 倍，适合每天反复跑分析。
- 保留 MySQL 分支，才不会让“存储与管理”变成只存在于报告里的摆设；答辩时可以现场演示建库。
- 列式存储最容易出的问题是列顺序错位、缺失值被写成 0；回读断言能在转换当场发现。

### 模块 2：估计总体加权率与设计效应

1. **做了什么：**按 `_LLCPWT` 计算总体肥胖率，并用层内 PSU 集群自助法（500 次）估计 95% 置信区间。
2. **结果怎么样：**总体加权肥胖率 **33.33%**，95% CI 33.02%–33.68%。
3. **得出什么结论：**全美约三分之一成人肥胖；区间宽度约 0.7 个百分点，估计精度足够支撑州级比较。

**产出：**`overall_rate.csv`

#### 核心代码摘录与解读

核心代码展示如何把 32 万行压成 PSU 层级，再对 PSU 重抽。

```python
# 按层收集 PSU 编码：重抽只在层内进行，保留 BRFSS 的分层结构
self.members = [np.flatnonzero(psu_stratum == s) for s in range(self.n_strata)]

# 每次重抽：层内抽 k 个 PSU（有放回），bincount 统计每个 PSU 被抽中的次数
for idx in self.members:
    k = idx.size
    row[idx] = np.bincount(rng.integers(0, k, size=k), minlength=k)
```

```python
# 先聚合到 PSU × 组：W 是权重和，S 是加权结局和
np.add.at(W, (psu, grp), w)
np.add.at(S, (psu, grp), w * y)

# 500 次重抽只做一次矩阵乘法，不用重新复制 32 万行
Wr = counts_matrix @ W
Sr = counts_matrix @ S
rates = Sr / Wr
ci = np.nanpercentile(rates, [2.5, 97.5], axis=0)
```

**为什么这样写：**

- 如果每次重抽都复制 32 万行，500 次就是 1.6 亿行，十几分钟起步；聚合到 PSU 后只需几秒。
- 重抽必须在层内进行，否则会破坏 BRFSS 的分层设计，CI 会偏窄。
- 用分位数法而不是正态近似，因为加权率在小组内并不对称，分位数更稳健。

### 模块 3：估计州级差异

1. **做了什么：**对 50 个州级地区分别计算加权肥胖率和自助法 CI，并合并维表得到中文名、缩写和区域。
2. **结果怎么样：**阿拉巴马最高 39.68% [37.71, 41.48]，哥伦比亚特区最低 24.12% [21.67, 26.20]，极差 15.6 个百分点。
3. **得出什么结论：**州际差异明显，但主要由少数高发地区拉动；两端相差约 15.6 个百分点。

**产出：**`state_rate.csv`、`result_state_rate`（数据库 50 行）

#### 核心代码摘录与解读

核心代码展示按州分组、复用同一组自助样本、再合并维表的过程。

```python
# 取所有出现过的州编码并排序，保证输出顺序稳定
state_levels = sorted(df["state_code"].dropna().unique().tolist())

# 用同一份 counts 计算 50 个州的加权率与 CI
state = design.ratio_table(
    state_labels,
    pd.Categorical(df["state_code"], categories=state_levels).codes,
    df["weight"].to_numpy(), df["obese"].to_numpy(),
    counts, len(state_levels),
)

# 补回 state_code 后左连接维表，得到缩写、中英文名和区域
state["state_code"] = state_levels
state = state.merge(dims["state"], on="state_code", how="left")
```

**为什么这样写：**

- 50 个州共用同一组 `counts`，既省时间，也保证州级 CI 与总体 CI 基于同一套重抽样本。
- 用 `Categorical` 固定 `categories`，避免某州样本为 0 时输出行数错位。
- 州名不硬编码在分析脚本里，而是从维表 JOIN 出来，改中文名不用动代码。

### 模块 4：估计阶层与群体梯度

1. **做了什么：**对收入、教育、种族、年龄、城乡五个维度分别计算加权率和 CI，统一成一张梯度表。
2. **结果怎么样：**
   - 收入：最低档 36.84% → 最高档 24.08%，差 12.8 个百分点，且**非单调**（第 2 档 39.03% 最高）；
   - 教育：未高中毕业 37.50% → 大学毕业 27.75%；
   - 城乡：农村 39.31% vs 城市 32.87%，差 6.4 个百分点；
   - 种族：黑人 42.72% 最高，亚裔 15.00% 最低；
   - 年龄：18–24 岁 19.65%，50–54 岁最高 42.00%，之后回落。
3. **得出什么结论：**阶层与年龄梯度都强于城乡；收入不是简单的“越穷越胖”，第 2 档反而最高。

**产出：**`gradients.csv`、`result_gradient`（数据库 33 行）

#### 核心代码摘录与解读

核心代码展示如何用一个通用函数覆盖五个维度，并保证分组顺序固定。

```python
# 用 Categorical 固定 categories，保证 codes 的顺序与 levels 一致；
# 不在 levels 里的值变成 -1，不会污染任何一组
codes = pd.Categorical(df[column], categories=levels).codes

# 复用同一份 counts 计算该维度的加权率与自助 CI
table = design.ratio_table(
    labels, codes, df["weight"].to_numpy(), df["obese"].to_numpy(),
    counts_matrix, len(levels),
)
```

**为什么这样写：**

- 五个维度的逻辑完全一样，抽成一个函数后新增维度只需加一行配置，不会复制五份代码。
- 传全量 `levels` 而不是“出现过的取值”，某档样本为 0 时也能输出一行，下游表格不会缺档。
- 缺失值经 `Categorical` 变成 -1，在 `matrices()` 里被 `valid = codes >= 0` 自动排除，不需要额外判断。

### 模块 5：计算收入集中指数

1. **做了什么：**按收入从低到高排序，计算集中指数和集中曲线，并用同一组 PSU 重抽得到 CI。
2. **结果怎么样：**集中指数 **−0.055**，95% CI −0.061 至 −0.048；曲线全程位于 45° 平等线上方。
3. **得出什么结论：**肥胖明确偏向低收入人群，且方向在统计上稳健。

**产出：**`concentration.csv`、`concentration_curve.csv`、`viz/concentration_index.csv`

#### 核心代码摘录与解读

核心代码展示集中指数的加权公式与逐次重抽计算。

```python
# rank 是每档的“累计人口份额中点”：
# cum 是到该档末尾的累计份额，减去半档份额得到档中点
cum = np.cumsum(Wr, axis=1)
rank = (cum - 0.5 * Wr) / total[:, None]

# 加权集中指数：负值表示肥胖集中在低收入档
ci = (2.0 / mu) * ((rank * Sr).sum(axis=1) / total - 0.5 * mu)

# 重抽分布的分位数作为 95% CI
lo, hi = np.nanpercentile(ci, [2.5, 97.5])
```

**为什么这样写：**

- 收入只有 7 档，无法计算个体收入分位；把档内视为均匀分布、用中点秩近似，是数据粒度下的合理折中。
- 这样处理之后，集中指数只依赖 PSU × 收入档的加权和，可以完全复用现有自助样本。
- 集中曲线只有 8 个点（7 档 + 原点），图里不能插值，否则会伪造出数据里没有的平滑度。

### 模块 6：用加权 logistic 检验独立性

1. **做了什么：**以肥胖为结局，控制收入、教育、种族、年龄、性别、城乡和州固定效应，拟合加权 logistic。
2. **结果怎么样：**完整案例 265,174 人，AUC 0.637；最高收入档 OR 0.66 [0.599, 0.733]，大学及以上 OR 0.78，农村 OR 1.14，亚裔 OR 0.46。
3. **得出什么结论：**收入、教育、城乡的差异在控制人口结构后仍然显著，不是“人本来就不一样”造成的。

**产出：**`logit.csv`

#### 核心代码摘录与解读

核心代码展示 IRLS 求解与 PSU 聚类三明治标准误。

```python
for _ in range(max_iter):
    eta = np.clip(X @ beta, -35, 35)          # 防 exp 溢出
    p = 1 / (1 + np.exp(-eta))
    v = np.clip(p * (1 - p), 1e-10, None)     # 防完全分离时方差为 0
    W = w * v
    XtW = X.T * W
    H = XtW @ X
    beta = beta + np.linalg.solve(H, XtW @ (y - p))
```

```python
# 三明治方差：cov = H^-1 (Σ_g S_g S_g^T) H^-1
score = X * (w * (y - p))[:, None]
G = csr_matrix((np.ones(n), (psu_codes, np.arange(n))), shape=(n_psu, n))
S = G @ score
cov = Hinv @ (S.T @ S) @ Hinv
```

**为什么这样写：**

- 不用 `statsmodels` 的 `freq_weights`，因为它的标准误把加权样本当独立观测；实测模型标准误会把收入第 2 档的 OR 区间压到 ±0.002。
- 三明治方差允许 PSU 内相关、PSU 间独立，符合 BRFSS 的抽样结构。
- `eta` 截断 ±35、`p(1-p)` 下限 1e-10，是为了防止完全分离时 `exp` 溢出或海森矩阵奇异。
- 州固定效应吸收不随时间变化的州际差异，剩余系数才是“同一州内部”的效应。

### 模块 7：行为聚类与并行自助法

1. **做了什么：**对 6 个行为变量做加权 K-Means，扫描 k=2–10 用轮廓系数选 k；另外用 Spark 把自助法扩展到 10,000 次。
2. **结果怎么样：**最佳 k=9，轮廓系数 0.495，各类肥胖率 28.0%–48.9%；Spark 10,000 次重抽从 52.5 秒降到 30.7 秒。
3. **得出什么结论：**行为表型能区分出高低危人群，但类别解释性偏弱；Spark 的收益在重抽次数很大时才明显。

**产出：**`cluster_profile.csv`、`silhouette.csv`、`spark_state_ci.csv`

#### 核心代码摘录与解读

核心代码展示加权聚类选 k，以及 Spark 端“先聚合、再并行”的结构。

```python
# 聚类用全量加权数据，轮廓系数在 2 万子样本上算，避免 O(n²)
for k in range(2, max_k + 1):
    km = KMeans(n_clusters=k, n_init=3, max_iter=200, random_state=42)
    labels = km.fit_predict(X, sample_weight=w)
    silhouette = silhouette_score(Xs, labels[idx])
    if best is None or silhouette > best[1]:
        best = (k, float(silhouette), labels, km)
```

```python
# Spark 先聚合到 PSU：32 万行 → 约 1.9 万行
agg = df.groupBy("state_code", "psu", "stratum").agg(
    F.sum("weight").alias("w"),
    F.sum(F.col("weight") * F.col("obese")).alias("s"),
)

# 把很小的 PSU 表收集到 driver，再按分片并行重抽
parts = spark.sparkContext.parallelize(range(slices), slices).map(runner).collect()
```

**为什么这样写：**

- 6 个行为变量里 5 个是 1/2 编码，先做 `2 - x` 让数值越大风险越高，否则聚类质心的方向会反。
- `sleep_hours` 是 1–24 的连续值，必须标准化，不然距离会被睡眠主导。
- 轮廓系数是 O(n²)，32 万行算不动；2 万子样本足以比较不同 k 的相对优劣。
- Spark 不直接并行 32 万行，而是先聚合成 1.9 万行 PSU 表，driver 收集后的闭包很小；2,000 次时启动成本会抵消收益，所以常规分析仍用串行。

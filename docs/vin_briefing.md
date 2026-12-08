# 方向 A 工作简报

- 负责人：A（Vince）
- 方向：肥胖率的空间格局与群体差异
- 数据：BRFSS 2025 清洗后分析表（355,120 行 × 22 列，由预处理负责人提供）
- 代码量：约 1,930 行（Python + SQL）

---

## 一、职责一句话

负责方向 A 从**清洗后数据**到分析结论的流程：**存储建模 → 加权估计与建模 → 结果交付给可视化**。

数据清洗不在本人职责内，分析以预处理负责人交付的 `a_data.csv` 为起点。

## 二、职责链路

```text
预处理负责人交付 a_data.csv（355,120 × 22）
   │  load_mysql.py / build_parquet.py
   ▼
MySQL 星型模型 + Parquet（5.6 MB）
   │  run_a.py
   ▼
加权率 / 梯度 / 集中指数 / 加权 logistic / K-Means
   │  export_viz.py
   ▼
9 个可视化数据文件 + 字段契约
```

## 三、我负责的代码

### 3.1 存储设计

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `src/sql/schema.sql` | 150 | 建库、事实表、5 张维表、2 张结果表、2 个视图 |
| `src/sql/seed.sql` | 102 | 53 个州/属地、收入/教育/种族/年龄维表种子数据 |
| `docker-compose.yml` | — | MySQL 8.0 容器，端口 3306，初始化脚本自动执行 |

### 3.2 数据访问与导入

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `src/brfss_analysis/direction_a/config.py` | 102 | 路径、`.env` 读取、数据库参数 |
| `src/brfss_analysis/direction_a/fields.py` | 43 | CSV 原始列名 ↔ Parquet/数据库列名映射 |
| `src/brfss_analysis/direction_a/db.py` | 178 | MySQL 读写；优先读 Parquet，缺失时回退事实表 |
| `src/brfss_analysis/direction_a/scripts/load_mysql.py` | 206 | CSV → MySQL，`LOAD DATA` 导入 355,120 行，自动核对行数 |
| `src/brfss_analysis/direction_a/scripts/build_parquet.py` | 72 | CSV → Parquet，含回读校验（行数、列序、权重和、缺失数） |

### 3.3 统计分析

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `src/brfss_analysis/direction_a/survey.py` | 247 | 加权率、PSU 分层聚合、层内集群自助法 CI、集中指数 |
| `src/brfss_analysis/direction_a/models.py` | 242 | 加权 logistic（IRLS + PSU 聚类稳健标准误）、加权 K-Means |
| `src/brfss_analysis/direction_a/run_a.py` | 243 | 一键流水线：州级、五维梯度、集中指数、回归、聚类、写库 |
| `src/brfss_analysis/direction_a/spark_bootstrap.py` | 148 | Spark 并行自助法（10,000 次重抽） |

### 3.4 结果交付

| 文件 | 行数 | 职责 |
| --- | --- | --- |
| `src/brfss_analysis/direction_a/scripts/export_viz.py` | 200 | 结果 CSV → 9 个可视化交付文件（含 `kpi.json`、`manifest.json`） |
| `requirements.txt` | — | 方向 A 依赖（pandas / numpy / pyarrow / scikit-learn / PyMySQL） |

## 四、不属于我的部分

| 范围 | 负责人 | 说明 |
| --- | --- | --- |
| `src/preprocessing/clean_a.py`、`clean_b.py` | 预处理负责人 | 原始数据清洗、编码置空、异常值剔除 |
| `src/brfss_analysis/direction_b/`、`notebooks/direction_b/`、`reports/direction_b/` | B | 多病共存网络方向 |
| `src/visualization/`、`reports/figures/` | D | 大屏、6 张交互图、PNG 导出 |
| `docs/b_viz_*`、`docs/direction_b_proposal.md` | B / D | 方向 B 文档 |

我只负责给 D 提供 `reports/direction_a/viz/` 的 9 个数据文件和字段契约（`docs/a_viz_contract.md`），不写前端页面。

## 五、交付成果

### 5.1 输入（预处理负责人提供）

| 产物 | 规模 |
| --- | --- |
| 清洗后分析表 `a_data.csv` | 355,120 行 × 22 列，缺失编码已置空，BMI 异常值已剔除 |

### 5.2 存储与数据服务

| 产物 | 规模 |
| --- | --- |
| Parquet 分析入口 | 5.6 MB（CSV 为 40.2 MB） |
| MySQL 数据库 | 8 张表 + 2 个视图，事实表 355,120 行 |
| 结果表 | `result_state_rate` 50 行、`result_gradient` 33 行 |

### 5.3 分析结果（`reports/direction_a/`）

| 文件 | 内容 |
| --- | --- |
| `overall_rate.csv` | 总体加权率与 95% CI |
| `state_rate.csv` | 50 个地区的加权率、样本量、CI |
| `gradients.csv` | 收入、教育、种族、年龄、城乡五维梯度 |
| `concentration.csv` / `concentration_curve.csv` | 集中指数与曲线 |
| `state_income_matrix.csv` | 州 × 收入交叉矩阵 |
| `logit.csv` | 加权 logistic 的 OR 与稳健 CI |
| `silhouette.csv` / `cluster_profile.csv` | 聚类选 k 与类别画像 |
| `spark_state_ci.csv` | Spark 并行自助法结果（10,000 次） |

### 5.4 可视化交付（`reports/direction_a/viz/`）

7 个 CSV + `kpi.json` + `manifest.json`（共 9 个），配 `docs/a_viz_brief.md` 与 `docs/a_viz_contract.md`。

### 5.5 文档

- `docs/direction_a_proposal.md`：研究方案与预注册假设
- `docs/a_viz_brief.md`：可视化任务说明
- `docs/a_viz_contract.md`：字段级契约

## 六、关键结果

| 指标 | 结果 |
| --- | --- |
| 总体加权肥胖率 | 33.33%（95% CI 33.02–33.68） |
| 州级极差 | 15.6 个百分点（AL 39.68% ～ DC 24.12%） |
| 收入端点差 | 12.8 个百分点，非单调（第 2 档最高） |
| 城乡差 | 农村 39.31% vs 城市 32.87%，差 6.4 个百分点 |
| 教育端点差 | 37.50% → 27.75% |
| 集中指数 | −0.055（95% CI −0.061 ～ −0.048） |
| 加权 logistic | n=265,174，AUC 0.637，最高收入档 OR 0.66 |
| 聚类 | k=9，轮廓系数 0.495，各类肥胖率 28.0%–48.9% |

## 七、复现方式

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
docker compose up -d --wait
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.load_mysql
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.build_parquet
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.run_a
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.export_viz
```

前置条件：`data/processed/a_data.csv` 已由预处理负责人放入。可选 Spark 加速：

```bash
JAVA_HOME=$PWD/.jdk/jdk-17.0.21.1+2 PYTHONPATH=src \
  .venv/bin/python -m brfss_analysis.direction_a.spark_bootstrap --reps 10000
```

## 八、核心模块代码解析

下面挑出七个最关键的模块，给出核心代码并解释设计意图。完整实现见对应文件。

### 8.1 `survey.py`：把 32 万行压到 2 万个 PSU

方向 A 的所有置信区间都依赖这个类。核心思路是**不重抽个体，只重抽 PSU**。

```python
# 1) 把原始 PSU / 分层编号压缩成连续整数
self.psu_codes, _ = pd.factorize(d[psu], sort=True)
self.psu_stratum[self.psu_codes] = st_codes
self.members = [np.flatnonzero(psu_stratum == s) for s in range(self.n_strata)]

# 2) 层内 PSU 有放回重抽，记录每个 PSU 被抽中的次数
for r in range(reps):
    for idx in self.members:
        k = idx.size
        row[idx] = np.bincount(rng.integers(0, k, size=k), minlength=k)
```

```python
# 3) 先聚合到 PSU × 组：W 是权重和，S 是加权结局和
np.add.at(W, (psu, grp), w)
np.add.at(S, (psu, grp), w * y)

# 4) 重抽时只做一次矩阵乘法
Wr = counts_matrix @ W      # (reps, n_psu) @ (n_psu, n_groups)
Sr = counts_matrix @ S
rates = Sr / Wr
ci = np.nanpercentile(rates, [2.5, 97.5], axis=0)
```

**为什么这样写：**

- 如果每次重抽都复制 32 万行，500 次就是 1.6 亿行，十几分钟起步；现在 500 次只要几秒。
- `counts_matrix` 是 `(500, 19276)` 的 int16 矩阵，只占约 19 MB，却复用于州级、收入、教育、种族、年龄、城乡六个维度。
- 分层信息没有丢：`members` 按层分组，重抽只在层内进行，保留了 BRFSS 的设计结构。

### 8.2 `models.py`：加权 logistic 与三明治标准误

没有用 `statsmodels` 的 `freq_weights`，因为它的标准误把加权样本当独立观测，会严重低估。这里手写 IRLS，并用 PSU 聚类稳健方差。

```python
for _ in range(max_iter):
    eta = np.clip(X @ beta, -35, 35)
    p = 1 / (1 + np.exp(-eta))
    v = np.clip(p * (1 - p), 1e-10, None)   # 防完全分离时方差为 0
    W = w * v
    XtW = X.T * W                           # X^T 乘对角权重
    H = XtW @ X                             # Fisher 信息
    grad = XtW @ (y - p)
    beta = beta + np.linalg.solve(H, grad)
```

```python
# 三明治方差：cov = H^-1 (Σ_g S_g S_g^T) H^-1
score = X * (w * (y - p))[:, None]
G = csr_matrix((np.ones(n), (psu_codes, np.arange(n))), shape=(n_psu, n))
S = G @ score
cov = Hinv @ (S.T @ S) @ Hinv
```

**为什么这样写：**

- `H` 是 Fisher 信息矩阵，`H^-1` 是“面包”；`Σ S_g S_g^T` 是“肉”，允许同一个 PSU 内的残差相关。
- `csr_matrix` 把 26 万个样本按 PSU 聚合成 1.9 万行，避免用 `np.add.at` 做 2000 万次标量累加。
- 数值保护：`eta` 截断 ±35 防 `exp` 溢出，`p(1-p)` 下限 1e-10 防海森矩阵奇异。
- 结果：最高收入档 OR 0.66 [0.60, 0.73]；若用模型标准误，收入第 2 档的 OR 会变成 1.1498 [1.1478, 1.1518]，区间宽度只有 ±0.002，明显失真。

### 8.3 `models.py`：加权 K-Means

```python
# 1/2 编码转 0/1：2-x 让“风险”方向一致
for j, name in enumerate(BEHAVIOR_FEATURES):
    if name != "sleep_hours":
        X[:, j] = 2.0 - X[:, j]
X = StandardScaler().fit_transform(X)

# 聚类用全量加权数据，轮廓系数在 2 万子样本上算
labels = km.fit_predict(X, sample_weight=w)
silhouette = silhouette_score(Xs, labels[idx])
```

**为什么这样写：**

- 不翻转的话，“2=无运动”会被当成更大的数值，聚类质心解释会反。
- `sleep_hours` 是 1–24 的连续值，其余是 0/1，不标准化会让睡眠主导距离。
- 轮廓系数是 O(n²)，32 万行算不动；2 万子样本足够比较不同 k 的相对优劣。
- 最终 k=9，轮廓系数 0.495，各类肥胖率 28.0%–48.9%。

### 8.4 `run_a.py`：一次重抽，多处复用

```python
design = SurveyDesign(df)
counts = design.draw(REPS, seed=SEED)      # 只抽一次

# 以下为示意，实际参数见 run_a.py
overall = design.ratio_table(..., counts, 1)
state   = design.ratio_table(..., counts, n_states)
income  = design.ratio_table(..., counts, 7)
# 教育、种族、年龄、城乡复用同一个 counts
```

**为什么这样写：**

- **性能**：500 次重抽只做一次，后面都是矩阵乘法。
- **一致性**：所有维度共用同一组自助样本，维度之间的 CI 可以相互比较；如果每个维度单独抽，差异里会混入随机种子噪声。
- 代价是内存里要同时保留 `counts` 和几个 `PSU × 组` 矩阵，但总量不到 100 MB。

### 8.5 `db.py`：Parquet 优先，MySQL 兜底

```python
def load_fact() -> pd.DataFrame:
    if PARQUET_PATH.exists():
        df = pd.read_parquet(PARQUET_PATH)
    else:
        df = query_df(f"SELECT {cols} FROM fact_obesity")
```

**为什么这样写：**

- Parquet 读取 0.05 秒，MySQL 要走网络和全表扫描，明显更慢；日常迭代用 Parquet 更快。
- 保留 MySQL 分支，是为了让“数据库链路”仍然可用，答辩演示存储时不至于变成摆设。
- 两条路径共用 `fields.py` 的列名映射，避免列顺序不一致导致静默错位。

### 8.6 `spark_bootstrap.py`：先聚合，再并行

```python
# Spark 端先聚合到 PSU，32 万行 → 约 1.9 万行
agg = df.groupBy("state_code", "psu", "stratum").agg(
    F.sum("weight").alias("w"),
    F.sum(F.col("weight") * F.col("obese")).alias("s"),
)

# 把很小的 PSU 表收集到 driver，再按分片并行重抽
parts = spark.sparkContext.parallelize(range(slices), slices).map(runner).collect()
```

**为什么这样写：**

- 直接把 32 万行广播到每个 task 太重；先聚合成 1.9 万行的 PSU 表，driver 收集后闭包很小。
- 并行粒度是“分片”，每个 task 负责 `reps / slices` 次重抽，互不通信。
- 实测：10,000 次重抽串行 52.5 秒，Spark 计算 23.9 秒、含启动 30.7 秒；2,000 次时启动成本会抵消收益，所以常规 500 次仍用串行。

### 8.7 `build_parquet.py`：转换即校验

```python
pq.write_table(table, PARQUET_PATH, compression="snappy")
back = pd.read_parquet(PARQUET_PATH)

assert len(back) == len(df)
assert list(back.columns) == list(df.columns)
assert abs(back["weight"].sum() - df["weight"].sum()) < 1e-6
for col in df.columns:
    assert df[col].isna().sum() == back[col].isna().sum()
```

**为什么这样写：**

- 列式存储最容易出的问题是**列顺序错位**和**缺失值被写成 0**，这几个断言能在转换当场发现。
- 体积 40.2 MB → 5.6 MB（7.2×），读取 0.22 秒 → 0.05 秒（4–5×）。

## 九、工作量说明（供附录 A 参考）

建议按“方向 A 存储与分析”申报，占比 **35%–40%**，理由：

- 独立完成数据库设计、数据导入、加权估计、建模与结果交付五段；
- 代码约 1,930 行，另有 9 份结果表与 9 个交付文件；
- 数据清洗由预处理负责人承担，本人不重复计算这部分工作量。

## 十、依赖与遗留问题

1. `a_data.csv` 未随仓库分发（体积原因）。新环境需要预处理负责人提供，或按 `data/raw/README.md` 下载原始数据后由预处理脚本生成。
2. 分析对清洗口径有依赖：`_INCOMG1` 的 9、`_AGEG5YR` 的 9、`SLEPTIM1` 的 9 处理方式不同会直接影响结果，交接时需确认清洗规则与本人文档一致。
3. README 已注明方向 A 完整重算需要该清洗产物，但未写明由谁提供、放在哪里，建议补一行。
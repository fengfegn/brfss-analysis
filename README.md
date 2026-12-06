# 美国成人肥胖率的空间格局与群体差异分析

基于 BRFSS 2025 全量数据的加权估计。研究问题不是“什么导致肥胖”，而是**肥胖在哪些地方、哪些阶层、哪些人群中更集中，差距有多大，是否独立于年龄结构而存在**。

课程方向：大数据分析（《大数据技术》课程设计）。本方向为**方向 A：空间格局与群体差异**，方向 B（多病共存网络）由组内另一位同学负责。

---

## 一、研究问题

1. **空间**：各州加权肥胖率差多少？差异是普遍存在还是由少数州拉动？
2. **阶层**：收入、教育、种族不同，肥胖率差多少？梯度是否单调？
3. **群体**：城乡、年龄、性别差异有多大？
4. **独立性**：这些差异在控制年龄、性别、种族、城乡后是否仍然成立？

## 二、数据

| 项 | 说明 |
|---|---|
| 来源 | 美国行为危险因素监测系统（BRFSS）2025 年 |
| 原始规模 | 283 个字段；清洗后保留 22 个分析变量 |
| 分析样本 | **355,120 条**记录，其中 BMI 与权重完整的 **322,558 条** |
| 权重 | `_LLCPWT`（分析主权重） |
| 设计变量 | `_STSTR`（2,081 层）、`_PSU`（19,276 个初级抽样单元） |
| 清洗后数据 | `data/processed/vin_data.csv`（42 MB） |

原始文件体积较大（约 300 MB），不纳入仓库；`data/raw/` 保留目录与获取说明。

## 三、目录结构

```text
brfss-analysis/
├── data/
│   ├── raw/                     # 原始数据（不提交，体积超限）
│   │   └── README.md            # 数据来源与下载链接
│   └── processed/vin_data.csv   # 清洗后的 22 变量分析表
├── src/brfss_analysis/
│   ├── config.py                # 路径与 .env 读取
│   └── analysis/
│       ├── db.py                # MySQL 读写
│       ├── survey.py            # 加权估计与 PSU 集群自助法
│       ├── models.py            # 加权 logistic、K-Means
│       └── run_b.py             # 一键运行全部分析
├── scripts/
│   ├── load_mysql.py            # CSV -> MySQL 导入
│   └── export_viz.py            # 生成可视化交付包
├── sql/
│   ├── schema.sql               # 建库、事实表、维表、结果表
│   └── seed.sql                 # 州/收入/教育/种族/年龄维表种子数据
├── reports/
│   └── results/
│       └── direction_a/         # 方向 A 的分析结果 CSV
│           └── viz/             # 交给可视化同学的交付包
├── docs/
│   ├── direction_a_proposal.md  # 方向 A 研究方案
│   ├── direction_b_proposal.md  # 方向 B 研究方案
│   ├── viz_brief.md             # 可视化任务说明
│   └── viz_contract.md          # 可视化数据字段契约
├── docker-compose.yml           # MySQL 8.0
├── requirements.txt
└── README.md
```

## 四、环境要求

| 组件 | 版本 | 说明 |
|---|---|---|
| Python | 3.14（≥3.12 均可） | 依赖均有 cp314 wheel |
| MySQL | 8.0（Docker） | 端口 3306 |
| Docker + Compose | 任意较新版本 | 用于启动数据库 |

## 五、快速开始

```bash
# 1. 安装 Python 依赖
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. 启动 MySQL（首次会自动建库、建表、灌维表）
docker compose up -d --wait

# 3. 导入 355,120 行数据（约 4 秒）
.venv/bin/python scripts/load_mysql.py

# 4. 运行全部分析（约 40 秒）
PYTHONPATH=src .venv/bin/python -m brfss_analysis.analysis.run_b

# 5. 导出可视化交付包
.venv/bin/python scripts/export_viz.py
```

数据库密码写在 `.env`（已被 `.gitignore` 忽略），可在其中修改 `MYSQL_ROOT_PASSWORD`。

## 六、方法

| 分析 | 方法 | 产出 |
|---|---|---|
| 加权描述 | 按 `_LLCPWT` 计算加权率 | 州级、收入、教育、种族、年龄、城乡 |
| 置信区间 | **层内 PSU 集群自助法**，500 次重抽 | 95% CI |
| 不平等 | 集中指数（按收入排序） | CI 值 + 集中曲线 |
| 归因 | 加权 logistic（州固定效应，PSU 聚类稳健标准误） | OR、AUC |
| 分型 | 加权 K-Means（6 个行为变量，k=2..10） | 轮廓系数、类别画像 |

关键实现：先把个体数据聚合到 PSU 层级，重抽样时只对 PSU 求和，使 500 次自助法从十几分钟降到几秒。

## 七、主要结果

| 指标 | 结果 |
|---|---|
| 总体加权肥胖率 | **33.33%**（95% CI 33.02–33.68） |
| 州级范围 | 阿拉巴马 39.68% ～ 哥伦比亚特区 24.12%，极差 **15.6pp** |
| 收入端点差 | 最低档 36.84% → 最高档 24.08%，差 **12.8pp**，且非单调（第 2 档最高） |
| 城乡差 | 城市 32.87% vs 农村 39.31%，差 **6.4pp** |
| 教育端点差 | 未高中毕业 37.50% → 大学毕业 27.75% |
| 集中指数 | **−0.055**（95% CI −0.061 ～ −0.048），肥胖偏向低收入 |
| 加权 logistic | n=265,174，AUC 0.637；最高收入档 OR 0.66 [0.60, 0.73] |
| 聚类 | k=9，轮廓系数 0.495，各类肥胖率 28.0%–48.9% |

## 八、输出文件

### 分析结果 `reports/results/direction_a/`

| 文件 | 内容 |
|---|---|
| `overall_rate.csv` | 总体加权率与 CI |
| `state_rate.csv` | 50 个州/属地的加权率、样本量、CI |
| `gradients.csv` | 收入、教育、种族、年龄、城乡五个维度的梯度 |
| `concentration.csv` / `concentration_curve.csv` | 集中指数与曲线 |
| `state_income_matrix.csv` | 州 × 收入交叉矩阵 |
| `logit.csv` | 加权 logistic 的 OR 与稳健 CI |
| `silhouette.csv` / `cluster_profile.csv` | 聚类选 k 与类别画像 |

### 可视化交付 `reports/results/direction_a/viz/`

7 个 CSV + `kpi.json` + `manifest.json`（共 9 个文件），字段说明见 [docs/viz_contract.md](docs/viz_contract.md)。可视化同学无需连接数据库。

## 九、数据库设计

```text
dim_state / dim_income / dim_edu / dim_race / dim_age
                     │
              fact_obesity（355,120 行）
                     │
        result_state_rate / result_gradient
```

- 事实表含生成列 `obese`（`bmi_cat = 4`），避免重复存储；
- 索引：州、收入、州×收入；
- 演示视图：`v_obesity_by_state`、`v_obesity_by_income`。

## 十、已知限制

- 数据覆盖 **47 州 + DC + 关岛 + 波多黎各**，缺加州、密西西比、内华达；美国地图会缺块，需在图注说明。
- 横截面数据，**只能报告关联，不能做因果推断**。
- 收入变量只有 7 档，集中曲线因此只有 8 个点，不做插值。
- 加权 logistic 的 AUC 为 0.637，人口学变量对肥胖的解释力有限，不宜过度解读。
- 自助法在层内对 PSU 重抽，未使用 BRFSS 官方方差估计程序，CI 为近似值。

## 十一、参考

- CDC BRFSS 2025 数据与代码本：<https://www.cdc.gov/brfss/annual_data/annual_2025.html>
- BRFSS 历年数据与代码本汇总：<https://www.cdc.gov/brfss/annual_data/annual_data.htm>

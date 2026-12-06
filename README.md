# 美国成人肥胖率的空间格局与群体差异分析

基于 BRFSS 2025 全量数据的加权估计。研究问题不是"什么导致肥胖"，而是**肥胖在哪些地方、哪些阶层、哪些人群中更集中，差距有多大，是否独立于年龄结构而存在**。

课程方向：大数据分析（《大数据技术》课程设计）。本仓库为**方向 A：空间格局与群体差异**；方向 B（多病共存网络）由组内另一位同学负责，方案见 [docs/direction_b_proposal.md](docs/direction_b_proposal.md)。

---

## 一、研究目标

研究目标是刻画肥胖在**地理、阶层、群体**三个维度上的分布差异，并通过量级比较与多因素控制，判断哪些差异是真实且独立的特征，以及这种差异有何政策含义。

研究分三层递进：

| 层次 | 回答的问题 | 主要方法 |
| --- | --- | --- |
| **描述** | 肥胖在哪里、在谁身上更集中 | 加权率、梯度、集中曲线 |
| **比较** | 哪个维度差得更多 | 极差、端点差、集中指数 |
| **归因** | 差异是否因为"人本来就不一样" | 加权 logistic 控制年龄、性别、种族、城乡 |

## 二、研究问题

1. **空间**：各州加权肥胖率差多少？差异是普遍存在还是由少数州拉动？
2. **阶层**：收入、教育、种族不同，肥胖率差多少？梯度是否单调？
3. **群体**：城乡、年龄、性别差异有多大？
4. **独立性**：这些差异在控制年龄、性别、种族、城乡后是否仍然成立？

## 三、数据

| 项 | 说明 |
| --- | --- |
| 来源 | 美国行为危险因素监测系统（BRFSS）2025 年 |
| 原始规模 | 283 个字段、356,158 行 |
| 清洗后 | **355,120 行 × 22 列** |
| 分析样本 | BMI 与权重完整的 **322,558 条**（缺失 9.17%） |
| 权重 | `_LLCPWT`（分析主权重） |
| 设计变量 | `_STSTR`（2,081 层）、`_PSU`（19,276 个初级抽样单元） |
| 清洗后数据 | `data/processed/vin_data.csv`（42 MB） |

原始文件约 300 MB，不纳入仓库；获取方式与下载链接见 [data/raw/README.md](data/raw/README.md)。

## 四、变量方案

### 4.1 实际使用的 22 个变量

| 组 | 变量 | 用途 | 缺失 |
| --- | --- | --- | --- |
| 结局 | `_BMI5CAT` | 主结局，4 = 肥胖 | 9.17% |
| 结局 | `_BMI5` | 连续 BMI（×100） | 9.17% |
| 空间 | `_STATE` | 州级估计（FIPS） | 0% |
| 空间 | `_URBSTAT` | 1 = 城市，2 = 农村 | 1.68% |
| 阶层 | `_INCOMG1` | 收入 7 档，9 = 拒答置缺失 | 19.95% |
| 阶层 | `_EDUCAG` | 教育 4 档 | 0.60% |
| 人口学 | `_AGEG5YR` | 年龄 14 组（**9 = 60–64 岁**） | 0% |
| 人口学 | `_AGE_G` | 年龄 6 组，备用 | 0% |
| 人口学 | `SEXVAR` | 1 = 男，2 = 女 | 0% |
| 人口学 | `_IMPRACE` | 插补后的种族/族裔（6 组） | 0% |
| 设计 | `_LLCPWT` | 分析主权重 | 0% |
| 设计 | `_STSTR` | 分层 | 0% |
| 设计 | `_PSU` | 初级抽样单元 | 0% |
| 行为 | `_TOTINDA` | 2 = 无运动 | 0.27% |
| 行为 | `_RFSMOK3` | 2 = 现吸烟 | 5.80% |
| 行为 | `_RFBING6` | 2 = 暴饮 | 8.25% |
| 行为 | `_FRTLT1A` | 2 = 水果不达标 | 13.04% |
| 行为 | `_VEGLT1A` | 2 = 蔬菜不达标 | 15.02% |
| 行为 | `SLEPTIM1` | 睡眠小时数（**只剔 77/99**） | 7.66% |
| 健康 | `GENHLTH` | 自评健康 1–5 | 0.27% |
| 健康 | `DIABETE4` | 糖尿病 | 0.22% |
| 健康 | `_MICHD` | 心梗或冠心病 | 1.12% |

### 4.2 可选扩展变量

以下字段没有进入主分析，但写报告或做敏感性分析时可能用到：

| 变量 | 说明 |
| --- | --- |
| `_METSTAT` | 都市区标识，可做城乡交叉验证 |
| `_LLCPWT2` | 次权重，敏感性对照；清洗表未保留，需从原始文件提取 |
| `_RACEGR3` | 原始种族 5 分类；清洗表用 `_IMPRACE` 替代 |
| `MSCODE` | 只问固话样本，缺失 81%，**不能当城乡变量** |
| `FOODSTMP` | 食品券，缺失约 70%，只能做补充说明 |

### 4.3 变量规模的三档建议

| 档位 | 变量数 | 内容 |
| --- | --- | --- |
| 最小可用 | 10 | 结局 1 + 空间 2 + 阶层 2 + 人口学 2 + 权重 1 + 设计 2 |
| **推荐（本项目采用）** | **22** | 最小集 + 行为 6 + 健康 3 + `_BMI5`/`_AGE_G`/`_IMPRACE` |
| 最大 | 27+ | 加入 `_METSTAT`、`_LLCPWT2`、`MSCODE`、`FOODSTMP`、`_RACEGR3` 等 |

其余约 250 个字段要么缺失率过高，要么与选题无关，不纳入分析。

## 五、编码陷阱

| 变量 | 陷阱 |
| --- | --- |
| `_AGEG5YR` | **9 = 60–64 岁**，是有效年龄段，不是缺失；40–44 岁是 5 |
| `SLEPTIM1` | **9 小时是真实值**，只有 77/99 算缺失 |
| `_STATE` | 50 个取值不是 50 个州，含 DC、关岛、波多黎各 |
| `_URBSTAT` | **2 才是农村**，方向别弄反 |
| `_INCOMG1` | 9 = 拒答，必须置缺失，不能当"最高收入" |

## 六、目录结构

```text
brfss-analysis/
├── data/
│   ├── raw/README.md            # 数据来源与下载链接
│   └── processed/vin_data.csv   # 清洗后的 22 变量分析表（不提交）
├── src/brfss_analysis/
│   └── analysis/
│       ├── config.py            # 路径与 .env 读取
│       └── a/                   # 方向 A 分析代码
│           ├── db.py            # MySQL 读写
│           ├── survey.py        # 加权估计与 PSU 集群自助法
│           ├── models.py        # 加权 logistic、K-Means
│           └── run_a.py         # 一键运行全部分析
├── scripts/
│   ├── load_mysql.py            # CSV -> MySQL 导入
│   └── export_viz.py            # 生成可视化交付包
├── sql/
│   ├── schema.sql               # 建库、事实表、维表、结果表
│   └── seed.sql                 # 维表种子数据
├── reports/results/direction_a/ # 分析结果 CSV
│   └── viz/                     # 交给可视化同学的交付包
├── docs/
│   ├── direction_a_proposal.md  # 方向 A 研究方案
│   ├── direction_b_proposal.md  # 方向 B 研究方案
│   ├── a_viz_brief.md           # 可视化任务说明
│   └── a_viz_contract.md        # 可视化字段契约
├── docker-compose.yml           # MySQL 8.0
├── requirements.txt
└── README.md
```

## 七、环境要求

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Python | 3.14（≥3.12 均可） | 依赖均有 cp314 wheel |
| MySQL | 8.0（Docker） | 端口 3306 |
| Docker + Compose | 任意较新版本 | 用于启动数据库 |

## 八、快速开始

```bash
# 1. 安装 Python 依赖
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. 启动 MySQL（首次会自动建库、建表、灌维表）
docker compose up -d --wait

# 3. 导入 355,120 行数据（约 4 秒）
.venv/bin/python scripts/load_mysql.py

# 4. 运行全部分析（约 40 秒）
PYTHONPATH=src .venv/bin/python -m brfss_analysis.analysis.a.run_a

# 5. 导出可视化交付包
.venv/bin/python scripts/export_viz.py
```

数据库密码写在 `.env`（已被 `.gitignore` 忽略），可在其中修改 `MYSQL_ROOT_PASSWORD`。

## 九、方法

| 分析 | 方法 | 产出 |
| --- | --- | --- |
| 加权描述 | 按 `_LLCPWT` 计算加权率 | 州级、收入、教育、种族、年龄、城乡 |
| 置信区间 | **层内 PSU 集群自助法**，500 次重抽 | 95% CI |
| 不平等 | 集中指数（按收入排序） | CI 值 + 集中曲线 |
| 归因 | 加权 logistic（州固定效应，PSU 聚类稳健标准误） | OR、AUC |
| 分型 | 加权 K-Means（6 个行为变量，k=2..10） | 轮廓系数、类别画像 |

关键实现：先把个体数据聚合到 PSU 层级，重抽样时只对 PSU 求和，使 500 次自助法从十几分钟降到几秒。

## 十、主要结果

| 指标 | 结果 |
| --- | --- |
| 总体加权肥胖率 | **33.33%**（95% CI 33.02–33.68） |
| 州级范围 | 阿拉巴马 39.68% ～ 哥伦比亚特区 24.12%，极差 **15.6pp** |
| 收入端点差 | 最低档 36.84% → 最高档 24.08%，差 **12.8pp**，且非单调（第 2 档最高） |
| 城乡差 | 城市 32.87% vs 农村 39.31%，差 **6.4pp** |
| 教育端点差 | 未高中毕业 37.50% → 大学毕业 27.75% |
| 集中指数 | **−0.055**（95% CI −0.061 ～ −0.048），肥胖偏向低收入 |
| 加权 logistic | n = 265,174，AUC 0.637；最高收入档 OR 0.66 [0.60, 0.73] |
| 聚类 | k = 9，轮廓系数 0.495，各类肥胖率 28.0%–48.9% |

## 十一、输出文件

### 分析结果 `reports/results/direction_a/`

| 文件 | 内容 |
| --- | --- |
| `overall_rate.csv` | 总体加权率与 CI |
| `state_rate.csv` | 50 个州/属地的加权率、样本量、CI |
| `gradients.csv` | 收入、教育、种族、年龄、城乡五个维度的梯度 |
| `concentration.csv` / `concentration_curve.csv` | 集中指数与曲线 |
| `state_income_matrix.csv` | 州 × 收入交叉矩阵 |
| `logit.csv` | 加权 logistic 的 OR 与稳健 CI |
| `silhouette.csv` / `cluster_profile.csv` | 聚类选 k 与类别画像 |

### 可视化交付 `reports/results/direction_a/viz/`

7 个 CSV + `kpi.json` + `manifest.json`（共 9 个文件），字段说明见 [docs/a_viz_contract.md](docs/a_viz_contract.md)，任务说明见 [docs/a_viz_brief.md](docs/a_viz_brief.md)。可视化同学无需连接数据库。

## 十二、数据库设计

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

## 十三、已知限制

- 数据覆盖 **47 州 + DC + 关岛 + 波多黎各**，缺加州、密西西比、内华达；美国地图会缺块，需在图注说明。
- 横截面数据，**只能报告关联，不能做因果推断**。
- 收入变量只有 7 档，集中曲线因此只有 8 个点，不做插值。
- 加权 logistic 的 AUC 为 0.637，人口学变量对肥胖的解释力有限，不宜过度解读。
- 自助法在层内对 PSU 重抽，未使用 BRFSS 官方方差估计程序，CI 为近似值。
- 尚未做年龄标准化，州际差异中仍可能混入年龄结构影响。

## 十四、参考

- CDC BRFSS 2025 数据与代码本：<https://www.cdc.gov/brfss/annual_data/annual_2025.html>
- BRFSS 历年数据与代码本汇总：<https://www.cdc.gov/brfss/annual_data/annual_data.htm>

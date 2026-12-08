# 基于 BRFSS 加权估计的美国成人肥胖率多维特征分布及多病共存网络结构的分析与研究

本仓库是《大数据技术》课程设计的小组项目，基于美国 CDC 行为危险因素监测系统
（BRFSS）2025 年全量数据，从两个互补方向分析美国成人肥胖问题。两个方向共享同一份
原始数据，各自维护独立的清洗产物、分析代码与结果目录。

**方向 A：肥胖的空间格局与群体差异。** 刻画肥胖率在州、收入、教育、城乡等维度上的
分布差距，用集中指数衡量不平等程度，并检验这些差异在控制人口结构后是否仍然成立。

**方向 B：肥胖人群的多病共存网络结构。** 以 10 种自报慢性病为节点构建加权共病网络，
识别枢纽疾病、桥接疾病与走进多病共存网络的门户疾病，并检验网络结构在肥胖与非肥胖
人群之间是否不同。

## 离线可视化与现场演示

解压项目后双击 [看板首页](src/visualization/figures/index.html)。方向 A 有六张可交互图，各图的“展开”可打开独立 HTML 和下载报告 PNG。首页输入地区缩写、中文名或英文名并点“定位”，或点击排名条，右下角热力图会同步定位。方向 B 的“多病共存”页收录六张原始定稿图，可点击放大。浏览已生成的页面只需现代浏览器。

**从结果表一键重建（Windows）**。在项目根目录运行以下命令，或双击同名脚本。已验证 Python 3.14.6、Node.js 22.13.0、Microsoft Edge 158 和 ECharts 5.6.0。可视化 Python 入口只用标准库。导出 PNG 需要 Node.js 20 及以上与本机 Edge，使用其他 Chromium 浏览器时可将环境变量 `BRFSS_BROWSER` 指向可执行文件。

```powershell
.\src\visualization\build_visualization.cmd
```

脚本在可视化目录中执行 `npm.cmd install --offline --ignore-scripts --no-audit --no-fund`，从随包提供的 Playwright Core 压缩包安装锁定版本，然后运行 `python build.py --png`。只重建网页和图注时，在根目录执行 `python src/visualization/build.py`，无需安装 Node 依赖。完整分析的环境安装及原始数据前提见下面两个研究方向的运行说明。方向 A 完整重算还需要未随仓库分发的清洗数据 `a_data.csv`（由预处理负责人提供）。

| 功能 | 源码或交付目录 |
|---|---|
| 读取结果表、核对行数、处理抑制值、生成图注 | `src/visualization/data.py` |
| 生成总览、单图和方向 B 页面 | `src/visualization/build.py` |
| 绘制六种统计图、置信区间和色标 | `src/visualization/charts.js` |
| 地区定位、分页、联动与报告模式 | `src/visualization/interaction.js` |
| 页面布局与报告用样式 | `src/visualization/style.css` |
| 离线浏览器截图 | `src/visualization/export_png.cjs` |
| HTML、方向 A 报告 PNG、方向 B 原图 | `src/visualization/figures/`、`src/visualization/figures/png/`、`src/visualization/figures/b_figures/` |
| 第 6 章图题、数据文件与结论 | [图表说明](docs/第6章图表说明.md) |

方向 A 页面从 `reports/direction_a/viz/` 读数。教育最高档原值为 0.277456，按一位小数显示 27.7%，修正了任务说明示例中的舍入差异。方向 B 页面配套使用同一批次的定稿图和解读，更新分析时应同步更换图件并核对图注。首页社区场景图为 NanoBanana 生成的示意配图。

## 一、数据集

| 项 | 说明 |
|---|---|
| 来源 | BRFSS 2025，CDC 公开发布 |
| 原始规模 | 356,158 行、283 列，分层多阶段概率抽样 |
| 获取方式 | `data/raw/README.md` 内有官方下载链接，原始文件不进仓库 |

两个方向各有一份清洗产物，清洗规则不同，分析时互不复用：

| 文件 | 行数 | 列数 | 口径 |
|---|---|---|---|
| `data/processed/a_data.parquet`（方向 A） | 355,120 | 22 | 由预处理交付的 `a_data.csv` 转换；CSV 不随仓库分发 |
| `data/processed/brfss2025_33变量_全样本.csv`（方向 B，需运行脚本生成） | 356,158 | 33 | 字段级置空、零整行删除 |

两份产物的肥胖率点估计接近（方向 A 为 33.33%，方向 B 为 33.5%），差异来自样本定义
不同而非计算错误。方向 A 只保留 BMI 与权重完整的记录，方向 B 在每个估计内按变量
成对删除。两个方向的所有总体估计均使用抽样权重 `_LLCPWT`。方向 B 的清洗产物由
`src/preprocessing/build_direction_b_dataset.py` 生成，当前工作副本未包含该文件，
首次运行前需先执行该脚本。

方向 A 的清洗由预处理负责人完成，分析方只消费其交付的 `a_data.csv`（355,120 行 ×
22 列）。交接时需确认三点：`_LLCPWT` 无缺失；`_INCOMG1 = 9`、`_AGEG5YR = 9`、
`SLEPTIM1 = 9` 的处理符合分析口径；BMI < 15 或 ≥ 60 的 1,038 条已剔除。拿到 CSV 后
执行 `build_parquet.py` 生成 `a_data.parquet`；若当前副本已含 Parquet，可直接从分析
步骤开始。

原始数据只覆盖 47 州 + 哥伦比亚特区 + 关岛 + 波多黎各，缺加利福尼亚、密西西比、
内华达，州级图表需要注明。

## 二、仓库结构

```text
brfss-analysis/
├── data/
│   ├── raw/README.md                # 原始数据获取说明
│   └── processed/                   # a_data.parquet 等清洗产物（不进仓库）
├── src/
│   ├── preprocessing/               # 方向 A/B 清洗脚本（预处理负责人维护）
│   ├── storage/                     # MySQL 建库、维表种子
│   ├── visualization/               # 可视化大屏与图表（ECharts，A/B 页面）
│   └── brfss_analysis/
│       ├── direction_a/             # 方向 A 分析代码
│       │   ├── config.py            # 路径与数据库配置
│       │   ├── fields.py            # CSV/Parquet/数据库字段映射
│       │   ├── db.py                # MySQL 访问层
│       │   ├── survey.py            # 加权估计与 PSU 集群自助法
│       │   ├── models.py            # 加权 logistic、K-Means
│       │   ├── run_a.py             # 一键运行方向 A 全部分析
│       │   ├── spark_bootstrap.py   # Spark 并行自助法（可选）
│       │   └── scripts/
│       │       ├── load_mysql.py    # CSV 导入 MySQL
│       │       ├── build_parquet.py # CSV -> Parquet
│       │       └── export_viz.py    # 生成可视化交付包
│       └── direction_b/             # 方向 B 分析代码（七个模块）
├── notebooks/direction_b/           # 方向 B 七个可执行 notebook
├── reports/
│   ├── direction_a/                 # 方向 A 结果 CSV 与 viz/ 交付包
│   └── direction_b/                 # 方向 B 结果表 T1–T7 + 模块说明
├── docs/                            # 研究方案与可视化说明
├── docker-compose.yml               # MySQL 8.0
├── pyproject.toml / uv.lock         # 方向 B 依赖（uv 管理）
└── requirements.txt                 # 方向 A 依赖（pip 管理）
```

## 三、方向 A：空间格局与群体差异

### 研究问题

肥胖率在州、收入、教育、种族维度上差多少，梯度是否单调；城乡与年龄群体差距有多大；
这些差异在控制人口结构后是否仍然成立。

### 方法

| 分析 | 方法 | 产出 |
|---|---|---|
| 加权描述 | 按 `_LLCPWT` 的加权率 | 州级与四个维度的梯度 |
| 置信区间 | 层内 PSU 集群自助法，500 次重抽 | 95% CI |
| 不平等 | 集中指数（按收入排序） | 指数、集中曲线 |
| 归因 | 加权 logistic（PSU 聚类稳健标准误） | OR、AUC |
| 分型 | 加权 K-Means（行为变量，k 从 2 到 10） | 轮廓系数、类别画像 |

分析先聚合到 PSU 层级再重抽样，500 次自助从十几分钟降到几秒。个体数据经 MySQL
事实表流转，结果表写回数据库。

### 运行

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
docker compose up -d --wait                                   # 首次自动建库灌维表
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.load_mysql
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.build_parquet  # CSV -> Parquet
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.run_a
PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.export_viz
```

数据库密码写在 `.env`（已被 gitignore 忽略）。`a_data.csv` 由预处理负责人提供、
不随仓库分发；如果当前副本只有 `a_data.parquet`，可跳过 `load_mysql` 与
`build_parquet` 两步，直接运行 `run_a`（分析会自动读取 Parquet）。

### 性能优化：Parquet 与 Spark

分析入口为 Parquet（`data/processed/a_data.parquet`），没有该文件时自动回退到 MySQL 事实表。

| 项 | CSV | Parquet | 提升 |
| --- | --- | --- | --- |
| 体积 | 40.2 MB | 5.6 MB | 7.2× |
| 读取耗时 | 0.22 s | 0.05 s | 4.4× |

自助法置信区间可以用 Spark 并行计算（需要 JDK 17，仓库不提交 JDK）：

```bash
# 首次使用：安装 pyspark（约 456 MB）并准备 JDK 17
.venv/bin/pip install pyspark
# JDK 可从 https://adoptium.net/ 下载，解压后设 JAVA_HOME
export JAVA_HOME=$PWD/.jdk/jdk-17.0.21.1+2

PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.spark_bootstrap --reps 10000
```

| 重抽次数 | 串行（仅重抽样） | Spark 计算 | Spark 含启动 | 加速比 |
| --- | --- | --- | --- | --- |
| 2,000 | 10.6 s | 5.6 s | 12.1 s | 启动成本抵消收益 |
| 10,000 | 52.5 s | 23.9 s | 30.7 s | 1.7× |

说明：Spark 的收益随重抽次数增加而显现；500 次的常规分析用串行即可，10,000 次用于论文级稳定 CI 时才有明显优势。点估计与串行完全一致，CI 差异 < 0.004（蒙特卡洛误差）。

## 四、方向 B：多病共存网络结构

### 研究问题

肥胖人群体内 10 种慢性病如何连成网；哪些病是枢纽、桥接者与门户；网络结构在肥胖与
非肥胖人群之间是否不同；网络位置是否携带超越患病数量的健康负担信息。

分析以五个预注册假设组织（H1 枢纽、H2 桥、H3 结构差异、H4 门户、H5 加速衰老），
结论以预注册口径加敏感性分析双重报告。

### 模块流水线

| 模块 | 内容 | 结果表 | 图 |
|---|---|---|---|
| 1 变量重构 | 编码核验与加权患病率 | T1、T1b | — |
| 2 关联结构 | 45 对加权 tetrachoric 加 lift | A 系列、pairwise | — |
| 3 网络与社区 | Louvain、中心性、PSU 自助稳定性 | T2 系列 | F1 |
| 4 门户疾病 | 两阶段加权 logistic | T4 | F2 |
| 5 分层对比 | 肥胖与非肥胖子网、1,000 次置换 | T3 系列 | F3、F4 |
| 6 负担回归 | 网络嵌入度到健康损失天数 | T6、T6b | F5 |
| 7 稳健性 | 就医可及性分层、权重与定义敏感性 | T7 系列 | F6 |

### 运行

```bash
uv sync                                                      # 安装方向 B 依赖
uv run python src/preprocessing/build_direction_b_dataset.py # 重建清洗数据
uv run python -m brfss_analysis.direction_b.recoding         # 依次运行七个模块
uv run python -m brfss_analysis.direction_b.association
uv run python -m brfss_analysis.direction_b.network
uv run python -m brfss_analysis.direction_b.gateway
uv run python -m brfss_analysis.direction_b.stratified
uv run python -m brfss_analysis.direction_b.burden
uv run python -m brfss_analysis.direction_b.robustness
```

七个 notebook 在 `notebooks/direction_b/` 下，每个对应一个模块，已全部执行并纳入
版本管理。全链路重跑约需 20 分钟。

## 五、主要结果

### 方向 A

| 指标 | 结果 |
|---|---|
| 总体加权肥胖率 | 33.33%，95% CI 33.02 至 33.68 |
| 州级极差 | 阿拉巴马 39.68% 对哥伦比亚特区 24.12%，差 15.6 个百分点 |
| 收入端点差 | 最低档 36.84% 对最高档 24.08%，差 12.8 个百分点，非单调 |
| 城乡差 | 农村 39.31% 对城市 32.87%，差 6.4 个百分点 |
| 集中指数 | −0.055，95% CI −0.061 至 −0.048，肥胖偏向低收入人群 |
| 加权 logistic | AUC 0.637，最高收入档 OR 0.66 |
| 行为聚类 | k 等于 9，轮廓系数 0.495，各类肥胖率 28.0% 至 48.9% |

### 方向 B

| 指标 | 结果 |
|---|---|
| 网络主干 | 心血管与代谢簇，心梗或冠心病为强度中心，慢阻肺为桥 |
| 结构等价 | 肥胖与非肥胖子网密度同为 0.29，置换 p 等于 0.997 |
| 门户疾病 | 糖尿病两阶段综合分断档第一，OR1 为 2.30，OR2 为 2.98 |
| 负担分裂 | 耦合强度对躯体负担 OR 1.31，对心理负担 OR 0.37，方向相反 |
| 稳健性 | 高可及性层边排序与主网 Spearman 相关 0.992 至 0.999 |

方向 B 的假设裁决：H4 成立（修正评分下糖尿病为第一门户），H1、H2、H3、H5 不成立。
四个假设同向证伪构成总叙事——肥胖是风险放大器，不是网络重接线者。

## 六、可视化交付与文档索引

| 文档 | 内容 |
|---|---|
| `docs/direction_a_proposal.md` | 方向 A 研究方案 |
| `docs/direction_b_proposal.md` | 方向 B 研究方案 |
| `docs/a_viz_brief.md` / `docs/a_viz_contract.md` | 方向 A 可视化任务说明与字段契约 |
| `docs/b_viz_brief.md` / `docs/b_viz_contract.md` | 方向 B 可视化说明与字段契约 |
| `src/preprocessing/build_direction_b_dataset.py` | 方向 B 清洗脚本与口径 |

方向 A 的交互图由可视化同学生成到 `src/visualization/figures/`，数据源是
`reports/direction_a/viz/`。方向 B 的六张定稿图在 `src/visualization/figures/b_figures/`，
每张图的数据源文件与规格见 `docs/b_viz_brief.md`。

## 七、环境与依赖

| 组件 | 说明 |
|---|---|
| Python | 方向 B 要求 3.12 至 3.12.x，由 uv 按 `pyproject.toml` 锁定；方向 A 在 3.14.4 上验证通过 |
| uv | 方向 B 依赖管理，锁定文件 `uv.lock` |
| pip + venv | 方向 A 依赖管理，`requirements.txt` |
| MySQL 8.0 | 仅方向 A 使用，Docker 启动 |
| networkx / samplics / statsmodels | 方向 B 核心依赖 |
| PyMySQL / pyarrow / scikit-learn | 方向 A 核心依赖 |

两套依赖并存是历史合并的结果：方向 B 的计算集中在抽样调查估计与网络分析，方向 A
增加了数据库链路。后续若要统一，建议以 uv 合并依赖并把方向 A 的数据库访问改为
可选组件。

## 八、已知限制

- 横截面数据，两个方向都只报告关联，不作因果推断。
- 州级覆盖缺三个州，地图类图表必须注明口径。
- 收入只有 7 档，方向 A 的集中曲线只有 8 个点，不做插值。
- 方向 A 加权 logistic 的 AUC 为 0.637，人口学变量对肥胖的解释力有限。
- 方向 B 的社区结论是弱分割（Q 等于 0.045），且依赖 tetrachoric 边权口径，换
  lift 定义后社区消失。
- 方向 B 的自报确诊存在漏诊风险，就医可及性分层已部分排除，残余构成效应无法
  完全分离。
- 疾病状态与肥胖同源于自报，方向 B 的横断面关联仍可能受共同方法偏倚影响。

## 九、参考

- CDC BRFSS 2025 数据与代码本：<https://www.cdc.gov/brfss/annual_data/annual_2025.html>
- BRFSS 历年数据汇总：<https://www.cdc.gov/brfss/annual_data/annual_data.htm>

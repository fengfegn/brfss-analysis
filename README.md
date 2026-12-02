# BRFSS Health Analysis

基于美国行为危险因素监测系统（BRFSS）数据，开展数据清洗、探索性分析、建模与可视化的四人协作项目。

## 一、项目结构与分支说明

```text
brfss-analysis/
├── data/
│   ├── raw/                       # A 提供的原始数据，保持原样
│   ├── processed/                 # 清洗和特征处理结果
│   └── README.md                  # 数据来源、文件共享和处理说明
├── docs/                          # 数据字典、协作约定
├── notebooks/
│   ├── preprocessing/             # 公共预处理探索
│   ├── direction_b/               # B 的探索与建模
│   ├── direction_c/               # C 的探索与建模
│   └── visualization/             # 可视化探索
├── src/brfss_analysis/
│   ├── preprocessing/             # 可复用的数据清洗与特征处理
│   ├── direction_b/               # B 的可复用分析代码
│   ├── direction_c/               # C 的可复用分析代码
│   └── visualization/             # 可复用的可视化代码
├── reports/
│   ├── results/direction_b/       # B 的指标、汇总表及说明
│   ├── results/direction_c/       # C 的指标、汇总表及说明
│   └── figures/                   # 需要共享的最终图表
├── tests/                         # 关键处理逻辑的测试
├── pyproject.toml                 # Python 依赖配置
├── uv.lock                        # Python 依赖锁文件
├── .python-version                # Python 版本
└── .gitignore                     # 不纳入 Git 的文件规则
```

项目采用一个仓库协作。A 准备数据及说明；小组确定公共预处理负责人；B、C 分别完成两个分析方向，并提供结果和指标说明；D 根据结果制作可视化。Notebook 用于交互式探索，需要复用的代码放入 `src/`。

Vue 前端计划由 D 在后续开发时加入，目前尚未创建前端目录或配置。B、C 应与 D 提前约定汇总结果的字段和含义。

建议使用以下分支；它们是协作命名约定，需在 Git 仓库建立后按任务创建：

| 分支 | 用途 |
| --- | --- |
| `main` | 稳定的共享主分支 |
| `feature/data-preprocessing` | 数据整理、清洗与特征处理 |
| `feature/direction-b` | B 的分析与建模 |
| `feature/direction-c` | C 的分析与建模 |
| `feature/visualization` | D 的可视化与 Vue 前端 |

每项任务从最新的 `main` 创建分支，完成后在 GitHub 发起 Pull Request，由其他成员检查并合并。尽量避免多人同时修改同一个 Notebook。详细约定见 [小组协作说明](docs/collaboration.md)。

## 二、Quick Start

### 1. 准备环境

安装 [Git](https://git-scm.com/) 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。项目使用 **Python 3.12**；如果本机没有对应版本，uv 通常会自动下载。

仓库上传 GitHub 后，组员可先克隆仓库并进入项目目录；已有项目目录的成员直接进入该目录即可：

```powershell
git clone <仓库地址>
cd brfss-analysis
```

### 2. 同步环境并启动 JupyterLab

在项目根目录运行：

```powershell
uv sync --locked
uv run jupyter lab
```

第一条命令按 `uv.lock` 同步依赖，第二条命令启动 JupyterLab。结束时在终端按 `Ctrl+C`。添加项目依赖使用 `uv add 包名`，添加开发工具使用 `uv add --dev 包名`，并将更新后的 `pyproject.toml` 与 `uv.lock` 一起提交。

### 3. 准备数据并开始分析

将 A 提供的原始文件放入 `data/raw/`，并按 [数据说明](data/README.md) 记录来源、调查年份和代码本。清洗后的数据放入 `data/processed/`；该目录的生成文件默认不提交。原始数据提交前应确认文件大小与使用条件；GitHub 普通 Git 仓库限制单个文件不超过 100 MiB。



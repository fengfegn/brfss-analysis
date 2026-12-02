# 小组协作约定

## 分工和交付

| 参与者 | 主要工作 | 建议交付 |
| --- | --- | --- |
| A | 准备 BRFSS 原始数据及资料 | 原始 CSV 或获取方式、来源及年份、对应代码本 |
| 公共预处理负责人 | 清洗数据并处理特征，负责人由小组确定 | 可重复的处理步骤、字段和数据版本说明 |
| B | 方向一的数据分析和建模 | `notebooks/direction_b/`、可复用代码、`reports/results/direction_b/` 中的小型结果与说明 |
| C | 方向二的数据分析和建模 | `notebooks/direction_c/`、可复用代码、`reports/results/direction_c/` 中的小型结果与说明 |
| D | 按结果制作可视化 | 绘图代码、图表及图表口径说明 |

B、C 的结果说明建议包含：数据与预处理版本、样本筛选条件、指标定义、模型和参数、输出文件字段，以及图表可以使用的结论。若作总体推断，应额外说明调查权重及复杂抽样设计的处理方法。预测模型结果应明确其评价范围和局限。

## 分支与合并

约定 `main` 为共享主分支；每项任务从最新的 `main` 创建分支，例如 `feature/data-preprocessing`、`feature/direction-b`、`feature/direction-c`、`feature/visualization`。以下是在已有 GitHub 仓库和远程分支后的示例：

```powershell
git switch main
git pull origin main
git switch -c feature/direction-b
# 完成任务并检查变更后
git add .
git commit -m "Add direction B analysis"
git push -u origin feature/direction-b
```

在 GitHub 发起 Pull Request，说明变更及验证方式，由其他成员检查后合并。分支名称和提交信息可按具体任务调整。避免多人同时编辑同一个 Notebook；公共文档或预处理代码有变动时提前沟通。

## 环境与文件

修改依赖使用 `uv add`（开发工具使用 `uv add --dev`），并一起提交 `pyproject.toml`、`uv.lock`。拉取更新后运行 `uv sync`。不要提交 `.venv/`、缓存、敏感信息或可重新生成的大型文件；原始 CSV 的获取和大文件共享方式见 [数据说明](../data/README.md)。

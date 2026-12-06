# 模块 2 交付说明:加权关联结构

- 日期:2026-12-06
- 代码:`src/brfss_analysis/direction_b/association.py`
- 输入:processed 33 列宽表 + `recoding.NODES`
- 输出:`pairwise_associations.csv`(55 行)、`A_tetrachoric.csv`、`A_lift.csv`、`A_phi.csv`、`02_association_summary.txt`(本目录)

## 口径

- 节点 = 10 病 + 自评健康差(GENHLTH≥4,fair/poor),共 11 个;
- 成对删除;权重 `_LLCPWT`;成对样本 n ≈ 31–35.4 万,Kish 有效样本量 ≈ 5 万+;
- tetrachoric ρ:潜双正态象限概率匹配求解(给定边缘分布下等价 ML);
- 显著性:Fisher z + Kish n_eff,Bonferroni α = 0.05/55 = 0.000909;
- **55/55 全部显著**(大样本必然结果),边筛选实际由 |ρ| 与 lift 排序承担。

## 关键发现一句

- 强度主干是**心血管-代谢轴**:ρ 最高为高血压-糖尿病 0.53、冠心病-卒中 0.53、高血压-冠心病 0.48;
- lift 最高为**冠心病-卒中 5.20、冠心病-肾病 4.08、冠心病-慢阻肺 3.78**——稀有但强共现的三元组;
- **抑郁与代谢节点几乎不连**:抑郁-糖尿病 ρ=0.088、抑郁-高血压 ρ=0.089,是全场最弱边之一——H2(抑郁为跨簇桥)待模块 3 社区结构检验,若抑郁自成一簇则 H2 将被证伪。

## 给可视化(D)

- `A_tetrachoric.csv` 可直接画弦图/热图(11×11 中文标签);
- top lift 列表可做"最强共现对"条形图。

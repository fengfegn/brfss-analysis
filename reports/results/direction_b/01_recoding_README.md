# 模块 1 交付说明:数据验收 + 加权患病率表 T1

- 日期:2026-12-06
- 代码:`src/brfss_analysis/direction_b/recoding.py`
- 输入:`data/processed/brfss2025_33变量_全样本.csv`(33 列,N = 356,158)
- 输出:`T1_weighted_prevalence.csv`、`T1b_prevalence_ratio.csv`、`01_recoding_report.txt`(本目录)

## 口径

- 患病率分母 = 该节点编码非缺失者(缺失不计入分母);
- 权重 `_LLCPWT`;方差 = Taylor 线性化(samplics 0.6.0);**78 个单 PSU 层按 skip 处理**(方差略偏乐观,已记录);
- CI:logit 尺度 Wald,避免小患病率出负界;
- PR:modified Poisson(Zou 2004)+ PSU 聚类稳健 SE。

## 关键结论一句

肥胖组相对非肥胖组的患病率比:糖尿病 2.15 最高,其次高血压 1.64、肾病 1.47、关节炎 1.45——单病种层面肥胖-糖尿病关联最强,但网络结构(模块 3)回答的是"谁连接谁"。

## 给可视化(D)

- T1 可做"10 节点患病率条形图 + CI 须线"(总体列);
- T1b 可做"PR 森林图"(按 PR 排序,参考线 PR=1)。

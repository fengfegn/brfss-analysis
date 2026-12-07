# -*- coding: utf-8 -*-
"""
任务 a：提取 22 个变量、处理特殊编码，并删除生理异常记录
策略：
  1. 特殊编码（7/9/77/99）置空
  2. 删除真实 BMI<15 与 BMI>=60 的 1,038 条生理异常
  3. 其余缺失值全部保留，不填充、不删行
输出：data/processed/data_a.csv（355,120 条 22 列）
"""

import pandas as pd
import numpy as np

RAW_PKL = r"C:\Users\zmjjikk\Doubao\chats\2026-12-01\new-chat\adolescent-obesity-analysis\data\raw\llcp2025_raw.pkl"
OUT_CSV = r"C:\Users\zmjjikk\Doubao\chats\2026-12-01\new-chat\brfss-analysis\gggmler\data\processed\data_a.csv"

# 22 个字段，按分析用途排序
COLS22 = [
    "_BMI5CAT", "_BMI5", "_STATE", "_URBSTAT", "_INCOMG1", "_EDUCAG",
    "_AGEG5YR", "_AGE_G", "SEXVAR", "_IMPRACE", "_LLCPWT", "_STSTR", "_PSU",
    "_TOTINDA", "_RFSMOK3", "_RFBING6", "_FRTLT1A", "_VEGLT1A", "SLEPTIM1",
    "GENHLTH", "DIABETE4", "_MICHD",
]

# 1. 读取原始数据并选 22 列
df = pd.read_pickle(RAW_PKL)
out = df[COLS22].copy()

# 2. 特殊编码置空
# 只有 9 置空的衍生变量
for c in ["_INCOMG1", "_EDUCAG", "_TOTINDA", "_RFSMOK3",
          "_RFBING6", "_FRTLT1A", "_VEGLT1A"]:
    out[c] = out[c].replace(9, np.nan)
# 7、9 都置空的问卷变量
for c in ["GENHLTH", "DIABETE4"]:
    out[c] = out[c].replace([7, 9], np.nan)
# 睡眠只剔除 77/99，9 小时保留
out["SLEPTIM1"] = out["SLEPTIM1"].replace([77, 99], np.nan)

# 3. 删除生理异常：真实 BMI（除以 100 还原）小于 15 或大于等于 60
real_bmi = out["_BMI5"] / 100
drop_mask = (real_bmi < 15) | (real_bmi >= 60)
out = out.loc[~drop_mask].copy()

# 4. 导出
out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

print("a 输出形状:", out.shape, "（应为 355120 行 22 列，删除 1038 条异常、保留缺失）")

# -*- coding: utf-8 -*-
"""
任务 b：提取 33 个变量并处理特殊编码
策略：保留全部 356,158 条样本，一条不删，仅把拒答/不知道编码置空，并做疾病二值化与极端 BMI 置空
输出：data/processed/data_b.csv
"""

import pandas as pd
import numpy as np

# 原始数据缓存（由 LLCP2025.XPT 用 pd.read_sas 读取后保存，读取更快）
RAW_PKL = r"C:\Users\zmjjikk\Doubao\chats\2026-12-01\new-chat\adolescent-obesity-analysis\data\raw\llcp2025_raw.pkl"
OUT_CSV = r"C:\Users\zmjjikk\Doubao\chats\2026-12-01\new-chat\brfss-analysis\gggmler\data\processed\data_b.csv"

# 需要保留的 33 个字段，按 6 层顺序排列
COLS33 = [
    "_BMI5CAT", "_BMI5", "BPHIGH6", "TOLDHI3", "DIABETE4", "_MICHD",
    "CVDSTRK3", "ASTHMA3", "CHCCOPD3", "ADDEPEV3", "CHCKDNY2", "HAVARTH4", "GENHLTH",
    "_PHYS14D", "_MENT14D",
    "_AGEG5YR", "_AGE80", "SEXVAR", "_RACEGR3", "_INCOMG1", "_EDUCAG", "EMPLOY1",
    "_TOTINDA", "_RFSMOK3", "SLEPTIM1",
    "_HLTHPL2", "PERSDOC3", "MEDCOST1", "CHECKUP1",
    "_LLCPWT", "_STSTR", "_PSU", "_LLCPWT2",
]

# 7、9 都要置空的 13 个字段（7=不知道，9=拒答）
NA_79 = ["BPHIGH6", "TOLDHI3", "DIABETE4", "CVDSTRK3", "ASTHMA3", "CHCCOPD3",
         "ADDEPEV3", "CHCKDNY2", "HAVARTH4", "GENHLTH", "PERSDOC3", "MEDCOST1", "CHECKUP1"]
# 只有 9 置空的 9 个字段
NA_9 = ["_PHYS14D", "_MENT14D", "_RACEGR3", "_INCOMG1", "_EDUCAG",
        "EMPLOY1", "_TOTINDA", "_RFSMOK3", "_HLTHPL2"]

# 1. 读取原始数据
df = pd.read_pickle(RAW_PKL)
# 2. 只挑出 33 个字段，copy 得到独立副本
out = df[COLS33].copy()

# 3. 特殊编码置空
for c in NA_79:
    out[c] = out[c].replace([7, 9], np.nan)
for c in NA_9:
    out[c] = out[c].replace(9, np.nan)
# 睡眠只剔除 77/99，9 小时是真实值要保留
out["SLEPTIM1"] = out["SLEPTIM1"].replace([77, 99], np.nan)

# 4. 疾病变量二值化：把非患病的细分类别合并
# 高血压：3=临界/前期、4=仅妊娠期，统一并入 2=非患病
out["BPHIGH6"] = out["BPHIGH6"].replace([3, 4], 2)
# 糖尿病：2=仅妊娠期、4=糖尿病前期，统一并入 3=非患病
out["DIABETE4"] = out["DIABETE4"].replace([2, 4], 3)

# 5. 极端 BMI 置空：_BMI5 隐含两位小数，>=7000 即真实 BMI>=70，属生理极端值
out.loc[out["_BMI5"] >= 7000, "_BMI5"] = np.nan

# 6. 导出 CSV（utf-8-sig 保证 Excel 打开中文正常）
out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

print("b 输出形状:", out.shape, "（应为 356158 行 33 列，未删任何样本）")

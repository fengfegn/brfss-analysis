"""分析表的字段定义。

`vin_data.csv` 保留 BRFSS 原始列名，数据库/Parquet 使用可读的英文列名。
这里集中维护两者的映射，避免分析脚本与导入脚本各写一份。
"""

from __future__ import annotations

# 数据库事实表与 Parquet 的列顺序（obese 为派生列）
FACT_COLUMNS = [
    "state_code", "urban_rural", "income_level", "edu_level", "age_group",
    "age_group6", "sex", "race_code", "weight", "stratum", "psu", "bmi",
    "bmi_cat", "obese", "no_exercise", "current_smoker", "binge_drink",
    "fruit_low", "veg_low", "sleep_hours", "gen_health", "diabetes", "mihd",
]

# CSV 中实际存在的列（不含派生列 obese）
CSV_TO_FACT = {
    "_BMI5CAT": "bmi_cat",
    "_BMI5": "bmi",
    "_STATE": "state_code",
    "_URBSTAT": "urban_rural",
    "_INCOMG1": "income_level",
    "_EDUCAG": "edu_level",
    "_AGEG5YR": "age_group",
    "_AGE_G": "age_group6",
    "SEXVAR": "sex",
    "_IMPRACE": "race_code",
    "_LLCPWT": "weight",
    "_STSTR": "stratum",
    "_PSU": "psu",
    "_TOTINDA": "no_exercise",
    "_RFSMOK3": "current_smoker",
    "_RFBING6": "binge_drink",
    "_FRTLT1A": "fruit_low",
    "_VEGLT1A": "veg_low",
    "SLEPTIM1": "sleep_hours",
    "GENHLTH": "gen_health",
    "DIABETE4": "diabetes",
    "_MICHD": "mihd",
}

PARQUET_COLUMNS = [c for c in FACT_COLUMNS if c != "obese"]

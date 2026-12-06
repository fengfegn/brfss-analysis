"""构建方向 B 分析数据集:从原始 LLCP2025.csv 抽取 33 列并做字段级清洗。

清洗规则依据 docs/direction_b_proposal.md §4.8(编码陷阱清单):
- 只做字段级置空/重编码,不做整行删除(listwise),保留全部 356,158 行;
- 拒答/不知道编码(7/9,睡眠为 77/99)统一置为缺失(NaN);
- BPHIGH6 的 3(临界/前期)、4(仅妊娠期)重编码为 2(非患病);
- DIABETE4 的 2(妊娠期)、4(糖尿病前期)重编码为 3(非患病);
- _BMI5 极端值(<1200 或 >7000,即 BMI<12 或 >70)置空,_BMI5CAT 以官方派生为准;
- _AGEG5YR 的 9 为 40-44 岁有效组,保留。

用法:
    python src/brfss_analysis/preprocessing/build_direction_b_dataset.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
RAW_CSV = Path(r"E:\Personal Information\04沈阳计算所\大数据\LLCP2025.csv")
OUT_CSV = REPO_ROOT / "data" / "processed" / "brfss2025_33变量_全样本.csv"

COLUMNS = [
    "_BMI5CAT", "_BMI5", "BPHIGH6", "TOLDHI3", "DIABETE4", "_MICHD",
    "CVDSTRK3", "ASTHMA3", "CHCCOPD3", "ADDEPEV3", "CHCKDNY2", "HAVARTH4",
    "GENHLTH", "_PHYS14D", "_MENT14D", "_AGEG5YR", "_AGE80", "SEXVAR",
    "_RACEGR3", "_INCOMG1", "_EDUCAG", "EMPLOY1", "_TOTINDA", "_RFSMOK3",
    "SLEPTIM1", "_HLTHPL2", "PERSDOC3", "MEDCOST1", "CHECKUP1",
    "_LLCPWT", "_STSTR", "_PSU", "_LLCPWT2",
]


def _keep_only(df: pd.DataFrame, col: str, valid) -> None:
    """将不在合法取值集合内的编码置为 NaN(就地修改)。"""
    df.loc[~df[col].isin(valid), col] = np.nan


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # —— 网络节点层 ——
    _keep_only(df, "_BMI5CAT", [1, 2, 3, 4])
    n_extreme = int(((df["_BMI5"] < 1200) | (df["_BMI5"] > 7000)).sum())
    df.loc[(df["_BMI5"] < 1200) | (df["_BMI5"] > 7000), "_BMI5"] = np.nan

    _keep_only(df, "BPHIGH6", [1, 2, 3, 4])          # 7/9 -> NaN
    df["BPHIGH6"] = df["BPHIGH6"].replace({3: 2, 4: 2})  # 临界/妊娠期 -> 非患病

    _keep_only(df, "TOLDHI3", [1, 2])                # 7/9 -> NaN(含跳过结构)

    _keep_only(df, "DIABETE4", [1, 2, 3, 4])         # 7/9 -> NaN
    df["DIABETE4"] = df["DIABETE4"].replace({2: 3, 4: 3})  # 妊娠期/前期 -> 非患病

    _keep_only(df, "_MICHD", [1, 2])
    for c in ["CVDSTRK3", "ASTHMA3", "CHCCOPD3", "ADDEPEV3", "CHCKDNY2", "HAVARTH4"]:
        _keep_only(df, c, [1, 2])                    # 7/9 -> NaN
    _keep_only(df, "GENHLTH", [1, 2, 3, 4, 5])       # 7/9 -> NaN

    # —— 功能负担结局层 ——
    _keep_only(df, "_PHYS14D", [1, 2, 3])            # 9 -> NaN
    _keep_only(df, "_MENT14D", [1, 2, 3])

    # —— 控制变量层 ——
    # _AGEG5YR: 1-14 全为有效组,9=40-44 岁不得置缺失;不做任何处理
    _keep_only(df, "_RACEGR3", [1, 2, 3, 4, 5])      # 9 -> NaN
    _keep_only(df, "_INCOMG1", [1, 2, 3, 4, 5, 6, 7])  # 9 -> NaN
    _keep_only(df, "_EDUCAG", [1, 2, 3, 4])          # 9 -> NaN
    _keep_only(df, "EMPLOY1", [1, 2, 3, 4, 5, 6, 7, 8])  # 9 -> NaN

    # —— 行为协变量 ——
    _keep_only(df, "_TOTINDA", [1, 2])               # 9 -> NaN
    _keep_only(df, "_RFSMOK3", [1, 2])               # 9 -> NaN
    df.loc[df["SLEPTIM1"].isin([77, 99]), "SLEPTIM1"] = np.nan  # 9 小时为真实值,保留

    # —— 医疗可及性层 ——
    _keep_only(df, "_HLTHPL2", [1, 2])               # 9 -> NaN
    _keep_only(df, "PERSDOC3", [1, 2, 3])            # 7/9 -> NaN
    _keep_only(df, "MEDCOST1", [1, 2])               # 7/9 -> NaN
    _keep_only(df, "CHECKUP1", [1, 2, 3, 4, 8])      # 7/9 -> NaN;8=从未体检,保留

    # —— 调查设计变量 —— 原样保留:_LLCPWT, _STSTR, _PSU, _LLCPWT2

    print(f"[clean] _BMI5 极端值置空 {n_extreme} 条(<1200 或 >7000,删值不删行)")
    return df


def report(df: pd.DataFrame) -> None:
    print(f"\n[clean] 输出行数 N = {len(df)}(原始应为 356,158)")
    w = df["_LLCPWT"]
    print(f"[clean] 权重检查: _LLCPWT min={w.min():.4f} max={w.max():.1f} "
          f"缺失={int(w.isna().sum())} | _STSTR 层数={df['_STSTR'].nunique()} "
          f"_PSU 数={df['_PSU'].nunique()}")

    print("\n[clean] 字段缺失率(%):")
    for c in COLUMNS:
        if c in ("_LLCPWT", "_LLCPWT2", "_STSTR", "_PSU"):
            continue
        print(f"  {c:11s} {df[c].isna().mean()*100:5.2f}")

    print("\n[clean] 关键取值集合:")
    for c in ["_BMI5CAT", "BPHIGH6", "TOLDHI3", "DIABETE4", "GENHLTH",
              "_AGEG5YR", "_INCOMG1", "EMPLOY1", "SLEPTIM1", "CHECKUP1"]:
        print(f"  {c:11s} -> {sorted(df[c].dropna().unique().tolist())}")

    print("\n[clean] 加权患病率 sanity check(应对齐原始全样本):")
    ref = {"_BMI5CAT==4": 30.0, "DIABETE4==1": 14.6, "_MICHD==1": 8.9,
           "HAVARTH4==1": 34.2, "ADDEPEV3==1": 21.0, "BPHIGH6==1": 41.3,
           "TOLDHI3==1": 37.9}
    for k, expect in ref.items():
        c, v = k.split("==")
        prev = float(np.average(df[c] == float(v), weights=w)) * 100
        flag = "OK" if abs(prev - expect) < 0.5 else "!!"
        print(f"  {c:11s} {prev:5.1f}% (期望≈{expect}%) {flag}")


def main() -> None:
    print(f"[clean] 读取 {RAW_CSV}")
    try:
        df = pd.read_csv(RAW_CSV, usecols=COLUMNS)
    except UnicodeDecodeError:
        df = pd.read_csv(RAW_CSV, usecols=COLUMNS, encoding="latin-1")

    df = clean(df)
    report(df)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"\n[clean] 已写出: {OUT_CSV} ({OUT_CSV.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()

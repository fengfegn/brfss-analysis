"""把分析结果导出为可视化交付包（reports/results/direction_a/viz/）。

运行：
    .venv/bin/python src/brfss_analysis/direction_a/scripts/export_viz.py

只依赖 reports/results/direction_a/*.csv，不连数据库，方便交给负责可视化的同学。

这个脚本是「分析」和「可视化」之间的交接层：
- 输入：分析流程产出的中间 CSV（state_rate.csv、gradients.csv 等）；
- 输出：viz/ 下按图表组织的交付文件 + kpi.json + manifest.json；
- 它做三件事：拆表（长表拆成每个图一个文件）、统一精度、落实抑制规则。
"""

from __future__ import annotations

# 延迟求值类型注解，避免旧版本 Python 解析 `list[str]` 这类注解时报错。

import json
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd

# ROOT 是仓库根目录。parents[4] 从脚本位置向上数：
#   [0] scripts  [1] direction_a  [2] brfss_analysis  [3] src  [4] 仓库根
ROOT = pathlib.Path(__file__).resolve().parents[4]
# 分析结果目录，也是本脚本的输入目录
RESULTS = ROOT / "reports" / "results" / "direction_a"
# 可视化交付目录，本脚本的输出目录
VIZ = RESULTS / "viz"
# 幂等创建输出目录，已存在不报错
VIZ.mkdir(parents=True, exist_ok=True)

# 抑制阈值：n 小于 50 的格子不展示 rate，只标 suppressed=1
MIN_N = 50
# 比例统一保留 6 位小数，与交付说明一致
RATE_DECIMALS = 6


def _read(name: str) -> pd.DataFrame:
    """从 RESULTS 目录读一个 CSV；缺文件直接退出并提示先跑分析流程。

    这里用 sys.exit 而不是抛异常，因为这是命令行脚本：
    用户看到一句人话提示比 traceback 更友好。
    """
    path = RESULTS / name
    if not path.exists():
        sys.exit(f"缺少 {path}，请先运行分析流程")
    return pd.read_csv(path)


def _round(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """就地把指定列四舍五入到 RATE_DECIMALS 位。

    只处理 df 里实际存在的列，避免某个 CSV 少列时报 KeyError；
    返回 df 只是方便链式调用，实际是原地修改。
    """
    for col in cols:
        if col in df.columns:
            df[col] = df[col].round(RATE_DECIMALS)
    return df


def main() -> None:
    # ---------- 读入全部输入 ----------
    # 州级结果：state_code / abbr / 中英文名 / region / n / rate / ci
    state = _read("state_rate.csv")
    # 梯度长表：dimension（income/edu/race/age/urban）+ level + label + n + rate + ci
    gradients = _read("gradients.csv")
    # 总体一行：rate / ci_lo / ci_hi / n
    overall = _read("overall_rate.csv")
    # 集中指数只有一行，取 iloc[0] 变成 Series
    conc = _read("concentration.csv").iloc[0]
    # 集中曲线：pop_share / obesity_share / equality
    curve = _read("concentration_curve.csv")
    # 州 × 收入矩阵：state_abbr / income_level / n / rate
    matrix = _read("state_income_matrix.csv")

    # ---------- 1. 州级 ----------
    # 复制一份再 round，避免修改原始 state（后面 KPI 还要用未 round 的原值算差值）
    state_out = _round(state.copy(), ["rate", "ci_lo", "ci_hi"])
    # 按 rate 降序输出，直接对应“排序条形图”的展示顺序
    state_out.sort_values("rate", ascending=False).to_csv(
        VIZ / "state_rate.csv", index=False)

    # ---------- 2-3. 收入 / 教育梯度 ----------
    # 从长表 gradients 里按 dimension 拆出两个文件。
    # 关键：按 level 排序，不是按 rate 排序——要展示梯度，不是排名。
    for dim, name in [("income", "income_gradient.csv"), ("edu", "edu_gradient.csv")]:
        g = gradients[gradients["dimension"] == dim].copy()
        g = g.sort_values("level")
        # 只保留交付约定的 6 列，rate/ci 保留 6 位小数
        _round(g, ["rate", "ci_lo", "ci_hi"])[["level", "label", "n", "rate", "ci_lo", "ci_hi"]] \
            .to_csv(VIZ / name, index=False)

    # ---------- 4. 城乡 ----------
    # 与梯度同构，只是 dimension == "urban"，level 1=城市、2=农村
    u = gradients[gradients["dimension"] == "urban"].copy()
    _round(u, ["rate", "ci_lo", "ci_hi"])[["level", "label", "n", "rate", "ci_lo", "ci_hi"]] \
        .to_csv(VIZ / "urban_rural.csv", index=False)

    # ---------- 5. 集中曲线与指数 ----------
    # 曲线：pop_share 横轴、obesity_share 纵轴、equality 是 45° 线
    _round(curve, ["pop_share", "obesity_share", "equality"]).to_csv(
        VIZ / "concentration_curve.csv", index=False)
    # 指数：单独一行，附带一句可直接用于图注的解释
    pd.DataFrame([{
        "index": round(float(conc["index"]), RATE_DECIMALS),
        "ci_lo": round(float(conc["ci_lo"]), RATE_DECIMALS),
        "ci_hi": round(float(conc["ci_hi"]), RATE_DECIMALS),
        "interpretation": "负值表示肥胖集中在收入较低的人群",
    }]).to_csv(VIZ / "concentration_index.csv", index=False)

    # ---------- 6. 州 × 收入热力图（n<50 抑制） ----------
    m = matrix.copy()
    # 先按 n 生成抑制标记：1 = 样本不足，需要置灰
    m["suppressed"] = (m["n"] < MIN_N).astype(int)
    # 被抑制的格子 rate 置空（pd.NA），不是置 0——
    # 0 会被误读成“肥胖率 0%”，空值才表示“样本不足、无法估计”。
    m.loc[m["suppressed"] == 1, "rate"] = pd.NA
    # 转为 float 再 round：pd.NA 参与 astype(float) 会变成 NaN，
    # 写 CSV 时就是空单元格，符合交付说明的“空字符串”约定。
    m["rate"] = m["rate"].astype(float).round(RATE_DECIMALS)
    m.to_csv(VIZ / "state_income_matrix.csv", index=False)

    # ---------- 7. KPI 卡片 ----------
    # 用 idxmax/idxmin 取极值行；注意这里用的是未 round 的 state，
    # 差值先用全精度算，最后再 round，避免先 round 再相减引入误差。
    s_max = state.loc[state["rate"].idxmax()]
    s_min = state.loc[state["rate"].idxmin()]
    # 收入、城乡梯度按 level 排序，取首尾档做对比
    inc = gradients[gradients["dimension"] == "income"].sort_values("level")
    urb = gradients[gradients["dimension"] == "urban"].sort_values("level")
    # 总体结果只有一行，取出来方便按列名访问
    rate_col = overall.iloc[0]

    kpi = {
        # 比例类字段：0–1，保留 6 位小数，展示时由前端乘 100
        "overall_rate": round(float(rate_col["rate"]), RATE_DECIMALS),
        "overall_ci": [round(float(rate_col["ci_lo"]), RATE_DECIMALS),
                       round(float(rate_col["ci_hi"]), RATE_DECIMALS)],
        "state_max": {"abbr": s_max["state_abbr"], "name": s_max["state_name_cn"],
                      "rate": round(float(s_max["rate"]), RATE_DECIMALS)},
        "state_min": {"abbr": s_min["state_abbr"], "name": s_min["state_name_cn"],
                      "rate": round(float(s_min["rate"]), RATE_DECIMALS)},
        # *_pp 是百分点：比例差 × 100，保留 1 位小数，前端直接加 "pp" 显示，不再乘 100
        "state_range_pp": round(float(s_max["rate"] - s_min["rate"]) * 100, 1),
        # 收入最低档 vs 最高档
        "income_low": round(float(inc.iloc[0]["rate"]), RATE_DECIMALS),
        "income_high": round(float(inc.iloc[-1]["rate"]), RATE_DECIMALS),
        "income_gap_pp": round(float(inc.iloc[0]["rate"] - inc.iloc[-1]["rate"]) * 100, 1),
        # 城乡：level 1=城市、2=农村，所以 iloc[0]=城市、iloc[1]=农村
        "urban": round(float(urb.iloc[0]["rate"]), RATE_DECIMALS),
        "rural": round(float(urb.iloc[1]["rate"]), RATE_DECIMALS),
        # 农村减城市，正数表示农村更高
        "urban_gap_pp": round(float(urb.iloc[1]["rate"] - urb.iloc[0]["rate"]) * 100, 1),
        "concentration_index": round(float(conc["index"]), RATE_DECIMALS),
        "n_analysis": int(rate_col["n"]),
    }
    # ensure_ascii=False 保留中文；indent=2 方便人读和 diff
    (VIZ / "kpi.json").write_text(json.dumps(kpi, ensure_ascii=False, indent=2),
                                  encoding="utf-8")

    # ---------- 8. manifest ----------
    # 元信息文件：生成时间、样本量、权重字段、CI 方法、抑制规则、每个文件行数与图表对应。
    # 做图注和答辩材料时可直接引用，避免口头解释和文件口径不一致。
    manifest = {
        # 带时区的本地时间，ISO 8601 格式，秒级精度
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source": "BRFSS 2025, fact_obesity",
        # 原始总记录数 vs 实际分析样本量，说明 dropna 口径
        "n_total": 355120,
        "n_analysis": int(rate_col["n"]),
        "weight": "_LLCPWT",
        "ci_method": "分层 PSU 集群自助法，500 次重抽，95% 区间",
        "rate_unit": "比例（0-1），展示时乘 100",
        "suppression": f"n < {MIN_N} 的格子 rate 置空并标记 suppressed=1",
        "files": {
            # rows 用 len(state_out)：州级实际导出行数（可用州/属地数）
            "state_rate.csv": {"rows": len(state_out), "chart": "州级排序/地图"},
            # 梯度行数从长表按 dimension 统计，和导出文件行数一致
            "income_gradient.csv": {"rows": int((gradients.dimension == "income").sum()), "chart": "收入梯度"},
            "edu_gradient.csv": {"rows": int((gradients.dimension == "edu").sum()), "chart": "教育梯度"},
            "urban_rural.csv": {"rows": int((gradients.dimension == "urban").sum()), "chart": "城乡对比"},
            "concentration_curve.csv": {"rows": len(curve), "chart": "集中曲线"},
            "concentration_index.csv": {"rows": 1, "chart": "集中指数标注"},
            "state_income_matrix.csv": {"rows": len(m), "chart": "州×收入热力图"},
            "kpi.json": {"rows": 1, "chart": "大屏指标卡"},
        },
    }
    (VIZ / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                       encoding="utf-8")

    # 打印导出的文件数，方便确认没有漏写
    print(f"已导出 {len(list(VIZ.glob('*')))} 个文件到 {VIZ}")


if __name__ == "__main__":
    # 作为脚本运行时执行主流程；被 import 时不执行
    main()
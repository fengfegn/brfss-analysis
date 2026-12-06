"""把分析结果导出为可视化交付包（reports/results/direction_a/viz/）。

运行：
    PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.export_viz

只依赖 reports/results/direction_a/*.csv，不连数据库，方便交给负责可视化的同学。
"""

from __future__ import annotations

import json
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[4]
RESULTS = ROOT / "reports" / "results" / "direction_a"
VIZ = RESULTS / "viz"
VIZ.mkdir(parents=True, exist_ok=True)

MIN_N = 50
RATE_DECIMALS = 6


def _read(name: str) -> pd.DataFrame:
    path = RESULTS / name
    if not path.exists():
        sys.exit(f"缺少 {path}，请先运行分析流程")
    return pd.read_csv(path)


def _round(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = df[col].round(RATE_DECIMALS)
    return df


def main() -> None:
    state = _read("state_rate.csv")
    gradients = _read("gradients.csv")
    overall = _read("overall_rate.csv")
    conc = _read("concentration.csv").iloc[0]
    curve = _read("concentration_curve.csv")
    matrix = _read("state_income_matrix.csv")

    # 1. 州级
    state_out = _round(state.copy(), ["rate", "ci_lo", "ci_hi"])
    state_out.sort_values("rate", ascending=False).to_csv(
        VIZ / "state_rate.csv", index=False)

    # 2-3. 收入 / 教育梯度
    for dim, name in [("income", "income_gradient.csv"), ("edu", "edu_gradient.csv")]:
        g = gradients[gradients["dimension"] == dim].copy()
        g = g.sort_values("level")
        _round(g, ["rate", "ci_lo", "ci_hi"])[["level", "label", "n", "rate", "ci_lo", "ci_hi"]] \
            .to_csv(VIZ / name, index=False)

    # 4. 城乡
    u = gradients[gradients["dimension"] == "urban"].copy()
    _round(u, ["rate", "ci_lo", "ci_hi"])[["level", "label", "n", "rate", "ci_lo", "ci_hi"]] \
        .to_csv(VIZ / "urban_rural.csv", index=False)

    # 5. 集中曲线与指数
    _round(curve, ["pop_share", "obesity_share", "equality"]).to_csv(
        VIZ / "concentration_curve.csv", index=False)
    pd.DataFrame([{
        "index": round(float(conc["index"]), RATE_DECIMALS),
        "ci_lo": round(float(conc["ci_lo"]), RATE_DECIMALS),
        "ci_hi": round(float(conc["ci_hi"]), RATE_DECIMALS),
        "interpretation": "负值表示肥胖集中在收入较低的人群",
    }]).to_csv(VIZ / "concentration_index.csv", index=False)

    # 6. 州 × 收入热力图（n<50 抑制）
    m = matrix.copy()
    m["suppressed"] = (m["n"] < MIN_N).astype(int)
    m.loc[m["suppressed"] == 1, "rate"] = pd.NA
    m["rate"] = m["rate"].astype(float).round(RATE_DECIMALS)
    m.to_csv(VIZ / "state_income_matrix.csv", index=False)

    # 7. KPI 卡片
    s_max = state.loc[state["rate"].idxmax()]
    s_min = state.loc[state["rate"].idxmin()]
    inc = gradients[gradients["dimension"] == "income"].sort_values("level")
    urb = gradients[gradients["dimension"] == "urban"].sort_values("level")
    rate_col = overall.iloc[0]
    kpi = {
        "overall_rate": round(float(rate_col["rate"]), RATE_DECIMALS),
        "overall_ci": [round(float(rate_col["ci_lo"]), RATE_DECIMALS),
                       round(float(rate_col["ci_hi"]), RATE_DECIMALS)],
        "state_max": {"abbr": s_max["state_abbr"], "name": s_max["state_name_cn"],
                      "rate": round(float(s_max["rate"]), RATE_DECIMALS)},
        "state_min": {"abbr": s_min["state_abbr"], "name": s_min["state_name_cn"],
                      "rate": round(float(s_min["rate"]), RATE_DECIMALS)},
        "state_range_pp": round(float(s_max["rate"] - s_min["rate"]) * 100, 1),
        "income_low": round(float(inc.iloc[0]["rate"]), RATE_DECIMALS),
        "income_high": round(float(inc.iloc[-1]["rate"]), RATE_DECIMALS),
        "income_gap_pp": round(float(inc.iloc[0]["rate"] - inc.iloc[-1]["rate"]) * 100, 1),
        "urban": round(float(urb.iloc[0]["rate"]), RATE_DECIMALS),
        "rural": round(float(urb.iloc[1]["rate"]), RATE_DECIMALS),
        "urban_gap_pp": round(float(urb.iloc[1]["rate"] - urb.iloc[0]["rate"]) * 100, 1),
        "concentration_index": round(float(conc["index"]), RATE_DECIMALS),
        "n_analysis": int(rate_col["n"]),
    }
    (VIZ / "kpi.json").write_text(json.dumps(kpi, ensure_ascii=False, indent=2),
                                  encoding="utf-8")

    # 8. manifest
    manifest = {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source": "BRFSS 2025, fact_obesity",
        "n_total": 355120,
        "n_analysis": int(rate_col["n"]),
        "weight": "_LLCPWT",
        "ci_method": "分层 PSU 集群自助法，500 次重抽，95% 区间",
        "rate_unit": "比例（0-1），展示时乘 100",
        "suppression": f"n < {MIN_N} 的格子 rate 置空并标记 suppressed=1",
        "files": {
            "state_rate.csv": {"rows": len(state_out), "chart": "州级排序/地图"},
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

    print(f"已导出 {len(list(VIZ.glob('*')))} 个文件到 {VIZ}")


if __name__ == "__main__":
    main()

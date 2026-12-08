"""读取已导出的方向 A 汇总表，核对清单并保留空值语义。"""

# 这些标准库负责读表、解析 JSON 和定位项目目录。
import csv
import json
from pathlib import Path

# 以源码位置推导项目根目录，移动或解压项目后仍能找到结果文件。
ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "reports" / "results"
FIGURES = ROOT / "reports" / "figures"

# 把页面使用的短键与七张汇总表的真实文件名对应起来。
TABLES = {
    "state": "state_rate",
    "income": "income_gradient",
    "edu": "edu_gradient",
    "urban": "urban_rural",
    "curve": "concentration_curve",
    "index": "concentration_index",
    "heat": "state_income_matrix",
}
# 按列名决定数值类型，地区缩写和文字标签作为字符串保留。
INTEGER = {"level", "n", "income_level", "suppressed"}
DECIMAL = {"rate", "ci_lo", "ci_hi", "index", "pop_share", "obesity_share", "equality"}


# 读取带表头的 CSV；utf-8-sig 同时兼容带签名和普通 UTF-8。
def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


# 将文本单元格转换为 JSON 所需类型，舍入留给展示层。
def typed_value(key, value):
    # 空值要先处理。否则在浏览器里 Number("") 会得到 0。
    if value == "":
        return None
    # 部分档号在原表写成 7.0，两步转换后得到整数 7。
    if key in INTEGER:
        return int(float(value))
    # 比例和区间需要保留小数位；未命中的列原样返回。
    if key in DECIMAL:
        return float(value)
    return value


# 组织分析元数据、首页指标和七张表，作为绘图的共同输入。
def load_results():
    folder = RESULTS / "direction_a" / "viz"
    # manifest 保存每个导出文件应有的行数，kpi 保存总体指标。后面分别用它们检查表是否读全、填写首页指标卡。
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    data = {
        "manifest": manifest,
        "kpi": json.loads((folder / "kpi.json").read_text(encoding="utf-8")),
    }
    # 逐表对照清单记录的行数，发现导出不完整时报告具体文件名。
    for key, stem in TABLES.items():
        filename = stem + ".csv"
        rows = read_table(folder / filename)
        if len(rows) != manifest["files"][filename]["rows"]:
            raise ValueError(f"{filename} 行数与 manifest.json 不一致，请重新导出结果")
        # DictReader 返回的每个单元格都是文本。逐行转换后，浏览器可以直接对 rate 作图、对 n 作比较，空单元格则会写成 JSON 的 null。
        data[key] = [{k: typed_value(k, v) for k, v in row.items()} for row in rows]
    # 地区按肥胖率降序排名，收入、教育和城乡沿分类编码排序。
    data["state"].sort(key=lambda row: row["rate"], reverse=True)
    # 收入图横轴依次表示从低到高的七个档位。这里按档号排序，才能在相邻两档之间看出肥胖率先升后降的变化。
    for key in ("income", "edu", "urban"):
        data[key].sort(key=lambda row: row["level"])
    # 逐格核对 n<50、抑制标记和空率值是否一致。
    for cell in data["heat"]:
        # 例如 n=43 的格子必须同时满足 suppressed=1、rate 为空。保留这一行才能在矩阵中画出灰格，并在悬停时说明有效人数。
        if cell["suppressed"] != int(cell["n"] < 50) or (
            cell["suppressed"] and cell["rate"] is not None
        ):
            raise ValueError(f"热力图小样本抑制标记与数据不符：{cell}")
    return data


def chart_specs(data):
    """图注与图共用一份结果，数值随分析结果更新。"""
    kpi = data["kpi"]
    # 排名的首末行给出地区极值，收入最高点要在全部档位中单独寻找。
    top, bottom = data["state"][0], data["state"][-1]
    income, edu, urban = data["income"], data["edu"], data["urban"]
    peak = max(income, key=lambda r: r["rate"])
    concentration = data["index"][0]
    # 0/1 标记求和得到抑制格数；下方六个元组同时供页面与报告图注使用。
    hidden = sum(c["suppressed"] for c in data["heat"])
    # 每条规格依次存放图表键、标题、数据来源和解读。build.py 按同一顺序拆包，页面卡片和第六章图注都使用这批结果。
    return [
        (
            "state",
            "各地区肥胖率排名",
            "state_rate.csv",
            f"{top['state_name_cn']} {top['rate']:.1%}，{bottom['state_name_cn']} {bottom['rate']:.1%}，两端相差 {kpi['state_range_pp']:.1f} 个百分点。",
        ),
        (
            "income",
            "收入与肥胖率",
            "income_gradient.csv",
            f"第 {peak['level']} 档最高（{peak['rate']:.1%}），最低与最高收入档分别为 {income[0]['rate']:.1%} 和 {income[-1]['rate']:.1%}。",
        ),
        (
            "edu",
            "教育程度与肥胖率",
            "edu_gradient.csv",
            f"{edu[0]['label']}组为 {edu[0]['rate']:.1%}，{edu[-1]['label']}组为 {edu[-1]['rate']:.1%}。",
        ),
        (
            "urban",
            "城乡肥胖率差距",
            "urban_rural.csv",
            f"城市 {urban[0]['rate']:.1%}，农村 {urban[1]['rate']:.1%}，相差 {kpi['urban_gap_pp']:.1f} 个百分点。",
        ),
        (
            "curve",
            "收入集中曲线",
            "concentration_curve.csv、concentration_index.csv",
            f"集中指数 {concentration['index']:.3f}（95% CI {concentration['ci_lo']:.3f} 至 {concentration['ci_hi']:.3f}）。{concentration['interpretation']}。",
        ),
        (
            "heat",
            "地区与收入交叉分布",
            "state_income_matrix.csv",
            f"{len(data['state'])} 个地区按收入分为 {len(income)} 档，可逐行比较同一地区的组间差距。{hidden} 格因样本量小于 50 而隐藏估计值。",
        ),
    ]

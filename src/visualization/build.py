"""从已有汇总结果生成可离线使用的网页、图注和可选的报告截图。"""

# 标准库负责命令参数、模板数据、路径和子进程，可单独构建 HTML。
import argparse
import json
import shutil
import subprocess
from html import escape
from pathlib import Path

from data import FIGURES, ROOT, chart_specs, load_results

# 源资产和输出文件名使用项目相对位置，页面跳转与 PNG 使用相同文件名。
HERE = Path(__file__).resolve().parent
FILES = {
    "state": "fig1_state_rate",
    "income": "fig2_income_gradient",
    "edu": "fig3_edu_gradient",
    "urban": "fig4_urban_rural",
    "curve": "fig5_concentration",
    "heat": "fig6_state_income_heatmap",
}
# 这些统计说明在总览、独立图和报告图注中共用。
METHOD = (
    "BRFSS 2025 · 按 _LLCPWT 加权；所列 95% 区间采用分层 PSU 集群自助法（500 次）。"
)
COVERAGE = (
    "覆盖 47 个州、哥伦比亚特区、关岛及波多黎各。加利福尼亚、密西西比和内华达缺少数据。"
)
# 依次登记方向 B 定稿图的文件名、标题、结果解读和分析表，供页面与图注复用。
B_FIGURES = [
    (
        "F1_comorbidity_network",
        "全样本共病网络",
        "心梗或冠心病的节点强度最高，慢阻肺的桥强度最高。社区分割较弱（Q = 0.045）。",
        "T2_centrality.csv",
    ),
    (
        "F2_gateway_forest",
        "门户疾病的两阶段关联",
        "按修正综合评分 G_sum 排序，糖尿病居首，两阶段比值比分别为 2.30 和 2.98。调查无法确定发病顺序。",
        "T4_gateway.csv",
    ),
    (
        "F3_stratified_metrics",
        "肥胖与非肥胖组的网络指标",
        "两组加权密度均为 0.29，观测差为 0，密度差置换检验 p = 0.997。",
        "T3a_group_metrics.csv、T3d_permutation.csv",
    ),
    (
        "F4_age_density",
        "年龄分层与网络密度",
        "18–44 岁肥胖组与非肥胖组的密度为 0.279 和 0.260。非肥胖组在中年段达到峰值。",
        "T3c_age_stratified.csv、T3e_matrix_correlation.csv",
    ),
    (
        "F5_burden_forest",
        "共病关联与健康负担",
        "调整多病计数后，平均耦合强度与躯体及心理不健康天数达 14 天的比值比方向相反。",
        "T6_burden.csv",
    ),
    (
        "F6_edge_stability",
        "就医可及性与边权稳定性",
        "高可及性各层的边排序与主网接近，低可及性层的偏离程度依分层变量而异。",
        "T7a_accessibility_stratified.csv",
    ),
]


# 生成两方向的导航，根据当前页标记活动标签。
def navigation(page):
    sections = [("index", "肥胖分布"), ("network", "多病共存")]
    links = "".join(
        f'<a href="{key}.html" class="{"active" if page == key else ""}">{label}</a>'
        for key, label in sections
    )
    return f'<header><div class="brand"><i aria-hidden="true">▥</i>健康数据观察<span>BRFSS / 2025</span></div><nav>{links}</nav></header>'


# 将正文、样式和脚本装入同一份 UTF-8 网页；纯图件页可省略脚本。
def html_page(title, content, style, scripts=""):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · BRFSS 2025</title><style>{style}</style></head>
<body>{content}{scripts}</body></html>"""


# 地区输入框以缩写作为候选值，同时展示中英文名称供查找。
def controls(data):
    # 候选列表把标准地区缩写作为提交值，中英文名称供用户辨认。实际定位由 interaction.js 在浏览器中完成。
    options = "".join(
        f'<option value="{s["state_abbr"]}">{escape(s["state_name_cn"])} · {escape(s["state_name_en"])}</option>'
        for s in data["state"]
    )
    # 表单仅在本地处理；显式指定翻页按钮类型可避免意外提交搜索。
    return f"""<form id="regions" class="controls">
<label for="query">地区定位</label><input id="query" list="states" placeholder="中文名 / 英文名 / 缩写" autocomplete="off">
<datalist id="states">{options}</datalist><button>定位</button>
<button type="button" id="previous" aria-label="上一组地区">‹</button>
<output id="range" aria-live="polite"></output><button type="button" id="next" aria-label="下一组地区">›</button>
<button type="button" id="reset">重置</button><span id="feedback" role="status"></span></form>"""


# 由一条规格生成卡片，详情页提供报告图下载，总览提供单图入口。
def card(spec, single=False):
    # key 串起结果表、图表容器和前端绘图函数。例如 income 卡片会生成 plot-income 容器，并由 incomeLine 提供折线配置。
    key, title, source, caption = spec
    if single:
        link = f'<a class="detail-link" href="png/{FILES[key]}.png" download>下载报告图 ↓</a>'
    else:
        link = f'<a class="detail-link" href="{FILES[key]}.html" aria-label="打开{title}完整图">展开 ↗</a>'
    # 副标题说明单位、区间或色标，让读者知道如何读图。
    subtitle = {
        "state": "加权肥胖率（%） · 95% 区间",
        "income": "全调查地区 · 阴影为 95% 区间",
        "edu": "全调查地区 · 误差线为 95% 区间",
        "urban": "全调查地区 · 误差线为 95% 区间",
        "curve": "累计肥胖份额对累计人口份额 · 虚线为平等线",
        "heat": "加权肥胖率（%） · 由浅至深递增，灰色为数据不足",
    }[key]
    # 单图与截图另附来源；涉及地区排名和矩阵时补充覆盖范围。
    note = (
        f'<small class="source">{escape(source)} · {METHOD} {COVERAGE if key in ("state", "heat") else ""}</small>'
        if single
        else ""
    )
    return f'''<article class="card" data-key="{key}"><div class="cardhead"><div><h2>{title}</h2>
<p class="subtitle">{subtitle}</p></div>{link}</div><div class="plot" id="plot-{key}" role="img" aria-label="{title}"></div>
<div class="caption">{escape(caption)}</div>{note}</article>'''


# 标题与样本说明始终由 HTML 排版，横幅照片由 CSS 引入。
def hero(title, description):
    return f'<section class="hero"><div><p>美国成人健康调查　/　2025</p><h1>{title}</h1><p>{description}</p></div></section>'


# 根据 kpi.json 构造四个指标卡，再装配地区控制栏和六张图。
def overview(data, specs):
    k = data["kpi"]
    # 总体率使用百分比格式，已换算的百分点差直接保留一位，集中指数保留三位。
    cards = [
        (
            "总体加权肥胖率",
            f"{k['overall_rate']:.1%}",
            f"95% CI　{k['overall_ci'][0]:.1%} – {k['overall_ci'][1]:.1%}",
        ),
        ("地区极差", f"{k['state_range_pp']:.1f}", "个百分点 · 最高与最低地区"),
        ("收入首尾差", f"{k['income_gap_pp']:.1f}", "个百分点 · 最低与最高档"),
        ("收入集中指数", f"{k['concentration_index']:.3f}", "负值表示偏向较低收入人群"),
    ]
    # 将每个指标的名称、数值、解释渲染为并列卡片。
    metrics = "".join(
        f"<section><span>{label}</span><strong>{value}</strong><small>{hint}</small></section>"
        for label, value, hint in cards
    )
    intro = hero(
        "美国成人肥胖分布", f"覆盖 {len(data['state'])} 个州级地区 · {k['n_analysis']:,} 人进入总体估计"
    )
    return (
        navigation("index")
        + f'<main class="overview">{intro}<div class="metrics">{metrics}</div>'
        + '<div class="toolbar"><h2>地区与人群差异</h2>'
        + controls(data)
        + "</div>"
        + '<div class="grid">'
        + "".join(card(s) for s in specs)
        + "</div>"
        + f"<footer>{METHOD} {COVERAGE}</footer></main>"
    )


# 按 F1 至 F6 顺序复用分析侧图件，在网页中展示 SVG 并提供 PNG 下载。
def network_page():
    items = []
    # 方向 B 每条配置对应一张分析侧生成的图。stem 用来定位 SVG 原图和 PNG 下载文件，finding 与 source 分别作为读图说明和数据出处。
    for stem, title, finding, source in B_FIGURES:
        # 同时检查两种格式，避免交付时查看原图或下载按钮指向缺失文件。
        for suffix in (".svg", ".png"):
            if not (FIGURES / "b_figures" / (stem + suffix)).is_file():
                raise FileNotFoundError(stem + suffix)
        # 将每张定稿图与对应的结果解读和表名放在同一卡片。
        items.append(f'''<article class="network-card"><a href="b_figures/{stem}.svg">
        <img src="b_figures/{stem}.svg" alt="{title}，点击查看原图"></a><div><h2>{title}</h2>
        <p>{finding}</p><small>数据表　{source}</small><a href="b_figures/{stem}.png" download>下载报告图 ↓</a></div></article>''')
    return (
        navigation("network")
        + "<main>"
        + hero(
            "多病共存网络",
            "10 种自报慢性病 · 356,158 条调查记录，各项分析采用相应有效样本",
        )
        + '<div class="netgrid">'
        + "".join(items)
        + "</div></main>"
    )


# 命令默认构建网页，传入 --png 时额外运行浏览器截图。
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--png", action="store_true", help="同时使用本机 Edge/Chrome 生成报告用图"
    )
    args = parser.parse_args()
    # 先加载并核对汇总数据，再计算六张图各自的说明。
    data = load_results()
    specs = chart_specs(data)
    # 准备输出目录，复制可离线使用的首页横幅。
    FIGURES.mkdir(parents=True, exist_ok=True)
    assets = FIGURES / "assets"
    assets.mkdir(exist_ok=True)
    shutil.copyfile(
        HERE / "assets/community-banner.jpg", assets / "community-banner.jpg"
    )
    style = (HERE / "style.css").read_text(encoding="utf-8")
    # 序列化为标准 JSON；转义小于号，阻止文本中的标签结束数据块。
    # 保留中文使地区名可直接阅读；禁止 NaN 使浏览器能用 JSON.parse 解析。小样本的空率值已在读表阶段转换为 None，写入时成为 null。
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace(
        "<", r"\u003c"
    )
    # 内嵌数据、渲染库和图表逻辑，以支持 file://、断网演示和单个 HTML 的独立传阅。
    scripts = f'<script id="dataset" type="application/json">{payload}</script>'
    # 先加载 ECharts，再定义绘图函数，最后绑定需要这些函数的交互。
    # charts.js 先读取 dataset 并定义 incomeLine 等函数；interaction.js 随后才会查找页面容器并调用这些函数，加载顺序对应二者的依赖关系。
    for file in ("vendor/echarts-5.6.0.min.js", "charts.js", "interaction.js"):
        code = (
            (HERE / file).read_text(encoding="utf-8").replace("</script", r"<\/script")
        )
        scripts += f"<script>{code}</script>"
    # 创建方向 A 总览和方向 B 图件页；独立单图在下方逐个追加。
    pages = {
        "index": html_page("肥胖分布", overview(data, specs), style, scripts),
        "network": html_page("多病共存", network_page(), style),
    }
    # 在报告图注开头写明方向 A 的权重、区间与地区口径。
    captions = [
        "# 第 6 章图表说明",
        "",
        "## 方向 A　肥胖分布",
        "",
        METHOD,
        "",
        COVERAGE,
        "",
    ]
    # 依次生成 A 的独立图页，只有带地区维度的图才添加搜索控件。
    for number, spec in enumerate(specs, 1):
        key, title, source, finding = spec
        # 排名和地区收入矩阵需要搜索、翻页；收入梯度等图展示全部覆盖地区的汇总值，直接复用同一张卡片即可。
        widgets = controls(data) if key in ("state", "heat") else ""
        content = (
            navigation("index")
            + '<main class="single"><a class="back" href="index.html">← 返回总览</a>'
            + widgets
            + card(spec, single=True)
            + "</main>"
        )
        pages[FILES[key]] = html_page(title, content, style, scripts)
        captions.extend(
            [
                f"**图 6-{number}　{title}**",
                "",
                finding,
                "",
                f"数据来源：direction_a/viz/{source}",
                "",
            ]
        )
    captions.extend(
        [
            "## 方向 B　多病共存",
            "",
            "来自 356,158 条调查记录，各项分析采用相应有效样本。图中报告横截面关联。",
            "",
        ]
    )
    # 方向 B 的图号承接方向 A，并列出每张图的专属分析表。
    for number, (_, title, finding, source) in enumerate(B_FIGURES, 7):
        captions.extend(
            [
                f"**图 6-{number}　{title}**",
                "",
                finding,
                "",
                f"数据来源：direction_b/{source}",
                "",
            ]
        )
    # 按相对文件名写入 UTF-8 页面，随后保存与同批页面匹配的图注。
    for name, page in pages.items():
        (FIGURES / (name + ".html")).write_text(page, encoding="utf-8")
    (ROOT / "docs" / "第6章图表说明.md").write_text(
        "\n".join(captions), encoding="utf-8"
    )
    # 把六个图文件名交给 Node 截图，子进程出错时将失败返回给启动脚本。
    if args.png:
        subprocess.run(
            ["node", str(HERE / "export_png.cjs"), *FILES.values()], check=True
        )
    print(f"已生成 {len(pages)} 个离线页面：{FIGURES}")


# 直接运行此文件才启动构建；导入函数时不会自动写文件。
if __name__ == "__main__":
    main()

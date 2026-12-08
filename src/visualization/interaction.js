"use strict";

// 截图时展开全部地区，单图每页 12 个，总览每页 5 个。
if (inReport) document.body.classList.add("report");
const pageSize = inReport ? survey.state.length : isSingle ? 12 : 5;
// 按图表键保存实例。start 记录页首索引，selected 保存当前地区缩写。
const charts = new Map();
let start = 0;
let selected = "";

// 两张地区图共享分页和当前地区，其他四张图仍表示全调查地区。
function drawRegionCharts() {
    // slice 的右端不包含在结果中。例如首页 start 为 0、pageSize 为 5，两张地区图都只接收排名前五的地区。
    const rows = survey.state.slice(start, start + pageSize);
    // charts 按图名保存 ECharts 实例。独立排名页只有 state，总览同时有 state 和 heat；分别检查后，用同一批 rows 和 selected 更新已有图。
    if (charts.has("state")) charts.get("state").setOption(groupBars(rows, true, selected), true);
    if (charts.has("heat")) charts.get("heat").setOption(heatmap(rows, selected), true);
    // 更新当前展示的排名范围，在首页或末页禁用相应翻页按钮。
    const range = document.getElementById("range");
    if (range) {
        range.textContent = (start + 1) + "–" + (start + rows.length) + " / " + survey.state.length;
        document.getElementById("previous").disabled = start === 0;
        document.getElementById("next").disabled = start + pageSize >= survey.state.length;
    }
}

// 将命中地区的排名索引除以每页大小并向下取整，求出它所在页的起点。
function selectRegion(row) {
    // 搜索 PR 或点击波多黎各的条形都会进入这里。缩写用于两张图匹配记录，中文名称用于回填输入框。
    selected = row.state_abbr;
    // 例如某地区排第 13，数组下标是 12。首页每页 5 个，向下取整得到页首下标 10，页面就会显示第 11 至 15 名。
    start = Math.floor(survey.state.indexOf(row) / pageSize) * pageSize;
    document.getElementById("query").value = row.state_name_cn;
    document.getElementById("feedback").textContent = "已定位 " + selected;
    drawRegionCharts();
}

// 只有包含地区维度的页面才有搜索表单，其他页面直接跳过控件绑定。
function bindControls() {
    const form = document.getElementById("regions");
    if (!form) return;
    // 拦截表单的默认跳转，在内存中的地区表匹配用户输入。
    form.addEventListener("submit", event => {
        event.preventDefault();
        // 去掉首尾空格并统一英文字母大小写，使 pr、PR 和带空格的输入都能匹配同一缩写。中文名也放进候选字段供精确或部分匹配。
        const word = document.getElementById("query").value.trim().toLowerCase();
        const fields = r => [r.state_name_cn, r.state_name_en.toLowerCase(), r.state_abbr.toLowerCase()];
        // 优先匹配完整名称或缩写；部分匹配只有唯一命中时才自动定位。
        const exact = survey.state.find(r => fields(r).includes(word));
        const matches = word ? survey.state.filter(r => fields(r).some(v => v.includes(word))) : [];
        if (exact || matches.length === 1) selectRegion(exact || matches[0]);
        else document.getElementById("feedback").textContent = matches.length ? "请补全地区名" : "请输入有效地区";
    });
    // 翻页或重置时清除旧选中状态，防止前一页的提示残留。
    function move(position) {
        start = position;
        selected = "";
        document.getElementById("query").value = "";
        document.getElementById("feedback").textContent = "";
        drawRegionCharts();
    }
    // 前进与后退均按页长移动；回到第一页时索引为零。
    document.getElementById("next").onclick = () => move(start + pageSize);
    document.getElementById("previous").onclick = () => move(Math.max(0, start - pageSize));
    document.getElementById("reset").onclick = () => move(0);
}

// 遍历本页已有图表容器，通过 data-key 找到相应绘图函数。
for (const element of document.querySelectorAll(".plot")) {
    // 构建页面时卡片已写入 data-key。例如收入卡片的键是 income，这里将画布实例登记在同一键下，后面就能选用对应的绘图函数。
    const key = element.closest("article").dataset.key;
    const chart = echarts.init(element, null, {renderer: "canvas"});
    charts.set(key, chart);
    // 全国分组图只需绘制一次，地区分页时无需重算。
    if (key === "income") chart.setOption(incomeLine());
    if (key === "curve") chart.setOption(concentrationCurve(element));
    if (key === "edu" || key === "urban") chart.setOption(groupBars(survey[key], false, ""));
    // 两个地区图都把点击转换成同一个地区缩写，复用 selectRegion 完成联动。
    if (key === "state" || key === "heat") {
        chart.on("click", point => {
            // 点击排名条时地区缩写在 data.state，点击热力格时缩写在原始记录 data.cell 中。两种事件都用缩写找回地区表的同一行。
            const code = point.data?.state || point.data?.cell?.state_abbr;
            const row = survey.state.find(r => r.state_abbr === code);
            if (row) selectRegion(row);
        });
    }
    // 从绘图用的同一色档数组生成图例，追加灰色的缺失或抑制说明。
    if (key === "heat") {
        const legend = document.createElement("div");
        legend.className = "heat-legend";
        for (const band of [...heatBands, {color: "#b9bfc1", label: "数据不足"}]) {
            const tag = document.createElement("span");
            const swatch = document.createElement("i");
            swatch.style.background = band.color;
            tag.append(swatch, band.label);
            legend.append(tag);
        }
        element.after(legend);
    }
    // 容器宽高发生变化时调整画布，并重新计算集中曲线的等长坐标轴。
    // 窗口变窄时，resize 更新画布大小。集中曲线还依赖容器宽高计算正方形绘图区，所以需要重新生成配置才能保持平等线为 45°。
    new ResizeObserver(() => {
        chart.resize();
        if (key === "curve") chart.setOption(concentrationCurve(element));
    }).observe(element);
}
// 先绑定控件并绘制首页的地区数据，再设置就绪标记供截图程序等待。
bindControls();
drawRegionCharts();
document.body.dataset.ready = "true";


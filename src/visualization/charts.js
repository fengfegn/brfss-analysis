"use strict";

// 图表层只接受导出表中的点估计和区间。所有计算均为单位转换或展示定位。
// build.py 把七张结果表写进 HTML 的 dataset 元素。解析一次后，六张图按键取表，例如 survey.income 是按收入档位排好的记录。
const survey = JSON.parse(document.getElementById("dataset").textContent);
// 图表共享颜色和中文字体，让同类度量在不同图上保持一致。
const teal = "#14776e";
const ink = "#213f40";
const muted = "#516d6d";
const line = "#dce7e3";
const font = '"Microsoft YaHei", "PingFang SC", sans-serif';
// rate、ci_lo 和 ci_hi 在输入中是比例，只有展示时才转换为百分数。
// 例如收入第 2 档的 rate 为 0.390289，提示框显示 39.0%。坐标和区间仍使用原始小数，避免先舍入影响图形位置。
const pct = value => (value * 100).toFixed(1) + "%";
// 报告、单图和总览使用不同字号，适配各自的可读空间。
const inReport = new URLSearchParams(location.search).has("report");
const isSingle = Boolean(document.querySelector(".single"));
const labelSize = inReport ? 15 : isSingle ? 13 : 11;

// 提示框从同一行取点估计、区间与人数，避免将有效样本数误读为加权人口数。
function rateText(row, name) {
    return [name, "加权肥胖率　" + pct(row.rate),
        "95% CI　" + pct(row.ci_lo) + " – " + pct(row.ci_hi),
        "有效样本数　" + row.n.toLocaleString("zh-CN")].join("\n");
}

// 数值轴统一从零开始，用百分数刻度显示原始比例。
function valueAxis(max, interval) {
    return {type: "value", min: 0, max, interval,
        axisLabel: {formatter: value => Math.round(value * 100) + "%", color: muted, fontSize: labelSize},
        splitLine: {lineStyle: {color: line, type: "dashed"}}};
}

// 分类轴保留传入顺序；横向排名反转纵轴，使第一名位于最上方。
function category(labels, inverse = false) {
    return {type: "category", data: labels, inverse, axisTick: {show: false},
        axisLine: {lineStyle: {color: line}}, axisLabel: {color: ink, interval: 0, fontSize: labelSize}};
}

// 统一字体、绘图区和提示框；关闭动画以便截图稳定。
function base(grid, formatter) {
    return {animation: false, textStyle: {fontFamily: font, color: ink},
        grid, tooltip: {trigger: "item", confine: true, renderMode: "richText", formatter,
            backgroundColor: "#183c3a", borderColor: "#183c3a", textStyle: {color: "#fff", fontFamily: font}}};
}

// 自定义误差线：两端直接取分析表的上下限，横向排名与纵向分组图共用绘制逻辑。
function errorBars(rows, horizontal) {
    return {type: "custom", silent: true, z: 4,
        // 每组三个值按固定顺序交给 renderItem：分类索引、区间下限、区间上限。索引 i 同时对应条形的数据行，翻页后从当前页重新编号。
        data: rows.map((row, i) => [i, row.ci_lo, row.ci_hi]),
        renderItem: (_, api) => {
            // 由组索引和区间端点计算像素坐标，横向图与纵向图交换两个坐标分量。
            const i = api.value(0), lo = api.value(1), hi = api.value(2);
            const [x1, y1] = api.coord(horizontal ? [lo, i] : [i, lo]);
            const [x2, y2] = api.coord(horizontal ? [hi, i] : [i, hi]);
            // 区间由中间一段线和两端的短帽组成，端帽方向随图的方向变化。
            const segment = (a, b, c, d) => ({type: "line", shape: {x1: a, y1: b, x2: c, y2: d},
                style: {stroke: ink, lineWidth: inReport ? 2 : 1.3}});
            const cap = (x, y) => horizontal ? segment(x, y-3, x, y+3) : segment(x-4, y, x+4, y);
            const children = [segment(x1, y1, x2, y2), cap(x1, y1), cap(x2, y2)];
            // 在区间上界外侧标上点估计；总览排名保留空间，悬停仍能查看精确值。
            if (!horizontal || isSingle) {
                children.push({type: "text", style: {
                    text: pct(rows[i].rate), fill: ink, font: labelSize + "px " + font,
                    x: horizontal ? x2 + 6 : x2, y: horizontal ? y2 : y2 - 4,
                    align: horizontal ? "left" : "center", verticalAlign: horizontal ? "middle" : "bottom",
                }});
            }
            return {type: "group", children};
        }};
}

// 州排名、教育和城乡复用条形图逻辑，传入不同结果表和方向。
function groupBars(rows, horizontal, selected) {
    // 地区表的分类名来自 state_name_cn，教育和城乡表使用 label。下面只在总览中给较长的教育标签换行，提示框仍显示完整名称。
    const names = rows.map(row => row.state_name_cn || row.label);
    const labels = names.map(name => !isSingle && name === "大学毕业及以上" ? "大学毕业\n及以上" : name);
    // 将最高置信上界向上取整到十分位，保证误差线也在绘图区内。
    const maximum = Math.ceil(Math.max(...rows.map(row => row.ci_hi)) * 10) / 10;
    const scale = valueAxis(Math.max(0.5, maximum), 0.1);
    const option = base({left: horizontal ? 105 : 50, right: isSingle ? 70 : 28,
        top: horizontal ? 8 : 20, bottom: horizontal ? 25 : 46},
        point => rateText(rows[point.dataIndex], names[point.dataIndex]));
    // 横向用数值作横轴，纵向用数值作纵轴，分类轴与之配对。
    const categories = category(labels, horizontal);
    option.xAxis = horizontal ? scale : categories;
    option.yAxis = horizontal ? categories : scale;
    // 每根条绑定原表的率和地区缩写；选中地区另用强调色。
    const bars = rows.map((row, i) => ({
        value: row.rate, state: row.state_abbr,
        itemStyle: {color: row.state_abbr && row.state_abbr === selected ? "#b66d29" :
            (i === 0 && horizontal ? "#115d58" : teal), borderRadius: horizontal ? [0, 3, 3, 0] : [3, 3, 0, 0]},
    }));
    // 将点估计条形与透明交互的误差线叠放，悬停提示由条形提供。
    option.series = [{type: "bar", barMaxWidth: horizontal ? 16 : 58, data: bars}, errorBars(rows, horizontal)];
    return option;
}

// 按收入等级从低到高绘制，保留第二档高于第一档的局部转折。
function incomeLine() {
    // rows 中每一行对应一个收入档位；同一行的 level 决定横向位置，rate 决定圆点高度，ci_lo 和 ci_hi 决定该点上下的阴影范围。
    const rows = survey.income;
    const option = base({left: 48, right: 24, top: 17, bottom: 32}, p => rateText(rows[p.dataIndex], rows[p.dataIndex].label));
    option.xAxis = category(rows.map(r => "第" + r.level + "档"));
    option.xAxis.boundaryGap = false;
    option.yAxis = valueAxis(undefined, 0.1);
    // 下界作透明基底，叠加区间宽度，色带上沿即原表的上界。
    option.series = [
        // 第一层把堆叠起点垫到 ci_lo。折线隐藏且关闭鼠标响应，读者看到的是下一层填出的区间。
        {type: "line", stack: "ci", symbol: "none", silent: true, lineStyle: {opacity: 0}, data: rows.map(r => r.ci_lo)},
        // 第二层与第一层同属 ci 堆叠组，高度取上限减下限。两层相加正好到 ci_hi，绿色区域因此覆盖上下限之间的部分。
        {type: "line", stack: "ci", symbol: "none", silent: true, lineStyle: {opacity: 0},
            areaStyle: {color: "#a4d6ca", opacity: 0.8}, data: rows.map(r => r.ci_hi-r.ci_lo)},
        // 第三层独立绘制 rate。每个圆点对应一个收入档位，连线保留相邻档位间的升降。
        {type: "line", name: "加权肥胖率", symbol: "circle", symbolSize: isSingle ? 12 : 8,
            itemStyle: {color: teal}, lineStyle: {width: 3}, data: rows.map(r => r.rate)}];
    // 在同一档位同时命中多条系列时，按档位索引取出唯一原始记录。
    option.tooltip.trigger = "axis";
    option.tooltip.formatter = points => rateText(rows[points[0].dataIndex], rows[points[0].dataIndex].label);
    return option;
}

// 按原始累计份额绘制集中曲线，虚线表示完全平等时的参考位置。
function concentrationCurve(element) {
    const rows = survey.curve;
    // 保持两个份额轴等长，平等线在屏幕和报告中都呈 45°。
    const side = Math.max(30, Math.min(element.clientWidth - 84, element.clientHeight - 54));
    const left = Math.max(51, Math.floor((element.clientWidth - side) / 2) + 6);
    const option = base({left, width: side, height: side, top: 10}, point =>
        "累计人口份额　" + pct(point.value[0]) + "\n累计肥胖份额　" + pct(point.value[1]));
    // 两轴都使用 0 至 1 的范围，展示时改写为 0% 至 100%。
    option.xAxis = {...valueAxis(1, 0.25), name: "累计人口份额", nameLocation: "middle", nameGap: 29};
    option.yAxis = valueAxis(1, 0.25);
    // 每个横坐标表示从最低收入档开始累加的人口份额。相同横坐标处，实线高于参考线表示这些人群占全部肥胖者的份额高于其人口份额。
    option.series = [
        {name: "平等线", type: "line", silent: true, symbol: "none", lineStyle: {type: "dashed", color: "#8b9998"},
            data: rows.map(r => [r.pop_share, r.equality])},
        // 七档收入加原点共八个观测点，以直线相连，保留真实分组精度。
        {name: "累计肥胖份额", type: "line", smooth: false, symbol: "circle", symbolSize: isSingle ? 9 : 6,
            itemStyle: {color: teal}, lineStyle: {width: 3}, data: rows.map(r => [r.pop_share, r.obesity_share])}];
    return option;
}

// 色档按比例上界划分，翻页时保持相同阈值以便跨地区比较。
const heatBands = [
    {max: 0.2, color: "#e2f1eb", label: "<20%"}, {max: 0.3, color: "#b6dbce", label: "20–<30%"},
    {max: 0.4, color: "#78b9a7", label: "30–<40%"}, {max: 0.5, color: "#388b79", label: "40–<50%"},
    {max: Infinity, color: "#145e55", label: "≥50%"},
];

// 只绘制当前页的地区，将州缩写映射到本页行号，收入等级映射到列号。
function heatmap(regions, selected) {
    const visible = new Map(regions.map((row, i) => [row.state_abbr, i]));
    const levels = survey.income.map(row => row.level);
    const cells = survey.heat.filter(row => visible.has(row.state_abbr));
    // 单格详情取自原始 cell；小样本保留人数并显示抑制原因。
    const option = base({left: 105, right: 12, top: 6, bottom: 32}, p => {
        const row = p.data.cell;
        const name = regions[visible.get(row.state_abbr)].state_name_cn;
        const value = row.suppressed ? "样本不足" : row.rate === null ? "缺失" : pct(row.rate);
        return name + " · 第" + row.income_level + "档\n加权肥胖率　" + value + "\n有效样本数　" + row.n;
    });
    // 热力图的每一列是收入档位，每一行是本页地区。纵轴反向后，本页排名第一的地区会与旁边排名图的第一条对齐。
    option.xAxis = category(levels.map(i => "第" + i + "档"));
    option.yAxis = category(regions.map(r => r.state_name_cn), true);
    option.series = [{type: "heatmap", data: cells.map(row => {
        // 缺失和抑制走灰色分支，有效估计才参与颜色分档。
        const missing = row.suppressed || row.rate === null;
        const band = missing ? null : heatBands.find(b => row.rate < b.max);
        // 第三维仅作绘制占位，提示和报告标签始终读取原始 cell，保证缺失可见。
        return {value: [levels.indexOf(row.income_level), visible.get(row.state_abbr), row.rate ?? -1],
            cell: row, itemStyle: {color: band ? band.color : "#b9bfc1",
                borderColor: row.state_abbr === selected ? "#a46122" : "#fff", borderWidth: row.state_abbr === selected ? 2 : 1},
            // 独立图显示格内文字，深色格使用白字。比如 PR 第 7 档只有 43 条记录，文字读取抑制标记，显示“样本不足”。
            label: {show: isSingle, color: band && row.rate >= 0.4 ? "#fff" : ink,
                formatter: missing ? (row.suppressed ? "样本不足" : "缺失") : pct(row.rate), fontSize: labelSize}};
    })}];
    return option;
}


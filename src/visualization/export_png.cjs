"use strict";

// 路径模块负责跨磁盘文件定位，Playwright 驱动已安装的 Chromium 浏览器。
const path = require("node:path");
const fs = require("node:fs/promises");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright-core");

// 从 Python 传入的文件名生成报告图，并把总览截图保存到 docs。
async function main() {
    const folder = path.resolve(__dirname, "../../reports/figures");
    const output = path.join(folder, "png");
    await fs.mkdir(output, { recursive: true });
    // 默认使用 Edge；显式设置 BRFSS_BROWSER 时改用指定浏览器程序。
    const options = process.env.BRFSS_BROWSER
        ? { executablePath: process.env.BRFSS_BROWSER }
        : { channel: "msedge" };
    const browser = await chromium.launch({ ...options, headless: true });
    try {
        // 新建断网页面，在 1600 像素视口内验证本地资源能完整绘制。
        const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, offline: true });
        // 报告模式展开全部地区。截取整张卡片，保留标题、色标、置信区间和数据来源。
        for (const filename of process.argv.slice(2)) {
            // 把单图文件转换成浏览器可打开的本地 URL，再附加 report 参数。页面据此展开完整地区列表，使导出的热力图包含所有地区。
            const url = pathToFileURL(path.join(folder, filename + ".html"));
            url.searchParams.set("report", "1");
            await page.goto(url.href);
            // 等待页面完成初始化且画布出现，再等待字体完成加载，避免截到空图。
            await page.locator("body[data-ready=true] canvas").first().waitFor();
            await page.evaluate(() => document.fonts.ready);
            // 定位到卡片后只截取该元素，图题、图面、图注和来源随卡片一起保存；导出文件名与单图页对应。
            await page.locator(".card").screenshot({ path: path.join(output, filename + ".png") });
        }
        // 总览截图采用课程演示用的 1920×1080 尺寸，保留完整页面布局。
        await page.setViewportSize({ width: 1920, height: 1080 });
        await page.goto(pathToFileURL(path.join(folder, "index.html")).href);
        await page.locator("body[data-ready=true] .plot canvas").first().waitFor();
        await page.evaluate(() => document.fonts.ready);
        await page.screenshot({ path: path.resolve(folder, "../../docs/看板总览.png") });
    // 成功或失败都会关闭自动化浏览器并释放资源。
    } finally {
        await browser.close();
    }
}

// 打印错误并向上层命令返回失败状态，便于从构建日志定位原因。
main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});


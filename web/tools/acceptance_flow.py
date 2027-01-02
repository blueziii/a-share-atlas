# -*- coding: utf-8 -*-
"""P5 Step 3 第 4 页验收：资金研究（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_flow.py

产出：
    web/shots/flow-*.png                    截图证据
    web/shots/acceptance-flow-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 02 §3.3 资金页模块清单）：
  A 路由与架构：/research/flow 静态路由、研究子页互通、市场资金节跳转、旧 API 零改动、不加载旧 CSS
  B 首屏与真实数据：五节 / 日周月 / 核心 8 / 观察 13 / 异动 15 / 5 组 / 连续天数 / 口径文案
  C 图表真正可用：日周月切换 / 时间档 / 悬停 / 缩放 / 图例 / 缺失一致性 / 历史不足 / setData / 主题
  D 响应式与性能：1440 / 1024 / 390 无横滚、0 console error、重绘 < 100ms
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "web" / "shots"
BASE = "http://127.0.0.1:8600"
PAGE = "/research/flow"
RESULTS = []


def ok(group, name, detail=""):
    RESULTS.append({"group": group, "name": name, "status": "PASS", "detail": detail})
    print(f"  [PASS] {group} | {name}" + (f" — {detail}" if detail else ""))


def fail(group, name, detail=""):
    RESULTS.append({"group": group, "name": name, "status": "FAIL", "detail": detail})
    print(f"  [FAIL] {group} | {name}" + (f" — {detail}" if detail else ""))
    raise AssertionError(f"{group}/{name}: {detail}")


def check(group, name, cond, detail=""):
    if cond:
        ok(group, name, detail)
    else:
        fail(group, name, detail)


def js(pg, expr):
    return pg.evaluate(expr)


def new_page(browser, w=1440, h=950):
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    return ctx, pg, errs


def open_page(browser, path=PAGE, w=1440, h=950):
    ctx, pg, errs = new_page(browser, w, h)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(1500)
    return ctx, pg, errs


def no_errors(pg, errs, label, group="D 响应式"):
    check(group, f"{label} 无 console/page error", not errs, str(errs[:3]))
    sw, iw = js(pg, "document.documentElement.scrollWidth"), js(pg, "innerWidth")
    check(group, f"{label} 无横向滚动", sw <= iw, f"scrollWidth={sw} innerWidth={iw}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def http_status(path):
    op = urllib.request.build_opener(_NoRedirect)
    try:
        with op.open(BASE + path, timeout=25) as r:
            return r.status, r.headers.get("Location", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", ""), e.read()


def api_ok(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            return json.loads(r.read().decode("utf-8")).get("ok") is not False
    except Exception:
        return False


# ======================================================================
# A 路由与架构
# ======================================================================
def test_entry_routing(browser):
    print("\n[A] 路由与架构独立")
    G = "A 路由架构"
    c, _, body = http_status(PAGE)
    check(G, "/research/flow 200 且是资金页", c == 200 and b"page-flow.js" in body and
          b'data-page="flow"' in body, f"status={c}")
    check(G, "/research/valuation 仍可用", http_status("/research/valuation")[0] == 200)
    check(G, "/research/industry 仍可用", http_status("/research/industry")[0] == 200)
    c, loc, _ = http_status("/research")
    check(G, "/research 仍 301 到估值页", c == 301 and loc == "/research/valuation", f"{c} {loc}")
    for p in ("/api/share_history", "/api/today", "/api/index_history", "/api/industry_history",
              "/api/index_valuation", "/stock/api/stock?code=sh600519"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    check(G, "/v4/kit 旁路仍保留", http_status("/v4/kit")[0] == 200)
    check(G, "市场首页 / 未被破坏", http_status("/")[0] == 200)
    c, loc, _ = http_status("/home")
    check(G, "旧 /home 仍 301 到新市场首页", c == 301 and loc == "/", f"{c} {loc}")
    health = http_status("/health")[2].decode()
    check(G, "health 标注 Step 3 阶段且 pages 含 flow", "step3-" in health and "flow" in health)

    ctx, pg, errs = open_page(browser)
    paths = js(pg, "performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
    check(G, "只加载 /a/* 新资源，无 /static/", not any("/static/" in x for x in paths),
          str([x for x in paths if "/a/" in x or "/static/" in x]))
    check(G, "页面脚本只有 v4 四件套 + page-flow.js",
          set(x for x in paths if x.startswith("/a/")) ==
          {"/a/atlas.css", "/a/atlas-charts.js", "/a/ui.js", "/a/app.js", "/a/page-flow.js"},
          str([x for x in paths if x.startswith("/a/")]))
    old_ids = ["klineChart", "tempChart", "idxChart", "heatMode", "styleChart", "quotePrice"]
    check(G, "旧生产页 DOM id 一个未出现",
          not js(pg, "Array.from(document.querySelectorAll('[id]')).some(e=>" +
                 json.dumps(old_ids, ensure_ascii=False) + ".includes(e.id))"))
    check(G, "新前端壳与资金脚本就位",
          js(pg, "!!window.AtlasChart && !!window.AtlasUI && !!window.Atlas && document.body.dataset.page==='flow'"))
    check(G, "研究子页导航：估值 / 行业 / 资金 / 历史走势 / 阶段五页互通",
          js(pg, "Array.from(document.querySelectorAll('.research-nav a')).map(a=>a.getAttribute('href')).join(',')") ==
          "/research/valuation,/research/industry,/research/flow,/research/patterns,/research/regimes")
    no_errors(pg, errs, "资金页 1440", G)
    ctx.close()

    # 市场页资金节 → 资金研究（01 §5）
    ctx, pg, errs = open_page(browser, "/")
    pg.wait_for_function("document.body.dataset.marketReady==='1'", timeout=25000)
    href = js(pg, "document.querySelector('#sec-etf a[href*=\"/research/flow\"]') && "
                  "document.querySelector('#sec-etf a[href*=\"/research/flow\"]').getAttribute('href')")
    check(G, "市场资金节有「去资金研究」链接", href == "/research/flow", str(href))
    pg.click("#sec-etf a[href*='/research/flow']")
    pg.wait_for_url("**/research/flow", timeout=15000)
    pg.wait_for_function("document.body.dataset.flowReady==='1'", timeout=25000)
    check(G, "点击后落地资金页", pg.url.endswith("/research/flow"), pg.url)
    no_errors(pg, errs, "跨页跳转后资金页", G)
    ctx.close()


# ======================================================================
# B 首屏与真实数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与五节真实数据")
    G = "B 首屏数据"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.flowReady==='1'", timeout=25000)

    check(G, "页头核心池 / 历史 / 公示日 / 前一交易日",
          "8" in pg.inner_text("#fCoreCount") and "1216" in pg.inner_text("#fHist") and
          "2026-12-31" in pg.inner_text("#fAsOf") and "2026-12-30" in pg.inner_text("#fPrev"),
          pg.inner_text(".head-meta").replace("\n", " / ")[:160])
    check(G, "4 个页头状态 pill", js(pg, "document.querySelectorAll('#fHeadPills .chip').length") == 4)
    check(G, "口径警示：估算 ≠ 实际净流入 / 不是国家队 / 收盘清算后公布",
          "不是实际净流入" in pg.inner_text("#fHeadPills") and
          "国家队" in pg.inner_text("#fScopeNote") and "17:00" in pg.inner_text("#fScopeNote"),
          pg.inner_text("#fScopeNote")[:120].replace("\n", " "))
    check(G, "页头明确「不是国家队」与「收盘清算后」",
          "国家队" in pg.inner_text(".page-head") and "17:00" in pg.inner_text(".page-head"))
    secs = js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id)")
    check(G, "五节齐全（01 份额 / 02 净申购 / 03 核心池 / 04 分组 / 05 观察池）",
          secs == ["sec-share", "sec-net", "sec-core", "sec-groups", "sec-watch"], str(secs))

    check(G, "01 双轴 2 系列（份额左轴 / 上证右轴）",
          js(pg, "document.querySelector('#f-share').dataset.visibleSeries") == "2" and
          "右轴" in pg.inner_text("#f-share"))
    check(G, "01 周频 3y 档 156 点", js(pg, "document.querySelector('#f-share').dataset.points") == "156")
    check(G, "02 估算净申购柱 156 点 + 红绿口径",
          js(pg, "document.querySelector('#f-net').dataset.points") == "156" and
          "不是实际资金净流入" in pg.inner_text("#f-net"))
    check(G, "02 连续净申购 9 天 + 3 格统计",
          pg.inner_text("#fStreakDays") == "9" and
          js(pg, "document.querySelectorAll('#fStreakStats div').length") == 3 and
          "+419.0" in pg.inner_text("#fStreakStats") and "+172.6" in pg.inner_text("#fStreakStats"))
    check(G, "02 近 9 个公示日柱 + 合计",
          js(pg, "document.querySelector('#f-hist').dataset.points") == "9" and
          "801.3" in pg.inner_text("#fHistSrc"))
    check(G, "02 进出首位写明且强调只是估算",
          "华泰柏瑞沪深300ETF" in pg.inner_text("#fNetNote") and "不能当买卖信号" in pg.inner_text("#fNetNote"))
    check(G, "03 核心池 8 系列 + 表 8 行 + 覆盖 8/8",
          js(pg, "document.querySelector('#f-core').dataset.visibleSeries") == "8" and
          js(pg, "document.querySelectorAll('#fCoreTable tbody tr').length") == 8 and
          "8/8" in pg.inner_text("#fCoreCoverage"))
    check(G, "03 表含份额 / 变动 / 估算金额 / 当日涨跌",
          "份额(亿份)" in pg.inner_text("#fCoreTable") and "估算金额(亿)" in pg.inner_text("#fCoreTable") and
          "当日涨跌" in pg.inner_text("#fCoreTable"))
    check(G, "04 分组 5 柱 + 结构条 5 行 + 结构差 168",
          js(pg, "document.querySelector('#f-groups').dataset.points") == "5" and
          js(pg, "document.querySelectorAll('#fGroupBars .row').length") == 5 and
          "168.0" in pg.inner_text("#fGroupSpread"))
    check(G, "05 观察池 13 行", js(pg, "document.querySelectorAll('#fPoolTable tbody tr').length") == 13)
    check(G, "05 口径：估算金额 = 份额变动 × 收盘价",
          "份额变动 × 当日收盘价" in pg.inner_text("#sec-watch"))

    check(G, "5 个组件实例（同一套 AtlasChart.mount）", js(pg, "AtlasChart.registry().length") == 5,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    check(G, "覆盖 line / bars 两种图型",
          set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")) == {"line", "bars"})
    check(G, "每图都有已绘制标记", js(pg, "document.querySelectorAll('.atlas-chart[data-drawn=\"1\"]').length") == 5)
    feet = js(pg, "Array.from(document.querySelectorAll('.atlas-chart')).map(h=>h.querySelector('.chart-foot').textContent)")
    check(G, "图脚写来源 / 数据日期 / 口径", all("来源" in f and "口径" in f for f in feet),
          str([f[:46] for f in feet[:2]]))
    check(G, "页脚三栏：来源 / 口径 / 不做什么",
          js(pg, "document.querySelectorAll('.method > div').length") == 3 and
          "不是「国家队」" in pg.inner_text(".method") and "不做预测" in pg.inner_text(".method"))
    no_errors(pg, errs, "资金页 1440", G)
    pg.screenshot(path=str(SHOTS / "flow-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.flowReady==='1'", timeout=25000)
    SHARE, NET, CORE = "#f-share", "#f-net", "#f-core"

    def attr(k, sel=SHARE):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    n_reg = js(pg, "AtlasChart.registry().length")
    cid = js(pg, f"document.querySelector('{SHARE}').dataset.chartId")

    # ① 日 / 周 / 月切换（setData 不重建）
    pg.click('#fPeriod button[data-v="d"]')
    pg.wait_for_timeout(400)
    check(G, "频率切换：日频 3y 档 750 点", attr("points") == "750" and
          js(pg, "document.body.dataset.flowPeriod") == "d", f"points={attr('points')}")
    check(G, "频率切换：标题与净申购柱同步", "日频" in pg.inner_text(f"{SHARE} .chart-head") and
          attr("points", NET) == "750")
    check(G, "频率切换：setData 不重建实例",
          js(pg, "AtlasChart.registry().length") == n_reg and
          js(pg, f"document.querySelector('{SHARE}').dataset.chartId") == cid)
    pg.click('#fPeriod button[data-v="m"]')
    pg.wait_for_timeout(400)
    check(G, "频率切换：月频 3y 档 36 点", attr("points") == "36" and "月频" in pg.inner_text(f"{SHARE} .chart-head"))
    pg.click('#fPeriod button[data-v="w"]')
    pg.wait_for_timeout(400)
    check(G, "频率切换：回到周频 156 点", attr("points") == "156")

    # ② 时间档切换 + SVG 重绘
    before = attr("visible")
    pg.click(f'{SHARE} button[data-range-key="1y"]')
    pg.wait_for_timeout(300)
    check(G, "时间切换：1y 档 52 点", attr("range") == "1y" and attr("points") == "52",
          f"range={attr('range')} points={attr('points')}")
    check(G, "时间切换：可视窗口重算", attr("visible") != before, f"{before} -> {attr('visible')}")
    d1 = js(pg, f"document.querySelector('{SHARE} svg').innerHTML.length")
    pg.click(f'{SHARE} button[data-range-key="all"]')
    pg.wait_for_timeout(320)
    d2 = js(pg, f"document.querySelector('{SHARE} svg').innerHTML.length")
    check(G, "时间切换：SVG 实际重绘", d1 != d2, f"svg 长度 {d1} -> {d2}")

    # ③ 历史不足：周频 256 周 < 260 → 近5年档禁用
    dis = js(pg, f"Array.from(document.querySelectorAll('{SHARE} button[data-range-key]')).filter(b=>b.disabled).map(b=>b.dataset.rangeKey)")
    check(G, "历史不足：周频近5年档禁用", dis == ["5y"], str(dis))
    check(G, "历史不足：禁用档写明可用 256 点",
          js(pg, f"document.querySelector('{SHARE} button[data-range-key=\"5y\"]').title.includes('256')"),
          js(pg, f"document.querySelector('{SHARE} button[data-range-key=\"5y\"]').title"))
    check(G, "历史不足：图脚写明「历史不足：N 档窗口超出可用」",
          "历史不足" in pg.inner_text(f"{SHARE} .chart-foot"), pg.inner_text(f"{SHARE} .chart-foot")[:130])
    pg.click('#fPeriod button[data-v="m"]')
    pg.wait_for_timeout(400)
    dis_m = js(pg, f"Array.from(document.querySelectorAll('{SHARE} button[data-range-key]')).filter(b=>b.disabled).map(b=>b.dataset.rangeKey)")
    check(G, "历史不足：月频 61 月 ≥ 60 → 近5年档可用", dis_m == [], str(dis_m))
    pg.click('#fPeriod button[data-v="w"]')
    pg.wait_for_timeout(400)

    # ④ 缺失一致性：数据完整 → missing=0 且图脚不写缺失（不伪造缺口）
    check(G, "缺失一致性：完整数据 missing=0", attr("missing") == "0", f"missing={attr('missing')}")
    check(G, "缺失一致性：图脚不伪造「缺失」", "缺失" not in pg.inner_text(f"{SHARE} .chart-foot"))
    check(G, "缺失约定：文案写明缺日不补零", "缺日不补零" in pg.inner_text("#sec-net"))

    # ⑤ 悬停：份额图 tooltip
    pg.locator(f"{SHARE} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    box = pg.query_selector(f"{SHARE} svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .55, box["y"] + box["height"] * .45)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：tooltip 给总份额 / 上证 / 估算净申购",
          tip["on"] and "总份额" in tip["text"] and "上证指数" in tip["text"] and "估算净申购" in tip["text"],
          tip["text"][:110])
    check(G, "悬停：十字线可见",
          js(pg, f"document.querySelector('{SHARE} svg g[opacity=\"1\"] line[stroke-dasharray=\"3 3\"]') !== null"))

    # ⑥ 缩放
    pg.locator(f"{SHARE} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wb = pg.query_selector(f"{SHARE} .chart-canvas-wrap").bounding_box()
    y = wb["y"] + wb["height"] * .5
    pg.mouse.move(wb["x"] + wb["width"] * .25, y)
    pg.mouse.down()
    pg.mouse.move(wb["x"] + wb["width"] * .65, y, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    check(G, "缩放：拖拽框选生效", attr("zoom") != "none", f"zoom={attr('zoom')}")
    z1 = attr("zoom")
    pg.mouse.move(wb["x"] + wb["width"] * .5, y)
    pg.mouse.wheel(0, -120)
    pg.wait_for_timeout(300)
    check(G, "缩放：滚轮继续缩放", attr("zoom") != z1 and attr("zoom") != "none", f"{z1} -> {attr('zoom')}")
    pg.click(f"{SHARE} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom") == "none")

    # ⑦ 图例：核心池 8 → 7
    n_before = js(pg, f"document.querySelectorAll('{CORE} svg path').length")
    pg.click(f'{CORE} [data-legend="华夏科创50ETF"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "华夏科创50ETF" in attr("hidden", CORE), attr("hidden", CORE))
    check(G, "图例：可见系列 8 → 7 且少画一条线",
          attr("visibleSeries", CORE) == "7" and
          js(pg, f"document.querySelectorAll('{CORE} svg path').length") < n_before,
          f"visibleSeries={attr('visibleSeries', CORE)}")
    pg.click(f'{CORE} [data-legend="华夏科创50ETF"]')
    pg.wait_for_timeout(220)

    # ⑧ 净申购柱悬停（正负红绿）：先移开清除旧 tooltip，再精确落在某根柱上
    pg.mouse.move(5, 5)
    pg.wait_for_timeout(150)
    pg.locator(f"{NET} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    rb = pg.query_selector(f"{NET} svg rect[fill]:last-of-type").bounding_box()
    pg.mouse.move(rb["x"] + rb["width"] / 2, rb["y"] + rb["height"] / 2)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：净申购柱 tooltip 给估算金额与总份额",
          tip["on"] and "估算净申" in tip["text"] and "总份额" in tip["text"], tip["text"][:100])
    check(G, "净申购柱：红涨绿跌两色都存在",
          js(pg, f"(function(){{var s=document.querySelector('{NET} svg');var f=Array.from(s.querySelectorAll('rect[fill]')).map(r=>r.getAttribute('fill'));return f.some(x=>x.indexOf('--up')>=0)&&f.some(x=>x.indexOf('--down')>=0);}})()"))

    # ⑨ 观察池 / 异动切换
    pg.click('#fPool button[data-v="movers"]')
    pg.wait_for_timeout(350)
    check(G, "池切换：异动榜 15 行", js(pg, "document.querySelectorAll('#fPoolTable tbody tr').length") == 15 and
          js(pg, "document.body.dataset.flowPool") == "movers")
    check(G, "池切换：标题与口径跟随", "异动榜" in pg.inner_text("#fPoolTitle") and
          "不构成买卖建议" in pg.inner_text("#fPoolSub"))
    pg.click('#fPool button[data-v="watch"]')
    pg.wait_for_timeout(300)
    check(G, "池切换：回到观察池 13 行", js(pg, "document.querySelectorAll('#fPoolTable tbody tr').length") == 13)

    # ⑩ 主题切换
    js(pg, "window.__noReload = Math.random()")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "refreshAll 后 5 个实例与 SVG 仍在",
          js(pg, "AtlasChart.registry().length") == 5 and
          js(pg, "document.querySelectorAll('.atlas-chart svg').length") >= 5)
    pg.click(f'{SHARE} button[data-range-key="1y"]')
    pg.wait_for_timeout(280)
    check(G, "深色主题后时间切换仍可用", attr("range") == "1y")
    t0 = js(pg, "performance.now()")
    js(pg, "AtlasChart.refreshAll()")
    dt = js(pg, "performance.now()") - t0
    check(G, "refreshAll 重绘 < 100ms", dt < 100, f"{dt:.1f}ms")
    no_errors(pg, errs, "资金页交互全流程", G)
    pg.screenshot(path=str(SHOTS / "flow-dark.png"), full_page=True)
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "flow-1024.png"), (390, 844, "flow-mobile.png")):
        ctx, pg, errs = open_page(browser, PAGE, w, h)
        pg.wait_for_function("document.body.dataset.flowReady==='1'", timeout=25000)
        no_errors(pg, errs, f"资金页 {w}")
        pg.screenshot(path=str(SHOTS / name), full_page=True)
        ctx.close()


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            test_entry_routing(browser)
            test_first_screen(browser)
            test_interactions(browser)
            test_responsive(browser)
        finally:
            browser.close()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    out = {"base": BASE, "stage": "step3-flow", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-flow-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 3 资金页验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
    if failed:
        print("失败项：", [r["group"] + "/" + r["name"] for r in failed])
        return 1
    print("ACCEPTANCE PASSED")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print("ACCEPTANCE FAILED:", e)
        sys.exit(1)

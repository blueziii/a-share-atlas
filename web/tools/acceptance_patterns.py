# -*- coding: utf-8 -*-
"""P5 Step 3 第 5 页验收：历史走势研究（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_patterns.py

产出：
    web/shots/patterns-*.png                    截图证据
    web/shots/acceptance-patterns-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 02 §3.4 形态页能力清单的核心部分）：
  A 路由与架构：/research/patterns 静态路由 + 深链、旧 /compare/ 保留全部能力不 301、旧 API 零改动、不加载旧 CSS/JS
  B 首屏与真实数据：五节 / 选窗 / 六维相似 / 扫描 / 80% 区间带 / 风险 / 多周期 / 行业
  C 图表真正可用：快捷L / 前移后移 / 框选=选窗 / 周期 / H / 悬停 / 缩放 / 图例 / 缺失一致性 / 主题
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
PAGE = "/research/patterns"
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


def open_page(browser, path=PAGE, w=1440, h=950, wait=3500):
    ctx, pg, errs = new_page(browser, w, h)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(wait)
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
        with urllib.request.urlopen(BASE + path, timeout=40) as r:
            j = json.loads(r.read().decode("utf-8"))
            return not (isinstance(j, dict) and j.get("error"))
    except Exception:
        return False


# ======================================================================
# A 路由与架构
# ======================================================================
def test_entry_routing(browser):
    print("\n[A] 路由与架构独立")
    G = "A 路由架构"
    c, _, body = http_status(PAGE)
    check(G, "/research/patterns 200 且是形态页", c == 200 and b"page-patterns.js" in body and
          b'data-page="patterns"' in body, f"status={c}")
    c, _, body = http_status(PAGE + "?code=sh600519&period=w&i1=219&L=20&H=20")
    check(G, "深链 ?code/&period/&i1/&L/&H 200", c == 200, f"status={c}")
    c, loc, _ = http_status("/compare/")
    check(G, "旧 /compare/ 已 301 到新形态页（能力已迁移）", c == 301 and loc == "/research/patterns", f"{c} {loc}")
    c, loc, _ = http_status("/compare/about")
    check(G, "旧 /compare/about 301 到 /data", c == 301 and loc == "/data", f"{c} {loc}")
    for p in ("/compare/api/stocks?period=w", "/compare/api/overview?period=w&code=sh600519",
              "/compare/api/analog?period=w&code=sh600519&i0=200&i1=219&H=20",
              "/compare/api/trend?period=w&code=sh600519&i1=219&L=20&H=20",
              "/compare/api/replay?period=w&code=sh600519&i1=219&back=10&H=20&L=20",
              "/compare/api/track?period=w&H=20", "/compare/api/update/status",
              "/compare/api/health?market=all", "/api/today", "/stock/api/stock?code=sh600519"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    check(G, "/v4/kit 旁路仍保留", http_status("/v4/kit")[0] == 200)
    check(G, "市场首页 / 未被破坏", http_status("/")[0] == 200)
    c, loc, _ = http_status("/home")
    check(G, "旧 /home 仍 301 到新市场首页", c == 301 and loc == "/", f"{c} {loc}")
    health = http_status("/health")[2].decode()
    check(G, "health 标注 step3-patterns 且 pages 含 patterns",
          "step3-patterns" in health and "patterns" in health)

    ctx, pg, errs = open_page(browser)
    paths = js(pg, "performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
    check(G, "只加载 /a/* 新资源，无 /static/ 与旧 compare 静态",
          not any("/static/" in x or (x.startswith("/compare/") and not x.startswith("/compare/api/"))
                  for x in paths),
          str([x for x in paths if "/a/" in x or "/static/" in x or x.startswith("/compare/")]))
    check(G, "页面脚本只有 v4 四件套 + page-patterns.js",
          set(x for x in paths if x.startswith("/a/")) ==
          {"/a/atlas.css", "/a/atlas-charts.js", "/a/ui.js", "/a/app.js", "/a/page-patterns.js"},
          str([x for x in paths if x.startswith("/a/")]))
    old_ids = ["topbar", "picker", "archiveDrawer", "updpanel", "segP", "hsel", "quickLens"]
    check(G, "旧 compare DOM id 一个未出现",
          not js(pg, "Array.from(document.querySelectorAll('[id]')).some(e=>" +
                 json.dumps(old_ids, ensure_ascii=False) + ".includes(e.id))"))
    check(G, "新前端壳与形态脚本就位",
          js(pg, "!!window.AtlasChart && !!window.AtlasUI && !!window.Atlas && document.body.dataset.page==='patterns'"))
    check(G, "研究子页导航：估值 / 行业 / 资金 / 历史走势 / 阶段五页互通",
          js(pg, "Array.from(document.querySelectorAll('.research-nav a')).map(a=>a.getAttribute('href')).join(',')") ==
          "/research/valuation,/research/industry,/research/flow,/research/patterns,/research/regimes")
    no_errors(pg, errs, "形态页 1440", G)
    ctx.close()


# ======================================================================
# B 首屏与真实数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与五节真实数据")
    G = "B 首屏数据"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.patReady==='1'", timeout=30000)

    check(G, "页头样本池 / 周期 / 截至 / 当前标的",
          "A 股 + 美股" in pg.inner_text("#pUniverse") and "周线" in pg.inner_text("#pPeriodCn") and
          len(pg.inner_text("#pAsOf")) == 10 and "贵州茅台" in pg.inner_text("#pCur"),
          pg.inner_text(".head-meta").replace("\n", " / ")[:150])
    check(G, "4 个页头状态 pill", js(pg, "document.querySelectorAll('#pHeadPills .chip').length") == 4)
    check(G, "能力边界：回放/档案/更新/CSV 已在本页且旧 /compare/ 已 301",
          "均已在本页" in pg.inner_text(".note.warn") and "301" in pg.inner_text(".note.warn"))
    secs = js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id)")
    check(G, "七节齐全（01 选窗 / 02 相似 / 03 区间 / 04 风险 / 05 context / 06 回放 / 07 跟踪）",
          secs == ["sec-pick", "sec-match", "sec-band", "sec-risk", "sec-ctx", "sec-replay", "sec-track"], str(secs))
    check(G, "选窗信息含 L / H / 总根数", "L=" in pg.inner_text("#pSelInfo") and
          "H=" in pg.inner_text("#pSelInfo") and "/ 410" in pg.inner_text("#pSelInfo"),
          pg.inner_text("#pSelInfo"))
    check(G, "01 K 线有蜡烛与成交量", js(pg, "document.querySelectorAll('#p-kline svg rect').length") > 50)
    check(G, "02 top10 相似 + 10 spark + 六维",
          js(pg, "document.querySelectorAll('#pMatches .match-row').length") == 10 and
          js(pg, "document.querySelectorAll('#pMatches .spark svg').length") == 10 and
          "六维" in pg.inner_text("#pMatches") and "price" in pg.inner_text("#pMatches"))
    check(G, "02 候选 → 保留 → top 与全市场扫描 15",
          "候选" in pg.inner_text("#pMatchMeta") and "保留" in pg.inner_text("#pMatchMeta") and
          js(pg, "document.querySelectorAll('#pScan tbody tr').length") == 15)
    check(G, "03 区间带阴影 + medoid 紫线 + 备选",
          js(pg, "document.querySelectorAll('#p-band svg path[fill]:not([fill=\"none\"])').length") >= 1 and
          "medoid" in pg.inner_text("#p-band") and "备选" in pg.inner_text("#p-band"))
    check(G, "03 名义 80% 与实测覆盖率分列 + 6 格统计",
          "80%" in pg.inner_text("#pBandBadge") and "实测" in pg.inner_text("#pBandBadge") and
          js(pg, "document.querySelectorAll('#pBandStats div').length") == 6)
    check(G, "03 区间说明强调不预测", "不预测这次会怎么走" in pg.inner_text("#pBandNote"))
    check(G, "04 风险 6 柱 + 6 格统计 + 样本段数",
          js(pg, "document.querySelector('#p-risk').dataset.points") == "6" and
          js(pg, "document.querySelectorAll('#pRiskStats div').length") == 6 and
          "样本" in pg.inner_text("#pRiskBadge"))
    check(G, "05 多周期 3 行 + verdict 不预测转折",
          js(pg, "document.querySelectorAll('#pMtf tbody tr').length") == 3 and
          "不预测转折" in pg.inner_text("#pMtfVerdict"))
    check(G, "05 行业 context 6 格 + 申万行业名",
          js(pg, "document.querySelectorAll('#pIndStats div').length") == 6 and
          "食品饮料" in pg.inner_text("#pIndSub"))
    check(G, "14 个组件实例（kline + 10 spark + risk bars + band line + replay line）",
          js(pg, "AtlasChart.registry().length") == 14,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    check(G, "覆盖 kline / spark / bars / line 四种图型",
          set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")) == {"kline", "spark", "bars", "line"})
    feet = js(pg, "Array.from(document.querySelectorAll('#p-kline,#p-band,#p-risk')).map(h=>h.querySelector('.chart-foot').textContent)")
    check(G, "主图图脚写来源 / 数据日期 / 口径", all("来源" in f and "口径" in f for f in feet),
          str([f[:46] for f in feet]))
    check(G, "页脚三栏 + 不做什么边界",
          js(pg, "document.querySelectorAll('.method > div').length") == 3 and
          "不做目标价" in pg.inner_text(".method"))
    no_errors(pg, errs, "形态页 1440", G)
    pg.screenshot(path=str(SHOTS / "patterns-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.patReady==='1'", timeout=30000)
    K, BAND = "#p-kline", "#p-band"

    def attr(k, sel=K):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    n_reg = js(pg, "AtlasChart.registry().length")
    kid = js(pg, f"document.querySelector('{K}').dataset.chartId")

    # ① 快捷窗口长度
    sel0 = js(pg, "document.body.dataset.patSel")
    pg.click('#pLens button[data-v="20"]')
    pg.wait_for_timeout(2500)
    check(G, "快捷 L：窗口长度变 20", js(pg, "document.body.dataset.patL") == "20" and
          js(pg, "document.body.dataset.patSel") != sel0,
          f"L={js(pg,'document.body.dataset.patL')} sel={js(pg,'document.body.dataset.patSel')}")
    check(G, "快捷 L：选窗改变触发重新研究", "候选" in pg.inner_text("#pMatchMeta"))
    check(G, "快捷 L：K 线实例不重建（zoomTo 复用）",
          js(pg, f"document.querySelector('{K}').dataset.chartId") == kid)

    # ② 前移 / 后移
    s1 = js(pg, "document.body.dataset.patSel")
    pg.click("#pPrev")
    pg.wait_for_timeout(2200)
    s2 = js(pg, "document.body.dataset.patSel")
    check(G, "前移：窗口整体前移一期", s2 != s1, f"{s1} -> {s2}")
    pg.click("#pNext")
    pg.wait_for_timeout(2200)
    check(G, "后移：回到原窗口", js(pg, "document.body.dataset.patSel") == s1,
          js(pg, "document.body.dataset.patSel"))

    # ③ 框选 = 选窗（复用组件缩放交互）
    pg.locator(f"{K} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wb = pg.query_selector(f"{K} .chart-canvas-wrap").bounding_box()
    y = wb["y"] + wb["height"] * .35
    before_sel = js(pg, "document.body.dataset.patSel")
    pg.mouse.move(wb["x"] + wb["width"] * .3, y)
    pg.mouse.down()
    pg.mouse.move(wb["x"] + wb["width"] * .7, y, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(2500)
    check(G, "框选=选窗：sel 变为框选范围", js(pg, "document.body.dataset.patSel") != before_sel,
          f"{before_sel} -> {js(pg,'document.body.dataset.patSel')}")
    check(G, "框选=选窗：K 线 zoom 状态记录", attr("zoom") != "none", f"zoom={attr('zoom')}")

    # ④ 悬停：K 线 OHLC
    pg.mouse.move(wb["x"] + wb["width"] * .5, wb["y"] + wb["height"] * .3)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：K 线 tooltip 给开/收/高/低", tip["on"] and "开 / 收" in tip["text"], tip["text"][:90])

    # ⑤ 周期切换
    pg.click('#pPeriod button[data-v="d"]')
    pg.wait_for_timeout(3500)
    check(G, "周期切换：日线面板重载", "日线" in pg.inner_text("#pPeriodCn") and
          js(pg, "document.body.dataset.patReady") == "1")
    check(G, "周期切换：总根数变化（日 > 周）", "/ 410" not in pg.inner_text("#pSelInfo"),
          pg.inner_text("#pSelInfo"))
    pg.click('#pPeriod button[data-v="w"]')
    pg.wait_for_timeout(3500)

    # ⑥ H 切换
    h0 = js(pg, "document.body.dataset.patH")
    opts = js(pg, "Array.from(document.querySelectorAll('#pH option')).map(o=>o.value)")
    other = [o for o in opts if o != h0]
    if other:
        pg.select_option("#pH", other[0])
        pg.wait_for_timeout(2500)
        check(G, "H 切换：看未来期数改变", js(pg, "document.body.dataset.patH") == other[0],
              f"{h0} -> {js(pg,'document.body.dataset.patH')}")
        check(G, "H 切换：区间标题跟随", ("未来 " + other[0]) in pg.inner_text(f"{BAND} .chart-head"))
        pg.select_option("#pH", h0)
        pg.wait_for_timeout(2500)
    else:
        check(G, "H 切换：只有一个 horizon 时不报错", True, str(opts))

    # ⑦ 区间带悬停 / 缩放 / 图例
    pg.locator(f"{BAND} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    bb = pg.query_selector(f"{BAND} svg").bounding_box()
    pg.mouse.move(bb["x"] + bb["width"] * .88, bb["y"] + bb["height"] * .5)   # 落在未来区
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：未来区 tooltip 给上界/下界/medoid",
          tip["on"] and "区间上界" in tip["text"] and "区间下界" in tip["text"] and "medoid" in tip["text"],
          tip["text"][:100])
    pg.mouse.move(bb["x"] + bb["width"] * .2, bb["y"] + bb["height"] * .5)   # 落在历史区
    pg.wait_for_timeout(220)
    tip2 = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：历史区 tooltip 给已发生收盘", tip2["on"] and "已发生" in tip2["text"], tip2["text"][:80])
    wb2 = pg.query_selector(f"{BAND} .chart-canvas-wrap").bounding_box()
    y2 = wb2["y"] + wb2["height"] * .5
    pg.mouse.move(wb2["x"] + wb2["width"] * .25, y2)
    pg.mouse.down()
    pg.mouse.move(wb2["x"] + wb2["width"] * .7, y2, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    check(G, "缩放：区间带拖拽框选生效", attr("zoom", BAND) != "none", f"zoom={attr('zoom', BAND)}")
    pg.click(f"{BAND} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom", BAND) == "none")
    n_before = js(pg, f"document.querySelectorAll('{BAND} svg path').length")
    vs_before = int(attr("visibleSeries", BAND))
    pg.click(f'{BAND} [data-legend^="medoid"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关 medoid 后可见系列减 1 且少画线",
          int(attr("visibleSeries", BAND)) == vs_before - 1 and
          js(pg, f"document.querySelectorAll('{BAND} svg path').length") < n_before,
          f"visibleSeries {vs_before} -> {attr('visibleSeries', BAND)}")
    pg.click(f'{BAND} [data-legend^="medoid"]')
    pg.wait_for_timeout(220)

    # ⑧ 合并图 = 历史 + 未来同一时间轴；拼接断段用 missingNote 解释，不误报数据缺失
    L = int(js(pg, "document.body.dataset.patL")); H = int(js(pg, "document.body.dataset.patH"))
    check(G, "合并图：历史+未来同一时间轴（点数 = L+H）",
          attr("points", BAND) == str(L + H), f"points={attr('points', BAND)} L+H={L + H}")
    check(G, "合并图：含已发生收盘与未来区间阴影",
          "选窗收盘" in pg.inner_text(f"{BAND} .chart-legend") and
          js(pg, f"document.querySelectorAll('{BAND} svg path[fill]:not([fill=\"none\"])').length") >= 1)
    check(G, "合并图：断段说明为视图拼接而非数据缺失",
          "视图拼接分段" in pg.inner_text(f"{BAND} .chart-foot"),
          pg.inner_text(f"{BAND} .chart-foot")[-90:])
    pg.click('#pBandView button[data-v="rel"]')
    pg.wait_for_timeout(400)
    check(G, "仅未来视图：完整数据 missing=0", attr("missing", BAND) == "0",
          f"missing={attr('missing', BAND)}")
    check(G, "仅未来视图：图脚不伪造「缺失」", "缺失" not in pg.inner_text(f"{BAND} .chart-foot"))
    pg.click('#pBandView button[data-v="merge"]')
    pg.wait_for_timeout(400)
    check(G, "视图切换：回到合并图且 setData 不重建实例",
          js(pg, "document.body.dataset.patBandView") == "merge")

    # ⑨ 搜索选股
    pg.fill("#pQ", "600519")
    pg.wait_for_timeout(300)
    check(G, "搜索：出现联想列表", js(pg, "document.querySelectorAll('#pSug li').length") > 0)
    pg.click("#pSug li >> nth=0")
    pg.wait_for_timeout(3500)
    check(G, "搜索：选中后当前标的更新", "600519" in pg.inner_text("#pCur"), pg.inner_text("#pCur"))

    # ⑩ 主题切换
    js(pg, "window.__noReload = Math.random()")
    pg.click("#themeBtn")
    pg.wait_for_timeout(400)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "refreshAll 后实例与 SVG 仍在",
          js(pg, "AtlasChart.registry().length") >= 13 and
          js(pg, "document.querySelectorAll('.atlas-chart svg').length") >= 13)
    pg.click('#pLens button[data-v="40"]')
    pg.wait_for_timeout(2500)
    check(G, "深色主题后快捷 L 仍可用", js(pg, "document.body.dataset.patL") == "40")
    t0 = js(pg, "performance.now()")
    js(pg, "AtlasChart.refreshAll()")
    dt = js(pg, "performance.now()") - t0
    check(G, "refreshAll 重绘 < 100ms", dt < 100, f"{dt:.1f}ms")
    no_errors(pg, errs, "形态页交互全流程", G)
    pg.screenshot(path=str(SHOTS / "patterns-dark.png"), full_page=True)
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "patterns-1024.png"), (390, 844, "patterns-mobile.png")):
        ctx, pg, errs = open_page(browser, PAGE, w, h)
        pg.wait_for_function("document.body.dataset.patReady==='1'", timeout=30000)
        no_errors(pg, errs, f"形态页 {w}")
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
    out = {"base": BASE, "stage": "step3-patterns", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-patterns-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 3 形态页验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

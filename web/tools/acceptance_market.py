# -*- coding: utf-8 -*-
"""Step 2C 验收：新前端主入口 + 真正的市场首页（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_market.py

产出：
    web/shots/market-*.png                    截图证据
    web/shots/acceptance-market-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 05 §3 市场页验收要点）：
  A 主入口与架构：/ = 市场首页、/home 301、旧 /api/* 不动、不加载旧 CSS
  B 首屏与 6 节数据：一句话 + 4 读数 + 6 节全部有真实数据的图
  C 图表真正可用：时间切换 / 悬停 / 缩放 / 图例 / 缺失 / 热力切换 / 主题后仍可用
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


def open_page(browser, path="/", w=1440, h=950):
    ctx, pg, errs = new_page(browser, w, h)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(1100)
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
        with op.open(BASE + path, timeout=20) as r:
            return r.status, r.headers.get("Location", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", ""), e.read()


def api_ok(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as r:
            return json.loads(r.read().decode("utf-8")).get("ok") is not False
    except Exception:
        return False


# ======================================================================
# A 主入口与架构
# ======================================================================
def test_entry_routing(browser):
    print("\n[A] 主入口切换与架构独立")
    G = "A 主入口"

    code, loc, body = http_status("/")
    check(G, "/ 直接返回市场首页 200", code == 200 and b"Market Pulse" in body, f"status={code}")
    code, loc, _ = http_status("/home")
    check(G, "旧 /home 301 → /", code == 301 and loc == "/", f"status={code} location={loc}")
    # 收尾：/watch 已是真实自选页（200）；/szzs* 301 到新形态页
    check(G, "/watch 已是真实自选页 200", http_status("/watch/")[0] == 200)
    for p in ("/szzs", "/szzs/abc"):
        c, l, _ = http_status(p)
        check(G, f"旧 {p} 301 到新形态页", c == 301 and l == "/research/patterns", f"status={c} location={l}")
    # Step 3 第 2 页起 /research 不再是占位，升级为研究中心估值页
    c, l, _ = http_status("/research")
    check(G, "旧 /research 301 到估值页", c == 301 and l == "/research/valuation", f"status={c} location={l}")
    # 收尾：/compare/about 301 到 /data；/compare/api/* 仍由旧 app 承接
    c, l, _ = http_status("/compare/about")
    check(G, "旧 /compare/about 已 301 到 /data（收尾）", c == 301 and l == "/data", f"status={c} location={l}")

    for p, key in (("/api/today", None), ("/api/market_history", None),
                   ("/api/index_history", None), ("/api/industry_history", None),
                   ("/api/industry_heat?mode=20d", None), ("/api/style_pe", None),
                   ("/api/share_history", None), ("/api/index_valuation", None),
                   ("/api/health", None)):
        check(G, f"旧数据层 {p} 未破坏", api_ok(p))
    for p in ("/stock/", "/v4/kit", "/v4/lab", "/v4/health"):
        c, _, _ = http_status(p)
        check(G, f"{p} 仍可访问", c == 200, f"status={c}")
    c, l, _ = http_status("/compare/")
    check(G, "/compare/ 已 301 到新形态页（收尾）", c == 301 and l == "/research/patterns", f"{c} {l}")

    ctx, pg, errs = open_page(browser)
    check(G, "body data-page=market / data-shell=atlas-v4",
          js(pg, "document.body.dataset.page") == "market" and
          js(pg, "document.body.dataset.shell") == "atlas-v4")
    srcs = js(pg, """Array.from(document.querySelectorAll('link[rel=stylesheet],script[src]'))
                      .map(e=>e.getAttribute('href')||e.getAttribute('src'))""")
    old = [s for s in srcs if "/static/" in s or "app.css" in s]
    check(G, "页面不加载任何旧 CSS/JS", not old, f"resources={srcs}")
    check(G, "唯一样式表是 /a/atlas.css", any("/a/atlas.css" in s for s in srcs))
    perf = js(pg, "performance.getEntriesByType('resource').map(r=>r.name)")
    check(G, "网络请求里没有旧 /static/", not [u for u in perf if "/static/" in u])
    check(G, "市场页脚本只写 spec（无 createElementNS/viewBox/getBBox）",
          all(x not in (ROOT / "web" / "assets" / "page-market.js").read_text(encoding="utf-8")
              for x in ("createElementNS", "viewBox", "getBBox")))
    check(G, "旧生产页 DOM id 未出现（不是给旧页换 CSS）",
          not js(pg, """Array.from(document.querySelectorAll('[id]')).map(e=>e.id)
                        .filter(i=>['heroUp','glanceStrip','stylePeChart','todayOverview','todayDepth','insightPanel'].includes(i))"""))
    ctx.close()


# ======================================================================
# B 首屏与 6 节数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与 6 节真实数据")
    G = "B 首屏 6 节"
    ctx, pg, errs = open_page(browser)

    # 广度状态与上涨家数随数据更新漂移：读实时 /api/today 对照
    with urllib.request.urlopen(BASE + "/api/today", timeout=40) as r:
        _t = json.loads(r.read().decode("utf-8"))
    _label = (_t.get("insight") or {}).get("label") or ""
    _up = ((_t.get("breadth") or {}).get("up")) or 0
    check(G, "首屏一句话填实时 insight 标签与上涨家数",
          _label and _label in pg.inner_text("#h1line") and str(_up) in pg.inner_text("#lede"),
          pg.inner_text("#h1line") + " / up=" + str(_up))
    check(G, "首屏 4 个读数 + 至少 3 条 spark",
          js(pg, "document.querySelectorAll('.readout').length") == 4 and
          js(pg, "document.querySelectorAll('.readout .spark svg').length") >= 3,
          f"sparks={js(pg, 'document.querySelectorAll(\".readout .spark svg\").length')}")
    check(G, "4 个状态 pill + 数据质量", js(pg, "document.querySelectorAll('#heroFacts .pill').length") == 4 and
          "质量" in pg.inner_text("#heroFacts"))
    asof, panel = pg.inner_text("#asofMeta"), pg.inner_text("#panelMeta")
    # 快照日与面板日为两个独立字段；数据追平时可能相同，不强制不等
    check(G, "页头写两个日期字段（快照日 / 面板日分列）",
          len(asof) == 10 and len(panel) == 10 and
          "数据截至" in pg.inner_text(".page-head") and "历史面板" in pg.inner_text(".page-head"),
          f"{asof} / {panel}")
    top = js(pg, "document.querySelector('#sec-index .atlas-chart').getBoundingClientRect().top")
    check(G, "首屏 1440×950 内可见指数对比图起点", top < 950, f"top={top:.0f}px")

    secs = js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id)")
    check(G, "6 节齐全（01–06）", len(secs) == 6 and secs[0] == "sec-index" and secs[-1] == "sec-style", str(secs))
    for sid in secs:
        check(G, f"{sid} 有已绘制的组件图",
              js(pg, f"!!document.querySelector('#{sid} .atlas-chart[data-drawn=\"1\"]')"))
    check(G, "9 个组件实例（同一套 mount）", js(pg, "AtlasChart.registry().length") == 9,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    types = set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)"))
    check(G, "覆盖 line / bars / treemap / bump 四种图型",
          {"line", "bars", "treemap", "bump"}.issubset(types), str(sorted(types)))
    feet = js(pg, "Array.from(document.querySelectorAll('.atlas-chart')).map(h=>({t:h.dataset.chartType,f:h.querySelector('.chart-foot').textContent}))")
    check(G, "每图脚注含来源 / 数据日期 / 口径",
          len(feet) == 9 and all("来源" in x["f"] and "数据日期" in x["f"] and "口径" in x["f"] for x in feet),
          str([x["f"][:40] for x in feet[:3]]))
    check(G, "9 指数归一线 + 快照列表 9 行",
          js(pg, "document.querySelectorAll('#idxList .idx-row').length") == 9 and
          js(pg, "document.querySelector('#m-index').dataset.visibleSeries") == "9")
    check(G, "31 个行业热力格 + 领涨/领跌榜",
          js(pg, "document.querySelectorAll('#m-heat .tm-cell').length") == 31 and
          js(pg, "document.querySelectorAll('#rankList .rank-row').length") == 8)
    check(G, "资金结构 5 组 + 核心池 8 只 ETF 表",
          js(pg, "document.querySelectorAll('#etfGroups .row').length") == 5 and
          js(pg, "document.querySelectorAll('#etfTop tbody tr').length") == 8)
    check(G, "波动五档表盘 + 轮动四阶段",
          js(pg, "document.querySelectorAll('#volGrades div').length") == 5 and
          js(pg, "document.querySelectorAll('#rotCard .rot-stage div').length") == 4)
    # 温度数值随快照漂移：读实时快照口径对照，并确认两口径分列不混用
    with urllib.request.urlopen(BASE + "/api/today", timeout=40) as r:
        _snap = (json.loads(r.read().decode("utf-8")).get("breadth") or {}).get("up_ratio")
    _th = pg.inner_text("#thermo")
    check(G, "今日温度两个口径分列（面板 / 全市场快照，不混用）",
          "面板 5,149" in _th and "全市场快照 5,586" in _th and "不与左侧混用" in _th and
          (_snap is None or f"{_snap:.2f}%" in _th),
          _th[:80].replace("\n", " / "))
    no_errors(pg, errs, "市场页 1440", "B 首屏 6 节")
    pg.screenshot(path=str(SHOTS / "market-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    LINE = "#m-index"

    def attr(k, sel=LINE):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    # ① 时间切换
    before = attr("visible")
    pg.click(f'{LINE} button[data-range-key="3m"]')
    pg.wait_for_timeout(280)
    check(G, "时间切换：data-range=3m", attr("range") == "3m", attr("range"))
    check(G, "时间切换：可视窗口重算", attr("visible") != before and attr("points") == "60",
          f"{before} -> {attr('visible')} points={attr('points')}")
    d1 = js(pg, f"document.querySelector('{LINE} svg path').getAttribute('d')")
    pg.click(f'{LINE} button[data-range-key="all"]')
    pg.wait_for_timeout(320)
    d2 = js(pg, f"document.querySelector('{LINE} svg path').getAttribute('d')")
    check(G, "时间切换：SVG 曲线实际重绘（归一化基线重算）", d1 != d2, "path d 变化")
    pg.click(f'{LINE} button[data-range-key="1y"]')
    pg.wait_for_timeout(250)

    # ② 悬停
    pg.locator("#m-temp svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    box = pg.query_selector("#m-temp svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .55, box["y"] + box["height"] * .5)
    tip_state = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：tooltip 出现且给温度读数",
          tip_state["on"] and ("20 日均线" in tip_state["text"] or "当日上涨占比" in tip_state["text"]),
          tip_state["text"][:90])
    pg.wait_for_timeout(200)
    check(G, "悬停：十字线可见",
          js(pg, "document.querySelector('#m-temp svg g[opacity=\"1\"]') !== null"))

    # ③ 缩放（风格估值图）
    ST = "#m-style"
    pg.locator(f"{ST} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wrap = pg.query_selector(f"{ST} .chart-canvas-wrap")
    wb = wrap.bounding_box()
    y = wb["y"] + wb["height"] * .5
    pg.mouse.move(wb["x"] + wb["width"] * .25, y)
    pg.mouse.down()
    pg.mouse.move(wb["x"] + wb["width"] * .65, y, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    check(G, "缩放：拖拽框选生效", attr("zoom", ST) != "none", f"zoom={attr('zoom', ST)}")
    z1 = attr("zoom", ST)
    pg.mouse.move(wb["x"] + wb["width"] * .5, y)
    pg.mouse.wheel(0, -120)
    pg.wait_for_timeout(300)
    check(G, "缩放：滚轮继续缩放", attr("zoom", ST) != z1 and attr("zoom", ST) != "none", f"{z1} -> {attr('zoom', ST)}")
    pg.click(f"{ST} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom", ST) == "none")

    # ④ 图例开关 + y 轴重算
    pg.locator(LINE).scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    npath_before = js(pg, f"document.querySelectorAll('{LINE} svg path').length")
    pg.click(f'{LINE} [data-legend="深证成指"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "深证成指" in attr("hidden"), attr("hidden"))
    check(G, "图例：可见系列 9 → 8 且少画一条线",
          attr("visibleSeries") == "8" and
          js(pg, f"document.querySelectorAll('{LINE} svg path').length") < npath_before,
          f"visibleSeries={attr('visibleSeries')}")
    pg.click('#idxList .idx-row[data-idx="创业板指"]')
    pg.wait_for_timeout(250)
    check(G, "指数行点击 = 增删对比线", "创业板指" in attr("hidden"),
          f"hidden={attr('hidden')}")
    pg.click(f'{LINE} [data-legend="深证成指"]')
    pg.click('#idxList .idx-row[data-idx="创业板指"]')
    pg.wait_for_timeout(220)

    # ⑤ 缺失值 / 历史不足
    pg.click('#m-temp button[data-range-key="all"]')
    pg.wait_for_timeout(300)
    check(G, "缺失：温度全历史档写出缺失点数", attr("missing", "#m-temp") != "0",
          f"missing={attr('missing', '#m-temp')}")
    foot = pg.inner_text("#m-temp .chart-foot")
    check(G, "缺失：图脚写「未补零 / 未连线」", "缺失" in foot and "未补零" in foot, foot[:130])

    # ⑥ 热力今日 / 近 20 日切换（setData 不重建实例）
    reg_before = js(pg, "AtlasChart.registry().length")
    pg.click('#heatPick button[data-v="20d"]')
    pg.wait_for_timeout(320)
    check(G, "热力切换：标题改为近 20 日",
          "近 20 日" in pg.inner_text("#m-heat .chart-head h3"), pg.inner_text("#m-heat .chart-head h3"))
    check(G, "热力切换：31 格仍在且实例数不变",
          js(pg, "document.querySelectorAll('#m-heat .tm-cell').length") == 31 and
          js(pg, "AtlasChart.registry().length") == reg_before, f"registry={reg_before}")
    check(G, "热力切换：领涨榜口径同步", "近 20 日" in pg.inner_text("#rankSub"))

    # ⑦ 性能 + 主题后仍可交互
    cost = js(pg, "(function(){var i=document.querySelector('#m-index').__atlasChart;var t=performance.now();i.setRange('3m');return performance.now()-t;})()")
    check(G, "性能：一次范围切换重绘 < 100ms", cost < 100, f"{cost:.1f}ms")
    js(pg, "window.__noReload = Math.random(); window.__oldSvg = document.querySelector('#m-index svg')")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "主题：切深色不 reload", js(pg, "window.__noReload") is not None)
    check(G, "主题：data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "主题：refreshAll 后 9 个实例保留且 SVG 重建",
          js(pg, "AtlasChart.registry().length") == 9 and
          js(pg, "document.querySelector('#m-index svg') !== window.__oldSvg"))
    pg.click(f'{LINE} button[data-range-key="6m"]')
    pg.wait_for_timeout(250)
    check(G, "主题后时间切换仍可用", attr("range") == "6m")
    pg.screenshot(path=str(SHOTS / "market-dark.png"), full_page=False)
    pg.click("#themeBtn")
    pg.wait_for_timeout(220)
    no_errors(pg, errs, "市场页交互全过程", "C 图表可用")
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "market-1024.png"), (390, 844, "market-mobile.png")):
        ctx, pg, errs = open_page(browser, "/", w, h)
        no_errors(pg, errs, f"市场页 {w}")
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
    out = {"base": BASE, "stage": "step2c", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-market-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 2C 验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

# -*- coding: utf-8 -*-
"""P5 Step 3 第 1 页验收：个股交易台（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_stock.py

产出：
    web/shots/stock-*.png                    截图证据
    web/shots/acceptance-stock-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 05 §3 个股页验收要点）：
  A 路由与架构：/stock/ 是新前端、/stock/api/* 旧接口零改动、不加载旧 CSS
  B 首屏与 7 节真实数据：页头 / 52 周尺 / 5 pill / 6 格 / K线 / 相对 / 风险 / 技术 / 行业 / 相似 / 财务公告
  C 图表真正可用：时间切换 / 悬停 / 缩放 / 图例 / 缺失 / 副指标 / MA / setData / 主题后仍可用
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


def finite_ok(v):
    return v is not None and isinstance(v, (int, float)) and v == v and abs(v) != float("inf")


def new_page(browser, w=1440, h=950):
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    return ctx, pg, errs


def open_page(browser, path="/stock/", w=1440, h=950):
    ctx, pg, errs = new_page(browser, w, h)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(1200)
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
    c, _, body = http_status("/stock/")
    check(G, "/stock/ 200 且是新前端个股页", c == 200 and b"page-stock.js" in body and b'data-page="stock"' in body,
          f"status={c}")
    for p in ("/stock/api/stock?code=sh600519", "/stock/api/relative?code=sh600519",
              "/stock/api/finance?code=sh600519", "/stock/api/announce?code=sh600519",
              "/stock/api/quotes?codes=sh600519", "/stock/api/stocks",
              "/compare/api/analog?period=d&code=sh600519&i0=1920&i1=1939&H=20",
              "/api/today", "/api/market_history"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    c, _, _ = http_status("/v4/kit")
    check(G, "/v4/kit 旁路仍保留", c == 200, f"status={c}")
    c, loc, _ = http_status("/home")
    check(G, "旧 /home 仍 301 到新市场首页", c == 301 and loc == "/", f"{c} {loc}")
    c, _, _ = http_status("/")
    check(G, "市场首页 / 未被破坏", c == 200)

    ctx, pg, errs = open_page(browser)
    paths = js(pg, "performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
    check(G, "只加载 /a/* 新资源，无 /static/", not any("/static/" in x for x in paths),
          str([x for x in paths if "/a/" in x or "/static/" in x]))
    check(G, "页面脚本只有 v4 四件套 + page-stock.js",
          set(x for x in paths if x.startswith("/a/")) ==
          {"/a/atlas.css", "/a/atlas-charts.js", "/a/ui.js", "/a/app.js", "/a/page-stock.js"},
          str([x for x in paths if x.startswith("/a/")]))
    old_ids = ["klineChart", "tempChart", "idxChart", "heatMode", "styleChart", "quotePrice"]
    check(G, "旧生产页 DOM id 一个未出现",
          not js(pg, "Array.from(document.querySelectorAll('[id]')).some(e=>" +
                 json.dumps(old_ids, ensure_ascii=False) + ".includes(e.id))"))
    check(G, "新前端壳与个股脚本就位",
          js(pg, "!!window.AtlasChart && !!window.AtlasUI && !!window.Atlas && document.body.dataset.page==='stock'"))
    health = http_status("/health")[2].decode()
    check(G, "health 标注 Step 3 阶段且 pages 含 stock",
          "step3-" in health and "stock" in health)
    no_errors(pg, errs, "个股页 1440", G)
    ctx.close()


# ======================================================================
# B 首屏与 7 节真实数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与 7 节真实数据")
    G = "B 首屏 7 节"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.querySelectorAll('#simGrid .sim-card').length===3", timeout=25000)

    check(G, "页头名称 / 代码 / 行业 / 快照日", "贵州茅台" in pg.inner_text("#stkName") and
          "sh600519" in pg.inner_text("#stkName") and "食品饮料" in pg.inner_text("#stkIndustry") and
          len(pg.inner_text("#stkAsOf")) == 10,
          pg.inner_text("#stkName").replace("\n", " "))
    # 报价随数据更新漂移：读实时 API 对照页面，而非硬编码常量
    with urllib.request.urlopen(BASE + "/stock/api/stock?code=sh600519", timeout=40) as r:
        st = json.loads(r.read().decode("utf-8")).get("stats") or {}
    qp, qprev, qchg = st.get("price"), st.get("prev"), st.get("chg_pct")
    row = pg.inner_text("#quoteRow")
    _sgn = "+" if (qchg or 0) > 0 else ""
    check(G, "价格 / 涨跌 / 前收与实时 API 一致",
          finite_ok(qp) and f"{qp:,.2f}" in row and f"{qprev:,.2f}" in row and f"{_sgn}{qchg:.2f}%" in row,
          row[:80].replace("\n", " / "))
    check(G, "5 个状态 pill", js(pg, "document.querySelectorAll('#headPills .chip').length") == 5)
    check(G, "52 周区间尺有低 / 高 / 现价位置",
          "52 周低" in pg.inner_text("#range52Box") and "52 周高" in pg.inner_text("#range52Box") and
          "%" in pg.inner_text("#r52Meta"), pg.inner_text("#r52Meta"))
    check(G, "01 关键数字 6 格", js(pg, "document.querySelectorAll('#statsStrip div').length") == 6)

    secs = js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id)")
    check(G, "7 节齐全（01–07）", len(secs) == 7 and secs[0] == "sec-kline" and secs[-1] == "sec-fund", str(secs))
    check(G, "12 个组件实例（同一套 mount）", js(pg, "AtlasChart.registry().length") == 12,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    types = set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)"))
    check(G, "覆盖 kline / line / spark / bars 四种图型",
          {"kline", "line", "spark", "bars"}.issubset(types), str(sorted(types)))
    check(G, "每图都有已绘制标记", js(pg, "document.querySelectorAll('.atlas-chart[data-drawn=\"1\"]').length") == 12)
    feet = js(pg, "Array.from(document.querySelectorAll('.atlas-chart')).map(h=>h.querySelector('.chart-foot').textContent)")
    check(G, "图脚写来源 / 数据日期 / 口径", all("来源" in f and "口径" in f for f in feet),
          str([f[:46] for f in feet[:2]]))
    check(G, "02 相对 4 线归一 + 多周期收益差 6 行",
          js(pg, "document.querySelector('#c-rel').dataset.visibleSeries") == "4" and
          js(pg, "document.querySelectorAll('#perfList .divbar .row').length") == 6)
    check(G, "03 回撤 / 波动两图都有组件时间档",
          js(pg, "document.querySelectorAll('#c-dd button[data-range-key]').length") >= 3 and
          js(pg, "document.querySelectorAll('#c-vol button[data-range-key]').length") >= 3)
    check(G, "04 技术面三卡各带 spark", js(pg, "document.querySelectorAll('#techGrid .panel .spark svg').length") == 3)
    # 行业样本随快照漂移：有样本时给 20/60 日排名，样本不足时照实降级为空态
    _ind = pg.inner_text("#indGrid")
    check(G, "05 行业位置：有样本给排名 / 样本不足照实空态",
          ("近 20 日" in _ind and "近 60 日" in _ind) or "暂无同行业样本" in _ind,
          pg.inner_text("#indSub") + " | " + _ind[:40])
    check(G, "06 相似走势 top3 + 候选/保留数 + 80% 区间",
          js(pg, "document.querySelectorAll('#simGrid .sim-card').length") == 3 and
          "候选" in pg.inner_text("#simMeta") and "80% 区间" in pg.inner_text("#simBand"),
          pg.inner_text("#simMeta") + " | " + pg.inner_text("#simBand"))
    check(G, "07 财务 5 年双柱 + 6 指标 + 10 条公告",
          js(pg, "document.querySelector('#c-rev').dataset.points") == "5" and
          js(pg, "document.querySelectorAll('#finMetrics div').length") == 6 and
          js(pg, "document.querySelectorAll('#annList li').length") == 10)
    check(G, "公告链接指向原文",
          js(pg, "document.querySelector('#annList a').getAttribute('href').startsWith('http')"))
    no_errors(pg, errs, "个股页 1440", G)
    pg.screenshot(path=str(SHOTS / "stock-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    K, REL = "#c-kline", "#c-rel"

    def attr(k, sel=REL):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    # ① 时间切换（K 线组件档位）
    before = attr("visible", K)
    pg.click(f'{K} button[data-range-key="3m"]')
    pg.wait_for_timeout(300)
    check(G, "时间切换：K 线 3m 档", attr("range", K) == "3m" and attr("points", K) == "60",
          f"range={attr('range', K)} points={attr('points', K)}")
    check(G, "时间切换：可视窗口重算", attr("visible", K) != before, f"{before} -> {attr('visible', K)}")
    d1 = js(pg, f"document.querySelector('{K} svg rect[stroke]') && document.querySelector('{K} svg').innerHTML.length")
    pg.click(f'{K} button[data-range-key="all"]')
    pg.wait_for_timeout(320)
    d2 = js(pg, f"document.querySelector('{K} svg').innerHTML.length")
    check(G, "时间切换：SVG 实际重绘", d1 != d2, f"svg 长度 {d1} -> {d2}")
    pg.click(f'{K} button[data-range-key="1y"]')
    pg.wait_for_timeout(250)

    # ② 悬停：K 线 tooltip + OHLC 读数行实时跟随
    pg.locator(f"{K} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    box = pg.query_selector(f"{K} svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .55, box["y"] + box["height"] * .28)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    ohlc = pg.inner_text("#ohlcRow")
    check(G, "悬停：tooltip 出现且给开/收/高/低", tip["on"] and "开 / 收" in tip["text"] and "成交量" in tip["text"],
          tip["text"][:90])
    check(G, "悬停：OHLC 读数行实时跟随", "开" in ohlc and "收" in ohlc and "涨跌" in ohlc and "振幅" in ohlc,
          ohlc[:90].replace("\n", " "))
    check(G, "悬停：十字线可见", js(pg, f"document.querySelector('{K} svg line[stroke-dasharray=\"3 3\"][opacity=\"1\"]') !== null"))

    # ③ 缩放（相对表现图）
    pg.locator(f"{REL} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wb = pg.query_selector(f"{REL} .chart-canvas-wrap").bounding_box()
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
    pg.click(f"{REL} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom") == "none")

    # ④ 图例开关 + y 轴重算
    n_before = js(pg, f"document.querySelectorAll('{REL} svg path').length")
    pg.click(f'{REL} [data-legend="沪深300"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "沪深300" in attr("hidden"), attr("hidden"))
    check(G, "图例：可见系列 4 → 3 且少画一条线",
          attr("visibleSeries") == "3" and js(pg, f"document.querySelectorAll('{REL} svg path').length") < n_before,
          f"visibleSeries={attr('visibleSeries')}")
    pg.click(f'{REL} [data-legend="沪深300"]')
    pg.wait_for_timeout(220)

    # ⑤ 缺失值 / 不补零不连线
    check(G, "缺失：相对图写出窗口内缺失点数", attr("missing") != "0", f"missing={attr('missing')}")
    foot = pg.inner_text(f"{REL} .chart-foot")
    check(G, "缺失：图脚写「未补零 / 未连线」", "缺失" in foot and "未补零" in foot, foot[:120])

    # ⑥ 副指标切换 / MA 开关（setData 不重建实例）
    n_reg = js(pg, "AtlasChart.registry().length")
    pg.click('#kSub button[data-v="rsi"]')
    pg.wait_for_timeout(320)
    check(G, "副指标切换：SVG 出现 RSI(14)", "RSI(14)" in js(pg, f"document.querySelector('{K} svg').textContent"), "")
    check(G, "副指标切换：setData 不重建实例", js(pg, "AtlasChart.registry().length") == n_reg,
          f"registry={js(pg,'AtlasChart.registry().length')}")
    pg.click('#kSub button[data-v="none"]')
    pg.wait_for_timeout(250)
    check(G, "副指标切换：无副图隐藏 MACD/RSI/KDJ", "RSI(14)" not in js(pg, f"document.querySelector('{K} svg').textContent") and
          "MACD(12,26,9)" not in js(pg, f"document.querySelector('{K} svg').textContent"))
    pg.click('#kSub button[data-v="macd"]')
    pg.wait_for_timeout(220)
    npath = js(pg, f"document.querySelectorAll('{K} svg path').length")
    pg.click('#maLegend button[data-ma="ma5"]')
    pg.wait_for_timeout(300)
    check(G, "MA 开关：关掉 MA5 后少画一条线",
          js(pg, f"document.querySelectorAll('{K} svg path').length") < npath and
          js(pg, "document.querySelector('#maLegend button[data-ma=\"ma5\"]').classList.contains('off')"))
    pg.click('#maLegend button[data-ma="ma5"]')
    pg.wait_for_timeout(220)

    # ⑦ 技术卡点击 = 联动主图副指标
    pg.click('#techGrid .panel[data-tech="kdj"]')
    pg.wait_for_timeout(320)
    check(G, "技术卡点击联动主图 KDJ",
          "KDJ(9,3,3)" in js(pg, f"document.querySelector('{K} svg').textContent") and
          js(pg, "document.querySelector('#kSub button[data-v=\"kdj\"]').classList.contains('on')"))
    pg.click('#kSub button[data-v="macd"]')
    pg.wait_for_timeout(220)

    # ⑧ 相对区间切换：同一实例 setData（不重建）
    pts = attr("points")
    pg.click('#relRange button[data-v="36"]')
    pg.wait_for_function(f"document.querySelector('{REL}').dataset.points !== '{pts}'", timeout=15000)
    pg.wait_for_timeout(300)
    check(G, "相对区间切换：同一实例 setData 换数据", js(pg, "AtlasChart.registry().length") == n_reg and
          attr("points") != pts, f"{pts} -> {attr('points')}")
    check(G, "相对区间切换后图例仍可开关", js(pg, f"document.querySelectorAll('{REL} [data-legend]').length") == 4)

    # ⑨ 主题切换不 reload、SVG 重绘、交互仍可用
    js(pg, "window.__noReload = Math.random()")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "refreshAll 后 12 个实例与 SVG 仍在",
          js(pg, "AtlasChart.registry().length") == 12 and
          js(pg, "document.querySelectorAll('.atlas-chart svg').length") >= 12)
    pg.click(f'{K} button[data-range-key="6m"]')
    pg.wait_for_timeout(280)
    check(G, "深色主题后时间切换仍可用", attr("range", K) == "6m")
    t0 = js(pg, "performance.now()")
    js(pg, "AtlasChart.refreshAll()")
    cost = js(pg, "performance.now()") - t0
    check(G, "refreshAll 重绘 < 100ms", cost < 100, f"{cost:.1f}ms")
    no_errors(pg, errs, "个股页交互", G)
    pg.screenshot(path=str(SHOTS / "stock-dark.png"), full_page=True)
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "stock-1024.png"), (390, 844, "stock-mobile.png")):
        ctx, pg, errs = open_page(browser, "/stock/", w, h)
        no_errors(pg, errs, f"个股页 {w}")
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
    out = {"base": BASE, "stage": "step3-stock", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-stock-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 3 个股页验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

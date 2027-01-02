# -*- coding: utf-8 -*-
"""P5 Step 3 第 2 页验收：指数估值研究（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_valuation.py

产出：
    web/shots/valuation-*.png                    截图证据
    web/shots/acceptance-valuation-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 02 §3.1 估值页模块清单）：
  A 路由与架构：/research/valuation 静路注册优先于兜底、旧 API 零改动、不加载旧 CSS
  B 首屏与真实数据：7 指数 / 4 指标 / 3 分位窗口 / 大数分位尺 / 5v10 两箱 / 横向哑铃 / 覆盖表 / 口径隔离
  C 图表真正可用：时间切换与三图联动 / 悬停 / 缩放 / 图例 / 缺失 / 历史不足 / setData / 主题后仍可用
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
PAGE = "/research/valuation"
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
    c, _, body = http_status(PAGE)
    check(G, "/research/valuation 200 且是估值页（静态路由优先于 <path:rest> 兜底）",
          c == 200 and b"page-valuation.js" in body and b'data-page="valuation"' in body, f"status={c}")
    for p in ("/research", "/research/"):
        c2, loc, _ = http_status(p)
        check(G, f"{p} 301 到研究中心估值页", c2 == 301 and loc == PAGE, f"{c2} {loc}")
    for p in ("/api/index_valuation", "/api/style_pe", "/api/today", "/api/market_history",
              "/api/index_history", "/stock/api/stock?code=sh600519"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    check(G, "旧 /v4/kit 旁路仍保留", http_status("/v4/kit")[0] == 200)
    c, _, _ = http_status("/")
    check(G, "市场首页 / 未被破坏", c == 200)
    c, loc, _ = http_status("/home")
    check(G, "旧 /home 仍 301 到新市场首页", c == 301 and loc == "/", f"{c} {loc}")
    health = http_status("/health")[2].decode()
    check(G, "health 标注 step3-valuation 且 pages 含 valuation",
          "step3-valuation" in health and "valuation" in health)

    ctx, pg, errs = open_page(browser)
    paths = js(pg, "performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
    check(G, "只加载 /a/* 新资源，无 /static/", not any("/static/" in x for x in paths),
          str([x for x in paths if "/a/" in x or "/static/" in x]))
    check(G, "页面脚本只有 v4 四件套 + page-valuation.js",
          set(x for x in paths if x.startswith("/a/")) ==
          {"/a/atlas.css", "/a/atlas-charts.js", "/a/ui.js", "/a/app.js", "/a/page-valuation.js"},
          str([x for x in paths if x.startswith("/a/")]))
    old_ids = ["klineChart", "tempChart", "idxChart", "heatMode", "styleChart", "quotePrice"]
    check(G, "旧生产页 DOM id 一个未出现",
          not js(pg, "Array.from(document.querySelectorAll('[id]')).some(e=>" +
                 json.dumps(old_ids, ensure_ascii=False) + ".includes(e.id))"))
    check(G, "新前端壳与估值脚本就位",
          js(pg, "!!window.AtlasChart && !!window.AtlasUI && !!window.Atlas && document.body.dataset.page==='valuation'"))
    check(G, "侧栏「研究」是真实链接而非占位",
          js(pg, "document.querySelector('.nav a[data-nav=\"valuation\"]').getAttribute('href')") == PAGE)
    no_errors(pg, errs, "估值页 1440", G)
    ctx.close()


# ======================================================================
# B 首屏与真实数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与真实数据")
    G = "B 首屏数据"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.valReady==='1'", timeout=25000)

    check(G, "页头数据源 / 频率 / 历史 / 主口径 / 截至日",
          "乐咕乐股" in pg.inner_text("#vSource") and "月度" in pg.inner_text("#vFreq") and
          "2005" in pg.inner_text("#vHist") and "PE(TTM)" in pg.inner_text(".head-meta") and
          "2026-12-31" in pg.inner_text("#vAsOf"), pg.inner_text(".head-meta").replace("\n", " / ")[:150])
    check(G, "4 个页头状态 pill", js(pg, "document.querySelectorAll('#vHeadPills .chip').length") == 4)
    check(G, "左侧 7 个指数，每条有 PE 与 5 年分位",
          js(pg, "document.querySelectorAll('#vList .val-item').length") == 7 and
          "12.93 倍" in pg.inner_text("#vList") and "75.4%" in pg.inner_text("#vList"))
    check(G, "指标控件 4 档（PE/静态/等权/PB）",
          js(pg, "Array.from(document.querySelectorAll('#vMetric button')).map(b=>b.dataset.v).join(',')") ==
          "pe,pe_lyr,pe_eq,pb")
    check(G, "分位窗口控件 3 档（5y/10y/all）",
          js(pg, "Array.from(document.querySelectorAll('#vWin button')).map(b=>b.dataset.v).join(',')") ==
          "5y,10y,all")
    check(G, "大数 = 沪深300 当前 PE 12.93 倍", pg.inner_text("#vBig") == "12.93")
    check(G, "状态 chip = 偏高位", pg.inner_text("#vChip") == "偏高位", pg.inner_text("#vChip"))
    check(G, "一句话写明 75.4% 分位与同期区间",
          "75.4%" in pg.inner_text("#vSay") and "9.61" in pg.inner_text("#vSay") and
          "13.85" in pg.inner_text("#vSay"), pg.inner_text("#vSay")[:110].replace("\n", " "))
    check(G, "分位尺标记落在 75.4%",
          "75.4" in js(pg, "document.querySelector('#rulerMark').style.left"),
          js(pg, "document.querySelector('#rulerMark').style.left"))
    check(G, "5 年 / 10 年两箱各自给出分位与 20/50/80",
          "75.4%" in pg.inner_text("#vCompare") and "67.5%" in pg.inner_text("#vCompare") and
          "20/50/80 分位" in pg.inner_text("#vCompare"), pg.inner_text("#vCompare")[:130].replace("\n", " / "))
    check(G, "横向比较 7 行哑铃，当前行高亮",
          js(pg, "document.querySelectorAll('#vCross .cross-row').length") == 7 and
          js(pg, "document.querySelectorAll('#vCross .cross-row .d5').length") >= 5 and
          js(pg, "document.querySelector('#vCross .cross-row.on').dataset.key") == "hs300")
    check(G, "覆盖表 7 行，且中证2000 / 科创50 的 10 年分位写「历史不足」",
          js(pg, "document.querySelectorAll('#vCov tbody tr').length") == 7 and
          js(pg, "document.querySelectorAll('#vCov .no').length") >= 3,
          str(js(pg, "Array.from(document.querySelectorAll('#vCov .no')).map(e=>e.closest('tr').innerText.split('\\t')[0])")))
    check(G, "覆盖警示点名中证2000 与 科创50",
          "中证2000" in pg.inner_text("#vWarn") and "科创50" in pg.inner_text("#vWarn"))
    check(G, "口径定义表 7 项", js(pg, "document.querySelectorAll('#vDefs dt').length") == 7)
    check(G, "两节齐全（01 估值主面板 / 02 风格 PE 对照）",
          js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id).join(',')") ==
          "sec-val,sec-style")

    check(G, "5 个组件实例（同一套 AtlasChart.mount）",
          js(pg, "AtlasChart.registry().length") == 5,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    check(G, "覆盖 line / bars 两种图型",
          set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")) == {"line", "bars"})
    check(G, "每图都有已绘制标记", js(pg, "document.querySelectorAll('.atlas-chart[data-drawn=\"1\"]').length") == 5)
    feet = js(pg, "Array.from(document.querySelectorAll('.atlas-chart')).map(h=>h.querySelector('.chart-foot').textContent)")
    check(G, "图脚写来源 / 数据日期 / 口径", all("来源" in f and "口径" in f for f in feet),
          str([f[:46] for f in feet[:2]]))
    check(G, "主图 4 条系列（指标 + p50/p80/p20）",
          js(pg, "document.querySelector('#c-val').dataset.visibleSeries") == "4")
    check(G, "主图有 20–80 分位阴影带",
          js(pg, "document.querySelectorAll('#c-val svg rect[opacity]').length") >= 1)
    check(G, "02 节 4 条风格线（对数纵轴）",
          js(pg, "document.querySelector('#v-style').dataset.visibleSeries") == "4" and
          "对数纵轴" in pg.inner_text("#v-style"))
    check(G, "02 节 4 根分位柱",
          js(pg, "document.querySelectorAll('#v-style-pctl svg rect[fill]').length") >= 4)
    check(G, "口径隔离：明确不与上方月度分位混算",
          "不与月度分位混算" in pg.inner_text("#v-style-pctl") and
          "来源不同、频率不同" in pg.inner_text("#sec-style") and
          "不并线" in pg.inner_text("#sec-style"))
    no_errors(pg, errs, "估值页 1440", G)
    pg.screenshot(path=str(SHOTS / "valuation-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    V, PRICE, PCTL = "#c-val", "#c-price", "#c-pctl"

    def attr(k, sel=V):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    # ① 时间切换（组件档位）
    before = attr("visible")
    pg.click(f'{V} button[data-range-key="1y"]')
    pg.wait_for_timeout(300)
    check(G, "时间切换：主图 1y 档", attr("range") == "1y" and attr("points") == "12",
          f"range={attr('range')} points={attr('points')}")
    check(G, "时间切换：可视窗口重算", attr("visible") != before, f"{before} -> {attr('visible')}")
    d1 = js(pg, f"document.querySelector('{V} svg').innerHTML.length")
    pg.click(f'{V} button[data-range-key="all"]')
    pg.wait_for_timeout(320)
    d2 = js(pg, f"document.querySelector('{V} svg').innerHTML.length")
    check(G, "时间切换：SVG 实际重绘", d1 != d2, f"svg 长度 {d1} -> {d2}")
    check(G, "三张月度图时间范围联动",
          attr("range", PRICE) == "all" and attr("range", PCTL) == "all",
          f"price={attr('range', PRICE)} pctl={attr('range', PCTL)}")

    # ② 缺失值：滚动 5 年分位最早 60 个月无历史
    check(G, "缺失：全部历史档写出窗口内缺失点数", attr("missing", PCTL) != "0",
          f"missing={attr('missing', PCTL)}")
    foot = pg.inner_text(f"{PCTL} .chart-foot")
    check(G, "缺失：图脚写「未补零 / 未连线」", "缺失" in foot and "未补零" in foot, foot[:120])
    dp = js(pg, f"document.querySelector('{PCTL} svg path').getAttribute('d')")
    cmds = dp.count("M") + dp.count("L")
    pts, miss = int(attr("points", PCTL)), int(attr("missing", PCTL))
    check(G, "缺失：path 只画有效点（不补零、不连线）",
          cmds == pts - miss and dp.count("M") >= 1, f"点数={pts} 缺失={miss} 命令={cmds}")
    check(G, "缺失：起点右移，最早 23 个月样本不足被跳过",
          float(dp[1:].split(",")[0]) > 46, f"起点 x={dp[1:].split(',')[0]}（绘图区左界 46）")

    # ③ 悬停：tooltip 给值 / 滚动分位 / 月末收盘
    pg.locator(f"{V} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    box = pg.query_selector(f"{V} svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .55, box["y"] + box["height"] * .45)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：tooltip 出现且给 PE / 滚动 5 年分位 / 月末收盘",
          tip["on"] and "PE 滚动 5 年分位" in tip["text"] and "指数月末收盘" in tip["text"],
          tip["text"][:110])
    check(G, "悬停：十字线可见",
          js(pg, f"document.querySelector('{V} svg g[opacity=\"1\"] line[stroke-dasharray=\"3 3\"]') !== null"))

    # ④ 缩放（拖拽 / 滚轮 / 复位）
    pg.locator(f"{V} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wb = pg.query_selector(f"{V} .chart-canvas-wrap").bounding_box()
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
    pg.click(f"{V} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom") == "none")

    # ⑤ 图例开关 + y 轴重算
    n_before = js(pg, f"document.querySelectorAll('{V} svg path').length")
    pg.click(f'{V} [data-legend="中位线 p50"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "中位线 p50" in attr("hidden"), attr("hidden"))
    check(G, "图例：可见系列 4 → 3 且少画一条线",
          attr("visibleSeries") == "3" and js(pg, f"document.querySelectorAll('{V} svg path').length") < n_before,
          f"visibleSeries={attr('visibleSeries')}")
    pg.click(f'{V} [data-legend="中位线 p50"]')
    pg.wait_for_timeout(220)

    # ⑥ 指标切换：setData 不重建实例
    n_reg = js(pg, "AtlasChart.registry().length")
    cid = js(pg, f"document.querySelector('{V}').dataset.chartId")
    pg.click('#vMetric button[data-v="pb"]')
    pg.wait_for_timeout(350)
    check(G, "指标切换：大数换成 PB 值", pg.inner_text("#vBig") != "12.93", pg.inner_text("#vBig"))
    check(G, "指标切换：标题与主图标题都跟随", "PB" in pg.inner_text("#vTitle") and "PB" in pg.inner_text(f"{V} .chart-head"))
    check(G, "指标切换：横向比较按 PB 重算",
          "PB" in pg.inner_text("#vCrossLegend") and
          js(pg, "document.body.dataset.valMetric") == "pb")
    check(G, "指标切换：setData 不重建实例",
          js(pg, "AtlasChart.registry().length") == n_reg and
          js(pg, f"document.querySelector('{V}').dataset.chartId") == cid,
          f"registry={js(pg,'AtlasChart.registry().length')} id={cid}")
    pg.click('#vMetric button[data-v="pe"]')
    pg.wait_for_timeout(300)

    # ⑦ 分位窗口切换：大数尺 / 两箱 / 分位带同步
    mark0 = js(pg, "document.querySelector('#rulerMark').style.left")
    rect0 = js(pg, f"document.querySelector('{V} svg').innerHTML.length")
    pg.click('#vWin button[data-v="10y"]')
    pg.wait_for_timeout(350)
    check(G, "分位窗口：一句话改用 10 年分位 67.5%",
          "67.5%" in pg.inner_text("#vSay") and "近 10 年" in pg.inner_text("#vSay"),
          pg.inner_text("#vSay")[:90].replace("\n", " "))
    check(G, "分位窗口：分位尺标记重算", js(pg, "document.querySelector('#rulerMark').style.left") != mark0,
          f"{mark0} -> {js(pg,'document.querySelector(\"#rulerMark\").style.left')}")
    check(G, "分位窗口：主图分位带重算（SVG 重绘）",
          js(pg, f"document.querySelector('{V} svg').innerHTML.length") != rect0)
    check(G, "分位窗口：5 年 / 10 年两箱仍在",
          "近 5 年" in pg.inner_text("#vCompare") and "近 10 年" in pg.inner_text("#vCompare"))
    pg.click('#vWin button[data-v="5y"]')
    pg.wait_for_timeout(300)

    # ⑧ 横向比较行点击 = 换指数，setData 不重建
    pg.click('#vCross .cross-row[data-key="zz500"]')
    pg.wait_for_timeout(350)
    check(G, "横向比较：点行切换主图指数",
          js(pg, "document.body.dataset.valKey") == "zz500" and "中证500" in pg.inner_text("#vTitle"))
    check(G, "横向比较：setData 不重建实例",
          js(pg, "AtlasChart.registry().length") == n_reg and
          js(pg, f"document.querySelector('{V}').dataset.chartId") == cid)

    # ⑨ 历史不足：切到中证2000（41 个月），10 年档禁用 + 不硬编分位
    pg.click('#vList .val-item[data-key="zz2000"]')
    pg.wait_for_timeout(400)
    check(G, "历史不足：左侧切到中证2000", js(pg, "document.body.dataset.valKey") == "zz2000")
    disabled = js(pg, "Array.from(document.querySelectorAll('#c-val button[data-range-key]')).filter(b=>b.disabled).map(b=>b.dataset.rangeKey)")
    check(G, "历史不足：主图时间档禁用超窗口的档位", "10y" in disabled and "5y" in disabled, str(disabled))
    check(G, "历史不足：禁用档标注 insufficient_history 并写明可用点数",
          js(pg, "Array.from(document.querySelectorAll('#c-val button[data-reason=\"insufficient_history\"]')).every(b=>b.title.includes('历史不足'))"),
          str(js(pg, "Array.from(document.querySelectorAll('#c-val button[data-reason]')).map(b=>b.title)")))
    check(G, "历史不足：图脚写明「历史不足：N 档窗口超出可用」",
          "历史不足" in pg.inner_text("#c-val .chart-foot"), pg.inner_text("#c-val .chart-foot")[:130])
    pg.click('#vWin button[data-v="10y"]')
    pg.wait_for_timeout(350)
    check(G, "历史不足：10 年窗口下 chip 写「历史不足」", pg.inner_text("#vChip") == "历史不足", pg.inner_text("#vChip"))
    check(G, "历史不足：一句话写「不计算、不硬编分位」",
          "不计算、不硬编分位" in pg.inner_text("#vSay"))
    check(G, "历史不足：两箱写「历史不足」而非数字",
          pg.inner_text("#vCompare").count("历史不足") >= 1 and "无法计算" in pg.inner_text("#vCompare"),
          pg.inner_text("#vCompare")[:120].replace("\n", " / "))
    check(G, "历史不足：主图不画分位带 / 只留指标线一条",
          js(pg, "document.querySelector('#c-val').dataset.visibleSeries") == "1" and
          js(pg, "document.querySelectorAll('#c-val svg rect[opacity]').length") == 0)
    check(G, "历史不足：切到 10 年窗口后时间切换仍可用",
          js(pg, "document.querySelector('#c-val').dataset.range") in ("1y", "3y", "all"))
    pg.click('#vList .val-item[data-key="hs300"]')
    pg.wait_for_timeout(350)
    pg.click('#vWin button[data-v="5y"]')
    pg.wait_for_timeout(300)

    # ⑩ 主题切换不 reload、SVG 重绘、交互仍可用
    js(pg, "window.__noReload = Math.random()")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "refreshAll 后 5 个实例与 SVG 仍在",
          js(pg, "AtlasChart.registry().length") == 5 and
          js(pg, "document.querySelectorAll('.atlas-chart svg').length") >= 5)
    pg.click(f'{V} button[data-range-key="3y"]')
    pg.wait_for_timeout(280)
    check(G, "深色主题后时间切换仍可用", attr("range") == "3y")
    t0 = js(pg, "performance.now()")
    js(pg, "AtlasChart.refreshAll()")
    dt = js(pg, "performance.now()") - t0
    check(G, "refreshAll 重绘 < 100ms", dt < 100, f"{dt:.1f}ms")
    no_errors(pg, errs, "估值页交互全流程", G)
    pg.screenshot(path=str(SHOTS / "valuation-dark.png"), full_page=True)
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "valuation-1024.png"), (390, 844, "valuation-mobile.png")):
        ctx, pg, errs = open_page(browser, PAGE, w, h)
        no_errors(pg, errs, f"估值页 {w}")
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
    out = {"base": BASE, "stage": "step3-valuation", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-valuation-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 3 估值页验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

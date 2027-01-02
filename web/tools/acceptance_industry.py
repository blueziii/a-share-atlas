# -*- coding: utf-8 -*-
"""P5 Step 3 第 3 页验收：行业研究（Playwright + Chrome 实测）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_industry.py

产出：
    web/shots/industry-*.png                    截图证据
    web/shots/acceptance-industry-results.json  逐项断言结果

验收口径（延续三条结果标准，并落到 02 §3.2 行业页模块清单）：
  A 路由与架构：/research/industry 静态路由 + ?sw= 深链、市场热力跨页跳转、旧 API 零改动、不加载旧 CSS
  B 首屏与真实数据：五节 / 31 行业 / 两套口径分列 / 估值分位 / 轮动 / 成分股
  C 图表真正可用：热力三档 / 排名带 / 悬停 / 缩放 / 图例 / 缺失 / 历史不足 / setData / 主题后仍可用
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
PAGE = "/research/industry"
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


def cell_index(pg, name):
    return js(pg, "Array.from(document.querySelectorAll('#i-heat .tm-cell'))"
                  ".findIndex(e=>e.textContent.trim().startsWith(" + json.dumps(name, ensure_ascii=False) + "))")


# ======================================================================
# A 路由与架构
# ======================================================================
def test_entry_routing(browser):
    print("\n[A] 路由与架构独立")
    G = "A 路由架构"
    c, _, body = http_status(PAGE)
    check(G, "/research/industry 200 且是行业页", c == 200 and b"page-industry.js" in body and
          b'data-page="industry"' in body, f"status={c}")
    c, _, body = http_status(PAGE + "?sw=%E9%93%B6%E8%A1%8C")
    check(G, "?sw=银行 深链 200 且把行业名注入页面", c == 200 and "银行".encode() in body, f"status={c}")
    check(G, "/research/valuation 仍可用", http_status("/research/valuation")[0] == 200)
    c, loc, _ = http_status("/research")
    check(G, "/research 仍 301 到估值页", c == 301 and loc == "/research/valuation", f"{c} {loc}")
    for p in ("/api/industry_history", "/api/industry_heat?mode=today", "/api/industry_heat?mode=20d",
              "/api/industry_heat?mode=60d", "/api/today", "/api/index_history", "/api/index_valuation",
              "/api/sector_stocks?name=%E8%AE%A1%E7%AE%97%E6%9C%BA&n=10",
              "/stock/api/stock?code=sh600519"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    check(G, "/v4/kit 旁路仍保留", http_status("/v4/kit")[0] == 200)
    check(G, "市场首页 / 未被破坏", http_status("/")[0] == 200)
    c, loc, _ = http_status("/home")
    check(G, "旧 /home 仍 301 到新市场首页", c == 301 and loc == "/", f"{c} {loc}")
    health = http_status("/health")[2].decode()
    check(G, "health 标注 Step 3 阶段且 pages 含 industry",
          "step3-" in health and "industry" in health)

    ctx, pg, errs = open_page(browser)
    paths = js(pg, "performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)")
    check(G, "只加载 /a/* 新资源，无 /static/", not any("/static/" in x for x in paths),
          str([x for x in paths if "/a/" in x or "/static/" in x]))
    check(G, "页面脚本只有 v4 四件套 + page-industry.js",
          set(x for x in paths if x.startswith("/a/")) ==
          {"/a/atlas.css", "/a/atlas-charts.js", "/a/ui.js", "/a/app.js", "/a/page-industry.js"},
          str([x for x in paths if x.startswith("/a/")]))
    old_ids = ["klineChart", "tempChart", "idxChart", "heatMode", "styleChart", "quotePrice"]
    check(G, "旧生产页 DOM id 一个未出现",
          not js(pg, "Array.from(document.querySelectorAll('[id]')).some(e=>" +
                 json.dumps(old_ids, ensure_ascii=False) + ".includes(e.id))"))
    check(G, "新前端壳与行业脚本就位",
          js(pg, "!!window.AtlasChart && !!window.AtlasUI && !!window.Atlas && document.body.dataset.page==='industry'"))
    check(G, "研究子页导航：估值 / 行业 / 资金 / 历史走势 / 阶段五页互通",
          js(pg, "Array.from(document.querySelectorAll('.research-nav a')).map(a=>a.getAttribute('href')).join(',')") ==
          "/research/valuation,/research/industry,/research/flow,/research/patterns,/research/regimes")
    no_errors(pg, errs, "行业页 1440", G)
    ctx.close()

    # 跨页跳转：市场页行业热力块 → 行业研究页（01 §4）
    ctx, pg, errs = open_page(browser, "/")
    pg.wait_for_function("document.querySelectorAll('#m-heat .tm-cell').length===31", timeout=25000)
    idx = js(pg, "Array.from(document.querySelectorAll('#m-heat .tm-cell')).findIndex(e=>e.textContent.trim().startsWith('银行'))")
    check(G, "市场页热力图有银行格", idx >= 0, f"idx={idx}")
    pg.click(f"#m-heat .tm-cell >> nth={idx}")
    pg.wait_for_url("**/research/industry?sw=*", timeout=15000)
    check(G, "市场热力点击跳转到行业页并带行业名", "/research/industry?sw=" in pg.url, pg.url)
    pg.wait_for_function("document.body.dataset.indReady==='1'", timeout=25000)
    check(G, "深链落地后选中银行", js(pg, "document.body.dataset.indName") == "银行",
          js(pg, "document.body.dataset.indName"))
    no_errors(pg, errs, "跨页跳转后行业页", G)
    ctx.close()


# ======================================================================
# B 首屏与真实数据
# ======================================================================
def test_first_screen(browser):
    print("\n[B] 首屏与五节真实数据")
    G = "B 首屏数据"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.indReady==='1'", timeout=25000)
    pg.wait_for_function("document.querySelectorAll('#iStocks tbody tr').length>0", timeout=25000)

    # 面板日随数据更新漂移：读实时 /api/today 的 regime.industry.asof 对照
    with urllib.request.urlopen(BASE + "/api/today", timeout=40) as r:
        panel_asof = ((json.loads(r.read().decode("utf-8")).get("regime") or {}).get("industry") or {}).get("asof") or ""
    check(G, "页头数据源 / 行业数 / 历史 / 快照日 / 面板日",
          "申万" in pg.inner_text("#iSource") and "31" in pg.inner_text("#iCount") and
          "967" in pg.inner_text("#iHist") and "2026-12-31" in pg.inner_text("#iAsOf") and
          len(panel_asof) == 10 and panel_asof in pg.inner_text("#iPanelAsOf"),
          pg.inner_text(".head-meta").replace("\n", " / ")[:160])
    check(G, "4 个页头状态 pill", js(pg, "document.querySelectorAll('#iHeadPills .chip').length") == 4)
    check(G, "默认选中计算机（可被 ?sw= 覆盖）", js(pg, "document.body.dataset.indName") == "计算机")
    secs = js(pg, "Array.from(document.querySelectorAll('section.sec')).map(s=>s.id)")
    check(G, "五节齐全（01 地图 / 02 强弱 / 03 估值 / 04 轮动 / 05 成分股）",
          secs == ["sec-heat", "sec-rel", "sec-val", "sec-rot", "sec-stocks"], str(secs))

    check(G, "01 热力 31 格 + 领涨领跌 8 行",
          js(pg, "document.querySelectorAll('#i-heat .tm-cell').length") == 31 and
          js(pg, "document.querySelectorAll('#iRank .rank-row').length") == 8)
    check(G, "01 口径写明流通市值加权 / 不是个股等权",
          "流通市值加权" in pg.inner_text("#iHeatNote") and "个股等权" in pg.inner_text("#iHeatNote"))
    check(G, "02 排名带 8 系列（周频采样）",
          js(pg, "document.querySelector('#i-rank').dataset.visibleSeries") == "8" and
          "周频采样" in pg.inner_text("#i-rank"))
    check(G, "02 相对走势 2 系列（行业 vs 沪深300）",
          js(pg, "document.querySelector('#i-rel').dataset.visibleSeries") == "2" and
          "沪深300" in pg.inner_text("#i-rel"))
    check(G, "02 个股等权榜分列（top5 + bottom3）",
          js(pg, "document.querySelectorAll('#iEqTop .rank-row').length") >= 5 and
          js(pg, "document.querySelectorAll('#iEqBottom .rank-row').length") == 3 and
          "不可混用" in pg.inner_text("#iEqSub"))
    check(G, "02 口径隔离说明：不并线 / 不合成同一个排名",
          "不并线" in pg.inner_text("#sec-rel") and "不合成同一个排名" in pg.inner_text("#sec-rel"))

    check(G, "03 大数 = 计算机当前 PE 59.15", pg.inner_text("#iValBig") == "59.15", pg.inner_text("#iValBig"))
    check(G, "03 状态 chip = 偏低位", pg.inner_text("#iValChip") == "偏低位", pg.inner_text("#iValChip"))
    check(G, "03 一句话写明近 3 年分位 30.1% 与同期区间",
          "30.1%" in pg.inner_text("#iValSay") and "40.37" in pg.inner_text("#iValSay") and
          "102.14" in pg.inner_text("#iValSay"), pg.inner_text("#iValSay")[:110].replace("\n", " "))
    check(G, "03 分位尺标记落在 30.1%",
          "30.1" in js(pg, "document.querySelector('#iRulerMark').style.left"))
    check(G, "03 四箱：1y/3y 给分位，5y/10y 写历史不足",
          js(pg, "document.querySelectorAll('#iValCompare .win').length") == 4 and
          pg.inner_text("#iValCompare").count("历史不足") == 2,
          pg.inner_text("#iValCompare")[:120].replace("\n", " / "))
    check(G, "03 PE / PB 两图各 4 系列（指标 + p50/p80/p20）",
          js(pg, "document.querySelector('#i-pe').dataset.visibleSeries") == "4" and
          js(pg, "document.querySelector('#i-pb').dataset.visibleSeries") == "4")
    check(G, "03 31 行业分位柱", js(pg, "document.querySelector('#i-pctl').dataset.points") == "31")
    check(G, "03 覆盖表 31 行 + 覆盖警示写明 967 日 / 无 5/10 年",
          js(pg, "document.querySelectorAll('#iCov tbody tr').length") == 31 and
          "967" in pg.inner_text("#iValWarn") and "历史不足" in pg.inner_text("#iValWarn"))

    # 轮动 leader/天数随数据更新漂移：读实时 /api/today rotation_obs 对照
    with urllib.request.urlopen(BASE + "/api/today", timeout=40) as r:
        _ro = json.loads(r.read().decode("utf-8")).get("rotation_obs") or {}
    check(G, "04 轮动 headline / 连续天数 / 阶段与实时 API 一致",
          (_ro.get("leader") or "") in pg.inner_text("#iRotHead") and
          (str(_ro.get("duration")) + " 天") in pg.inner_text("#iRotHead") and
          js(pg, "document.querySelectorAll('#iRotStages div').length") == 4,
          pg.inner_text("#iRotHead")[:60])
    check(G, "04 IC / 局限 / 不能做什么都写明",
          "0.165" in pg.inner_text("#iRotStat") and "逐年" in pg.inner_text("#iRotCaveat") and
          "不能推荐下一个领涨行业" in pg.inner_text("#iRotCannot"))
    check(G, "04 阶段柱 4 根", js(pg, "document.querySelector('#i-rot').dataset.points") == "4")
    check(G, "05 成分股 10 行且链接到个股页",
          js(pg, "document.querySelectorAll('#iStocks tbody tr').length") == 10 and
          js(pg, "document.querySelector('#iStocks a').getAttribute('href').startsWith('/stock/?code=')"))
    check(G, "05 写明今日盘中快照（不是收盘价）", "快照" in pg.inner_text("#iStocksSub") and
          "不是收盘价" in pg.inner_text("#iStocksSub"))

    check(G, "7 个组件实例（同一套 AtlasChart.mount）", js(pg, "AtlasChart.registry().length") == 7,
          str(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")))
    check(G, "覆盖 treemap / bump / line / bars 四种图型",
          set(js(pg, "AtlasChart.registry().map(i=>i.spec.type)")) == {"treemap", "bump", "line", "bars"})
    check(G, "每图都有已绘制标记", js(pg, "document.querySelectorAll('.atlas-chart[data-drawn=\"1\"]').length") == 7)
    feet = js(pg, "Array.from(document.querySelectorAll('.atlas-chart')).map(h=>h.querySelector('.chart-foot').textContent)")
    check(G, "图脚写来源 / 数据日期 / 口径", all("来源" in f and "口径" in f for f in feet),
          str([f[:46] for f in feet[:2]]))
    no_errors(pg, errs, "行业页 1440", G)
    pg.screenshot(path=str(SHOTS / "industry-desktop.png"), full_page=True)
    ctx.close()


# ======================================================================
# C 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[C] 图表真正可用（浏览器实测）")
    G = "C 图表可用"
    ctx, pg, errs = open_page(browser)
    pg.wait_for_function("document.body.dataset.indReady==='1'", timeout=25000)
    HEAT, RANK, REL, PE, PB = "#i-heat", "#i-rank", "#i-rel", "#i-pe", "#i-pb"

    def attr(k, sel=PE):
        return js(pg, f"document.querySelector('{sel}').dataset.{k}")

    n_reg = js(pg, "AtlasChart.registry().length")
    cid = js(pg, f"document.querySelector('{PE}').dataset.chartId")

    # ① 热力三档切换（setData 不重建）
    pg.click('#iMode button[data-v="20d"]')
    pg.wait_for_timeout(350)
    check(G, "热力切换：近 20 日标题与榜单口径同步",
          "近 20 日" in pg.inner_text(f"{HEAT} .chart-head") and "近 20 日" in pg.inner_text("#iRankSub"))
    check(G, "热力切换：31 格仍在且实例数不变",
          js(pg, f"document.querySelectorAll('{HEAT} .tm-cell').length") == 31 and
          js(pg, "AtlasChart.registry().length") == n_reg)
    pg.click('#iMode button[data-v="60d"]')
    pg.wait_for_timeout(350)
    check(G, "热力切换：近 60 日可用", "近 60 日" in pg.inner_text(f"{HEAT} .chart-head"))
    pg.click('#iMode button[data-v="today"]')
    pg.wait_for_timeout(300)

    # ② 悬停：热力 tooltip 给全字段
    pg.locator(f"{HEAT} .tm-cell").first.scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    cb = pg.query_selector(f"{HEAT} .tm-cell").bounding_box()
    pg.mouse.move(cb["x"] + cb["width"] / 2, cb["y"] + cb["height"] / 2)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：热力 tooltip 给涨跌 / 市值 / PE-PB / 涨跌家数 / 成分股",
          tip["on"] and "流通市值" in tip["text"] and "PE / PB" in tip["text"] and "成分股" in tip["text"],
          tip["text"][:110])

    # ③ 热力点击 → 联动 03 / 05
    idx = cell_index(pg, "银行")
    check(G, "热力有银行格", idx >= 0, f"idx={idx}")
    pg.click(f"{HEAT} .tm-cell >> nth={idx}")
    pg.wait_for_timeout(600)
    check(G, "热力点击：选中行业切到银行", js(pg, "document.body.dataset.indName") == "银行")
    check(G, "热力点击：03 标题与大数跟随", "银行" in pg.inner_text("#iValTitle") and
          pg.inner_text("#iValBig") != "59.15", pg.inner_text("#iValTitle") + " / " + pg.inner_text("#iValBig"))
    check(G, "热力点击：05 成分股换成银行", "银行" in pg.inner_text("#iStocksTitle"))
    check(G, "热力点击：setData 不重建实例",
          js(pg, "AtlasChart.registry().length") == n_reg and
          js(pg, f"document.querySelector('{PE}').dataset.chartId") == cid)
    pg.wait_for_function("document.querySelectorAll('#iStocks tbody tr').length>0", timeout=25000)
    check(G, "热力点击：成分股表重新加载", js(pg, "document.querySelectorAll('#iStocks tbody tr').length") == 10)

    # ④ 覆盖表行点击 → 切换行业
    pg.locator("#iCov").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    pg.click("#iCov tbody tr >> nth=0")
    pg.wait_for_timeout(500)
    check(G, "覆盖表行点击切换行业", js(pg, "document.body.dataset.indName") == "农林牧渔",
          js(pg, "document.body.dataset.indName"))

    # ⑤ 排名带时间切换 + 缺失断段
    before = attr("visible", RANK)
    pg.click(f'{RANK} button[data-range-key="12w"]')
    pg.wait_for_timeout(300)
    check(G, "排名带时间切换：12w 档", attr("range", RANK) == "12w" and attr("points", RANK) == "12",
          f"range={attr('range', RANK)} points={attr('points', RANK)}")
    check(G, "排名带时间切换：可视窗口重算", attr("visible", RANK) != before, f"{before} -> {attr('visible', RANK)}")
    d1 = js(pg, f"document.querySelector('{RANK} svg').innerHTML.length")
    pg.click(f'{RANK} button[data-range-key="all"]')
    pg.wait_for_timeout(320)
    d2 = js(pg, f"document.querySelector('{RANK} svg').innerHTML.length")
    check(G, "排名带时间切换：SVG 实际重绘", d1 != d2, f"svg 长度 {d1} -> {d2}")
    check(G, "排名带缺失：跌出前 8 的段断开并统计缺失", attr("missing", RANK) != "0",
          f"missing={attr('missing', RANK)}")
    foot = pg.inner_text(f"{RANK} .chart-foot")
    check(G, "排名带缺失：图脚写「未补零 / 未连线」", "缺失" in foot and "未补零" in foot, foot[:120])
    ds = js(pg, f"Array.from(document.querySelectorAll('{RANK} svg path')).map(p=>p.getAttribute('d'))")
    cmds = sum(d.count("M") + d.count("L") for d in ds)
    pts, miss, nser = int(attr("points", RANK)), int(attr("missing", RANK)), int(attr("visibleSeries", RANK))
    check(G, "排名带缺失：存在多段 path（跌出前 8 断开）", any(d.count("M") >= 2 for d in ds),
          f"各 path M 次数={[d.count('M') for d in ds]}")
    check(G, "排名带缺失：只画有效点（命令数 = 点数×系列 − 缺失）",
          cmds == pts * nser - miss, f"点数={pts} 系列={nser} 缺失={miss} 命令={cmds}")
    check(G, "排名带：所有线都在绘图区内（不越界）",
          js(pg, f"(function(){{var s=document.querySelector('{RANK} svg');var vb=s.viewBox.baseVal;"
                 f"return Array.from(s.querySelectorAll('path')).every(p=>{{var b=p.getBBox();return b.y>=0 && b.y+b.height<=vb.height;}});}})()"))

    # ⑥ 相对走势：归一化 + 时间切换
    check(G, "相对走势：归一化单位与起点线",
          "点（起点=100）" in pg.inner_text(f"{REL} .chart-foot") or
          js(pg, f"document.querySelector('{REL}').__atlasChart.spec.normalize") is True)
    pg.click(f'{REL} button[data-range-key="60d"]')
    pg.wait_for_timeout(300)
    check(G, "相对走势时间切换：60d 档", attr("range", REL) == "60d" and attr("points", REL) == "60")

    # ⑦ 悬停：排名带 / PE 图
    pg.locator(f"{RANK} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    rb = pg.query_selector(f"{RANK} svg").bounding_box()
    pg.mouse.move(rb["x"] + rb["width"] * .5, rb["y"] + rb["height"] * .4)
    pg.wait_for_timeout(220)
    tip = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'),text:e.textContent};})()")
    check(G, "悬停：排名带 tooltip 给排名与 20 日收益", tip["on"] and "#" in tip["text"] and "20 日收益排名" in tip["text"],
          tip["text"][:110])

    # ⑧ 缩放（PE 图）
    pg.locator(f"{PE} .chart-canvas-wrap").scroll_into_view_if_needed()
    pg.wait_for_timeout(250)
    wb = pg.query_selector(f"{PE} .chart-canvas-wrap").bounding_box()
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
    pg.click(f"{PE} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位还原", attr("zoom") == "none")

    # ⑨ 图例开关
    n_before = js(pg, f"document.querySelectorAll('{PE} svg path').length")
    pg.click(f'{PE} [data-legend="中位线 p50"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "中位线 p50" in attr("hidden"), attr("hidden"))
    check(G, "图例：可见系列 4 → 3 且少画一条线",
          attr("visibleSeries") == "3" and js(pg, f"document.querySelectorAll('{PE} svg path').length") < n_before,
          f"visibleSeries={attr('visibleSeries')}")
    pg.click(f'{PE} [data-legend="中位线 p50"]')
    pg.wait_for_timeout(220)

    # ⑩ 指标切换 PE → PB
    pg.click('#iMetric button[data-v="pb"]')
    pg.wait_for_timeout(400)
    check(G, "指标切换：大数与标题换成 PB", "PB" in pg.inner_text("#iValTitle") and
          js(pg, "document.body.dataset.indMetric") == "pb")
    check(G, "指标切换：分位柱标题跟随", "PB" in pg.inner_text("#i-pctl .chart-head"))
    check(G, "指标切换：setData 不重建实例",
          js(pg, "AtlasChart.registry().length") == n_reg and
          js(pg, f"document.querySelector('{PE}').dataset.chartId") == cid)
    pg.click('#iMetric button[data-v="pe"]')
    pg.wait_for_timeout(300)

    # ⑪ 分位窗口切换 3y → 1y
    mark0 = js(pg, "document.querySelector('#iRulerMark').style.left")
    rect0 = js(pg, f"document.querySelector('{PE} svg').innerHTML.length")
    pg.click('#iWin button[data-v="1y"]')
    pg.wait_for_timeout(400)
    check(G, "分位窗口：一句话改用近 1 年", "近 1 年" in pg.inner_text("#iValSay"),
          pg.inner_text("#iValSay")[:80].replace("\n", " "))
    check(G, "分位窗口：分位尺标记重算", js(pg, "document.querySelector('#iRulerMark').style.left") != mark0,
          f"{mark0} -> {js(pg,'document.querySelector(\"#iRulerMark\").style.left')}")
    check(G, "分位窗口：主图分位带重算（SVG 重绘）",
          js(pg, f"document.querySelector('{PE} svg').innerHTML.length") != rect0)
    check(G, "分位窗口：覆盖表列头跟随", "近 1 年分位" in pg.inner_text("#iCov"))
    pg.click('#iWin button[data-v="3y"]')
    pg.wait_for_timeout(300)

    # ⑫ 历史不足：5y / 10y 档禁用
    dis = js(pg, "Array.from(document.querySelectorAll('#iWin button')).filter(b=>b.disabled).map(b=>b.dataset.v)")
    check(G, "历史不足：分位窗口 5y/10y 禁用", dis == ["5y", "10y"], str(dis))
    check(G, "历史不足：禁用档写明可用 967 日",
          js(pg, "Array.from(document.querySelectorAll('#iWin button[disabled]')).every(b=>b.title.includes('967'))"),
          str(js(pg, "Array.from(document.querySelectorAll('#iWin button[disabled]')).map(b=>b.title)")))
    dis2 = js(pg, f"Array.from(document.querySelectorAll('{PE} button[data-range-key]')).filter(b=>b.disabled).map(b=>b.dataset.rangeKey)")
    check(G, "历史不足：PE 图 5y 时间档禁用并标 insufficient_history",
          "5y" in dis2 and js(pg, f"document.querySelector('{PE} button[data-range-key=\"5y\"]').dataset.reason") == "insufficient_history",
          str(dis2))
    check(G, "历史不足：图脚写明「历史不足：N 档窗口超出可用」",
          "历史不足" in pg.inner_text(f"{PE} .chart-foot"), pg.inner_text(f"{PE} .chart-foot")[:130])
    check(G, "历史不足：四箱里 5y/10y 写「无法计算」",
          pg.inner_text("#iValCompare").count("无法计算") == 2)

    # ⑬ 主题切换
    js(pg, "window.__noReload = Math.random()")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    check(G, "refreshAll 后 7 个实例与 SVG 仍在",
          js(pg, "AtlasChart.registry().length") == 7 and
          js(pg, "document.querySelectorAll('.atlas-chart svg').length") >= 6)
    pg.click(f'{PE} button[data-range-key="1y"]')
    pg.wait_for_timeout(280)
    check(G, "深色主题后时间切换仍可用", attr("range") == "1y")
    t0 = js(pg, "performance.now()")
    js(pg, "AtlasChart.refreshAll()")
    dt = js(pg, "performance.now()") - t0
    check(G, "refreshAll 重绘 < 100ms", dt < 100, f"{dt:.1f}ms")
    no_errors(pg, errs, "行业页交互全流程", G)
    pg.screenshot(path=str(SHOTS / "industry-dark.png"), full_page=True)
    ctx.close()


# ======================================================================
# D 响应式
# ======================================================================
def test_responsive(browser):
    print("\n[D] 响应式与证据")
    G = "D 响应式"
    for w, h, name in ((1024, 900, "industry-1024.png"), (390, 844, "industry-mobile.png")):
        ctx, pg, errs = open_page(browser, PAGE, w, h)
        pg.wait_for_function("document.body.dataset.indReady==='1'", timeout=25000)
        no_errors(pg, errs, f"行业页 {w}")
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
    out = {"base": BASE, "stage": "step3-industry", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-industry-results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"Step 3 行业页验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

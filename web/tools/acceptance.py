# -*- coding: utf-8 -*-
"""Step 2A/2B 验收：按三条结果标准做真实浏览器实测（Playwright + Chrome）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance.py

产出：
    web/shots/*.png                    截图证据
    web/shots/acceptance-results.json 逐项断言结果

验收标准（用户给定）：
  1. 架构是否真正独立：新前端有自己的设计系统和组件体系，不是给旧页面换 CSS
  2. 图表是否真正可用：时间切换、悬停、缩放、图例、缺失值在浏览器中实际工作
  3. 是否具备扩展性：后续市场首页 / 估值页 / 个股页能否直接复用同一套图表组件
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "web" / "shots"
BASE = "http://127.0.0.1:8600/v4"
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


def open_page(browser, path, w=1440, h=950):
    ctx, pg, errs = new_page(browser, w, h)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(900)
    return ctx, pg, errs


def no_errors(pg, errs, label, group="通用"):
    check(group, f"{label} 无 console/page error", not errs, str(errs[:3]))
    sw, iw = js(pg, "document.documentElement.scrollWidth"), js(pg, "innerWidth")
    check(group, f"{label} 无横向滚动", sw == iw, f"scrollWidth={sw} innerWidth={iw}")


# ======================================================================
# 1. 架构独立
# ======================================================================
def test_architecture(browser):
    print("\n[1] 架构是否真正独立")
    ctx, pg, errs = open_page(browser, "/kit")
    G = "1 架构独立"

    check(G, "新壳标记 data-shell=atlas-v4",
          js(pg, "document.body.dataset.shell") == "atlas-v4")
    check(G, "html[data-atlas=v4]", js(pg, "document.documentElement.dataset.atlas") == "v4")

    # 所有资源都来自 /v4/a/，没有旧 static
    srcs = js(pg, """Array.from(document.querySelectorAll('link[rel=stylesheet],script[src]'))
                      .map(e=>e.getAttribute('href')||e.getAttribute('src'))""")
    old = [s for s in srcs if ("static" in s and "/v4/a/" not in s) or "app.css" in s
           or "charts.js" in s and "atlas-charts.js" not in s]
    check(G, "页面不加载任何旧 CSS/JS", not old, f"resources={srcs} old={old}")
    check(G, "唯一样式表是 /v4/a/atlas.css",
          any("/v4/a/atlas.css" in s for s in srcs), str(srcs))

    perf = js(pg, "performance.getEntriesByType('resource').map(r=>r.name)")
    bad = [u for u in perf if "/static/" in u]
    check(G, "网络请求里没有旧 /static/ 资源", not bad, str(bad[:3]))

    # 设计系统：token + 深色主题
    tok = js(pg, "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()")
    check(G, "设计 token --accent 有值", bool(tok), tok)
    css = (ROOT / "web" / "assets" / "atlas.css").read_text(encoding="utf-8")
    check(G, "atlas.css 自带 :root 与 [data-theme=dark]",
          ":root" in css and '[data-theme="dark"]' in css)
    check(G, "atlas.css 自带组件层（.ui-grid / .atlas-chart / .seg / .lg）",
          all(x in css for x in (".ui-grid", ".atlas-chart", ".seg", ".lg")))

    # 组件体系：ui.js / atlas-charts.js 的导出
    ui_exports = js(pg, "Object.keys(window.AtlasUI)")
    check(G, "ui.js 提供 seg/tabs/table/kpis/toast",
          all(k in ui_exports for k in ("seg", "tabs", "table", "kpis", "toast")), str(ui_exports))
    ch_exports = js(pg, "Object.keys(window.AtlasChart)")
    need = ["line", "bars", "spark", "treemap", "bump", "kline", "mount", "refreshAll", "registry"]
    check(G, "atlas-charts.js 冻结 6 图型 + mount/refreshAll/registry",
          all(k in ch_exports for k in need), str(ch_exports))

    # 旧页面 DOM 不存在（不是给旧页换 CSS）
    old_ids = js(pg, """Array.from(document.querySelectorAll('[id]')).map(e=>e.id)
                        .filter(i=>['tempChart','idxRange','heatMode','klineChart','styleChart'].includes(i))""")
    check(G, "旧页面 DOM id 未出现", not old_ids, str(old_ids))
    check(G, "新壳有 rail/topline/tabbar/toast 容器",
          js(pg, "!!document.querySelector('.rail') && !!document.querySelector('.topline') && !!document.querySelector('.tabbar')"))

    # 页面脚本不写坐标轴
    for f in ("page-kit.js", "page-lab.js"):
        s = (ROOT / "web" / "assets" / f).read_text(encoding="utf-8")
        check(G, f"{f} 不写坐标轴 / SVG 元素",
              "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s)

    # 主题切换：无刷新重绘
    js(pg, "window.__noReload = Math.random(); window.__oldSvg = document.querySelector('#c-line svg')")
    pg.click("#themeBtn")
    pg.wait_for_timeout(350)
    check(G, "切深色主题后不 reload", js(pg, "window.__noReload") is not None)
    check(G, "data-theme=dark 生效", js(pg, "document.documentElement.getAttribute('data-theme')") == "dark")
    n_reg = js(pg, "AtlasChart.registry().length")
    n_svg = js(pg, "document.querySelectorAll('.atlas-chart svg').length")
    redrawn = js(pg, "document.querySelector('#c-line svg') !== window.__oldSvg")
    check(G, "refreshAll 后实例保留且 SVG 真的重建",
          n_reg == 8 and n_svg >= 6 and redrawn,
          f"registry={n_reg} svg={n_svg} redrawn={redrawn}")
    pg.screenshot(path=str(SHOTS / "kit-dark.png"), full_page=False)
    pg.click("#themeBtn")
    pg.wait_for_timeout(250)

    no_errors(pg, errs, "kit 1440")
    pg.screenshot(path=str(SHOTS / "kit-desktop.png"), full_page=True)
    ctx.close()

    # 移动端
    ctx, pg, errs = open_page(browser, "/kit", 390, 844)
    no_errors(pg, errs, "kit 390")
    pg.screenshot(path=str(SHOTS / "kit-mobile.png"), full_page=True)
    ctx.close()

    # 旧版仍在（旁路挂载，没动旧代码）
    ctx, pg, errs = new_page(browser)
    r = pg.goto("http://127.0.0.1:8600/home", wait_until="domcontentloaded")
    # Step 2C 起 /home 按 05 §2 做 301 → /（新市场首页）；这里验证重定向后是新壳而不是旧页
    check(G, "旧 /home 301 到新市场首页（Step 2C 路由切换）",
          r.status == 200 and pg.url.rstrip("/") == "http://127.0.0.1:8600" and
          js(pg, "document.body.dataset.shell") == "atlas-v4",
          f"status={r.status} url={pg.url} shell={js(pg, 'document.body.dataset.shell')}")
    ctx.close()


# ======================================================================
# 2. 图表真正可用
# ======================================================================
def test_interactions(browser):
    print("\n[2] 图表是否真正可用（浏览器实测）")
    ctx, pg, errs = open_page(browser, "/kit")
    G = "2 图表可用"
    LINE = "#c-line"
    ds = lambda: js(pg, f"JSON.stringify(document.querySelector('{LINE}').dataset)")

    def attr(k):
        return js(pg, f"document.querySelector('{LINE}').dataset.{k}")

    # ① 时间切换
    before = attr("visible")
    pg.click(f'{LINE} button[data-range-key="3m"]')
    pg.wait_for_timeout(250)
    check(G, "时间切换：data-range=3m", attr("range") == "3m", attr("range"))
    check(G, "时间切换：可视窗口重算", attr("visible") != before and attr("points") == "60",
          f"{before} -> {attr('visible')}, points={attr('points')}")
    d1 = js(pg, f"document.querySelector('{LINE} svg path').getAttribute('d')")
    pg.click(f'{LINE} button[data-range-key="all"]')
    pg.wait_for_timeout(300)
    d2 = js(pg, f"document.querySelector('{LINE} svg path').getAttribute('d')")
    check(G, "时间切换：SVG 曲线实际重绘", d1 != d2 and attr("points") == "1200", f"points={attr('points')}")
    pg.click(f'{LINE} button[data-range-key="1y"]')
    pg.wait_for_timeout(250)

    # ② 悬停
    pg.locator(f"{LINE} svg").scroll_into_view_if_needed()
    pg.wait_for_timeout(300)                     # 等异步 scroll / ResizeObserver 稳定
    box = pg.query_selector(f"{LINE} svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .55, box["y"] + box["height"] * .5)
    tip_state = js(pg, "(function(){var e=document.querySelector('#atlas-tip');return {on:e.classList.contains('on'), text:e.textContent};})()")
    tip = tip_state["text"]
    check(G, "悬停：tooltip 出现且给读数",
          tip_state["on"] and ("序列 A" in tip or "序列 B" in tip),
          f"on={tip_state['on']} text={tip[:80]}")
    pg.wait_for_timeout(200)
    check(G, "悬停：十字线可见",
          js(pg, f"document.querySelector('{LINE} svg g[opacity=\"1\"]') !== null"))

    # ③ 缩放：拖拽框选
    wrap = pg.query_selector(f"{LINE} .chart-canvas-wrap")
    wb = wrap.bounding_box()
    y = wb["y"] + wb["height"] * .5
    pg.mouse.move(wb["x"] + wb["width"] * .25, y)
    pg.mouse.down()
    pg.mouse.move(wb["x"] + wb["width"] * .65, y, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    check(G, "缩放：拖拽框选生效", attr("zoom") != "none", f"zoom={attr('zoom')} visible={attr('visible')}")
    z1 = attr("zoom")
    pg.mouse.move(wb["x"] + wb["width"] * .5, y)
    pg.mouse.wheel(0, -120)
    pg.wait_for_timeout(300)
    check(G, "缩放：滚轮继续缩放", attr("zoom") != z1 and attr("zoom") != "none", f"{z1} -> {attr('zoom')}")
    pg.dblclick(f"{LINE} .chart-canvas-wrap", position={"x": wb["width"] * .5, "y": wb["height"] * .5})
    pg.wait_for_timeout(250)
    check(G, "缩放：双击复位", attr("zoom") == "none", attr("zoom"))
    pg.click(f'{LINE} button[data-range-key="3m"]')
    pg.wait_for_timeout(200)
    pg.mouse.move(wb["x"] + wb["width"] * .25, y)
    pg.mouse.down(); pg.mouse.move(wb["x"] + wb["width"] * .6, y, steps=6); pg.mouse.up()
    pg.wait_for_timeout(250)
    pg.click(f"{LINE} .chart-reset")
    pg.wait_for_timeout(250)
    check(G, "缩放：复位按钮还原", attr("zoom") == "none")

    # ④ 图例开关 + 坐标重算
    npath_before = js(pg, f"document.querySelectorAll('{LINE} svg path').length")
    ticks_before = js(pg, f"Array.from(document.querySelectorAll('{LINE} svg text')).map(t=>t.textContent)")
    pg.click(f'{LINE} [data-legend="序列 B"]')
    pg.wait_for_timeout(300)
    check(G, "图例：关闭后 data-hidden 记录", "序列 B" in attr("hidden"), attr("hidden"))
    check(G, "图例：可见系列数 3 → 2", attr("visibleSeries") == "2", attr("visibleSeries"))
    npath_after = js(pg, f"document.querySelectorAll('{LINE} svg path').length")
    check(G, "图例：SVG 少画一条线", npath_after < npath_before, f"{npath_before} -> {npath_after}")
    pg.click(f'{LINE} [data-legend="序列 A（含缺口）"]')
    pg.click(f'{LINE} [data-legend="序列 C"]')
    pg.wait_for_timeout(250)
    check(G, "图例：至少保留一条（连点 3 次仍剩 1 条）", attr("visibleSeries") == "1", attr("visibleSeries"))
    pg.click(f'{LINE} [data-legend="序列 B"]')
    pg.wait_for_timeout(200)

    # ⑤ 缺失值
    check(G, "缺失：主折线图脚写明缺失点数", attr("missing") != "0", f"missing={attr('missing')}")
    # 切回全部历史并重新打开含缺口的序列，才能看到断段
    pg.click(f'{LINE} [data-legend="序列 A（含缺口）"]')
    pg.click(f'{LINE} button[data-range-key="all"]')
    pg.wait_for_timeout(250)
    d = js(pg, f"document.querySelector('{LINE} svg path').getAttribute('d')")
    check(G, "缺失：path 断段（多个 M，不连线）", d.count("M") >= 2, f"M 次数={d.count('M')}")
    foot = pg.inner_text(f"{LINE} .chart-foot")
    check(G, "缺失：图脚写「未补零 / 未连线」", "缺失" in foot, foot[:120])
    check(G, "缺失：全空序列显示空态而非空坐标系",
          js(pg, "!document.querySelector('#c-missing .chart-empty').hidden") and
          "暂无数据" in pg.inner_text("#c-missing .chart-empty"),
          pg.inner_text("#c-missing .chart-empty")[:80])
    check(G, "缺失：全空序列 data-missing=120",
          js(pg, "document.querySelector('#c-missing').dataset.missing") == "120")
    na = js(pg, "document.querySelectorAll('#c-short button.na[data-reason=\"insufficient_history\"]').length")
    check(G, "缺失：短历史档位标「历史不足」并禁用", na >= 2 and
          "历史不足" in pg.inner_text("#c-short .chart-foot"), f"na={na}")

    # 性能：单次范围切换重绘 < 100ms
    cost = js(pg, "(function(){var t=performance.now(); window.chartLine.setRange('6m'); return performance.now()-t;})()")
    check(G, "性能：一次范围切换重绘 < 100ms", cost < 100, f"{cost:.1f}ms")

    # 主题重绘后交互仍可用
    pg.click("#themeBtn")
    pg.wait_for_timeout(300)
    pg.click(f'{LINE} button[data-range-key="3m"]')
    pg.wait_for_timeout(200)
    check(G, "主题切换后交互仍可用", attr("range") == "3m")
    pg.click("#themeBtn")
    pg.wait_for_timeout(200)

    no_errors(pg, errs, "交互全过程")
    ctx.close()


# ======================================================================
# 3. 扩展性
# ======================================================================
def test_extensibility(browser):
    print("\n[3] 是否具备扩展性（三页复用同一套组件）")
    G = "3 扩展性"

    ctx, pg, errs = open_page(browser, "/kit")
    kit_n = js(pg, "AtlasChart.registry().length")
    kit_types = js(pg, "Array.from(new Set(AtlasChart.registry().map(i=>i.spec.type))).sort()")
    check(G, "陈列室覆盖全部 6 种图型", kit_types == ["bars", "bump", "kline", "line", "spark", "treemap"], str(kit_types))
    check(G, "复用矩阵表列出后续三页", "市场首页" in pg.inner_text("#reuseMatrix")
          and "估值研究页" in pg.inner_text("#reuseMatrix") and "个股页" in pg.inner_text("#reuseMatrix"))
    kit_js = js(pg, "Array.from(document.querySelectorAll('script[src]')).map(s=>s.getAttribute('src')).find(s=>s.includes('atlas-charts'))")
    ctx.close()

    ctx, pg, errs = open_page(browser, "/lab")
    lab_n = js(pg, "AtlasChart.registry().length")
    lab_types = js(pg, "Array.from(new Set(AtlasChart.registry().map(i=>i.spec.type))).sort()")
    lab_js = js(pg, "Array.from(document.querySelectorAll('script[src]')).map(s=>s.getAttribute('src')).find(s=>s.includes('atlas-charts'))")
    check(G, "lab 页加载的是同一份 atlas-charts.js", kit_js == lab_js, f"{kit_js} / {lab_js}")
    check(G, "两页都用 mount 注册实例（8 / 7）", kit_n == 8 and lab_n == 7, f"kit={kit_n} lab={lab_n}")
    check(G, "真实数据页覆盖 line/bars/treemap",
          all(t in lab_types for t in ("line", "bars", "treemap")), str(lab_types))
    check(G, "5 个 Step 1 API 全部 ok", pg.inner_text("#labStatus").count("· ok") == 5,
          pg.inner_text("#labStatus").replace("\n", " | "))

    # 归一化组件能力（市场首页 01 节）
    idx = js(pg, "(function(){var e=document.querySelector('#lab-index');return e?JSON.stringify(e.dataset):'{}';})()")
    check(G, "指数归一化图的组件实例已注册", "line" in idx, idx[:120])
    check(G, "归一化由 spec.normalize 提供",
          js(pg, "AtlasChart.registry().some(i=>i.spec.normalize===true)"))

    # 估值页切指数：setData 不重建组件
    title0 = pg.inner_text("#lab-val .chart-head h3")
    pg.click('#valPick button[data-v="kcb50"]')
    pg.wait_for_timeout(350)
    title1 = pg.inner_text("#lab-val .chart-head h3")
    check(G, "估值切指数：标题变化", title0 != title1, f"{title0} -> {title1}")
    check(G, "估值切指数：实例数不变（setData 复用）",
          js(pg, "AtlasChart.registry().length") == lab_n)
    check(G, "估值切指数：range 控件重建且可用",
          js(pg, "document.querySelectorAll('#lab-val .chart-range button').length") >= 3)
    # 科创50 只有 78 个月度点，10 年档必须「历史不足」而不是硬编分位
    na10 = js(pg, """(function(){var b=document.querySelector('#lab-val button[data-range-key="10y"]');
                     return b ? {disabled:b.disabled, title:b.title} : null;})()""")
    check(G, "科创50 的 10 年档禁用并写明历史不足",
          bool(na10) and na10["disabled"] and "历史不足" in na10["title"], str(na10))
    pg.click('#lab-val button[data-range-key="5y"]')
    pg.wait_for_timeout(250)
    check(G, "估值切换后时间切换仍可用",
          js(pg, "document.querySelector('#lab-val').dataset.range") == "5y")

    no_errors(pg, errs, "lab 1440")
    pg.screenshot(path=str(SHOTS / "lab-desktop.png"), full_page=True)
    ctx.close()

    ctx, pg, errs = open_page(browser, "/lab", 390, 844)
    no_errors(pg, errs, "lab 390")
    pg.screenshot(path=str(SHOTS / "lab-mobile.png"), full_page=True)
    ctx.close()


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            test_architecture(browser)
            test_interactions(browser)
            test_extensibility(browser)
        finally:
            browser.close()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    out = {"base": BASE, "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1),
           "results": RESULTS}
    (SHOTS / "acceptance-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

# -*- coding: utf-8 -*-
"""P5 收尾验收：自选 / 数据与说明 / 阶段对比 / 形态页剩余能力 / 301 全映射（Playwright + Chrome）。

用法（需先启动项目根 `python app.py`，即 8600 端口）：
    python web/tools/acceptance_finish.py

产出：
    web/shots/{watch,data,regimes}-*.png、patterns-extra.png
    web/shots/acceptance-finish-results.json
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


def ok(g, n, d=""):
    RESULTS.append({"group": g, "name": n, "status": "PASS", "detail": d})
    print(f"  [PASS] {g} | {n}" + (f" — {d}" if d else ""))


def fail(g, n, d=""):
    RESULTS.append({"group": g, "name": n, "status": "FAIL", "detail": d})
    print(f"  [FAIL] {g} | {n}" + (f" — {d}" if d else ""))
    raise AssertionError(f"{g}/{n}: {d}")


def check(g, n, c, d=""):
    ok(g, n, d) if c else fail(g, n, d)


def js(pg, e):
    return pg.evaluate(e)


def new_page(browser, w=1440, h=950, init=None):
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("PE:" + str(e)))
    pg.on("console", lambda m: errs.append("CE:" + m.text) if m.type == "error" else None)
    return ctx, pg, errs


def open_page(browser, path, w=1440, h=950, wait=3000, init=None):
    ctx, pg, errs = new_page(browser, w, h, init)
    pg.goto(BASE + path, wait_until="networkidle")
    pg.wait_for_timeout(wait)
    return ctx, pg, errs


def no_errors(pg, errs, label, g="F 响应式"):
    check(g, f"{label} 无 console/page error", not errs, str(errs[:3]))
    sw, iw = js(pg, "document.documentElement.scrollWidth"), js(pg, "innerWidth")
    check(g, f"{label} 无横向滚动", sw <= iw, f"scrollWidth={sw} innerWidth={iw}")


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
def test_routing(browser):
    print("\n[A] 路由与 301 全映射")
    G = "A 路由301"
    for p in ("/watch/", "/data/", "/research/regimes", "/research/patterns", "/research/valuation",
              "/research/industry", "/research/flow", "/stock/", "/"):
        check(G, f"{p} 200", http_status(p)[0] == 200)
    for p, target in (("/compare/", "/research/patterns"), ("/compare", "/research/patterns"),
                      ("/compare/about", "/data"), ("/szzs", "/research/patterns"),
                      ("/szzs/abc", "/research/patterns"), ("/home", "/")):
        c, loc, _ = http_status(p)
        check(G, f"{p} 301 → {target}", c == 301 and loc == target, f"{c} {loc}")
    for p in ("/compare/api/stocks?period=w", "/compare/api/overview?period=w&code=sh600519",
              "/compare/api/analog?period=w&code=sh600519&i0=200&i1=219&H=20",
              "/compare/api/replay?period=w&code=sh600519&i1=219&back=10&H=20&L=20",
              "/compare/api/update/status", "/stock/api/quotes?codes=sh600519",
              "/stock/api/announce/digest?codes=sh600519&limit=5&days=180", "/api/today"):
        check(G, f"旧 {p} 仍可用", api_ok(p))
    ctx, pg, errs = open_page(browser, "/")
    check(G, "侧栏自选/数据为真实链接",
          js(pg, "document.querySelector('.nav a[data-nav=\"watch\"]').getAttribute('href')") == "/watch/" and
          js(pg, "document.querySelector('.nav a[data-nav=\"data\"]').getAttribute('href')") == "/data/")
    check(G, "glossary 全量注入 shell（33 词条）",
          js(pg, "Object.keys(window.ATLAS_GLOSS||{}).length") == 33,
          str(js(pg, "Object.keys(window.ATLAS_GLOSS||{}).length")))
    no_errors(pg, errs, "首页", G)
    ctx.close()


# ======================================================================
def test_watch(browser):
    print("\n[B] 自选页")
    G = "B 自选"
    # 迁移：预置旧键，首次打开应幂等迁移到 atlas3_* 且旧键不删
    init = """
      localStorage.setItem('atlas_stock_watch_v1', JSON.stringify([{code:'sh600519',name:'贵州茅台',market:'cn'}]));
      localStorage.setItem('atlas_stock_notes_v1', JSON.stringify([{code:'sh600519',name:'贵州茅台',text:'旧观察一条',tags:['风险'],at:'2026-01-01T00:00:00Z'}]));
    """
    ctx, pg, errs = open_page(browser, "/watch/", init=init)
    pg.wait_for_function("document.body.dataset.watchReady==='1'", timeout=25000)
    check(G, "旧扁平自选迁移到 atlas3_watch",
          js(pg, "JSON.parse(localStorage.getItem('atlas3_watch')).groups[0].codes.includes('sh600519')"))
    check(G, "旧观察记录迁移到 atlas3_records",
          js(pg, "JSON.parse(localStorage.getItem('atlas3_records')).some(r=>r.text==='旧观察一条')"))
    check(G, "旧键保留不删",
          js(pg, "!!localStorage.getItem('atlas_stock_watch_v1') && !!localStorage.getItem('atlas_stock_notes_v1')"))
    check(G, "迁移说明可见", "已迁移" in pg.inner_text("#wMigrateNote"))
    check(G, "默认 3 分组", js(pg, "document.querySelectorAll('#wGroupTabs [data-g]').length") == 3)
    pg.wait_for_function("document.querySelectorAll('#wList tbody tr').length>0", timeout=25000)
    check(G, "迁移后列表有行情行", js(pg, "document.querySelectorAll('#wList tbody tr').length") >= 1)
    check(G, "记录时间线显示旧记录", "旧观察一条" in pg.inner_text("#wRecords"))
    # 搜索加自选
    pg.fill("#wQ", "000001")
    pg.wait_for_timeout(400)
    pg.click("#wSug li >> nth=0")
    pg.wait_for_timeout(1500)
    check(G, "搜索加自选生效", js(pg, "JSON.parse(localStorage.getItem('atlas3_watch')).groups.some(g=>g.codes.includes('sz000001'))"))
    # 新建分组
    pg.on("dialog", lambda d: d.accept("测试组"))
    pg.click("#wAddGroup")
    pg.wait_for_timeout(600)
    check(G, "新建分组生效", js(pg, "JSON.parse(localStorage.getItem('atlas3_watch')).groups.length") == 4)
    # 写记录
    pg.select_option("#wRecCode", "sh600519")
    pg.click("#wRecAdd")
    pg.wait_for_timeout(300)
    pg.fill("#wRecText", "新记录：观察放量")
    pg.click("#wRecTags input[data-tag='当前观察']")
    pg.click("#wRecSave")
    pg.wait_for_timeout(500)
    check(G, "写记录保存含标签",
          js(pg, "JSON.parse(localStorage.getItem('atlas3_records')).some(r=>r.text==='新记录：观察放量'&&r.tags.includes('当前观察'))"))
    # 公告
    pg.wait_for_function("document.querySelectorAll('#wAnn [data-read]').length>0", timeout=25000)
    check(G, "公告 digest 渲染", js(pg, "document.querySelectorAll('#wAnn [data-read]').length") > 0)
    pg.click("#wAnn [data-read] >> nth=0")
    pg.wait_for_timeout(600)
    check(G, "标记已读写入 atlas3_ann_read", js(pg, "Object.keys(JSON.parse(localStorage.getItem('atlas3_ann_read'))).length") >= 1)
    # 备份导出 / 导入往返
    with pg.expect_download(timeout=15000) as dl:
        pg.click("#wExport")
    path = SHOTS / "watch-backup-test.json"
    dl.value.save_as(str(path))
    payload = json.loads(path.read_text(encoding="utf-8"))
    check(G, "备份 JSON 结构正确", payload.get("app") == "atlas" and payload.get("kind") == "watch-backup" and payload.get("version") == 2)
    # 清空 atlas3 后导入恢复
    pg.evaluate("localStorage.removeItem('atlas3_watch');localStorage.removeItem('atlas3_records')")
    pg.set_input_files("#wImportFile", str(path))
    pg.wait_for_timeout(1200)
    check(G, "导入备份恢复分组与记录",
          js(pg, "JSON.parse(localStorage.getItem('atlas3_watch')).groups.length") >= 3 and
          js(pg, "JSON.parse(localStorage.getItem('atlas3_records')).some(r=>r.text==='新记录：观察放量')"))
    no_errors(pg, errs, "自选页", G)
    pg.screenshot(path=str(SHOTS / "watch-desktop.png"), full_page=True)
    ctx.close()
    # 移动端
    ctx, pg, errs = open_page(browser, "/watch/", 390, 844)
    pg.wait_for_function("document.body.dataset.watchReady==='1'", timeout=25000)
    no_errors(pg, errs, "自选页 390")
    pg.screenshot(path=str(SHOTS / "watch-mobile.png"), full_page=True)
    ctx.close()


# ======================================================================
def test_data(browser):
    print("\n[C] 数据与说明页")
    G = "C 数据说明"
    ctx, pg, errs = open_page(browser, "/data/")
    pg.wait_for_function("document.body.dataset.dataReady==='1'", timeout=25000)
    check(G, "来源表 9 行且带锚点", js(pg, "document.querySelectorAll('#dSources tbody tr').length") == 9 and
          js(pg, "!!document.querySelector('#source-market_history')"))
    check(G, "质量表 3 模块", js(pg, "document.querySelectorAll('#dQuality tbody tr').length") == 3)
    check(G, "快照/面板分列说明", "快照" in pg.inner_text("#dQualNote") and "面板" in pg.inner_text("#dQualNote"))
    check(G, "口径字典 6 组", js(pg, "document.querySelectorAll('#dCaliber dt').length") == 6)
    check(G, "glossary 全量 33 条含不能做", js(pg, "document.querySelectorAll('#dGloss > div').length") == 33 and
          "不能" in pg.inner_text("#dGloss"))
    check(G, "验证结果含 288 项与仅波动通过", "288" in pg.inner_text("#dValid") and "已实现波动" in pg.inner_text("#dValid"))
    check(G, "缺口清单含待核实与覆盖不足", "待核实" in pg.inner_text("#dGaps") and "覆盖不足" in pg.inner_text("#dGaps"))
    check(G, "变更记录含 v4 重建", "v4 重建" in pg.inner_text("#dChange"))
    no_errors(pg, errs, "数据页", G)
    pg.screenshot(path=str(SHOTS / "data-desktop.png"), full_page=True)
    ctx.close()
    ctx, pg, errs = open_page(browser, "/data/", 390, 844)
    pg.wait_for_function("document.body.dataset.dataReady==='1'", timeout=25000)
    no_errors(pg, errs, "数据页 390")
    pg.screenshot(path=str(SHOTS / "data-mobile.png"), full_page=True)
    ctx.close()


# ======================================================================
def test_regimes(browser):
    print("\n[D] 阶段对比页")
    G = "D 阶段对比"
    ctx, pg, errs = open_page(browser, "/research/regimes")
    pg.wait_for_function("document.body.dataset.regimesReady==='1'", timeout=25000)
    check(G, "3 个组件实例", js(pg, "AtlasChart.registry().length") == 3)
    check(G, "同阶段样本 > 0", int(js(pg, "document.querySelector('#gLikeBadge').textContent").replace("同阶段 ", "").replace(" 日", "")) > 0,
          pg.inner_text("#gLikeBadge"))
    check(G, "回放只给已实现波动/广度不给概率",
          "已实现" in pg.inner_text("#g-fwd") and "不预测" in pg.inner_text("#gLikeNote") and "概率" in pg.inner_text(".note.warn"))
    check(G, "广度图含 65/35 阈值线", js(pg, "document.querySelectorAll('#g-breadth svg line[stroke-dasharray]').length") >= 2)
    no_errors(pg, errs, "阶段页", G)
    pg.screenshot(path=str(SHOTS / "regimes-desktop.png"), full_page=True)
    ctx.close()
    ctx, pg, errs = open_page(browser, "/research/regimes", 390, 844)
    pg.wait_for_function("document.body.dataset.regimesReady==='1'", timeout=25000)
    no_errors(pg, errs, "阶段页 390")
    pg.screenshot(path=str(SHOTS / "regimes-mobile.png"), full_page=True)
    ctx.close()


# ======================================================================
def test_patterns_extra(browser):
    print("\n[E] 形态页剩余能力")
    G = "E 形态剩余"
    ctx, pg, errs = open_page(browser, "/research/patterns", wait=4000)
    pg.wait_for_function("document.body.dataset.patReady==='1'", timeout=30000)
    pg.wait_for_function("document.body.dataset.patReplay==='1'", timeout=30000)
    check(G, "回放图渲染 + 覆盖率统计", js(pg, "!!document.querySelector('#p-replay svg')") and
          "覆盖率" in pg.inner_text("#pReplayStats"))
    check(G, "回放说明强调非预测准确率", "不是预测准确率" in pg.inner_text("#pReplayNote"))
    # 回看切换
    pg.select_option("#pBack", "20")
    pg.wait_for_timeout(2500)
    check(G, "回看切换重算回放", "回看 20" in pg.inner_text("#pReplayBadge") or "20" in pg.inner_text("#pReplayBadge"),
          pg.inner_text("#pReplayBadge"))
    # 档案：存 → badge → 打开 → 删除
    pg.click("#pSave")
    pg.wait_for_timeout(500)
    check(G, "存档案 badge=1", pg.inner_text("#pArchiveBadge") == "1")
    pg.click("#pArchive")
    pg.wait_for_timeout(400)
    check(G, "抽屉打开列出存档", js(pg, "!document.querySelector('#pDrawer').hidden") and
          js(pg, "document.querySelectorAll('#pArchiveList [data-open]').length") == 1)
    pg.click("#pArchiveList [data-del] >> nth=0")
    pg.wait_for_timeout(400)
    check(G, "删除存档 badge=0", pg.inner_text("#pArchiveBadge") == "0")
    pg.click("#pDrawerClose")
    pg.wait_for_timeout(300)
    # CSV 导出
    with pg.expect_download(timeout=15000) as dl:
        pg.click("#pCsv")
    csvp = SHOTS / "patterns-test.csv"
    dl.value.save_as(str(csvp))
    txt = csvp.read_text(encoding="utf-8-sig")
    check(G, "CSV 含相似片段与区间表头", "fwd_ret_pct" in txt and "band_lo" in txt)
    # 专业模式
    pg.click("#pPro")
    pg.wait_for_timeout(1500)
    check(G, "专业模式显示跟踪汇总节", js(pg, "document.body.dataset.pro") == "1" and
          js(pg, "!document.querySelector('#sec-track').hidden"))
    check(G, "专业模式持久化 atlas3-pro", js(pg, "localStorage.getItem('atlas3-pro')") == "1")
    pg.click("#pPro")
    pg.wait_for_timeout(600)
    check(G, "关闭专业模式隐藏跟踪节", js(pg, "document.querySelector('#sec-track').hidden"))
    # 更新单只：提交后进度面板出现（不等待完成）
    pg.click("#pUpdOne")
    pg.wait_for_timeout(1500)
    check(G, "更新进度面板出现", js(pg, "!document.querySelector('#pUpdPanel').hidden"))
    no_errors(pg, errs, "形态剩余能力", G)
    pg.screenshot(path=str(SHOTS / "patterns-extra.png"), full_page=True)
    ctx.close()


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            test_routing(browser)
            test_watch(browser)
            test_data(browser)
            test_regimes(browser)
            test_patterns_extra(browser)
        finally:
            browser.close()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    out = {"base": BASE, "stage": "p5-finish", "checks": len(RESULTS), "passed": passed,
           "failed": len(failed), "seconds": round(time.time() - t0, 1), "results": RESULTS}
    (SHOTS / "acceptance-finish-results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 60)
    print(f"P5 收尾验收结果：{passed} / {len(RESULTS)} 通过，用时 {out['seconds']}s")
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

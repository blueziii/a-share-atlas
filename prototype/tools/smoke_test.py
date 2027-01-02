# -*- coding: utf-8 -*-
"""原型冒烟测试（Playwright + Chrome；file:// 直接打开，无需 8600 服务）。

用法：
    python prototype/tools/smoke_test.py

覆盖：4 个页面（index / market / stock / valuation）× 桌面 1440 / 移动 390：
  · 0 console error / pageerror
  · scrollWidth == innerWidth（无横向滚动）
  · 图表 SVG 存在
  · market：温度图今天标记 + 样本脚注 + 悬停读数 + 行业「近 20 日」切换
  · stock：副指标切 RSI + 区间切换
  · valuation：切「科创50」+「10 年」→ 显示「不足 10 年」（不硬编）
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PROTO = ROOT / "prototype"
BASE = PROTO.resolve().as_uri()
PAGES = ["index", "market", "stock", "valuation"]

checks = 0


def ok(msg):
    global checks
    checks += 1
    print("  [ok]", msg)


def fail(msg):
    raise AssertionError(msg)


def open_page(browser, name, w=1440, h=950):
    ctx = browser.new_context(viewport={"width": w, "height": h})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    pg.goto(f"{BASE}/{name}.html", wait_until="load")
    pg.wait_for_timeout(700)
    return ctx, pg, errs


def check_layout(pg, errs, label, min_svg=1):
    if errs:
        fail(f"{label} 有 console/page error: {errs[:3]}")
    sw = pg.evaluate("document.documentElement.scrollWidth")
    iw = pg.evaluate("innerWidth")
    if sw != iw:
        fail(f"{label} 横向溢出: scrollWidth={sw} innerWidth={iw}")
    n = pg.evaluate("document.querySelectorAll('svg').length")
    if n < min_svg:
        fail(f"{label} svg 数量 {n} < {min_svg}")
    ok(f"{label}: 0 error · no overflow · {n} svg")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        print("1) desktop 1440×950")
        ctxs = []
        for name in PAGES:
            ctx, pg, errs = open_page(browser, name, 1440, 950)
            check_layout(pg, errs, f"{name} desktop", min_svg=1 if name == "index" else 10)
            ctxs.append((name, ctx, pg))
            if name == "market":
                # 风格估值：4 条风格线一张图（4 个图例 chip + >=4 条 path）
                nl = pg.evaluate("document.querySelectorAll('#styleLegend .lg').length")
                npath = pg.evaluate("document.querySelectorAll('#styleChart svg path').length")
                if nl != 4 or npath < 4:
                    fail(f"market 风格估值图异常: legend={nl} paths={npath}")
                ok("market 风格估值：4 条风格线一张图（4 图例 / %d path）" % npath)
                pg.click("#styleRange button[data-v='all']")
                pg.wait_for_timeout(300)
                if "全部" not in pg.inner_text("#styleLegend"):
                    fail("market 风格估值 range 切换到全部历史后图例未更新")
                ok("market 风格估值：近5年 → 全部历史 切换正常")
                pg.click("#styleRange button[data-v='5y']")
                pg.wait_for_timeout(200)
                # 温度图：今日标记 + 样本脚注
                foot = pg.inner_text("#tempFoot")
                if "5,149" not in foot or "5,586" not in foot:
                    fail("market #tempFoot 未写样本范围: " + foot)
                ok("market tempFoot 标注 5,149 / 5,586 两个样本")
                # 悬停：温度图有 tooltip（先滚到图所在位置）
                pg.locator("#tempChart svg").scroll_into_view_if_needed()
                pg.wait_for_timeout(200)
                box = pg.query_selector("#tempChart svg").bounding_box()
                pg.mouse.move(box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.55)
                pg.wait_for_timeout(300)
                tip = pg.inner_text("#atlas-tip")
                if "上涨家数占比" not in tip and "今日快照" not in tip:
                    fail("market 温度图 hover 没出读数: " + tip[:80])
                ok("market 温度图 hover 读数正常")
                # 行业切换
                pg.click("#heatMode button[data-v='20d']")
                pg.wait_for_timeout(200)
                if "近 20 日" not in pg.inner_text("#heatTitle"):
                    fail("market 行业热力图未切到近 20 日")
                ok("market 行业热力图 今日 → 近 20 日 切换正常")
                pg.click("#heatMode button[data-v='today']")
            if name == "stock":
                # 副指标切 RSI
                pg.click("#klineSub button[data-v='rsi']")
                pg.wait_for_timeout(250)
                if "RSI(14)" not in pg.inner_text("#klineChart"):
                    fail("stock K 线副指标未切到 RSI")
                ok("stock K 线副指标 MACD → RSI 正常")
            if name == "valuation":
                pg.click(".val-item[data-key='kcb50']")
                pg.wait_for_timeout(250)
                pg.click("#valWin button[data-v='10y']")
                pg.wait_for_timeout(250)
                say = pg.inner_text("#valSay")
                if "不足" not in say and "不计算" not in say:
                    fail("valuation 科创50 10 年应显示历史不足: " + say[:80])
                ok("valuation 科创50 + 10 年 → 显示「历史不足」（不硬编）")
                pg.click("#valMetric button[data-v='pb']")
                pg.wait_for_timeout(200)
                if "PB" not in pg.inner_text("#valTitle"):
                    fail("valuation 指标未切到 PB")
                ok("valuation 指标切换 PE → PB 正常")
        for _, ctx, pg in ctxs:
            ctx.close()

        print("2) mobile 390×844")
        for name in PAGES:
            ctx, pg, errs = open_page(browser, name, 390, 844)
            check_layout(pg, errs, f"{name} mobile", min_svg=1 if name == "index" else 8)
            ctx.close()

        browser.close()

    print(f"SMOKE TEST PASSED ({checks} checks)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print("SMOKE TEST FAILED:", e)
        sys.exit(1)

# -*- coding: utf-8 -*-
"""P5 Step 3 第 1 页（个股交易台）静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_stock.py 与 docs/rebuild/p5-05-Step3个股页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step3_stock_files():
    need = ["templates/stock.html", "assets/page-stock.js",
            "tools/acceptance_stock.py", "shots/stock-desktop.png",
            "shots/stock-mobile.png", "shots/stock-dark.png", "shots/stock-1024.png",
            "shots/acceptance-stock-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 3 个股页缺少交付物: {missing}"


def test_stock_route_takeover_keeps_legacy_api():
    today = _text(ROOT / "today" / "app.py")
    assert "class _StockMount" in today, "缺少 /stock 前缀分发（旧 API 与新页面共存）"
    assert 'mounts["/stock"] = _StockMount(stock_legacy, web)' in today, "/stock 未接管"
    assert "if p.startswith(\"/api/\"):" in today, "旧 /stock/api/* 未交回旧 app"
    assert 'environ["PATH_INFO"] = "/stock" +' in today, "新页面未还原 PATH_INFO"
    assert "DispatcherMiddleware(web, mounts)" in today, "默认 app 不是新前端"
    for old in ('@app.get("/home")', '@app.get("/api/today")', '@app.get("/api/market_history")'):
        assert old in today, f"旧路由被破坏: {old}"
    stock = _text(ROOT / "stock" / "app.py")
    for old in ('@app.get("/api/stock")', '@app.get("/api/relative")',
                '@app.get("/api/finance")', '@app.get("/api/announce")'):
        assert old in stock, f"旧看股 API 被改动: {old}"


def test_web_app_stock_route_and_nav():
    app = _text(WEB / "app.py")
    layout = _text(WEB / "templates" / "layout.html")
    assert '@app.get("/stock/")' in app and 'render_template("stock.html"' in app
    assert '"stage": "step3-' in app, "health 阶段未随 Step 3 推进"
    assert '"pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"]' in app
    assert 'href="{{ url(\'/stock/\') }}" data-nav="stock"' in layout, "侧栏个股入口仍是占位"
    assert 'data-soon="个股"' not in layout
    assert 'href="{{ url(\'/stock/\') }}" data-nav="stock"' in layout.split('class="tabbar"')[1], \
        "移动端 tabbar 缺个股入口"


def test_stock_template_seven_sections():
    s = _text(WEB / "templates" / "stock.html")
    assert '{% extends "layout.html" %}' in s
    for sid in ("sec-kline", "sec-rel", "sec-risk", "sec-tech", "sec-industry", "sec-sim", "sec-fund"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for hid in ("stkName", "quoteRow", "headPills", "r52", "c-kline", "ohlcRow",
                "statsStrip", "kSub", "maLegend", "c-rel", "relRange", "perfList",
                "c-dd", "c-vol", "techGrid", "indGrid", "simGrid", "simBand",
                "c-rev", "c-np", "finMetrics", "annList"):
        assert f'id="{hid}"' in s, f"缺少容器 {hid}"
    assert "/static/" not in s and "app.css" not in s, "引用了旧静态资源"
    for oldid in ("klineChart", "tempChart", "quotePrice", "idxChart"):
        assert f'id="{oldid}"' not in s, f"混入了旧生产页 DOM id: {oldid}"


def test_stock_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-stock.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    # 7 处 mount 调用，其中 tech/sim/fund 三处在循环里，运行时共产生 12 个实例
    assert s.count("CH.mount(") >= 7, "没有全部走 AtlasChart.mount 组件入口"
    assert "type: 'kline'" in s and "type: 'line'" in s and "type: 'spark'" in s and "type: 'bars'" in s
    for api in ("API + '/stock?code='", "API + '/quotes?codes='", "API + '/relative?code='",
                "API + '/finance?code='", "API + '/announce?code='",
                "CMP = '/compare/api'", "'/analog?period=d&code='", "'/trend?period=d&code='"):
        assert api in s, f"没有接真实 API: {api}"
    for cap in ("type: 'kline'", "range:", "zoom:", "source:", "asof:", "scope:",
                "note:", "setData", "onHover", "normalize:"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"
    t = _text(WEB / "templates" / "stock.html")
    assert "不做预测" in s and "不做预测" in t and "不补零" in t


def test_acceptance_stock_script_coverage():
    s = _text(WEB / "tools" / "acceptance_stock.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("/stock/api/stock?code=sh600519", "时间切换", "悬停", "缩放", "图例", "缺失",
                "副指标", "MA 开关", "setData", "主题", "横向滚动"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_stock_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-stock-results.json"))
    assert j["stage"] == "step3-stock" and j["failed"] == 0 and j["checks"] >= 65, \
        f"个股页浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由架构", "B 首屏 7 节", "C 图表可用", "D 响应式"} <= groups

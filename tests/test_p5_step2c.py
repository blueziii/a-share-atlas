# -*- coding: utf-8 -*-
"""P5 Step 2C 市场首页静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_market.py 与 docs/rebuild/p5-04-Step2C市场首页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step2c_files():
    need = ["templates/market.html", "assets/page-market.js",
            "tools/acceptance_market.py", "shots/market-desktop.png",
            "shots/market-mobile.png", "shots/market-dark.png", "shots/market-1024.png",
            "shots/acceptance-market-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 2C 缺少交付物: {missing}"


def test_main_entry_switched_to_web():
    today = _text(ROOT / "today" / "app.py")
    assert "class _ApiMount" in today, "缺少 /api 前缀还原（旧 app 路由带 /api 前缀）"
    assert 'mounts["/api"] = _ApiMount(app)' in today, "旧数据层未挂到 /api"
    assert 'mounts["/v4"] = web' in today, "kit/lab 旁路应保留"
    assert "DispatcherMiddleware(web, mounts)" in today, "默认 app 不是新前端"
    for old in ('@app.get("/home")', '@app.get("/api/today")',
                '@app.get("/api/market_history")', '@app.get("/api/index_history")',
                '@app.get("/api/index_valuation")', '@app.get("/api/industry_heat")'):
        assert old in today, f"旧路由被破坏: {old}"


def test_web_app_home_and_redirects():
    app = _text(WEB / "app.py")
    assert 'render_template("market.html"' in app, "/ 没有渲染市场首页"
    assert '"/home": "/"' in app, "旧首页未做 301"
    for p in ("/watch",):
        assert f'"{p}": "/"' in app, f"缺少旧 URL 301 映射: {p}"
    # 收尾：/szzs → 新形态页、/compare/about → /data（不再占位到首页）
    assert '"/szzs": "/research/patterns"' in app
    assert '"/compare/about": "/data"' in app
    # Step 3 第 2 页起，/research 由占位目标升级为研究中心估值页（静态路由优先）
    assert '"/research": "/research/valuation"' in app, "旧 /research 未指向估值页"
    assert '"stage": "step' in app, "health 未标注当前阶段（Step 3 起继续沿用 step* 命名）"


def test_market_template_six_sections():
    s = _text(WEB / "templates" / "market.html")
    assert '{% extends "layout.html" %}' in s, "市场首页未复用新 shell"
    for sid in ("sec-index", "sec-temp", "sec-vol", "sec-ind", "sec-etf", "sec-style"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for sid in ("h1line", "lede", "asofMeta", "panelMeta", "heroFacts", "readouts"):
        assert f'id="{sid}"' in s, f"缺少首屏 L1 容器 {sid}"
    for hid in ("m-index", "m-temp", "m-hist", "m-vol", "m-heat", "m-bump", "m-etf", "m-net", "m-style"):
        assert f'id="{hid}"' in s, f"缺少图表容器 {hid}"
    assert "/static/" not in s and "app.css" not in s, "引用了旧静态资源"
    for oldid in ("heroUp", "glanceStrip", "stylePeChart", "todayOverview"):
        assert f'id="{oldid}"' not in s, f"混入了旧生产页 DOM id: {oldid}"


def test_market_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-market.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    assert s.count("CH.mount(") >= 9, "没有全部走 AtlasChart.mount 组件入口"
    for api in ("/api/today", "/api/market_history", "/api/index_history",
                "/api/industry_history", "/api/industry_heat?mode=today",
                "/api/industry_heat?mode=20d", "/api/style_pe", "/api/share_history"):
        assert api in s, f"没有接真实 API: {api}"
    for cap in ("range:", "legend:", "zoom:", "source:", "asof:", "scope:", "note:", "setData"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"


def test_acceptance_market_script_coverage():
    s = _text(WEB / "tools" / "acceptance_market.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("301", "console/page error", "时间切换", "悬停", "缩放", "图例", "缺失", "热力切换", "横向滚动"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_market_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-market-results.json"))
    assert j["stage"] == "step2c" and j["failed"] == 0 and j["checks"] >= 70, \
        f"Step 2C 浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 主入口", "B 首屏 6 节", "C 图表可用", "D 响应式"} <= groups

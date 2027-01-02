# -*- coding: utf-8 -*-
"""P5 Step 2A/2B 前端地基静态回归（不依赖浏览器 / 不联网）。

浏览器交互实测见 web/tools/acceptance.py 与 docs/rebuild/p5-03-Step2A-2B验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_web_skeleton_files():
    need = [
        "app.py", "assets/atlas.css", "assets/atlas-charts.js", "assets/ui.js",
        "assets/app.js", "assets/page-kit.js", "assets/page-lab.js",
        "templates/layout.html", "templates/kit.html", "templates/lab.html",
        "tools/acceptance.py",
    ]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"web/ 缺少文件: {missing}"


def test_design_system_is_self_contained():
    css = _text(WEB / "assets" / "atlas.css")
    assert ":root" in css and '[data-theme="dark"]' in css
    for token in ("--accent", "--up", "--down", "--mark-1", "--radius", "--font", "--num"):
        assert token in css, f"设计 token 缺失: {token}"
    for comp in (".ui-grid", ".ui-card", ".ui-table", ".atlas-chart", ".chart-bar",
                 ".chart-legend", ".chart-brush", ".chart-foot", ".seg", ".lg"):
        assert comp in css, f"组件层样式缺失: {comp}"


def test_chart_component_api_frozen():
    js = _text(WEB / "assets" / "atlas-charts.js")
    for api in ("line:", "bars:", "spark:", "treemap:", "bump:", "kline:",
                "mount:", "refreshAll:", "registry:", "colors:", "palette:"):
        assert api in js, f"图表 API 缺失: {api}"
    for cap in ("applyNormalize", "countMissing", "initZoom", "buildRangeUI",
                "buildLegendUI", "sliceCfg", "defaultTipFrom"):
        assert cap in js, f"组件能力缺失: {cap}"
    assert "window.AtlasChart" in js or "global.AtlasChart" in js


def test_ui_component_layer():
    ui = _text(WEB / "assets" / "ui.js")
    for k in ("function seg(", "function tabs(", "function table(", "function kpis(",
              "function toast(", "function initGloss("):
        assert k in ui, f"ui.js 缺少: {k}"
    app = _text(WEB / "assets" / "app.js")
    assert "AtlasChart.refreshAll()" in app, "主题切换必须走组件重绘，不能 location.reload"


def test_pages_only_write_spec():
    for f in ("page-kit.js", "page-lab.js"):
        s = _text(WEB / "assets" / f)
        assert "createElementNS" not in s and "viewBox" not in s, f"{f} 自己写了坐标轴/SVG"
        assert "AtlasChart.mount(" in s, f"{f} 没有走统一组件入口"
    for f in ("layout.html", "kit.html", "lab.html"):
        s = _text(WEB / "templates" / f)
        assert "/static/" not in s and "app.css" not in s, f"{f} 引用了旧静态资源"
        assert "{{ asset(" in s or "{{ url(" in s or f == "kit.html" or f == "lab.html"


def test_web_app_routes_and_mount():
    app = _text(WEB / "app.py")
    for r in ('"/kit"', '"/lab"', '"/health"', '"/a/<path:name>"'):
        assert r in app, f"web/app.py 缺少路由 {r}"
    assert "DispatcherMiddleware" not in app, "web/app.py 应是可独立挂载的 app"
    today = _text(ROOT / "today" / "app.py")
    # Step 2C 起新前端是默认 app，/v4 保留为旁路；旧 app 只承接 /api
    assert 'mounts["/v4"] = web' in today, "新前端未保留 /v4 旁路挂载"
    assert "DispatcherMiddleware(web, mounts)" in today, "新前端未切到主入口"
    # 旧路由 / API 一个都不能少
    for old in ('@app.get("/home")', '@app.get("/api/today")',
                '@app.get("/api/market_history")', '@app.get("/api/index_history")',
                '@app.get("/api/index_valuation")'):
        assert old in today, f"旧路由被破坏: {old}"


def test_acceptance_script_covers_three_criteria():
    s = _text(WEB / "tools" / "acceptance.py")
    for key in ("test_architecture", "test_interactions", "test_extensibility"):
        assert key in s
    for cap in ("data-range", "拖拽框选", "图例", "缺失", "atlas-charts.js"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_results_all_pass():
    f = WEB / "shots" / "acceptance-results.json"
    assert f.is_file(), "缺少浏览器验收结果（先跑 web/tools/acceptance.py）"
    j = json.loads(_text(f))
    assert j["failed"] == 0 and j["checks"] >= 50, f"验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"1 架构独立", "2 图表可用", "3 扩展性"} <= groups

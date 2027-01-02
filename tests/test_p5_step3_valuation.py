# -*- coding: utf-8 -*-
"""P5 Step 3 第 2 页（指数估值研究）静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_valuation.py 与 docs/rebuild/p5-06-Step3估值页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step3_valuation_files():
    need = ["templates/valuation.html", "assets/page-valuation.js",
            "tools/acceptance_valuation.py", "shots/valuation-desktop.png",
            "shots/valuation-mobile.png", "shots/valuation-dark.png",
            "shots/valuation-1024.png", "shots/acceptance-valuation-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 3 估值页缺少交付物: {missing}"


def test_valuation_static_route_beats_catchall():
    app = _text(WEB / "app.py")
    assert '@app.get("/research/valuation")' in app, "估值页未正式注册静态路由"
    assert 'render_template("valuation.html"' in app
    assert '@app.get("/research/")' in app and '@app.get("/research")' in app
    assert '"/research": "/research/valuation"' in app, "旧 /research 未指向估值页"
    assert '"stage": "step3-' in app, "health 未随 Step 3 推进"
    assert '"pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"]' in app
    # 静态规则必须写在 <path:rest> 兜底之前，Flask 才不会把它当 404 / 301
    assert app.index('@app.get("/research/valuation")') < app.index('@app.get("/<path:rest>")')
    layout = _text(WEB / "templates" / "layout.html")
    assert 'href="{{ url(\'/research/valuation\') }}" data-nav="valuation"' in layout, "侧栏研究入口仍是占位"
    assert 'data-soon="研究·估值"' not in layout
    assert 'href="{{ url(\'/research/valuation\') }}" data-nav="valuation"' in layout.split('class="tabbar"')[1], \
        "移动端 tabbar 缺研究入口"


def test_valuation_template_modules():
    s = _text(WEB / "templates" / "valuation.html")
    assert '{% extends "layout.html" %}' in s
    for sid in ("sec-val", "sec-style"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for hid in ("vList", "vMetric", "vWin", "vTitle", "vSub", "vLab", "vChip", "vBig",
                "vSay", "rulerMark", "vCompare", "c-val", "c-price", "c-pctl",
                "vCross", "vCrossLegend", "vCov", "vDefs", "vWarn",
                "v-style", "v-style-pctl", "vStyleBadge", "vHeadPills", "vBadge", "vFoot"):
        assert f'id="{hid}"' in s, f"缺少容器 {hid}"
    assert "/static/" not in s and "app.css" not in s, "引用了旧静态资源"
    for oldid in ("klineChart", "tempChart", "idxChart", "heatMode", "styleChart"):
        assert f'id="{oldid}"' not in s, f"混入了旧生产页 DOM id: {oldid}"
    for word in ("历史不足", "不补零", "不做预测", "不并线", "待核实", "月度（月末）"):
        assert word in s, f"模板缺少口径约束: {word}"


def test_valuation_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-valuation.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    assert s.count("CH.mount(") >= 5, "没有全部走 AtlasChart.mount 组件入口"
    assert "type: 'line'" in s and "type: 'bars'" in s
    assert "/api/index_valuation" in s and "/api/style_pe" in s, "未接真实估值数据层"
    for cap in ("range:", "legend:", "zoom:", "source:", "asof:", "scope:", "note:",
                "setData", "tip:", "hbands:", "hlines:", "yLeft:"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"
    for word in ("不计算、不硬编分位", "不与月度分位混算", "口径隔离", "不混算", "usableRange"):
        assert word in s, f"页面缺少口径/历史不足约束: {word}"
    assert "AtlasChart.mount" in s or "CH.mount(" in s


def test_acceptance_valuation_script_coverage():
    s = _text(WEB / "tools" / "acceptance_valuation.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("/research/valuation", "301", "console/page error", "时间切换", "悬停", "缩放",
                "图例", "缺失", "历史不足", "setData", "主题", "横向滚动", "口径隔离"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_valuation_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-valuation-results.json"))
    assert j["stage"] == "step3-valuation" and j["failed"] == 0 and j["checks"] >= 85, \
        f"估值页浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由架构", "B 首屏数据", "C 图表可用", "D 响应式"} <= groups

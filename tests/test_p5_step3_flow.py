# -*- coding: utf-8 -*-
"""P5 Step 3 第 4 页（资金研究）静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_flow.py 与 docs/rebuild/p5-08-Step3资金页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step3_flow_files():
    need = ["templates/flow.html", "assets/page-flow.js",
            "tools/acceptance_flow.py", "shots/flow-desktop.png",
            "shots/flow-mobile.png", "shots/flow-dark.png",
            "shots/flow-1024.png", "shots/acceptance-flow-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 3 资金页缺少交付物: {missing}"


def test_flow_route_and_research_nav():
    app = _text(WEB / "app.py")
    assert '@app.get("/research/flow")' in app, "资金页未正式注册静态路由"
    assert 'render_template("flow.html"' in app
    assert app.index('@app.get("/research/flow")') < app.index('@app.get("/<path:rest>")')
    assert '"stage": "step3-' in app, "health 未随 Step 3 推进"
    assert '"pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"]' in app
    for tpl in ("valuation.html", "industry.html", "flow.html"):
        s = _text(WEB / "templates" / tpl)
        assert 'class="research-nav"' in s, f"{tpl} 缺研究子页导航"
        assert 'href="{{ url(\'/research/flow\') }}"' in s, f"{tpl} 资金入口仍是占位"
        assert '<span class="soon" title="Step 3 后续页面">资金研究</span>' not in s
    market = _text(WEB / "templates" / "market.html")
    assert 'href="{{ url(\'/research/flow\') }}"' in market, "市场资金节缺「去资金研究」链接"


def test_flow_template_five_sections():
    s = _text(WEB / "templates" / "flow.html")
    assert '{% extends "layout.html" %}' in s
    for sid in ("sec-share", "sec-net", "sec-core", "sec-groups", "sec-watch"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for hid in ("fPeriod", "f-share", "f-net", "f-hist", "f-core", "f-groups",
                "fStreakDays", "fStreakStats", "fStreakSub", "fNetNote", "fNetBadge",
                "fCoreTable", "fCoreCoverage", "fCoreBadge", "fGroupBars", "fGroupSpread",
                "fPool", "fPoolTable", "fPoolTitle", "fPoolSub", "fHeadPills", "fScopeNote",
                "fSource", "fCoreCount", "fHist", "fAsOf", "fPrev"):
        assert f'id="{hid}"' in s, f"缺少容器 {hid}"
    assert "/static/" not in s and "app.css" not in s, "引用了旧静态资源"
    for oldid in ("klineChart", "tempChart", "idxChart", "heatMode", "styleChart"):
        assert f'id="{oldid}"' not in s, f"混入了旧生产页 DOM id: {oldid}"
    for word in ("不是实际资金净流入", "国家队", "17:00", "缺日不补零", "不做预测", "份额变化 × 当日收盘价"):
        assert word in s, f"模板缺少口径约束: {word}"


def test_flow_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-flow.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    assert s.count("CH.mount(") >= 5, "没有全部走 AtlasChart.mount 组件入口"
    assert "type: 'line'" in s and "type: 'bars'" in s
    for api in ("/api/share_history", "/api/today"):
        assert api in s, f"没有接真实 API: {api}"
    for cap in ("range:", "legend:", "zoom:", "source:", "asof:", "scope:", "note:",
                "setData", "tip:", "axis: 'r'", "yRight:"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"
    for word in ("不是实际资金净流入", "不是「国家队」", "不混加", "RANGE_N", "估算"):
        assert word in s, f"页面缺少口径约束: {word}"
    # 禁用词：页面脚本不得把份额变化说成「国家队买入」；模板须明确声明禁用该措辞
    assert "国家队买入" not in s
    assert "不用「国家队买入」" in _text(WEB / "templates" / "flow.html")


def test_acceptance_flow_script_coverage():
    s = _text(WEB / "tools" / "acceptance_flow.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("/research/flow", "去资金研究", "console/page error", "频率切换", "时间切换",
                "悬停", "缩放", "图例", "缺失一致性", "历史不足", "setData", "主题", "横向滚动"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_flow_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-flow-results.json"))
    assert j["stage"] == "step3-flow" and j["failed"] == 0 and j["checks"] >= 80, \
        f"资金页浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由架构", "B 首屏数据", "C 图表可用", "D 响应式"} <= groups

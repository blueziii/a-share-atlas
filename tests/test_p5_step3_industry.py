# -*- coding: utf-8 -*-
"""P5 Step 3 第 3 页（行业研究）静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_industry.py 与 docs/rebuild/p5-07-Step3行业页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step3_industry_files():
    need = ["templates/industry.html", "assets/page-industry.js",
            "tools/acceptance_industry.py", "shots/industry-desktop.png",
            "shots/industry-mobile.png", "shots/industry-dark.png",
            "shots/industry-1024.png", "shots/acceptance-industry-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 3 行业页缺少交付物: {missing}"


def test_industry_route_and_deep_link():
    app = _text(WEB / "app.py")
    assert '@app.get("/research/industry")' in app, "行业页未正式注册静态路由"
    assert 'render_template("industry.html"' in app
    assert 'sw=request.args.get("sw", "").strip()' in app, "缺少 ?sw= 深链支持"
    assert app.index('@app.get("/research/industry")') < app.index('@app.get("/<path:rest>")')
    assert '"stage": "step3-' in app, "health 未随 Step 3 推进"
    assert '"pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"]' in app
    layout = _text(WEB / "templates" / "layout.html")
    assert 'href="{{ url(\'/research/valuation\') }}" data-nav="valuation"' in layout


def test_market_heat_click_jumps_to_industry():
    s = _text(WEB / "assets" / "page-market.js")
    assert "'/research/industry?sw=' + encodeURIComponent" in s, "市场热力点击未跳转到行业页"
    assert "行业详情将在研究·行业阶段开放" not in s, "仍保留占位 toast"


def test_industry_template_five_sections():
    s = _text(WEB / "templates" / "industry.html")
    assert '{% extends "layout.html" %}' in s
    for sid in ("sec-heat", "sec-rel", "sec-val", "sec-rot", "sec-stocks"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for hid in ("iMode", "i-heat", "iRank", "iRankSub", "iHeatNote", "iRankWin", "i-rank",
                "i-rel", "iEqTop", "iEqBottom", "iEqSub", "iMetric", "iWin", "iValTitle",
                "iValBig", "iValChip", "iValSay", "iRulerMark", "iValCompare", "i-pe", "i-pb",
                "i-pctl", "iCov", "iValWarn", "iRotHead", "iRotStages", "iRotStat",
                "iRotCaveat", "iRotCannot", "i-rot", "iStocks", "iStocksTitle", "iStocksMeta",
                "iHeadPills", "iSource", "iCount", "iHist", "iAsOf", "iPanelAsOf"):
        assert f'id="{hid}"' in s, f"缺少容器 {hid}"
    assert "/static/" not in s and "app.css" not in s, "引用了旧静态资源"
    for oldid in ("klineChart", "tempChart", "idxChart", "heatMode", "styleChart"):
        assert f'id="{oldid}"' not in s, f"混入了旧生产页 DOM id: {oldid}"
    for word in ("流通市值加权", "个股等权", "不混用", "不并线", "历史不足", "不补零", "不做预测", "不是收盘价"):
        assert word in s, f"模板缺少口径约束: {word}"
    assert 'class="research-nav"' in s and 'href="{{ url(\'/research/valuation\') }}"' in s


def test_industry_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-industry.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    assert s.count("CH.mount(") >= 7, "没有全部走 AtlasChart.mount 组件入口"
    for t in ("type: 'treemap'", "type: 'bump'", "type: 'line'", "type: 'bars'"):
        assert t in s, f"缺少图型 {t}"
    for api in ("/api/industry_history", "/api/industry_heat?mode=today", "/api/industry_heat?mode=20d",
                "/api/industry_heat?mode=60d", "/api/today", "/api/index_history", "/api/sector_stocks?name="):
        assert api in s, f"没有接真实 API: {api}"
    for cap in ("range:", "legend:", "zoom:", "source:", "asof:", "scope:", "note:",
                "setData", "tip:", "hbands:", "normalize:", "onClick:"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"
    for word in ("不计算、不硬编分位", "跌出前 8", "周频采样", "windowStats", "不可混用"):
        assert word in s, f"页面缺少口径/历史不足约束: {word}"


def test_bump_renderer_breaks_on_missing():
    """本轮修复：bump 画线遇到 null 必须断段，不能跨缺口连线。"""
    s = _text(WEB / "assets" / "atlas-charts.js")
    i = s.index("function bumpChart")
    seg = s[i:i + 2600]
    assert "open = false" in seg and "(open ? 'L' : 'M')" in seg, "bump 未按缺失断段"
    assert "if (rk === null) return; d += (d ? 'L' : 'M')" not in s, "旧的跨缺口连线写法仍在"


def test_acceptance_industry_script_coverage():
    s = _text(WEB / "tools" / "acceptance_industry.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("/research/industry", "?sw=", "市场热力点击跳转", "console/page error", "热力切换",
                "排名带", "悬停", "缩放", "图例", "缺失", "历史不足", "setData", "主题", "横向滚动"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_industry_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-industry-results.json"))
    assert j["stage"] == "step3-industry" and j["failed"] == 0 and j["checks"] >= 100, \
        f"行业页浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由架构", "B 首屏数据", "C 图表可用", "D 响应式"} <= groups

# -*- coding: utf-8 -*-
"""P5 Step 3 第 5 页（历史走势研究）静态回归（不依赖浏览器 / 不联网）。

浏览器实测见 web/tools/acceptance_patterns.py 与 docs/rebuild/p5-09-Step3形态页验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_step3_patterns_files():
    need = ["templates/patterns.html", "assets/page-patterns.js",
            "tools/acceptance_patterns.py", "shots/patterns-desktop.png",
            "shots/patterns-mobile.png", "shots/patterns-dark.png",
            "shots/patterns-1024.png", "shots/acceptance-patterns-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"Step 3 形态页缺少交付物: {missing}"


def test_line_renderer_bands_capability():
    """本轮组件库扩展：line 支持 bands（上下界填充、缺失断段、参与左轴范围、随窗口切片）。"""
    s = _text(WEB / "assets" / "atlas-charts.js")
    assert "(cfg.bands || []).forEach" in s, "line renderer 缺 bands 绘制"
    i = s.index("区间带：上下界之间的填充")
    seg = s[i:i + 1200]
    assert "flush()" in seg and "seg.length >= 2" in seg, "bands 未按缺失断段"
    assert "clean(bd.hi || [])" in s and "clean(bd.lo || [])" in s, "bands 未参与左轴范围"
    assert "if (spec.bands) cfg.bands = spec.bands.map" in s, "sliceCfg 未对 bands 切片"
    # 合并图的历史/未来拼接断段不是数据缺失，页面可用 missingNote 解释
    assert "spec.missingNote ||" in s, "syncUI 缺 missingNote 自定义断段说明"
    p = _text(WEB / "assets" / "page-patterns.js")
    assert "missingNote:" in p and "视图拼接分段" in p, "合并图未解释拼接断段"
    assert "bandView" in p and "merge" in p, "缺合并/仅未来视图切换"


def test_patterns_route_and_legacy_preserved():
    app = _text(WEB / "app.py")
    assert '@app.get("/research/patterns")' in app, "形态页未正式注册静态路由"
    assert 'render_template("patterns.html"' in app
    assert app.index('@app.get("/research/patterns")') < app.index('@app.get("/<path:rest>")')
    assert '"stage": "step3-patterns"' in app
    assert '"pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"]' in app
    # 收尾：/compare/api/* 仍由旧 app 提供，其余 /compare/* 301 到新形态页（能力已迁移）
    today = _text(ROOT / "today" / "app.py")
    assert "class _CompareMount" in today, "缺 /compare 分发（api 保留 + 其余 301）"
    assert 'mounts["/compare"] = _CompareMount(compare_legacy, web)' in today
    for tpl in ("valuation.html", "industry.html", "flow.html", "patterns.html"):
        s = _text(WEB / "templates" / tpl)
        assert 'href="{{ url(\'/research/patterns\') }}"' in s, f"{tpl} 历史走势入口仍是占位"


def test_patterns_template_five_sections():
    s = _text(WEB / "templates" / "patterns.html")
    assert '{% extends "layout.html" %}' in s
    for sid in ("sec-pick", "sec-match", "sec-band", "sec-risk", "sec-ctx"):
        assert f'id="{sid}"' in s, f"缺少章节 {sid}"
    for hid in ("pQ", "pSug", "pPeriod", "pH", "pLens", "pPrev", "pNext", "pSelInfo",
                "p-kline", "pMatches", "pScan", "pMatchMeta", "p-band", "pBandStats",
                "pBandBadge", "pBandNote", "p-risk", "pRiskStats", "pRiskBadge",
                "pMtf", "pMtfVerdict", "pIndStats", "pIndSub", "pHeadPills",
                "pUniverse", "pPeriodCn", "pAsOf", "pCur"):
        assert f'id="{hid}"' in s, f"缺少容器 {hid}"
    assert "/static/" not in s and "compare/static" not in s, "引用了旧静态资源"
    for oldid in ("topbar", "picker", "archiveDrawer", "updpanel", "segP", "quickLens"):
        assert f'id="{oldid}"' not in s, f"混入了旧 compare DOM id: {oldid}"
    for word in ("不预测方向", "不给涨跌概率", "回放", "301", "medoid", "研究档案", "导出 CSV", "专业模式"):
        assert word in s, f"模板缺少口径/边界约束: {word}"
    for hid in ("pBack", "p-replay", "pReplayStats", "pReplayNote", "pDrawer", "pArchiveList",
                "pArchiveBadge", "pCsv", "pSave", "pUpdOne", "pUpdAll", "pUpdPanel", "pPro", "pTrack"):
        assert f'id="{hid}"' in s, f"缺少剩余能力容器 {hid}"


def test_patterns_page_only_writes_spec():
    s = _text(WEB / "assets" / "page-patterns.js")
    assert "createElementNS" not in s and "viewBox" not in s and "getBBox" not in s, "页面自己写了坐标轴/SVG"
    assert s.count("CH.mount(") >= 4, "没有全部走 AtlasChart.mount 组件入口"
    for t in ("type: 'kline'", "type: 'spark'", "type: 'bars'", "type: 'line'"):
        assert t in s, f"缺少图型 {t}"
    for api in ("API + '/stocks?period='", "API + '/overview?period='", "API + '/analog?period='",
                "API + '/trend?period='", "API + '/replay?period='", "API + '/track?period='",
                "API + '/update/status'", "API + '/update?code='", "API + '/update_all?market='"):
        assert api in s, f"没有接真实 API: {api}"
    for cap in ("atlas3_patterns", "atlas3-pro", "exportCsv", "saveStudy", "startUpdate", "setPro", "loadReplay"):
        assert cap in s, f"缺少剩余能力: {cap}"
    # 形态页换研究/换周期用 destroy+mount 管理实例（数据结构变化大），选窗复用 zoomTo 不重建
    for cap in ("bands:", "zoom:", "legend:", "source:", "asof:", "scope:", "note:",
                "zoomTo", "tip:", "destroy()"):
        assert cap in s, f"页面 spec 缺少组件能力: {cap}"
    for word in ("不预测", "框选", "medoid", "var(--violet)"):
        assert word in s, f"页面缺少口径/交互约束: {word}"


def test_acceptance_patterns_script_coverage():
    s = _text(WEB / "tools" / "acceptance_patterns.py")
    for fn in ("test_entry_routing", "test_first_screen", "test_interactions", "test_responsive"):
        assert fn in s, f"验收脚本缺少 {fn}"
    for cap in ("/research/patterns", "301", "console/page error", "快捷 L", "前移", "框选=选窗",
                "周期切换", "H 切换", "悬停", "缩放", "图例", "缺失一致性", "主题", "横向滚动"):
        assert cap in s, f"验收脚本缺少覆盖: {cap}"


def test_acceptance_patterns_results_all_pass():
    j = json.loads(_text(WEB / "shots" / "acceptance-patterns-results.json"))
    assert j["stage"] == "step3-patterns" and j["failed"] == 0 and j["checks"] >= 70, \
        f"形态页浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由架构", "B 首屏数据", "C 图表可用", "D 响应式"} <= groups

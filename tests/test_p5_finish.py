# -*- coding: utf-8 -*-
"""P5 收尾静态回归：自选 / 数据与说明 / 阶段对比 / 形态剩余能力 / 301 / glossary 注入 / atlas3 迁移。

浏览器实测见 web/tools/acceptance_finish.py 与 docs/rebuild/p5-10-P5收尾验收报告.md。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_finish_files():
    need = ["templates/watch.html", "assets/page-watch.js",
            "templates/data.html", "assets/page-data.js",
            "templates/regimes.html", "assets/page-regimes.js",
            "tools/acceptance_finish.py",
            "shots/watch-desktop.png", "shots/watch-mobile.png",
            "shots/data-desktop.png", "shots/data-mobile.png",
            "shots/regimes-desktop.png", "shots/regimes-mobile.png",
            "shots/patterns-extra.png", "shots/acceptance-finish-results.json"]
    missing = [f for f in need if not (WEB / f).is_file()]
    assert not missing, f"P5 收尾缺少交付物: {missing}"


def test_routes_and_301_mount():
    app = _text(WEB / "app.py")
    for r in ('@app.get("/watch/")', '@app.get("/data/")', '@app.get("/research/regimes")'):
        assert r in app, f"缺路由 {r}"
    assert '"/szzs": "/research/patterns"' in app
    assert '"/compare/about": "/data"' in app
    today = _text(ROOT / "today" / "app.py")
    assert "class _CompareMount" in today
    assert 'mounts["/compare"] = _CompareMount(compare_legacy, web)' in today
    assert 'if p.startswith("/api/"):' in today, "/compare/api/* 未交回旧 app"


def test_glossary_injection():
    app = _text(WEB / "app.py")
    assert "import glossary" in app and "GLOSSARY_JSON" in app
    assert "glossary_json=GLOSSARY_JSON" in app
    layout = _text(WEB / "templates" / "layout.html")
    # 安全口径（2027-01-02 审计修复）：|tojson 而非 |safe，防 </script> 逃逸
    assert "window.ATLAS_GLOSS = {{ glossary_json|tojson }}" in layout
    ui = _text(WEB / "assets" / "ui.js")
    assert "resolveGloss" in ui and "global.ATLAS_GLOSS" in ui
    import sys
    sys.path.insert(0, str(ROOT))
    import glossary
    assert len(glossary.all_dict()) >= 30, "glossary 词条不足"


def test_watch_migration_and_storage():
    s = _text(WEB / "assets" / "page-watch.js")
    for k in ("atlas3_watch", "atlas3_records", "atlas3_ann_read", "atlas3_quotes"):
        assert k in s, f"缺新键 {k}"
    for old in ("atlas_watch_v2", "atlas_records_v2", "atlas_stock_watch_v1", "atlas_stock_notes_v1", "atlas_ann_read_v1"):
        assert old in s, f"缺旧键迁移源 {old}"
    assert "function migrate()" in s and "旧键不删" in _text(WEB / "templates" / "watch.html")
    # 迁移不删除旧键：page-watch 不得 removeItem 旧键
    assert "removeItem(OLD" not in s and "removeItem('atlas_stock_watch_v1')" not in s
    for cap in ("MAX_GROUPS = 12", "MAX_STOCKS = 80", "watch-backup", "version: 2", "ssim_saved_v1"):
        assert cap in s, f"缺自选能力: {cap}"
    appjs = _text(WEB / "assets" / "app.js")
    assert "atlas-theme" in appjs and "atlas3-theme" in appjs, "主题旧键未迁移"


def test_data_and_regimes_content():
    d = _text(WEB / "assets" / "page-data.js")
    for sec in ("dSources", "dQuality", "dCaliber", "dGloss", "dValid", "dGaps", "dChange"):
        assert sec in d, f"数据页缺 {sec}"
    assert "source-" in d and "288" in d and "待核实" in d
    r = _text(WEB / "assets" / "page-regimes.js")
    assert "不给涨跌概率" in _text(WEB / "templates" / "regimes.html")
    assert "bState" in r and "vGrade" in r and "nowIdx" in r
    assert "概率" in _text(WEB / "templates" / "regimes.html")


def test_acceptance_finish_coverage_and_results():
    s = _text(WEB / "tools" / "acceptance_finish.py")
    for fn in ("test_routing", "test_watch", "test_data", "test_regimes", "test_patterns_extra"):
        assert fn in s, f"收尾验收缺 {fn}"
    for cap in ("301", "迁移", "旧键保留不删", "备份", "导入", "glossary", "专业模式", "CSV", "回放", "横向滚动"):
        assert cap in s, f"收尾验收缺覆盖 {cap}"
    j = json.loads(_text(WEB / "shots" / "acceptance-finish-results.json"))
    assert j["stage"] == "p5-finish" and j["failed"] == 0 and j["checks"] >= 70, \
        f"收尾浏览器验收未全通过: {j['passed']}/{j['checks']}"
    groups = {r["group"] for r in j["results"]}
    assert {"A 路由301", "B 自选", "C 数据说明", "D 阶段对比", "E 形态剩余"} <= groups

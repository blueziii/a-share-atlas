# -*- coding: utf-8 -*-
"""P7 · 市场风格估值（申万四条风格指数 PE 历史）—— 不联网的回归测试。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "today") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "today"))

import style_pe as S  # noqa: E402


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _mkstore(tmp, rows_by_code):
    """写一个临时 store（日期从 2024-01-02 起逐日；四条线用同一批日期）。"""
    dates = []
    d = __import__("datetime").date(2024, 1, 2)
    while len(dates) < 60:
        if d.weekday() < 5:
            dates.append(d.isoformat())
        d = __import__("datetime").date.fromordinal(d.toordinal() + 1)
    indices = {}
    for code, nm, short, desc in S.INDICES:
        rows = []
        for i, dd in enumerate(dates):
            v = rows_by_code.get(code, lambda i: 10 + i * 0.1)(i)
            rows.append([dd, v])
        indices[code] = {"code": code, "name": nm, "short": short, "desc": desc, "rows": rows}
    st = {"v": 1, "updated": S._now(), "source": dict(S.SOURCE), "indices": indices}
    old = S.PATH
    S.PATH = os.path.join(tmp, "style_pe.json")
    with open(S.PATH, "w", encoding="utf-8") as fh:
        json.dump(st, fh, ensure_ascii=False)
    return st, old


def test_four_codes_and_names():
    codes = [x[0] for x in S.INDICES]
    assert codes == ["801811", "801812", "801813", "801863"]
    assert [x[1] for x in S.INDICES] == ["大盘指数", "中盘指数", "小盘指数", "新股指数"]
    assert [x[2] for x in S.INDICES] == ["大盘", "中盘", "小盘", "新股"]
    # 四条线同一个字段
    assert S.SOURCE["field"] == "pe" and S.SOURCE["index_type"] == "风格指数"
    src = _read("today/style_pe.py")
    assert "index_analysis_report" in src and "swindexcode" in src


def test_clean_pe_no_zero_fill():
    assert S.clean_pe(14.34) == 14.34
    assert S.clean_pe("22.6") == 22.6
    assert S.clean_pe(0) is None and S.clean_pe(-3.2) is None       # 亏损 / 0 → 缺失，不是 0
    assert S.clean_pe(None) is None and S.clean_pe("") is None and S.clean_pe("abc") is None


def test_merge_is_incremental_and_detects_revision():
    rows = [["2026-12-29", 14.0], ["2026-12-30", 14.2], ["2026-12-31", 14.34]]
    # 重抓最近 3 天：一天修订（14.2→14.5）+ 一天新增
    ch = S._merge(rows, [["2026-12-30", 14.5], ["2026-12-31", 14.34], ["2027-01-05", 14.6]])
    assert ch == 2                                             # 1 个修订 + 1 个新增
    assert [r[0] for r in rows] == ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-05"]
    assert dict((r[0], r[1]) for r in rows)["2026-12-30"] == 14.5
    # 相同数据再合并 → 0 变化
    assert S._merge(rows, [["2026-12-31", 14.34], ["2027-01-05", 14.6]]) == 0


def test_pctl_definition():
    vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert S.pctl(vals, 3) == 20.0          # 低于 3 的有 2 个 → 2/10
    assert S.pctl(vals, 11) == 100.0 and S.pctl(vals, 0) == 0.0
    assert S.pctl([1, 2], 1) is None        # 样本 <5 → 不给分位
    assert S.pctl(vals, None) is None


def test_payload_alignment_missing_and_stats():
    tmp = tempfile.mkdtemp(prefix="atlas_sp_")
    old = S.PATH
    try:
        # 新股线：第 10–19 天缺失（None）→ 这条线有缺口，其它三条不受影响
        mk = {S.INDICES[3][0]: (lambda i: (None if 10 <= i < 20 else 50 + i))}
        _mkstore(tmp, mk)
        p = S.payload()
        assert p["ok"] and len(p["dates"]) == 60
        assert p["dates"] == sorted(p["dates"]) and len(set(p["dates"])) == 60
        assert len(p["series"]["801811"]) == 60 and all(v is not None for v in p["series"]["801811"])
        gap = p["series"]["801863"]
        assert gap[10] is None and gap[19] is None and gap[20] == 70 and gap[0] == 50   # 缺口保留 None
        assert len(p["series"]["801812"]) == 60 and p["series"]["801812"][10] is not None  # 其它线不受影响
        # 最新 PE = 该线最后一个非空值（不是“今天”）
        m3 = [m for m in p["indices"] if m["code"] == "801863"][0]
        assert m3["last_date"] == p["dates"][-1] and m3["last_pe"] == 50 + 59
        # 分位：每条线用自己窗口内的值
        st = p["stats"]["all"]["801811"]
        v = p["series"]["801811"]
        assert st["latest"] == v[-1] and st["high"] == max(v) and st["low"] == min(v) and st["n"] == 60
        exp = round(sum(1 for x in v if x < v[-1]) / 60 * 100, 1)
        assert st["pctl"] == exp
        # 窗口：1y < 3y < 5y < all 的样本数单调不减；1y 最多 365 天
        ns = {k: p["stats"][k]["801811"]["n"] for k in ("1y", "3y", "5y", "all")}
        assert ns["1y"] <= 60 and ns["all"] == 60
        # 不泄漏未来：最后日期就是数据里的最后一天，不存在 > 最新日期的记录
        assert max(p["dates"]) == p["latest_date"] and "2024" in p["dates"][0]
        assert "不是买卖信号" in p["note"] and "分位" in p["note"]
    finally:
        S.PATH = old


def test_api_style_pe_with_temp_store():
    tmp = tempfile.mkdtemp(prefix="atlas_sp_")
    old = S.PATH
    try:
        _mkstore(tmp, {})
        spec = importlib.util.spec_from_file_location("atlas_today_app_p7test", os.path.join(ROOT, "today", "app.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        c = mod.app.test_client()
        j = c.get("/api/style_pe").get_json()      # updated=now → refresh() 走缓存，不联网
        assert j["ok"] and len(j["dates"]) == 60 and set(j["series"]) == set(S.CODES)
        for k in ("801811", "801812", "801813", "801863"):
            assert len(j["series"][k]) == len(j["dates"])
        assert set(j["stats"]) == {"1y", "3y", "5y", "all"}
    finally:
        S.PATH = old


def test_page_and_js_structure():
    h = _read("today/static/index.html")
    for k in ('id="stylePePanel"', 'id="stylePeCards"', 'id="stylePeRange"', 'id="stylePeLegend"',
              'id="stylePeChart"', 'id="stylePeRead"', 'data-v="1y"', 'data-v="3y"', 'data-v="5y"', 'data-v="all"',
              "市场风格估值", "不代表未来涨跌", "不是买卖信号"):
        assert k in h, k
    js = _read("today/static/app.js")
    for k in ("/api/style_pe", "renderStylePe", "spSlice", "SP_COLOR", "pointermove", "spCross",
              "对数刻度", "对数"):
        assert k in js, k
    # 四条线颜色不同 + 用 token（深浅主题自动切换）
    for c in ("'801811'", "'801812'", "'801813'", "'801863'"):
        assert c in js, c
    assert "var(--accent)" in js and "var(--seal)" in js and "var(--gold)" in js and "var(--violet)" in js
    css = _read("today/static/app.css")
    for k in (".sp-cards", ".sp-card", ".sp-legend", ".sp-lg", ".sp-chart", ".sp-notes", ".sp-dot"):
        assert k in css, k


def test_docs_exist():
    d = _read("docs/p7-style-valuation.md")
    for k in ("801811", "801863", "PE", "分位", "数据源", "限制"):
        assert k in d, k

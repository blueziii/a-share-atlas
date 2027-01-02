# -*- coding: utf-8 -*-
"""P5 Step 1 · 新数据层测试（纯本地、不联网）。

P5 审查修正（2026-01-02）：
  · 缓存依赖的测试用 `unittest.SkipTest` 明确 skip（本地缓存不存在时）；
    纯函数测试（代码集合一致性 / dedupe / insight 文案）始终执行；
  · KDJ 序列末值 == stats.kdj（同一精度 1 位小数）对多个股票逐只核对；
  · /stock/api/relative 覆盖：正常 A 股、沪深300 缺失、行业缺失、找不到共同起点、months 边界。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "today")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import market_history  # noqa: E402
import index_history  # noqa: E402
import sw_industry  # noqa: E402
import index_valuation  # noqa: E402
import style_pe  # noqa: E402
import insight  # noqa: E402

D = os.path.join(ROOT, "today", "data")
PANEL_D = os.path.join(ROOT, "data", "panels", "panel_d.npz")


def _exists(name):
    return os.path.exists(os.path.join(D, name))


def _require_files(*names):
    missing = [n for n in names if not _exists(n)]
    if missing:
        raise unittest.SkipTest("缓存不存在：" + ", ".join(missing))


def _require_panel():
    if not os.path.exists(PANEL_D):
        raise unittest.SkipTest("日线面板不存在：" + PANEL_D)


# --------------------------------------------------------------------------- #
# 1. 股票代码集合一致性（P5 审查加强）
# --------------------------------------------------------------------------- #
def test_stock_code_consistency_pure():
    rows = [{"code": "600000"}, {"code": "000001"}, {"code": "920001"}]
    r = market_history.stock_code_consistency(rows, ["sh600000", "sz000001", "sz300999"])
    assert r["snapshot_n"] == 3 and r["panel_n"] == 3 and r["matched"] == 2
    assert r["only_snapshot"] == 1 and r["only_panel"] == 1
    assert r["duplicate_count"] == 0 and r["invalid_count"] == 0
    assert r["complete"] is False
    # 正常情况：panel ⊆ snapshot、无重复 → complete
    r2 = market_history.stock_code_consistency(
        [{"code": "600000"}, {"code": "000001"}, {"code": "920001"}],
        ["sh600000", "sz000001"])
    assert r2["complete"] is True and r2["only_panel"] == 0 and r2["matched"] == 2


def test_stock_code_consistency_duplicates_formats_and_invalid():
    rows = [
        {"code": "600000"},
        {"code": "sh600000"},          # 同码不同写法 → 重复
        {"code": "600000.SH"},         # 同码带后缀 → 重复
        {"code": " 000001 "},          # 空白 → 归一
        {"code": "SZ000002"},          # 大写前缀
        {"code": "920001"},            # 只在快照（北交所）
        {"code": "bad"},               # 无法解析
    ]
    r = market_history.stock_code_consistency(rows, ["sh600000", "sz000001", "sz000002"])
    assert r["snapshot_rows"] == 7
    assert r["invalid_count"] == 1
    assert r["snapshot_n"] == 4            # 600000 / 000001 / 000002 / 920001
    assert r["matched"] == 3
    assert r["only_snapshot"] == 1 and r["only_panel"] == 0
    assert r["duplicate_count"] == 2      # 600000 多出 2 行
    assert r["duplicate_codes"] == ["600000"]
    assert r["complete"] is False         # 有重复 / invalid → 不能 complete


def test_dedupe_snapshot_rows():
    rows = [{"code": "600000", "name": "A", "pct": 1.0, "price": 10.0},
            {"code": "sh600000", "name": "A", "pct": 1.0, "price": 10.0},
            {"code": "000001", "name": "B", "pct": -2.0, "price": 5.0}]
    uniq, dcount, dcodes, invalid = market_history.dedupe_snapshot_rows(rows)
    assert len(uniq) == 2 and dcount == 1 and dcodes == ["600000"] and invalid == 0
    b = market_history.market_mod.compute_breadth(uniq)
    assert b["n"] == 2 and b["up"] == 1 and b["down"] == 1


def test_today_snapshot_ignores_duplicate_codes():
    """_today_snapshot 的统计必须用去重后的行（重复代码不能多算上涨家数/中位数/涨跌停）。"""
    old_data = market_history.DATA
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "today_cache.json").write_text(json.dumps({"asof": "2026-12-31"}), encoding="utf-8")
        rows = [
            {"code": "600000", "name": "A", "pct": 2.0, "price": 10.0},
            {"code": "sh600000", "name": "A", "pct": 2.0, "price": 10.0},   # 重复
            {"code": "000001", "name": "B", "pct": -1.0, "price": 5.0},
        ]
        (d / "stocks_cache.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
        market_history.DATA = d
        try:
            fake_p = types.SimpleNamespace(codes=["sh600000", "sz000001"])
            snap = market_history._today_snapshot(fake_p)
        finally:
            market_history.DATA = old_data
    assert snap is not None
    assert snap["panel"]["n"] == 2                       # 去重前是 3
    assert snap["panel"]["up"] == 1 and snap["panel"]["down"] == 1
    assert snap["panel"]["up_ratio"] == 50.0             # 去重前会算成 2/3=66.67
    assert snap["all"]["n"] == 2
    assert snap["match"]["duplicate_count"] == 1 and snap["match"]["complete"] is False


def test_market_history_payload():
    _require_panel()
    p = market_history.payload()
    assert p.get("ok") is True
    d = p["dates"]
    assert d == sorted(d) and len(set(d)) == len(d)
    keys = ("dates", "up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl",
            "limit_up", "limit_down")
    assert all(len(p[k]) == len(d) for k in keys)
    assert d[-1] == p["asof"]
    if p["asof"] > p["panel"]["last"]:
        assert d[-2] == p["panel"]["last"]
        assert p["up_ratio"][-2] is not None
        for k in keys[1:]:
            assert p[k][-1] is None           # 今日快照不并入历史 / MA20
    t = p.get("today") or {}
    if t.get("panel"):
        assert t["panel"]["n"] == p["panel"]["n"] == t["match"]["panel_n"]
        assert t["panel"]["up"] + t["panel"]["down"] + t["panel"]["flat"] == t["panel"]["n"]
        assert t["all"]["n"] >= t["panel"]["n"]
    if t.get("match"):
        assert t["match"]["complete"] is True and t["match"]["only_panel"] == 0
        assert "duplicate_count" in t["match"] and "duplicate_codes" in t["match"]
        assert t["match"]["duplicate_count"] == 0
    assert p["thresholds"]["up_ratio_high"] == 65 and p["thresholds"]["up_ratio_low"] == 35
    assert "描述性" in p["thresholds"]["note"]


def test_market_history_matches_today_regime():
    _require_panel()
    _require_files("today_cache.json")
    p = market_history.payload()
    assert p.get("ok") is True
    tc = json.load(open(os.path.join(D, "today_cache.json"), encoding="utf-8"))
    ve = tc.get("vol_env") or {}
    if ve.get("vol20_pct") is not None:
        # 面板可能滞后一天或与快照同日：按日期对齐取索引，而非固定 [-2]
        asof = tc.get("asof") or (tc.get("regime") or {}).get("panel_date")
        idx = len(p["dates"]) - 1
        if asof and asof in p["dates"]:
            idx = p["dates"].index(asof)
        elif p["dates"][-1] != asof:
            idx = len(p["dates"]) - 2
        assert p["vol20"][idx] == ve["vol20_pct"], f"vol20 对齐失败 idx={idx}"
        assert p["vol20_pctl"][idx] == ve["vol20_percentile"]


# --------------------------------------------------------------------------- #
# 2. insight：去掉「权重拖累」推断
# --------------------------------------------------------------------------- #
def _insight_payload():
    return {
        "asof": "2026-12-30",
        "breadth": {"n": 5000, "up": 4000, "down": 900, "flat": 100, "limit_up": 88,
                    "limit_down": 5, "median_pct": 1.2, "amount_yi": 9000},
        "indexes": [{"code": "sh000001", "name": "上证指数", "price": 3600.0, "pct": 0.4}],
        "sectors": [{"name": "银行", "pct": 1.0}, {"name": "电子", "pct": -2.0}],
        "regime": {"ok": True,
                   "volatility": {"vol20_pct": 27.4, "vol20_percentile": 78, "state": "中性偏高",
                                  "vol_trend": "收敛"},
                   "etf": {"available": True, "today_money_yi": 4.2, "last5_money_yi": 360.3,
                           "streak_days": 9, "streak_dir": "净申购", "date": "2026-12-29",
                           "state": "持续净申购"}},
        "data_quality": {"overall": "normal", "overall_label": "正常"},
    }


def test_insight_no_weight_inference():
    r = insight.build(_insight_payload())
    assert r["ok"] is True
    texts = r["summary"] + " " + " ".join(x["text"] for x in r["inferences"])
    assert "强于权重" not in texts and "权重拖住" not in texts
    assert "不能直接推断" in texts and "口径不同" in texts
    item = [x for x in r["inferences"] if x["title"] == "指数与个股"][0]
    assert "中位数" in item["text"] and "不能直接推断" in item["text"]
    assert "两个口径并列" in item["basis"]


# --------------------------------------------------------------------------- #
# 3. 指数日线 / 行业 / 估值 / 风格 PB
# --------------------------------------------------------------------------- #
def test_index_history_structure():
    _require_files("index_history.json")
    p = index_history.payload()
    assert p.get("ok") is True
    assert len(p["indices"]) == 9
    for it in p["indices"]:
        assert len(it["dates"]) == len(it["close"]) == it["n"]
        assert it["dates"] == sorted(set(it["dates"]))                 # 升序 + 唯一
        assert it["dates"][0] <= it["dates"][-1]
        assert all(v is None or v > 0 for v in it["close"])           # 缺失不补 0
    q = p.get("quality") or {}
    assert q.get("dates_unique") and q.get("dates_ascending") and q.get("lengths_ok")
    assert q.get("missing_close", -1) >= 0


def test_sw_industry_structure():
    _require_files("sw_industry.json")
    p = sw_industry.payload()
    assert p.get("ok") is True
    d = p["dates"]
    assert len(d) >= 400 and len(p["indices"]) == 31 and len(p["snapshot"]) == 31
    assert d == sorted(set(d)) and len(set(d)) == len(d)               # 升序 + 唯一
    assert all(len(p["close"][c]) == len(d) == len(p["pe"][c]) == len(p["pb"][c])
               for c in p["close"])
    # 缺失值保留 None，不补 0；pe/pb 不允许 0/负
    assert all(v is None or v > 0 for c in p["pe"] for v in p["pe"][c])
    assert all(v is None or v > 0 for c in p["pb"] for v in p["pb"][c])
    q = p.get("quality") or {}
    assert q.get("dates_unique") and q.get("dates_ascending") and q.get("lengths_ok")
    assert set((q.get("missing_values") or {})) == {"close", "pe", "pb"}
    assert sw_industry._clean_pos(0) is None and sw_industry._clean_pos(-1.2) is None
    h = sw_industry.heat_payload("today")
    assert h["ok"] and len(h["rows"]) == 31 and h["mode"] == "today"
    h20 = sw_industry.heat_payload("20d")
    assert h20["ok"] and len(h20["rows"]) == 31
    assert any(r["pct"] is not None for r in h20["rows"])


def test_index_valuation_structure():
    _require_files("index_valuation.json")
    p = index_valuation.payload()
    assert p.get("ok") is True
    assert len(p["indices"]) == 7
    byname = {d["name"]: d for d in p["indices"]}
    for d in p["indices"]:
        assert len(d["dates"]) == len(d["pe"]) == len(d["pb"]) == len(d["close"]) == d["coverage"]["n"]
        assert d["dates"] == sorted(set(d["dates"]))                  # 升序 + 唯一
        assert set(d["stats"]) == {"pe", "pe_eq", "pe_lyr", "pb", "pb_eq"}
    if "中证2000" in byname:
        assert byname["中证2000"]["stats"]["pe"]["10y"]["available"] is False
        assert byname["中证2000"]["stats"]["pe"]["5y"]["available"] is False
    if "科创50" in byname:
        assert byname["科创50"]["stats"]["pe"]["10y"]["available"] is False
    if "沪深300" in byname:
        assert byname["沪深300"]["stats"]["pe"]["10y"]["available"] is True


def test_style_pe_has_pb_and_dates_ok():
    _require_files("style_pe.json")
    p = style_pe.payload()
    assert p.get("ok") is True
    assert p["dates"] == sorted(set(p["dates"]))                       # 升序 + 唯一
    assert "series_pb" in p and "stats_pb" in p
    assert set(p["series_pb"]) == set(style_pe.CODES)
    for c in style_pe.CODES:
        assert len(p["series_pb"][c]) == len(p["dates"])
    assert any(v is not None for v in p["series_pb"].get("801811") or [])
    st = p["stats_pb"]["5y"]["801811"]
    assert st is not None and st.get("pctl") is not None


# --------------------------------------------------------------------------- #
# 4. 新 API 路由契约（缓存都在才测；刷新函数临时 no-op，避免联网）
# --------------------------------------------------------------------------- #
def test_new_api_routes_contract():
    _require_files("market_history.json", "index_history.json", "sw_industry.json",
                   "index_valuation.json")
    spec = importlib.util.spec_from_file_location("atlas_today_p5routes",
                                                  os.path.join(ROOT, "today", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.index_history.refresh = lambda force=False: {"ok": True, "cached": True}
    mod.sw_industry.refresh = lambda force=False: {"ok": True, "cached": True}
    mod.index_valuation.refresh = lambda force=False: {"ok": True, "cached": True}
    c = mod.app.test_client()
    want = {
        "/api/market_history": ["dates", "up_ratio", "vol20", "today", "thresholds"],
        "/api/index_history": ["indices", "coverage", "source"],
        "/api/industry_history": ["dates", "indices", "close", "snapshot"],
        "/api/industry_heat?mode=20d": ["rows", "mode"],
        "/api/index_valuation": ["indices", "fields", "ranges"],
        "/api/style_pe": ["series", "stats", "series_pb", "stats_pb"],
    }
    for url, keys in want.items():
        r = c.get(url)
        assert r.status_code == 200, (url, r.status_code)
        j = r.get_json()
        assert j.get("ok") is True, (url, j.get("ok"))
        for k in keys:
            assert k in j, (url, k)


# --------------------------------------------------------------------------- #
# 5. stock/app.py · KDJ 口径统一 + /api/relative 接口
# --------------------------------------------------------------------------- #
_STOCK_MOD = None


def _stock_app():
    global _STOCK_MOD
    if _STOCK_MOD is None:
        spec = importlib.util.spec_from_file_location("atlas_stock_app_p5", os.path.join(ROOT, "stock", "app.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _STOCK_MOD = m
    return _STOCK_MOD


def _last_non_none(arr):
    for i in range(len(arr) - 1, -1, -1):
        if arr[i] is not None:
            return arr[i]
    return None


def test_kdj_series_last_equals_stats():
    """KDJ 序列最后一个有效 K/D/J 必须与 stats.kdj 完全一致（现有精度 1 位小数）。"""
    _require_panel()
    mod = _stock_app()
    p = mod.panel_mod.load("d", "cn")
    # 用固定的 3 只 + 面板里的第一只，避免随机
    codes = ["sh600519", "sz300979", "sz000001"]
    for c in list(p.codes[:2]):
        if c not in codes and c.startswith(("sh", "sz")):
            codes.append(c)
    checked = 0
    for code in codes:
        st = mod._stats(code)
        se = mod._indicator_series(code)
        if not st or not se:
            continue
        a = (st["kdj"]["k"], st["kdj"]["d"], st["kdj"]["j"])
        b = (_last_non_none(se["kdj"]["k"]), _last_non_none(se["kdj"]["d"]),
             _last_non_none(se["kdj"]["j"]))
        assert a == b, (code, a, b)
        checked += 1
    assert checked >= 1, "没有可校验的股票"


def _relative_get(mod, qs):
    c = mod.app.test_client()
    return c.get("/api/relative?" + qs).get_json()


def test_relative_normal_a_share():
    _require_panel()
    _require_files("index_history.json", "sw_industry.json")
    mod = _stock_app()
    j = _relative_get(mod, "code=sh600519&months=12")
    assert j.get("ok") is True
    assert j.get("aligned") is True and j.get("common_start") == j["dates"][0]
    assert j["range"]["months"] == 12
    n = len(j["dates"])
    assert n >= 20
    assert all(len(j[k]) == n for k in ("stock", "market", "hs300", "industry"))
    assert j["dates"] == sorted(set(j["dates"]))                # 升序 + 唯一
    assert all(j[k][0] == 100.0 for k in ("stock", "market", "hs300", "industry"))
    assert j["names"]["hs300"] == "沪深300" and j["names"]["industry"] == "食品饮料"
    assert all(v is None or v > 0 for v in j["stock"])


def test_relative_missing_hs300():
    _require_panel()
    _require_files("sw_industry.json")
    mod = _stock_app()
    old = mod.INDEX_HISTORY_FILE
    with tempfile.TemporaryDirectory() as td:
        mod.INDEX_HISTORY_FILE = Path(td) / "no_such_index_history.json"
        try:
            j = _relative_get(mod, "code=sh600519&months=12")
        finally:
            mod.INDEX_HISTORY_FILE = old
    assert j.get("ok") is True
    assert j.get("hs300") is None
    assert j.get("aligned") is True          # 剩下 stock/market/industry 仍有共同起点
    n = len(j["dates"])
    assert all(len(j[k]) == n for k in ("stock", "market", "industry"))


def test_relative_missing_industry():
    _require_panel()
    _require_files("index_history.json")
    mod = _stock_app()
    old = mod.SW_INDUSTRY_FILE
    with tempfile.TemporaryDirectory() as td:
        mod.SW_INDUSTRY_FILE = Path(td) / "no_such_sw_industry.json"
        try:
            j = _relative_get(mod, "code=sh600519&months=12")
        finally:
            mod.SW_INDUSTRY_FILE = old
    assert j.get("ok") is True
    assert j.get("industry") is None and j.get("names", {}).get("industry") is None
    n = len(j["dates"])
    assert all(len(j[k]) == n for k in ("stock", "market", "hs300"))


def test_relative_no_common_start():
    """沪深300 的日期完全不重叠 → 找不到共同起点：返回不可比较错误态，绝不各自归一化。"""
    _require_panel()
    _require_files("sw_industry.json")
    mod = _stock_app()
    old = mod.INDEX_HISTORY_FILE
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ih_nomatch.json"
        p.write_text(json.dumps({"indices": [{"code": "sh000300",
                                              "dates": ["1900-01-01"], "close": [1.0]}]}),
                     encoding="utf-8")
        mod.INDEX_HISTORY_FILE = p
        try:
            r = mod.app.test_client().get("/api/relative?code=sh600519&months=12")
            j = r.get_json()
        finally:
            mod.INDEX_HISTORY_FILE = old
    assert r.status_code == 200
    assert j.get("ok") is False and j.get("comparable") is False
    assert j.get("aligned") is False and j.get("common_start") is None
    assert j.get("reason") == "no_common_start"
    assert "共同交易日起点" in (j.get("error") or "")
    # 不能返回任何归一化序列 —— 防止「每条曲线各自归一化为 100」的误导性结果
    for k in ("dates", "stock", "market", "hs300", "industry"):
        assert j.get(k) is None, k
    assert not any(isinstance(j.get(k), list) for k in ("stock", "market", "hs300", "industry"))
    cov = j.get("coverage") or {}
    assert cov.get("hs300") is False and cov.get("stock") is True
    assert j["range"]["months"] == 12 and j["code"] == "sh600519"


def test_relative_months_bounds():
    _require_panel()
    _require_files("index_history.json", "sw_industry.json")
    mod = _stock_app()
    cases = [("months=0", 0), ("months=-5", 0), ("months=999", 120),
             ("months=abc", 12), ("", 12), ("months=24", 24)]
    for qs, exp in cases:
        j = _relative_get(mod, "code=sh600519" + (("&" + qs) if qs else ""))
        assert j.get("ok") is True, (qs, j.get("error"))
        assert j["range"]["months"] == exp, (qs, j["range"]["months"])
        assert len(j["dates"]) == len(j["stock"]) and len(j["dates"]) >= 2

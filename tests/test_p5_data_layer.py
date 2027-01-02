# -*- coding: utf-8 -*-
"""P5 Step 1 · 新数据层测试（纯本地、不联网；缺数据缓存时自动跳过结构断言）。"""
from __future__ import annotations

import json
import os
import sys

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


def _exists(name):
    return os.path.exists(os.path.join(D, name))


# --------------------------------------------------------------------------- #
# 1. 股票代码集合一致性（P5 用户意见）
# --------------------------------------------------------------------------- #
def test_stock_code_consistency_pure():
    rows = [{"code": "600000"}, {"code": "000001"}, {"code": "920001"}]
    r = market_history.stock_code_consistency(rows, ["sh600000", "sz000001", "sz300999"])
    assert r["snapshot_n"] == 3 and r["panel_n"] == 3 and r["matched"] == 2
    assert r["only_snapshot"] == 1 and r["only_panel"] == 1
    assert r["complete"] is False
    # 正常情况：panel ⊆ snapshot
    r2 = market_history.stock_code_consistency([{"code": "600000"}, {"code": "000001"}, {"code": "920001"}],
                                                 ["sh600000", "sz000001"])
    assert r2["complete"] is True and r2["only_panel"] == 0 and r2["matched"] == 2


def test_market_history_payload():
    p = market_history.payload()
    if not p.get("ok"):
        return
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
    # 今日两个口径
    t = p.get("today") or {}
    if t.get("panel"):
        assert t["panel"]["n"] == p["panel"]["n"] == p["today"]["match"]["panel_n"]
        assert t["panel"]["up"] + t["panel"]["down"] + t["panel"]["flat"] == t["panel"]["n"]
        assert t["all"]["n"] >= t["panel"]["n"]
    if t.get("match"):
        assert t["match"]["complete"] is True and t["match"]["only_panel"] == 0
    assert p["thresholds"]["up_ratio_high"] == 65 and p["thresholds"]["up_ratio_low"] == 35
    assert "描述性" in p["thresholds"]["note"]


def test_market_history_matches_today_regime():
    """从 panel 复算的 vol20 / 分位要与 today 的 vol_env 末值一致（同口径）。"""
    if not _exists("today_cache.json"):
        return
    p = market_history.payload()
    if not p.get("ok"):
        return
    tc = json.load(open(os.path.join(D, "today_cache.json"), encoding="utf-8"))
    ve = tc.get("vol_env") or {}
    if ve.get("vol20_pct") is not None:
        assert p["vol20"][-2] == ve["vol20_pct"]
        assert p["vol20_pctl"][-2] == ve["vol20_percentile"]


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
    p = index_history.payload()
    if not p.get("ok"):
        return
    assert len(p["indices"]) == 9
    for it in p["indices"]:
        assert len(it["dates"]) == len(it["close"]) == it["n"]
        assert it["dates"][0] <= it["dates"][-1]
        assert all(it["close"][i] is not None for i in range(len(it["close"])))


def test_sw_industry_structure():
    p = sw_industry.payload()
    if not p.get("ok"):
        return
    d = p["dates"]
    assert len(d) >= 400 and len(p["indices"]) == 31 and len(p["snapshot"]) == 31
    assert all(len(p["close"][c]) == len(d) == len(p["pe"][c]) == len(p["pb"][c])
               for c in p["close"])
    h = sw_industry.heat_payload("today")
    assert h["ok"] and len(h["rows"]) == 31 and h["mode"] == "today"
    h20 = sw_industry.heat_payload("20d")
    assert h20["ok"] and len(h20["rows"]) == 31
    assert any(r["pct"] is not None for r in h20["rows"])


def test_index_valuation_structure():
    p = index_valuation.payload()
    if not p.get("ok"):
        return
    assert len(p["indices"]) == 7
    byname = {d["name"]: d for d in p["indices"]}
    for d in p["indices"]:
        assert len(d["dates"]) == len(d["pe"]) == len(d["pb"]) == len(d["close"]) == d["coverage"]["n"]
        assert d["dates"] == sorted(d["dates"])
        assert set(d["stats"]) == {"pe", "pe_eq", "pe_lyr", "pb", "pb_eq"}
    # 历史不足的窗口不能硬算
    if "中证2000" in byname:
        assert byname["中证2000"]["stats"]["pe"]["10y"]["available"] is False
    if "科创50" in byname:
        assert byname["科创50"]["stats"]["pe"]["10y"]["available"] is False
    if "沪深300" in byname:
        assert byname["沪深300"]["stats"]["pe"]["10y"]["available"] is True


def test_style_pe_has_pb():
    p = style_pe.payload()
    if not p.get("ok"):
        return
    assert "series_pb" in p and "stats_pb" in p
    assert set(p["series_pb"]) == set(style_pe.CODES)
    for c in style_pe.CODES:
        assert len(p["series_pb"][c]) == len(p["dates"])
    if any(v is not None for v in p["series_pb"].get("801811") or []):
        assert any(v is not None for v in p["stats_pb"]["5y"]["801811"].values())


# --------------------------------------------------------------------------- #
# 4. 新 API 路由（数据缓存都在才测；刷新函数临时替换为 no-op，避免联网）
# --------------------------------------------------------------------------- #
def test_new_api_routes_contract():
    for f in ("market_history.json", "index_history.json", "sw_industry.json",
              "index_valuation.json"):
        if not _exists(f):
            return
    import importlib.util
    spec = importlib.util.spec_from_file_location("atlas_today_p5routes",
                                                  os.path.join(ROOT, "today", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # 测试里不要走网络刷新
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

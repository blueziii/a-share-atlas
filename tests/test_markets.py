# -*- coding: utf-8 -*-
"""A 股 + 美股统一市场与跨市场检索冒烟。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "compare"))

import app as webapp  # noqa: E402

_client = None


def _c():
    global _client
    if _client is None:
        _client = webapp.app.test_client()
    return _client


def test_combined_stock_list_and_us_overview():
    j = _c().get("/api/stocks?period=w").get_json()
    codes = {s["code"] for s in j["stocks"]}
    assert "sz300979" in codes and "usAAPL" in codes
    assert j["counts"]["cn"] > 4000 and j["counts"]["us"] > 4000

    ov = _c().get("/api/overview?period=w&code=usAAPL").get_json()
    assert ov["market"] == "us" and ov["currency"] == "USD"
    assert ov["T"] == len(ov["dates"]) > 200


def test_cross_market_search_and_combined_health():
    ov = _c().get("/api/overview?period=w&code=usAAPL").get_json()
    i1 = ov["T"] - 40
    i0 = i1 - 51
    a = _c().get(f"/api/analog?period=w&code=usAAPL&i0={i0}&i1={i1}&H=26").get_json()
    markets = {m.get("market") for m in a.get("matches") or []}
    assert "us" in markets and "cn" in markets
    assert a["scan"] and a["risk"]

    h = _c().get("/api/health?market=all").get_json()
    assert h["ok"] and h["N"] > 10000
    assert h["markets"]["cn"]["N"] > 4000 and h["markets"]["us"]["N"] > 4000

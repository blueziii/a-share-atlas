# -*- coding: utf-8 -*-
"""看股页面：单只股票 K 线接口与 A股/美股股票列表冒烟。"""
from __future__ import annotations

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_spec = importlib.util.spec_from_file_location("atlas_stock_app_test", os.path.join(ROOT, "stock", "app.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
_client = _mod.app.test_client()


def test_stock_page_and_universe():
    r = _client.get("/")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "看股" in html and "我的自选" in html and "watchBtn" in html and "stock-side" in html
    j = _client.get("/api/stocks").get_json()
    assert j["ok"] and len(j["stocks"]) > 10000
    assert any(s["code"] == "usAAPL" for s in j["stocks"])
    assert any(s["code"] == "sz300979" for s in j["stocks"])


def test_stock_chart_payload_cn_and_us():
    for code in ("sz300979", "usAAPL"):
        j = _client.get(f"/api/stock?code={code}&period=w").get_json()
        assert j.get("ok") is True, j.get("error")
        assert j["name"] and len(j["dates"]) == len(j["c"]) == j["T"]
        assert j["first"] <= j["last"] and j["last_date"] == j["dates"][j["last"]]
        st = j.get("stats") or {}
        for k in ("price", "ret20", "vol20_pct", "mdd1y_pct", "high52", "low52",
                  "rel20", "rel60", "ret120", "vol60_pct", "mdd1y_peak", "mdd1y_trough",
                  "ma5", "ma10", "ma20", "ma60", "rsi14", "macd", "kdj", "vol_ratio"):
            assert k in st, k
        assert st["ma20"] is not None and st["rsi14"] is not None
        assert st["macd"]["dif"] is not None and st["kdj"]["k"] is not None


def test_stock_watch_quotes():
    j = _client.get("/api/quotes?codes=usAAPL,sz300979,not_a_code").get_json()
    assert j.get("ok") is True and j["n"] == 2
    by = {q["code"]: q for q in j["quotes"]}
    for code in ("usAAPL", "sz300979"):
        q = by[code]
        assert q["name"] and q["price"] > 0 and q["prev"] > 0
        assert q["chg_pct"] is not None and q["ret20"] is not None and q["date"]

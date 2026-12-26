# -*- coding: utf-8 -*-
"""HTTP 层冒烟：Flask test_client 打各个接口（不需要起服务）。"""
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


def test_index():
    r = _c().get("/")
    assert r.status_code == 200
    txt = r.get_data(as_text=True)
    assert "/app.js?v=" in txt and "__BUILD__" not in txt


def test_about():
    r = _c().get("/about")
    assert r.status_code == 200
    txt = r.get_data(as_text=True)
    assert "方法与验证" in txt and "<table>" in txt and "波动（幅度）有预测力" in txt


def test_stocks_and_overview():
    j = _c().get("/api/stocks?period=w").get_json()
    assert len(j["stocks"]) > 4000
    j = _c().get("/api/overview?period=w&code=sz300979").get_json()
    assert j["T"] == len(j["dates"]) == len(j["c"])
    assert j["defaultH"] == 26 and 26 in j["horizons"]


def test_analog_payload():
    j = _c().get("/api/analog?period=w&code=sz300979&i0=356&i1=407&H=26").get_json()
    for k in ("matches", "risk", "mtf", "industry", "scan", "n_cand", "n_kept"):
        assert k in j, k
    assert j["matches"] and j["scan"] and j["industry"]["available"]


def test_trend_payload():
    j = _c().get("/api/trend?period=w&code=sz300979&i1=407&L=52&H=26").get_json()
    b, p = j["band"], j["path"]
    assert len(b["points"]) == 26 and b["points"][-1]["mid"] == b["price"]
    assert p["available"] and len(p["main"]) == 26 and len(p["alts"]) == 3


def test_replay_and_track():
    j = _c().get("/api/replay?period=w&code=sz300979&i1=407&back=26&H=26&L=52").get_json()
    assert j["available"] and len(j["pred"]) == 26 and len(j["actual"]) == 26
    j = _c().get("/api/track?period=w&H=26").get_json()
    assert j.get("available") and j["n"] >= 1
    j2 = _c().get("/api/track?period=w&H=26&details=1").get_json()
    assert len(j2.get("rows") or []) == j["n"] and "dir_hit" in j2["rows"][0]


def test_health():
    j = _c().get("/api/health").get_json()
    assert j["ok"] and j["N"] > 4000 and j["last"] >= "2026-12-01"
    assert j["band_z"] >= 13 and j["track"] and j["industry"]


def test_errors():
    c = _c()
    assert c.get("/api/overview?period=w&code=zz000000").status_code == 404
    assert c.get("/api/analog?period=qq&code=sz300979").status_code == 400
    assert c.get("/api/analog?period=w&code=sz300979&i0=0&i1=2").status_code == 400
    assert c.get("/api/replay?period=w&code=sz300979&i1=407&back=0&H=26&L=52").status_code == 400

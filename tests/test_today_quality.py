# -*- coding: utf-8 -*-
"""P0 数据可靠性：状态词表、partial 不落正常缓存、缺页与缺交易所检测。"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = os.path.join(ROOT, "today")
if TODAY not in sys.path:
    sys.path.insert(0, TODAY)

import etf_flow  # noqa: E402
import market  # noqa: E402
import quality  # noqa: E402


def test_quality_worst_status():
    assert quality.worst(["normal", "delayed"]) == "delayed"
    assert quality.worst(["delayed", "partial", "normal"]) == "partial"
    assert quality.worst(["partial", "failed"]) == "failed"


def test_stock_partial_does_not_write_cache():
    old = (market.DATA, market._get, market._list_page)
    tmp = Path(tempfile.mkdtemp(prefix="atlas_stock_partial_"))
    try:
        market.DATA = tmp

        class R:
            text = '"200"'

        market._get = lambda *a, **k: R()

        def page(n):
            if n == 2:
                return {"page": n, "ok": False, "rows": [], "raw": 0, "dropped": 0,
                        "error": "timeout"}
            rows = [{"code": str(600000 + i), "name": "x", "pct": 0.1,
                     "price": 1.0, "amount": 1.0} for i in range(100)]
            return {"page": n, "ok": True, "rows": rows, "raw": 100, "dropped": 0, "error": ""}

        market._list_page = page
        j = market.fetch_stock_list(max_age=0)
        assert j["status"] == "partial" and j["complete"] is False
        assert j["expected"] == 200 and j["actual"] == 100
        assert j["missing_pages"] == [2]
        assert not (tmp / "stocks_cache.json").exists()
        assert (tmp / "stocks_status.json").exists()
    finally:
        market.DATA, market._get, market._list_page = old


def test_etf_partial_exchange_not_cached():
    old = (etf_flow.DATA, etf_flow._fetch_sse_checked, etf_flow._fetch_szse_checked,
           dict(etf_flow._AVAIL))
    tmp = Path(tempfile.mkdtemp(prefix="atlas_etf_partial_"))
    try:
        etf_flow.DATA = tmp
        etf_flow._AVAIL.clear()
        etf_flow._fetch_sse_checked = lambda day: (
            [{"date": day, "market": "SH", "code": "510300", "name": "x",
              "category": "ETF", "shares_wan": 1.0}],
            {"status": "normal", "n": 1, "error": None, "source": "SSE"})
        etf_flow._fetch_szse_checked = lambda day: (
            [], {"status": "failed", "n": 0, "error": "timeout", "source": "SZSE"})
        day = "2026-01-05"
        assert etf_flow.load_day(day, refresh=True) == {}
        assert not etf_flow.day_csv(day).exists()
        meta = etf_flow._DAY_META.get(day) or {}
        assert meta.get("complete") is False and meta.get("status") == "partial"
        assert meta["szse"]["status"] == "failed"
        assert etf_flow.has_day(day) is False
    finally:
        etf_flow.DATA, etf_flow._fetch_sse_checked, etf_flow._fetch_szse_checked = old[:3]
        etf_flow._AVAIL.clear()
        etf_flow._AVAIL.update(old[3])

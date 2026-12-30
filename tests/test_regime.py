# -*- coding: utf-8 -*-
"""P1 市场状态结构冒烟：四维字段都能算出来（不联网，读本地日线面板）。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = os.path.join(ROOT, "today")
if TODAY not in sys.path:
    sys.path.insert(0, TODAY)

import regime  # noqa: E402


def test_regime_four_dimensions():
    r = regime.build("2026-12-30")
    assert r.get("ok") is True
    for k in ("breadth", "volatility", "industry", "etf"):
        assert k in r, k
    assert r["breadth"]["up_ratio"] is not None
    assert r["volatility"]["vol20_pct"] is not None
    assert r["volatility"]["vol60_pct"] is not None
    assert r["industry"]["n"] >= 25
    assert r["industry"]["top"] and "ret20" in r["industry"]["top"][0]
    assert "summary" in r

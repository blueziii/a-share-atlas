# -*- coding: utf-8 -*-
"""全市场横向扫描：分数降序、过闸、不含自己、与手工相关一致。"""
from __future__ import annotations

import numpy as np

from ssim import config
from ssim.analog import searcher


def test_scan_basic():
    s = searcher("w")
    p = s.p
    i1, L = p.T - 1, 52
    rows = s.scan("sz300979", i1, L, top=10)
    assert rows, "应该扫出东西"
    assert all(r["code"] != "sz300979" for r in rows)
    for r in rows:
        assert r["dims"]["price"] >= config.PRICE_GATE - 1e-9
        assert 0 < r["score"] <= 1.0
        assert r["end"] == p.dates[i1] and r["window"] == L
    sc = [r["score"] for r in rows]
    assert sc == sorted(sc, reverse=True)


def test_scan_price_dim_matches_manual():
    s = searcher("w")
    p = s.p
    i1, L = p.T - 1, 52
    top = s.scan("sz300979", i1, L, top=1)[0]
    j = p.pos["sz300979"]
    k = p.pos[top["code"]]
    a = i1 - L + 1
    x = np.log(p.C[a:i1 + 1, j]); y = np.log(p.C[a:i1 + 1, k])
    c = float(np.corrcoef(x, y)[0, 1])
    assert abs(max(0.0, min(1.0, c)) - top["dims"]["price"]) < 0.01

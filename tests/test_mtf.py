# -*- coding: utf-8 -*-
"""多周期三卡：数值与面板一致、趋势判词合理。"""
from __future__ import annotations

import numpy as np

from ssim import mtf, panel


def test_mtf_basic():
    r = mtf.mtf("w", "sz300979", 407)
    assert len(r["items"]) == 3
    assert [it["bars"] for it in r["items"]] == [13, 26, 52]
    for it in r["items"]:
        assert 0.0 <= it["pos_pct"] <= 100.0
        assert it["trend"] in ("上涨", "下跌", "震荡")
    assert r["verdict"]


def test_mtf_numbers_match_panel():
    p = panel.load("w")
    j = p.pos["sz300979"]
    i1 = 407
    r = mtf.mtf("w", "sz300979", i1)
    for it in r["items"]:
        w = it["bars"]
        c = p.C[i1 - w + 1:i1 + 1, j]
        ret = (c[-1] / c[0] - 1) * 100
        assert abs(it["ret_pct"] - round(float(ret), 1)) < 1e-6
        lo, hi = p.L[i1 - w + 1:i1 + 1, j].min(), p.H[i1 - w + 1:i1 + 1, j].max()
        pos = (c[-1] - lo) / (hi - lo) * 100
        assert abs(it["pos_pct"] - round(float(pos), 1)) < 1e-6
        exp = "上涨" if ret > 3 else ("下跌" if ret < -3 else "震荡")
        assert it["trend"] == exp


def test_mtf_short_history():
    r = mtf.mtf("m", "sz300979", 2)     # 前几根：窗口不够
    assert len(r["items"]) == 3
    assert all(it["trend"] == "—" for it in r["items"])

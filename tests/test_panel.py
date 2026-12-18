# -*- coding: utf-8 -*-
"""面板数据的基本完整性。"""
from __future__ import annotations

import numpy as np

from ssim import panel, config


def test_panel_shapes_and_dates():
    for p in config.PERIODS:
        pn = panel.load(p)
        assert pn.T == len(pn.dates) and pn.N == len(pn.codes)
        assert pn.C.shape == (pn.T, pn.N) and pn.O.shape == pn.C.shape
        assert pn.valid.shape == pn.C.shape and pn.valid.dtype == bool
        # 日期严格递增、格式 YYYY-MM-DD
        assert all(len(d) == 10 and d[4] == '-' for d in pn.dates[:5])
        assert all(pn.dates[i] < pn.dates[i + 1] for i in range(len(pn.dates) - 1))
        # 周/月 bar 比日线少
    assert panel.load("d").T > panel.load("w").T > panel.load("m").T


def test_valid_consistent_with_close():
    p = panel.load("d")
    assert np.array_equal(p.valid, np.isfinite(p.C))
    # 在有效格子上 OHLC 都是正的
    v = p.valid & np.isfinite(p.H) & np.isfinite(p.L)
    assert (p.C[v] > 0).all()
    assert (p.H[v] >= p.L[v]).all()


def test_market_index():
    for per in config.PERIODS:
        p = panel.load(per)
        assert np.isfinite(p.mkt).all()
        assert p.mkt[0] == 1000.0
        assert (p.mkt > 0).all()
        # 等权全市场指数单日暴涨暴跌（2025-04-07 那种全市场大跌 ~-13%）也算正常，
        # 但不能出现离谱值（比如除权没复权导致的跳空）
        r = np.diff(np.log(p.mkt))
        assert np.abs(r).max() < 0.25


def test_no_future_rows():
    """面板日期不能超过今天，且数据截止要够新（别太旧）。"""
    import datetime
    p = panel.load("d")
    today = datetime.date.today().isoformat()
    assert p.dates[-1] <= today
    assert p.dates[-1] >= "2026-12-01"

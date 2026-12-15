# -*- coding: utf-8 -*-
"""风险参考：EWMA 波动 + 两种回撤分布。"""
from __future__ import annotations

from ssim import risk


def test_risk_basic():
    r = risk.risk("w", "sz300979", 407, 26)
    assert r["vol_pct"] > 0 and r["sigma_pct"] > 0
    assert r["vol_p50"] is not None and r["vol_p50"] > 0
    assert r["n_windows"] > 20 and r["enough"]
    for k in ("mdd2", "mdd1"):
        q = r[k]
        assert q["p50"] < 0 and q["p10"] <= q["p50"] <= q["p90"] <= 0


def test_risk_causal():
    """同一个 as_of：把后面的数据截掉，结果必须一样。"""
    from ssim import panel
    from ssim.risk import _lc_sigma
    _lc_sigma.cache_clear()
    r1 = risk.risk("w", "sz300979", 300, 13)

    p = panel.load("w")
    pC, pO, pH, pL = p.C, p.O, p.H, p.L
    try:
        p.C = p.C[:301]
        p.O, p.H, p.L = p.O[:301], p.H[:301], p.L[:301]
        _lc_sigma.cache_clear()
        r2 = risk.risk("w", "sz300979", 300, 13)
    finally:
        p.C, p.O, p.H, p.L = pC, pO, pH, pL
        _lc_sigma.cache_clear()
    assert abs(r1["vol_pct"] - r2["vol_pct"]) < 1e-9
    assert r1["mdd2"] == r2["mdd2"]

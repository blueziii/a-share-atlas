# -*- coding: utf-8 -*-
"""紫线：步数、起点=现价、单期跳动 ≤ STEP_CAP·σ。"""
from __future__ import annotations

import numpy as np

from ssim import config, path as pm


def test_path_basic():
    pa = pm.path("w", "sz300979", 407, 52, 26)
    assert pa["available"]
    assert len(pa["main"]) == 26
    assert [q["step"] for q in pa["main"]] == list(range(1, 27))
    assert pa["price"] > 0 and pa["n_scen"] >= 4
    assert len(pa["alts"]) == 3
    for a in pa["alts"]:
        assert len(a) == 26


def test_step_cap():
    pa = pm.path("w", "sz300979", 407, 52, 26)
    sig = pa["sigma_pct"] / 100.0
    for arr in [pa["main"]] + pa["alts"]:
        prices = [pa["price"]] + [q["price"] for q in arr]
        d = np.diff(np.log(prices))
        # 价格四舍五入到分钱会让对数增量带 ~1e-4 的误差，容差留 0.5%
        assert np.abs(d).max() <= config.STEP_CAP * sig * 1.005 + 1e-6, \
            f"单期跳动超过 {config.STEP_CAP}σ"


def test_path_deterministic():
    a = pm.path("w", "sz300979", 407, 52, 26)
    b = pm.path("w", "sz300979", 407, 52, 26)
    assert a["main"] == b["main"]

# -*- coding: utf-8 -*-
"""80% 区间带：以现价为轴、随 k 变宽、z 表覆盖率在合理范围。"""
from __future__ import annotations

import numpy as np

from ssim import path as pm


def test_band_axis_is_current_price():
    for per, i1, H in (("w", 407, 26), ("d", 1927, 60), ("m", 95, 12)):
        b = pm.band(per, "sz300979", i1, H)
        p0 = b["price"]
        assert len(b["points"]) == H
        prev = 0.0
        for q in b["points"]:
            assert q["mid"] == p0, "区间的中轴必须恒等于现价（不跟紫线走）"
            assert q["lo"] < p0 < q["hi"]
            assert q["lo"] < q["mid"] < q["hi"]
            # 对数半宽 = |z|·σ·√k > 0 且在 k 上单调增
            w = np.log(q["hi"] / p0)
            assert w > 0 and w >= prev - 1e-9
            prev = w


def test_z_table_coverage_reasonable():
    from ssim import config
    for per in ("d", "w"):
        for H in config.HORIZONS[per][:2]:
            z = pm.z_table(per, H)
            cov = z["coverage"]["fold_mean"]
            assert 70.0 <= cov <= 92.0, f"{per} H={H} 样本外覆盖 {cov} 不合理"


def test_band_log_symmetry_shape():
    """区间是 p0·exp(z·σ·√k)：同一 k 的上下界几何均值 ≈ p0（z_lo≠-z_hi 时接近）。"""
    b = pm.band("w", "sz300979", 407, 26)
    p0 = b["price"]
    for q in b["points"][:5]:
        gm = np.sqrt(q["lo"] * q["hi"])
        assert abs(np.log(gm / p0)) < 0.15

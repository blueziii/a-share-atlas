# -*- coding: utf-8 -*-
"""回放：指标自洽、avail 截断、非法参数报错。"""
from __future__ import annotations

from ssim import replay


def test_replay_basic():
    r = replay.replay("w", "sz300979", 407, 26, H=26, L=52)
    assert r["available"], r.get("reason")
    assert r["avail"] == 26
    assert len(r["pred"]) == 26 and len(r["actual"]) == 26
    assert len(r["band_lo"]) == 26 and len(r["band_hi"]) == 26
    assert r["mae_pred_pt"] >= 0 and r["mae_flat_pt"] >= 0
    assert 0.0 <= r["cover_pct"] <= 100.0
    assert abs(r["pred_end_pct"] - r["pred"][-1]) < 1e-6
    assert abs(r["act_end_pct"] - r["actual"][-1]) < 1e-6
    # 区间包在 0 线两侧
    for i in range(26):
        assert r["band_lo"][i] < 0 < r["band_hi"][i]


def test_replay_partial_window():
    """back < H 时只比 back 期（avail 截断）。"""
    r = replay.replay("w", "sz300979", 407, 13, H=26, L=52)
    assert r["available"] and r["avail"] == 13
    assert len(r["actual"]) == 13 and len(r["pred"]) == 13


def test_replay_bad_args():
    for args in ((407, 0), (5, 26)):
        try:
            replay.replay("w", "sz300979", args[0], args[1], H=26, L=52)
        except ValueError:
            continue
        raise AssertionError(f"应报 ValueError: {args}")

# -*- coding: utf-8 -*-
"""P1 市场状态验证脚本的回归测试：因果性（截断不变）、目标对齐、统计工具。

纯本地、不联网。跑法：python tests/run_tests.py regime
"""
from __future__ import annotations

import os
import sys
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import validate_regime as vr  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402

_C: dict = {}


def _full() -> dict:
    if "d" not in _C:
        _C["d"] = vr.build_features()
    return _C["d"]


def test_features_are_causal_under_truncation():
    """把面板截到前 k 天重算，最后一行特征必须与全量第 k−1 行逐位相同（值只依赖 ≤T）。"""
    p = panel_mod.load("d", "cn")
    da = np.asarray(_full()["dates"])
    assert da[0] == p.dates[0]
    k = int(np.searchsorted(da, "2023-06-30", side="right"))
    assert k > 900, "截断点要落在 ETF 数据开始之后"
    sub = types.SimpleNamespace(
        dates=p.dates[:k], codes=p.codes, names=p.names,
        C=p.C[:k], O=p.O[:k], H=p.H[:k], L=p.L[:k], V=p.V[:k],
        mkt=p.mkt[:k], valid=p.valid[:k])
    cut = vr.build_features(sub)
    full = _full()
    for f in vr.FEATURE_SPEC:
        a, b = cut["features"][f][-1], full["features"][f][k - 1]
        assert np.isnan(a) and np.isnan(b) or np.isclose(a, b, rtol=1e-6, atol=1e-8), (f, a, b)


def test_target_alignment_entry_lag():
    """目标：T+1 收盘入场。ret5[t] = mkt[t+6]/mkt[t+1]−1（%）；ret20 同理。"""
    d = _full()
    mkt = np.asarray(panel_mod.load("d", "cn").mkt, dtype=np.float64)
    for t in (300, 800, 1500):
        assert np.isclose(d["targets"]["ret5"][t], (mkt[t + 6] / mkt[t + 1] - 1) * 100)
        assert np.isclose(d["targets"]["ret20"][t], (mkt[t + 21] / mkt[t + 1] - 1) * 100)
        # 最后 h 天没有未来数据 → NaN
    assert np.isnan(d["targets"]["ret60"][-1]) and np.isnan(d["targets"]["ret5"][-1])


def test_etf_feature_waits_for_publication():
    """ETF 特征到 2022-01-04 才有值（2021-12-27 起有份额数据，5 日变化要预热 5 天）。"""
    d = _full()
    da = np.asarray(d["dates"])
    ok = np.isfinite(d["features"]["e_delta5_yi"])
    assert da[ok][0] == "2022-01-04"
    assert not np.isfinite(d["features"]["e_delta5_yi"][da == "2021-12-27"]).any()
    # e_delta_yi 在 2021-12-28（第二个份额日）开始有值 → 不存在「用当天收盘才知道的份额做 T 日信号」
    ok1 = np.isfinite(d["features"]["e_delta_yi"])
    assert da[ok1][0] == "2021-12-28"


def test_bh_fdr_basic():
    p = np.array([0.001, 0.01, 0.02, 0.5])
    q = vr.bh_fdr(p)
    assert np.all(q >= p - 1e-12)
    assert q[0] < 0.01
    assert np.isclose(q[-1], 0.5)


def test_circular_block_idx():
    rng = np.random.default_rng(0)
    idx = vr.circular_block_idx(100, 20, 50, rng)
    assert idx.shape == (50, 100)
    assert idx.min() >= 0 and idx.max() < 100
    # 块内相邻下标连续（块边界除外）
    d = (idx[0, 1:] - idx[0, :-1]) % 100
    ok = [i for i in range(99) if i % 20 != 19]
    assert np.all(d[ok] == 1)


def test_expanding_state_no_lookahead():
    rng = np.random.default_rng(1)
    x = rng.normal(size=600)
    hi, lo = vr._expanding_state(x)
    for t in (300, 450, 599):
        pct = float((x[:t + 1] <= x[t]).mean())      # 无并列值时的 expanding 分位
        assert bool(hi[t]) == (pct >= 0.8)
        assert bool(lo[t]) == (pct <= 0.2)
    assert not hi[:251].any() and not lo[:251].any()   # 预热 252 天（第 252 个点起才有分位）

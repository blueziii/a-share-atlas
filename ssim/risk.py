# -*- coding: utf-8 -*-
"""风险参考：EWMA 波动 与 两种最大回撤 —— 只用这只股票**自己的历史**。

- 近期波动   σ_H = EWMA σ × √H（EWMA λ 见 config.EWMA_LAMBDA），百分数
- 最坏能跌多深：自己历史里所有长度 H 的窗口，「阶段高点到之后低点」的最大回撤分布
- 从今天算起的回撤：假设现在买入，H 期内最低点相对现价的跌幅分布

全部因果：只用 ≤ as_of 的那一段。
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from . import config
from .panel import load as load_panel


@lru_cache(maxsize=6)
def _lc_sigma(period: str, market: str = "cn"):
    """(logC, sigma) 两个 (T,N) 矩阵；σ 是逐根 EWMA(λ) 对数收益标准差。"""
    p = load_panel(period, market)
    with np.errstate(divide="ignore", invalid="ignore"):
        lc = np.log(p.C).astype(np.float32)
    r = np.diff(lc, axis=0, prepend=np.full((1, p.N), np.nan, dtype=np.float32))
    r = np.where(np.isfinite(r), r, 0.0).astype(np.float64)
    lam = config.EWMA_LAMBDA[period]
    var = pd.DataFrame(r * r).ewm(alpha=1.0 - lam, adjust=False).mean().to_numpy(dtype=np.float32)
    sig = np.sqrt(np.maximum(var, 0.0)).astype(np.float32)
    return lc, sig


def sigma_at(period: str, j: int, i: int, market: str = "cn") -> float:
    _, sig = _lc_sigma(period, market)
    return float(sig[i, j])


def _dd_stats(x: np.ndarray, H: int):
    """x: 该股一段 log 价格（连续有效）。返回 (dd1, mdd, n)."""
    if len(x) < H + 2:
        return None, None, 0
    win = np.lib.stride_tricks.sliding_window_view(x, H + 1)   # (n, H+1)
    dd1 = (win[:, 1:] - win[:, :1]).min(axis=1)                 # 从起点买入的最大回撤
    run = np.maximum.accumulate(win, axis=1)
    mdd = (win[:, 1:] - run[:, 1:]).min(axis=1)                 # 阶段高点 → 之后低点
    return dd1, mdd, win.shape[0]


def risk(period: str, code: str, i1: int, H: int, market: str = "cn") -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    lc, sig = _lc_sigma(period, market)
    x = lc[:i1 + 1, j].astype(np.float64)
    sig_now = float(sig[i1, j])
    ok = np.isfinite(x)
    xs = x[ok]
    # 只保留最后一段连续有效
    # （自己的历史里停牌缺口直接跳过：用连续段最长的那段做回撤统计）
    dd1, mdd, n = _dd_stats(xs, H) if ok.sum() > H + 1 else (None, None, 0)
    s = sig[:i1 + 1, j]
    s = s[np.isfinite(s) & (s > 0)]
    # 与 σ_H 同口径的"平时"：历史 σ 的中位数
    vol_p50 = float(np.median(s) * np.sqrt(H) * 100) if s.size else None
    out = {
        "vol_pct": round(sig_now * np.sqrt(H) * 100, 1),
        "vol_p50": round(vol_p50, 1) if vol_p50 is not None else None,
        "sigma_pct": round(sig_now * 100, 2),
        "n_windows": int(n),
        "enough": bool(n >= 20),
    }
    if n >= 20:
        out["mdd2"] = {k: round(float(v) * 100, 1) for k, v in zip(
            ("p50", "p10", "p90"), np.percentile(mdd, [50, 10, 90]))}
        out["mdd1"] = {k: round(float(v) * 100, 1) for k, v in zip(
            ("p50", "p10", "p90"), np.percentile(dd1, [50, 10, 90]))}
    else:
        out["mdd2"] = out["mdd1"] = None
    return out

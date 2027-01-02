# -*- coding: utf-8 -*-
"""风险参考：EWMA 波动 与 两种最大回撤 —— 只用这只股票**自己的历史**。

- 近期波动   σ_H = EWMA σ × √H（EWMA λ 见 config.EWMA_LAMBDA），百分数
- 最坏能跌多深：自己历史里所有长度 H 的窗口，「阶段高点到之后低点」的最大回撤分布
- 从今天算起的回撤：假设现在买入，H 期内最低点相对现价的跌幅分布

全部因果：只用 ≤ as_of 的那一段。

停牌/缺口口径（修复 2027-01-02 审计）：
- EWMA 只在「有真实收益」的 bar 上更新，停牌日不更新也不把 0 收益混进方差（不稀释 σ）；
- 复牌日把「停牌前最后有效收盘 → 复牌收盘」的整段跳变计入当日收益（±5% 级别的
  复牌跳变不再被当 0 丢掉）；
- 回撤统计只用**连续有效段**，不把停牌前后的价格拼成"相邻 K 线"。
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from . import config
from .panel import load as load_panel


def _ewma_var_ignore(r2: np.ndarray, obs: np.ndarray, lam: float) -> np.ndarray:
    """EWMA 方差，只在 obs=True 的行更新（缺口行沿用前值，不稀释）。

    var_t = lam·var_{t-1} + (1-lam)·r2_t （obs 行）
    var_t = var_{t-1}                    （非 obs 行）
    等价于 pandas ewm(ignore_na=True)，这里显式实现避免 DataFrame 开销。
    """
    T, N = r2.shape
    out = np.zeros((T, N), dtype=np.float64)
    prev = np.zeros(N, dtype=np.float64)
    alpha = 1.0 - lam
    for t in range(T):
        o = obs[t]
        prev = np.where(o, lam * prev + alpha * r2[t], prev)
        out[t] = prev
    return out


@lru_cache(maxsize=6)
def _lc_sigma_impl(period: str, market: str, shape: tuple):
    """真正的计算。shape 参与缓存键：内存中面板被截断/替换后重算（因果测试）。"""
    p = load_panel(period, market)
    with np.errstate(divide="ignore", invalid="ignore"):
        lc = np.log(p.C).astype(np.float32)
    valid = np.isfinite(lc)
    T, N = lc.shape

    prev_lc = np.roll(lc, 1, axis=0)
    prev_lc[0] = np.nan
    prev_valid = np.roll(valid, 1, axis=0)
    prev_valid[0] = False

    # 常规日收益：相邻两根都有效
    with np.errstate(invalid="ignore"):
        r = lc - prev_lc
    normal = valid & prev_valid

    # 复牌日：本根有效、上一根无效 → 用停牌前最后有效收盘算整段跳变
    last_valid_lc = pd.DataFrame(np.where(valid, lc, np.nan)).ffill().to_numpy()
    anchor = np.roll(last_valid_lc, 1, axis=0)
    anchor[0] = np.nan
    resume = valid & ~prev_valid
    with np.errstate(invalid="ignore"):
        jump = lc - anchor
    resume_ok = resume & np.isfinite(jump)
    r = np.where(resume_ok, jump, r)

    obs = normal | resume_ok
    r2 = np.where(obs & np.isfinite(r), r, 0.0).astype(np.float64) ** 2

    lam = config.EWMA_LAMBDA[period]
    var = _ewma_var_ignore(r2, obs, lam)
    sig = np.sqrt(np.maximum(var, 0.0)).astype(np.float32)
    # 首个有效 bar 之前（未上市）σ = 0
    first = np.argmax(valid, axis=0)
    rows = np.arange(T)[:, None]
    has_any = valid.any(axis=0)
    sig = np.where((rows >= first[None, :]) & has_any[None, :], sig, 0.0).astype(np.float32)
    return lc, sig


def _lc_sigma(period: str, market: str = "cn"):
    """带失效的包装：面板形状变化（截断测试）时自动重算；文件更新由 load 签名失效。"""
    p = load_panel(period, market)
    return _lc_sigma_impl(period, market, p.C.shape)


def _lc_sigma_cache_clear() -> None:
    _lc_sigma_impl.cache_clear()


_lc_sigma.cache_clear = _lc_sigma_cache_clear  # type: ignore[attr-defined]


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


def _dd_stats_segments(x: np.ndarray, H: int):
    """按连续有效段分别统计再合并：停牌缺口两侧不拼成"相邻 K 线"。"""
    ok = np.isfinite(x)
    if not ok.any():
        return None, None, 0
    # 连续 True 段
    d = np.diff(ok.astype(np.int8))
    starts = list(np.where(d == 1)[0] + 1)
    ends = list(np.where(d == -1)[0] + 1)
    if ok[0]:
        starts.insert(0, 0)
    if ok[-1]:
        ends.append(len(x))
    dd1s, mdds, n = [], [], 0
    for a, b in zip(starts, ends):
        seg = x[a:b]
        if len(seg) < H + 2:
            continue
        d1, m2, k = _dd_stats(seg, H)
        dd1s.append(d1)
        mdds.append(m2)
        n += k
    if n == 0:
        return None, None, 0
    return np.concatenate(dd1s), np.concatenate(mdds), n


def risk(period: str, code: str, i1: int, H: int, market: str = "cn") -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    lc, sig = _lc_sigma(period, market)
    x = lc[:i1 + 1, j].astype(np.float64)
    sig_now = float(sig[i1, j])
    # 回撤统计：按连续有效段切分（停牌缺口两侧不拼接）
    dd1, mdd, n = _dd_stats_segments(x, H)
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
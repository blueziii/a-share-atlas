# -*- coding: utf-8 -*-
"""波动（幅度）有没有预测力？—— 用截至 i 的 EWMA σ 去说「后面 H 期大概会晃多大」。

对每个 (周期, H) 随机抽 n 个 (i, j)：
    pred = EWMA σ_i · √H            （只用 ≤ i 的信息）
    act  = |log C[i+H] − log C[i]|   （随后 H 期实际涨跌的绝对值，%）

指标：
    corr   Pearson(log pred, log act)
    lo/hi  pred 最低 20% / 最高 20% 的那批样本，平均实际 |涨跌| 各是多少（倍数 = hi/lo）
    cov    1σ 覆盖率：act ≤ pred 的比例（正态下 ≈ 68%）

用法：python scripts/experiment_vol.py
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config, panel  # noqa: E402
from ssim.risk import _lc_sigma  # noqa: E402


def run(period: str, H: int, n: int = 20000, seed: int = 3) -> dict:
    lc, sig = _lc_sigma(period)
    p = panel.load(period)
    T, N = p.T, p.N
    rng = np.random.default_rng(seed * 1000 + H)
    i = rng.integers(0, T - H, size=n)
    j = rng.integers(0, N, size=n)
    pred = sig[i, j].astype(np.float64) * np.sqrt(H) * 100
    act = np.abs(lc[i + H, j] - lc[i, j]).astype(np.float64) * 100
    ok = np.isfinite(pred) & np.isfinite(act) & (pred > 0)
    pred, act = pred[ok], act[ok]
    if pred.size < 500:
        return {"n": int(pred.size)}
    m = act > 1e-9                     # 恰好平盘（涨跌=0）的 log 是 -inf，算相关时剔掉
    corr = float(np.corrcoef(np.log(pred[m]), np.log(act[m]))[0, 1])
    q20, q80 = np.quantile(pred, [0.2, 0.8])
    lo = float(act[pred <= q20].mean())
    hi = float(act[pred >= q80].mean())
    return {"n": int(pred.size), "corr": round(corr, 3),
            "lo20_pct": round(lo, 2), "hi20_pct": round(hi, 2),
            "ratio": round(hi / lo, 2) if lo > 0 else None,
            "cov1s": round(float((act <= pred).mean()) * 100, 1)}


def main():
    for period in config.PERIODS:
        for H in config.HORIZONS[period]:
            r = run(period, H)
            print(f"{period} H={H:<3} n={r.get('n')}  corr={r.get('corr')}  "
                  f"低20% {r.get('lo20_pct')}% vs 高20% {r.get('hi20_pct')}% "
                  f"(×{r.get('ratio')})  1σ覆盖 {r.get('cov1s')}%", flush=True)


if __name__ == "__main__":
    main()

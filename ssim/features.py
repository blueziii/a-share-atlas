# -*- coding: utf-8 -*-
"""各相似度通道的逐根序列（量能 / KDJ / MACD）。

- `vol`  : log(成交量)，停牌日沿用上一根（否则量能序列断成一截一截）
- `kdj`  : KDJ(9,3,3) 的 J 值
- `macd` : (DIF - DEA) / 收盘价（归一化，能跨股票比）
- `amp`  : 由收盘价现算（窗口内 |对数收益| 的均值），不落盘

这些在 `scripts/build_panel.py` 里算好存到 `data/panels/feat_<p>.npz`。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def build_channels(C: np.ndarray, H: np.ndarray, L: np.ndarray, V: np.ndarray) -> dict:
    T, N = C.shape
    with np.errstate(divide="ignore", invalid="ignore"):
        logV = np.log(np.where(V > 0, V, np.nan)).astype(np.float32)
    logV = pd.DataFrame(logV).ffill().to_numpy(dtype=np.float32)
    logV = np.nan_to_num(logV, nan=0.0, posinf=0.0, neginf=0.0)

    # KDJ(9,3,3)
    h9 = pd.DataFrame(H).rolling(9, min_periods=1).max().to_numpy()
    l9 = pd.DataFrame(L).rolling(9, min_periods=1).min().to_numpy()
    rng = h9 - l9
    with np.errstate(divide="ignore", invalid="ignore"):
        rsv = np.where(rng > 0, (C - l9) / rng * 100.0, 50.0)
    rsv = np.where(np.isfinite(C) & np.isfinite(rsv), rsv, 50.0)
    k = pd.DataFrame(rsv, dtype="float64").ewm(alpha=1 / 3, adjust=False).mean().to_numpy()
    d = pd.DataFrame(k).ewm(alpha=1 / 3, adjust=False).mean().to_numpy()
    j = (3.0 * k - 2.0 * d).astype(np.float32)

    # MACD(12,26,9)
    cdf = pd.DataFrame(C, dtype="float64")
    e12 = cdf.ewm(span=12, adjust=False).mean().to_numpy()
    e26 = cdf.ewm(span=26, adjust=False).mean().to_numpy()
    dif = e12 - e26
    dea = pd.DataFrame(dif).ewm(span=9, adjust=False).mean().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        macd = ((dif - dea) / C).astype(np.float32)
    macd = np.nan_to_num(macd, nan=0.0, posinf=0.0, neginf=0.0)

    return {"vol": logV.astype(np.float32), "kdj": j, "macd": macd}

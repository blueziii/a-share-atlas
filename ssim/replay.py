# -*- coding: utf-8 -*-
"""回放：把 as_of 拨回 `back` 期之前，用页面同一套流水线（形态检索 → medoid → 80% 区间），
再和后来**真的怎么走**对比。

指标（都只在前 `avail=min(H, back)` 期上算）：
    紫线逐期误差  mean_k |紫线%_k − 实际%_k|      （百分点）
    平线误差      mean_k |0 − 实际%_k|              （同类基准：假设不涨不跌）
    区间命中率    实际收盘落在 80% 区间 [lo_k, hi_k] 的期数占比
    紫线终点 / 实际终点（%）
"""
from __future__ import annotations

import numpy as np

from . import config, path as pm
from .panel import load as load_panel
from .risk import _lc_sigma


def replay(period: str, code: str, i1: int, back: int, H: int | None = None,
           L: int | None = None, market: str = "cn", kept_refs: list[tuple] | None = None) -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    H = int(H or config.DEFAULT_H[period])
    L = int(L or config.DEFAULT_L[period])
    if H < 1 or H > 1000:
        raise ValueError("H 必须在 1~1000 之间")
    if L < 2 or L > 2000:
        raise ValueError("L 必须在 2~2000 之间")
    if not (0 <= i1 < p.T):
        raise ValueError("as_of 越界")
    back = int(back)
    if back < 1:
        raise ValueError("back 必须 >= 1")
    i0 = i1 - back
    if i0 - L + 1 < 0:
        raise ValueError("回看太远：那个时点之前没有足够的历史")
    avail = min(H, i1 - i0)
    if avail < 3:
        raise ValueError("回看期数太短，没法对比")

    lc, _ = _lc_sigma(period, market)
    p0 = float(np.exp(lc[i0, j]))
    act = lc[i0 + 1:i0 + 1 + avail, j].astype(np.float64) - float(lc[i0, j])
    act_pct = (np.exp(act) - 1) * 100

    pa = pm.path(period, code, i0, L, H, market=market, kept_refs=kept_refs)
    bd = pm.band(period, code, i0, H, market=market)
    out = {"period": period, "code": code, "name": p.names[j], "as_of": p.dates[i0],
           "back": back, "horizon": H, "avail": avail, "price": round(p0, 2),
           "actual": [round(float(x), 2) for x in act_pct]}
    if not pa.get("available"):
        out["available"] = False
        out["reason"] = pa.get("reason") or "那个时点算不出紫线"
        return out
    pred_pct = np.array([(q["price"] / p0 - 1) * 100 for q in pa["main"][:avail]])
    lo = np.array([bd["points"][k]["lo"] / p0 * 100 - 100 for k in range(avail)])
    hi = np.array([bd["points"][k]["hi"] / p0 * 100 - 100 for k in range(avail)])
    mae = float(np.mean(np.abs(pred_pct - act_pct)))
    mae_flat = float(np.mean(np.abs(act_pct)))
    cover = float(np.mean((act_pct >= lo) & (act_pct <= hi)) * 100)
    out.update({
        "available": True,
        "pred": [round(float(x), 2) for x in pred_pct],
        "band_lo": [round(float(x), 2) for x in lo],
        "band_hi": [round(float(x), 2) for x in hi],
        "mae_pred_pt": round(mae, 2),
        "mae_flat_pt": round(mae_flat, 2),
        "better_than_flat": bool(mae < mae_flat),
        "cover_pct": round(cover, 1),
        "pred_end_pct": round(float(pred_pct[-1]), 2),
        "act_end_pct": round(float(act_pct[-1]), 2),
        "step_capped": pa.get("step_capped"),
    })
    return out

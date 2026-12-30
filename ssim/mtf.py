# -*- coding: utf-8 -*-
"""多周期三卡：同一周期下三个回看窗口（短 / 中 / 长）的涨跌与区间位置。

只说明「现在处在什么位置」，**不声称能预测转折**。

窗口（根数）：
    日线 20 / 60 / 120      周线 13 / 26 / 52      月线 3 / 6 / 12
每档给：
    ret_pct   区间涨跌（末价 / 首价 - 1，%）
    pos_pct   区间位置（现价在窗口最高~最低 里的分位，0~100）
    trend     粗判：涨跌 > +3% → 上涨；< −3% → 下跌；其余 → 震荡
"""
from __future__ import annotations

import numpy as np

from .panel import load as load_panel

WINDOWS = {"d": [20, 60, 120], "w": [13, 26, 52], "m": [3, 6, 12]}
LABELS = ["短", "中", "长"]


def mtf(period: str, code: str, i1: int, market: str = "cn") -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    C = p.C[:i1 + 1, j]
    H = p.H[:i1 + 1, j]
    L = p.L[:i1 + 1, j]
    items = []
    for w, lab in zip(WINDOWS[period], LABELS):
        if i1 - w + 1 < 0:
            items.append({"label": lab, "bars": w, "ret_pct": None, "pos_pct": None,
                          "trend": "—"})
            continue
        c = C[i1 - w + 1:i1 + 1]
        h = H[i1 - w + 1:i1 + 1]
        l = L[i1 - w + 1:i1 + 1]
        if not (np.isfinite(c).all() and np.isfinite(h).all() and np.isfinite(l).all()):
            items.append({"label": lab, "bars": w, "ret_pct": None, "pos_pct": None,
                          "trend": "—"})
            continue
        ret = (c[-1] / c[0] - 1) * 100
        lo, hi = float(l.min()), float(h.max())
        pos = (c[-1] - lo) / (hi - lo) * 100 if hi > lo else 50.0
        trend = "上涨" if ret > 3 else ("下跌" if ret < -3 else "震荡")
        items.append({"label": lab, "bars": w, "ret_pct": round(float(ret), 1),
                      "pos_pct": round(float(pos), 1), "trend": trend})

    known = [x for x in items if x["trend"] != "—"]
    trends = [x["trend"] for x in known]
    if len(known) == 3 and len(set(trends)) == 1:
        verdict = f"短中长三档同向：{trends[0]}"
    elif len(known) == 3 and trends[0] == trends[1] and trends[0] != "震荡":
        verdict = f"短中期一致（{trends[0]}），长期{trends[2]}"
    elif len(known) == 3 and trends[1] == trends[2] and trends[1] != "震荡":
        verdict = f"中长期一致（{trends[1]}），短期{trends[0]}"
    else:
        verdict = "短中长三档不一致 — 说明不了方向"
    return {"period": period, "code": code, "as_of": p.dates[i1],
            "items": items, "verdict": verdict}

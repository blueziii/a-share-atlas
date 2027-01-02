# -*- coding: utf-8 -*-
"""同行业相对强弱：申万一级行业里，这只股票近 H 期涨跌排第几。

只用价格（不含基本面/事件）。是「现在处在什么位置」的描述，**不是预测**。
数据：`data/industry.json`（scripts/fetch_industry.py 从新浪申万节点抓的 sw1/sw2 分类）。
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

import numpy as np

from . import config
from .panel import load as load_panel


@lru_cache(maxsize=4)
def _load_impl(market: str, sig: tuple) -> dict:
    fp = config.DATA / ("industry.json" if market == "cn" else f"industry_{market}.json")
    if not fp.exists():
        return {"map": {}}
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return {"map": {}}


def _load(market: str = "cn") -> dict:
    """按文件 mtime/size 签名缓存：industry.json 重建后自动失效。"""
    fp = config.DATA / ("industry.json" if market == "cn" else f"industry_{market}.json")
    try:
        st = os.stat(fp)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        sig = (None, None)
    return _load_impl(market, sig)


def _load_cache_clear() -> None:
    _load_impl.cache_clear()


_load.cache_clear = _load_cache_clear  # type: ignore[attr-defined]  # 兼容旧调用方


def industry_of(code: str, market: str = "cn") -> dict | None:
    return _load(market).get("map", {}).get(code)


def strength(period: str, code: str, i1: int, H: int, market: str = "cn") -> dict:
    """同行业（申万一级）内近 H 期涨跌排名。"""
    info = industry_of(code, market)
    if not info or not info.get("sw1"):
        return {"available": False,
                "reason": "该股不在申万行业分类里" if market == "cn" else "美股暂无行业分类数据"}
    p = load_panel(period, market)
    j0 = p.pos.get(code)
    if j0 is None:
        return {"available": False, "reason": "面板里没有这只"}
    if i1 - H < 0:
        return {"available": False, "reason": "历史不够 H 期"}
    sw1 = info["sw1"]
    C = p.C
    rets = {}
    for c, mm in _load(market).get("map", {}).items():
        if mm.get("sw1") != sw1:
            continue
        jj = p.pos.get(c)
        if jj is None:
            continue
        c0, c1 = C[i1 - H, jj], C[i1, jj]
        if np.isfinite(c0) and np.isfinite(c1) and c0 > 0:
            rets[c] = float(c1 / c0 - 1)
    if len(rets) < 3 or code not in rets:
        return {"available": False, "reason": "同行业样本太少"}
    ranked = sorted(rets.items(), key=lambda kv: -kv[1])
    rank = next(i + 1 for i, (c, _) in enumerate(ranked) if c == code)
    n = len(ranked)
    pct = (n - rank) / max(1, n - 1) * 100
    vals = np.array(list(rets.values()))
    return {
        "available": True, "sw1": sw1, "sw2": info.get("sw2"),
        "n": n, "window": int(H),
        "ret_pct": round(rets[code] * 100, 1),
        "rank": int(rank),
        "pct": round(float(pct), 1),
        "ind_avg_pct": round(float(vals.mean()) * 100, 1),
        "ind_median_pct": round(float(np.median(vals)) * 100, 1),
    }

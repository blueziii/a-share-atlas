# -*- coding: utf-8 -*-
"""跨市场（A 股 ↔ 美股）形态检索：查询股票在一个市场，历史相似片段可以来自两个市场。

实现方式：
  · 两个市场各自一套面板 + 各自的等权大盘通道（不混日历）
  · 查询向量从源市场面板取；目标市场按“≤ 查询日的最后一个交易日”取候选窗口
  · 两边候选按同一个六维分数合并排序
"""
from __future__ import annotations

import sys
from bisect import bisect_right

from .analog import searcher


def _cross_fail(exc: Exception) -> None:
    """跨市场检索失败不致命（另一市场面板可能没建），但要留痕，不再无声吞掉。"""
    print(f"[combined] 跨市场检索跳过：{exc}", file=sys.stderr)


def market_of(code: str) -> str:
    return "us" if str(code or "").startswith("us") else "cn"


def other_market(market: str) -> str:
    return "us" if market == "cn" else "cn"


def target_i1(src_panel, tgt_panel, i1: int) -> int:
    """把源市场 as_of 日映射到目标市场 <= 它的最后一个交易日。"""
    qdate = src_panel.dates[int(i1)]
    return bisect_right(tgt_panel.dates, qdate) - 1


def search(period: str, code: str, i1: int, L: int, H: int,
           pool: int = 4000, top: int = 10, cross: bool = True) -> dict:
    """同市场检索 + 另一市场检索，按分数合并后截 top。"""
    m = market_of(code)
    src = searcher(period, m)
    own = src.search(code, i1, L, H, pool=pool, top=top)
    rows = []
    for r in own.get("matches") or []:
        rr = dict(r)
        rr["market"] = m
        rows.append(rr)
    kept = [(m, s, t, j) for s, t, j in own.get("kept") or []]
    n_cand = int(own.get("n_cand") or 0)
    n_kept = int(own.get("n_kept") or 0)

    om = other_market(m)
    if cross:
        try:
            tgt = searcher(period, om)
            ti1 = target_i1(src.p, tgt.p, i1)
            if ti1 >= 0 and ti1 - H >= L - 1 and ti1 - L + 1 >= 0:
                ext = tgt.search(code, ti1, L, H, pool=pool, top=top,
                                 query_src=src, query_i1=i1)
                for r in ext.get("matches") or []:
                    rr = dict(r)
                    rr["market"] = om
                    rr["as_of"] = src.p.dates[int(i1)]   # 查询日（目标市场用 ≤ 它的那天）
                    rows.append(rr)
                kept += [(om, s, t, j) for s, t, j in ext.get("kept") or []]
                n_cand += int(ext.get("n_cand") or 0)
                n_kept += int(ext.get("n_kept") or 0)
        except Exception as exc:  # noqa: BLE001
            _cross_fail(exc)

    rows.sort(key=lambda r: -float(r.get("score") or 0))
    return {"code": code, "name": own.get("name"), "L": L, "H": H,
            "i1": i1, "i0": i1 - L + 1, "market": m,
            "matches": rows[:top], "n_cand": n_cand, "n_kept": n_kept,
            "kept": kept}


def kept_refs(period: str, code: str, i1: int, L: int, H: int, k: int = 30,
              cross: bool = True) -> list[tuple]:
    """给紫线/medoid 用的合并 kept 列表：[(market, score, t, j), ...]。"""
    m = market_of(code)
    src = searcher(period, m)
    own = src.search(code, i1, L, H, top=k)
    refs = [(m, s, t, j) for s, t, j in own.get("kept") or []]
    if cross:
        try:
            om = other_market(m)
            tgt = searcher(period, om)
            ti1 = target_i1(src.p, tgt.p, i1)
            if ti1 >= 0 and ti1 - H >= L - 1 and ti1 - L + 1 >= 0:
                ext = tgt.search(code, ti1, L, H, top=k, query_src=src, query_i1=i1)
                refs += [(om, s, t, j) for s, t, j in ext.get("kept") or []]
        except Exception as exc:  # noqa: BLE001
            _cross_fail(exc)
    refs.sort(key=lambda x: -float(x[1]))
    return refs[:k]


def scan(period: str, code: str, i1: int, L: int, top: int = 15,
         cross: bool = True) -> list[dict]:
    """截至同一天的横截面扫描：同市场 + 另一市场合并排序。"""
    m = market_of(code)
    src = searcher(period, m)
    rows = []
    for r in src.scan(code, i1, L, top=top):
        rr = dict(r)
        rr["market"] = m
        rows.append(rr)
    if cross:
        try:
            om = other_market(m)
            tgt = searcher(period, om)
            ti1 = target_i1(src.p, tgt.p, i1)
            if ti1 - L + 1 >= 0:
                for r in tgt.scan(code, ti1, L, top=top, query_src=src, query_i1=i1):
                    rr = dict(r)
                    rr["market"] = om
                    rows.append(rr)
        except Exception as exc:  # noqa: BLE001
            _cross_fail(exc)
    rows.sort(key=lambda r: -float(r.get("score") or 0))
    return rows[:top]

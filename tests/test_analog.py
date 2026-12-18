# -*- coding: utf-8 -*-
"""形态相似检索：因果边界 / 过闸 / 去重 / 排序。"""
from __future__ import annotations

from ssim import config
from ssim.analog import searcher


def test_search_basic():
    s = searcher("w")
    p = s.p
    i1, L, H = p.T - 1, 52, 26
    sr = s.search("sz300979", i1, L, H, top=10)
    ms = sr["matches"]
    assert ms, "应至少有一个相似片段"
    # 分数降序
    sc = [m["score"] for m in ms]
    assert sc == sorted(sc, reverse=True)
    # 过闸
    for m in ms:
        assert m["dims"]["price"] >= config.PRICE_GATE - 1e-6
    # 因果：候选窗口末 t ≤ i1-H（窗口 + 未来 H 期都在查询日之前）
    for m in ms:
        assert m["t"] <= i1 - H
        assert m["t"] - L + 1 >= 0
        assert m["start"] == p.dates[m["t"] - L + 1] and m["end"] == p.dates[m["t"]]
    # 同股票窗口不重叠（去重）
    by = {}
    for m in ms:
        by.setdefault(m["code"], []).append(m["t"])
    for ts in by.values():
        ts = sorted(ts)
        for a, b in zip(ts, ts[1:]):
            assert b - a >= L
    # 不含自己（同股票、与查询窗口重叠的都排除）
    for m in ms:
        if m["code"] == "sz300979":
            assert m["t"] < i1 - L + 1


def test_causal_cutoff():
    """把查询日往前挪，候选集合里不能出现那之后的窗口。"""
    s = searcher("w")
    i1, L, H = 300, 26, 13
    sr = s.search("sz300979", i1, L, H, top=5)
    for m in sr["matches"]:
        assert m["t"] <= i1 - H


def test_match_has_fwd_path():
    s = searcher("w")
    p = s.p
    sr = s.search("sz300979", p.T - 1, 52, 26, top=3)
    m = sr["matches"][0]
    assert isinstance(m["fwd_path"], list) and len(m["fwd_path"]) == 26
    assert abs(m["fwd_path"][-1] - m["fwd_ret_pct"]) < 0.2


def test_short_window_raises():
    s = searcher("w")
    try:
        s.search("sz300979", 5, 52, 26)
    except ValueError:
        return
    raise AssertionError("历史不够时应报 ValueError")


def test_search_equals_select_of_dims():
    """search = search_dims + _select（默认权重）；换权重要能换出不同排序。"""
    s = searcher("w")
    p = s.p
    i1, L, H = p.T - 1, 52, 26
    a = s.search("sz300979", i1, L, H, top=5)
    meta = s.search_dims("sz300979", i1, L, H)
    b = s._select(meta, top=5)
    assert [m["code"] for m in a["matches"]] == [m["code"] for m in b["matches"]]
    assert a["n_cand"] == b["n_cand"] and a["n_kept"] == b["n_kept"]
    c = s._select(meta, weights={"price": 1.0}, top=5)
    assert c["n_cand"] == a["n_cand"]
    assert [m["score"] for m in c["matches"]] != [m["score"] for m in a["matches"]]


def test_daily_search_runs():
    s = searcher("d")
    sr = s.search("sh600519", s.p.T - 1, 60, 20, top=3)
    assert sr["matches"]
    for m in sr["matches"]:
        assert m["dims"]["price"] >= config.PRICE_GATE - 1e-6

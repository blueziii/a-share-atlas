# -*- coding: utf-8 -*-
"""同行业相对强弱：覆盖、排名自洽。"""
from __future__ import annotations

from ssim import industry, panel


def test_industry_coverage():
    """申万一级分类应该几乎覆盖面板里全部股票（新浪申万树偶尔漏几只新股）。"""
    p = panel.load("d")
    mp = industry._load().get("map", {})
    miss = [c for c in p.codes if not (mp.get(c, {}) or {}).get("sw1")]
    assert len(miss) <= max(2, int(0.005 * len(p.codes))), \
        f"有 {len(miss)} 只没有申万一级行业，例：{miss[:5]}"


def test_industry_strength_basic():
    r = industry.strength("w", "sz300979", 407, 26)
    assert r["available"], r.get("reason")
    assert r["sw1"] and r["n"] >= 10
    assert 1 <= r["rank"] <= r["n"]
    assert 0.0 <= r["pct"] <= 100.0
    # 排名与「比多少同行强」对得上
    assert abs(r["pct"] - (r["n"] - r["rank"]) / max(1, r["n"] - 1) * 100) < 0.06


def test_industry_strength_matches_panel():
    """手工按面板重算一遍排名。"""
    r = industry.strength("w", "sz300979", 407, 26)
    p = panel.load("w")
    mp = industry._load()["map"]
    sw1 = r["sw1"]
    rets = {}
    for c, mm in mp.items():
        if mm.get("sw1") != sw1:
            continue
        j = p.pos.get(c)
        if j is None:
            continue
        c0, c1 = p.C[407 - 26, j], p.C[407, j]
        if c0 == c0 and c1 == c1 and c0 > 0:
            rets[c] = c1 / c0 - 1
    ranked = sorted(rets, key=lambda c: -rets[c])
    assert ranked.index("sz300979") + 1 == r["rank"]
    assert len(ranked) == r["n"]

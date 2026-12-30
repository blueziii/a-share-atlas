# -*- coding: utf-8 -*-
"""匹配质量（不是预测准确率）的权重对照实验。

对固定一批 A 股 + 美股查询窗口，比较若干组六维权重下 top10 的：
  price  平均价形相关（logC 路径）
  rhythm 平均涨跌节奏相关（逐期收益）
  shape  0.75*price + 0.25*rhythm（"看起来像"的代理分）
  cross   top10 中来自另一市场的比例

用法：python scripts/experiment_match_weights.py
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import combined, config  # noqa: E402
from ssim.analog import searcher  # noqa: E402

PERIOD = "w"
L = config.DEFAULT_L[PERIOD]
H = config.DEFAULT_H[PERIOD]
SEED = int(os.environ.get("MATCH_SEED", "20261230"))

VARIANTS = {
    "old_default": {"price": .45, "vol": .18, "amp": .09, "kdj": .09, "macd": .09, "mkt": .10},
    "default_now": dict(config.WEIGHTS),
    "price50": {"price": .50, "vol": .16, "amp": .08, "kdj": .08, "macd": .08, "mkt": .10},
    "price55": {"price": .55, "vol": .14, "amp": .07, "kdj": .07, "macd": .07, "mkt": .10},
    "price60": {"price": .60, "vol": .12, "amp": .06, "kdj": .06, "macd": .06, "mkt": .10},
    "price55_lowmkt": {"price": .55, "vol": .16, "amp": .09, "kdj": .08, "macd": .09, "mkt": .03},
    "price60_lowmkt": {"price": .60, "vol": .15, "amp": .08, "kdj": .07, "macd": .08, "mkt": .02},
    "price55_nomkt": {"price": .55, "vol": .16, "amp": .10, "kdj": .09, "macd": .10, "mkt": 0.0},
}


def _queries(market: str, n: int = 12) -> list[tuple[str, int]]:
    s = searcher(PERIOD, market)
    p = s.p
    i1 = p.T - H - 1
    ok = [j for j in range(p.N) if p.valid[i1 - L + 1:i1 + 1, j].all()]
    rng = np.random.default_rng(SEED + (0 if market == "cn" else 1))
    take = rng.choice(len(ok), size=min(n, len(ok)), replace=False)
    return [(p.codes[ok[k]], i1) for k in take]


def _select_top(src, src_sd, tgt, tgt_sd, w, query_market: str):
    rows = []
    own = src._select(src_sd, weights=w, pool=4000, top=10)
    for r in own.get("matches") or []:
        rows.append((r, src_sd, src, query_market))
    if tgt_sd is not None:
        ext = tgt._select(tgt_sd, weights=w, pool=4000, top=10)
        for r in ext.get("matches") or []:
            rows.append((r, tgt_sd, tgt, "us" if query_market == "cn" else "cn"))
    rows.sort(key=lambda x: -float(x[0].get("score") or 0))
    out = []
    for r, sd, s, mk in rows[:10]:
        j = s.p.pos[r["code"]]
        rr = r["t"] - sd["t_lo"]
        rhs = sd["dims"].get("ret")
        rhythm = float(rhs[rr, j]) if rhs is not None else np.nan
        out.append((r["dims"]["price"], rhythm, mk, r["code"]))
    return out


def main() -> int:
    data = {}
    for mk in ("cn", "us"):
        for code, i1 in _queries(mk):
            src = searcher(PERIOD, mk)
            tgt = searcher(PERIOD, combined.other_market(mk))
            sd_own = src.search_dims(code, i1, L, H)
            ti1 = combined.target_i1(src.p, tgt.p, i1)
            sd_ext = None
            if ti1 >= 0 and ti1 - H >= L - 1 and ti1 - L + 1 >= 0:
                sd_ext = tgt.search_dims(code, ti1, L, H, query_src=src, query_i1=i1)
            data[(mk, code, i1)] = (src, sd_own, tgt, sd_ext)

    print(f"queries={len(data)} period={PERIOD} L={L} H={H}")
    print(f"{'variant':16s} {'price':>7s} {'rhythm':>7s} {'shape':>7s} {'cross':>7s}")
    stats = []
    for name, w in VARIANTS.items():
        prices, rhythms, crosses = [], [], []
        for (mk, code, i1), (src, sd_own, tgt, sd_ext) in data.items():
            top = _select_top(src, sd_own, tgt, sd_ext, w, mk)
            if not top:
                continue
            prices.append(np.mean([x[0] for x in top]))
            rhythms.append(np.mean([x[1] for x in top]))
            crosses.append(np.mean([1.0 if x[2] != mk else 0.0 for x in top]))
        p, r, c = np.mean(prices), np.mean(rhythms), np.mean(crosses)
        shape = 0.75 * p + 0.25 * r
        print(f"{name:16s} {p:7.3f} {r:7.3f} {shape:7.3f} {c:7.3f}")
        stats.append((name, p, r, shape, c))
    best = max(stats, key=lambda x: x[3])
    print("best shape:", best[0], "shape", round(best[3], 3))
    return 0


if __name__ == "__main__":
    sys.exit(main())

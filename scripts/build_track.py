# -*- coding: utf-8 -*-
"""误差追踪（回放汇总）：对每个档位抽 n 个历史时点做回放，
汇总「紫线逐期误差 vs 不涨不跌平线」「80% 区间命中率」，写 data/track.json。

用法：python scripts/build_track.py              # 全部 13 个档位（约 2 分钟）
       python scripts/build_track.py w 26        # 只跑一档
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config, panel, replay  # noqa: E402


def build(period: str, H: int, n: int = 12, seed: int = 5, market: str = "cn") -> dict:
    p = panel.load(period, market)
    T, N = p.T, p.N
    L = config.DEFAULT_L[period]
    rng = np.random.default_rng(seed * 100 + H)
    rows, tries = [], 0
    while len(rows) < n and tries < n * 40:
        tries += 1
        i0 = int(rng.integers(int(T * 0.5), T - H - 1))
        j = int(rng.integers(0, N))
        if i0 - L + 1 < 0:
            continue
        if not p.valid[i0 - L + 1:i0 + 1, j].all():
            continue
        if not p.valid[i0 + 1:i0 + 1 + H, j].all():
            continue
        code = p.codes[j]
        try:
            r = replay.replay(period, code, i0 + H, H, H=H, L=L, market=market)
        except Exception:
            continue
        if not r.get("available"):
            continue
        rows.append({"code": code, "as_of": r["as_of"],
                     "mae_pred_pt": r["mae_pred_pt"], "mae_flat_pt": r["mae_flat_pt"],
                     "cover_pct": r["cover_pct"],
                     "dir_hit": bool((r["pred_end_pct"] > 0) == (r["act_end_pct"] > 0))})
    if not rows:
        return {"n": 0}
    mp = np.mean([x["mae_pred_pt"] for x in rows])
    mf = np.mean([x["mae_flat_pt"] for x in rows])
    cv = np.mean([x["cover_pct"] for x in rows])
    win = np.mean([1.0 if x["mae_pred_pt"] < x["mae_flat_pt"] else 0.0 for x in rows]) * 100
    dir_hit = np.mean([1.0 if x["dir_hit"] else 0.0 for x in rows]) * 100
    return {"n": len(rows), "mae_pred_pt": round(float(mp), 2),
            "mae_flat_pt": round(float(mf), 2), "win_pct": round(float(win), 0),
            "cover_pct": round(float(cv), 1), "dir_hit_pct": round(float(dir_hit), 0),
            "rows": rows}


def main(argv) -> int:
    t0 = time.time()
    args = list(argv[1:])
    market = "cn"
    if "--market" in args:
        i = args.index("--market")
        market = args[i + 1]
        args = args[:i] + args[i + 2:]
    fp = config.DATA / ("track.json" if market == "cn" else f"track_{market}.json")
    out = {"generated_at": time.strftime("%Y-%m-%d %H:%M"), "by_period": {}}
    if fp.exists():
        try:
            out = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    out["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
    if len(args) >= 2:
        gears = [(args[0], int(args[1]))]
    else:
        gears = [(per, H) for per in config.PERIODS for H in config.HORIZONS[per]]
    for period, H in gears:
        t1 = time.time()
        v = build(period, H, market=market)
        out.setdefault("by_period", {}).setdefault(period, {})[str(H)] = v
        print(f"{period} H={H}: n={v['n']}  紫线 {v.get('mae_pred_pt')} vs 平线 "
              f"{v.get('mae_flat_pt')}  胜率 {v.get('win_pct')}%  覆盖 {v.get('cover_pct')}%  "
              f"({time.time() - t1:.0f}s)", flush=True)
        tmp = str(fp) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(out, ensure_ascii=False))
        os.replace(tmp, fp)
    print(f"done {time.time() - t0:.0f}s -> {fp}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

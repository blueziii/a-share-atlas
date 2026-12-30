# -*- coding: utf-8 -*-
"""低成本紫线中心对比：medoid vs 均值 / 中位数 / 向零收缩。

同一批历史时点（沿用 build_track 的抽样口径）、同一候选集，只改变把
“相似片段之后 H 期路径”压成一条紫线的方式，比较逐期 MAE 与平线基准。

用法：python scripts/experiment_path_center.py
（仅描述性；不用于调参，也不改变 site 的紫线）
"""
from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402
from ssim import path as path_mod  # noqa: E402
from ssim.analog import searcher  # noqa: E402
from ssim.risk import _lc_sigma  # noqa: E402


def _center_methods(M: np.ndarray, mi: int) -> dict[str, np.ndarray]:
    """M: (K,H) 对数收益路径。返回方法名 → 长度 H 的原始（未 cap）路径。"""
    order = np.argsort(M[:, -1])
    k = M.shape[0]
    lo = max(0, int(k * 0.1))
    hi = max(lo + 1, k - lo)
    med = M[mi]
    return {
        "medoid": med,
        "mean": M.mean(axis=0),
        "median": np.median(M, axis=0),
        "trim10": M[order[lo:hi]].mean(axis=0),
        "shrink_med_0.5": 0.5 * med,
        "shrink_mean_0.5": 0.5 * M.mean(axis=0),
        "shrink_mean_0.25": 0.25 * M.mean(axis=0),
    }


def _one(period: str, H: int, n: int = 12, seed: int = 5) -> list[dict]:
    p = searcher(period).p
    T, N = p.T, p.N
    L = config.DEFAULT_L[period]
    lc, sig = _lc_sigma(period)
    rng = np.random.default_rng(seed * 100 + H)
    out, tries = [], 0
    while len(out) < n and tries < n * 40:
        tries += 1
        i0 = int(rng.integers(int(T * 0.5), T - H - 1))
        j0 = int(rng.integers(0, N))
        if i0 - L + 1 < 0:
            continue
        if not p.valid[i0 - L + 1:i0 + 1, j0].all():
            continue
        if not p.valid[i0 + 1:i0 + 1 + H, j0].all():
            continue
        code = p.codes[j0]
        try:
            sr = searcher(period).search(code, i0, L, H, top=30)
        except Exception:
            continue
        kept = sr.get("kept") or []
        if not kept:
            continue
        paths = []
        for _s, t, jj in kept[:30]:
            fwd = lc[t + 1:t + 1 + H, jj].astype(np.float64) - float(lc[t, jj])
            if fwd.size == H and np.all(np.isfinite(fwd)):
                paths.append(fwd)
        if len(paths) < 4:
            continue
        M = np.stack(paths)
        d2 = ((M[:, None, :] - M[None, :, :]) ** 2).sum(axis=2)
        mi = int(np.argmin(d2.sum(axis=1)))
        act = lc[i0 + 1:i0 + 1 + H, j0].astype(np.float64) - float(lc[i0, j0])
        if not np.all(np.isfinite(act)):
            continue
        sv = float(sig[i0, j0])
        act_pct = (np.exp(act) - 1) * 100.0
        row = {"period": period, "H": H, "date": p.dates[i0], "code": code,
               "flat": float(np.mean(np.abs(act_pct)))}
        for name, raw in _center_methods(M, mi).items():
            capped, _ = path_mod._cap_steps(raw, sv)
            pred_pct = (np.exp(capped) - 1) * 100.0
            row[name] = float(np.mean(np.abs(pred_pct - act_pct)))
        out.append(row)
    return out


def main() -> int:
    methods = ["flat", "medoid", "mean", "median", "trim10", "shrink_med_0.5",
               "shrink_mean_0.5", "shrink_mean_0.25"]
    rows = []
    for period in config.PERIODS:
        for H in config.HORIZONS[period]:
            if H < 3:                    # m1 沿用 track 的口径：avail<3 不参与
                continue
            r = _one(period, H)
            if not r:
                continue
            rows.extend(r)
            parts = [f"{period}{H}(n={len(r)})"]
            for k in methods[1:]:
                parts.append(f"{k}={np.mean([x[k] for x in r]):.2f}")
            print(" ".join(parts), flush=True)
    print("\nOVERALL n =", len(rows))
    for k in methods:
        print(f"{k:18s} {np.mean([x[k] for x in rows]):.3f}")
    # 对每个 method 与 flat 比较：有多少时点 MAE 比平线小
    for k in methods[1:]:
        better = sum(1 for x in rows if x[k] < x["flat"])
        print(f"{k:18s} beats_flat {better}/{len(rows)}")
    print("\npaired differences vs medoid (negative = better), bootstrap 95% CI:")
    rng = np.random.default_rng(42)
    for k in methods[2:]:
        d = np.array([x[k] - x["medoid"] for x in rows], dtype=float)
        boot = np.array([rng.choice(d, size=len(d), replace=True).mean() for _ in range(4000)])
        print(f"{k:18s} {d.mean():+.3f}  [{np.percentile(boot, 2.5):+.3f}, {np.percentile(boot, 97.5):+.3f}]")
    d = np.array([x["shrink_mean_0.5"] - x["flat"] for x in rows], dtype=float)
    boot = np.array([rng.choice(d, size=len(d), replace=True).mean() for _ in range(4000)])
    print(f"{'shrink_mean_0.5 vs flat':26s} {d.mean():+.3f}  [{np.percentile(boot, 2.5):+.3f}, {np.percentile(boot, 97.5):+.3f}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())

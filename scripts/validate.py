# -*- coding: utf-8 -*-
"""一份小而诚实的体检：紫线（medoid）到底准不准？80% 区间实测覆盖多少？

用法：python scripts/validate.py

做法：在「周线 / 日线」上随机抽一批历史时点（只抽有足够历史的），
用和页面完全相同的链路（searcher → kept → medoid → 单期夹 2σ）预测未来 H 期，
和「不涨不跌」的平线比逐期误差；同时数实际价格落在 80% 区间里的比例。
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config, path as pm  # noqa: E402
from ssim.analog import searcher  # noqa: E402
from ssim.risk import _lc_sigma  # noqa: E402


def run(period: str, n: int = 15, seed: int = 11):
    s = searcher(period)
    p = s.p
    lc, sig = _lc_sigma(period)
    T, N = p.T, p.N
    L, H = config.DEFAULT_L[period], config.DEFAULT_H[period]
    rng = np.random.default_rng(seed)
    out = []
    tried = 0
    while len(out) < n and tried < n * 40:
        tried += 1
        i1 = int(rng.integers(int(T * 0.55), T - 1))
        j = int(rng.integers(0, N))
        if i1 + H >= T:
            continue
        if not p.valid[i1 - L + 1:i1 + 1, j].all():
            continue
        if not p.valid[i1 + 1:i1 + 1 + H, j].all():
            continue
        code = p.codes[j]
        try:
            sr = s.search(code, i1, L, H, top=30)
        except Exception:
            continue
        kept = sr.get("kept") or []
        if len(kept) < 4:
            continue
        paths = []
        for sc, t, jj in kept[:30]:
            fwd = lc[t + 1:t + 1 + H, jj] - lc[t, jj]
            if np.isfinite(fwd).all():
                paths.append(fwd)
        if len(paths) < 4:
            continue
        M = np.stack(paths)
        d2 = ((M[:, None, :] - M[None, :, :]) ** 2).sum(axis=2)
        main, _ = pm._cap_steps(M[int(np.argmin(d2.sum(axis=1)))], float(sig[i1, j]))
        actu = lc[i1 + 1:i1 + 1 + H, j] - lc[i1, j]
        # 逐期误差（百分点）
        pred_pct = (np.exp(main) - 1) * 100
        actu_pct = (np.exp(actu) - 1) * 100
        mae = float(np.mean(np.abs(pred_pct - actu_pct)))
        mae_flat = float(np.mean(np.abs(actu_pct)))
        # 80% 区间覆盖（z 表用标定好的）
        zt = pm.z_table(period, H)
        zlo = np.array([q["z_lo"] for q in zt["z"]])
        zhi = np.array([q["z_hi"] for q in zt["z"]])
        sv = float(sig[i1, j])
        k = np.arange(1, H + 1)
        lo = zlo * sv * np.sqrt(k)
        hi = zhi * sv * np.sqrt(k)
        inside = float(np.mean((actu >= lo) & (actu <= hi)))
        out.append((mae, mae_flat, inside))
    return out


def main():
    for period in ("w", "d"):
        t0 = time.time()
        rows = run(period)
        if not rows:
            print(period, "没有样本")
            continue
        a = np.array(rows)
        print(f"[{config.PERIOD_CN[period]}] 样本 {len(rows)} 个时点，"
              f"H={config.DEFAULT_H[period]}，L={config.DEFAULT_L[period]}")
        print(f"  紫线逐期误差  {a[:, 0].mean():.2f} pt   （不涨不跌平线 {a[:, 1].mean():.2f} pt）")
        print(f"  紫线比平线好的比例 {np.mean(a[:, 0] < a[:, 1]) * 100:.0f}%")
        print(f"  80% 区间逐期覆盖  {a[:, 2].mean() * 100:.1f}%（名义 80%）")
        print(f"  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()

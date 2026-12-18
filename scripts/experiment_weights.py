# -*- coding: utf-8 -*-
"""改变六维权重，能不能提高准确率？

做法（和页面同一条流水线、全因果）：
  · 每个周期抽 n 个历史时点 (code, i1)（窗口 L、看未来 H 都用默认档）
  · 同一时点的六维打分数组只算一次（`Searcher.search_dims`），换权重只是重新加权排序
    （`Searcher._select(weights=…)`）—— 所以能便宜地扫几十组权重
  · 每组权重：top-30 相似片段 → medoid → 单期夹 2σ → 对比之后 H 期实际
  · 指标：紫线逐期误差 MAE(pt)、方向命中率、紫线比「不涨不跌」平线更准的比例

权重方案：
  默认 / 只用 price / 等权 / 旧 heavy / 去 mkt / mkt 重 / 去 macd / vol 重 / price 重
  + 20 组随机 Dirichlet 权重（固定种子）

用法：python scripts/experiment_weights.py
产出：data/experiment_weights.json（并打印表格）
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config, panel, path as pm  # noqa: E402
from ssim.analog import searcher  # noqa: E402
from ssim.risk import _lc_sigma  # noqa: E402

OUT = config.DATA / "experiment_weights.json"

FIXED = {
    "默认": None,
    "只用 price": {"price": 1.0},
    "等权": {k: 1 / 6 for k in config.DIMS},
    "旧 heavy": {"price": .45, "vol": .12, "amp": .04, "kdj": .04, "mkt": .30},
    "去 mkt": {"price": .50, "vol": .20, "amp": .10, "kdj": .10, "macd": .10},
    "mkt 重": {"price": .30, "vol": .10, "amp": .05, "kdj": .05, "macd": .05, "mkt": .45},
    "去 macd": {"price": .50, "vol": .20, "amp": .10, "kdj": .10, "mkt": .10},
    "vol 重": {"price": .30, "vol": .40, "amp": .10, "kdj": .10, "macd": .0, "mkt": .10},
    "price 重": {"price": .70, "vol": .08, "amp": .04, "kdj": .04, "macd": .04, "mkt": .10},
}


def random_sets(n: int = 20, seed: int = 2026) -> dict:
    rng = np.random.default_rng(seed)
    out = {}
    for i in range(n):
        w = rng.dirichlet(np.ones(len(config.DIMS)))
        out["随机%02d" % (i + 1)] = {k: float(v) for k, v in zip(config.DIMS, w)}
    return out


def sample_points(period: str, n: int, seed: int = 11):
    p = panel.load(period)
    T, N = p.T, p.N
    L, H = config.DEFAULT_L[period], config.DEFAULT_H[period]
    rng = np.random.default_rng(seed)
    pts, tries = [], 0
    while len(pts) < n and tries < n * 60:
        tries += 1
        i1 = int(rng.integers(int(T * 0.55), T - 1))
        j = int(rng.integers(0, N))
        if i1 - L + 1 < 0 or i1 - H < L - 1:
            continue
        if i1 + H >= T:                      # 切片越界会静默变短 —— 必须显式挡住
            continue
        if not p.valid[i1 - L + 1:i1 + 1, j].all():
            continue
        if not p.valid[i1 + 1:i1 + 1 + H, j].all():
            continue
        pts.append((p.codes[j], i1, j))
    return pts


def _evaluate(period: str, metas: list[dict], weights: dict | None, H: int) -> dict:
    s = searcher(period)
    lc, sig = _lc_sigma(period)
    per = []          # 每个时点的 (mae, flat, dir)
    for meta in metas:
        res = s._select(meta, weights=weights, top=30)
        kept = res["kept"]
        i1, j = meta["i1"], s.p.pos[meta["code"]]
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
        act = lc[i1 + 1:i1 + 1 + H, j] - lc[i1, j]
        pred = np.expm1(main) * 100
        actu = np.expm1(act) * 100
        mae = float(np.mean(np.abs(pred - actu)))
        flat = float(np.mean(np.abs(actu)))
        per.append((mae, flat, bool(np.sign(pred[-1]) == np.sign(actu[-1]))))
    if not per:
        return {"n": 0}
    a = np.array(per, dtype=float)
    return {"n": len(per),
            "mae": round(float(a[:, 0].mean()), 2),
            "flat": round(float(a[:, 1].mean()), 2),
            "win_pct": round(float((a[:, 0] < a[:, 1]).mean()) * 100, 0),
            "dir_pct": round(float(a[:, 2].mean()) * 100, 0),
            "mae_list": [round(float(x), 2) for x in a[:, 0]]}


def main():
    t0 = time.time()
    out = {}
    for period in config.PERIODS:
        n = {"d": 16, "w": 24, "m": 24}[period]
        H = config.DEFAULT_H[period]
        L = config.DEFAULT_L[period]
        pts = sample_points(period, n)
        s = searcher(period)
        t1 = time.time()
        metas = [s.search_dims(c, i1, L, H) for c, i1, j in pts]
        print(f"[{period}] n={len(pts)}  dims 计算 {time.time() - t1:.0f}s", flush=True)
        sets = dict(FIXED)
        sets.update(random_sets())
        res = {}
        for name, w in sets.items():
            res[name] = _evaluate(period, metas, w, H)
        # 汇总
        keys = list(FIXED)
        base_mae = res["默认"]["mae"]
        print(f"  {'方案':<10}{'MAE':>8}{'平线':>8}{'胜率':>7}{'方向':>7}")
        for k in keys:
            v = res[k]
            print(f"  {k:<10}{v['mae']:>8.2f}{v['flat']:>8.2f}{v['win_pct']:>6.0f}%{v['dir_pct']:>6.0f}%")
        rnd = [res[k] for k in res if k.startswith("随机")]
        rnd_mae = np.array([r["mae"] for r in rnd])
        print(f"  随机 20 组：MAE 最好 {rnd_mae.min():.2f} / 中位 {np.median(rnd_mae):.2f} / "
              f"最差 {rnd_mae.max():.2f}   默认 {base_mae:.2f}", flush=True)
        # 配对比较：随机里最好的那组 vs 默认（按点）
        best_name = min([k for k in res if k.startswith("随机")], key=lambda k: res[k]["mae"])
        b = res[best_name]
        if b.get("n") and res["默认"].get("n"):
            diff = np.array(b["mae_list"]) - np.array(res["默认"]["mae_list"])
            se = float(diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 1 else float("nan")
            print(f"  最好随机({best_name}) − 默认 = {diff.mean():+.2f}pt ± {se:.2f}(se)"
                  f" → |差|/se = {abs(diff.mean()) / se:.2f}" if se > 0 else "", flush=True)
        out[period] = {"H": H, "L": L, "n": len(pts), "fixed": {k: res[k] for k in keys},
                       "random": {"best": best_name, "mae_min": round(float(rnd_mae.min()), 2),
                                  "mae_med": round(float(np.median(rnd_mae)), 2),
                                  "mae_max": round(float(rnd_mae.max()), 2),
                                  "n_better_than_default": int(sum(1 for m in rnd_mae if m < base_mae))},
                       "detail": res}
    # ---- 复验（另一个种子的独立样本）：第一轮挑出的「最好权重」还灵不灵 ----
    verify = {}
    rs = random_sets()
    for period in config.PERIODS:
        info = out[period]
        fixed = info["fixed"]
        best_fixed = min((k for k in fixed if k != "默认"), key=lambda k: fixed[k]["mae"])
        best_random = info["random"]["best"]
        pts = sample_points(period, info["n"], seed=777)
        s = searcher(period)
        metas = [s.search_dims(c, i1, info["L"], info["H"]) for c, i1, j in pts]
        rd = _evaluate(period, metas, None, info["H"])
        rf = _evaluate(period, metas, FIXED[best_fixed], info["H"])
        rr = _evaluate(period, metas, rs[best_random], info["H"])
        verify[period] = {"n": rd["n"], "flat": rd["flat"], "default": rd["mae"],
                          "best_fixed": best_fixed, "best_fixed_mae": rf["mae"],
                          "best_random": best_random, "best_random_mae": rr["mae"]}
        print(f"  复验[{period}] 默认 {rd['mae']} | 最好固定 {best_fixed} {rf['mae']} | "
              f"最好随机 {best_random} {rr['mae']} | 平线 {rd['flat']}", flush=True)
    out["verify"] = verify
    out["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"done {time.time() - t0:.0f}s -> {OUT}")


if __name__ == "__main__":
    main()

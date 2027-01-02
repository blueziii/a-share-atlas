# -*- coding: utf-8 -*-
"""紫线（可能的样子） 与 80% 区间带。

## 紫线
取形态检索出来的历史相似片段（`analog.Searcher.search` 的 kept），把这些片段**当时之后
H 期真的怎么走**的路径摆出来，取**最中间的那条**（medoid：到其它路径 L2 距离之和最小）。
—— 它不预测涨跌，只回答"像的形态，后来通常长什么样"。单期对数增量夹到 ±STEP_CAP·σ
（σ 是该股 EWMA 波动），否则残差里的极端日会画出断崖。夹掉的部分迭代摊回，终点不动。

## 80% 区间
以现价为轴、上下张开： `lo/hi = p0 · exp(z_{k,lo/hi} · σ · √k)`。
z 表用历史标定：把「k 期对数收益 / (σ·√k)」的 10% / 90% 分位当 z_lo / z_hi。
**样本外验收**：3 折按时间切，用更早的样本标 z、在后面的 fold 上数覆盖率
（名义 80%，实测见 `data/band_z_*.json` 的 `coverage`）。
"""
from __future__ import annotations

import json
import os
import threading
import time

import numpy as np

from . import config
from .panel import load as load_panel
from .risk import _lc_sigma

# ------------------------------------------------------------------ z 标定
def _z_file(period: str, H: int, market: str = "cn"):
    from pathlib import Path
    if market == "cn":
        return config.DATA / f"band_z_{period}_H{H}.json"
    return config.DATA / f"band_z_{market}_{period}_H{H}.json"


def _sample_y(lc, sig, idx: np.ndarray, ks: np.ndarray) -> np.ndarray:
    """给定 (i,j) 样本，返回 (n, len(ks)) 的标准化 k 期对数收益 y。"""
    y = np.empty((len(idx), len(ks)), dtype=np.float32)
    for c, k in enumerate(ks):
        v = lc[idx[:, 0] + k, idx[:, 1]] - lc[idx[:, 0], idx[:, 1]]
        s = sig[idx[:, 0], idx[:, 1]] * np.sqrt(k)
        with np.errstate(divide="ignore", invalid="ignore"):
            y[:, c] = np.where(s > 1e-9, v / s, np.nan)
    return y


def calibrate(period: str, H: int, n_samp: int = 120000, seed: int = 7, save: bool = True,
              market: str = "cn") -> dict:
    p = load_panel(period, market)
    lc, sig = _lc_sigma(period, market)
    T, N = p.T, p.N
    ks = np.arange(1, H + 1)
    # 可用的 (i, j)：i+k 都在有效区间内、σ>0、i 之后有 H 根
    rng = np.random.default_rng(seed)
    valid_i = np.arange(0, T - H)
    ii = rng.choice(valid_i, size=n_samp, replace=True)
    jj = rng.integers(0, N, size=n_samp)
    idx = np.stack([ii, jj], axis=1)
    good = np.isfinite(lc[idx[:, 0], idx[:, 1]]) & (sig[idx[:, 0], idx[:, 1]] > 0)
    # 还要保证 i..i+H 全部有效
    for k in range(1, H + 1):
        good &= np.isfinite(lc[idx[:, 0] + k, idx[:, 1]])
    idx = idx[good]
    y = _sample_y(lc, sig, idx, ks)
    y = np.where(np.isfinite(y), y, np.nan)

    def z_from(yy):
        zl = np.nanpercentile(yy, 10, axis=0)
        zh = np.nanpercentile(yy, 90, axis=0)
        return zl, zh

    def cover(yy, zl, zh):
        ok = np.isfinite(yy)
        inside = (yy >= zl[None, :]) & (yy <= zh[None, :]) & ok
        return float(np.nansum(inside) / max(1, ok.sum()) * 100.0)

    # ---- 3 折按时间：用更早的样本标 z，在后面的 fold 上数覆盖率 ----
    # fold0 没有更早样本可训练（tr 恒空），从 fold1 起做真正的样本外；
    # 名义"3 折"实为 2 个样本外 fold，字段如实标注（2027-01-02 审计修复）。
    cuts = [0, T // 3, 2 * T // 3, T]
    folds = []
    for f in range(1, 3):
        tr = idx[:, 0] < cuts[f]                       # 只用更早的样本标 z
        te = (idx[:, 0] >= cuts[f]) & (idx[:, 0] < cuts[f + 1])
        if tr.sum() < 1000 or te.sum() < 500:
            continue
        zl, zh = z_from(y[tr])
        folds.append({"fold": f + 1, "n_train": int(tr.sum()), "n_test": int(te.sum()),
                      "coverage": round(cover(y[te], zl, zh), 1)})

    zl, zh = z_from(y)
    cov_all = round(cover(y, zl, zh), 1)
    out = {
        "period": period, "H": int(H), "nominal": config.NOMINAL_COV,
        "z": [{"k": int(k), "z_lo": round(float(a), 4), "z_hi": round(float(b), 4)}
              for k, a, b in zip(ks, zl, zh)],
        "coverage": {"folds": folds,
                     "n_folds": len(folds),
                     "fold_mean": round(float(np.mean([f["coverage"] for f in folds])), 1)
                     if folds else None,
                     "in_sample": cov_all},
        "calibrated_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    if save:
        fp = _z_file(period, H, market)
        tmp = str(fp) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(out, ensure_ascii=False))
        os.replace(tmp, fp)
    return out


_Z_LOCK = threading.Lock()


def z_table(period: str, H: int, market: str = "cn") -> dict:
    fp = _z_file(period, H, market)
    if fp.exists():
        return json.loads(fp.read_text(encoding="utf-8"))
    # 缺失时就地标定（读接口的写副作用收敛：锁防并发重复标定；原子写见 calibrate）
    with _Z_LOCK:
        if fp.exists():
            return json.loads(fp.read_text(encoding="utf-8"))
        return calibrate(period, H, market=market)


# ------------------------------------------------------------------ 80% 区间
def band(period: str, code: str, i1: int, H: int, market: str = "cn") -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    if not (0 <= i1 < p.T):
        raise ValueError("as_of 越界")
    if H < 1 or H > 1000:
        raise ValueError("H 必须在 1~1000 之间")
    lc, sig = _lc_sigma(period, market)
    p0 = float(np.exp(lc[i1, j]))
    sv = float(sig[i1, j])
    zt = z_table(period, H, market)
    zmap = {q["k"]: q for q in zt["z"]}
    pts = []
    for k in range(1, H + 1):
        q = zmap.get(k) or {"z_lo": -1.2816, "z_hi": 1.2816}
        s = sv * np.sqrt(k)
        pts.append({"step": k,
                    "lo": round(float(p0 * np.exp(q["z_lo"] * s)), 2),
                    "hi": round(float(p0 * np.exp(q["z_hi"] * s)), 2),
                    "mid": round(p0, 2)})
    return {"period": period, "code": code, "as_of_index": int(i1),
            "as_of": p.dates[i1], "price": round(p0, 2),
            "sigma_pct": round(sv * 100, 2), "horizon": int(H),
            "nominal_cov": config.NOMINAL_COV,
            "measured_cov_pct": zt.get("coverage", {}).get("fold_mean"),
            "points": pts}


# ------------------------------------------------------------------ 紫线
def _cap_steps(logr: np.ndarray, sigma: float, cap: float = config.STEP_CAP):
    """把相邻两期的对数增量夹到 ±cap·σ（迭代摊回、保住终点）。返回 (新路径, 夹了几期)。"""
    if logr.size == 0 or sigma <= 0:
        return logr, 0
    capv = cap * sigma
    d = np.diff(np.concatenate([[0.0], logr]))
    n_hit = int(np.sum(np.abs(d) > capv + 1e-12))
    if n_hit == 0:
        return logr, 0
    target = float(logr[-1])
    for _ in range(30):
        d = np.clip(d, -capv, capv)
        gap = d.sum() - target
        if abs(gap) < 1e-12:
            break
        d = np.clip(d - gap / len(d), -capv, capv)
    return np.cumsum(d), n_hit


def path(period: str, code: str, i1: int, L: int, H: int, k_scen: int = 30,
         market: str = "cn", kept_refs: list[tuple] | None = None) -> dict:
    p = load_panel(period, market)
    j = p.pos.get(code)
    if j is None:
        raise ValueError(f"面板里没有 {code}")
    if not (0 <= i1 < p.T):
        raise ValueError("as_of 越界")
    if H < 1 or H > 1000:
        raise ValueError("H 必须在 1~1000 之间")
    if L < 2 or L > 2000:
        raise ValueError("L 必须在 2~2000 之间")
    lc, sig = _lc_sigma(period, market)
    p0 = float(np.exp(lc[i1, j]))
    sv = float(sig[i1, j])
    if kept_refs is None:
        from .analog import searcher
        sr = searcher(period, market).search(code, i1, L, H, top=k_scen)
        kept = [(market, s, t, j) for s, t, j in (sr.get("kept") or [])]
    else:
        kept = kept_refs
    if not kept:
        return {"available": False, "reason": "没有可用的历史相似片段"}
    paths = []
    from .analog import searcher
    for mk, s, t, jj in kept[:k_scen]:
        lc_i = lc if mk == market else searcher(period, mk).logC
        fwd = lc_i[t + 1:t + 1 + H, jj].astype(np.float64) - float(lc_i[t, jj])
        if fwd.size == H and np.all(np.isfinite(fwd)):
            paths.append(fwd)
    if not paths:
        return {"available": False, "reason": "相似片段后面不足 H 期"}
    M = np.stack(paths)                              # (K, H)
    K = M.shape[0]
    # medoid：到其它所有路径平方距离之和最小
    d2 = ((M[:, None, :] - M[None, :, :]) ** 2).sum(axis=2)
    mi = int(np.argmin(d2.sum(axis=1)))
    main, n_hit = _cap_steps(M[mi], sv)
    alts = []
    if K >= 4:
        order = np.argsort(M[:, -1])
        for q in (0.15, 0.5, 0.85):
            idx = int(order[min(K - 1, max(0, round(q * (K - 1))))])
            if idx == mi:
                idx = int(order[(list(order).index(idx) + 1) % K])
            a, _ = _cap_steps(M[idx], sv)
            alts.append(a)
    def to_pts(arr):
        return [{"step": k + 1, "price": round(float(p0 * np.exp(arr[k])), 2)}
                for k in range(len(arr))]
    return {
        "available": True, "period": period, "code": code,
        "as_of": p.dates[i1], "price": round(p0, 2), "horizon": int(H),
        "sigma_pct": round(sv * 100, 2),
        "n_scen": int(K), "medoid_index": mi,
        "step_cap_sigma": config.STEP_CAP, "step_capped": int(n_hit),
        "main": to_pts(main),
        "alts": [to_pts(a) for a in alts],
        "scen_ends_pct": [round(float(np.exp(m[-1]) - 1) * 100, 1) for m in M],
    }

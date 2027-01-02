# -*- coding: utf-8 -*-
"""P1 市场状态（Market Regime）四个维度的历史有效性验证 —— 可复现实验脚本。

只做研究与验证，不改生产页面、不产出预测/信号。

    python scripts/validate_regime.py               # 跑全部检验，约 45 秒
        → data/regime_validation/results.json（全部结果）与 docs/regime-validation-details.csv（288 条明细）

设计要点（详见 docs/regime-validation.md）：
  · 全部特征只用 T 日收盘及之前已经可见的数据；ETF 份额按「公布日晚于 T 日收盘」处理，
    信号日 T（份额数据日）→ 最早 T+1 收盘执行，与前三个维度统一（都 T+1 收盘入场）。
  · 时间顺序切分：训练 2019-01-02..2023-12-29（ETF 2021-12-27 起），测试 2024-01-02..2026-12-30。
  · 未来 5 / 20 / 60 交易日；块状 Bootstrap；按年份 / 市场阶段分层；BH-FDR 多重检验校正。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ssim import panel as panel_mod  # noqa: E402

DATA = ROOT / "data"
TODAY_DATA = ROOT / "today" / "data"
OUT_DIR = DATA / "regime_validation"

CORE_POOL = ["510300", "510310", "510330", "159919", "510050",
             "510500", "159915", "588000"]
HS300_POOL = ["510300", "510310", "510330", "159919"]

HORIZONS = (5, 20, 60)
TRAIN_END = "2023-12-29"
TEST_START = "2024-01-02"


# --------------------------------------------------------------------------- #
# 1) 特征（全部因果：值只依赖 ≤ T 的数据）
# --------------------------------------------------------------------------- #
def _limit_thresholds(codes: list[str], names: list[str]) -> np.ndarray:
    """涨跌停阈值。注意：names 是面板**当前**名称快照（data/universe.json 只有 code/name，
    无历史名称可用）——ST/新股判定按当前名称近似整段历史，历史曾 ST/摘帽、曾为新股的
    股票存在口径误差（b_limit_net 特征受影响）。"""
    th = np.full(len(codes), 9.8)
    for i, (c, n) in enumerate(zip(codes, names)):
        code = c[-6:]
        nm = str(n).upper()
        if nm.startswith(("N", "C")) and len(nm) >= 2:
            th[i] = np.nan
        elif code.startswith(("30", "68")):
            th[i] = 19.5
        elif code.startswith(("43", "83", "87", "92", "82")):
            th[i] = 29.5
        elif "ST" in nm:
            th[i] = 4.9
    return th


def _rolling_vol(lr: np.ndarray, w: int) -> np.ndarray:
    """lr[i] = 第 i 日对数收益；返回对齐到 i 的 w 日年化波动（%）。"""
    s = pd.Series(lr)
    return (s.rolling(w).std(ddof=1) * np.sqrt(252.0) * 100.0).to_numpy()


def _industry_daily_returns(R: np.ndarray, codes: list[str], sw1: dict) -> tuple[np.ndarray, list[str]]:
    names = sorted({sw1[c[-6:]] for c in codes if c[-6:] in sw1})
    idx = {n: i for i, n in enumerate(names)}
    G = np.zeros((len(codes), len(names)), dtype=np.float64)
    for j, c in enumerate(codes):
        s = sw1.get(c[-6:])
        if s:
            G[j, idx[s]] = 1.0
    fin = np.isfinite(R)
    Rf = np.where(fin, R, 0.0)
    cnt = fin.astype(np.float64) @ G
    sm = Rf @ G
    with np.errstate(invalid="ignore", divide="ignore"):
        IR = np.where(cnt > 0, sm / cnt, np.nan)
    return IR, names


def build_features(p=None) -> dict:
    """返回 {"dates", "features": {name: 1d array}, "targets": {...}, "meta": {...}}。

    传入 p（ssim.panel.Panel 或带 dates/C/codes/names/mkt 的对象）可做截断因果检验。
    """
    if p is None:
        p = panel_mod.load("d", "cn")
    dates = list(p.dates)
    T, N = p.C.shape
    C = p.C.astype(np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        R = C / np.vstack([np.full((1, N), np.nan), C[:-1]]) - 1.0
    R[~np.isfinite(R)] = np.nan
    fin = np.isfinite(R)
    nfin = fin.sum(axis=1).astype(float)
    mkt = np.asarray(p.mkt, dtype=np.float64)

    F: dict[str, np.ndarray] = {}

    # ---------------- 市场广度 ----------------
    F["b_up_ratio"] = np.where(nfin > 0, (R > 0).sum(axis=1) / nfin * 100.0, np.nan)
    with np.errstate(all="ignore"):
        F["b_median_pct"] = np.nanmedian(R, axis=1) * 100.0

    def upk(k: int) -> np.ndarray:
        out = np.full(T, np.nan)
        a, b = C[:-k], C[k:]
        ok = np.isfinite(a) & np.isfinite(b) & (a > 0)
        cnt = ok.sum(axis=1)
        v = np.where(ok, b / np.where(ok, a, 1.0) - 1.0, np.nan)
        with np.errstate(all="ignore"):
            out[k:] = np.where(cnt > 0, np.nansum(v > 0, axis=1) / np.maximum(cnt, 1) * 100.0,
                               np.nan)
        return out

    F["b_up5"] = upk(5)
    F["b_up20"] = upk(20)
    chg5 = np.full(T, np.nan)
    chg5[5:] = F["b_up_ratio"][5:] - F["b_up_ratio"][:-5]
    F["b_up_ratio_chg5"] = chg5                       # 「广度改善」口径 1：上涨占比 5 日变化
    F["b_up5_minus_up20"] = F["b_up5"] - F["b_up20"]  # 「广度改善」口径 2：5 日广度 − 20 日广度

    dfC = pd.DataFrame(C)
    vld = np.isfinite(C).astype(np.int32)
    cnt60 = pd.DataFrame(vld).rolling(60, min_periods=60).sum().to_numpy()
    hi60 = dfC.rolling(60, min_periods=60).max().to_numpy()
    lo60 = dfC.rolling(60, min_periods=60).min().to_numpy()
    ok60 = cnt60 == 60
    with np.errstate(all="ignore"):
        nh = (ok60 & (C >= hi60)).sum(axis=1)
        nl = (ok60 & (C <= lo60)).sum(axis=1)
        nok = ok60.sum(axis=1)
        F["b_nh_net"] = np.where(nok > 0, (nh - nl) / nok * 100.0, np.nan)

    th = _limit_thresholds(list(p.codes), list(p.names))[None, :]
    pct = R * 100.0
    with np.errstate(all="ignore"):
        lu = ((pct >= th)).sum(axis=1)
        ld = ((pct <= -th)).sum(axis=1)
        F["b_limit_net"] = np.where(nfin > 0, (lu - ld) / nfin * 100.0, np.nan)

    # ---------------- 市场波动 ----------------
    lr = np.full(T, np.nan)
    lr[1:] = np.diff(np.log(mkt))
    v20, v60 = _rolling_vol(lr, 20), _rolling_vol(lr, 60)
    F["v_vol20"] = v20
    F["v_vol60"] = v60
    vp = np.full(T, np.nan)
    for t in range(T):
        if not np.isfinite(v20[t]):
            continue
        h = v20[max(0, t - 1250 + 1):t + 1]
        h = h[np.isfinite(h)]
        if len(h):
            vp[t] = np.mean(h <= v20[t]) * 100.0
    F["v_vol_pct"] = vp
    with np.errstate(all="ignore"):
        F["v_vol_ratio"] = v20 / v60
    chg = np.full(T, np.nan)
    chg[5:] = v20[5:] - v20[:-5]
    F["v_vol_chg5"] = chg

    # ---------------- 行业结构 ----------------
    sw1 = json.loads((TODAY_DATA / "sw1_map.json").read_text(encoding="utf-8"))
    sw1 = sw1.get("map", sw1)
    sw1 = {k[-6:]: (v.get("sw1") if isinstance(v, dict) else None) for k, v in sw1.items()}
    IR, ind_names = _industry_daily_returns(R, list(p.codes), sw1)
    K = IR.shape[1]
    lg = np.log1p(np.clip(IR, -0.9, None))
    IR20 = pd.DataFrame(lg).rolling(20, min_periods=20).sum().to_numpy()
    IR20 = np.expm1(IR20)
    with np.errstate(all="ignore"):
        nval = np.isfinite(IR20).sum(axis=1)
        F["i_up_share"] = np.where(nval > 0, (IR20 > 0).sum(axis=1) / nval * 100.0, np.nan)
        pos = np.clip(IR20, 0.0, None)
        pos = np.where(np.isfinite(IR20), pos, 0.0)
        tot = pos.sum(axis=1)
        srt = np.sort(pos, axis=1)
        with np.errstate(all="ignore"):
            F["i_top3_share"] = np.where(tot > 1e-9, srt[:, -3:].sum(axis=1) / tot * 100.0, np.nan)
            F["i_hhi"] = np.where(tot > 1e-9, ((pos / np.where(tot > 1e-9, tot, 1.0)[:, None]) ** 2).sum(axis=1), np.nan)
        with np.errstate(all="ignore"):
            F["i_disp"] = np.nanstd(IR20, axis=1) * 100.0
    leader = np.argmax(np.where(np.isfinite(IR20), IR20, -1e9), axis=1)
    has = np.isfinite(IR20).any(axis=1)
    dur = np.zeros(T)
    for t in range(1, T):
        if has[t] and has[t - 1] and leader[t] == leader[t - 1]:
            dur[t] = dur[t - 1] + 1
        elif has[t]:
            dur[t] = 1
    F["i_leader_dur"] = np.where(has, dur, np.nan)

    # ---------------- ETF 资金（核心宽基池） ----------------
    sh = pd.read_csv(TODAY_DATA / "share_hist.csv", dtype={"code": str})
    sh["code"] = sh["code"].str.zfill(6)
    w = sh.pivot_table(index="date", columns="code", values="shares_wan", aggfunc="last")
    cl = pd.read_csv(TODAY_DATA / "core_close_hist.csv", dtype={"code": str})
    cl["code"] = cl["code"].str.zfill(6)
    px = cl.pivot_table(index="date", columns="code", values="close", aggfunc="last")
    w = w.reindex(index=dates, columns=CORE_POOL)
    px = px.reindex(index=dates, columns=CORE_POOL)
    total = w.sum(axis=1, min_count=len(CORE_POOL))
    dsh = w.diff()
    money = (dsh * px).sum(axis=1, min_count=len(CORE_POOL)) / 1e4       # 亿元
    F["e_delta_yi"] = money.to_numpy()
    F["e_delta5_yi"] = money.rolling(5, min_periods=5).sum().to_numpy()
    with np.errstate(all="ignore"):
        F["e_delta5_pct"] = ((total / total.shift(5) - 1.0) * 100.0).to_numpy()
        F["e_delta1_pct"] = ((total / total.shift(1) - 1.0) * 100.0).to_numpy()
    mv = money.to_numpy()
    streak = np.zeros(T)
    for t in range(1, T):
        if not np.isfinite(mv[t]) or mv[t] == 0:
            streak[t] = 0
        elif np.isfinite(mv[t - 1]) and np.sign(mv[t]) == np.sign(mv[t - 1]) and mv[t - 1] != 0:
            streak[t] = streak[t - 1] + np.sign(mv[t]) if streak[t - 1] != 0 else np.sign(mv[t])
        else:
            streak[t] = np.sign(mv[t])
    streak = np.where(np.isfinite(mv), streak, np.nan)
    F["e_streak"] = streak
    hs_money = (dsh[HS300_POOL] * px[HS300_POOL]).sum(axis=1, min_count=len(HS300_POOL)) / 1e4
    F["e_hs300_delta5_yi"] = hs_money.rolling(5, min_periods=5).sum().to_numpy()

    # ---------------- 目标：未来 5/20/60 日（T+1 收盘入场） ----------------
    Y: dict[str, np.ndarray] = {}

    def fwd(idx: np.ndarray, h: int) -> np.ndarray:
        out = np.full(T, np.nan)
        e = 1 + h
        # t -> 入场 idx[t+1], 出场 idx[t+1+h]
        a = idx[1:T - h]
        b = idx[1 + h:T]
        out[:T - h - 1] = b / a - 1.0
        return out

    for h in HORIZONS:
        Y[f"ret{h}"] = fwd(mkt, h) * 100.0
        # 最大回撤（相对入场点）：min_{k=1..h} P[t+1+k]/P[t+1]-1
        mdd = np.full(T, np.nan)
        for t in range(T - h - 1):
            base = mkt[t + 1]
            mdd[t] = (np.min(mkt[t + 2:t + 2 + h]) / base - 1.0) * 100.0
        Y[f"mdd{h}"] = mdd
        # 未来已实现波动（年化 %），lr 对齐到日 i 的收益
        fv = np.full(T, np.nan)
        for t in range(T - h - 1):
            seg = lr[t + 2:t + 2 + h]
            if len(seg) == h:
                fv[t] = np.std(seg, ddof=1) * np.sqrt(252.0) * 100.0
        Y[f"fvol{h}"] = fv
        # 行业轮动：过去 20 日行业排名 与 未来 h 日行业收益排名 的秩相关（取 1-corr）
        S = np.nancumsum(np.where(np.isfinite(lg), lg, 0.0), axis=0)
        rot = np.full(T, np.nan)
        for t in range(30, T - h - 1):
            a = IR20[t]
            fw = np.expm1(S[t + 1 + h] - S[t + 1])
            ok = np.isfinite(a) & np.isfinite(fw)
            if ok.sum() >= 10:
                ra = pd.Series(a[ok]).rank().to_numpy()
                rb = pd.Series(fw[ok]).rank().to_numpy()
                c = np.corrcoef(ra, rb)[0, 1]
                rot[t] = 1.0 - c
        Y[f"rot{h}"] = rot

    # ---------------- 其他基准：上证指数 / 沪深300ETF ----------------
    ix = pd.read_csv(TODAY_DATA / "index_hist.csv")
    sh_idx = ix.set_index("date")["close"].reindex(dates).to_numpy(dtype=np.float64)
    hs = px["510300"].to_numpy(dtype=np.float64)
    for nm, arr in (("sh", sh_idx), ("hs300", hs)):
        for h in HORIZONS:
            Y[f"ret{h}_{nm}"] = fwd(arr, h) * 100.0
            mdd = np.full(T, np.nan)
            for t in range(T - h - 1):
                mdd[t] = (np.nanmin(arr[t + 2:t + 2 + h]) / arr[t + 1] - 1.0) * 100.0
            Y[f"mdd{h}_{nm}"] = mdd

    meta = {
        "panel": "data/panels/panel_d.npz",
        "start": dates[0], "end": dates[-1], "n_days": T, "n_stocks": N,
        "n_industries": K,
        "limit_threshold_caveat": "涨跌停/新股判定按当前名称近似整段历史（无历史名称数据），历史曾ST/摘帽存在口径误差",
        "phase_caveat": "市场阶段三分位用全样本分位切分（描述性口径，非样本外规则）",
        "etf_start": str(pd.Series(w.index[w.notna().all(axis=1)]).min()),
        "etf_end": str(pd.Series(w.index[w.notna().all(axis=1)]).max()),
        "etf_n_days": int(w.notna().all(axis=1).sum()),
    }
    return {"dates": dates, "features": F, "targets": Y, "meta": meta,
            "industry_names": ind_names}


# --------------------------------------------------------------------------- #
# 2) 统计工具
# --------------------------------------------------------------------------- #
from scipy.stats import norm, rankdata  # noqa: E402

TARGETS = ("ret", "mdd", "fvol", "rot")
TARGET_LABEL = {"ret": "未来收益", "mdd": "未来最大回撤", "fvol": "未来已实现波动",
                "rot": "行业轮动(1−秩相关)"}
FEATURE_SPEC = {
    "b_up_ratio": ("breadth", "上涨家数占比"),
    "b_median_pct": ("breadth", "涨跌幅中位数"),
    "b_up5": ("breadth", "5日广度"),
    "b_up20": ("breadth", "20日广度"),
    "b_nh_net": ("breadth", "60日净新高占比"),
    "b_limit_net": ("breadth", "涨跌停净家数占比"),
    "b_up_ratio_chg5": ("breadth", "上涨占比5日变化(广度改善)"),
    "b_up5_minus_up20": ("breadth", "5日−20日广度差(广度改善)"),
    "v_vol20": ("vol", "20日年化实际波动"),
    "v_vol60": ("vol", "60日年化实际波动"),
    "v_vol_pct": ("vol", "20日波动5年分位"),
    "v_vol_ratio": ("vol", "20/60日波动比"),
    "v_vol_chg5": ("vol", "20日波动5日变化"),
    "i_up_share": ("industry", "行业20日上涨占比"),
    "i_top3_share": ("industry", "行业集中度(top3份额)"),
    "i_hhi": ("industry", "行业集中度(HHI)"),
    "i_disp": ("industry", "行业收益离散度"),
    "i_leader_dur": ("industry", "领涨持续天数"),
    "e_delta_yi": ("etf", "当日核心池净申购(亿)"),
    "e_delta5_yi": ("etf", "近5日核心池净申购(亿)"),
    "e_delta5_pct": ("etf", "近5日份额变化%"),
    "e_delta1_pct": ("etf", "当日份额变化%"),
    "e_streak": ("etf", "连续净申购天数(带符号)"),
    "e_hs300_delta5_yi": ("etf", "近5日沪深300池净申购(亿)"),
}


def circular_block_idx(n: int, block: int, reps: int, rng) -> np.ndarray:
    """循环块状 Bootstrap 下标 (reps, n)。"""
    nb = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(reps, nb))
    off = np.arange(block)
    idx = (starts[:, :, None] + off[None, None, :]) % n
    return idx.reshape(reps, nb * block)[:, :n]


def _row_corr(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    den = np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
    return (a * b).sum(axis=1) / np.where(den > 0, den, np.nan)


def spearman(x: np.ndarray, y: np.ndarray) -> tuple[float, int]:
    ok = np.isfinite(x) & np.isfinite(y)
    n = int(ok.sum())
    if n < 100:
        return float("nan"), n
    rx = rankdata(x[ok])
    ry = rankdata(y[ok])
    return float(np.corrcoef(rx, ry)[0, 1]), n


def ic_boot(x: np.ndarray, y: np.ndarray, block: int, reps: int, rng) -> dict | None:
    """Spearman IC + 块状 bootstrap 95% CI、se、双侧 p。"""
    ok = np.isfinite(x) & np.isfinite(y)
    n = int(ok.sum())
    if n < 200:
        return None
    rx = rankdata(x[ok]).astype(np.float64)
    ry = rankdata(y[ok]).astype(np.float64)
    rho = float(np.corrcoef(rx, ry)[0, 1])
    idx = circular_block_idx(n, block, reps, rng)
    rb = _row_corr(rx[idx], ry[idx])
    lo, hi = np.nanpercentile(rb, [2.5, 97.5])
    se = float(np.nanstd(rb, ddof=1))
    p = float(2 * norm.sf(abs(rho) / se)) if se > 0 else float("nan")
    return {"n": n, "ic": rho, "ci_lo": float(lo), "ci_hi": float(hi), "se": se, "p": p}


def diff_boot(y: np.ndarray, hi: np.ndarray, lo: np.ndarray, block: int, reps: int,
              rng) -> dict | None:
    """均值差 mean(y|hi) − mean(y|lo) + 块状 bootstrap 95% CI、p。y 已截到评估窗口。"""
    ok = np.isfinite(y) & (hi | lo)
    y2, h2, l2 = y[ok], hi[ok], lo[ok]
    n = int(ok.sum())
    if n < 50 or h2.sum() < 10 or l2.sum() < 10:
        return None
    mh, ml, ma = float(y2[h2].mean()), float(y2[l2].mean()), float(y2.mean())
    stat = mh - ml
    idx = circular_block_idx(n, block, reps, rng)
    yb = y2[idx]
    hb = h2[idx]
    lb = l2[idx]
    hc = hb.sum(axis=1)
    lc = lb.sum(axis=1)
    good = (hc > 0) & (lc > 0)
    statb = (yb * hb).sum(axis=1)[good] / hc[good] - (yb * lb).sum(axis=1)[good] / lc[good]
    if len(statb) < 50:
        return None
    lo_, hi_ = np.nanpercentile(statb, [2.5, 97.5])
    se = float(np.nanstd(statb, ddof=1))
    p = float(2 * norm.sf(abs(stat) / se)) if se > 0 else float("nan")
    return {"n": n, "n_hi": int(h2.sum()), "n_lo": int(l2.sum()),
            "mean_hi": mh, "mean_lo": ml, "mean_all": ma, "spread": stat,
            "ci_lo": float(lo_), "ci_hi": float(hi_), "se": se, "p": p}


def bh_fdr(p: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg q 值。"""
    p = np.asarray(p, dtype=float)
    n = len(p)
    q = np.full(n, np.nan)
    ok = np.isfinite(p)
    if not ok.any():
        return q
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    ranked = pv[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.minimum(ranked, 1.0)
    q[ok] = out
    return q


# --------------------------------------------------------------------------- #
# 3) 全部检验
# --------------------------------------------------------------------------- #
def _test_ic_table(d: dict, reps: int, rng, spec: dict | None = None) -> list[dict]:
    dates = np.asarray(d["dates"])
    tr = dates <= TRAIN_END
    te = dates >= TEST_START
    res = []
    for f in (spec or FEATURE_SPEC):
        x = d["features"][f]
        for h in HORIZONS:
            for tg in TARGETS:
                y = d["targets"][f"{tg}{h}"]
                r = ic_boot(x, y, max(20, h), reps, rng)
                if r is None:
                    continue
                r.update({"feature": f, "horizon": h, "target": tg,
                          "ic_train": spearman(x[tr], y[tr])[0],
                          "ic_test": spearman(x[te], y[te])[0]})
                res.append(r)
    q = bh_fdr(np.array([r["p"] for r in res]))
    for r, qq in zip(res, q):
        r["q"] = float(qq)
    return res


def _test_oos_table(d: dict, reps: int, rng, spec: dict | None = None) -> list[dict]:
    """训练期冻结 20/80 分位阈值 → 测试期 高−低 均值差。"""
    dates = np.asarray(d["dates"])
    tr = dates <= TRAIN_END
    te = dates >= TEST_START
    res = []
    for f in (spec or FEATURE_SPEC):
        x = d["features"][f]
        xt = x[tr & np.isfinite(x)]
        if len(xt) < 100:
            continue
        qlo, qhi = np.quantile(xt, [0.2, 0.8])
        for h in HORIZONS:
            for tg in TARGETS:
                y = d["targets"][f"{tg}{h}"]
                m = te & np.isfinite(y)
                hi = m & (x >= qhi)
                lo = m & (x <= qlo)
                if qlo >= qhi:                       # 离散特征：退化为严格不等
                    hi = m & (x > qhi)
                    lo = m & (x < qlo)
                r = diff_boot(y[m], hi[m], lo[m], max(20, h), reps, rng)
                if r is None:
                    continue
                r.update({"feature": f, "horizon": h, "target": tg})
                res.append(r)
    q = bh_fdr(np.array([r["p"] for r in res]))
    for r, qq in zip(res, q):
        r["q"] = float(qq)
    return res


def _expanding_state(x: np.ndarray, prob: float = 0.8) -> tuple[np.ndarray, np.ndarray]:
    """扩展窗口分位（含当日）：pct = 当前值在「历史至今」中的分位。"""
    s = pd.Series(x)
    pct = s.expanding(min_periods=252).rank(pct=True).to_numpy()
    return pct >= prob, pct <= 1 - prob


def _test_expanding_table(d: dict, reps: int, rng, spec: dict | None = None) -> list[dict]:
    """扩展窗口样本外：每日只用截至当日的历史定分位，看之后 h 日结果。"""
    res = []
    for f in (spec or FEATURE_SPEC):
        hi_all, lo_all = _expanding_state(d["features"][f])
        for h in HORIZONS:
            for tg in TARGETS:
                y = d["targets"][f"{tg}{h}"]
                r = diff_boot(y, hi_all, lo_all, max(20, h), reps, rng)
                if r is None:
                    continue
                r.update({"feature": f, "horizon": h, "target": tg})
                res.append(r)
    q = bh_fdr(np.array([r["p"] for r in res]))
    for r, qq in zip(res, q):
        r["q"] = float(qq)
    return res


def _stability(d: dict, spec: dict | None = None) -> dict:
    """年度/市场阶段稳定性。口径说明：市场阶段的三分位阈值用**全样本**（含测试期）
    收益分位切分，属描述性分层，不是可交易的样本外规则。"""
    dates = np.asarray(d["dates"])
    years = np.array([s[:4] for s in dates])
    spec = spec or FEATURE_SPEC
    out = {"yearly": {}, "year_sign": {}, "phase": {}, "phase_def": {}}
    for f in spec:
        x = d["features"][f]
        out["yearly"][f] = {}
        for h in HORIZONS:
            for tg in TARGETS:
                y = d["targets"][f"{tg}{h}"]
                yr = {}
                for yy in sorted(set(years)):
                    m = years == yy
                    r, n = spearman(x[m], y[m])
                    if np.isfinite(r):
                        yr[yy] = round(float(r), 3)
                out["yearly"][f][f"{tg}{h}"] = yr
                vals = [v for v in yr.values() if abs(v) > 0.0001]
                if vals:
                    pos = sum(1 for v in vals if v > 0)
                    out["year_sign"][f"{f}:{tg}{h}"] = {
                        "pos": pos, "n": len(vals),
                        "consistency": round(max(pos, len(vals) - pos) / len(vals), 2)}
    # 市场阶段：等权指数过去 120 日收益的三分位
    p = panel_mod.load("d", "cn")
    mkt = np.asarray(p.mkt, dtype=np.float64)
    r120 = np.full(len(mkt), np.nan)
    r120[120:] = mkt[120:] / mkt[:-120] - 1.0
    v = r120[np.isfinite(r120)]
    q = np.quantile(v, [1 / 3, 2 / 3])
    phase = np.where(r120 <= q[0], "下行", np.where(r120 >= q[1], "上行", "震荡"))
    out["phase_def"] = {"type": "等权全市场指数过去120交易日收益三分位",
                        "q_down": float(q[0]), "q_up": float(q[1]),
                        "counts": {k: int((phase == k).sum()) for k in ("下行", "震荡", "上行")}}
    for f in spec:
        x = d["features"][f]
        out["phase"][f] = {}
        for h in HORIZONS:
            out["phase"][f][str(h)] = {}
            for tg in TARGETS:
                y = d["targets"][f"{tg}{h}"]
                out["phase"][f][str(h)][tg] = {
                    k: round(float(spearman(x[phase == k], y[phase == k])[0]), 3)
                    for k in ("下行", "震荡", "上行")}
    return out


# --------------------------------------------------------------------------- #
# 4) 四维组合
# --------------------------------------------------------------------------- #
COMBO_SPEC = {
    "c_theory": ("combo", "四维合成（理论方向：广度+，波动−，行业+，ETF+）"),
    "c_theory_yi": ("combo", "四维合成（ETF 用亿元口径）"),
    "c_price3": ("combo", "三维合成（不含 ETF）"),
    "c_vol_only": ("combo", "仅波动分位（反向）——单维对照"),
}


def _expand_z(x: np.ndarray, min_obs: int = 60) -> np.ndarray:
    """扩展窗口 z 分数：只用 t 之前的数据估均值/标准差（shift(1)）。"""
    s = pd.Series(x)
    mu = s.shift(1).expanding(min_periods=min_obs).mean()
    sd = s.shift(1).expanding(min_periods=min_obs).std()
    return ((s - mu) / sd).to_numpy()


def add_combos(d: dict) -> None:
    F = d["features"]
    z = {k: _expand_z(F[k]) for k in
         ("b_up20", "v_vol_pct", "i_up_share", "e_delta5_pct", "e_delta5_yi")}
    c = {}
    c["c_theory"] = pd.concat([
        pd.Series(z["b_up20"]), pd.Series(-z["v_vol_pct"]),
        pd.Series(z["i_up_share"]), pd.Series(z["e_delta5_pct"])], axis=1).mean(axis=1).to_numpy()
    c["c_theory_yi"] = pd.concat([
        pd.Series(z["b_up20"]), pd.Series(-z["v_vol_pct"]),
        pd.Series(z["i_up_share"]), pd.Series(z["e_delta5_yi"])], axis=1).mean(axis=1).to_numpy()
    c["c_price3"] = pd.concat([
        pd.Series(z["b_up20"]), pd.Series(-z["v_vol_pct"]),
        pd.Series(z["i_up_share"])], axis=1).mean(axis=1).to_numpy()
    c["c_vol_only"] = -z["v_vol_pct"]
    F.update(c)


# --------------------------------------------------------------------------- #
# 5) 五档分组（训练期阈值 → 测试期）
# --------------------------------------------------------------------------- #
def _quintile_table(d: dict) -> list[dict]:
    dates = np.asarray(d["dates"])
    tr = dates <= TRAIN_END
    te = dates >= TEST_START
    out = []
    for f in FEATURE_SPEC:
        x = d["features"][f]
        xt = x[tr & np.isfinite(x)]
        if len(xt) < 100:
            continue
        cuts = np.quantile(xt, [0.2, 0.4, 0.6, 0.8])
        for h in HORIZONS:
            for tg in ("ret", "mdd", "fvol"):
                y = d["targets"][f"{tg}{h}"]
                m = te & np.isfinite(y)
                if m.sum() < 100:
                    continue
                b = np.digitize(x[m], cuts)
                out.append({
                    "feature": f, "horizon": h, "target": tg,
                    "means": [round(float(y[m][b == i].mean()), 2) if (b == i).sum() else None
                              for i in range(5)],
                    "ns": [int((b == i).sum()) for i in range(5)],
                    "mean_all": round(float(y[m].mean()), 2),
                })
    return out


# --------------------------------------------------------------------------- #
# 6) 汇总：通过标准
# --------------------------------------------------------------------------- #
PASS_RULE = ("全样本 IC 的块状 bootstrap 95%CI 不含 0 且 BH q<0.05；训练/测试 IC 同号；"
             "固定切分测试期高−低差 95%CI 不含 0 且 BH q<0.05；"
             "扩展窗口高−低差 95%CI 不含 0 且 BH q<0.05 且与全样本 IC 同号；"
             "年度 IC 与全样本同号率≥75% 且市场阶段 IC 三档均与全样本同号")


def _merge(ic: list[dict], oos: list[dict], exp: list[dict], st: dict) -> list[dict]:
    k = ("feature", "horizon", "target")
    di = {tuple(r[x] for x in k): r for r in ic}
    do = {tuple(r[x] for x in k): r for r in oos}
    de = {tuple(r[x] for x in k): r for r in exp}
    rows = []
    for key in di:
        a = di[key]
        b = do.get(key)
        c = de.get(key)
        if b is None or c is None:
            continue
        f, h, tg = key
        ys = st["year_sign"].get(f"{f}:{tg}{h}", {})
        ph = st["phase"].get(f, {}).get(str(h), {}).get(tg, {})
        ph_v = [v for v in ph.values() if v is not None]
        sgn = float(np.sign(a["ic"]))
        phase_same = len(ph_v) == 3 and all(v * sgn > 0 for v in ph_v)
        row = {
            "feature": f, "horizon": h, "target": tg,
            "ic": a["ic"], "ic_lo": a["ci_lo"], "ic_hi": a["ci_hi"], "ic_q": a["q"],
            "ic_train": a["ic_train"], "ic_test": a["ic_test"],
            "oos_spread": b["spread"], "oos_lo": b["ci_lo"], "oos_hi": b["ci_hi"], "oos_q": b["q"],
            "exp_spread": c["spread"], "exp_lo": c["ci_lo"], "exp_hi": c["ci_hi"], "exp_q": c["q"],
            "year_cons": ys.get("consistency"), "phase_same": phase_same,
            "phase_ic": ph,
        }
        if ys:
            same = ys["pos"] if sgn > 0 else ys["n"] - ys["pos"]
            row["year_same"] = round(same / ys["n"], 2)
        else:
            row["year_same"] = None
        row["p1"] = (row["ic_q"] < 0.05) and (row["ic_lo"] * row["ic_hi"] > 0)
        row["p2"] = np.sign(row["ic_train"]) == np.sign(row["ic_test"])
        row["p3"] = (row["oos_q"] < 0.05) and (row["oos_lo"] * row["oos_hi"] > 0)
        row["p4"] = (row["exp_q"] < 0.05) and (row["exp_lo"] * row["exp_hi"] > 0) \
            and (np.sign(row["exp_spread"]) == np.sign(row["ic"]))
        row["p5"] = (row["year_same"] is not None and row["year_same"] >= 0.75) and phase_same
        row["passed"] = all(row[k] for k in ("p1", "p2", "p3", "p4", "p5"))
        rows.append(row)
    return rows


def main(reps: int = 2000, seed: int = 20261230) -> dict:
    t0 = time.time()
    d = build_features()
    rng = np.random.default_rng(seed)

    ic = _test_ic_table(d, reps, rng)
    oos = _test_oos_table(d, reps, rng)
    exp = _test_expanding_table(d, reps, rng)
    st = _stability(d)

    d2 = {"dates": d["dates"], "features": dict(d["features"]), "targets": d["targets"],
          "meta": d["meta"]}
    add_combos(d2)
    icc = _test_ic_table(d2, reps, rng, COMBO_SPEC)
    oosc = _test_oos_table(d2, reps, rng, COMBO_SPEC)
    expc = _test_expanding_table(d2, reps, rng, COMBO_SPEC)
    stc = _stability(d2, COMBO_SPEC)
    stub = {kk: {f: v for f, v in vv.items() if f in COMBO_SPEC} for kk, vv in stc.items()
            if kk in ("yearly", "year_sign", "phase")}
    stub["phase_def"] = stc["phase_def"]

    rows = _merge(ic, oos, exp, st)
    rows_c = _merge(icc, oosc, expc, stub)
    q = _quintile_table(d)

    rep = ["b_up20", "v_vol_pct", "i_up_share", "i_disp", "i_leader_dur",
           "e_delta5_pct", "e_streak"]
    cdf = pd.DataFrame({k: d["features"][k] for k in rep}).corr(method="spearman")
    feature_corr = {a: {b: round(float(cdf.loc[a, b]), 2) for b in rep} for a in rep}
    mono = ["b_up20", "v_vol_pct", "i_up_share", "e_delta5_pct", "c_theory"]
    cdf2 = pd.DataFrame({k: d2["features"][k] for k in mono}).corr(method="spearman")
    combo_corr = {a: {b: round(float(cdf2.loc[a, b]), 2) for b in mono} for a in mono}

    # ---- 补充：年度内去均值相关（Simpson 检查） + e_streak 事件研究 ----
    yr = np.array([s[:4] for s in np.asarray(d["dates"])])
    extra = {"within_year_demeaned": {}, "streak_event": {}}
    for f, tg in (("v_vol20", "fvol20"), ("v_vol_pct", "fvol20"), ("v_vol60", "fvol20"),
                  ("i_leader_dur", "rot60")):
        x = d["features"][f]
        y = d["targets"][tg]
        ok = np.isfinite(x) & np.isfinite(y)
        xd = x.copy()
        yd = y.copy()
        for yy in set(yr):
            m = ok & (yr == yy)
            if m.sum() > 10:
                xd[m] = x[m] - x[m].mean()
                yd[m] = y[m] - y[m].mean()
        r_p = float(np.corrcoef(xd[ok], yd[ok])[0, 1])
        r_s = float(pd.Series(xd[ok]).corr(pd.Series(yd[ok]), method="spearman"))
        extra["within_year_demeaned"][f"{f}:{tg}"] = {"pearson": round(r_p, 3), "spearman": round(r_s, 3)}
    for thr in (3, 4):
        for yy in sorted(set(yr)):
            m = (d["features"]["e_streak"] >= thr) & (yr == yy) & np.isfinite(d["targets"]["ret60"])
            mb = (yr == yy) & np.isfinite(d["targets"]["ret60"])
            if m.sum() >= 5 and mb.sum() >= 20:
                extra["streak_event"][f"streak>={thr}:{yy}"] = {
                    "n": int(m.sum()), "ret60_hi": round(float(d["targets"]["ret60"][m].mean()), 2),
                    "ret60_all": round(float(d["targets"]["ret60"][mb].mean()), 2)}

    res = {
        "meta": d["meta"],
        "design": {
            "train_end": TRAIN_END, "test_start": TEST_START,
            "horizons": list(HORIZONS), "targets": list(TARGETS),
            "bootstrap": {"type": "circular block bootstrap", "reps": reps, "seed": seed,
                          "block": "max(20, h) 个交易日"},
            "entry_lag": "信号日 T 收盘 → T+1 收盘入场（ETF 份额 T 日盘后公布，同日收盘前不可用）",
            "fdr": f"Benjamini-Hochberg，家族={len(FEATURE_SPEC) * len(HORIZONS) * len(TARGETS)} 个"
                   f"（{len(FEATURE_SPEC)} 特征×3 期限×4 目标）",
            "quintile": "训练期 20/40/60/80 分位切 5 档，测试期算均值",
        },
        "ic": ic, "oos": oos, "expanding": exp, "stability": st,
        "combo_ic": icc, "combo_oos": oosc, "combo_expanding": expc, "combo_stability": stc,
        "quintile": q, "screen": rows, "screen_combo": rows_c, "pass_rule": PASS_RULE,
        "feature_corr": feature_corr, "combo_corr": combo_corr, "extra": extra,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "results.json").write_text(
        json.dumps(res, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)),
        encoding="utf-8")
    det = pd.DataFrame(rows)
    det.insert(0, "dim", det["feature"].map(lambda x: FEATURE_SPEC[x][0]))
    cols = ["dim", "feature", "horizon", "target", "ic", "ic_lo", "ic_hi", "ic_q",
            "ic_train", "ic_test", "oos_spread", "oos_lo", "oos_hi", "oos_q",
            "exp_spread", "exp_lo", "exp_hi", "exp_q", "year_same", "phase_same", "passed"]
    det[cols].to_csv(ROOT / "docs" / "regime-validation-details.csv", index=False,
                     encoding="utf-8", float_format="%.4g")

    # ---- 控制台摘要 ----
    print(f"[done] {time.time() - t0:.0f}s  ->  {OUT_DIR / 'results.json'}")
    print("口径说明：涨跌停/新股按当前名称近似（历史曾ST/摘帽有误差）；市场阶段三分位为全样本描述性口径")
    print("通过全部 5 条的（特征×期限×目标）:")
    for r in rows:
        if r["passed"]:
            print(f"  {r['feature']:16s} h={r['horizon']:<2} {r['target']:5s} "
                  f"IC={r['ic']:+.3f} [{r['ic_lo']:+.3f},{r['ic_hi']:+.3f}] q={r['ic_q']:.3g} "
                  f"OOS={r['oos_spread']:+.2f} [{r['oos_lo']:+.2f},{r['oos_hi']:+.2f}] "
                  f"EXP={r['exp_spread']:+.2f} year_same={r['year_same']} phase_same={r['phase_same']}")
    print("\n未通过但 IC 显著 (q<0.05) 的:")
    for r in rows:
        if r["p1"] and not r["passed"]:
            print(f"  {r['feature']:16s} h={r['horizon']:<2} {r['target']:5s} IC={r['ic']:+.3f} "
                  f"q={r['ic_q']:.3g} OOSq={r['oos_q']:.3g} EXPq={r['exp_q']:.3g} "
                  f"year_same={r['year_same']} phase_same={r['phase_same']}")
    print("\n组合:")
    for r in rows_c:
        print(f"  {r['feature']:12s} h={r['horizon']:<2} {r['target']:5s} IC={r['ic']:+.3f} "
              f"[{r['ic_lo']:+.3f},{r['ic_hi']:+.3f}] q={r['ic_q']:.3g} test={r['ic_test']:+.3f} "
              f"OOS={r['oos_spread']:+.2f} q={r['oos_q']:.3g}")
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

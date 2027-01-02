# -*- coding: utf-8 -*-
"""把 `data/raw/daily.pkl` 整理成 日 / 周 / 月 三个面板（numpy 矩阵），外加等权全市场指数。

面板（`data/panels/panel_<p>.npz`）：
    dates  str   (T,)     该周期每根 K 线的日期（周/月取该段最后一个交易日）
    codes  str   (N,)     sh600519 / sz300979 ...
    names  str   (N,)
    O,H,L,C,V  float32 (T,N)   NaN = 没数据/停牌
    valid  bool  (T,N)    = isfinite(C)
    mkt    float32 (T,)   等权全市场指数（起点 1000）
    partial_last bool     最后一根周/月 bar 是否尚未走完（日历判断）

写入为原子操作（tmp + os.replace）；load 按文件签名自动失效，
外部进程重建面板后常驻服务无需重启即可读到新数据。
"""
from __future__ import annotations

import json
import os
import pickle
import threading

import numpy as np
import pandas as pd

from . import config
from . import features

MIN_BARS = 200          # 上市太短（<200 根日线）的不进面板


def raw_path(market: str = "cn"):
    return config.RAW / ("daily.pkl" if market == "cn" else f"daily_{market}.pkl")


def panel_path(period: str, market: str = "cn"):
    name = f"panel_{period}.npz" if market == "cn" else f"panel_{market}_{period}.npz"
    return config.PANELS / name


def feat_path(period: str, market: str = "cn"):
    name = f"feat_{period}.npz" if market == "cn" else f"feat_{market}_{period}.npz"
    return config.PANELS / name


def _read_raw(market: str = "cn") -> dict:
    with open(raw_path(market), "rb") as fh:
        return pickle.load(fh)


def _daily_arrays(raw: dict):
    """对齐到 union 交易日历。返回 dates(list[str]), codes(list[str]), 5 个矩阵。"""
    idates = sorted({int(x) for v in raw.values() for x in v["d"]})
    dates = ["%04d-%02d-%02d" % (x // 10000, x // 100 % 100, x % 100) for x in idates]
    pos = {d: i for i, d in enumerate(idates)}
    codes = sorted(raw.keys())
    T, N = len(dates), len(codes)
    O = np.full((T, N), np.nan, dtype=np.float32)
    H = np.full((T, N), np.nan, dtype=np.float32)
    L = np.full((T, N), np.nan, dtype=np.float32)
    C = np.full((T, N), np.nan, dtype=np.float32)
    V = np.full((T, N), np.nan, dtype=np.float32)
    for j, c in enumerate(codes):
        d = raw[c]["d"]
        v = raw[c]["v"]
        idx = np.array([pos[int(x)] for x in d], dtype=np.int64)
        O[idx, j] = v[:, 0]
        H[idx, j] = v[:, 1]
        L[idx, j] = v[:, 2]
        C[idx, j] = v[:, 3]
        V[idx, j] = v[:, 4]
    return dates, codes, O, H, L, C, V


def _resample(dates: list[str], arr: dict, key: np.ndarray):
    """按 key（周 / 月分组）把 OHLCV 聚合到新周期。key 已按时间升序。"""
    out = {}
    for nm, a in arr.items():
        gb = pd.DataFrame(a).groupby(key, sort=True)
        if nm == "O":
            r = gb.first()
        elif nm == "H":
            r = gb.max()
        elif nm == "L":
            r = gb.min()
        elif nm == "C":
            r = gb.last()
        else:
            r = gb.sum(min_count=1)
        out[nm] = r.to_numpy(dtype=np.float32)
    lab = pd.Series(dates).groupby(key).max().tolist()
    return lab, out


def _last_bar_partial(last_bar: str, daily_last: str, period: str) -> bool:
    """最后一根周/月 bar 是否还没走完。

    以**全市场数据末日**为"现在"（不用机器时钟，数据停更时不会把早已
    走完的 bar 误标半截）：数据末日仍落在该 bar 的日历周/月内，且该
    周/月尚未结束 → partial。
    """
    from datetime import date, timedelta
    y, m, d = (int(x) for x in last_bar.split("-"))
    bar = date(y, m, d)
    y2, m2, d2 = (int(x) for x in daily_last.split("-"))
    now = date(y2, m2, d2)
    if period == "m":
        nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        month_end = nxt - timedelta(days=1)
        return now < month_end and (now.year, now.month) == (y, m)
    sunday = bar + timedelta(days=(6 - bar.weekday()))
    monday = sunday - timedelta(days=6)
    return now < sunday and monday <= now <= sunday


def _market(C: np.ndarray) -> np.ndarray:
    """等权全市场指数（起点 1000）：每日跨股票的收益均值做累加。

    有效样本太少的日子（如单只更新造成的孤儿日期行）不参与大盘：
    门槛 = max(10, 正常日有效数的 10%)，避免 1 只股票决定「全市场」涨跌。
    """
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.log(C[1:] / C[:-1])
    ok = np.isfinite(r)
    cnt = ok.sum(axis=1)
    s = np.where(ok, r, 0.0).sum(axis=1)
    pos = cnt[cnt > 0]
    thresh = max(10, int(np.median(pos) * 0.1)) if pos.size else 1
    rm = np.where(cnt >= thresh, s / np.maximum(cnt, 1), 0.0)
    out = np.empty(len(C), dtype=np.float32)
    out[0] = 1000.0
    out[1:] = 1000.0 * np.exp(np.cumsum(rm))
    return out


def build_all(verbose: bool = True, market: str = "cn") -> None:
    raw = _read_raw(market)
    uni_name = "universe.json" if market == "cn" else f"universe_{market}.json"
    uni = json.loads((config.DATA / uni_name).read_text(encoding="utf-8"))
    name_of = {u["code"]: u["name"] for u in uni}

    dates, codes, O, H, L, C, V = _daily_arrays(raw)
    # 太短的股票剔掉（列裁剪）
    keep = np.isfinite(C).sum(axis=0) >= MIN_BARS
    codes = [c for c, k in zip(codes, keep) if k]
    O, H, L, C, V = (a[:, keep] for a in (O, H, L, C, V))
    names = [name_of.get(c, c) for c in codes]
    if verbose:
        print(f"日线面板 {C.shape[0]} 天 × {C.shape[1]} 只（原始 {keep.size} 只）", flush=True)

    config.PANELS.mkdir(parents=True, exist_ok=True)

    def _atomic_npz(fp, **arrays):
        """tmp + os.replace：并发读不会撞半截 zip，中断不损坏旧文件。"""
        tmp = str(fp) + ".tmp.npz"
        np.savez(tmp, **arrays)
        os.replace(tmp, fp)

    def save(period, dts, o, h, l, c, v, partial=False):
        mkt = _market(c)
        valid = np.isfinite(c)
        _atomic_npz(panel_path(period, market),
                    dates=np.array(dts), codes=np.array(codes), names=np.array(names),
                    O=o, H=h, L=l, C=c, V=v, valid=valid, mkt=mkt,
                    partial_last=np.bool_(partial))
        ch = features.build_channels(c, h, l, v)
        _atomic_npz(feat_path(period, market),
                    vol=ch["vol"], kdj=ch["kdj"], macd=ch["macd"])
        if verbose:
            print(f"  {period}: {len(dts)} × {len(codes)}  -> {panel_path(period, market).name}", flush=True)

    save("d", dates, O, H, L, C, V)

    di = pd.to_datetime(pd.Series(dates))
    for period, fmt in (("w", "%G%V"), ("m", "%Y%m")):
        key = di.dt.strftime(fmt).to_numpy()
        lab, arr = _resample(dates, {"O": O, "H": H, "L": L, "C": C, "V": V}, key)
        save(period, lab, arr["O"], arr["H"], arr["L"], arr["C"], arr["V"],
             partial=_last_bar_partial(lab[-1], dates[-1], period))

    # 重建完成：清掉本进程全部派生缓存（跨进程由 load 的文件签名失效兜底）
    invalidate_caches()


def invalidate_caches() -> None:
    """重建/更新后清掉全部进程内派生缓存（面板、σ、检索器、行业映射）。"""
    load.cache_clear()
    try:
        from .risk import _lc_sigma
        _lc_sigma.cache_clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .analog import searcher
        searcher.cache_clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import industry
        industry._load.cache_clear()
    except Exception:  # noqa: BLE001
        pass


class Panel:
    """一个周期面板的只读视图。"""

    def __init__(self, period: str, market: str = "cn"):
        z = np.load(panel_path(period, market), allow_pickle=False)
        self.period = period
        self.market = market
        self.dates = [str(x) for x in z["dates"]]
        self.codes = [str(x) for x in z["codes"]]
        self.names = [str(x) for x in z["names"]]
        self.O, self.H, self.L, self.C, self.V = z["O"], z["H"], z["L"], z["C"], z["V"]
        self.valid = z["valid"]
        self.mkt = z["mkt"]
        self.partial_last = bool(z["partial_last"]) if "partial_last" in z.files else False
        self.pos = {c: i for i, c in enumerate(self.codes)}
        self.T, self.N = self.C.shape

    def idx_of(self, code: str) -> int | None:
        return self.pos.get(code)

    def price(self, code: str) -> np.ndarray:
        """该股收盘价序列（未上市/停牌为 NaN）。"""
        return self.C[:, self.pos[code]]


_LOAD_CACHE: dict[tuple[str, str], tuple[tuple, Panel]] = {}
_LOAD_LOCK = threading.Lock()


def _panel_sig(period: str, market: str) -> tuple:
    """面板+特征文件签名（mtime_ns, size）：外部进程重建后自动失效。"""
    sig = []
    for fp in (panel_path(period, market), feat_path(period, market)):
        try:
            st = os.stat(fp)
            sig.append((st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append(None)
    return tuple(sig)


def load(period: str, market: str = "cn") -> Panel:
    key = (period, market)
    sig = _panel_sig(period, market)
    with _LOAD_LOCK:
        hit = _LOAD_CACHE.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]
    p = Panel(period, market)   # 大文件加载在锁外，不阻塞其它周期
    with _LOAD_LOCK:
        _LOAD_CACHE[key] = (sig, p)
    return p


def _load_cache_clear() -> None:
    with _LOAD_LOCK:
        _LOAD_CACHE.clear()


load.cache_clear = _load_cache_clear  # type: ignore[attr-defined]  # 兼容旧调用方
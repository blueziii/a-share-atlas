# -*- coding: utf-8 -*-
"""「核对最新数据」：抓一只股票的最新日线 → 和 `data/raw/daily.pkl` 里的比 → 有变化才写回并重建面板。

- 有新的 K 线 → `changed=True`，写回 raw 并重建 日/周/月 面板 + 通道特征（~6 秒）
- 复权因子变了（除权）→ 整个前复权历史会变，同样 `changed=True` 覆盖写回
- 都没有 → 什么都不写（不碰 208MB 的 raw）

历史保全（2027-01-02 审计修复）：
- 新浪 datalen=2000 上限逼近 2019 起点后，重抓窗口会滚动截掉最早历史；
  写回时把旧库中**早于新抓首日**的行保留（按复权比例对齐后拼接），不再静默丢历史。
- 全量 fetch_all 失败/缺抓的股票保留旧数据合并写回，不再用"本轮成功集"覆盖全库。
"""
from __future__ import annotations

import os
import pickle
import threading

import numpy as np

from . import config
from .fetch import adjust, fetch_universe, sina_kline, sina_qfq

RAW_PKL = config.RAW / "daily.pkl"
_LOCK = threading.Lock()


def _load() -> dict:
    with open(RAW_PKL, "rb") as fh:
        return pickle.load(fh)


def _save(raw: dict) -> None:
    tmp = str(RAW_PKL) + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump(raw, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, RAW_PKL)


def fetch_stock(code: str) -> dict:
    rows = sina_kline(code, scale=240, datalen=2000)
    if not rows:
        raise RuntimeError(f"抓不到 {code} 的行情")
    rows = adjust(rows, sina_qfq(code))
    rows = [r for r in rows if r[0] >= config.START_DATE]
    if len(rows) < 30:
        raise RuntimeError(f"{code} 的数据太少")
    d = np.array([int(r[0].replace("-", "")) for r in rows], dtype=np.int32)
    v = np.array([[r[1], r[2], r[3], r[4], r[5]] for r in rows], dtype=np.float32)
    return {"d": d, "v": v}


def _merge_keep_history(old: dict | None, new: dict) -> dict:
    """新抓窗口可能比旧库短（datalen 上限滚动）：保留旧库更早的历史。

    前复权口径下，除权事件会整体缩放历史价格。用重叠期收盘价的比例中位数
    把旧历史缩放到新口径，再拼接早于新抓首日的部分。
    """
    if old is None or not len(old.get("d", [])):
        return new
    od, ov = old["d"], old["v"]
    nd, nv = new["d"], new["v"]
    keep_mask = od < nd[0]
    if not keep_mask.any():
        return new
    # 重叠期比例（新/旧收盘价中位数）→ 把旧历史缩放到新复权口径
    omap = {int(d): i for i, d in enumerate(od)}
    ratios = []
    for i, d in enumerate(nd):
        j = omap.get(int(d))
        if j is not None and ov[j, 3] > 0 and nv[i, 3] > 0:
            ratios.append(float(nv[i, 3]) / float(ov[j, 3]))
    scale = float(np.median(ratios)) if ratios else 1.0
    if not np.isfinite(scale) or scale <= 0:
        scale = 1.0
    hd = od[keep_mask]
    hv = ov[keep_mask].copy()
    hv[:, :4] *= scale          # OHLC 缩放；成交量不缩
    return {"d": np.concatenate([hd, nd]), "v": np.concatenate([hv, nv])}


def fetch_and_update(code: str, rebuild: bool = True) -> dict:
    with _LOCK:
        new = fetch_stock(code)
        raw = _load()
        old = raw.get(code)
        merged = _merge_keep_history(old, new)
        if old is None:
            n_new = len(new["d"])
            changed = True
        else:
            n_new = int(np.sum(new["d"] > int(old["d"][-1])))
            changed = (n_new > 0)
            if not changed:
                # 日期没变也要看复权因子有没有变（除权后整段前复权历史都会变）
                changed = not (merged["d"].shape == old["d"].shape
                               and np.array_equal(merged["d"], old["d"])
                               and np.allclose(merged["v"], old["v"], rtol=1e-4, atol=1e-3,
                                               equal_nan=True))
        if changed:
            raw[code] = merged
            _save(raw)
            if rebuild:
                from . import panel
                panel.build_all(verbose=False)   # build_all 内部会 invalidate_caches()
        return {"code": code, "changed": bool(changed), "n_new": int(n_new),
                "last": "%d-%02d-%02d" % (new["d"][-1] // 10000, new["d"][-1] // 100 % 100,
                                          new["d"][-1] % 100)}


def _fetch_raw(sym: str):
    """抓一只（给全量抓取用）：失败返回 None，不抛。"""
    try:
        rows = sina_kline(sym, scale=240, datalen=2000)
        if not rows:
            return None
        rows = adjust(rows, sina_qfq(sym))
        rows = [r for r in rows if r[0] >= config.START_DATE]
        if len(rows) < 30:
            return None
        d = np.array([int(r[0].replace("-", "")) for r in rows], dtype=np.int32)
        v = np.array([[r[1], r[2], r[3], r[4], r[5]] for r in rows], dtype=np.float32)
        return {"d": d, "v": v}
    except Exception:
        return None


def fetch_all(limit: int | None = None, progress=None, workers: int = 8) -> dict:
    """抓全市场（股票清单 + 每只日线/复权）→ 写 data/raw/daily.pkl + data/universe.json。

    失败/缺抓的股票保留旧库数据（合并写回），网络抖动不再丢历史。
    """
    import json
    import time
    from concurrent.futures import ThreadPoolExecutor

    t0 = time.time()
    uni = fetch_universe()
    if limit:
        uni = uni[:limit]
    if not uni:
        raise RuntimeError("股票清单抓取失败")
    out, fail = {}, []
    syms = [u["code"] for u in uni]
    old_raw = {}
    if not limit and RAW_PKL.exists():
        try:
            old_raw = _load()
        except Exception:  # noqa: BLE001
            old_raw = {}
    with ThreadPoolExecutor(workers) as ex:
        for i, (sym, r) in enumerate(zip(syms, ex.map(_fetch_raw, syms)), 1):
            if r is not None:
                out[sym] = _merge_keep_history(old_raw.get(sym), r)
            else:
                fail.append(sym)
                if sym in old_raw:
                    out[sym] = old_raw[sym]     # 抓失败 → 保留旧历史
            if progress and i % 200 == 0:
                progress(i, len(uni), len(out), len(fail), time.time() - t0)
    if not limit:          # `--limit` 只是试跑连通性：别拿 3 只把 208MB 的全库盖掉
        _save(out)
        (config.DATA / "universe.json").write_text(json.dumps(uni, ensure_ascii=False),
                                                   encoding="utf-8")
    if progress:
        progress(len(uni), len(uni), len(out), len(fail), time.time() - t0)
    return {"total": len(uni), "ok": len(out), "fail": len(fail),
            "secs": round(time.time() - t0, 1), "fail_examples": fail[:5]}
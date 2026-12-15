# -*- coding: utf-8 -*-
"""「核对最新数据」：抓一只股票的最新日线 → 和 `data/raw/daily.pkl` 里的比 → 有变化才写回并重建面板。

- 有新的 K 线 → `changed=True`，写回 raw 并重建 日/周/月 面板 + 通道特征（~6 秒）
- 复权因子变了（除权）→ 整个前复权历史会变，同样 `changed=True` 覆盖写回
- 都没有 → 什么都不写（不碰 208MB 的 raw）
"""
from __future__ import annotations

import os
import pickle
import threading

import numpy as np

from . import config
from .fetch import adjust, sina_kline, sina_qfq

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


def fetch_and_update(code: str, rebuild: bool = True) -> dict:
    with _LOCK:
        new = fetch_stock(code)
        raw = _load()
        old = raw.get(code)
        if old is None:
            n_new = len(new["d"])
            changed = True
        else:
            n_new = int(np.sum(new["d"] > int(old["d"][-1])))
            changed = (n_new > 0)
            if not changed:
                # 日期没变也要看复权因子有没有变（除权后整段前复权历史都会变）
                changed = not (new["d"].shape == old["d"].shape
                               and np.array_equal(new["d"], old["d"])
                               and np.array_equal(new["v"], old["v"]))
        if changed:
            raw[code] = new
            _save(raw)
            if rebuild:
                from . import panel
                panel.build_all(verbose=False)
        return {"code": code, "changed": bool(changed), "n_new": int(n_new),
                "last": "%d-%02d-%02d" % (new["d"][-1] // 10000, new["d"][-1] // 100 % 100,
                                          new["d"][-1] % 100)}

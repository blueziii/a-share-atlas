# -*- coding: utf-8 -*-
"""美股「核对最新」+ 全市场更新封装（Yahoo 日线）。"""
from __future__ import annotations

import os
import pickle
import threading

import numpy as np

from . import config
from . import fetch_us

RAW = config.RAW / "daily_us.pkl"
_LOCK = threading.Lock()


def _load() -> dict:
    if not RAW.exists():
        return {}
    with open(RAW, "rb") as fh:
        return pickle.load(fh)


def _save(raw: dict) -> None:
    tmp = str(RAW) + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump(raw, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, RAW)


def fetch_and_update(code: str, rebuild: bool = True) -> dict:
    with _LOCK:
        new = fetch_us.fetch_us_stock(code)
        if new is None:
            raise RuntimeError(f"抓不到 {code} 的美股日线")
        raw = _load()
        old = raw.get(code)
        if old is None:
            n_new = len(new["d"])
            changed = True
        else:
            n_new = int(np.sum(new["d"] > int(old["d"][-1])))
            changed = n_new > 0
            if not changed:
                changed = not (new["d"].shape == old["d"].shape
                               and np.array_equal(new["d"], old["d"])
                               and np.allclose(new["v"], old["v"], rtol=1e-4, atol=1e-3,
                                               equal_nan=True))
        if changed:
            raw[code] = new
            _save(raw)
            if rebuild:
                from . import panel
                panel.build_all(verbose=False, market="us")   # 内部 invalidate_caches()
        last = new["d"][-1]
        return {"code": code, "changed": bool(changed), "n_new": int(n_new),
                "last": "%d-%02d-%02d" % (last // 10000, last // 100 % 100, last % 100)}


def fetch_all(progress=None, workers: int = 32, resume: bool = False) -> dict:
    return fetch_us.fetch_all(progress=progress, workers=workers, resume=resume)

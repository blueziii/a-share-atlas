# -*- coding: utf-8 -*-
"""抓全 A 股日线（前复权）+ 股票清单。

用法：
    python scripts/fetch_data.py             # 全量（约 5~10 分钟）
    python scripts/fetch_data.py --limit 50  # 只抓前 50 只（试跑）

产物（data/ 不进 git）：
    data/universe.json   [{"code": "sh600519", "name": "贵州茅台"}, ...]
    data/raw/daily.pkl   {code: {"d": int32(YYYYMMDD), "v": float32(n,5)=O,H,L,C,V}}
"""
from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402
from ssim.fetch import adjust, fetch_universe, sina_kline, sina_qfq  # noqa: E402

import numpy as np  # noqa: E402

RAW_PKL = config.RAW / "daily.pkl"
UNI_JSON = config.DATA / "universe.json"


def work(sym: str):
    rows = sina_kline(sym, scale=240, datalen=2000)
    if not rows:
        return sym, None
    fac = sina_qfq(sym)
    rows = adjust(rows, fac)
    rows = [r for r in rows if r[0] >= config.START_DATE]
    if len(rows) < 30:
        return sym, None
    d = np.array([int(r[0].replace("-", "")) for r in rows], dtype=np.int32)
    v = np.array([[r[1], r[2], r[3], r[4], r[5]] for r in rows], dtype=np.float32)
    return sym, {"d": d, "v": v}


def _save_atomic(snap: dict):
    tmp = str(RAW_PKL) + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump(snap, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, RAW_PKL)


def main(limit: int | None = None) -> int:
    config.RAW.mkdir(parents=True, exist_ok=True)
    uni = fetch_universe()
    if limit:
        uni = uni[:limit]
    if not uni:
        print("股票清单抓取失败", flush=True)
        return 1
    if not limit:
        with open(UNI_JSON, "w", encoding="utf-8") as fh:
            json.dump(uni, fh, ensure_ascii=False)
    print(f"清单 {len(uni)} 只", flush=True)

    out, fail = {}, []
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        for i, (sym, r) in enumerate(ex.map(work, [u["code"] for u in uni]), 1):
            if r is not None:
                out[sym] = r
            else:
                fail.append(sym)
            if i % 400 == 0:
                print(f"进度 {100.0 * i / len(uni):.0f}%  {i}/{len(uni)}  ok={len(out)} fail={len(fail)}  "
                      f"{time.time() - t0:.0f}s", flush=True)
                _save_atomic(out)
    _save_atomic(out)
    print(f"done 抓到 {len(out)}，失败 {len(fail)}，用时 {time.time() - t0:.0f}s", flush=True)
    if fail:
        print("失败样例：", fail[:10], flush=True)
    return 0 if len(out) > 0.8 * len(uni) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    sys.exit(main(a.limit))

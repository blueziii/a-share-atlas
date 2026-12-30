# -*- coding: utf-8 -*-
"""抓全美普通股日线（前复权）+ 股票清单。

用法：
    python scripts/fetch_us.py                 # 全量（约 15~20 分钟）
    python scripts/fetch_us.py --limit 50      # 试跑前 50 只（不覆盖全库）

产物（data/ 不进 git）：
    data/universe_us.json        [{"code": "usAAPL", "symbol": "AAPL", "name": "Apple Inc.", ...}, ...]
    data/raw/daily_us.pkl        {code: {"d": int32(YYYYMMDD), "v": float32(n,5)=O,H,L,C,V}}
"""
from __future__ import annotations

import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402
from ssim import fetch_us  # noqa: E402


def main(limit: int | None = None) -> int:
    config.RAW.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def cb(i, n, ok, fail, secs):
        print(f"进度 {100.0 * i / max(1, n):.1f}%  {i}/{n}  ok={ok} fail={fail}  {secs:.0f}s",
              flush=True)

    res = fetch_us.fetch_all(limit=limit, progress=cb, workers=32, resume=True)
    print(f"done 抓到 {res['ok']}，失败 {res['fail']}，用时 {time.time() - t0:.0f}s", flush=True)
    if res["fail"]:
        print("失败样例：", res["fail_examples"], flush=True)
    return 0 if res["ok"] > 0.9 * max(1, res["total"]) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    sys.exit(main(a.limit))

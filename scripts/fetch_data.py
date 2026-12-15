# -*- coding: utf-8 -*-
"""抓全 A 股日线（前复权）+ 股票清单。

用法：
    python scripts/fetch_data.py             # 全量（约 4 分钟）
    python scripts/fetch_data.py --limit 50  # 只抓前 50 只（试跑）

产物（data/ 不进 git）：
    data/universe.json   [{"code": "sh600519", "name": "贵州茅台"}, ...]
    data/raw/daily.pkl   {code: {"d": int32(YYYYMMDD), "v": float32(n,5)=O,H,L,C,V}}
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402
from ssim.update import fetch_all  # noqa: E402


def main(limit: int | None = None) -> int:
    config.RAW.mkdir(parents=True, exist_ok=True)

    def cb(i, n, ok, fail, secs):
        print(f"进度 {100.0 * i / max(1, n):.0f}%  {i}/{n}  ok={ok} fail={fail}  {secs:.0f}s",
              flush=True)

    res = fetch_all(limit=limit, progress=cb)
    print(f"done 抓到 {res['ok']}，失败 {res['fail']}，用时 {res['secs']:.0f}s", flush=True)
    if res["fail"]:
        print("失败样例：", res["fail_examples"], flush=True)
    return 0 if res["ok"] > 0.8 * res["total"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    sys.exit(main(a.limit))

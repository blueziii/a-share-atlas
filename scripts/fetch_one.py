# -*- coding: utf-8 -*-
"""只抓一只股票的最新日线：有变化才写回 data/raw/daily.pkl 并重建面板。

用法：python scripts/fetch_one.py sz300979
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim.update import fetch_and_update  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：python scripts/fetch_one.py sz300979")
        return 1
    code = sys.argv[1].strip()
    t0 = time.time()
    r = fetch_and_update(code)
    if r["changed"]:
        print(f"{code} 有新数据：+{r['n_new']} 根，最新 {r['last']}（已重建面板，{time.time() - t0:.1f}s）")
    else:
        print(f"{code} 没有新 K 线（最后 {r['last']}，{time.time() - t0:.1f}s）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

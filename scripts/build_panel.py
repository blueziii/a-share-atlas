# -*- coding: utf-8 -*-
"""重建日 / 周 / 月面板（读 data/raw/daily[_us].pkl，不联网）。

用法：python scripts/build_panel.py [--market cn|us]
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import panel  # noqa: E402

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", choices=["cn", "us"], default="cn")
    a = ap.parse_args()
    t0 = time.time()
    panel.build_all(market=a.market)
    print(f"done {a.market} {time.time() - t0:.0f}s")

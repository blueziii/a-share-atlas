# -*- coding: utf-8 -*-
"""重建日 / 周 / 月面板（读 data/raw/daily.pkl，不联网）。

用法：python scripts/build_panel.py
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import panel  # noqa: E402

if __name__ == "__main__":
    t0 = time.time()
    panel.build_all()
    print(f"done {time.time() - t0:.0f}s")

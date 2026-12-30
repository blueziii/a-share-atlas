# -*- coding: utf-8 -*-
"""标定 80% 区间带的 z 表（13 个档位）+ 3 折样本外覆盖率。

产物：data/band_z_<period>_H<H>.json
用法：python scripts/calibrate_band.py [period] [H]
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402
from ssim import path as pm  # noqa: E402


def main(argv):
    args = list(argv[1:])
    market = "cn"
    if "--market" in args:
        i = args.index("--market")
        market = args[i + 1]
        args = args[:i] + args[i + 2:]
    if len(args) >= 2:
        gears = [(args[0], int(args[1]))]
    else:
        gears = [(p, h) for p in config.PERIODS for h in config.HORIZONS[p]]
    for p, H in gears:
        t0 = time.time()
        z = pm.calibrate(p, H, market=market)
        cov = z["coverage"]
        print(f"{market} {p} H={H:<3} fold_mean={cov['fold_mean']}  in_sample={cov['in_sample']}  "
              f"({time.time() - t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main(sys.argv)

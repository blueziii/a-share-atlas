# -*- coding: utf-8 -*-
"""P2 可靠性审计的只读复现脚本（不改数据）。

    python scripts/audit_p2.py

A. vol20 分位：旧窗口（bug） / 正确窗口 / P1 研究 v_vol_pct
B. leader_duration：today/regime._industry 原值 vs P1/P2 i_leader_dur vs 新 lookup
C. 历史时点重建：regime.build(date)（无快照）→ breadth/source、vol pct、rotation_obs
D. 缺失数据：全 NaN 面板的 _breadth；partial 快照的 insight
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "today", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import validate_regime as vr  # noqa: E402
import regime as rg  # noqa: E402
import vol_regime  # noqa: E402
import insight  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    d = vr.build_features()
    F, dates = d["features"], list(d["dates"])
    p = panel_mod.load("d", "cn")
    w20 = rg._rolling_vol(np.diff(np.log(np.asarray(p.mkt, dtype=float))), 20)

    print("== A. vol20_percentile 窗口 ==")
    for dt in ("2022-06-30", "2024-02-05", "2025-01-02", "2026-12-30"):
        i = dates.index(dt)
        t = i
        cur = w20[t - 20] if t - 20 >= 0 and t - 20 < len(w20) else np.nan
        old = w20[max(0, t - 1250 + 1):t + 1]
        new = w20[max(0, t - 20 - 1250 + 1):t - 20 + 1]
        old_vp = round(float(np.mean(old[np.isfinite(old)] <= cur) * 100), 1)
        new_vp = round(float(np.mean(new[np.isfinite(new)] <= cur) * 100), 1)
        r = rg._volatility(p, t)["vol20_percentile"]
        print(f"  {dt}: old={old_vp}  correct={new_vp}  regime(now)={r}  research={round(float(F['v_vol_pct'][i]),1)}")

    print("\n== B. leader_duration：regime._industry 原值 vs i_leader_dur ==")
    lk = vol_regime._leader_lookup()
    n = same = zero = 0
    for i in range(100, len(dates), 23):
        r = rg._industry(p, i, None)
        rd = F["i_leader_dur"][i]
        dur = r.get("leader_duration")
        n += 1
        same += 1 if dur == rd else 0
        zero += 1 if dur == 0 else 0
    print(f"  sample {n}: old _industry duration == i_leader_dur {same}/{n}; zero-duration days {zero}")
    for dt in ("2022-07-04", "2026-12-30"):
        i = dates.index(dt)
        ro = vol_regime.rotation_obs(rg.build(dt))
        print(f"  {dt}: research i_leader_dur={int(F['i_leader_dur'][i])}  rotation_obs.duration={ro.get('duration')} "
              f"leader={ro.get('leader')} source={ro.get('leader_source')} stage={ro.get('stage_label')}")

    print("\n== C. 历史时点重建（无快照） ==")
    for dt in ("2022-06-30", "2024-02-05", "2025-01-02", "2026-12-30"):
        i = dates.index(dt)
        r = rg.build(dt)
        ro = vol_regime.rotation_obs(r)
        print(f"  {dt}: up_ratio={r['breadth']['up_ratio']} (P1 {round(float(F['b_up_ratio'][i]),1)}) "
              f"source={r['breadth'].get('source')} volpct={r['volatility']['vol20_percentile']} "
              f"({round(float(F['v_vol_pct'][i]),1)}) leader_dur={ro.get('duration')} ({int(F['i_leader_dur'][i])})")

    print("\n== D. 缺失数据 ==")
    import types
    fake = types.SimpleNamespace(C=np.full((70, 3), np.nan), codes=["sh600000", "sz000001", "sz300001"], names=["a", "b", "c"])
    br = rg._breadth("x", None, fake, 65)
    print("  all-NaN panel _breadth:", {k: br[k] for k in ("up_ratio", "state", "source", "n")})
    bad = {"asof": "2026-12-30", "breadth": {"n": 3000, "up": 1000, "down": 1900, "flat": 100, "median_pct": -1.0},
           "indexes": [{"code": "sh000001", "pct": 0.1}],
           "data_quality": {"overall": "partial", "modules": {"indexes": {"status": "normal"},
                                                               "stocks": {"status": "partial", "label": "部分缺失"}}}}
    print("  partial snapshot insight:", insight.build(bad).get("ok"), insight.build(bad).get("reason"))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""P2 市场状态研究成果产品化 —— 波动环境分级 + 行业轮动观察的验证脚本。

只做研究：不改 today/regime.py 的原有算法；不产生涨跌预测 / 买卖信号。

    python scripts/validate_vol_regime.py
        → docs/vol-regime-stats.json   （产品卡片引用的统计表）
        → 控制台打印报告用表格

数据：`validate_regime.build_features()`（与 P1 完全同一套特征与目标；T+1 收盘入场）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import validate_regime as vr  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402

HORIZONS = (5, 20, 60)
LABELS = ["极低", "较低", "中等", "较高", "高"]
EDGES = [20, 40, 60, 80]
OUT = ROOT / "docs" / "vol-regime-stats.json"


def _grade(pct: np.ndarray) -> np.ndarray:
    g = np.digitize(pct, EDGES)          # 0..4（NaN 会落到 4，所以先把无效值抹回 NaN）
    g = g.astype(np.float64)
    g[~np.isfinite(pct)] = np.nan
    return g


def _stats(x: np.ndarray, y: np.ndarray) -> dict:
    m = np.isfinite(x) & np.isfinite(y)
    means, meds, ns = [], [], []
    for i in range(5):
        v = y[m & (x == i)]
        means.append(round(float(v.mean()), 2) if len(v) else None)
        meds.append(round(float(np.median(v)), 2) if len(v) else None)
        ns.append(int(len(v)))
    return {"means": means, "medians": meds, "n": ns,
            "monotonic": bool(all(v is not None for v in means) and all(means[i] < means[i + 1] for i in range(4))),
            "spearman": round(float(spearmanr(x[m], y[m]).statistic), 3) if m.sum() > 30 else None,
            "n_total": int(m.sum())}


def _vol_block(grades: dict[str, np.ndarray], Y: dict, dates, yr, tr, te) -> dict:
    """两种分级口径 × 3 个未来期限。"""
    out = {}
    for scheme, g in grades.items():
        ok = np.isfinite(g)
        rec = {"labels": LABELS, "edges": EDGES,
               "overall": {str(h): round(float(np.nanmean(Y[f"fvol{h}"])), 2) for h in HORIZONS},
               "h": {}, "train": {}, "test": {},
               "yearly": {}, "yearly_spearman": {}, "exclude": {}, "expanding": {},
               "direction_check": {}}
        for h in HORIZONS:
            y = Y[f"fvol{h}"]
            s = _stats(g, y)
            rec["h"][str(h)] = s
            rec["train"][str(h)] = _stats(g[tr], y[tr]) if tr.any() else None
            rec["test"][str(h)] = _stats(g[te], y[te]) if te.any() else None
            rec["yearly_spearman"][str(h)] = {
                str(yy): (round(float(spearmanr(g[ok & np.isfinite(y) & (yr == yy)],
                                                y[ok & np.isfinite(y) & (yr == yy)]).statistic), 2)
                          if (ok & np.isfinite(y) & (yr == yy)).sum() > 30 else None)
                for yy in sorted(set(yr))}
        # 逐年五档均值（h=20）
        y = Y["fvol20"]
        m20 = ok & np.isfinite(y)
        rec["yearly"]["20"] = {
            str(yy): [round(float(y[m20 & (yr == yy) & (g == i)].mean()), 1)
                      if (m20 & (yr == yy) & (g == i)).sum() else None for i in range(5)]
            for yy in sorted(set(yr))}
        # 剔除异常年度
        for ex in (("2023",), ("2024",), ("2023", "2024")):
            m = ~np.isin(yr, ex)
            rec["exclude"]["+".join(ex)] = _stats(g[m], y[m])
        # 扩展窗口：截至每年末（累计）的五档均值 h=20
        rec["expanding"]["20"] = {
            str(yy): _stats(g[yr <= yy], y[yr <= yy]) for yy in sorted(set(yr))[1:]}
        # 方向检查：同样五档，对 ret / mdd 是否单调（用来证明它不是涨跌信号）
        for tg in ("ret", "mdd"):
            rec["direction_check"][tg] = {
                str(h): _stats(g, Y[f"{tg}{h}"])["means"] for h in HORIZONS}
        out[scheme] = rec
    return out


def _leader_series(p, F):
    """重建领涨行业与 i_leader_dur 的对应（仅用于按行业分组统计）。"""
    sw = json.loads((ROOT / "today" / "data" / "sw1_map.json").read_text(encoding="utf-8"))
    sw = sw.get("map", sw)
    sw = {k[-6:]: (v.get("sw1") if isinstance(v, dict) else None) for k, v in sw.items()}
    names = sorted({sw[c[-6:]] for c in p.codes if c[-6:] in sw})
    gi = {n: i for i, n in enumerate(names)}
    G = np.zeros((len(p.codes), len(names)))
    for j, c in enumerate(p.codes):
        s = sw.get(c[-6:])
        if s:
            G[j, gi[s]] = 1.0
    C = p.C.astype(np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        R = C / np.vstack([np.full((1, C.shape[1]), np.nan), C[:-1]]) - 1.0
    fin = np.isfinite(R)
    cnt = fin.astype(np.float64) @ G
    sm = np.where(fin, R, 0.0) @ G
    with np.errstate(invalid="ignore", divide="ignore"):
        IR = np.where(cnt > 0, sm / np.maximum(cnt, 1), np.nan)
    lg = np.log1p(np.clip(IR, -0.9, None))
    IR20 = np.expm1(pd.DataFrame(lg).rolling(20, min_periods=20).sum().to_numpy())
    has = np.isfinite(IR20).any(axis=1)
    leader = np.argmax(np.where(np.isfinite(IR20), IR20, -1e9), axis=1)
    return names, leader, has


def _rotation_block(p, F, Y, dates, yr) -> dict:
    dur = F["i_leader_dur"]
    rot = Y["rot60"]
    ret = Y["ret60"]
    ok = np.isfinite(dur) & np.isfinite(rot)
    IC = round(float(spearmanr(dur[ok], rot[ok]).statistic), 3)
    rows = []
    for lo, hi, nm in ((1, 2, "1–2 天"), (3, 5, "3–5 天"), (6, 10, "6–10 天"), (11, 999, "11 天以上")):
        m = ok & (dur >= lo) & (dur <= hi)
        rows.append({"label": nm, "lo": lo, "hi": hi, "n": int(m.sum()),
                     "rot_mean": round(float(rot[m].mean()), 3),
                     "rot_median": round(float(np.median(rot[m])), 3),
                     "ret60_mean": round(float(ret[m].mean()), 2) if np.isfinite(ret[m]).any() else None})
    names, leader, has = _leader_series(p, F)
    by_ind = []
    for k, nm in enumerate(names):
        m = ok & has & (leader == k)
        if m.sum() >= 60:
            by_ind.append({"name": nm, "n": int(m.sum()),
                           "ic": round(float(spearmanr(dur[m], rot[m]).statistic), 2)})
    by_ind.sort(key=lambda x: -x["n"])
    return {
        "definition": "i_leader_dur = 按申万一级 31 个行业「20 日等权复利收益」排名第一的行业，连续在位的天数（从 1 起算）",
        "window": 60,
        "n": int(ok.sum()),
        "ic": IC,
        "ic_train": round(float(spearmanr(dur[ok & (dates <= vr.TRAIN_END)],
                                          rot[ok & (dates <= vr.TRAIN_END)]).statistic), 3),
        "ic_test": round(float(spearmanr(dur[ok & (dates >= vr.TEST_START)],
                                         rot[ok & (dates >= vr.TEST_START)]).statistic), 3),
        "yearly_ic": {str(yy): round(float(spearmanr(dur[ok & (yr == yy)], rot[ok & (yr == yy)]).statistic), 2)
                      for yy in sorted(set(yr))},
        "stages": rows,
        "by_industry": by_ind,
        "n_ind_pos": int(sum(1 for x in by_ind if x["ic"] > 0)),
        "n_ind": len(by_ind),
        "ret60_ic": round(float(spearmanr(dur[ok & np.isfinite(ret)], ret[ok & np.isfinite(ret)]).statistic), 3),
        "yearly_stage_mean": {
            str(yy): {r["label"]: round(float(rot[ok & (dur >= r["lo"]) & (dur <= r["hi"]) & (yr == yy)].mean()), 2)
                      if (ok & (dur >= r["lo"]) & (dur <= r["hi"]) & (yr == yy)).any() else None
                      for r in rows}
            for yy in sorted(set(yr))},
        "dur_desc": {k: round(float(v), 1) for k, v in pd.Series(dur).describe().to_dict().items()},
    }


def main() -> dict:
    d = vr.build_features()
    F, Y, dates = d["features"], d["targets"], np.asarray(d["dates"])
    yr = np.array([s[:4] for s in dates])
    tr = dates <= vr.TRAIN_END
    te = dates >= vr.TEST_START

    vp = F["v_vol_pct"]
    v20 = F["v_vol20"]
    ep = pd.Series(v20).expanding(min_periods=252).rank(pct=True).to_numpy() * 100.0

    grades = {"pct": _grade(vp), "exp": _grade(ep)}
    stats = {
        "generated_by": "scripts/validate_vol_regime.py",
        "sample": {"start": str(dates[0]), "end": str(dates[-1]), "n_days": int(len(dates)),
                   "train_end": vr.TRAIN_END, "test_start": vr.TEST_START,
                   "n_train": int(tr.sum()), "n_test": int(te.sum())},
        "vol_grades": _vol_block(grades, Y, dates, yr, tr, te),
        "rotation": None,
    }
    p = panel_mod.load("d", "cn")
    stats["rotation"] = _rotation_block(p, F, Y, dates, yr)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 控制台摘要 ----
    for sc in ("pct", "exp"):
        print(f"\n=== vol grades [{sc}] ===")
        for h in HORIZONS:
            s = stats["vol_grades"][sc]["h"][str(h)]
            print(f" h={h}: means={s['means']} n={s['n']} mono={s['monotonic']} rho={s['spearman']}")
        for h in HORIZONS:
            print(f" train h={h}", stats["vol_grades"][sc]["train"][str(h)]["means"],
                  "mono", stats["vol_grades"][sc]["train"][str(h)]["monotonic"])
            print(f" test  h={h}", stats["vol_grades"][sc]["test"][str(h)]["means"],
                  "mono", stats["vol_grades"][sc]["test"][str(h)]["monotonic"])
        print(" yearly rho h20", stats["vol_grades"][sc]["yearly_spearman"]["20"])
        print(" exclude 2023/2024", stats["vol_grades"][sc]["exclude"])
        print(" ret means h20", stats["vol_grades"][sc]["direction_check"]["ret"]["20"])
        print(" mdd means h20", stats["vol_grades"][sc]["direction_check"]["mdd"]["20"])
    print("\n=== rotation ===")
    for k, v in stats["rotation"].items():
        if k not in ("by_industry", "yearly_stage_mean"):
            print(k, v)
    print("by_industry", stats["rotation"]["by_industry"])
    print("\nwrote", OUT)
    return stats


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

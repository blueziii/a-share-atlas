# -*- coding: utf-8 -*-
"""把已有的验收数据（区间标定覆盖率 / 回放汇总 / 抽样体检）汇成一页 docs/validation.md。

用法：python scripts/report_validation.py
（会重跑一遍 `scripts/validate.py` 的抽样体检，约 30 秒）
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ssim import config  # noqa: E402


def _pct(x, nd=1):
    return "—" if x is None else f"{float(x):.{nd}f}%"


def _rng(vals, nd=1):
    vals = [float(v) for v in vals if v is not None and np.isfinite(v)]
    if not vals:
        return "—"
    return f"{min(vals):.{nd}f}~{max(vals):.{nd}f}"


def main() -> int:
    order = [(p, h) for p in config.PERIODS for h in config.HORIZONS[p]]
    cov = {}
    for p, h in order:
        fp = config.DATA / f"band_z_{p}_H{h}.json"
        if fp.exists():
            j = json.loads(fp.read_text(encoding="utf-8"))
            cov[(p, h)] = j["coverage"]

    track_fp = config.DATA / "track.json"
    if track_fp.exists():
        tk = json.loads(track_fp.read_text(encoding="utf-8")).get("by_period", {})
    else:
        tk = {}
        print("提示：data/track.json 缺失（先跑 scripts/build_track.py），回放汇总表将全部显示 —", flush=True)

    spec = importlib.util.spec_from_file_location(
        "validate_script", os.path.join(ROOT, "scripts", "validate.py"))
    val = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(val)
    vw, vd = val.run("w"), val.run("d")

    spec2 = importlib.util.spec_from_file_location(
        "experiment_vol_script", os.path.join(ROOT, "scripts", "experiment_vol.py"))
    ev = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(ev)
    vol = {(p, h): ev.run(p, h) for p, h in order}

    L = []
    L.append("# 验证报告")
    L.append("")
    L.append(f"> 自动生成：`python scripts/report_validation.py`（{time.strftime('%Y-%m-%d %H:%M')}）。")
    from ssim import panel as panel_mod
    _pw = panel_mod.load("w")
    L.append(f"> 数据 {_pw.dates[0][:7]} ~ {_pw.dates[-1]}，面板 {_pw.N} 只。")
    L.append("")
    L.append("## 一句话")
    L.append("")
    dir_vals = [v["dir_hit_pct"] for per in tk.values() for v in per.values()
                if v.get("n") and v.get("dir_hit_pct") is not None]
    dir_txt = (f"终点方向命中率在 {_rng(dir_vals, 0)}% 之间跳"
               f"（均值约 {float(np.mean(dir_vals)):.0f}%）——和抛硬币一个量级。"
               if dir_vals else "终点方向命中率暂无汇总样本（先跑 scripts/build_track.py）。")
    L.append("- **价格方向/幅度不可预测**：紫线（相似片段的 medoid）逐期误差并不比「不涨不跌」的平线小；")
    L.append("  " + dir_txt)
    fold_vals = [c.get("fold_mean") for c in cov.values()]
    L.append(f"- **能站住的是「幅度/区间」这一层**：80% 区间标定后的按时间切折样本外覆盖率在 "
             f"{_rng(fold_vals)}%（名义 80%）。")
    L.append("- 所以页面**不给目标价、不给上涨概率**；紫线只写「可能的样子」。")
    L.append("")

    L.append("## 1. 80% 区间：13 个档位的样本外覆盖率")
    L.append("")
    L.append("`z` 表 = 标准化 k 期对数收益的 10%/90% 分位；按时间切段，用**更早**的样本标 z，")
    L.append("在**后面**的段上数实际覆盖率（`coverage.fold_mean`）。")
    L.append("")
    L.append("| 档位 | " + " | ".join(f"{p}{h}" for p, h in order) + " |")
    L.append("|---|" + "---|" * len(order))
    L.append("| 样本外覆盖 | " + " | ".join(
        _pct(cov[(p, h)]["fold_mean"]) if (p, h) in cov else "—" for p, h in order) + " |")
    L.append("| 样本内覆盖 | " + " | ".join(
        _pct(cov[(p, h)]["in_sample"]) if (p, h) in cov else "—" for p, h in order) + " |")
    L.append("")

    L.append("## 2. 回放汇总（每个档位随机 12 个历史时点）")
    L.append("")
    L.append("`scripts/build_track.py`：对每个时点走一遍完整流水线（检索 → medoid → 区间），")
    L.append("和之后实际比较。`紫线误差` = 逐期 |紫线% − 实际%| 的均值；`平线` 是「不涨不跌」的同类误差；")
    L.append("`方向` = 紫线终点涨跌的符号是否和实际一致。")
    L.append("")
    L.append("| 档位 | n | 紫线误差(pt) | 平线(pt) | 紫线更准比例 | 区间覆盖 | 终点方向命中 |")
    L.append("|---|---|---|---|---|---|---|")
    for p, h in order:
        v = (tk.get(p) or {}).get(str(h)) or {}
        if not v.get("n"):
            L.append(f"| {p}{h} | 0 | — | — | — | — | — |")
            continue
        L.append(f"| {p}{h} | {v['n']} | {v['mae_pred_pt']} | {v['mae_flat_pt']} | "
                 f"{v['win_pct']:.0f}% | {v['cover_pct']}% | {v.get('dir_hit_pct', '—')}% |")
    L.append("")

    L.append("## 3. 独立抽样体检（`scripts/validate.py`，每周期 15 个随机时点）")
    L.append("")
    L.append("| 周期 | 紫线逐期误差 | 不涨不跌平线 | 紫线胜率 | 80% 区间逐期覆盖 |")
    L.append("|---|---|---|---|---|")
    for name, rows in (("周线 H=26", vw), ("日线 H=60", vd)):
        if not rows:
            L.append(f"| {name} | 无样本 | — | — | — |")
            continue
        a = np.array(rows)
        L.append(f"| {name} | {a[:, 0].mean():.2f} pt | {a[:, 1].mean():.2f} pt | "
                 f"{np.mean(a[:, 0] < a[:, 1]) * 100:.0f}% | {a[:, 2].mean() * 100:.1f}% |")
    L.append("")

    L.append("## 4. 波动（幅度）有预测力 —— 这是这套工具唯一站得住的那层")
    L.append("")
    L.append("`scripts/experiment_vol.py`：只用截至 i 的 EWMA σ（`σ·√H`）去说之后 H 期「会晃多大」，")
    L.append("和实际的 `|log C[i+H] − log C[i]|` 比。")
    L.append("")
    L.append("| 档位 | n | corr(log σ_H, log 实际) | 低 20% σ 的实际幅度 | 高 20% σ 的实际幅度 | 倍数 | 1σ 覆盖 |")
    L.append("|---|---|---|---|---|---|---|")
    for p, h in order:
        v = vol.get((p, h)) or {}
        if not v.get("n"):
            continue
        L.append(f"| {p}{h} | {v['n']} | {v['corr']} | {v['lo20_pct']}% | {v['hi20_pct']}% | "
                 f"×{v['ratio']} | {v['cov1s']}% |")
    L.append("")

    wfp = config.DATA / "experiment_weights.json"
    if wfp.exists():
        wj = json.loads(wfp.read_text(encoding="utf-8"))
        L.append("## 5. 六维加权换权重能不能提高准确率？（不能）")
        L.append("")
        L.append("`scripts/experiment_weights.py`：同一批历史时点、同一条流水线，只改六维权重")
        L.append("（9 组固定方案 + 20 组随机 Dirichlet），看紫线逐期误差。")
        L.append("")
        L.append("| 周期 | n | 默认 MAE | 平线 | 最好固定方案 | 最好随机 | 20 组随机范围 | 复验：默认 → 最好随机（平线） |")
        L.append("|---|---|---|---|---|---|---|---|")
        vv = wj.get("verify") or {}
        for p in config.PERIODS:
            if p not in wj:
                continue
            v = wj[p]
            fx = v["fixed"]
            best_fixed = min((k for k in fx if k != "默认"), key=lambda k: fx[k]["mae"])
            vs = vv.get(p) or {}
            L.append(f"| {p} H={v['H']} | {v['n']} | {fx['默认']['mae']} | {fx['默认']['flat']} | "
                     f"{best_fixed} {fx[best_fixed]['mae']} | {v['random']['best']} "
                     f"{v['random']['mae_min']} | {v['random']['mae_min']}~{v['random']['mae_max']} | "
                     f"{vs.get('default', '—')} → {vs.get('best_random_mae', '—')}"
                     f"（{vs.get('flat', '—')}） |")
        L.append("")
        L.append("- **29 组权重里没有一组能稳定赢过「不涨不跌」平线**（紫线误差都 ≥ 平线，或打平）。")
        L.append("- 相对默认的「改善」只有 1~2pt，而且是 20 组随机里挑最好的（|差|/se ≈ 1.8~2.5，")
        L.append("  按 20 次比较校正后不显著）；换一组独立样本复验，第一轮的「最好权重」不再好 → 就是噪声。")
        L.append("- 原因不复杂：权重只决定「选哪几条相似片段」，如果相似度本身跟未来方向没关系，")
        L.append("  怎么加权都变不出信号来。")
        L.append("")

    L.append("## 怎么读这些数")
    L.append("")
    L.append("- 紫线与平线的误差差得不多、而且**赢的比例常年不到一半**：紫线没有预测力，这一点别抱幻想。")
    L.append("- 80% 区间的覆盖率是达标的（名义 80%）——但它是**幅度**上的信息（σ·√k），不是方向。")
    _corr_vals = [v.get("corr") for v in vol.values() if v.get("n") and v.get("corr") is not None]
    _ratio_vals = [v.get("ratio") for v in vol.values() if v.get("n") and v.get("ratio") is not None]
    L.append(f"- 波动本身可预测（corr {_rng(_corr_vals, 2)}；σ 最高 20% 的样本实际幅度是最低 20% 的 "
             f"{_rng(_ratio_vals, 1)} 倍）——")
    L.append("  这就是「近期波动 / 最坏能跌多深 / 80% 区间」这三样东西能写的原因。")
    _pm = panel_mod.load("m")
    _mcov = [cov[("m", h)].get("fold_mean") for h in config.HORIZONS["m"] if ("m", h) in cov]
    L.append(f"- 月线只有 {_pm.T} 根、样本少，覆盖率偏宽（{_rng(_mcov)}%）；回放汇总里 m1 因 `avail < 3` 不参与。")
    L.append("- 这些是「这套方法在历史上表现如何」，不是「以后一定这样」。")
    L.append("- 涨跌停/新股判定按**当前名称**近似（历史曾 ST/摘帽存在口径误差）；市场阶段三分位用全样本分位，属描述性口径。")
    L.append("")

    fp = os.path.join(ROOT, "docs", "validation.md")
    with open(fp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print("written", fp)
    return 0


def panel_last():
    from ssim import panel
    return panel.load("w").dates[-1]


if __name__ == "__main__":
    sys.exit(main())

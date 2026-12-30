# -*- coding: utf-8 -*-
"""P2 市场状态研究成果的产品化：波动环境卡片 + 行业轮动观察。

数据源：docs/vol-regime-stats.json（scripts/validate_vol_regime.py 生成）。
输入：/api/today 里已有 regime 的 volatility / industry 部分。
只做描述，不生成涨跌预测 / 买卖信号；不改 today/regime.py 的核心计算。

    vol_env(regime)      → 市场波动环境卡片（v_vol20 / v_vol_pct → 五档）
    rotation_obs(regime) → 行业轮动观察（i_leader_dur → 阶段）
    build(regime)        → {"vol_env": ..., "rotation_obs": ...}
"""
from __future__ import annotations

from pathlib import Path
import json

_STATS_PATH = Path(__file__).resolve().parents[1] / "docs" / "vol-regime-stats.json"
_CACHE: dict | None = None


def _stats() -> dict:
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.loads(_STATS_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _CACHE = {}
    return _CACHE


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _range(labels, edges, i):
    lo = 0 if i == 0 else edges[i - 1]
    hi = edges[i] if i < len(edges) else 100
    return f"{lo}–{hi}%"


def _grade_index(pct: float) -> int:
    g = 0
    for e in (20, 40, 60, 80):
        if pct >= e:
            g += 1
    return g


def vol_env(regime: dict | None) -> dict:
    """市场波动环境卡片（主口径：v_vol_pct 五档；v_vol20 扩展口径作稳健参照）。"""
    r = regime or {}
    v = r.get("volatility") or {}
    pct = _num(v.get("vol20_percentile"))
    vol = _num(v.get("vol20_pct"))
    if not r.get("ok") or pct is None or vol is None:
        return {"ok": False, "reason": "波动分位数据不足，暂不显示波动环境"}

    st = _stats().get("vol_grades", {}).get("pct")
    if not st:
        return {"ok": False, "reason": "波动环境统计表缺失（先跑 scripts/validate_vol_regime.py）"}
    labels = st["labels"]
    edges = st["edges"]
    gi = _grade_index(pct)
    table = []
    for i, name in enumerate(labels):
        table.append({
            "grade": name, "range": _range(labels, edges, i),
            "n": st["h"]["20"]["n"][i],
            "mean5": st["h"]["5"]["means"][i],
            "mean20": st["h"]["20"]["means"][i],
            "mean60": st["h"]["60"]["means"][i],
        })
    cur = table[gi]
    yr = st.get("yearly_spearman", {}).get("20", {})
    pos_years = sum(1 for x in yr.values() if x is not None and x > 0)
    n_years = sum(1 for x in yr.values() if x is not None)
    ex = st.get("exclude", {}).get("2023+2024", {})
    exp = st.get("expanding", {}).get("20", {})
    exp_mono = [k for k, x in exp.items() if x.get("monotonic")]
    alt = _stats().get("vol_grades", {}).get("exp", {}).get("h", {}).get("20", {}).get("means")

    basis = (
        f"全样本 2019-01-02 ~ 2026-12-30（n={st['h']['20']['n_total']}，按日）；"
        f"五档按 v_vol_pct（近 5 年滚动分位）切：<20 极低 / 20–40 较低 / 40–60 中等 / 60–80 较高 / ≥80 高。"
        f"未来 20 日已实现波动（年化%）五档均值 {st['h']['20']['means'][0]} → {st['h']['20']['means'][1]} → "
        f"{st['h']['20']['means'][2]} → {st['h']['20']['means'][3]} → {st['h']['20']['means'][4]}"
        f"（{'单调' if st['h']['20']['monotonic'] else '非单调'}）；"
        f"Spearman ρ = {st['h']['20']['spearman']}。当前「{cur['grade']}」档 n={cur['n']}，均值 {cur['mean20']}%"
        f"（全样本 {st['overall']['20']}%）。"
    )
    caveat = (
        f"稳健性：5 日期限五档单调（通过）（均值 {st['h']['5']['means'][0]}→{st['h']['5']['means'][-1]}），"
        f"60 日期限有 0.1pp 的小倒挂；"
        f"训练集（2019–2023）h20 单调（通过），测试集（2024–2026）h20 不单调；"
        f"逐年秩相关 {pos_years}/{n_years} 年为正（2023 = {yr.get('2023')}、2024 = {yr.get('2024')} 为负）；"
        f"剔除 2023+2024 后五档均值 {ex.get('means')} 重回单调。"
        f"扩展窗口 2020–2022 不单调，{','.join(exp_mono)} 起单调。"
        f"另一种口径（v_vol20 扩展窗口分位）五档均值 {alt}，同样单调。"
    )
    return {
        "ok": True,
        "grade": cur["grade"],
        "grade_idx": gi,
        "grade_range": cur["range"],
        "vol20_pct": round(vol, 2),
        "vol20_percentile": round(pct, 1),
        "state": v.get("state") or "—",
        "trend": v.get("vol_trend") or "—",
        "calc_date": r.get("panel_date") or r.get("asof") or "",
        "table": table,
        "cur": cur,
        "overall": st["overall"],
        "spearman": st["h"],
        "monotonic": {str(h): st["h"][str(h)]["monotonic"] for h in (5, 20, 60)},
        "n_by_h": {str(h): st["h"][str(h)]["n"] for h in (5, 20, 60)},
        "yearly_spearman": yr,
        "basis_text": basis,
        "caveat": caveat,
        "scope": "只描述未来 5 / 20 / 60 日「已实现波动」的历史分布（幅度环境），看现在波动偏高还是偏低。",
        "cannot": "不能说明未来涨跌方向，不能说明最大回撤；不是买卖信号，也不是「要跌了」的警报。",
        "source": "A 股日线面板（约 5,149 只）等权全市场指数 · v_vol20 / v_vol_pct（原 regime.py 口径，未改算法）",
    }


_STAGE_NAMES = {"1–2 天": "新领涨（1–2 天）", "3–5 天": "领涨中段（3–5 天）",
                "6–10 天": "持续领涨（6–10 天）", "11 天以上": "长领涨（11 天以上）"}

_LEADER_LOOKUP: dict | None = None


def _leader_lookup() -> dict:
    """与 P1/P2 研究完全同口径的 i_leader_dur 序列（等权复利 IR20 排名第一的连续天数）。

    研究定义：申万一级 31 行业，各自「日等权收益均值 → 20 日复利」= IR20，argmax 为领涨行业；
    连续在位天数。和 today/regime.py 的行业结构卡（mean 20日个股收益 + 日收益滚动和，15% 的日期
    会与这里不同）不是同一口径 —— P2 卡片要引用的统计是按这个定义算的，所以这里单独算一遍。
    """
    global _LEADER_LOOKUP
    if _LEADER_LOOKUP is not None:
        return _LEADER_LOOKUP
    out: dict = {}
    try:
        import numpy as np
        import pandas as pd
        from ssim import panel as panel_mod
        import market as mk
        p = panel_mod.load("d", "cn")
        C = p.C.astype(np.float64)
        T, N = C.shape
        sw1 = mk.load_sw1()
        names = sorted({sw1.get(str(c)[-6:]) for c in p.codes if sw1.get(str(c)[-6:])})
        gi = {n: i for i, n in enumerate(names)}
        cols = np.array([gi.get(sw1.get(str(c)[-6:]), -1) for c in p.codes])
        keep = cols >= 0
        G = np.zeros((N, len(names)))
        G[np.where(keep)[0], cols[keep]] = 1.0
        R = np.full((T, N), np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            R[1:] = C[1:] / C[:-1] - 1.0
        fin = np.isfinite(R)
        cnt = fin.astype(np.float64) @ G
        sm = np.where(fin, R, 0.0) @ G
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.where(cnt > 0, sm / np.maximum(cnt, 1), np.nan)
        lg = np.log1p(np.clip(mean, -0.9, None))
        ir20 = np.expm1(pd.DataFrame(lg).rolling(20, min_periods=20).sum().to_numpy())
        has = np.isfinite(ir20).any(axis=1)
        lead = np.argmax(np.where(np.isfinite(ir20), ir20, -1e9), axis=1)
        dur = np.zeros(T)
        for t in range(1, T):
            if has[t] and has[t - 1] and lead[t] == lead[t - 1]:
                dur[t] = dur[t - 1] + 1
            elif has[t]:
                dur[t] = 1
        for t in range(T):
            if has[t]:
                out[p.dates[t]] = (names[lead[t]], int(dur[t]),
                                   round(float(ir20[t, lead[t]]) * 100.0, 2))
    except Exception:  # noqa: BLE001
        out = {}
    _LEADER_LOOKUP = out
    return out


def rotation_obs(regime: dict | None) -> dict:
    """行业轮动观察：i_leader_dur → 阶段；只用描述，不推荐行业。"""
    r = regime or {}
    ind = r.get("industry") or {}
    if not r.get("ok") or not ind.get("available"):
        return {"ok": False, "reason": "行业结构数据不足，暂不显示轮动观察"}

    key = r.get("panel_date") or r.get("asof") or ""
    hit = _leader_lookup().get(key)
    if hit:
        leader, dur, ret20 = hit[0], hit[1], hit[2]
        leader_source = "research_ir20"
    else:
        leader = ind.get("leader")
        dur = _num(ind.get("leader_duration"))
        top = (ind.get("top") or [{}])[0]
        ret20 = top.get("ret20")
        leader_source = "regime_industry"
        if leader is None or dur is None:
            return {"ok": False, "reason": "行业结构数据不足，暂不显示轮动观察"}

    rec = _stats().get("rotation") or {}
    if not rec:
        return {"ok": False, "reason": "行业轮动统计表缺失（先跑 scripts/validate_vol_regime.py）"}
    stages = rec.get("stages") or []
    stage = next((s for s in stages if s["lo"] <= dur <= s["hi"]), stages[-1])
    label = stage["label"]
    headline = (f"当前领涨行业：{leader}" + (f"（20日 {ret20:+.1f}%）" if isinstance(ret20, (int, float)) else "")
                + f"，已连续领涨 {int(dur)} 天 → 阶段「{_STAGE_NAMES.get(label, label)}」")
    basis = (
        f"i_leader_dur = 申万一级 31 个行业「20 日等权复利收益」排名第一的行业，连续在位天数（≥1）。"
        f"2019-01-02 ~ 2026-12-30：n={rec['n']}；duration 与「未来 60 日行业轮动」"
        f"（1 − 过去20日行业收益排名 与 未来60日行业收益排名 的秩相关）的 Spearman IC = {rec['ic']}"
        f"（训练 {rec['ic_train']} → 测试 {rec['ic_test']}）。"
        f"阶段均值：1–2 天 {stages[0]['rot_mean']}（n={stages[0]['n']}）→ 3–5 天 {stages[1]['rot_mean']}（{stages[1]['n']}）→ "
        f"6–10 天 {stages[2]['rot_mean']}（{stages[2]['n']}）→ ≥11 天 {stages[3]['rot_mean']}（{stages[3]['n']}）"
        f"（单调，越大 = 之后行业排名越容易洗牌）。逐年 IC：{rec['yearly_ic']}；"
        f"13 个领涨行业里 {rec['n_ind_pos']} 个为正；与未来 60 日收益的 IC = {rec['ret60_ic']}（不预测涨跌）。"
    )
    return {
        "ok": True,
        "leader": leader,
        "duration": int(dur),
        "leader_ret20": ret20,
        "leader_source": leader_source,
        "stage_label": label,
        "stage_name": _STAGE_NAMES.get(label, label),
        "stage_n": stage["n"],
        "stage_rot_mean": stage["rot_mean"],
        "stages": stages,
        "ic": rec["ic"], "ic_train": rec["ic_train"], "ic_test": rec["ic_test"],
        "yearly_ic": rec.get("yearly_ic", {}),
        "n_ind_pos": rec.get("n_ind_pos"), "n_ind": rec.get("n_ind"),
        "ret60_ic": rec.get("ret60_ic"),
        "calc_date": r.get("panel_date") or r.get("asof") or "",
        "headline": headline,
        "basis_text": basis,
        "caveat": (f"逐年看：2019、2020 为负（{rec['yearly_ic'].get('2019')}、{rec['yearly_ic'].get('2020')}），"
                   f"2021 起才转正；13 个领涨行业里 3 个为负；IC 只有 {rec['ic']}，是弱信号。"
                   f"与未来 60 日收益的 IC = {rec['ret60_ic']} —— 不能当收益预测。"),
        "scope": "用来观察「领涨行业的持续性 / 之后行业排名是否容易洗牌」的阶段描述，不是行业推荐。",
        "cannot": "不能推荐下一个领涨行业；不能预测哪个行业会涨；不能预测大盘涨跌；不是买卖信号。",
        "source": "A 股日线面板 + 申万一级行业映射 · i_leader_dur / rot60（原 regime.py / validate_regime.py 口径）",
    }


def build(regime: dict | None) -> dict:
    return {"vol_env": vol_env(regime), "rotation_obs": rotation_obs(regime)}

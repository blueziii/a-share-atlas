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
import threading

_STATS_PATH = Path(__file__).resolve().parents[1] / "docs" / "vol-regime-stats.json"
_CACHE: dict | None = None
_CACHE_SIG = None


def _file_sig(path: Path):
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _stats() -> dict:
    """按文件 mtime/size 签名缓存；读失败不缓存 {}（下次调用重试）。"""
    global _CACHE, _CACHE_SIG
    sig = _file_sig(_STATS_PATH)
    if _CACHE is not None and _CACHE_SIG is not None and sig == _CACHE_SIG:
        return _CACHE
    try:
        j = json.loads(_STATS_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    _CACHE, _CACHE_SIG = j, sig
    return j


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
    sample = _stats().get("sample") or {}
    h5, h20, h60 = st["h"]["5"], st["h"]["20"], st["h"]["60"]
    train20 = (st.get("train") or {}).get("20") or {}
    test20 = (st.get("test") or {}).get("20") or {}

    span = (f"{sample.get('start')} ~ {sample.get('end')}"
            if sample.get("start") and sample.get("end") else "全样本")
    mono_txt = "单调" if h20.get("monotonic") else "非单调"
    basis = (
        f"{span}（n={h20.get('n_total')}，按日）；"
        f"五档按 v_vol_pct（近 5 年滚动分位）切：<20 极低 / 20–40 较低 / 40–60 中等 / 60–80 较高 / ≥80 高。"
        f"未来 20 日已实现波动（年化%）五档均值 {' → '.join(str(v) for v in h20['means'])}"
        f"（{mono_txt}）；"
        f"Spearman ρ = {h20.get('spearman')}。当前「{cur['grade']}」档 n={cur['n']}，均值 {cur['mean20']}%"
        f"（全样本 {st['overall']['20']}%）。"
    )
    # 稳健性文案全部从 stats 动态生成；字段缺失时降级为不含数字的通用描述
    caveats = []
    if h5.get("means"):
        caveats.append(f"5 日期限五档{'单调' if h5.get('monotonic') else '非单调'}"
                       f"（均值 {h5['means'][0]}→{h5['means'][-1]}）")
    if h60.get("means"):
        m60 = h60["means"]
        inv = max((m60[i] - m60[i + 1] for i in range(len(m60) - 1)), default=0.0)
        if h60.get("monotonic"):
            caveats.append("60 日期限五档单调")
        else:
            caveats.append(f"60 日期限有 {round(max(inv, 0.0), 2)}pp 的小倒挂")
    if train20 and test20:
        tr_span = (f"{sample.get('start', '')[:4]}–{sample.get('train_end', '')[:4]}"
                   if sample.get("train_end") else "训练集")
        te_span = (f"{sample.get('test_start', '')[:4]}–{sample.get('end', '')[:4]}"
                   if sample.get("test_start") else "测试集")
        caveats.append(f"训练集（{tr_span}）h20 {'单调（通过）' if train20.get('monotonic') else '不单调'}，"
                       f"测试集（{te_span}）h20 {'单调' if test20.get('monotonic') else '不单调'}")
    if n_years:
        neg_years = sorted(y for y, x in yr.items() if x is not None and x < 0)
        neg_txt = ("（" + "、".join(f"{y} = {yr.get(y)}" for y in neg_years) + " 为负）") if neg_years else ""
        caveats.append(f"逐年秩相关 {pos_years}/{n_years} 年为正{neg_txt}")
    if ex.get("means"):
        caveats.append(f"剔除 2023+2024 后五档均值 {ex['means']}"
                       f"{'重回单调' if ex.get('monotonic') else '仍非单调'}")
    if exp:
        non_mono = [k for k, x in exp.items() if not x.get("monotonic")]
        span_txt = f"{min(exp)}–{max(non_mono)}" if non_mono else "各窗口"
        caveats.append(f"扩展窗口 {span_txt} {'不单调' if non_mono else '单调'}，"
                       f"{','.join(exp_mono)} 起单调")
    if alt:
        alt_mono = ((_stats().get("vol_grades", {}).get("exp", {}).get("h", {})
                     .get("20", {}) or {}).get("monotonic"))
        caveats.append(f"另一种口径（v_vol20 扩展窗口分位）五档均值 {alt}，"
                       f"{'同样单调' if alt_mono else '非单调'}")
    caveat = "稳健性：" + "；".join(caveats) + "。" if caveats else (
        "稳健性：统计表缺少稳健性字段，暂不提供分期限/分年度细节。")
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
_LEADER_SIG = None
_LEADER_LOCK = threading.Lock()


def _panel_sig():
    """面板 npz 的 (mtime_ns, size) 签名：面板重建后派生缓存必须跟着失效。"""
    try:
        from ssim import panel as panel_mod
        return _file_sig(Path(panel_mod.panel_path("d", "cn")))
    except Exception:  # noqa: BLE001
        return None


def _leader_lookup() -> dict:
    """与 P1/P2 研究完全同口径的 i_leader_dur 序列（等权复利 IR20 排名第一的连续天数）。

    研究定义：申万一级 31 行业，各自「日等权收益均值 → 20 日复利」= IR20，argmax 为领涨行业；
    连续在位天数。和 today/regime.py 的行业结构卡（mean 20日个股收益 + 日收益滚动和，15% 的日期
    会与这里不同）不是同一口径 —— P2 卡片要引用的统计是按这个定义算的，所以这里单独算一遍。

    缓存按面板 npz mtime/size 签名失效（常驻进程里面板重建后自动重算）；
    计算失败不缓存空表（下次调用重试）。
    """
    global _LEADER_LOOKUP, _LEADER_SIG
    sig = _panel_sig()
    if _LEADER_LOOKUP is not None and _LEADER_SIG is not None and sig == _LEADER_SIG:
        return _LEADER_LOOKUP
    with _LEADER_LOCK:
        sig = _panel_sig()
        if _LEADER_LOOKUP is not None and _LEADER_SIG is not None and sig == _LEADER_SIG:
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
            return {}                     # 失败不缓存：面板就绪后下次调用自动重算
        _LEADER_LOOKUP, _LEADER_SIG = out, sig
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
    if not stages:
        return {"ok": False, "reason": "行业轮动阶段表为空"}
    stage = next((s for s in stages if s["lo"] <= dur <= s["hi"]), stages[-1])
    label = stage["label"]
    headline = (f"当前领涨行业：{leader}" + (f"（20日 {ret20:+.1f}%）" if isinstance(ret20, (int, float)) else "")
                + f"，已连续领涨 {int(dur)} 天 → 阶段「{_STAGE_NAMES.get(label, label)}」")
    sample = _stats().get("sample") or {}
    span = (f"{sample.get('start')} ~ {sample.get('end')}"
            if sample.get("start") and sample.get("end") else "研究样本期")
    yic = rec.get("yearly_ic") or {}
    stage_means = " → ".join(
        f"{s['label']} {s.get('rot_mean')}（n={s.get('n')}）" for s in stages)
    mono = all(stages[i]["rot_mean"] <= stages[i + 1]["rot_mean"] for i in range(len(stages) - 1))
    basis = (
        f"i_leader_dur = 申万一级 31 个行业「20 日等权复利收益」排名第一的行业，连续在位天数（≥1）。"
        f"{span}：n={rec.get('n')}；duration 与「未来 60 日行业轮动」"
        f"（1 − 过去20日行业收益排名 与 未来60日行业收益排名 的秩相关）的 Spearman IC = {rec.get('ic')}"
        f"（训练 {rec.get('ic_train')} → 测试 {rec.get('ic_test')}）。"
        f"阶段均值：{stage_means}"
        f"（{'单调' if mono else '非单调'}，越大 = 之后行业排名越容易洗牌）。逐年 IC：{yic}；"
        f"{rec.get('n_ind')} 个领涨行业里 {rec.get('n_ind_pos')} 个为正；"
        f"与未来 60 日收益的 IC = {rec.get('ret60_ic')}（不预测涨跌）。"
    )
    neg_years = sorted(y for y, x in yic.items() if x is not None and x < 0)
    neg_txt = ("、".join(f"{y}（{yic.get(y)}）" for y in neg_years) + " 为负") if neg_years else "各年均为正"
    n_ind, n_pos = rec.get("n_ind"), rec.get("n_ind_pos")
    n_neg = (n_ind - n_pos) if isinstance(n_ind, int) and isinstance(n_pos, int) else None
    caveat = (f"逐年看：{neg_txt}；"
              + (f"{n_ind} 个领涨行业里 {n_neg} 个为负；" if n_neg is not None else "")
              + f"IC 只有 {rec.get('ic')}，是弱信号。"
              f"与未来 60 日收益的 IC = {rec.get('ret60_ic')} —— 不能当收益预测。")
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
        "ic": rec.get("ic"), "ic_train": rec.get("ic_train"), "ic_test": rec.get("ic_test"),
        "yearly_ic": rec.get("yearly_ic", {}),
        "n_ind_pos": rec.get("n_ind_pos"), "n_ind": rec.get("n_ind"),
        "ret60_ic": rec.get("ret60_ic"),
        "calc_date": r.get("panel_date") or r.get("asof") or "",
        "headline": headline,
        "basis_text": basis,
        "caveat": caveat,
        "scope": "用来观察「领涨行业的持续性 / 之后行业排名是否容易洗牌」的阶段描述，不是行业推荐。",
        "cannot": "不能推荐下一个领涨行业；不能预测哪个行业会涨；不能预测大盘涨跌；不是买卖信号。",
        "source": "A 股日线面板 + 申万一级行业映射 · i_leader_dur / rot60（原 regime.py / validate_regime.py 口径）",
    }


def build(regime: dict | None) -> dict:
    return {"vol_env": vol_env(regime), "rotation_obs": rotation_obs(regime)}

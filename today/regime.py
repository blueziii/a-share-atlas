# -*- coding: utf-8 -*-
"""P1 市场状态（Market Regime）：广度 / 波动 / 行业结构 / ETF 资金结构。

历史宽度、波动和行业收益由 A 股日线面板（约 5,149 只，2019 起）计算；
当日广度/涨停/行业上涨占比优先用今日全市场快照（5,584 只）。ETF 用 national 数据。
全部是描述性状态，不是预测。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import market  # noqa: E402  (today/market.py)
from ssim import panel as panel_mod  # noqa: E402

_PERIOD_YEAR = 252.0


def _pct(v) -> float | None:
    return None if v is None or not np.isfinite(v) else round(float(v), 2)


def _rolling_vol(lr: np.ndarray, w: int) -> np.ndarray:
    if len(lr) < w:
        return np.array([])
    sw = np.lib.stride_tricks.sliding_window_view(lr, w)
    return np.nanstd(sw, axis=1) * np.sqrt(_PERIOD_YEAR) * 100.0


def _limit_counts(p, t: int) -> tuple[int, int]:
    """面板内近似计算 t 日涨停/跌停家数（用于和历史前日比较）。"""
    if t < 1:
        return 0, 0
    c0, c1 = p.C[t - 1], p.C[t]
    with np.errstate(divide="ignore", invalid="ignore"):
        pct = (c1 / c0 - 1) * 100
    lu = ld = 0
    for j in np.where(np.isfinite(pct))[0]:
        th = market._limit_threshold(p.codes[j][-6:], p.names[j])
        if th is None:
            continue
        if pct[j] >= th:
            lu += 1
        elif pct[j] <= -th:
            ld += 1
    return lu, ld


def _new_high_low(p, t: int, w: int = 60) -> tuple[int, int]:
    if t + 1 < w:
        return 0, 0
    win = p.C[t - w + 1:t + 1]
    ok = np.isfinite(win).all(axis=0)
    if not ok.any():
        return 0, 0
    hi = np.nanmax(win, axis=0)
    lo = np.nanmin(win, axis=0)
    cur = p.C[t]
    return int(np.sum(ok & (cur >= hi))), int(np.sum(ok & (cur <= lo)))


def _breadth(asof: str, breadth: dict | None, p, t: int) -> dict:
    b = breadth or {}
    n = int(b.get("n") or 0)
    up = b.get("up")
    down = b.get("down")
    flat = b.get("flat")
    med = b.get("median_pct")
    src = "snapshot"
    if n <= 0:
        # 没有当日快照（历史时点回补 / 抓取失败）：用 T 日的日线面板重建；
        # 算不出就留 None，不用 0 冒充「普跌」。
        src = "panel"
        up = down = flat = med = None
        if t >= 1:
            a0, c0 = p.C[t - 1], p.C[t]
            ok = np.isfinite(a0) & np.isfinite(c0) & (a0 > 0)
            # 孤儿日防护：当日有效股票太少（单只更新造成的日期行）不算广度，
            # 避免 1 只股票决定「全市场普涨/普跌」。门槛 = 正常日有效数的 10%。
            day_valid = int(np.isfinite(c0).sum())
            col_cnt = np.isfinite(p.C).sum(axis=1)
            pos = col_cnt[col_cnt > 0]
            min_n = max(10, int(np.median(pos) * 0.1)) if pos.size else 1
            if ok.any() and day_valid >= min_n:
                r1 = c0[ok] / a0[ok] - 1.0
                n = int(ok.sum())
                up = int((r1 > 0).sum())
                down = int((r1 < 0).sum())
                flat = n - up - down
                med = round(float(np.median(r1) * 100.0), 2)
    if not n:
        src = "missing"
    up_ratio = round(float(up) / n * 100.0, 1) if (n and up is not None) else None

    def up_ratio_k(k: int) -> float | None:
        if t - k < 0:
            return None
        a = p.C[t - k]
        c = p.C[t]
        ok = np.isfinite(a) & np.isfinite(c) & (a > 0)
        if not ok.any():
            return None
        return round(float(np.mean(c[ok] / a[ok] - 1 > 0) * 100.0), 1)

    hi, lo = _new_high_low(p, t, 60)
    phi, plo = _new_high_low(p, t - 1, 60) if t >= 60 else (0, 0)
    lu_panel, ld_panel = _limit_counts(p, t - 1)
    lu = b.get("limit_up")
    ld = b.get("limit_down")
    if lu is None:
        lu, _ = _limit_counts(p, t)
    if ld is None:
        _, ld = _limit_counts(p, t)

    up5 = up_ratio_k(5)
    up20 = up_ratio_k(20)
    if up_ratio is None:
        state = "—"
    elif up_ratio >= 60 and (up5 is None or up5 >= 55):
        state = "扩散中"
    elif up_ratio <= 40 and (up20 is None or up20 <= 50):
        state = "收缩中"
    elif up_ratio > 55:
        state = "偏强"
    elif up_ratio < 45:
        state = "偏弱"
    else:
        state = "分化"          # 45%~55%：多空胶着（原 >=50/<=50 写法使该分支不可达）
    return {
        "state": state, "up_ratio": up_ratio, "median_pct": med,
        "up5_ratio": up5, "up20_ratio": up20,
        "new_high_60": hi, "new_low_60": lo,
        "new_high_delta": hi - phi, "new_low_delta": lo - plo,
        "limit_up": lu, "limit_down": ld,
        "limit_up_delta": (None if lu is None else int(lu) - lu_panel),
        "limit_down_delta": (None if ld is None else int(ld) - ld_panel),
        "n": n, "source": src,
    }


def _volatility(p, t: int) -> dict:
    mkt = np.asarray(p.mkt, dtype=float)
    lr = np.diff(np.log(mkt))
    w20, w60 = _rolling_vol(lr, 20), _rolling_vol(lr, 60)

    def at(arr, w):
        i = t - w
        return float(arr[i]) if 0 <= i < len(arr) and np.isfinite(arr[i]) else None

    v20, v60 = at(w20, 20), at(w60, 60)
    v20_prev5 = at(w20, 25)
    # w20[i] 的口径是「截至 i+20 日」的 20 日波动；当前值在 w20[t-20]，
    # 历史分位只能在它之前（含）的 1,250 个 w20 值里排，不能切到 t（那会包含未来 20 天）。
    end = t - 20
    hist = w20[max(0, end - 1250 + 1):end + 1] if len(w20) and end >= 0 else np.array([])
    hist = hist[np.isfinite(hist)]
    vp = round(float(np.mean(hist <= v20) * 100.0), 1) if v20 is not None and len(hist) else None
    if vp is None:
        v_state = "—"
    elif vp >= 80:
        v_state = "偏高"
    elif vp >= 60:
        v_state = "中性偏高"
    elif vp <= 20:
        v_state = "偏低"
    elif vp <= 40:
        v_state = "中性偏低"
    else:
        v_state = "中等"

    start = max(0, t - 1250 + 1)
    lev = mkt[start:t + 1]
    run_max = np.maximum.accumulate(lev)
    dd = lev / run_max - 1.0
    mdd = float(dd.min() * 100.0) if len(dd) else None
    cur_dd = float(dd[-1] * 100.0) if len(dd) else None
    delta5 = None if v20 is None or v20_prev5 is None else round(v20 - v20_prev5, 2)
    if v20 is not None and v60 is not None and delta5 is not None:
        if v20 > v60 * 1.05 and delta5 > 0.3:
            trend = "扩大"
        elif v20 < v60 * 0.95 and delta5 < -0.3:
            trend = "收敛"
        else:
            trend = "平稳"
    else:
        trend = "—"
    return {"state": v_state, "vol20_pct": _pct(v20), "vol60_pct": _pct(v60),
            "vol20_percentile": vp, "vol20_delta5_pt": delta5, "vol_trend": trend,
            "mdd_5y_pct": _pct(mdd), "current_dd_pct": _pct(cur_dd),
            "mkt_last": _pct(mkt[t])}


def _industry(p, t: int, sectors: list[dict] | None) -> dict:
    sw1 = market.load_sw1()
    groups: dict[str, list[int]] = {}
    for j, c in enumerate(p.codes):
        s = sw1.get(str(c)[-6:])
        if s:
            groups.setdefault(s, []).append(j)
    if not groups:
        return {"available": False, "reason": "没有行业映射"}
    secmap = {x.get("name"): x for x in (sectors or []) if x.get("name")}
    mkt_r20 = None
    if t >= 20:
        a0, c0 = p.C[t - 20], p.C[t]
        ok = np.isfinite(a0) & np.isfinite(c0) & (a0 > 0)
        if ok.any():
            mkt_r20 = float(np.mean(c0[ok] / a0[ok] - 1) * 100)

    def ret_k(jj, k):
        if t - k < 0:
            return None
        a, c = p.C[t - k, jj], p.C[t, jj]
        ok = np.isfinite(a) & np.isfinite(c) & (a > 0)
        if not ok.any():
            return None
        return round(float(np.mean(c[ok] / a[ok] - 1) * 100.0), 2)

    rows = []
    for name, jj in groups.items():
        r5, r20, r60 = ret_k(jj, 5), ret_k(jj, 20), ret_k(jj, 60)
        info = secmap.get(name) or {}
        upn, sn = info.get("up"), info.get("n")
        up_ratio = round(upn / sn * 100.0, 1) if upn is not None and sn else None
        rel20 = None if r20 is None or mkt_r20 is None else round(r20 - mkt_r20, 2)
        rows.append({"name": name, "ret5": r5, "ret20": r20, "ret60": r60,
                     "rel20": rel20, "up_ratio": up_ratio, "n": info.get("n")})
    rows.sort(key=lambda x: -(x["ret20"] if x["ret20"] is not None else -1e9))

    # 行业日收益（等权）→ 20 日滚动排名，用于领涨持续时间 & 集中度变化
    # 全 NaN 行（孤儿日/停牌）nanmean 会告警，抑制之；下游 roll20_at 用 nansum 已安全。
    sr = {}
    with np.errstate(invalid="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            for name, jj in groups.items():
                cur, prev = p.C[1:, jj], p.C[:-1, jj]
                with np.errstate(divide="ignore", invalid="ignore"):
                    rr = cur / prev - 1
                sr[name] = np.nanmean(rr, axis=1)

    def roll20_at(tt):
        if tt < 20:
            return None
        return {name: float(np.nansum(sr[name][tt - 20:tt])) for name in groups}

    leader = rows[0]["name"] if rows else None
    duration = 0
    for tt in range(t, max(19, t - 120), -1):
        vals = roll20_at(tt)
        if not vals:
            break
        top = max(vals, key=vals.get)
        if top == leader:
            duration += 1
        else:
            break

    def top3_share(vals):
        if not vals:
            return None
        pv = np.array([max(v, 0.0) for v in vals.values()])
        total = float(pv.sum())
        if total <= 1e-9:
            return None
        pv.sort()
        return round(float(pv[-3:].sum() / total * 100.0), 1)

    now_vals = {r["name"]: (r["ret20"] / 100.0 if r["ret20"] is not None else 0.0) for r in rows}
    positive_n = sum(1 for v in now_vals.values() if v > 0)
    top3_now = top3_share(now_vals) if positive_n >= 3 else None
    prev_vals = roll20_at(t - 20)
    top3_prev = top3_share(prev_vals) if prev_vals and sum(1 for v in prev_vals.values() if v > 0) >= 3 else None
    # ret20 在 rows 里是百分数，换成比例供 top3_share 与其他窗口统一
    if mkt_r20 is not None and mkt_r20 < 0 and positive_n <= 3:
        state = "普跌"
    elif (top3_now is not None and top3_now >= 55) or duration >= 5:
        state = "集中"
    else:
        state = "分化"
    return {
        "available": True, "asof": p.dates[t], "n": len(groups),
        "state": state, "top": rows[:5], "bottom": rows[-3:][::-1],
        "leader": leader, "leader_duration": duration,
        "top3_share_pct": top3_now,
        "positive_n": positive_n,
        "top3_share_change_pt": (None if top3_now is None or top3_prev is None
                                 else round(top3_now - top3_prev, 1)),
        "market_ret20": _pct(mkt_r20),
    }


def _etf(national: dict | None) -> dict:
    n = national or {}
    if not n.get("ok") or n.get("totals") is None:
        return {"available": False, "state": "待确认",
                "reason": (n.get("data_status") or {}).get("detail") or n.get("reason") or "ETF 数据不足"}
    t = n.get("totals") or {}
    core = [r for r in (n.get("core") or []) if r.get("money_yi") is not None]
    hist = [h for h in (n.get("history") or []) if h.get("money_yi") is not None]
    last5 = hist[-5:]
    sum5 = round(sum(float(h["money_yi"]) for h in last5), 1) if last5 else None
    dirn = 0
    streak = 0
    for h in reversed(hist):
        v = float(h["money_yi"])
        s = 1 if v > 0 else (-1 if v < 0 else 0)
        if not s:
            break
        if dirn == 0:
            dirn, streak = s, 1
        elif s == dirn:
            streak += 1
        else:
            break
    top = max(core, key=lambda r: r["money_yi"]) if core else None
    bot = min(core, key=lambda r: r["money_yi"]) if core else None

    def group(alias):
        for key in ("沪深300", "中证500", "上证50", "创业板", "科创50"):
            if key in str(alias):
                return key
        return "其他宽基"
    groups: dict[str, float] = {}
    for r in core:
        groups[group(r.get("name"))] = groups.get(group(r.get("name")), 0.0) + float(r["money_yi"])
    group_rows = sorted([{"name": k, "money_yi": round(v, 1)} for k, v in groups.items()],
                        key=lambda x: -x["money_yi"])
    spread = (round(group_rows[0]["money_yi"] - group_rows[-1]["money_yi"], 1)
              if len(group_rows) >= 2 else None)
    if dirn > 0 and streak >= 2:
        state = "持续净申购"
    elif dirn < 0 and streak >= 2:
        state = "持续净赎回"
    elif float(t.get("money_yi") or 0) > 0:
        state = "净申购"
    elif float(t.get("money_yi") or 0) < 0:
        state = "净赎回"
    else:
        state = "待确认"
    return {"available": True, "state": state, "date": n.get("date"),
            "today_money_yi": _pct(t.get("money_yi")), "last5_money_yi": sum5,
            "streak_days": streak, "streak_dir": ("净申购" if dirn > 0 else "净赎回" if dirn < 0 else None),
            "top_inflow": ({"name": top.get("name"), "money_yi": top.get("money_yi")} if top else None),
            "top_outflow": ({"name": bot.get("name"), "money_yi": bot.get("money_yi")} if bot else None),
            "group_spread_yi": spread, "groups": group_rows,
            "data_status": (n.get("data_status") or {}).get("status"),
            "data_status_label": (n.get("data_status") or {}).get("label")}


def build(asof: str, breadth: dict | None = None, sectors: list[dict] | None = None,
          national: dict | None = None) -> dict:
    """返回首页 P1 市场状态块。panel 缺失时返回 ok=False，不阻塞首页其他数据。"""
    if not asof:
        return {"ok": False, "reason": "行情日期缺失（指数行情抓取失败），暂不计算市场状态"}
    try:
        p = panel_mod.load("d", "cn")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"日线面板不可用：{e}"}
    if not p.dates:
        return {"ok": False, "reason": "日线面板为空"}
    if asof in p.dates:
        t = p.dates.index(asof)
    else:
        t = int(np.searchsorted(p.dates, asof, side="right") - 1)
    if t < 60:
        return {"ok": False, "reason": "历史数据不足以计算市场状态"}
    out = {
        "ok": True, "asof": asof, "panel_date": p.dates[t],
        "breadth": _breadth(asof, breadth, p, t),
        "volatility": _volatility(p, t),
        "industry": _industry(p, t, sectors),
        "etf": _etf(national),
    }
    out["summary"] = " · ".join([
        f"广度{out['breadth'].get('state')}",
        f"波动{out['volatility'].get('state')}（{out['volatility'].get('vol_trend')}）",
        f"行业{out['industry'].get('state')}",
        f"ETF {out['etf'].get('state')}",
    ])
    return out

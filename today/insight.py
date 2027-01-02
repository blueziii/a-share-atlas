# -*- coding: utf-8 -*-
"""A股·今日：规则化的「今日市场解读」。

只吃 `/api/today` 已经拿到的当日数据，**不调 AI、不编数字**。输出分三层：

    facts       原始事实（数字直接从 payload 取）
    inferences  分析推断（固定阈值 / 简单比较算出来的读法；每条都写清依据）
    uncertainty 不确定 / 不能推出什么

数据不够（比如全市场家数缺失、中位数没有）就直接 `ok=False` 并说明缺什么——不硬编。
文案/阈值都在这一个文件里，`tests/test_v1_upgrade.py` 会拿真实缓存与缺数据样例跑。
"""
from __future__ import annotations


def _num(v):
    try:
        f = float(v)
        return f if f == f else None  # NaN -> None
    except (TypeError, ValueError):
        return None


def _amt(yi):
    """亿元 → 万亿/亿 的短写法（与前端 amt() 同口径）。"""
    v = _num(yi)
    if v is None:
        return None
    if abs(v) >= 10000:
        return f"{v / 10000:.2f} 万亿"
    return f"{round(v)} 亿"


def _signed(v, nd=2, suffix=""):
    if v is None:
        return "—"
    return f"{v:+.{nd}f}{suffix}"


def _find_index(idx, code):
    for x in idx or []:
        if x.get("code") == code:
            return x
    return None


def build(j: dict | None) -> dict:
    """返回结构化解读。`j` 可以是 /api/today 的完整 payload。"""
    j = j or {}
    b = j.get("breadth") or {}
    idx = j.get("indexes") or []
    missing: list[str] = []

    # 数据状态先过一遍：指数 / 股票快照 不是正常（或延迟）→ 不拿残缺快照硬生成解读
    dq = j.get("data_quality") or {}
    for mk in ("indexes", "stocks"):
        m = (dq.get("modules") or {}).get(mk) or {}
        st = m.get("status")
        if st and st not in ("normal", "delayed"):
            return {"ok": False, "asof": j.get("asof"),
                    "reason": f"{m.get('name') or mk} 数据状态「{m.get('label') or st}」，快照不完整，今天不生成解读。",
                    "missing": [mk]}

    n = _num(b.get("n"))
    up, down, flat = _num(b.get("up")), _num(b.get("down")), _num(b.get("flat"))
    med = _num(b.get("median_pct"))
    if not n or n < 500 or up is None or down is None or med is None:
        missing.append("全市场涨跌家数 / 涨跌中位数")
    if not idx:
        missing.append("主要指数")
    if missing:
        return {"ok": False, "asof": j.get("asof"),
                "reason": "关键数据不足（" + "；".join(missing) + "），今天不生成解读。",
                "missing": missing}

    flat = flat or 0.0
    total = up + down + flat
    up_ratio = up / total * 100 if total else None

    # ---- 交易日基调：固定阈值 ----
    if up_ratio is not None and up_ratio >= 65:
        label, tone = "普涨", "strong"
    elif up_ratio is not None and up_ratio >= 55:
        label, tone = "偏强", "strong"
    elif up_ratio is not None and up_ratio <= 35:
        label, tone = "普跌", "weak"
    elif up_ratio is not None and up_ratio <= 45:
        label, tone = "偏弱", "weak"
    else:
        label, tone = "分化", "mixed"

    sh = _find_index(idx, "sh000001") or idx[0]
    hs = _find_index(idx, "sh000300")
    sh_pct = _num(sh.get("pct"))
    hs_pct = _num(hs.get("pct")) if hs else None
    lu, ld = _num(b.get("limit_up")), _num(b.get("limit_down"))
    amount = _num(b.get("amount_yi"))

    # ---- 主要指数与个股中位数：只陈述读数差，不推断权重/风格（P4 审查修正） ----
    diff_txt = ""
    if sh_pct is not None and med is not None:
        d = med - sh_pct
        base = (f"个股涨跌中位数 {med:+.2f}%，上证指数 {sh_pct:+.2f}%，两者相差 {abs(d):.2f} 个百分点")
        tail = ("两者口径不同：中位数是全部个股（等权），上证是市值加权指数；"
                "这个差值只说明当日两个读数不同，不能直接推断权重股拖累或大小盘风格。")
        if d <= -0.5:
            diff_txt = base + "（中位数低于上证）。" + tail
        elif d >= 0.5:
            diff_txt = base + "（中位数高于上证）。" + tail
        else:
            diff_txt = base + "（基本同步）。" + tail

    # ---- 涨停 / 跌停（经验阈值，写明） ----
    limit_txt = ""
    if lu is not None and ld is not None:
        if ld >= 20 and ld > lu:
            limit_txt = f"跌停 {ld:.0f} 家 > 涨停 {lu:.0f} 家 → 短线情绪偏冷。"
        elif lu >= 40 and lu > ld * 2:
            limit_txt = f"涨停 {lu:.0f} 家明显多于跌停 {ld:.0f} 家 → 短线情绪偏暖。"
        else:
            limit_txt = f"涨停 {lu:.0f} 家、跌停 {ld:.0f} 家，短线情绪中性。"

    # ---- 波动（来自 regime.volatility；有历史验证的一条） ----
    vol_txt = ""
    rg = j.get("regime") or {}
    v = rg.get("volatility") or {}
    v20, vp = _num(v.get("vol20_pct")), _num(v.get("vol20_percentile"))
    if rg.get("ok") and v20 is not None:
        pctl_txt = f"近 5 年分位 {vp:.0f}%" if vp is not None else "近 5 年分位暂缺"
        vol_txt = (f"20 日年化波动 {v20:.1f}%（{pctl_txt}），"
                   f"状态「{v.get('state') or '—'}」")
        if v.get("vol_trend"):
            vol_txt += f"、近期{ v.get('vol_trend') }"
        vol_txt += "。"
        vol_txt += "历史验证：波动率水平对未来已实现波动有稳定预测力（IC≈0.46），但不判断涨跌方向。"

    # ---- 行业 ----
    sec = [s for s in (j.get("sectors") or []) if _num(s.get("pct")) is not None]
    sec_txt = ""
    if len(sec) >= 3:
        ss = sorted(sec, key=lambda x: -_num(x.get("pct")))
        top, bot = ss[0], ss[-1]
        pos = sum(1 for s in sec if _num(s.get("pct")) > 0)
        sec_txt = (f"申万一级 {len(sec)} 个行业中 {pos} 个上涨；领涨 {top.get('name')} "
                   f"{_signed(_num(top.get('pct')))}%，领跌 {bot.get('name')} "
                   f"{_signed(_num(bot.get('pct')))}%（行业内等权平均）。")

    # ---- ETF 资金（regime.etf 或 national） ----
    e = rg.get("etf") or {}
    etf_txt = ""
    if e.get("available"):
        m1, m5, streak = _num(e.get("today_money_yi")), _num(e.get("last5_money_yi")), _num(e.get("streak_days"))
        streak_txt = (f"连续 {streak:.0f} 天{e.get('streak_dir') or ''}" if streak is not None
                      else "连续天数暂缺")
        etf_txt = (f"核心池 ETF 当日估算净申购 {_signed(m1, 1)} 亿元，近 5 日累计 {_signed(m5, 1)} 亿元，"
                   f"{streak_txt}（份额公示日 {e.get('date') or '—'}）。")
        if m5 is not None and m5 > 0:
            etf_txt += "按份额法估算为净申购（只描述份额变化，不等于市场资金流入）。"
        elif m5 is not None and m5 < 0:
            etf_txt += "按份额法估算为净赎回（只描述份额变化，不等于市场资金流出）。"
    elif j.get("national", {}).get("ok"):
        t = j["national"].get("totals") or {}
        etf_txt = (f"核心池 ETF 当日份额变动 {_signed(_num(t.get('delta_yi')), 1)} 亿份，"
                   f"估算净申购 {_signed(_num(t.get('money_yi')), 1)} 亿元。")

    facts = [
        {"label": "上证指数",
         "value": (f"{_num(sh.get('price')):.2f}  {_signed(sh_pct)}%"
                   if _num(sh.get("price")) is not None and sh_pct is not None else "—")},
        {"label": "涨跌家数", "value": f"涨 {up:.0f} / 平 {flat:.0f} / 跌 {down:.0f}"},
        {"label": "上涨占比", "value": f"{up_ratio:.1f}%" if up_ratio is not None else "—"},
        {"label": "涨跌中位数", "value": f"{med:+.2f}%"},
        {"label": "全市场成交额", "value": _amt(amount) or "—"},
        {"label": "涨停 / 跌停", "value": f"{lu:.0f} / {ld:.0f}" if lu is not None and ld is not None else "—"},
    ]

    inferences = [
        {"title": "涨跌宽度",
         "text": f"全市场上涨 {up:.0f} 家、下跌 {down:.0f} 家，上涨占比 {up_ratio:.1f}% → 判为「{label}」"
                 f"（固定阈值：≥65% 普涨、≤35% 普跌，其余看 45%/55% 分偏弱/偏强/分化）。"},
    ]
    if diff_txt:
        inferences.append({"title": "指数与个股", "text": diff_txt,
                            "basis": f"上证 {_signed(sh_pct)}% vs 中位数 {med:+.2f}%（两个口径并列，不做因果推断）"})
    if limit_txt:
        inferences.append({"title": "涨停 / 跌停", "text": limit_txt, "basis": "经验阈值，非预测。"})
    if vol_txt:
        inferences.append({"title": "波动与风险", "text": vol_txt})
    if sec_txt:
        inferences.append({"title": "行业强弱", "text": sec_txt})
    if etf_txt:
        inferences.append({"title": "ETF 资金", "text": etf_txt})

    # ---- 第一层 一句话 ----
    head_bits = [f"{label}日", f"涨 {up:.0f} / 跌 {down:.0f}",
                 f"中位数 {med:+.2f}%"]
    if sh_pct is not None:
        head_bits.append(f"上证 {_signed(sh_pct)}%")
    headline = " · ".join(head_bits)
    summary = (f"全市场上涨占比 {up_ratio:.1f}%，{label}；{diff_txt}" if diff_txt
               else f"全市场上涨占比 {up_ratio:.1f}%，{label}。")
    if vol_txt:
        pctl_short = f"近5年分位 {vp:.0f}%" if vp is not None else "分位暂缺"
        summary += f" 20日波动 {v20:.1f}%（{pctl_short}）。"
    if etf_txt and e.get("last5_money_yi") is not None:
        summary += f" 核心池 ETF 近5日估算净申购 {_signed(_num(e.get('last5_money_yi')), 1)} 亿元。"

    uncertainty = [
        "以上是规则化描述：事实来自当日公开数据；推断按固定阈值 / 简单比较得出，不是对后市的预测，也不是买卖建议。",
        "历史样本外验证（docs/regime-validation.md）里，只有「波动率 → 未来已实现波动」通过全部检验；"
        "广度、行业集中度、ETF 资金对未来涨跌 / 回撤没有稳定预测力。",
        "涨跌家数、涨跌中位数是全市场快照口径；ETF 份额为 T 日盘后公示，金额 = 份额变化 × 当日收盘价 的近似，不等于「国家队」实盘。",
    ]
    dq = j.get("data_quality") or {}
    if dq.get("overall") and dq.get("overall") != "normal":
        uncertainty.append(f"数据状态：{dq.get('overall_label') or dq.get('overall')} —— 有模块不是最新/完整数据，相关结论请打折。")
    if not e.get("available"):
        uncertainty.append("ETF 资金数据本期不可用（已公布份额不足/延迟），解读未包含 ETF。")

    return {
        "ok": True,
        "asof": j.get("asof"),
        "tone": tone,
        "label": label,
        "headline": headline,
        "summary": summary,
        "facts": facts,
        "inferences": inferences,
        "uncertainty": uncertainty,
        "missing": [],
    }

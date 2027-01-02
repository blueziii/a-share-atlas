# -*- coding: utf-8 -*-
"""P5 · 市场温度 / 波动历史（从 A 股日线面板复算）+ 今日快照同口径对照。

接口：GET /api/market_history

数据来源
  · 历史：ssim.panel.load("d", "cn")（A 股日线面板，5,149 只，2019-01-02 起，等权全市场）
  · 今日：today/data/stocks_cache.json（全市场快照）∩ 面板代码 → 同口径
          全市场快照另列（5,586 只，含北交所 361 只），【不】并入历史序列 / 20 日均线

口径（与现有 today/regime.py、today/market.py 完全一致）
  · up_ratio   = 当日涨幅 > 0 的家数 / 有涨跌幅的家数 × 100（%）
  · median_pct = 当日涨跌幅中位数（%）
  · vol20      = 等权全市场指数 p.mkt 的对数收益 20 日滚动 std × √252 × 100（%）
  · vol20_pctl = 截至当日 w20 在过去 1,250 个 w20 值中的分位（与 regime._volatility 同口径）
  · limit_up / limit_down：与 today/market._limit_threshold 同阈值
  · up_ratio_ma20：20 日均值，仅用历史面板（【不】含今日快照）

缓存
  · today/data/market_history.json；按 (panel_d.npz, stocks_cache.json, today_cache.json)
    的 (mtime_ns, size) 签名失效；内存一层。签名没变就直接返回。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import market as market_mod  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402
from _util import RefreshGate, dumps_clean  # noqa: E402

DATA = HERE / "data"
PATH = DATA / "market_history.json"

THRESHOLDS = {
    "up_ratio_high": 65,
    "up_ratio_low": 35,
    "note": "65% / 35% 是描述性经验阈值（≥65% 称普涨、≤35% 称普跌），用来给当日读数起名字，"
            "不是预测模型、不是概率，也不构成买卖信号。",
}

NOTE = (
    "历史序列（2019-01-02 起）只用 A 股日线面板的 5,149 只（沪深，不含北交所）；"
    "今日快照分成「同口径 5,149 只（快照 ∩ 面板）」与「全市场 5,586 只（含北交所 361 只）」两个口径，"
    "两者都不并入历史序列、也不进 20 日均线。"
    "20 日均线只由历史面板计算。历史上「上涨家数占比」不能预测之后涨跌，不是买卖信号。"
)

_CACHE: dict = {"sig": None, "payload": None}


def _sig() -> str:
    """签名：数据文件 (mtime_ns, size) 的 md5。"""
    import hashlib
    files = [DATA / "stocks_cache.json", DATA / "today_cache.json"]
    try:
        files.append(Path(panel_mod.panel_path("d", "cn")))
    except Exception:  # noqa: BLE001
        pass
    items = [("schema", 4)]          # 结构/口径变更时 bump → 旧缓存自动失效（4=孤儿日广度防护）
    for f in files:
        try:
            st = f.stat()
            items.append((f.name, st.st_mtime_ns, st.st_size))
        except OSError:
            items.append((f.name, 0, 0))
    return hashlib.md5(json.dumps(items).encode()).hexdigest()


# --------------------------------------------------------------------------- #
# 股票代码集合一致性（P5 用户意见：补充股票代码集合一致性校验）
# --------------------------------------------------------------------------- #
def _code6(v) -> str:
    """把各种写法归一到 6 位股票代码：600000 / sh600000 / SH600000 / 600000.SH / 1 → 000001。"""
    s = str(v if v is not None else "").strip().lower()
    if not s:
        return ""
    if s.startswith(("sh", "sz", "bj")) and len(s) > 2:
        s = s[2:]
    elif "." in s:
        s = s.split(".", 1)[0]
    s = s.strip()
    if not s.isdigit():
        return ""
    s = s.zfill(6) if len(s) <= 6 else s[-6:]
    return s if len(s) == 6 else ""


def dedupe_snapshot_rows(rows: list) -> tuple:
    """按规范化 6 位代码去重（保留第一条）。

    返回 (unique_rows, duplicate_count, duplicate_codes, invalid_count)
    · duplicate_count = 多出来的重复行数（3 条同一代码 → 2）
    · duplicate_codes = 有重复的代码样例（最多 20 个）
    · invalid_count   = 代码无法解析的行数
    """
    seen, out, extra, invalid = set(), [], {}, 0
    for r in rows or []:
        c = _code6((r or {}).get("code"))
        if not c:
            invalid += 1
            continue
        if c in seen:
            extra[c] = extra.get(c, 0) + 1
            continue
        seen.add(c)
        out.append(r)
    dup_codes = sorted(extra.keys())[:20]
    return out, sum(extra.values()), dup_codes, invalid


def stock_code_consistency(snapshot_rows: list, panel_codes) -> dict:
    """比较「全市场快照」与「日线面板」的股票代码集合（P5 审查加强）。

    - snapshot_n / panel_n：两侧各自去重后的 6 位代码数
    - matched：交集数；only_snapshot / only_panel：两侧独有数
    - duplicate_count / duplicate_codes：快照里的重复代码（重复行数与样例）
    - invalid_count：无法解析成 6 位代码的行数
    - complete：只有 only_panel==0 且 duplicate_count==0 且 invalid_count==0 才为 True
    """
    rows = snapshot_rows or []
    uniq, dup_count, dup_codes, invalid = dedupe_snapshot_rows(rows)
    snap6 = {_code6((r or {}).get("code")) for r in uniq}
    snap6.discard("")
    panel6 = set()
    for c in panel_codes or []:
        c6 = _code6(c)
        if c6:
            panel6.add(c6)
    matched = snap6 & panel6
    return {
        "snapshot_rows": len(rows),
        "snapshot_n": len(snap6),
        "panel_n": len(panel6),
        "matched": len(matched),
        "only_snapshot": len(snap6 - panel6),
        "only_panel": len(panel6 - snap6),
        "duplicate_count": dup_count,
        "duplicate_codes": dup_codes,
        "invalid_count": invalid,
        "complete": (len(panel6 - snap6) == 0 and dup_count == 0 and invalid == 0),
    }


def _brief_breadth(b: dict) -> dict:
    """把 market.compute_breadth 的结果裁成 market_history 需要的字段。"""
    n = int(b.get("n") or 0)
    up = b.get("up")
    return {
        "n": n, "up": up, "down": b.get("down"), "flat": b.get("flat"),
        "up_ratio": round(up / n * 100.0, 2) if (n and up is not None) else None,
        "median_pct": b.get("median_pct"),
        "limit_up": b.get("limit_up"), "limit_down": b.get("limit_down"),
    }


def _today_snapshot(p) -> dict | None:
    """读 today_cache + stocks_cache，算出两个口径的今日快照。

    返回 {"date":..., "panel":{...}|None, "all":{...}, "match":{...}} 或 None。
    """
    tc_path = DATA / "today_cache.json"
    sc_path = DATA / "stocks_cache.json"
    if not sc_path.exists():
        return None
    try:
        sc = json.loads(sc_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    rows = sc.get("rows") or []
    if not rows:
        return None
    asof = None
    if tc_path.exists():
        try:
            asof = (json.loads(tc_path.read_text(encoding="utf-8")) or {}).get("asof")
        except Exception:  # noqa: BLE001
            asof = None
    if not asof:
        return None

    raw_rows = rows
    # 重复代码不能参与统计：先按规范化代码去重（保留第一条）
    rows, dup_count, dup_codes, invalid = dedupe_snapshot_rows(raw_rows)
    if not rows:
        return None
    match = stock_code_consistency(raw_rows, p.codes)
    panel6 = {_code6(c) for c in p.codes}
    panel6.discard("")
    matched = [r for r in rows if _code6(r.get("code")) in panel6]
    b_all = _brief_breadth(market_mod.compute_breadth(rows))
    b_panel = _brief_breadth(market_mod.compute_breadth(matched)) if matched else None
    return {
        "date": asof,
        "panel": b_panel,
        "all": b_all,
        "match": match,
        "dedupe": {"duplicate_count": dup_count, "duplicate_codes": dup_codes,
                   "invalid_count": invalid, "rows_after": len(rows)},
    }


# --------------------------------------------------------------------------- #
# 计算
# --------------------------------------------------------------------------- #
def _panel_series(p):
    T, N = p.T, p.N
    dates = list(p.dates)
    C = p.C

    # vol20 / 滚动分位（与 today/regime._volatility 同口径）
    mkt = np.asarray(p.mkt, dtype=float)
    lr = np.diff(np.log(mkt))
    w20c = np.lib.stride_tricks.sliding_window_view(lr, 20)
    w20c = np.nanstd(w20c, axis=1) * np.sqrt(252.0) * 100.0       # 下标 i ↔ 截止日 i+20
    vol20 = [None] * T
    for i in range(len(w20c)):
        vol20[i + 20] = round(float(w20c[i]), 2)
    pctl = [None] * T
    for i in range(1250 - 1, len(w20c)):
        h = w20c[i - 1249:i + 1]
        h = h[np.isfinite(h)]
        if len(h) >= 250:
            pctl[i + 20] = round(float(np.mean(h <= w20c[i]) * 100.0), 1)

    # 阈值表（与 today/market._limit_threshold 相同）
    th = np.full(N, np.nan)
    names = [str(x) for x in p.names]
    for j, c in enumerate(p.codes):
        c6 = str(c)[-6:]
        nm = names[j].upper()
        if nm.startswith(("N", "C")) and len(nm) >= 2:
            continue
        if c6.startswith(("30", "68")):
            th[j] = 19.5
        elif c6.startswith(("43", "83", "87", "92", "82")):
            th[j] = 29.5
        elif "ST" in nm:
            th[j] = 4.9
        else:
            th[j] = 9.8

    up_ratio = [None] * T
    med = [None] * T
    lu = [None] * T
    ld = [None] * T
    # 孤儿日防护：单只更新可能造出「只有 1 只股票有数据」的日期行，
    # 其广度/中位数是假值（0%/100%）。有效样本不足正常日 10% 的日子不参与统计。
    valid_cnt = np.isfinite(C).sum(axis=1)
    pos_cnt = valid_cnt[valid_cnt > 0]
    min_n = max(10, int(np.median(pos_cnt) * 0.1)) if pos_cnt.size else 1
    for t in range(1, T):
        r = C[t] / C[t - 1] - 1.0
        ok = np.isfinite(r) & (C[t - 1] > 0)
        n = int(ok.sum())
        if not n or int(valid_cnt[t]) < min_n:
            continue
        rr = r[ok] * 100.0
        up_ratio[t] = round(float(np.mean(rr > 0) * 100.0), 1)
        med[t] = round(float(np.median(rr)), 2)
        tt = th[ok]
        lu[t] = int(np.sum((rr >= tt) & np.isfinite(tt)))
        ld[t] = int(np.sum((rr <= -tt) & np.isfinite(tt)))

    ma20 = [None] * T
    for t in range(T):
        seg = [x for x in up_ratio[max(0, t - 19):t + 1] if x is not None]
        if len(seg) >= 10:
            ma20[t] = round(sum(seg) / len(seg), 1)

    return dates, up_ratio, ma20, med, vol20, pctl, lu, ld


def build_payload() -> dict:
    """完整计算一次（不读缓存）。"""
    try:
        p = panel_mod.load("d", "cn")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": "日线面板不可用：" + str(e)[:160]}
    if not p.dates:
        return {"ok": False, "reason": "日线面板为空"}

    dates, up_ratio, ma20, med, vol20, pctl, lu, ld = _panel_series(p)
    T = len(dates)
    panel_last = dates[-1]

    snap = _today_snapshot(p)
    asof = snap["date"] if snap else panel_last

    all_dates = list(dates)
    arrays = {"up_ratio": up_ratio, "up_ratio_ma20": ma20, "median_pct": med,
              "vol20": vol20, "vol20_pctl": pctl, "limit_up": lu, "limit_down": ld}
    if asof > panel_last:
        all_dates = dates + [asof]
        arrays = {k: (v + [None]) for k, v in arrays.items()}
    elif asof < panel_last:
        snap = None

    if snap is not None and snap.get("date") == asof:
        today = {"date": asof, "panel": snap.get("panel"), "all": snap.get("all"),
                 "match": snap.get("match")}
        # 面板最后一天之后才有「今日」；若 panel 已覆盖 asof，则 panel 与 all 都为 None
        if asof == panel_last:
            today["panel"] = None
            today["all"] = None
    else:
        today = {"date": asof, "panel": None, "all": None, "match": None}

    out = {
        "ok": True,
        "asof": asof,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": {
            "name": "A 股日线面板（5,149 只，沪深，等权）",
            "history": "ssim.panel.load('d','cn') · 2019-01-02 起",
            "today": "today/data/stocks_cache.json（全市场快照）∩ 面板代码",
            "vol": "等权全市场指数 p.mkt 的对数收益 20 日滚动 std × √252",
        },
        "panel": {"n": p.N, "start": dates[0], "last": panel_last,
                  "universe": "A 股日线面板（沪深，不含北交所）"},
        "today": today,
        "dates": all_dates,
        "up_ratio": arrays["up_ratio"],
        "up_ratio_ma20": arrays["up_ratio_ma20"],
        "median_pct": arrays["median_pct"],
        "vol20": arrays["vol20"],
        "vol20_pctl": arrays["vol20_pctl"],
        "limit_up": arrays["limit_up"],
        "limit_down": arrays["limit_down"],
        "thresholds": dict(THRESHOLDS),
        "note": NOTE,
        "missing": [],
    }
    # ---- 显式校验（assert 在 python -O 下会被剥离）：不变量破坏 → 友好降级 ----
    def _bad(reason):
        return {"ok": False, "reason": "市场历史数据校验失败：" + reason}

    if len(set(all_dates)) != len(all_dates):
        return _bad("dates 有重复")
    if any(all_dates[i] >= all_dates[i + 1] for i in range(len(all_dates) - 1)):
        return _bad("dates 非严格升序")
    keys = ("dates", "up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl",
            "limit_up", "limit_down")
    for k in keys:
        if len(out[k]) != len(all_dates):
            return _bad(f"{k} 长度 != dates")
    if all_dates[-1] != asof:
        return _bad("最后日期 != asof")
    if asof > panel_last:
        if all_dates[-2] != panel_last or out["up_ratio"][-2] is None:
            return _bad("面板末日对齐失败")
        for k in ("up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl", "limit_up", "limit_down"):
            if out[k][-1] is not None:
                return _bad(f"{k} 末日应为 None")
    # 同口径家数 < 面板 N（面板含退市/停牌股，快照没有）是正常场景：
    # 记 warning、按交集口径继续，不再让整个接口炸掉。
    out["warnings"] = []
    if today.get("panel") and today["panel"]["n"] != p.N:
        out["warnings"].append(
            f"今日同口径快照 {today['panel']['n']} 只 < 面板 {p.N} 只"
            f"（面板含退市/长期停牌股或快照缺股），今日读数为交集口径")
    return out


_GATE = RefreshGate()


def payload(force: bool = False) -> dict:
    """读缓存（按签名），必要时重算。重算走去重门：并发请求不重复全量计算/写文件。"""
    sig = _sig()
    if not force and _CACHE["payload"] is not None and _CACHE["sig"] == sig:
        return _CACHE["payload"]
    if not force and PATH.exists():
        try:
            j = json.loads(PATH.read_text(encoding="utf-8"))
            if j.get("_sig") == sig and j.get("ok"):
                _CACHE["payload"], _CACHE["sig"] = j, sig
                return j
        except Exception:  # noqa: BLE001
            pass
    got, _busy = _GATE.try_enter()
    if not got:
        # 已有重算在跑：有旧结果就先用旧的（标 building），没有就返回占位
        if _CACHE["payload"] is not None:
            return dict(_CACHE["payload"], building=True)
        if PATH.exists():
            try:
                j = json.loads(PATH.read_text(encoding="utf-8"))
                if j.get("ok"):
                    return dict(j, building=True, stale=True)
            except Exception:  # noqa: BLE001
                pass
        return {"ok": False, "building": True, "reason": "市场历史正在计算，请稍后重试"}
    try:
        # 双检：排队期间别的线程可能已经算好同签名结果
        if not force and _CACHE["payload"] is not None and _CACHE["sig"] == sig:
            return _CACHE["payload"]
        out = build_payload()
        out["_sig"] = sig
        _CACHE["payload"], _CACHE["sig"] = out, sig
        if out.get("ok"):
            try:
                DATA.mkdir(exist_ok=True)
                tmp = PATH.with_suffix(".tmp")
                tmp.write_text(dumps_clean(out, separators=(",", ":")), encoding="utf-8")
                tmp.replace(PATH)
            except Exception:  # noqa: BLE001
                pass
        return out
    finally:
        _GATE.leave()


if __name__ == "__main__":
    j = payload()
    print({k: (len(v) if isinstance(v, list) else v) for k, v in j.items() if k in ("ok", "asof", "dates")})
    print("panel", j.get("panel"))
    print("today", json.dumps(j.get("today"), ensure_ascii=False)[:400])


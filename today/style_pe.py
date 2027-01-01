# -*- coding: utf-8 -*-
"""A股图鉴 · 市场风格估值：申万四条风格指数的历史市盈率（PE）—— P7

数据源：申万宏源研究「指数分析 · 日报表」接口（免 key，2027-01-01 实测）
  https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/
  参数：index_type=风格指数 · type=DAY · swindexcode=<代码> · start_date · end_date · page · page_size
  返回：swindexcode / swindexname / bargaindate / closeindex / pe / pb / ...
  实测：风格指数下共 17 条（801811 大盘指数 / 801812 中盘指数 / 801813 小盘指数 / 801863 新股指数 …）；
        按代码过滤 + page_size=500 可翻页；历史 2000-01-04 → 2026-12-31（801811/812/813 各 6520 天，801863 6375 天）。
口径：四条线都用**同一个字段 `pe`**（页面列名「市盈率(倍)」，申万指数分析日报口径）。
      —— 接口没有单独的 `pe_ttm` 字段；不做「点位 ÷ 历史盈利」倒推，也不自己平均成份股 PE。
      —— 因为四条线取同一个字段、同一天、同一来源 → 口径一致；若官方以后改口径，只改这一个字段来源。
缺失：某天没有值 → null（不补 0、不前值填充）；某条线缺数据不影响其它线。
更新：按交易日增量（从上次最后日期 − 10 天起重抓，识别最近几天的修订）；本地缓存 today/data/style_pe.json。
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
PATH = os.path.join(DATA, "style_pe.json")

API = "https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/"
SOURCE = {"name": "申万宏源研究 · 指数分析（日报表）", "url": API, "field": "pe",
          "field_label": "市盈率(倍)", "index_type": "风格指数", "type": "DAY"}

# (代码, 接口里的名称, 页面短名, 说明)
INDICES = [
    ("801811", "大盘指数", "大盘", "观察大市值股票的估值变化"),
    ("801812", "中盘指数", "中盘", "观察中等市值股票的估值变化"),
    ("801813", "小盘指数", "小盘", "观察小市值股票的估值变化"),
    ("801863", "新股指数", "新股", "观察新上市股票群体的估值变化"),
]
CODES = [x[0] for x in INDICES]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
FRESH_SEC = 8 * 3600        # 8 小时内不重复向上游要数据
PAGE = 500
_LOCK = threading.RLock()
_S = None


def _sess():
    global _S
    if _S is None:
        _S = requests.Session()
        _S.headers.update({"User-Agent": UA})
        _S.verify = False      # swsresearch 的证书链不被系统信任（akshare 同样处理）
        try:
            import urllib3
            urllib3.disable_warnings()
        except Exception:  # noqa: BLE001
            pass
    return _S


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def load() -> dict | None:
    try:
        with open(PATH, encoding="utf-8") as fh:
            j = json.load(fh)
        if isinstance(j, dict) and isinstance(j.get("indices"), dict):
            return j
    except Exception:  # noqa: BLE001
        pass
    return None


def save(st: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    tmp = PATH + ".tmp"
    with _LOCK:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(st, fh, ensure_ascii=False)
        os.replace(tmp, PATH)


def clean_pe(v):
    """PE 清洗：空 → None；≤ 0 → None（亏损时 PE 无意义，绝不补 0）。"""
    try:
        if v in (None, ""):
            return None
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x <= 0 else round(x, 4)


def _fetch(code: str, start: str, end: str) -> dict:
    """一个指数、一段日期 → [(date, pe)]。分页 500/页。出错抛异常。"""
    out, page = [], 1
    while True:
        p = {"page": page, "page_size": PAGE, "index_type": "风格指数", "start_date": start,
             "end_date": end, "type": "DAY", "swindexcode": code}
        r = _sess().get(API, params=p, timeout=60)
        j = r.json() or {}
        d = j.get("data") or {}
        rows = d.get("results") or []
        for x in rows:
            dd = str(x.get("bargaindate") or "")[:10]
            pe = x.get("pe")
            pe = clean_pe(pe)
            if dd:
                out.append([dd, pe])
        total = int(d.get("count") or 0)
        if len(rows) < PAGE or len(out) >= total:
            break
        page += 1
    return out


def _merge(rows: list, new_rows: list) -> int:
    """按日期合并（新值覆盖旧值 → 能识别修订）。返回新增/变化的条数。"""
    idx = {r[0]: i for i, r in enumerate(rows)}
    ch = 0
    for dd, pe in new_rows:
        if dd in idx:
            i = idx[dd]
            if rows[i][1] != pe:
                rows[i][1] = pe
                ch += 1
        else:
            rows.append([dd, pe])
            idx[dd] = len(rows) - 1
            ch += 1
    if ch:
        rows.sort(key=lambda r: r[0])
    return ch


def refresh(force: bool = False) -> dict:
    """增量更新：首次全量（2000-01-04 起）；以后从「最后日期 − 10 天」抓到今天（覆盖最近修订）。"""
    st = load()
    if st and not force:
        try:
            if time.time() - datetime.fromisoformat(st["updated"]).timestamp() < FRESH_SEC:
                return {"ok": True, "cached": True}
        except Exception:  # noqa: BLE001
            pass
    if st is None:
        st = {"v": 1, "updated": "", "source": dict(SOURCE), "indices": {}}
        for code, nm, short, desc in INDICES:
            st["indices"][code] = {"code": code, "name": nm, "short": short, "desc": desc, "rows": []}
    end = _today()
    errs = []
    for code, nm, short, desc in INDICES:
        idx = st["indices"].setdefault(code, {"code": code, "name": nm, "short": short, "desc": desc, "rows": []})
        rows = idx.get("rows") or []
        if not rows:
            start = "1999-01-01"
        else:
            last = rows[-1][0] if rows else "1999-01-01"
            try:
                start = (datetime.strptime(last, "%Y-%m-%d") - timedelta(days=10)).strftime("%Y-%m-%d")
            except Exception:  # noqa: BLE001
                start = "1999-01-01"
        try:
            new = _fetch(code, start, end)
            ch = _merge(rows, new)
            idx["rows"] = rows
            idx["last_fetch"] = _now()
            idx["changed"] = ch
            idx["error"] = ""
        except Exception as e:  # noqa: BLE001
            idx["error"] = str(e)[:160]
            errs.append("%s: %s" % (code, str(e)[:60]))
    st["updated"] = _now()
    st["source"] = dict(SOURCE)
    st["last_error"] = "; ".join(errs)[:200]
    save(st)
    return {"ok": not errs, "cached": False, "error": st["last_error"], "updated": st["updated"]}


# ---------------------------------------------------------------- 组装
RANGES = {"1y": 365, "3y": 1095, "5y": 1826, "all": 0}


def _window(dates: list, latest: str, days: int) -> list:
    if not days:
        return dates
    try:
        cut = (datetime.strptime(latest, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return dates
    return [d for d in dates if d >= cut]


def pctl(vals: list, x: float) -> float | None:
    """历史分位 = 窗口内「低于当前值」的交易日占比（%）。样本 <5 个 → None。"""
    if x is None or not vals or len(vals) < 5:
        return None
    n = sum(1 for v in vals if v is not None and v < x)
    m = sum(1 for v in vals if v is not None)
    if m < 5:
        return None
    return round(n / m * 100, 1)


def payload() -> dict:
    st = load()
    if st is None:
        return {"ok": False, "error": "风格估值数据还没有准备好（请稍后重试）"}
    idxs = st.get("indices") or {}
    all_dates = sorted({r[0] for c in CODES if c in idxs for r in (idxs[c].get("rows") or [])})
    if not all_dates:
        return {"ok": False, "error": "风格估值数据为空"}
    latest = all_dates[-1]
    series, meta = {}, []
    for code, nm, short, desc in INDICES:
        idx = idxs.get(code) or {}
        mp = {r[0]: r[1] for r in (idx.get("rows") or [])}
        arr = [mp.get(d) for d in all_dates]
        series[code] = arr
        last_i = len(all_dates) - 1
        while last_i >= 0 and arr[last_i] is None:
            last_i -= 1
        meta.append({"code": code, "name": "申万" + nm if not nm.startswith("申万") else nm, "short": short,
                     "desc": desc, "last_date": all_dates[last_i] if last_i >= 0 else None,
                     "last_pe": arr[last_i] if last_i >= 0 else None})
    # 统计：每个时间窗口、每条线各自算（只用它自己的历史）
    pos = {d: i for i, d in enumerate(all_dates)}
    stats = {}
    for rk, days in RANGES.items():
        wd = _window(all_dates, latest, days)
        ixs = [pos[d] for d in wd]
        per = {}
        for code in CODES:
            s = series[code]
            vals = [s[i] for i in ixs if s[i] is not None]
            cur = cur_date = None
            for i in reversed(ixs):
                if s[i] is not None:
                    cur, cur_date = s[i], all_dates[i]
                    break
            if not vals or cur is None:
                per[code] = None
                continue
            hv, lv = max(vals), min(vals)
            hd = next(all_dates[i] for i in ixs if s[i] == hv)
            ld = next(all_dates[i] for i in ixs if s[i] == lv)
            per[code] = {"latest": cur, "date": cur_date, "pctl": pctl(vals, cur), "high": hv, "low": lv,
                         "high_date": hd, "low_date": ld, "n": len(vals)}
        stats[rk] = per
    return {"ok": True, "updated": st.get("updated"), "source": st.get("source") or SOURCE,
            "last_error": st.get("last_error") or "", "dates": all_dates, "series": series,
            "indices": meta, "stats": stats, "ranges": ["1y", "3y", "5y", "all"],
            "latest_date": latest, "note": "PE 为申万指数分析日报口径（字段 pe，整体法滚动）；分位 = 窗口内低于当前 PE 的交易日占比。历史估值位置不代表未来涨跌，不是买卖信号。"}

# -*- coding: utf-8 -*-
"""7 个宽基 / 成长指数的月度 PE-PB 历史（乐咕乐股 API）→ prototype/data/valuation.json"""
from __future__ import annotations

import json
import time
from datetime import date, datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "prototype" / "data"
OUT.mkdir(parents=True, exist_ok=True)

# 通过 akshare 的内部实现拿到 token（与 ak.stock_index_pe_lg 同源）
import akshare as ak  # noqa: E402

g = ak.stock_index_pe_lg.__globals__
_js = g["py_mini_racer"].MiniRacer()
_js.eval(g["hash_code"])
TOKEN = _js.call("hex", date.today().isoformat()).lower()

INDICES = [
    {"key": "sh50", "name": "上证50", "code": "000016.SH", "full": "上证50指数", "since": "2005-01"},
    {"key": "hs300", "name": "沪深300", "code": "000300.SH", "full": "沪深300指数", "since": "2005-04"},
    {"key": "zz500", "name": "中证500", "code": "000905.SH", "full": "中证500指数", "since": "2007-01"},
    {"key": "zz1000", "name": "中证1000", "code": "000852.SH", "full": "中证1000指数", "since": "2014-10"},
    {"key": "zz2000", "name": "中证2000", "code": "932000.CSI", "full": "中证2000指数", "since": "2023-08"},
    {"key": "cyb", "name": "创业板指", "code": "399006.SZ", "full": "创业板指数", "since": "2010-06"},
    {"key": "kcb50", "name": "科创50", "code": "000688.SH", "full": "科创50指数", "since": "2020-07"},
]

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"})


def fetch(code: str, kind: str):
    url = "https://legulegu.com/api/stockdata/index-basic-" + kind
    r = S.get(url, params={"token": TOKEN, "indexCode": code},
              **g["get_cookie_csrf"](url="https://legulegu.com/stockdata/sz50-ttm-lyr"), timeout=60)
    j = r.json()
    return j.get("data") or []


def f(x):
    try:
        v = float(x)
        return v if v == v else None
    except Exception:
        return None


def pctl(vals, x):
    if x is None or not vals:
        return None
    n = sum(1 for v in vals if v is not None and v < x)
    m = sum(1 for v in vals if v is not None)
    return round(n / m * 100.0, 1) if m >= 12 else None


def quantile(vals, q):
    vs = sorted(v for v in vals if v is not None)
    if len(vs) < 12:
        return None
    k = (len(vs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(vs) - 1)
    return round(vs[lo] + (vs[hi] - vs[lo]) * (k - lo), 2)


def window_stats(dates, arr, cutoff_years: int | None):
    """cutoff_years=None → 全样本。返回当前值/分位/分位线。"""
    rows = [(d, v) for d, v in zip(dates, arr) if v is not None]
    if not rows:
        return None
    end = rows[-1][0]
    if cutoff_years:
        cut = f"{int(end[:4]) - cutoff_years}{end[4:]}"
        rows = [r for r in rows if r[0] >= cut]
    vals = [v for _, v in rows]
    if len(vals) < 12:
        return {"available": False, "n": len(vals)}
    cur = vals[-1]
    return {
        "available": True, "n": len(vals), "start": rows[0][0], "end": rows[-1][0],
        "cur": round(cur, 2), "pctl": pctl(vals, cur),
        "p20": quantile(vals, 0.2), "p50": quantile(vals, 0.5), "p80": quantile(vals, 0.8),
        "min": min(vals), "max": max(vals),
        "min_date": next(d for d, v in rows if v == min(vals)),
        "max_date": next(d for d, v in rows if v == max(vals)),
    }


out = {"updated": datetime.now().isoformat(timespec="seconds"),
       "source": {"name": "乐咕乐股 legulegu.com", "api": "index-basic-pe / index-basic-pb",
                  "note": "月度数据（月末）· 经 akshare stock_index_pe_lg / stock_index_pb_lg 同源接口",
                  "via": "akshare 1.20.74"},
       "fields": {
           "pe": "addTtmPe：滚动市盈率（整体法/加权，按字段映射）",
           "pe_eq": "ttmPe：等权滚动市盈率",
           "pe_lyr": "addLyrPe：静态市盈率（整体法）",
           "pe_mid": "middleTtmPe：滚动市盈率中位数",
           "pb": "addPb：市净率（整体法）",
           "pb_eq": "pb：等权市净率",
           "pb_mid": "middlePb：市净率中位数"},
       "indices": []}

for ix in INDICES:
    try:
        pe_rows = fetch(ix["code"], "pe")
        pb_rows = fetch(ix["code"], "pb")
        pm = {str(r["date"])[:10]: r for r in pe_rows}
        bm = {str(r["date"])[:10]: r for r in pb_rows}
        dates = sorted(set(pm) | set(bm))
        d = {"key": ix["key"], "name": ix["name"], "code": ix["code"], "full": ix["full"],
             "dates": dates,
             "close": [f((pm.get(x) or bm.get(x) or {}).get("close")) for x in dates],
             "pe": [f((pm.get(x) or {}).get("addTtmPe")) for x in dates],
             "pe_eq": [f((pm.get(x) or {}).get("ttmPe")) for x in dates],
             "pe_lyr": [f((pm.get(x) or {}).get("addLyrPe")) for x in dates],
             "pe_mid": [f((pm.get(x) or {}).get("middleTtmPe")) for x in dates],
             "pb": [f((bm.get(x) or {}).get("addPb")) for x in dates],
             "pb_eq": [f((bm.get(x) or {}).get("pb")) for x in dates],
             "pb_mid": [f((bm.get(x) or {}).get("middlePb")) for x in dates],
             "mv": [f((pm.get(x) or {}).get("totalMv")) for x in dates],
             "coverage": {"start": dates[0], "end": dates[-1], "n": len(dates),
                          "years": round(len(dates) / 12.0, 1)}}
        # 每个指标 5y / 10y / all 的统计
        stats = {}
        for mk in ("pe", "pe_eq", "pe_lyr", "pb", "pb_eq"):
            arr = d[mk]
            stats[mk] = {"5y": window_stats(dates, arr, 5), "10y": window_stats(dates, arr, 10),
                         "all": window_stats(dates, arr, None)}
        d["stats"] = stats
        # 滚动 5 年 PE 分位（每月末）：用于"历史分位带"
        roll = []
        for i, x in enumerate(dates):
            v = d["pe"][i]
            if v is None:
                roll.append(None)
                continue
            seg = [q for q in d["pe"][max(0, i - 59):i + 1] if q is not None]
            roll.append(pctl(seg, v) if len(seg) >= 24 else None)
        d["pe_pctl_roll5y"] = roll
        out["indices"].append(d)
        print("ok", ix["name"], len(dates), dates[0], dates[-1], "pe", d["pe"][-1], "pb", d["pb"][-1])
    except Exception as e:  # noqa: BLE001
        print("FAIL", ix["name"], repr(e)[:200])
    time.sleep(0.5)

p = OUT / "valuation.json"
p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("wrote valuation.json", round(p.stat().st_size / 1024, 1), "KB")


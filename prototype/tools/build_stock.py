# -*- coding: utf-8 -*-
"""个股详情原型数据：贵州茅台 sh600519（真实接口 + 前端指标序列）→ prototype/data/stock.json"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "prototype" / "data"
sys.path.insert(0, str(ROOT))
BASE = "http://127.0.0.1:8600"
UA = {"User-Agent": "Mozilla/5.0 Chrome/131.0", "Referer": "https://finance.sina.com.cn"}


def api(p):
    with urllib.request.urlopen(BASE + p, timeout=300) as r:
        return json.loads(r.read().decode("utf-8"))


CODE = "sh600519"
D = api(f"/stock/api/stock?code={CODE}&period=d")
print("stock", D["name"], D["last_date"], D["T"])
dates = D["dates"]
C = np.array([np.nan if x is None else x for x in D["c"]], dtype=float)
H = np.array([np.nan if x is None else x for x in D["h"]], dtype=float)
L = np.array([np.nan if x is None else x for x in D["l"]], dtype=float)
O = np.array([np.nan if x is None else x for x in D["o"]], dtype=float)
V = np.array([np.nan if x is None else x for x in D["v"]], dtype=float)
n = len(dates)


def series(arr, nd=3):
    return [None if not np.isfinite(x) else round(float(x), nd) for x in arr]


def rolling_mean(a, w):
    out = np.full(len(a), np.nan)
    for i in range(w - 1, len(a)):
        seg = a[i - w + 1:i + 1]
        if np.isfinite(seg).all():
            out[i] = seg.mean()
    return out


def ema(a, span):
    al = 2.0 / (span + 1.0)
    out = np.empty(len(a))
    out[0] = a[0]
    for i in range(1, len(a)):
        out[i] = al * a[i] + (1 - al) * out[i - 1]
    return out


def ema_series(a, span):
    al = 2.0 / (span + 1.0)
    out = np.empty(len(a))
    out[0] = a[0]
    for i in range(1, len(a)):
        out[i] = al * a[i] + (1 - al) * out[i - 1]
    return out


ma = {k: rolling_mean(C, w) for k, w in (("ma5", 5), ("ma10", 10), ("ma20", 20), ("ma60", 60))}

e12 = ema_series(C, 12)
e26 = ema_series(C, 26)
dif = e12 - e26
dea = ema_series(dif, 9)
hist = (dif - dea) * 2

# RSI14（与 stock/app.py _stats 同口径：最近 15 根收盘 → 14 个差分，简单均值）
rsi = np.full(n, np.nan)
diff = np.diff(C)
for i in range(14, n):
    d = diff[i - 14:i]
    gain = np.mean(np.where(d > 0, d, 0.0))
    loss = np.mean(np.where(d < 0, -d, 0.0))
    rsi[i] = 100.0 - 100.0 / (1.0 + gain / loss) if loss > 0 else (100.0 if gain > 0 else 50.0)

# KDJ(9,3,3)
kdj_k = np.full(n, np.nan)
kdj_d = np.full(n, np.nan)
kdj_j = np.full(n, np.nan)
kk, dd = 50.0, 50.0
for i in range(n):
    lo9 = np.nanmin(L[max(0, i - 8):i + 1])
    hi9 = np.nanmax(H[max(0, i - 8):i + 1])
    rsv = (C[i] - lo9) / (hi9 - lo9) * 100.0 if hi9 > lo9 else 50.0
    kk = 2.0 / 3.0 * kk + 1.0 / 3.0 * rsv
    dd = 2.0 / 3.0 * dd + 1.0 / 3.0 * kk
    kdj_k[i], kdj_d[i], kdj_j[i] = kk, dd, 3 * kk - 2 * dd

lr = np.diff(np.log(C))
vol20 = np.full(n, np.nan)
for i in range(20, n):
    seg = lr[i - 20:i]
    vol20[i] = np.std(seg) * np.sqrt(252.0) * 100.0
runmax = np.maximum.accumulate(C)
dd_curve = (C / runmax - 1.0) * 100.0

# 52 周区间
t = n - 1
lo_i = max(0, t - 251)
hi52 = np.nanmax(H[lo_i:t + 1]); lo52 = np.nanmin(L[lo_i:t + 1])
hi_idx = lo_i + int(np.nanargmax(H[lo_i:t + 1]))
lo_idx = lo_i + int(np.nanargmin(L[lo_i:t + 1]))
range52 = {"high": round(float(hi52), 2), "low": round(float(lo52), 2),
           "high_date": dates[hi_idx], "low_date": dates[lo_idx],
           "pos": round(float((C[t] - lo52) / (hi52 - lo52) * 100.0), 1),
           "from_high": round(float((C[t] / hi52 - 1) * 100), 2),
           "from_low": round(float((C[t] / lo52 - 1) * 100), 2)}

# 等权全市场指数（与 stock/app.py 同源）
from ssim import panel as panel_mod  # noqa: E402

p = panel_mod.load("d", "cn")
pmap = {d: i for i, d in enumerate(p.dates)}
mkt = [None] * n
for i, d in enumerate(dates):
    j = pmap.get(d)
    if j is not None:
        mkt[i] = round(float(p.mkt[j]), 2)

# 沪深300（新浪，800 根 ≈ 3.2 年）
hs = requests.get("https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData",
                  params={"symbol": "sh000300", "scale": "240", "ma": "no", "datalen": "800"},
                  headers=UA, timeout=30).json()
hs_map = {x["day"]: float(x["close"]) for x in hs}
hs300 = [round(hs_map[d], 2) if d in hs_map else None for d in dates]

# 食品饮料（申万一级指数，SWS API）
SWAPI = "https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/"
s = requests.Session(); s.verify = False; s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/131"})
try:
    import urllib3; urllib3.disable_warnings()
except Exception:  # noqa: BLE001
    pass
mk = json.loads((OUT / "market.json").read_text(encoding="utf-8"))
ind_row = next(x for x in mk["sectors"] if x["name"] == "食品饮料")
code_ind = next(c for c, nm in zip(mk["industry_hist"]["codes"], mk["industry_hist"]["names"]) if nm == "食品饮料")
ind_rows, page = [], 1
while True:
    r = s.get(SWAPI, params={"page": page, "page_size": 500, "index_type": "一级行业",
                              "start_date": "2019-01-01", "end_date": "2026-12-31", "type": "DAY",
                              "swindexcode": code_ind}, timeout=90)
    d = (r.json() or {}).get("data") or {}
    rows = d.get("results") or []
    ind_rows.extend(rows)
    if len(rows) < 500 or len(ind_rows) >= int(d.get("count") or 0):
        break
    page += 1
ind_map = {str(x["bargaindate"])[:10]: float(x["closeindex"]) for x in ind_rows}
print("industry", code_ind, "rows", len(ind_rows), "range", min(ind_map), max(ind_map))
ind_close = [round(ind_map[d], 2) if d in ind_map else None for d in dates]

# 多周期收益（stock / 市场）
st = D["stats"]
def mret(k):
    if t - k < 0 or mkt[t - k] is None or mkt[t] is None:
        return None
    return round((mkt[t] / mkt[t - k] - 1) * 100, 2)

periods = []
for lab, k, key in (("5日", 5, "ret5"), ("20日", 20, "ret20"), ("60日", 60, "ret60"),
                    ("120日", 120, "ret120"), ("252日", 252, "ret252")):
    sret = st.get(key)
    m = mret(k)
    periods.append({"label": lab, "stock": sret, "market": m,
                    "rel": None if sret is None or m is None else round(sret - m, 2)})
periods.append({"label": "今年以来", "stock": st.get("ytd"), "market": None, "rel": st.get("rel_ytd")})

# 财务 / 公告 / 相似走势
fin = api(f"/stock/api/finance?code={CODE}")
ann = api(f"/stock/api/announce?code={CODE}&page=1&page_size=10")
analog = api(f"/compare/api/analog?period=d&code={CODE}&i0={t - 19}&i1={t}&H=20")
trend = api(f"/compare/api/trend?period=d&code={CODE}&i1={t}&L=20&H=20")

finance = {"latest": fin.get("latest"), "annual": fin.get("annual"), "single_q": fin.get("single_q"),
           "flags": fin.get("flags"), "cagr_rev": fin.get("cagr_rev"), "source": fin.get("source"),
           "updated": fin.get("updated"), "mainop": fin.get("mainop")}
announce = {"total": ann.get("total"), "recent30": ann.get("recent30"), "latest": ann.get("latest"),
            "latest_major": ann.get("latest_major"), "items": ann.get("items"),
            "counts": ann.get("counts")}

out = {
    "meta": {"asof": D["last_date"], "name": D["name"], "code": CODE, "market": "cn",
             "period_cn": "日线", "currency": "CNY", "T": n,
             "data_note": "前复权日线 · 新浪财经；面板最后交易日 2026-12-30（今日快照 12-31 尚未进入日线面板）"},
    "quote": {"price": D["stats"]["price"], "prev": D["stats"]["prev"], "chg_pct": D["stats"]["chg_pct"],
              "date": D["stats"]["date"]},
    "stats": st,
    "kline": {"dates": dates, "o": series(O, 2), "h": series(H, 2), "l": series(L, 2),
              "c": series(C, 2), "v": [None if not np.isfinite(x) else round(float(x), 0) for x in V]},
    "bench": {"market": mkt, "hs300": hs300, "industry": ind_close,
              "industry_name": "食品饮料", "industry_code": code_ind},
    "indicators": {"ma5": series(ma["ma5"], 2), "ma10": series(ma["ma10"], 2),
                   "ma20": series(ma["ma20"], 2), "ma60": series(ma["ma60"], 2),
                   "macd": {"dif": series(dif, 3), "dea": series(dea, 3), "hist": series(hist, 3)},
                   "rsi14": series(rsi, 1),
                   "kdj": {"k": series(kdj_k, 1), "d": series(kdj_d, 1), "j": series(kdj_j, 1)},
                   "vol20": series(vol20, 1), "drawdown": series(dd_curve, 1)},
    "range52": range52,
    "periods": periods,
    "industry": D.get("industry"),
    "finance": finance, "announce": announce,
    "analog": {"n_kept": analog.get("n_kept"), "n_cand": analog.get("n_cand"),
               "matches": analog.get("matches"), "risk": analog.get("risk"),
               "mtf": analog.get("mtf"), "i0": analog.get("i0"), "i1": analog.get("i1"),
               "H": analog.get("H"), "L": analog.get("L")},
    "trend": {"band": trend.get("band"), "path": trend.get("path")},
}
q = OUT / "stock.json"
q.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("wrote stock.json", round(q.stat().st_size / 1024, 1), "KB")
print("check stats: rsi last", round(float(rsi[-1]), 1), "vs", st.get("rsi14"),
      "| vol20 last", round(float(vol20[-1]), 1), "vs", st.get("vol20_pct"),
      "| kdj", round(float(kdj_k[-1]), 1), round(float(kdj_d[-1]), 1), "vs", st.get("kdj"),
      "| macd hist", round(float(hist[-1]), 3), "vs", st.get("macd"))
print("range52", range52)



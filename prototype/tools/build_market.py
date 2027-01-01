# -*- coding: utf-8 -*-
"""为原型生成真实数据快照 → prototype/data/*.json（只读，不改生产代码）。"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "prototype" / "data"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))

BASE = "http://127.0.0.1:8600"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
      "Referer": "https://finance.sina.com.cn"}


def api(path: str):
    with urllib.request.urlopen(BASE + path, timeout=240) as r:
        return json.loads(r.read().decode("utf-8"))


def wjson(name: str, obj):
    p = OUT / name
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("wrote", name, round(p.stat().st_size / 1024, 1), "KB")


def fnum(x):
    try:
        return float(x)
    except Exception:
        return None


def r1(x, nd=2):
    f = fnum(x)
    if f is None or not np.isfinite(f):
        return None
    return round(f, nd)


# --------------------------------------------------------------------------- #
# 1. today snapshot
# --------------------------------------------------------------------------- #
t0 = time.time()
today = api("/api/today")
print("today ok", today.get("ok"), today.get("asof"), today.get("asof_time"))
share = api("/api/share_history")
style = api("/api/style_pe")

# --------------------------------------------------------------------------- #
# 2. index klines (Sina, 800 bars ≈ 3.2 年)
# --------------------------------------------------------------------------- #
IDX = [("sh000001", "上证指数"), ("sz399001", "深证成指"), ("sz399006", "创业板指"),
       ("sh000688", "科创50"), ("sh000300", "沪深300"), ("sh000905", "中证500"),
       ("sh000852", "中证1000"), ("sh000016", "上证50"), ("bj899050", "北证50")]
index_series = {}
for sym, nm in IDX:
    try:
        r = requests.get("https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData",
                         params={"symbol": sym, "scale": "240", "ma": "no", "datalen": "800"},
                         headers=UA, timeout=30)
        arr = r.json() or []
        index_series[sym] = {"name": nm, "dates": [x["day"] for x in arr],
                             "close": [round(float(x["close"]), 2) for x in arr]}
        print("index", sym, len(arr))
    except Exception as e:  # noqa: BLE001
        print("index fail", sym, e)
    time.sleep(0.15)

# --------------------------------------------------------------------------- #
# 3. 市场温度 / 波动历史 ← A 股日线面板（与 regime.py 同口径）
# --------------------------------------------------------------------------- #
from ssim import panel as panel_mod  # noqa: E402

p = panel_mod.load("d", "cn")
T, N = p.T, p.N
dates = list(p.dates)
mkt = np.asarray(p.mkt, dtype=float)
lr = np.diff(np.log(mkt))
w20 = np.lib.stride_tricks.sliding_window_view(lr, 20)
w20 = np.nanstd(w20, axis=1) * np.sqrt(252.0) * 100.0        # 下标 i ↔ 截止日 i+20

vol20 = [None] * T
for i in range(len(w20)):
    vol20[i + 20] = round(float(w20[i]), 2)

# 滚动 5 年（1250 个有效观测）分位
pctl = [None] * T
for i in range(1250 - 1, len(w20)):
    h = w20[i - 1249:i + 1]
    h = h[np.isfinite(h)]
    if len(h) < 250:
        continue
    pctl[i + 20] = round(float(np.mean(h <= w20[i]) * 100.0), 1)

C = p.C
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

up_ratio, med_pct, lu, ld = [], [], [], []
t_start = time.time()
for t in range(1, T):
    r = C[t] / C[t - 1] - 1.0
    ok = np.isfinite(r) & (C[t - 1] > 0)
    n = int(ok.sum())
    if not n:
        up_ratio.append(None); med_pct.append(None); lu.append(None); ld.append(None)
        continue
    rr = r[ok] * 100.0
    up_ratio.append(round(float(np.mean(rr > 0) * 100.0), 1))
    med_pct.append(round(float(np.median(rr)), 2))
    tt = th[ok]
    lu.append(int(np.sum((rr >= tt) & np.isfinite(tt))))
    ld.append(int(np.sum((rr <= -tt) & np.isfinite(tt))))
print("series loop %.1fs" % (time.time() - t_start))

# 追加 2026-12-31 快照点（面板到 12-30）
b = today["breadth"]
dates_plus = dates + [today["asof"]]
up_ratio_plus = [None] + up_ratio
med_plus = [None] + med_pct
lu_plus = [None] + lu
ld_plus = [None] + ld
if today["asof"] not in dates:
    dates_plus.append(today["asof"])
    up_ratio_plus.append(b["up_ratio"] if "up_ratio" in b else round(b["up"] / b["n"] * 100, 1))
    med_plus.append(b["median_pct"])
    lu_plus.append(b["limit_up"])
    ld_plus.append(b["limit_down"])
    vol20.append(None)
    pctl.append(None)

# 20 日均线（上涨家数占比）
ma20 = []
for i in range(len(up_ratio_plus)):
    seg = [x for x in up_ratio_plus[max(0, i - 19):i + 1] if x is not None]
    ma20.append(round(sum(seg) / len(seg), 1) if len(seg) >= 10 else None)

temp = {"dates": dates_plus, "up_ratio": up_ratio_plus, "up_ratio_ma20": ma20,
        "median_pct": med_plus, "vol20": vol20, "vol20_pctl": pctl,
        "limit_up": lu_plus, "limit_down": ld_plus,
        "panel_last": dates[-1], "panel_n": N}

# --------------------------------------------------------------------------- #
# 4. 申万一级行业（申万宏源官方指数：markup/pe/pb/流通市值/close）
# --------------------------------------------------------------------------- #
SWAPI = "https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/"
s = requests.Session()
s.verify = False
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/131.0"})
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:  # noqa: BLE001
    pass


def sw_query(index_type, code, start, end, page_size=500):
    out, page = [], 1
    while True:
        r = s.get(SWAPI, params={"page": page, "page_size": page_size, "index_type": index_type,
                                  "start_date": start, "end_date": end, "type": "DAY",
                                  "swindexcode": code}, timeout=90)
        d = (r.json() or {}).get("data") or {}
        rows = d.get("results") or []
        out.extend(rows)
        if len(rows) < page_size or len(out) >= int(d.get("count") or 0):
            break
        page += 1
    return out


snap_sec = sw_query("一级行业", "all", "2026-12-31", "2026-12-31")
print("sw sectors", len(snap_sec))
sec_rows = []
for x in snap_sec:
    sec_rows.append({"code": x.get("swindexcode"), "name": x.get("swindexname"),
                     "pct": r1(x.get("markup")), "close": r1(x.get("closeindex")),
                     "pe": r1(x.get("pe")), "pb": r1(x.get("pb")), "dp": r1(x.get("dp")),
                     "mv_yi": r1(x.get("negotiablessharesum1"), 1),
                     "turnover": r1(x.get("turnoverrate")),
                     "amount_yi": r1(x.get("bargainamount"), 2)})

# 行业历史：2025-01-01 → 2026-12-31 每日收盘（用于行业轮动 / 20 日排名）
ind_hist = {"codes": [], "names": [], "dates": [], "close": {}}
try:
    hist_rows = sw_query("一级行业", "all", "2025-01-01", "2026-12-31", page_size=500)
    print("industry hist rows", len(hist_rows))
    by_code = {}
    for x in hist_rows:
        c = x.get("swindexcode")
        by_code.setdefault(c, {})[str(x.get("bargaindate"))[:10]] = x.get("closeindex")
    all_d = sorted({d for m in by_code.values() for d in m})
    ind_hist["dates"] = all_d
    ind_hist["codes"] = [r["code"] for r in sec_rows]
    ind_hist["names"] = [r["name"] for r in sec_rows]
    for r in sec_rows:
        m = by_code.get(r["code"]) or {}
        ind_hist["close"][r["code"]] = [r1(m.get(d)) for d in all_d]
except Exception as e:  # noqa: BLE001
    print("industry hist fail", e)

# 名称一致性检查（today sectors 用 sw1_map.json 的名字）
today_sec_names = {x["name"] for x in today.get("sectors") or []}
sw_names = {x["name"] for x in sec_rows}
print("sector name diff today-sw:", sorted(today_sec_names - sw_names), sorted(sw_names - today_sec_names))

# 用 2026-12-31 的官方 markup 覆盖快照 pct？—— 保留 today sectors 为主（与现网一致），只补 mv/pe/pb
mv_map = {x["name"]: x for x in sec_rows}
sectors = []
for x in today.get("sectors") or []:
    m = mv_map.get(x["name"]) or {}
    sectors.append({"name": x["name"], "pct": x["pct"], "n": x["n"], "up": x["up"], "down": x["down"],
                    "mv_yi": m.get("mv_yi"), "pe": m.get("pe"), "pb": m.get("pb")})

# --------------------------------------------------------------------------- #
# 5. 风格估值：PE（现有 API）+ PB（申万同一接口，新增字段探测）
# --------------------------------------------------------------------------- #
style_dates = style["dates"]
sidx = style["indices"]
# 取最近 10 年（≈2440 交易日）降采样到周（每 5 个交易日一个点）
n = len(style_dates)
start_i = max(0, n - 2440)
keep = list(range(start_i, n, 5))
if keep[-1] != n - 1:
    keep.append(n - 1)
style_pe = {"dates": [style_dates[i] for i in keep],
            "indices": [{"code": x["code"], "name": x["name"], "short": x["short"], "desc": x["desc"],
                         "last_pe": x["last_pe"]} for x in sidx],
            "series": {x["code"]: [style["series"][x["code"]][i] for i in keep] for x in sidx},
            "stats": {k: {c: style["stats"][k][c] for c in style["stats"][k]} for k in ("1y", "3y", "5y", "all")},
            "latest_date": style["latest_date"], "source": style["source"]}

# --------------------------------------------------------------------------- #
# 6. ETF：5 年份额（周）+ 近 10 日结构
# --------------------------------------------------------------------------- #
sw_ = share["periods"]["w"]
etf = {"x": sw_["x"], "core": sw_["core"], "idx": sw_["idx"], "net": sw_["net"],
       "names": share["names"], "codes": share["codes"],
       "etf": {c: sw_["etf"][c] for c in share["codes"]},
       "start": share["start"], "end": share["end"]}
nat = today["national"]
etf["national"] = {"date": nat.get("date"), "history": nat.get("history"), "groups": (today["regime"] or {}).get("etf", {}).get("groups"),
                   "totals": nat.get("totals"), "core": nat.get("core"), "movers": nat.get("movers"),
                   "data_status": nat.get("data_status")}

quality = today.get("data_quality") or {}
market = {
    "meta": {"asof": today["asof"], "asof_time": today["asof_time"], "built_at": today["built_at"],
             "panel_last": dates[-1], "snapshot_n": today["breadth"]["n"],
             "quality": {"overall": quality.get("overall"), "label": quality.get("overall_label"),
                         "modules": {k: {"status": v.get("status"), "label": v.get("label"),
                                         "detail": v.get("detail"), "data_date": v.get("data_date")}
                                     for k, v in (quality.get("modules") or {}).items()}}},
    "insight": today.get("insight"),
    "breadth": {k: today["breadth"].get(k) for k in
                ("n", "up", "down", "flat", "limit_up", "limit_down", "median_pct", "amount_yi", "dist")},
    "gainers": today["breadth"].get("gainers"), "losers": today["breadth"].get("losers"),
    "indexes": today["indexes"], "index_series": index_series,
    "temp": temp, "sectors": sectors, "industry_hist": ind_hist,
    "rotation": today.get("rotation_obs"), "vol_env": today.get("vol_env"),
    "regime": today.get("regime"), "etf": etf, "style": style_pe,
}
wjson("market.json", market)
print("market build %.1fs" % (time.time() - t0))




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


def wjs(name: str, obj):
    """同步生成 window.ATLAS_DATA 包装（file:// 直接打开用）。"""
    p = OUT / (name + ".js")
    p.write_text("window.ATLAS_DATA = window.ATLAS_DATA || {};\nwindow.ATLAS_DATA['" + name + "'] = "
                 + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("wrote", p.name, round(p.stat().st_size / 1024, 1), "KB")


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

# --------------------------------------------------------------------------- #
# 3b. 今日快照 · 分两个口径（P4 审查修正）
#   · 同口径（面板 universe）：从全市场快照里筛出与面板完全相同的 5,149 只（沪深），
#     与历史 5,149 只同一个股票池 → 「今日点」与历史做公平比较；
#   · 全市场快照：5,586 只（含北交所 361 只）→ 只作另列读数。
#   两者都【不并入】历史序列（历史序列 / MA20 只用面板）；x 轴最后一天 = asof，
#   所有历史数组在该天为 None。
# --------------------------------------------------------------------------- #
def _limit_threshold(code6: str, name: str):
    """与 today/market.py `_limit_threshold` 完全相同的阈值口径。"""
    nm = str(name).upper()
    if nm.startswith(("N", "C")) and len(nm) >= 2:
        return None                      # 新股首日/前 5 日无涨跌幅限制
    if code6.startswith(("30", "68")):
        return 19.5
    if code6.startswith(("43", "83", "87", "92", "82")):
        return 29.5
    if "ST" in nm:
        return 4.9
    return 9.8


def _stats_from_rows(rows):
    """给定快照行 → 广度统计（up/down/flat、中位、涨跌停）。"""
    ps = [float(r["pct"]) for r in rows if r.get("pct") is not None]
    n = len(ps)
    if not n:
        return None
    up = sum(1 for v in ps if v > 0)
    down = sum(1 for v in ps if v < 0)
    lu = ld = 0
    for r in rows:
        v = r.get("pct")
        if v is None:
            continue
        th = _limit_threshold(str(r.get("code", "")).zfill(6), r.get("name", ""))
        if th is None:
            continue
        if v >= th:
            lu += 1
        elif v <= -th:
            ld += 1
    return {"n": n, "up": up, "down": down, "flat": n - up - down,
            "up_ratio": round(up / n * 100.0, 2),
            "median_pct": round(float(np.median(ps)), 2),
            "limit_up": lu, "limit_down": ld}


# 历史（面板 5,149 只）：按 T 长度对齐；首日无前收 → None
up_ratio_hist = [None] + up_ratio
med_hist = [None] + med_pct
lu_hist = [None] + lu
ld_hist = [None] + ld

# 20 日均线：只用历史面板（绝不含今日快照）
ma20_hist = []
for i in range(T):
    seg = [x for x in up_ratio_hist[max(0, i - 19):i + 1] if x is not None]
    ma20_hist.append(round(sum(seg) / len(seg), 1) if len(seg) >= 10 else None)

b = today["breadth"]
asof = today["asof"]
panel_last = dates[-1]

# 今日 · 同口径（全市场快照 ∩ 面板代码 = 5,149 只）
snap_path = ROOT / "today" / "data" / "stocks_cache.json"
snap = json.loads(snap_path.read_text(encoding="utf-8"))
panel6 = {str(c)[-6:] for c in p.codes}
matched = [r for r in (snap.get("rows") or []) if str(r.get("code", "")).zfill(6) in panel6]
mp = _stats_from_rows(matched) or {}
today_panel = dict(mp)
today_panel.update({"date": asof, "matched": len(matched),
                    "universe": "面板同口径（沪深 5,149 只）",
                    "source": "全市场快照 ∩ 日线面板代码"})
today_all = {"date": asof, "n": b["n"], "up": b["up"], "down": b["down"], "flat": b["flat"],
             "up_ratio": round(b["up"] / b["n"] * 100.0, 2), "median_pct": b["median_pct"],
             "limit_up": b["limit_up"], "limit_down": b["limit_down"],
             "universe": "全市场快照（含北交所 361 只）", "source": "新浪 全市场快照"}

# 把 asof 作为 x 轴最后一个点 —— 只追加一次（原 bug：dates 先 + [asof] 又 append 一次）
if asof > panel_last:
    dates_all = dates + [asof]
    up_ratio_all = up_ratio_hist + [None]
    ma20_all = ma20_hist + [None]
    med_all = med_hist + [None]
    vol20_all = vol20 + [None]
    pctl_all = pctl + [None]
    lu_all = lu_hist + [None]
    ld_all = ld_hist + [None]
elif asof == panel_last:
    dates_all, up_ratio_all, ma20_all = dates, up_ratio_hist, ma20_hist
    med_all, vol20_all, pctl_all, lu_all, ld_all = med_hist, vol20, pctl, lu_hist, ld_hist
    today_panel = None
else:
    raise AssertionError(f"快照日期 {asof} 早于面板最后交易日 {panel_last}，无法对齐")

temp = {"dates": dates_all, "up_ratio": up_ratio_all, "up_ratio_ma20": ma20_all,
        "median_pct": med_all, "vol20": vol20_all, "vol20_pctl": pctl_all,
        "limit_up": lu_all, "limit_down": ld_all,
        "panel": {"n": N, "start": dates[0], "last": panel_last,
                  "universe": "A 股日线面板（沪深，不含北交所）"},
        "today": {"date": asof, "panel": today_panel, "all": today_all},
        "panel_last": panel_last, "panel_n": N}

# ---------- 自动化断言（P4 审查要求） ----------
_KEYS = ("dates", "up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl",
         "limit_up", "limit_down")
assert len(set(dates_all)) == len(dates_all), "temp.dates 有重复日期"
assert all(dates_all[i] < dates_all[i + 1] for i in range(len(dates_all) - 1)), "temp.dates 非严格升序"
for k in _KEYS:
    assert len(temp[k]) == len(dates_all), f"{k} 长度 {len(temp[k])} != dates {len(dates_all)}"
assert dates_all[-1] == asof, f"temp 最后日期 {dates_all[-1]} != asof {asof}"
assert dates_all[-2] == panel_last, f"temp 倒数第二天 {dates_all[-2]} != 面板最后交易日 {panel_last}"
assert temp["up_ratio"][-2] is not None, "面板最后一天 up_ratio 为空"
for k in ("up_ratio", "up_ratio_ma20", "median_pct", "vol20", "vol20_pctl", "limit_up", "limit_down"):
    assert temp[k][-1] is None, f"{k} 最后一天应为 None（今日快照不并入历史序列）"
if today_panel is not None:
    assert today_panel["n"] == N == temp["panel"]["n"], f"同口径快照 {today_panel['n']} != 面板 {N}"
    assert today_panel["n"] == len(matched), "matched 数不一致"

print("temp OK:", len(dates_all), "dates", dates_all[0], "→", dates_all[-1],
      "| lengths:", {k: len(temp[k]) for k in _KEYS})
print("temp today: panel", None if today_panel is None else
      {k: today_panel.get(k) for k in ("n", "up_ratio", "median_pct", "limit_up", "limit_down")},
      "| all", {k: today_all.get(k) for k in ("n", "up_ratio", "median_pct", "limit_up", "limit_down")})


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
# 全历史（2000-01 起）降采样到周（每 5 个交易日一个点）→ 风格估值 4 线一张图用
n = len(style_dates)
keep = list(range(0, n, 5))
if keep[-1] != n - 1:
    keep.append(n - 1)
style_pe = {"dates": [style_dates[i] for i in keep],
            "indices": [{"code": x["code"], "name": x["name"], "short": x["short"], "desc": x["desc"],
                         "last_pe": x["last_pe"]} for x in sidx],
            "series": {x["code"]: [style["series"][x["code"]][i] for i in keep] for x in sidx},
            "stats": {k: {c: style["stats"][k][c] for c in style["stats"][k]} for k in ("1y", "3y", "5y", "all")},
            "latest_date": style["latest_date"], "source": style["source"],
            "freq": "weekly（每 5 个交易日取 1 点）", "start": style_dates[0]}
assert len(style_pe["dates"]) == len(keep) and style_pe["dates"][-1] == style_dates[-1]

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

# --------------------------------------------------------------------------- #
# P4 审查修正：市场摘要只陈述读数，不推断「权重拖累」（只改原型快照文字，不动生产 today/insight.py）
# --------------------------------------------------------------------------- #
import copy as _copy  # noqa: E402

_sh = next((x for x in (today.get("indexes") or []) if x.get("code") == "sh000001"), {})
_med = today["breadth"].get("median_pct")
_shp = _sh.get("pct")
_diff = round(float(_med) - float(_shp), 2) if (_med is not None and _shp is not None) else None


def _rewrite_insight(ins):
    out = _copy.deepcopy(ins or {})
    if not out:
        return out
    if _diff is not None:
        obj = (f"个股涨跌中位数 {_med:+.2f}%，上证指数 {_shp:+.2f}%，两者相差 {_diff:.2f} 个百分点。"
               "两者口径不同：中位数是全部个股（等权），上证是市值加权指数；"
               "这个差值只说明当日两个读数不同，不能直接推断权重股拖累或大小盘风格。")
    else:
        obj = "个股中位数与上证指数是两个不同口径的读数，不做因果推断。"
    s = out.get("summary") or ""
    if "权重" in s or "个股中位数比上证" in s:
        first = s.split("；")[0]
        tail = ""
        for mk in ("20日波动", "20 日波动", "核心池 ETF"):
            i = s.find(mk)
            if i >= 0:
                tail = " " + s[i:]
                break
        out["summary"] = first + "；" + obj + tail
    for it in out.get("inferences") or []:
        if it.get("title") == "指数与个股":
            it["text"] = obj
            it["basis"] = f"上证 {_shp:+.2f}% vs 中位数 {_med:+.2f}%（两个口径并列，不做因果推断）"
    unc = out.get("uncertainty") or []
    for i, u in enumerate(unc):
        if "ETF 份额为" in u:
            unc[i] = ("涨跌家数、涨跌中位数是全市场快照口径；ETF 估算净申购/净赎回 = 份额变化 × 当日收盘价 的估算，"
                      "不等于实际资金净流入，也不是「国家队」实盘。")
    return out


def _etf_words(x):
    x = x.replace("持续净申购", "估算净申购（连续）").replace("持续净赎回", "估算净赎回（连续）")
    x = x.replace("净申购", "估算净申购").replace("净赎回", "估算净赎回")
    return x.replace("估算估算", "估算")


insight_view = _rewrite_insight(today.get("insight"))
regime_view = _copy.deepcopy(today.get("regime") or {})
if regime_view.get("summary"):
    regime_view["summary"] = _etf_words(regime_view["summary"])
if isinstance(regime_view.get("etf"), dict) and regime_view["etf"].get("state"):
    regime_view["etf"]["state"] = _etf_words(regime_view["etf"]["state"])

# 防回归：摘要 / 推断里不能再出现「权重拖住」类无依据推断
_blob = json.dumps(insight_view, ensure_ascii=False)
assert "权重拖住" not in _blob and "强于权重" not in _blob, "insight 仍含权重拖累推断"

quality = today.get("data_quality") or {}
market = {
    "meta": {"asof": today["asof"], "asof_time": today["asof_time"], "built_at": today["built_at"],
             "panel_last": panel_last, "panel_n": N, "snapshot_n": today["breadth"]["n"],
             "insight_note": "P4 修正：原「个股/中小盘强于权重，指数被权重拖住」推断已改为只陈述中位数与上证指数的差值，不做因果推断",
             "quality": {"overall": quality.get("overall"), "label": quality.get("overall_label"),
                         "modules": {k: {"status": v.get("status"), "label": v.get("label"),
                                         "detail": v.get("detail"), "data_date": v.get("data_date")}
                                     for k, v in (quality.get("modules") or {}).items()}}},
    "insight": insight_view,
    "breadth": {k: today["breadth"].get(k) for k in
                ("n", "up", "down", "flat", "limit_up", "limit_down", "median_pct", "amount_yi", "dist")},
    "gainers": today["breadth"].get("gainers"), "losers": today["breadth"].get("losers"),
    "indexes": today["indexes"], "index_series": index_series,
    "temp": temp, "sectors": sectors, "industry_hist": ind_hist,
    "rotation": today.get("rotation_obs"), "vol_env": today.get("vol_env"),
    "regime": regime_view, "etf": etf, "style": style_pe,
}
wjson("market.json", market)
wjs("market", market)
print("market build %.1fs" % (time.time() - t0))




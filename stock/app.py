# -*- coding: utf-8 -*-
"""A股图鉴 · 看股 —— 快速看一只 A 股 / 美股。

挂载路径：/stock/   （由项目根 app.py 的同进程 DispatcherMiddleware 挂载）
接口：
  GET /stock/api/stocks             A 股 + 美股合并股票列表
  GET /stock/api/stock?code=...&period=d|w|m   一只股票的历史 K 线 + 摘要指标
"""
from __future__ import annotations

import calendar
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from flask import Flask, jsonify, make_response, request

from ssim import panel as panel_mod  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="")


def _guide_inject(html: str) -> str:
    """注入统一指标解释（glossary JSON + today/static/guide.js）。"""
    try:
        import glossary  # noqa: PLC0415
        g = json.dumps(glossary.all_dict(), ensure_ascii=False).replace("</", "<\\/")
        with open(ROOT / "today" / "static" / "guide.js", encoding="utf-8") as fh:
            js = fh.read()
        return html.replace("<!-- ATLAS_GUIDE -->",
                            "<script>window.ATLAS_GUIDE=" + g + ";</script>\n<script>" + js + "</script>")
    except Exception:  # noqa: BLE001
        return html

_PERIODS = {"d": ("日线", "天"), "w": ("周线", "周"), "m": ("月线", "月")}

# 审计修复 #1：code 会拼进文件路径，必须白名单校验。
# A 股：sh/sz/bj + 6 位数字；美股：us + 大写 ticker（含 BRK-B / BRK.B，按 universe_us.json 实际格式）。
_CODE_RE = re.compile(r"(?:sh|sz|bj)\d{6}|us[A-Z][A-Z0-9.\-]{0,9}")


def _valid_code(code: str) -> bool:
    """全码白名单校验。裸 6 位数字请先经 announce_mod.code_key 归一化再校验。"""
    return bool(_CODE_RE.fullmatch(str(code or "")))


def _market(code: str) -> str:
    return "us" if str(code or "").startswith("us") else "cn"


def _num_arr(a):
    return [None if not np.isfinite(x) else round(float(x), 4) for x in a]


def _ema(a: np.ndarray, span: int) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.empty(len(a), dtype=float)
    out[0] = a[0]
    for i in range(1, len(a)):
        out[i] = alpha * a[i] + (1.0 - alpha) * out[i - 1]
    return out


def _kdj_full(closes, HH, LL):
    """标准 KDJ(9,3,3)：从序列起点（k=d=50）递推，返回 k/d/j 三条全序列。

    P5 修正：`_stats()` 与 `_indicator_series()` 共用这一个函数，口径完全一致。
    之前 `_stats()` 只从最后 60 根开始、`_indicator_series()` 从 0 开始，两套算法。
    """
    m = len(closes)
    k = np.full(m, np.nan)
    d = np.full(m, np.nan)
    j = np.full(m, np.nan)
    kk, dd = 50.0, 50.0
    for i in range(m):
        lo9 = float(np.nanmin(LL[max(0, i - 8):i + 1]))
        hi9 = float(np.nanmax(HH[max(0, i - 8):i + 1]))
        rsv = (closes[i] - lo9) / (hi9 - lo9) * 100.0 if hi9 > lo9 else 50.0
        kk = 2.0 / 3.0 * kk + 1.0 / 3.0 * rsv
        dd = 2.0 / 3.0 * dd + 1.0 / 3.0 * kk
        k[i], d[i], j[i] = kk, dd, 3.0 * kk - 2.0 * dd
    return k, d, j


def _stats(code: str) -> dict | None:
    market = _market(code)
    try:
        p = panel_mod.load("d", market)
    except Exception:  # noqa: BLE001
        return None
    j = p.pos.get(code)
    if j is None:
        return None
    C, H, L, V = p.C[:, j], p.H[:, j], p.L[:, j], p.V[:, j]
    ok = np.isfinite(C)
    idx = np.where(ok)[0]
    if len(idx) < 2:
        return None
    t = int(idx[-1])

    # 审计修复 #4：回看统一为「按有效收盘回数」（与 /api/quotes 一致）。
    # 停牌（NaN）不再让 ret/prev 变 None，而是回看最近的有效收盘。
    def ret(k):
        if len(idx) <= k:
            return None
        i = int(idx[-1 - k])
        if not np.isfinite(C[i]) or C[i] <= 0:
            return None
        return round(float((C[t] / C[i] - 1) * 100), 2)

    prev_i = int(idx[-2])   # 最近一根有效收盘（len(idx) >= 2 已保证）

    def mkt_ret(k):
        i = t - k
        if i < 0 or not np.isfinite(p.mkt[i]) or p.mkt[i] <= 0:
            return None
        return round(float((p.mkt[t] / p.mkt[i] - 1) * 100), 2)

    ytd = None
    mkt_ytd = None
    year = str(p.dates[t])[:4]
    for i in range(idx[0], t + 1):
        if str(p.dates[i]).startswith(year) and np.isfinite(C[i]) and C[i] > 0:
            ytd = round(float((C[t] / C[i] - 1) * 100), 2)
            if np.isfinite(p.mkt[i]) and p.mkt[i] > 0:
                mkt_ytd = round(float((p.mkt[t] / p.mkt[i] - 1) * 100), 2)
            break
    lo = max(int(idx[0]), t - 251)
    hi = np.nanmax(H[lo:t + 1])
    low = np.nanmin(L[lo:t + 1])
    pos = None
    if np.isfinite(hi) and np.isfinite(low) and hi > low:
        pos = round(float((C[t] - low) / (hi - low) * 100), 1)
    mdd = None
    mdd_peak = mdd_trough = None
    seg = C[lo:t + 1]
    if np.isfinite(seg).sum() >= 20:
        run = np.maximum.accumulate(np.where(np.isfinite(seg), seg, -np.inf))
        with np.errstate(divide="ignore", invalid="ignore"):
            dd = seg / run - 1
        mdd = round(float(np.nanmin(dd) * 100), 1)
        if np.isfinite(dd).any() and float(np.nanmin(dd)) < 0:
            ti = int(np.nanargmin(dd))
            pre = np.where(np.isfinite(seg[:ti + 1]), seg[:ti + 1], -np.inf)
            pi = int(np.argmax(pre))
            mdd_peak, mdd_trough = p.dates[lo + pi], p.dates[lo + ti]
    seg = C[idx[0]:t + 1]
    valid_seg = np.isfinite(seg)
    closes = seg[valid_seg]
    # 20 日年化波动：最近 20 个「有效收盘」的对数收益（至少 10 个收益才给）。
    # 修掉旧实现 C[t-20:t+1] 在 t<20 时负索引回绕、停牌 NaN 混入窗口的问题。
    vol20 = None
    lr = np.diff(np.log(closes[-21:]))
    lr = lr[np.isfinite(lr)]
    if len(lr) >= 10:
        vol20 = round(float(np.std(lr) * math.sqrt(252) * 100), 1)
    ma = {}
    for n in (5, 10, 20, 60):
        ma[f"ma{n}"] = round(float(np.mean(closes[-n:])), 2) if len(closes) >= n else None
    rsi14 = None
    if len(closes) >= 15:
        d = np.diff(closes[-15:])
        gain = float(np.mean(np.where(d > 0, d, 0.0)))
        loss = float(np.mean(np.where(d < 0, -d, 0.0)))
        if loss > 0:
            rsi14 = round(100.0 - 100.0 / (1.0 + gain / loss), 1)
        elif gain > 0:
            rsi14 = 100.0
    macd = {"dif": None, "dea": None, "hist": None}
    if len(closes) >= 35:
        e12, e26 = _ema(closes, 12), _ema(closes, 26)
        dif = e12 - e26
        dea = _ema(dif, 9)
        macd = {"dif": round(float(dif[-1]), 3), "dea": round(float(dea[-1]), 3),
                "hist": round(float((dif[-1] - dea[-1]) * 2), 3)}
    kdj = {"k": None, "d": None, "j": None}
    if len(closes) >= 9:
        # 与 _indicator_series 共用 _kdj_full（同一函数 → 末值必然一致）
        HH = H[idx[0]:t + 1][valid_seg]
        LL = L[idx[0]:t + 1][valid_seg]
        ks, ds, js = _kdj_full(closes, HH, LL)
        kdj = {"k": round(float(ks[-1]), 1), "d": round(float(ds[-1]), 1),
               "j": round(float(js[-1]), 1)}
    # 审计修复 #9：量比分母 = 过去 20 个交易日均量（不含当日，与 glossary.volume_ratio 口径一致）
    _vprev = V[max(0, t - 20):t]
    avgv = float(np.nanmean(_vprev)) if np.isfinite(_vprev).any() else None
    vol_ratio = round(float(V[t] / avgv), 2) if avgv and avgv > 0 and np.isfinite(V[t]) else None
    mkt5, mkt20, mkt60 = mkt_ret(5), mkt_ret(20), mkt_ret(60)
    mkt120, mkt252 = mkt_ret(120), mkt_ret(252)
    r5, r20, r60, r120, r252 = ret(5), ret(20), ret(60), ret(120), ret(252)
    lr60 = np.diff(np.log(closes[-61:])) if len(closes) >= 31 else np.array([])
    lr60 = lr60[np.isfinite(lr60)]
    vol60 = round(float(np.std(lr60) * math.sqrt(252) * 100), 1) if len(lr60) >= 30 else None
    return {
        "price": round(float(C[t]), 2), "prev": round(float(C[prev_i]), 2),
        "chg_pct": ret(1), "ret5": r5, "ret20": r20, "ret60": r60, "ret120": r120, "ret252": r252,
        "rel5": None if r5 is None or mkt5 is None else round(r5 - mkt5, 2),
        "rel20": None if r20 is None or mkt20 is None else round(r20 - mkt20, 2),
        "rel60": None if r60 is None or mkt60 is None else round(r60 - mkt60, 2),
        "rel120": None if r120 is None or mkt120 is None else round(r120 - mkt120, 2),
        "rel252": None if r252 is None or mkt252 is None else round(r252 - mkt252, 2),
        "rel_ytd": None if ytd is None or mkt_ytd is None else round(ytd - mkt_ytd, 2),
        "ytd": ytd, "high52": None if not np.isfinite(hi) else round(float(hi), 2),
        "low52": None if not np.isfinite(low) else round(float(low), 2), "range_pos": pos,
        "dist_high": round(float((C[t] / hi - 1) * 100), 2) if np.isfinite(hi) and hi > 0 else None,
        "dist_low": round(float((C[t] / low - 1) * 100), 2) if np.isfinite(low) and low > 0 else None,
        "mdd1y_start": p.dates[lo],
        "mdd1y_peak": mdd_peak, "mdd1y_trough": mdd_trough,
        "vol20_pct": vol20, "vol60_pct": vol60, "mdd1y_pct": mdd,
        "avg_vol20": None if avgv is None else round(avgv, 0), "vol_ratio": vol_ratio,
        "ma5": ma["ma5"], "ma10": ma["ma10"], "ma20": ma["ma20"], "ma60": ma["ma60"],
        "rsi14": rsi14, "macd": macd, "kdj": kdj,
        "date": p.dates[t], "first_date": p.dates[int(idx[0])],
    }


# =====================================================================
# P5 · 个股指标序列（daysig）—— 与 _stats 同口径
# =====================================================================
def _indicator_series(code: str) -> dict | None:
    """日线指标全序列：ma5/10/20/60, macd{dif,dea,hist}, rsi14, kdj{k,d,j}, vol20, drawdown。
    与 _stats() 的末值口径完全一致（只把“最后一个值”铺成对齐全长序列）。
    """
    market = _market(code)
    try:
        p = panel_mod.load("d", market)
    except Exception:  # noqa: BLE001
        return None
    j = p.pos.get(code)
    if j is None:
        return None
    C = np.asarray(p.C[:, j], dtype=float)
    H = np.asarray(p.H[:, j], dtype=float)
    L = np.asarray(p.L[:, j], dtype=float)
    ok = np.isfinite(C)
    valid = np.where(ok)[0]
    if len(valid) < 2:
        return None
    T = len(C)
    closes = C[ok]
    HH = H[ok]
    LL = L[ok]
    m = len(closes)

    def expand(vals, nd=3):
        out = [None] * T
        for k in range(m):
            v = vals[k]
            if v is not None and np.isfinite(v):
                out[int(valid[k])] = round(float(v), nd)
        return out

    # MA
    ma = {}
    for n in (5, 10, 20, 60):
        arr = np.full(m, np.nan)
        if m >= n:
            cs = np.concatenate([[0.0], np.cumsum(closes)])
            arr[n - 1:] = (cs[n:] - cs[:-n]) / n
        ma[f"ma{n}"] = expand(arr, 2)

    # MACD(12,26,9)（与 _stats 相同的 _ema）
    e12, e26 = _ema(closes, 12), _ema(closes, 26)
    dif = e12 - e26
    dea = _ema(dif, 9)
    hist = (dif - dea) * 2
    macd = {"dif": expand(dif, 3), "dea": expand(dea, 3), "hist": expand(hist, 3)}

    # RSI14（与 _stats 完全相同：最近 15 根收盘 → 14 个差分的简单均值）
    rsi = np.full(m, np.nan)
    diff = np.diff(closes)
    for i in range(14, m):
        d = diff[i - 14:i]
        gain = float(np.mean(np.where(d > 0, d, 0.0)))
        loss = float(np.mean(np.where(d < 0, -d, 0.0)))
        if loss > 0:
            rsi[i] = 100.0 - 100.0 / (1.0 + gain / loss)
        elif gain > 0:
            rsi[i] = 100.0
    rsi14 = expand(rsi, 1)

    # KDJ(9,3,3) —— 与 _stats 共用 _kdj_full（同一口径）
    kk, dd, jj = _kdj_full(closes, HH, LL)
    kdj = {"k": expand(kk, 1), "d": expand(dd, 1), "j": expand(jj, 1)}

    # 20 日年化波动率
    vol = np.full(m, np.nan)
    if m > 20:
        lr = np.diff(np.log(closes))
        for i in range(20, m):
            seg = lr[i - 20:i]
            if len(seg) == 20:
                vol[i] = float(np.std(seg) * math.sqrt(252.0) * 100.0)
    vol20 = expand(vol, 1)

    # 回撤（从历史最高点）
    run = np.maximum.accumulate(closes)
    ddv = (closes / run - 1.0) * 100.0
    drawdown = expand(ddv, 1)

    return {"ma5": ma["ma5"], "ma10": ma["ma10"], "ma20": ma["ma20"], "ma60": ma["ma60"],
            "macd": macd, "rsi14": rsi14, "kdj": kdj, "vol20": vol20, "drawdown": drawdown}


@app.after_request
def _no_cache(resp):
    if request.path.startswith("/api/") or request.path in ("/", "/index.html") or request.path.endswith((".js", ".css")):
        resp.headers["Cache-Control"] = "no-store, max-age=0, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers.pop("ETag", None)
    return resp


@app.get("/")
def index():
    html = (ROOT / "stock" / "static" / "index.html").read_text(encoding="utf-8")

    def vt(name):
        try:
            return int((ROOT / "stock" / "static" / name).stat().st_mtime)
        except OSError:
            return 0

    html = html.replace('href="app.css"', 'href="app.css?v=%d"' % vt("app.css"))
    html = html.replace('src="app.js"', 'src="app.js?v=%d"' % vt("app.js"))
    html = _guide_inject(html)
    r = make_response(html)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    return r


@app.get("/api/stocks")
def api_stocks():
    stocks = []
    try:
        for mk in ("cn", "us"):
            try:
                p = panel_mod.load("w", mk)
            except Exception:  # noqa: BLE001
                continue
            stocks.extend({"code": c, "name": n, "market": mk}
                          for c, n in zip(p.codes, p.names))
        return jsonify({"ok": True, "n": len(stocks), "stocks": stocks})
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400


_IND_CACHE = {"map": None, "mtime": None}


def _industry_map() -> dict:
    """data/industry.json 的 map（代码 → {sw1,sw2}）。按文件 mtime 失效；读不到就 {}（不抛错）。"""
    p = ROOT / "data" / "industry.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        mt = None
    if _IND_CACHE["map"] is None or mt != _IND_CACHE["mtime"]:
        try:
            with open(p, encoding="utf-8") as fh:
                j = json.load(fh)
            _IND_CACHE["map"] = j.get("map") or {}
        except Exception:  # noqa: BLE001
            _IND_CACHE["map"] = {}
        _IND_CACHE["mtime"] = mt
    return _IND_CACHE["map"]


@app.get("/api/quotes")
def api_quotes():
    """自选列表批量报价（日线收盘口径）：最新价 / 当日 / 5日 / 20日 / 行业 / 估算成交额。

    缺数据一律 null（不写 0）：ret5 需要 6 根收盘；amt_yi 只在 A 股、且有成交量时给（收盘 × 成交量，估算）。
    """
    raw = (request.args.get("codes") or "").strip()
    codes: list[str] = []
    for c in raw.split(","):
        c = c.strip()
        if c and _valid_code(c) and c not in codes:
            codes.append(c)
    codes = codes[:80]
    out: list[dict] = []
    panels: dict = {}
    for code in codes:
        mk = _market(code)
        try:
            if mk not in panels:
                panels[mk] = panel_mod.load("d", mk)
            p = panels[mk]
            j = p.pos.get(code)
            if j is None:
                continue
            C = p.C[:, j]
            idx = np.where(np.isfinite(C))[0]
            if len(idx) < 2:
                continue
            t = int(idx[-1])
            cur, prev = float(C[t]), float(C[int(idx[-2])])
            if cur <= 0 or prev <= 0:
                continue
            ret20 = None
            if len(idx) >= 21:
                base = float(C[int(idx[-21])])
                ret20 = round((cur / base - 1) * 100, 2) if base > 0 else None
            ret5 = None
            if len(idx) >= 6:
                b5 = float(C[int(idx[-6])])
                ret5 = round((cur / b5 - 1) * 100, 2) if b5 > 0 else None
            amt_yi = None
            if mk == "cn":
                try:
                    vv = float(p.V[t, j])
                    if np.isfinite(vv) and vv > 0:
                        amt_yi = round(cur * vv / 1e8, 2)
                except Exception:  # noqa: BLE001
                    amt_yi = None
            ind = _industry_map().get(code) or {}
            out.append({
                "code": code, "name": p.names[j], "market": mk,
                "price": round(cur, 2), "prev": round(prev, 2),
                "chg_pct": round((cur / prev - 1) * 100, 2),
                "ret5": ret5, "ret20": ret20, "date": p.dates[t],
                "industry": ind.get("sw1"), "sw2": ind.get("sw2"), "amt_yi": amt_yi,
            })
        except Exception:  # noqa: BLE001
            continue
    return jsonify({"ok": True, "n": len(out), "quotes": out})


def _industry_brief(code: str) -> dict:
    """同行业相对强弱（申万一级，20/60 日）——只读价格，不含基本面。"""
    try:
        from ssim import industry as industry_mod  # noqa: PLC0415
        p = panel_mod.load("d", _market(code))
        j = p.pos.get(code)
        if j is None:
            return {"available": False, "reason": "面板里没有这只"}
        C = p.C[:, j]
        idx = np.where(np.isfinite(C))[0]
        t = int(idx[-1])
        items = [industry_mod.strength("d", code, t, H) for H in (20, 60)]
        r = items[0]
        return {"available": bool(r.get("available")), "sw1": r.get("sw1"), "sw2": r.get("sw2"),
                "items": items}
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": str(e)[:120]}


@app.get("/api/stock")
def api_stock():
    code = (request.args.get("code") or "").strip()
    period = (request.args.get("period") or "d").strip()
    if not code:
        return jsonify({"error": "缺少 code"}), 400
    if not _valid_code(code):
        return jsonify({"error": "非法股票代码"}), 400
    if period not in _PERIODS:
        return jsonify({"error": "period 只能是 d / w / m"}), 400
    market = _market(code)
    try:
        p = panel_mod.load(period, market)
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 400
    j = p.pos.get(code)
    if j is None:
        return jsonify({"error": "没有这只股票：%s" % code}), 404
    C = p.C[:, j]
    idx = np.where(np.isfinite(C))[0]
    if not len(idx):
        return jsonify({"error": "这只股票没有 K 线"}), 404
    first, last = int(idx[0]), int(idx[-1])
    st = _stats(code)
    return jsonify({
        "ok": True, "code": code, "name": p.names[j], "market": market,
        "currency": "USD" if market == "us" else "CNY",
        "period": period, "period_cn": _PERIODS[period][0], "unit": _PERIODS[period][1],
        "dates": p.dates, "o": _num_arr(p.O[:, j]), "h": _num_arr(p.H[:, j]),
        "l": _num_arr(p.L[:, j]), "c": _num_arr(C), "v": _num_arr(p.V[:, j]),
        "T": p.T, "first": first, "last": last, "last_date": p.dates[last],
        "stats": st,
        "series": _indicator_series(code) if period == "d" else None,
        "industry": _industry_brief(code),
    })


# =====================================================================
# P5 · 个股相对强弱：个股 vs 等权全市场 vs 沪深300 vs 申万行业（归一化 起点=100）
# =====================================================================
INDEX_HISTORY_FILE = ROOT / "today" / "data" / "index_history.json"
SW_INDUSTRY_FILE = ROOT / "today" / "data" / "sw_industry.json"


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return None


def _date_cut(dates, months):
    if not months:
        return 0
    last = str(dates[-1])
    y, m, dd = int(last[:4]), int(last[5:7]), int(last[8:10])
    total = y * 12 + (m - 1) - months
    cy, cm = divmod(total, 12)
    # 审计修复 #3：目标月可能没有 dd 号（如 3-31 回看 1 月 → 2-31 不存在）。
    # clamp 到目标月最后一天；末日恰为月末时按「整月回看」（取目标月 1 号为界），
    # 避免非法日期字符串把整个目标月排除掉。
    if dd >= calendar.monthrange(y, m)[1]:
        cut = "%04d-%02d-01" % (cy, cm + 1)
    else:
        cut = "%04d-%02d-%02d" % (cy, cm + 1, min(dd, calendar.monthrange(cy, cm + 1)[1]))
    for i, d in enumerate(dates):
        if str(d) >= cut:
            return i
    return 0


@app.get("/api/relative")
def api_relative():
    """个股 vs 等权全市场 vs 沪深300 vs 申万行业的归一化序列（起点=100）。

    GET /api/relative?code=sh600519&months=12
    数据：日线面板（个股 / p.mkt 等权全市场）· today/data/index_history.json（sh000300）·
          today/data/sw_industry.json（申万一级行业 close，流通市值加权）。
    行业：读 data/industry.json 的 sw1，再按名称对到申万一级行业指数（与行业地图同一口径）。
    """
    code = (request.args.get("code") or "").strip()
    if not code:
        return jsonify({"ok": False, "error": "缺少 code"}), 400
    if not _valid_code(code):
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    try:
        months = int(request.args.get("months") or 12)
    except (TypeError, ValueError):
        months = 12
    months = max(0, min(120, months))
    market = _market(code)
    try:
        p = panel_mod.load("d", market)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400
    j = p.pos.get(code)
    if j is None:
        return jsonify({"ok": False, "error": "没有这只股票：%s" % code}), 404
    dates_all = [str(d) for d in p.dates]
    C = np.asarray(p.C[:, j], dtype=float)
    mkt = np.asarray(p.mkt, dtype=float)
    start = _date_cut(dates_all, months)
    last_i = len(dates_all) - 1
    # 最末有效日（停牌则回退）
    while last_i > 0 and not np.isfinite(C[last_i]):
        last_i -= 1
    dates = dates_all[start:last_i + 1]
    n = len(dates)
    if n < 2:
        return jsonify({"ok": False, "error": "该区间数据不足"}), 200

    stock = [float(x) if np.isfinite(x) else None for x in C[start:last_i + 1]]
    market_s = [float(x) if np.isfinite(x) else None for x in mkt[start:last_i + 1]]

    # 沪深300（仅 A 股）
    hs = None
    if market == "cn":
        ih = _load_json(INDEX_HISTORY_FILE) or {}
        for it in ih.get("indices") or []:
            if it.get("code") == "sh000300":
                hs = {d: v for d, v in zip(it.get("dates") or [], it.get("close") or [])}
                break
        if hs is None and "sh000300" in (ih.get("series") or {}):      # 兼容旧结构
            s = ih["series"]["sh000300"]
            ds = ih.get("dates") or []
            hs = {d: v for d, v in zip(ds, s)}
    hs_v = [hs.get(d) if hs else None for d in dates] if hs else None

    # 申万一级行业（按名称）
    ind_name = None
    ind_v = None
    if market == "cn":
        info = _industry_map().get(code) or {}
        sw1 = info.get("sw1")
        if sw1:
            sw = _load_json(SW_INDUSTRY_FILE) or {}
            cid = None
            for it in sw.get("indices") or []:
                if it.get("name") == sw1:
                    cid = it.get("code"); break
            if cid:
                dlist = sw.get("dates") or []
                arr = (sw.get("close") or {}).get(cid) or []
                mp = {d: v for d, v in zip(dlist, arr)}
                ind_v = [mp.get(d) for d in dates]
                ind_name = sw1

    # 共同起点：对存在的序列，从 start 起找第一根都有值的
    def _ok(i):
        return (stock[i] is not None and market_s[i] is not None and
                (hs_v is None or hs_v[i] is not None) and
                (ind_v is None or ind_v[i] is not None))
    s0 = 0
    while s0 < len(dates) and not _ok(s0):
        s0 += 1
    aligned = s0 < len(dates)
    if not aligned:
        # P5 复审修正：找不到共同起点时，**不允许**把每条曲线各自归一化后继续展示
        # （否则不同日期的起点会被当成同一基准，产生误导性的相对走势）。
        # 明确返回不可比较状态 + 原因，前端不得当作有效相对走势。
        cov = {
            "stock": any(v is not None for v in stock),
            "market": any(v is not None for v in market_s),
            "hs300": (hs_v is not None and any(v is not None for v in hs_v)),
            "industry": (ind_v is not None and any(v is not None for v in ind_v)),
        }
        return jsonify({
            "ok": False, "comparable": False, "aligned": False, "common_start": None,
            "reason": "no_common_start",
            "error": "找不到共同交易日起点：个股 / 等权全市场 / 沪深300 / 申万行业 没有同一交易日同时有收盘价，"
                     "无法做相对走势比较。",
            "code": code, "name": str(p.names[j]), "market_kind": market,
            "range": {"months": months, "start": dates[0], "end": dates[-1]},
            "coverage": cov,
            "dates": None,
            "stock": None, "market": None, "hs300": None, "industry": None,
            "names": {"stock": str(p.names[j]), "market": "等权全市场（panel.mkt）",
                      "hs300": "沪深300" if cov["hs300"] else None,
                      "industry": ind_name},
            "unit": "起点=100（首个共同交易日收盘价 = 100）",
            "note": "无共同起点：不输出相对走势，也不对各序列分别归一化。",
        }), 200

    dates = dates[s0:]
    stock = stock[s0:]
    market_s = market_s[s0:]
    hs_v = hs_v[s0:] if hs_v is not None else None
    ind_v = ind_v[s0:] if ind_v is not None else None

    def norm(arr):
        if arr is None or not arr:
            return None
        base = arr[0]
        if base is None or not (base > 0):
            return [None] * len(arr)
        return [round(v / base * 100.0, 2) if v is not None else None for v in arr]

    out = {
        "ok": True, "code": code, "name": str(p.names[j]), "market": market,
        "asof": dates[-1], "range": {"months": months, "start": dates[0], "end": dates[-1]},
        "dates": dates,
        "stock": norm(stock),
        "market": norm(market_s),
        "hs300": norm(hs_v),
        "industry": norm(ind_v),
        "names": {"stock": str(p.names[j]), "market": "等权全市场（panel.mkt）",
                  "hs300": "沪深300" if hs_v is not None else None,
                  "industry": ind_name},
        "unit": "起点=100（首个共同交易日收盘价 = 100）",
        "aligned": True,
        "comparable": True,
        "common_start": dates[0],
        "note": "hs300 为新浪指数日线；行业为申万一级行业指数（流通市值加权）；全市场为等权全市场（panel.mkt）。"
                "只做走势对比，不构成买卖信号。",
    }
    if hs_v is not None and len(hs_v) != len(dates):
        out["hs300"] = None
    return jsonify(out)


# =====================================================================
# P5 · 个股公告（巨潮主源 + 上交所 / 深交所辅源）  —  数据层在 stock/announce.py
# =====================================================================
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import announce as announce_mod  # noqa: E402
import finance as finance_mod  # noqa: E402

_ANN_FRESH_SEC = 12 * 3600   # 12 小时内不重复抓；?refresh=1 强制


def _ann_fresh(st: dict | None) -> bool:
    if not st or not st.get("updated"):
        return False
    try:
        ts = datetime.fromisoformat(st["updated"]).timestamp()
    except Exception:  # noqa: BLE001
        return False
    return (time.time() - ts) < _ANN_FRESH_SEC


def _ann_public(it: dict) -> dict:
    """接口只发必要字段（不发 ids / 内部字段）。"""
    return {k: it.get(k) for k in ("id", "title", "published_at", "published_date", "category", "category_cn",
                                   "subtype", "tier", "url", "page_url", "size_kb", "src", "event_date")}


def _ann_sources(st: dict) -> dict:
    out = {}
    for k, v in (st.get("sources") or {}).items():
        out[k] = {"ok": bool(v.get("ok")), "at": v.get("at"), "error": v.get("error") or "",
                  "total": v.get("total"), "fetched": v.get("fetched")}
        if v.get("note"):
            out[k]["note"] = v["note"]
        if v.get("covered") is False:
            out[k]["covered"] = False
    return out


@app.get("/api/announce")
def api_announce():
    """个股公告列表（分页 / 分类 / 关键词 / 时间范围 / 日期 / 锚点）+ K 线标记。

    GET /api/announce?code=sz300979&page=1&page_size=20&category=fin&q=业绩&from=2026-01-01&to=&date=&anchor=
    GET /api/announce?code=sz300979&markers=1   → 按日期聚合的公告（K 线标记用，只要 tier=major）
    """
    try:
        code = announce_mod.code_key(request.args.get("code"))
    except ValueError:
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not code:
        return jsonify({"ok": False, "error": "缺少 code"}), 400
    if not _valid_code(code):
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not (code.startswith("sh") or code.startswith("sz")):
        return jsonify({"ok": False, "error": "公告目前只覆盖 A 股（沪深）", "code": code}), 200

    st = announce_mod.load(code)
    refresh = request.args.get("refresh") == "1"
    if refresh or not _ann_fresh(st):
        try:
            announce_mod.refresh(code, name=(request.args.get("name") or "").strip(), pages=2,
                                 also_secondary=True)
        except Exception as e:  # noqa: BLE001
            if st is None:
                return jsonify({"ok": False, "error": "公告抓取失败：" + str(e)[:120], "code": code})
        st = announce_mod.load(code) or st

    if st is None:
        return jsonify({"ok": False, "error": "暂时没有这只股票的公告（抓取失败）", "code": code})

    if request.args.get("markers") == "1":
        return jsonify({"ok": True, "code": code, "name": st.get("name") or "",
                        "dates": announce_mod.markers(st, major_only=True),
                        "updated": st.get("updated"), "total": len(st.get("items") or [])})

    page = request.args.get("page") or 1
    page_size = request.args.get("page_size") or 20
    try:
        page = int(page); page_size = int(page_size)
    except (TypeError, ValueError):
        page, page_size = 1, 20
    r = announce_mod.list_items(st, page=page, page_size=page_size,
                                category=(request.args.get("category") or "").strip(),
                                q=(request.args.get("q") or "").strip(),
                                date_from=(request.args.get("from") or "").strip(),
                                date_to=(request.args.get("to") or "").strip(),
                                date=(request.args.get("date") or "").strip(),
                                anchor=(request.args.get("anchor") or "").strip(),
                                tier=(request.args.get("tier") or "").strip())
    items = st.get("items") or []
    last30 = ""
    try:
        last30 = (datetime.now().date() - timedelta(days=30)).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    recent30 = sum(1 for x in items if (x.get("published_date") or "") >= last30) if last30 else 0
    latest = items[0] if items else None
    major_latest = next((x for x in items if x.get("tier") == "major"), None)
    return jsonify({
        "ok": True, "code": code, "name": st.get("name") or "",
        "updated": st.get("updated"), "sources": _ann_sources(st),
        "total": r["total"], "page": r["page"], "page_size": r["page_size"], "pages": r["pages"],
        "counts": r["counts"], "items": [_ann_public(x) for x in r["items"]],
        "all_total": len(items), "recent30": recent30,
        "latest": _ann_public(latest) if latest else None,
        "latest_major": _ann_public(major_latest) if major_latest else None,
    })


@app.get("/api/announce/detail")
def api_announce_detail():
    """某条公告的「结构化摘要」（规则抽取，逐条引用原文）。按需下载 PDF → pypdf → 摘要 → 缓存。"""
    try:
        code = announce_mod.code_key(request.args.get("code"))
    except ValueError:
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    aid = (request.args.get("id") or "").strip()
    if not code or not aid:
        return jsonify({"ok": False, "error": "缺少 code 或 id"}), 400
    if not _valid_code(code):
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    try:
        r = announce_mod.summary_for(code, aid, force=(request.args.get("force") == "1"))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "status": "error", "reason": str(e)[:160]})
    out = {"ok": bool(r.get("ok")), "status": r.get("status")}
    if r.get("ok"):
        s = r.get("summary") or {}
        out["summary"] = {k: s.get(k) for k in ("method", "generated", "highlights", "figures", "parties", "stage",
                                                 "stage_quote", "uncertain", "event_date", "at", "pages")}
    else:
        out["reason"] = r.get("reason") or (r.get("summary") or {}).get("error") or "解析失败"
    if r.get("item"):
        out["item"] = _ann_public(r["item"])
    return jsonify(out)


@app.get("/api/announce/digest")
def api_announce_digest():
    """自选股公告动态：读已有缓存汇总「重要」公告；没缓存的代码放 missing（fill=1 时顺手抓几只）。"""
    raw = (request.args.get("codes") or "").strip()
    codes = []
    for c in raw.split(","):
        if not c.strip():
            continue
        try:
            codes.append(announce_mod.code_key(c))
        except ValueError:
            continue
    codes = [c for c in codes if _valid_code(c) and c.startswith(("sh", "sz"))][:80]
    if not codes:
        return jsonify({"ok": True, "n": 0, "items": [], "missing": [], "have": []})
    try:
        limit = int(request.args.get("limit") or 60)
        days = int(request.args.get("days") or 120)
    except (TypeError, ValueError):
        limit, days = 60, 120
    d = announce_mod.digest(codes, limit=limit, days=days)
    if request.args.get("fill") == "1" and d.get("missing"):
        for c in d["missing"][:4]:
            try:
                announce_mod.refresh(c, pages=1, also_secondary=False)
            except Exception:  # noqa: BLE001
                pass
        d = announce_mod.digest(codes, limit=limit, days=days)
    d["ok"] = True
    return jsonify(d)


# =====================================================================
# P6 · 公司基本面（财务三表 + 主要指标 + 同行比较） — 数据层 stock/finance.py
# =====================================================================
@app.get("/api/finance")
def api_finance():
    """一只 A 股的基本面：5 年年度 + 8 个季度（累计）+ 8 个单季 + 异常提示 + 主营构成 + 公告匹配。

    GET /api/finance?code=sh600519[&refresh=1]
    口径：合并报表；利润表/现金流量表为年初至今累计；单季度 = 本期累计 − 上期累计；金额单位 元；缺失 null 不补 0。
    """
    try:
        code = announce_mod.code_key(request.args.get("code"))
    except ValueError:
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not code:
        return jsonify({"ok": False, "error": "缺少 code"}), 400
    if not _valid_code(code):
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not (code.startswith("sh") or code.startswith("sz")):
        return jsonify({"ok": False, "error": "基本面目前只覆盖 A 股（沪深）", "code": code})
    if request.args.get("refresh") == "1":
        try:
            finance_mod.refresh(code, force=True)
        except Exception:  # noqa: BLE001
            pass
    try:
        return jsonify(finance_mod.payload(code))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": "财务数据读取失败：" + str(e)[:160]})


@app.get("/api/finance/peer")
def api_finance_peer():
    """同行比较：同一申万一级行业内（抽样 ≤30 家）最新年报的 7 个指标分布 + 本股位置。"""
    try:
        code = announce_mod.code_key(request.args.get("code"))
    except ValueError:
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not code:
        return jsonify({"ok": False, "error": "缺少 code"}), 400
    if not _valid_code(code):
        return jsonify({"ok": False, "error": "非法股票代码"}), 400
    if not (code.startswith("sh") or code.startswith("sz")):
        return jsonify({"ok": False, "error": "基本面目前只覆盖 A 股（沪深）"})
    try:
        return jsonify(finance_mod.peer_payload(code))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": "同行比较失败：" + str(e)[:160]})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8600, threaded=True)

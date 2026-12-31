# -*- coding: utf-8 -*-
"""A股图鉴 · 看股 —— 快速看一只 A 股 / 美股。

挂载路径：/stock/   （由项目根 app.py 的同进程 DispatcherMiddleware 挂载）
接口：
  GET /stock/api/stocks             A 股 + 美股合并股票列表
  GET /stock/api/stock?code=...&period=d|w|m   一只股票的历史 K 线 + 摘要指标
"""
from __future__ import annotations

import json
import math
import os
import sys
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

    def ret(k):
        i = t - k
        if i < 0 or not np.isfinite(C[i]) or C[i] <= 0:
            return None
        return round(float((C[t] / C[i] - 1) * 100), 2)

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
    vol20 = None
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.diff(np.log(C[t - 20:t + 1]))
    lr = lr[np.isfinite(lr)]
    if len(lr) >= 10:
        vol20 = round(float(np.std(lr) * math.sqrt(252) * 100), 1)

    seg = C[idx[0]:t + 1]
    valid_seg = np.isfinite(seg)
    closes = seg[valid_seg]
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
        # 标准 KDJ(9,3,3)，从最后 60 根开始迭代足够收敛
        HH = H[idx[0]:t + 1][valid_seg]
        LL = L[idx[0]:t + 1][valid_seg]
        m = len(closes)
        k, d = 50.0, 50.0
        for i in range(max(0, m - 60), m):
            lo9 = float(np.nanmin(LL[max(0, i - 8):i + 1]))
            hi9 = float(np.nanmax(HH[max(0, i - 8):i + 1]))
            rsv = (closes[i] - lo9) / (hi9 - lo9) * 100.0 if hi9 > lo9 else 50.0
            k = 2.0 / 3.0 * k + 1.0 / 3.0 * rsv
            d = 2.0 / 3.0 * d + 1.0 / 3.0 * k
        kdj = {"k": round(float(k), 1), "d": round(float(d), 1),
               "j": round(float(3 * k - 2 * d), 1)}
    avgv = float(np.nanmean(V[max(0, t - 19):t + 1])) if np.isfinite(V[max(0, t - 19):t + 1]).any() else None
    vol_ratio = round(float(V[t] / avgv), 2) if avgv and avgv > 0 and np.isfinite(V[t]) else None
    mkt5, mkt20, mkt60 = mkt_ret(5), mkt_ret(20), mkt_ret(60)
    mkt120, mkt252 = mkt_ret(120), mkt_ret(252)
    r5, r20, r60, r120, r252 = ret(5), ret(20), ret(60), ret(120), ret(252)
    lr60 = np.diff(np.log(C[t - 60:t + 1])) if t >= 60 else np.array([])
    lr60 = lr60[np.isfinite(lr60)]
    vol60 = round(float(np.std(lr60) * math.sqrt(252) * 100), 1) if len(lr60) >= 30 else None
    return {
        "price": round(float(C[t]), 2), "prev": round(float(C[t - 1]), 2) if np.isfinite(C[t - 1]) else None,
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


_IND_CACHE = {"map": None}


def _industry_map() -> dict:
    """data/industry.json 的 map（代码 → {sw1,sw2}）。只读一次；读不到就 {}（不抛错）。"""
    if _IND_CACHE["map"] is None:
        try:
            with open(ROOT / "data" / "industry.json", encoding="utf-8") as fh:
                j = json.load(fh)
            _IND_CACHE["map"] = j.get("map") or {}
        except Exception:  # noqa: BLE001
            _IND_CACHE["map"] = {}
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
        if c and c not in codes:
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
        "industry": _industry_brief(code),
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8600, threaded=True)

# -*- coding: utf-8 -*-
"""A股图鉴 · 看股 —— 快速看一只 A 股 / 美股。

挂载路径：/stock/   （由项目根 app.py 的同进程 DispatcherMiddleware 挂载）
接口：
  GET /stock/api/stocks             A 股 + 美股合并股票列表
  GET /stock/api/stock?code=...&period=d|w|m   一只股票的历史 K 线 + 摘要指标
"""
from __future__ import annotations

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

_PERIODS = {"d": ("日线", "天"), "w": ("周线", "周"), "m": ("月线", "月")}


def _market(code: str) -> str:
    return "us" if str(code or "").startswith("us") else "cn"


def _num_arr(a):
    return [None if not np.isfinite(x) else round(float(x), 4) for x in a]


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

    ytd = None
    year = str(p.dates[t])[:4]
    for i in range(idx[0], t + 1):
        if str(p.dates[i]).startswith(year) and np.isfinite(C[i]) and C[i] > 0:
            ytd = round(float((C[t] / C[i] - 1) * 100), 2)
            break
    lo = max(int(idx[0]), t - 251)
    hi = np.nanmax(H[lo:t + 1])
    low = np.nanmin(L[lo:t + 1])
    pos = None
    if np.isfinite(hi) and np.isfinite(low) and hi > low:
        pos = round(float((C[t] - low) / (hi - low) * 100), 1)
    mdd = None
    seg = C[lo:t + 1]
    if np.isfinite(seg).sum() >= 20:
        run = np.maximum.accumulate(np.where(np.isfinite(seg), seg, -np.inf))
        with np.errstate(divide="ignore", invalid="ignore"):
            dd = seg / run - 1
        mdd = round(float(np.nanmin(dd) * 100), 1)
    vol20 = None
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.diff(np.log(C[t - 20:t + 1]))
    lr = lr[np.isfinite(lr)]
    if len(lr) >= 10:
        vol20 = round(float(np.std(lr) * math.sqrt(252) * 100), 1)
    return {
        "price": round(float(C[t]), 2), "prev": round(float(C[t - 1]), 2) if np.isfinite(C[t - 1]) else None,
        "chg_pct": ret(1), "ret5": ret(5), "ret20": ret(20), "ret60": ret(60), "ret252": ret(252),
        "ytd": ytd, "high52": None if not np.isfinite(hi) else round(float(hi), 2),
        "low52": None if not np.isfinite(low) else round(float(low), 2), "range_pos": pos,
        "vol20_pct": vol20, "mdd1y_pct": mdd,
        "avg_vol20": round(float(np.nanmean(V[max(0, t - 19):t + 1])), 0),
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
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8600, threaded=True)

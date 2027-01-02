# -*- coding: utf-8 -*-
"""美股（NYSE / Nasdaq / NYSE American 等）普通股清单 + Yahoo 复权日线。

数据源：
  · 清单：SEC company_tickers_exchange.json（公开、免 Key；需带联系方式的 UA）
  · 日线：Yahoo Finance chart API（前复权：adjclose / close 作为因子乘回 OHLC）

只保留交易所上市的普通股（剔除 ETF、SPAC/收购公司、Warrant/Right/Unit、优先股、基金等）。
代码统一为 `usTICKER`（如 usAAPL、usBRK-B）；后面的部分就是 Yahoo symbol。
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
import requests

from . import config

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
SEC_TICKERS = "https://www.sec.gov/files/company_tickers_exchange.json"
SEC_UA = {"User-Agent": "A-share-atlas/1.0 research contact@example.com"}
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
PERIOD1 = 1546300800              # 2019-01-01 00:00 UTC

BAD_WORDS = re.compile(
    r"(?i)\b(warrant|warrants|right|rights|unit|units|preferred|notes?|bonds?|"
    r"debentures?|fund|funds|etf|etn|acquisition|acquisitions|spac|shell)\b"
)


def fetch_universe() -> list[dict]:
    """全美交易所普通股清单（按代码排序）。失败抛异常。"""
    r = requests.get(SEC_TICKERS, headers=SEC_UA, timeout=40)
    r.raise_for_status()
    payload = r.json()
    fields = payload.get("fields") or ["cik", "name", "ticker", "exchange"]
    rows = payload.get("data") or []
    out: dict[str, dict] = {}
    for vals in rows:
        row = dict(zip(fields, vals))
        sym = str(row.get("ticker") or "").strip().upper()
        name = str(row.get("name") or "").strip()
        exch = str(row.get("exchange") or "").strip()
        if exch not in ("Nasdaq", "NYSE", "CBOE", "TXSE"):
            continue
        if not sym or not name or BAD_WORDS.search(name):
            continue
        if not re.fullmatch(r"[A-Z]{1,5}(-[A-Z]{1,2})?", sym):
            continue
        if "-" in sym:
            suf = sym.rsplit("-", 1)[-1]
            if suf.startswith("P") or suf in ("WT", "WI", "UN", "RT", "R", "U"):
                continue
        out.setdefault("us" + sym, {"code": "us" + sym, "symbol": sym,
                                    "name": name, "exchange": exch})
    return sorted(out.values(), key=lambda x: x["code"])


def fetch_us_stock(code: str, timeout: int = 25, retries: int = 3) -> dict | None:
    """抓一只美股，返回 {'d': int32, 'v': float32(n,5)}；失败返回 None。"""
    sym = code[2:] if code.startswith("us") else code
    url = YAHOO_CHART.format(sym=sym)
    params = {"period1": str(PERIOD1), "period2": str(int(time.time()) + 86400),
              "interval": "1d", "events": "div%2Csplits", "includeAdjustedClose": "true"}
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 404:
                return None
            if r.status_code != 200:
                last = RuntimeError("HTTP %s" % r.status_code)
                time.sleep(1.5 * (attempt + 1))
                continue
            j = r.json()
            res = (j.get("chart") or {}).get("result") or []
            if not res:
                return None
            rr = res[0]
            ts = rr.get("timestamp") or []
            q = ((rr.get("indicators") or {}).get("quote") or [{}])[0]
            adj = ((rr.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose") or []
            oo, hh, ll, cc, vv = (q.get(k) or [] for k in ("open", "high", "low", "close", "volume"))
            n = min(len(ts), len(oo), len(hh), len(ll), len(cc), len(vv))
            rows = []
            for i in range(n):
                try:
                    o, h, l, c, v = float(oo[i]), float(hh[i]), float(ll[i]), float(cc[i]), float(vv[i] or 0)
                except (TypeError, ValueError):
                    continue
                a = adj[i] if i < len(adj) and adj[i] is not None else None
                if not (o > 0 and h > 0 and l > 0 and c > 0):
                    continue
                f = (float(a) / c) if a and a > 0 else 1.0
                d = datetime.fromtimestamp(int(ts[i]), tz=timezone.utc).strftime("%Y-%m-%d")
                rows.append((d, o * f, h * f, l * f, c * f, v))
            rows = [x for x in rows if x[0] >= config.START_DATE]
            if len(rows) < 30:
                return None
            d = np.array([int(x[0].replace("-", "")) for x in rows], dtype=np.int32)
            v = np.array([[x[1], x[2], x[3], x[4], x[5]] for x in rows], dtype=np.float32)
            return {"d": d, "v": v}
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.2 * (attempt + 1))
    return None


def _fetch_raw(code: str):
    return fetch_us_stock(code)


def fetch_all(limit: int | None = None, progress=None, workers: int = 10,
              resume: bool = False) -> dict:
    """抓全美普通股（清单 + 每只日线）→ data/raw/daily_us.pkl + data/universe_us.json。

    resume=True 是**断点续抓**：跳过旧库已有的股票，只抓缺的（适合中断后接着跑）；
    默认 False 全量刷新。抓失败的股票保留旧库数据，不丢历史。
    """
    t0 = time.time()
    uni = fetch_universe()
    if limit:
        uni = uni[:limit]
    if not uni:
        raise RuntimeError("美股清单抓取失败")
    out, fail = {}, []
    codes = [u["code"] for u in uni]
    raw_fp = config.RAW / "daily_us.pkl"
    old = {}
    if not limit and raw_fp.exists():
        import pickle
        try:
            old = pickle.loads(raw_fp.read_bytes())
        except Exception:  # noqa: BLE001
            old = {}
    if resume:
        out = {c: old[c] for c in codes if c in old}
    to_fetch = [c for c in codes if c not in out]

    def _save():
        import pickle, os
        tmp = str(raw_fp) + ".tmp"
        config.RAW.mkdir(parents=True, exist_ok=True)
        with open(tmp, "wb") as fh:
            pickle.dump(out, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, raw_fp)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (code, r) in enumerate(zip(to_fetch, ex.map(_fetch_raw, to_fetch)), 1):
            if r is not None:
                out[code] = r
            else:
                fail.append(code)
                if code in old:
                    out[code] = old[code]     # 抓失败 → 保留旧历史
            done = len(codes) - len(to_fetch) + i
            if progress and done % 100 == 0:
                progress(done, len(uni), len(out), len(fail), time.time() - t0)
            if not limit and i % 500 == 0:
                _save()
    if not limit:
        _save()
        (config.DATA / "universe_us.json").write_text(json.dumps(uni, ensure_ascii=False),
                                                      encoding="utf-8")
    if progress:
        progress(len(uni), len(uni), len(out), len(fail), time.time() - t0)
    return {"total": len(uni), "ok": len(out), "fail": len(fail),
            "secs": round(time.time() - t0, 1), "fail_examples": fail[:5]}

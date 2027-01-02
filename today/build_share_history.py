# -*- coding: utf-8 -*-
"""回补「近 5 年」核心池 ETF 的每日份额（+ 上证指数日线 + 核心池 ETF 收盘价）。

做图表用：data/share_hist.csv / index_hist.csv / core_close_hist.csv

数据源：
  · 上交所 ETF规模（按日，query.sse.com.cn；同一 Session 复用连接后 ~0.2s/天）
  · 深交所 基金规模（按日期范围批量，SHOWTYPE=xlsx；一次半年）
  · 上证指数 / ETF 日线：新浪 K 线接口

用法：python build_share_history.py           # 近 5 年
      python build_share_history.py --years 5
"""
from __future__ import annotations

import csv
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

SINA_KLINE = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
              "CN_MarketData.getKLineData")
SSE_URL = "https://query.sse.com.cn/commonQuery.do"
SSE_SQL = "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L"
SSE_HEAD = {"Referer": "https://www.sse.com.cn/market/funddata/volumn/etfvolumn/", "User-Agent": UA}
SZSE_XLSX = "http://www.szse.cn/api/report/ShowReport"
SZSE_HEAD = {"Referer": "https://www.szse.cn/www/market/fund/volume/etf/", "User-Agent": UA}


def _sess():
    s = requests.Session()
    s.trust_env = False
    return s


def load_pool():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    rows = list(cfg["core_pool"]) + list(cfg.get("watch_pool", []))
    return {x["code"]: x.get("alias", x["code"]) for x in rows}


def fetch_index(datalen: int = 1400):
    """上证指数日线 → [(date, close)] 升序。"""
    r = _sess().get(SINA_KLINE, params={"symbol": "sh000001", "scale": "240", "ma": "no",
                                        "datalen": str(datalen)}, headers={"User-Agent": UA}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"指数日线 HTTP {r.status_code}")
    arr = r.json() or []
    return [(k["day"], float(k["close"])) for k in arr]


def fetch_kline(code: str, datalen: int = 1400):
    """个股/ETF 日线收盘 → {date: close}。"""
    sym = ("sh" if code.startswith("5") or code.startswith("6") else "sz") + code
    try:
        r = _sess().get(SINA_KLINE, params={"symbol": sym, "scale": "240", "ma": "no",
                                            "datalen": str(datalen)},
                        headers={"User-Agent": UA}, timeout=30)
        return {k["day"]: float(k["close"]) for k in (r.json() or []) if k.get("close")}
    except Exception:  # noqa: BLE001
        return {}


def sse_chunk(days: list[str], pool: dict) -> dict:
    """一天一天抓上交所 ETF 份额，只留 pool 里的代码 → {date: {code: shares_wan}}。"""
    out: dict = {}
    s = _sess()
    for d in days:
        for attempt in range(4):
            try:
                r = s.get(SSE_URL, params={
                    "isPagination": "true", "pageHelp.pageSize": "2000", "pageHelp.pageNo": "1",
                    "pageHelp.beginPage": "1", "pageHelp.cacheSize": "1", "pageHelp.endPage": "1",
                    "sqlId": SSE_SQL, "STAT_DATE": d}, headers=SSE_HEAD, timeout=40)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                arr = ((r.json().get("pageHelp") or {}).get("data")) or []
                one = {}
                for x in arr:
                    c = str(x.get("SEC_CODE", "")).strip()
                    if c in pool:
                        v = x.get("TOT_VOL")
                        try:
                            one[c] = float(str(v).replace(",", ""))
                        except (TypeError, ValueError):
                            pass
                out[d] = one
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.8 * (attempt + 1))
        else:
            out[d] = None
    return out


def fetch_szse_range(a: str, b: str, pool: dict) -> dict:
    """深交所按日期范围（xlsx）→ {date: {code: shares_wan}}。"""
    import pandas as pd                 # noqa: PLC0415
    r = _sess().get(SZSE_XLSX, params={"SHOWTYPE": "xlsx", "CATALOGID": "scsj_fund_jjgm",
                                       "jjlb": "ETF", "txtStart": a, "txtEnd": b},
                    headers=SZSE_HEAD, timeout=120)
    df = pd.read_excel(io.BytesIO(r.content))
    if "日期" not in df.columns:
        return {}
    df = df[df["基金代码"].astype(str).isin(list(pool))]
    out: dict = {}
    for dt, fc, sz in zip(df["日期"].astype(str), df["基金代码"].astype(str),
                          df["基金规模(份)"]):
        try:
            one = out.setdefault(dt[:10], {})
            one[fc.strip().zfill(6)] = float(sz) / 10000.0      # 份 → 万份
        except (TypeError, ValueError):
            continue
    return out


def update_latest() -> dict:
    """增量补新：只把本地新快照里的交易日接在 5 年历史上，不重抓全量。"""
    sd = DATA / "share_hist.csv"
    idf = DATA / "index_hist.csv"
    cdf = DATA / "core_close_hist.csv"
    if not sd.exists() or not idf.exists():
        return {"ok": False, "reason": "还没有 share_hist.csv / index_hist.csv"}

    with sd.open(encoding="utf-8") as fh:
        share_dates = {r["date"] for r in csv.DictReader(fh)}
    if not share_dates:
        return {"ok": False, "reason": "share_hist.csv 为空"}

    old_end = max(share_dates)
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    pool = load_pool()
    core_codes = [x["code"] for x in cfg["core_pool"]]

    candidates: list[tuple[str, dict]] = []
    for path in sorted(DATA.glob("etf_shares_*.csv")):
        stem = path.stem.replace("etf_shares_", "")
        if len(stem) != 8 or not stem.isdigit():
            continue
        day = f"{stem[:4]}-{stem[4:6]}-{stem[6:]}"
        if day <= old_end:
            continue
        try:
            with path.open(encoding="utf-8") as fh:
                snap = {r["code"]: float(r["shares_wan"]) for r in csv.DictReader(fh)
                        if r.get("code") and r.get("shares_wan")}
        except (OSError, ValueError):
            continue
        if any(c not in snap for c in core_codes):
            continue
        candidates.append((day, snap))
    if not candidates:
        return {"ok": True, "updated": [], "end": old_end, "n_days": len(share_dates)}

    # 指数日线（取近 300 个交易日，顺便补上还没有份额的当天指数）
    idx_recent = fetch_index(300)
    idx_map = {d: v for d, v in idx_recent}
    candidates = [(d, snap) for d, snap in candidates if d in idx_map]
    if not candidates:
        return {"ok": True, "updated": [], "end": old_end, "n_days": len(share_dates)}

    with idf.open(encoding="utf-8") as fh:
        idx_rows = list(csv.DictReader(fh))
    idx_dates = {r["date"] for r in idx_rows}
    idx_old_end = max(idx_dates) if idx_dates else ""
    new_idx = [(d, v) for d, v in idx_recent if d > idx_old_end]
    if new_idx:
        with idf.open("a", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            for d, v in new_idx:
                w.writerow([d, v])

    if cdf.exists():
        with cdf.open(encoding="utf-8") as fh:
            close_dates = {r["date"] for r in csv.DictReader(fh)}
        close_old_end = max(close_dates) if close_dates else ""
        new_close_days = [d for d, _ in idx_recent if d > close_old_end]
        if new_close_days:
            with cdf.open("a", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                for item in cfg["core_pool"]:
                    code = item["code"]
                    mp = fetch_kline(code, 300)
                    for d in new_close_days:
                        if d in mp:
                            w.writerow([d, code, mp[d]])

    appended: list[str] = []
    with sd.open("a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        for day, snap in candidates:
            if day in share_dates:
                continue
            appended.append(day)
            for code in pool:
                if code in snap:
                    w.writerow([day, code, round(snap[code], 2)])
            share_dates.add(day)
    if not appended:
        return {"ok": True, "updated": [], "end": old_end, "n_days": len(share_dates)}

    meta_path = DATA / "share_hist_meta.json"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    meta.update({
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "start": min(share_dates),
        "end": max(share_dates),
        "n_days": len(share_dates),
    })
    meta.setdefault("missing_days", [])
    meta["n_missing"] = len(meta.get("missing_days") or [])
    meta.setdefault("sources", {"etf": "上交所 ETF规模 + 深交所基金规模",
                                "index": "新浪日线 sh000001", "close": "新浪日线"})
    backfill = meta.setdefault("backfill", [])
    backfill.append({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "added_dates": appended})
    meta["backfill"] = backfill[-30:]
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "updated": appended, "end": max(share_dates), "n_days": len(share_dates)}


def main():
    import sys
    if "--update" in sys.argv:
        print(json.dumps(update_latest(), ensure_ascii=False))
        return
    years = 5
    if "--years" in sys.argv:
        years = int(sys.argv[sys.argv.index("--years") + 1])
    pool = load_pool()

    print("[1/4] 上证指数日线 ...", flush=True)
    idx = fetch_index(1400)
    last = idx[-1][0]
    y, m, d = (int(x) for x in last.split("-"))
    start = f"{y - years}-{m:02d}-{d:02d}"
    idx = [(k, v) for k, v in idx if k >= start]
    dates = [k for k, _ in idx]
    print(f"      {dates[0]} ~ {dates[-1]}  {len(dates)} 个交易日", flush=True)

    print("[2/4] 上交所 ETF 份额（并发 4 个连接）...", flush=True)
    parts = [dates[i::4] for i in range(4)]
    t0 = time.time()
    sse: dict = {}
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(lambda ch: sse_chunk(ch, pool), parts):
            sse.update({k: v for k, v in res.items() if v is not None})
    missing = [x for x in dates if x not in sse]
    print(f"      完成 {len(sse)}/{len(dates)} 天，缺 {len(missing)} 天，{time.time() - t0:.0f}s",
          flush=True)

    print("[3/4] 深交所 ETF 份额（按季度一批；xlsx 上限 65535 行，半年会被截断）...", flush=True)
    t0 = time.time()
    szse: dict = {}
    from datetime import timedelta
    cur = date.fromisoformat(dates[0]).replace(day=1)
    end_d = date.fromisoformat(dates[-1])
    while cur <= end_d:
        q_end_month = ((cur.month - 1) // 3 + 1) * 3
        nxt = date(cur.year + 1, 1, 1) if q_end_month == 12 else date(cur.year, q_end_month + 1, 1)
        a, b = cur.isoformat(), (nxt - timedelta(days=1)).isoformat()
        try:
            szse.update(fetch_szse_range(a, b, pool))
        except Exception as e:  # noqa: BLE001
            print("      SZSE 段失败", a, b, e, flush=True)
        cur = nxt
    print(f"      深交所 {len(szse)} 天，{time.time() - t0:.0f}s", flush=True)

    # 合并（深交所覆盖的 code 用深交所的）
    merged: dict = {}
    for dt in dates:
        one = dict(sse.get(dt) or {})
        one.update(szse.get(dt) or {})
        merged[dt] = one

    print("[4/4] 核心池 ETF 收盘价 ...", flush=True)
    core = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["core_pool"]
    closes: dict = {}
    for item in core:
        closes[item["code"]] = fetch_kline(item["code"], 1400)

    DATA.mkdir(exist_ok=True)
    # 写 share_hist.csv（tmp + replace 原子写：常驻服务器可能正在读）
    def _atomic_csv(name, header, rows):
        path = DATA / name
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            for row in rows:
                w.writerow(row)
        tmp.replace(path)

    _atomic_csv("share_hist.csv", ["date", "code", "shares_wan"],
                ([dt, c, round(v, 2)] for dt in dates for c, v in merged[dt].items()))
    _atomic_csv("index_hist.csv", ["date", "close"], idx)
    _atomic_csv("core_close_hist.csv", ["date", "code", "close"],
                ([dt, c, mp[dt]] for c, mp in closes.items() for dt in dates if dt in mp))

    meta = {"generated_at": time.strftime("%Y-%m-%d %H:%M"),
            "start": dates[0], "end": dates[-1], "n_days": len(dates),
            "missing_days": missing[:20], "n_missing": len(missing),
            "sources": {"etf": "上交所 ETF规模 + 深交所基金规模",
                        "index": "新浪日线 sh000001", "close": "新浪日线"},
            "backfill": []}
    (DATA / "share_hist_meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print("done:", json.dumps(meta, ensure_ascii=False))
    # 抽查最后一个交易日核心池合计
    last = dates[-1]
    tot = sum(merged.get(last, {}).values())
    print(f"check {last} 核心池合计(亿份):", round(tot / 1e4, 1))


if __name__ == "__main__":
    main()

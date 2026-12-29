# -*- coding: utf-8 -*-
"""国家队 ETF 资金追踪（ETF 份额法）—— 网页用的数据层。

原理：ETF 的「份额」只有在一级市场申购/赎回时才变（二级市场买卖不改变份额）。
国家队（汇金等）增持 ETF 走一级市场申购，所以：

    当日份额 − 前一日份额 = 当日净申购份额
    净申购份额 × 当日收盘价 ≈ 当日净买入金额

每日收盘清算后，交易所公布全市场 ETF 份额（免费、免 Key）：
    上交所 query.sse.com.cn  「ETF规模」 字段 TOT_VOL（万份）
    深交所 www.szse.cn      「基金规模」 字段 current_size（万份）
        ⚠ 深交所必须走 http://（https 连续翻页会被断连）
收盘价：新浪行情 hq.sinajs.cn / K 线接口

数据缓存：data/etf_shares_YYYYMMDD.csv（每天一份，全市场份额快照）
"""
from __future__ import annotations

import csv
import json
import time
from datetime import date, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CONFIG = ROOT / "config.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def _get(url: str, params: dict | None = None, headers: dict | None = None,
         timeout: int = 30, retries: int = 3) -> requests.Response:
    hdr = {"User-Agent": UA}
    if headers:
        hdr.update(headers)
    last: Exception | None = None
    for attempt in range(retries):
        try:
            s = requests.Session()
            s.trust_env = False          # 国内接口直连，别走系统代理
            r = s.get(url, params=params, headers=hdr, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"请求失败 {url} -> {last}")


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# 上交所 ETF 份额
# --------------------------------------------------------------------------- #
SSE_URL = "https://query.sse.com.cn/commonQuery.do"
SSE_SQL = "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L"
SSE_HEAD = {"Referer": "https://www.sse.com.cn/market/funddata/volumn/etfvolumn/"}


def fetch_sse(day: str) -> list[dict]:
    params = {
        "isPagination": "true", "pageHelp.pageSize": "2000", "pageHelp.pageNo": "1",
        "pageHelp.beginPage": "1", "pageHelp.cacheSize": "1", "pageHelp.endPage": "1",
        "sqlId": SSE_SQL, "STAT_DATE": day,
    }
    r = _get(SSE_URL, params, SSE_HEAD)
    rows = ((r.json().get("pageHelp") or {}).get("data")) or []
    out = []
    for x in rows:
        vol = _num(x.get("TOT_VOL"))
        if vol is None:
            continue
        out.append({
            "date": str(x.get("STAT_DATE") or day), "market": "SH",
            "code": str(x.get("SEC_CODE", "")).strip(),
            "name": str(x.get("SEC_NAME", "")).strip(),
            "category": str(x.get("ETF_TYPE", "")).strip(),
            "shares_wan": vol,
        })
    return out


# --------------------------------------------------------------------------- #
# 深交所 ETF 份额
#   ⚠ 逐页 JSON（20 条 × 40 页）要 ~90 秒，还容易被限流；
#     SHOWTYPE=xlsx 一次拿整表（0.2 秒，786 行，单位「份」→ /10000 = 万份）
# --------------------------------------------------------------------------- #
SZSE_XLSX = "http://www.szse.cn/api/report/ShowReport"
SZSE_URL = "http://www.szse.cn/api/report/ShowReport/data"
SZSE_HEAD = {"Referer": "https://www.szse.cn/www/market/fund/volume/etf/"}


def _fetch_szse_xlsx(day: str) -> list[dict]:
    import io
    import pandas as pd
    r = _get(SZSE_XLSX, {"SHOWTYPE": "xlsx", "CATALOGID": "scsj_fund_jjgm", "jjlb": "ETF",
                         "txtStart": day, "txtEnd": day}, SZSE_HEAD, timeout=60)
    df = pd.read_excel(io.BytesIO(r.content))
    out = []
    for _, row in df.iterrows():
        code = str(row.iloc[1]).strip()
        if code.endswith(".0"):
            code = code[:-2]
        code = code.zfill(6)
        size = _num(row.iloc[3])
        if not size:
            continue
        out.append({"date": str(row.iloc[0]).strip()[:10] or day, "market": "SZ",
                    "code": code, "name": str(row.iloc[2]).strip(),
                    "category": "ETF", "shares_wan": size / 10000.0})
    return out


def _fetch_szse_json(day: str) -> list[dict]:
    """逐页 JSON（备用）：20 条/页。"""
    rows: list[dict] = []
    page, pages = 1, 1
    while page <= pages:
        r = _get(SZSE_URL, {"SHOWTYPE": "JSON", "CATALOGID": "scsj_fund_jjgm", "jjlb": "ETF",
                            "txtStart": day, "txtEnd": day, "PAGENO": str(page)}, SZSE_HEAD)
        payload = r.json()
        j = payload[0] if payload else {}
        pages = int((j.get("metadata") or {}).get("pagecount") or 0)
        rows.extend(j.get("data") or [])
        page += 1
    out = []
    for x in rows:
        vol = _num(x.get("current_size"))
        if vol is None:
            continue
        out.append({"date": str(x.get("size_date") or day).strip(), "market": "SZ",
                    "code": str(x.get("fund_code", "")).strip(),
                    "name": str(x.get("security_short_name", "")).strip(),
                    "category": "ETF", "shares_wan": vol})
    return out


def fetch_szse(day: str) -> list[dict]:
    try:
        out = _fetch_szse_xlsx(day)
        if out:
            return out
    except Exception:  # noqa: BLE001
        pass
    try:
        return _fetch_szse_json(day)
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------- #
# 本地缓存：每天一份 CSV
# --------------------------------------------------------------------------- #
def day_csv(day: str) -> Path:
    return DATA / f"etf_shares_{day.replace('-', '')}.csv"


def load_day(day: str, refresh: bool = False) -> dict[str, dict]:
    """读一天的 ETF 份额（本地有就缓存，没有就抓）。返回 {code: row}。"""
    path = day_csv(day)
    if path.exists() and not refresh:
        with path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if rows:
            return {r["code"]: {"date": r["date"], "market": r["market"], "code": r["code"],
                                "name": r["name"], "category": r.get("category", ""),
                                "shares_wan": float(r["shares_wan"])} for r in rows}

    rows = fetch_sse(day) + fetch_szse(day)
    if not rows:
        return {}
    DATA.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "market", "code", "name", "category", "shares_wan"])
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x["market"], x["code"])):
            w.writerow(r)
    tmp.replace(path)
    return {r["code"]: r for r in rows}


_AVAIL: dict[str, tuple[bool, float]] = {}
_AVAIL_NEG_TTL = 180.0          # 「今天还没公布」只记 3 分钟，之后重试


def has_day(day: str) -> bool:
    """这天有没有 ETF 份额数据（= 是不是交易日）。"""
    now = time.time()
    if day_csv(day).exists():
        _AVAIL[day] = (True, now)
        return True
    hit = _AVAIL.get(day)
    if hit and (hit[0] or now - hit[1] < _AVAIL_NEG_TTL):
        return hit[0]
    try:
        ok = len(load_day(day)) > 0          # 顺手把这一天的快照存下来，不白抓
    except Exception:  # noqa: BLE001
        ok = False
    _AVAIL[day] = (ok, now)
    return ok


def recent_days(end: str, n: int) -> list[str]:
    """[end 往前 n 个交易日]，升序。"""
    days: list[str] = []
    d = date.fromisoformat(end)
    guard = 0
    while len(days) < n and guard < 60:
        guard += 1
        if d.weekday() < 5:
            ds = d.isoformat()
            if has_day(ds):
                days.append(ds)
        d -= timedelta(days=1)
    return list(reversed(days))


# --------------------------------------------------------------------------- #
# 行情：新浪
# --------------------------------------------------------------------------- #
SINA_HQ = "https://hq.sinajs.cn/list="
SINA_KLINE = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
SINA_HEAD = {"Referer": "https://finance.sina.com.cn"}


def _sc(market: str, code: str) -> str:
    return ("sh" if market == "SH" else "sz") + code


def fetch_quotes(market: dict[str, str], codes: list[str]) -> dict[str, dict]:
    """新浪批量行情（60 只/次）：{code: {name, price, prev_close, pct}}。"""
    out: dict[str, dict] = {}
    for i in range(0, len(codes), 60):
        chunk = codes[i:i + 60]
        url = SINA_HQ + ",".join(_sc(market.get(c, "SH"), c) for c in chunk)
        try:
            r = _get(url, None, SINA_HEAD, timeout=20)
            r.encoding = "gbk"
            text = r.text
        except Exception:  # noqa: BLE001
            continue
        for line in text.splitlines():
            if '="' not in line:
                continue
            left, _, rest = line.partition('="')
            body = rest.rstrip('";')
            f = body.split(",")
            if len(f) < 10:
                continue
            code = left.strip().split("_")[-1][2:]
            price = _num(f[3])
            prev_close = _num(f[2])
            pct = None
            if price and prev_close:
                pct = round((price / prev_close - 1) * 100, 2)
            out[code] = {"name": f[0], "price": price, "prev_close": prev_close, "pct": pct}
    return out


def fetch_kline_map(market: str, code: str, datalen: int = 40) -> dict[str, float]:
    """新浪日 K 收盘价 {date: close}（历史日的价格用）。"""
    try:
        r = _get(SINA_KLINE, {"symbol": _sc(market, code), "scale": "240", "ma": "no",
                              "datalen": str(datalen)}, None, timeout=20)
        arr = r.json() or []
        return {k["day"]: float(k["close"]) for k in arr if k.get("close")}
    except Exception:  # noqa: BLE001
        return {}


# --------------------------------------------------------------------------- #
# 汇总
# --------------------------------------------------------------------------- #
def _pct(a: float, b: float) -> float | None:
    return None if not b else (a - b) / b * 100.0


def _money(delta_wan: float, price: float | None) -> float | None:
    return None if price is None else delta_wan * price / 10000.0      # 亿元


def load_config() -> dict:
    with CONFIG.open(encoding="utf-8") as f:
        return json.load(f)


def _pool_rows(pool: list[dict], cur: dict, prev: dict, quotes: dict) -> list[dict]:
    rows = []
    for item in pool:
        code = item["code"]
        a, b = cur.get(code), prev.get(code)
        if not a or not b:
            continue
        q = quotes.get(code) or {}
        d_wan = a["shares_wan"] - b["shares_wan"]
        rows.append({
            "code": code, "name": item.get("alias") or a["name"],
            "market": a["market"], "shares_yi": round(a["shares_wan"] / 1e4, 2),
            "delta_yi": round(d_wan / 1e4, 2),
            "delta_pct": None if _pct(a["shares_wan"], b["shares_wan"]) is None
                          else round(_pct(a["shares_wan"], b["shares_wan"]), 2),
            "price": q.get("price"), "pct_chg": q.get("pct"),
            "money_yi": None if _money(d_wan, q.get("price")) is None
                         else round(_money(d_wan, q.get("price")), 1),
        })
    return rows


def _totals(rows: list[dict]) -> dict:
    sh = sum(r["shares_yi"] for r in rows)
    dl = sum(r["delta_yi"] for r in rows)
    mo = sum(r["money_yi"] for r in rows if r["money_yi"] is not None)
    return {"shares_yi": round(sh, 1), "delta_yi": round(dl, 1),
            "delta_pct": None if not sh - dl else round(dl / (sh - dl) * 100, 2),
            "money_yi": round(mo, 1)}


def _movers(cur: dict, prev: dict, cfg: dict) -> list[dict]:
    sc = cfg.get("scan", {})
    min_shares = sc.get("min_shares_yi", 20) * 10000
    min_pct = sc.get("min_delta_pct", 1.0)
    excl = sc.get("exclude_name_keywords", [])
    out = []
    for code, a in cur.items():
        b = prev.get(code)
        if not b:
            continue
        if a["shares_wan"] < min_shares:
            continue
        if any(k in a["name"] for k in excl):
            continue
        dp = _pct(a["shares_wan"], b["shares_wan"])
        if dp is None or dp < min_pct:
            continue
        out.append({"code": code, "name": a["name"], "market": a["market"],
                    "shares_yi": round(a["shares_wan"] / 1e4, 1),
                    "delta_yi": round((a["shares_wan"] - b["shares_wan"]) / 1e4, 1),
                    "delta_pct": round(dp, 1)})
    out.sort(key=lambda x: -x["delta_pct"])
    return out


# --------------------------------------------------------------------------- #
# 主入口：给网页 / CLI 用的 national 面板
# --------------------------------------------------------------------------- #
def build_panel(asof: str, n_days: int = 10) -> dict:
    """asof = 行情日期（交易日）。返回 {"date","rows","totals","movers","history",...}"""
    cfg = load_config()
    days = recent_days(asof, n_days)
    if len(days) < 2:
        return {"ok": False, "reason": "ETF 份额数据不够（至少需要两天）"}
    last, prev = days[-1], days[-2]
    cur = load_day(last)
    prv = load_day(prev)
    if not cur or not prv:
        return {"ok": False, "reason": "ETF 份额数据读取失败"}

    core_codes = [x["code"] for x in cfg["core_pool"]]
    watch_codes = [x["code"] for x in cfg.get("watch_pool", [])]
    market = {c: r["market"] for c, r in cur.items()}
    quotes = fetch_quotes(market, core_codes + watch_codes)

    core = _pool_rows(cfg["core_pool"], cur, prv, quotes)
    watch = _pool_rows(cfg.get("watch_pool", []), cur, prv, quotes)

    # 全市场异动榜（先按份额筛，再补价格）
    mv = _movers(cur, prv, cfg)
    top_n = cfg.get("scan", {}).get("top_n", 15)
    mv = mv[:top_n]
    if mv:
        q2 = fetch_quotes(market, [m["code"] for m in mv])
        for m in mv:
            q = q2.get(m["code"]) or {}
            m["price"] = q.get("price")
            m["money_yi"] = (None if _money(m["delta_yi"] * 10000, q.get("price")) is None
                             else round(_money(m["delta_yi"] * 10000, q.get("price")), 1))

    # 历史：核心池每天净申购（份额用快照，金额用当天 K 线收盘价）
    kline = {c: fetch_kline_map(market.get(c, "SH"), c, 60) for c in core_codes}
    hist = []
    for i in range(1, len(days)):
        d0, d1 = days[i - 1], days[i]
        a, b = load_day(d1), load_day(d0)
        if not a or not b:
            continue
        dl = 0.0
        mo = 0.0
        for c in core_codes:
            if c in a and c in b:
                dw = a[c]["shares_wan"] - b[c]["shares_wan"]
                dl += dw / 1e4
                px = kline.get(c, {}).get(d1)
                if px:
                    mo += dw * px / 1e4      # 万份 × 元 → 万元，/10000 → 亿元
        hist.append({"date": d1, "delta_yi": round(dl, 1), "money_yi": round(mo, 1)})

    totals = _totals(core)
    hist_sum = round(sum(h["money_yi"] for h in hist), 1)
    return {
        "ok": True, "date": last, "prev_date": prev, "days": days,
        "core": core, "watch": watch, "movers": mv,
        "totals": totals,
        "history": hist,
        "history_sum_money_yi": hist_sum,
        "n_history_days": len(hist),
        "note": "份额变化 = 一级市场净申购；金额 ≈ 份额变动 × 当日收盘价（近似）。"
                "份额增加也可能是套利/机构/险资，未必是「国家队」，要看金额、是否宽基、是否持续。"
                "交易所收盘清算后公布（约 17:00 后），当天盘中看不到。",
    }


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asof = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    t = time.time()
    panel = build_panel(asof, n_days=int(sys.argv[2]) if len(sys.argv) > 2 else 8)
    print(json.dumps(panel, ensure_ascii=False)[:2000])
    print("elapsed", round(time.time() - t, 1))

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国家队 ETF 资金追踪 —— 用交易所每日公布的 ETF 份额，反推「国家队」当天净申购了多少。

原理
----
ETF 的「份额」只有在一级市场申购/赎回时才会变化（在二级市场买卖，份额不变）。
国家队（中央汇金、证金等）增持 ETF 走的就是一级市场申购，所以：

    当日份额 − 前一日份额  = 当日净申购份额
    净申购份额 × 当日收盘价 ≈ 当日净买入金额

交易所每天收盘清算后公布全市场 ETF 份额（免费、无需 API Key）：
    上交所：https://www.sse.com.cn/market/funddata/volumn/etfvolumn/   「ETF规模」
    深交所：https://www.szse.cn/www/market/fund/volume/etf/           「ETF规模」
    收盘价：新浪财经行情接口

用法
----
    python tracker.py                     # 抓最近一个已公布数据的交易日，出报告
    python tracker.py --date 2026-12-25   # 指定交易日
    python tracker.py --days 5            # 回补最近 5 个交易日（含前一日）
    python tracker.py --no-scan           # 只看观察池，不做全市场扫描

产出
----
    data/etf_shares_YYYYMMDD.csv   当日全市场 ETF 份额（原始）
    data/shares_history.csv        份额历史（累积，长表）
    data/summary_history.csv       观察池每日汇总（累积）
    reports/YYYY-MM-DD.md          当日追踪报告
    reports/core_pool_YYYY-MM-DD.csv 核心池明细
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from _util import num as _num

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
REPORT_DIR = ROOT / "reports"
CONFIG_PATH = ROOT / "config.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 直连优先（国内接口），失败再走系统代理
_S_DIRECT = requests.Session()
_S_DIRECT.trust_env = False
_S_PROXY = requests.Session()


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
        for sess in (_S_DIRECT, _S_PROXY):
            try:
                r = sess.get(url, params=params, headers=hdr, timeout=timeout)
                if r.status_code == 200:
                    r.encoding = "utf-8"
                    return r
                last = RuntimeError(f"HTTP {r.status_code}")
            except Exception as exc:  # noqa: BLE001
                last = exc
        time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"请求失败 {url} {params} -> {last}")


# _num 来自 _util：NaN / ±inf 一律 None


# --------------------------------------------------------------------------- #
# 1) 上交所：ETF 规模（份额，单位：万份）
# --------------------------------------------------------------------------- #
SSE_URL = "https://query.sse.com.cn/commonQuery.do"
SSE_SQL = "COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L"
SSE_HEAD = {
    "Referer": "https://www.sse.com.cn/market/funddata/volumn/etfvolumn/",
    "User-Agent": UA,
}


def fetch_sse(day: str) -> list[dict]:
    """上交所全部 ETF 当日份额。"""
    params = {
        "isPagination": "true",
        "pageHelp.pageSize": "2000",
        "pageHelp.pageNo": "1",
        "pageHelp.beginPage": "1",
        "pageHelp.cacheSize": "1",
        "pageHelp.endPage": "1",
        "sqlId": SSE_SQL,
        "STAT_DATE": day,
    }
    r = _get(SSE_URL, params, SSE_HEAD)
    rows = ((r.json().get("pageHelp") or {}).get("data")) or []
    out: list[dict] = []
    for x in rows:
        vol = _num(x.get("TOT_VOL"))
        if vol is None:
            continue
        out.append({
            "date": str(x.get("STAT_DATE", day)),
            "market": "SH",
            "code": str(x.get("SEC_CODE", "")).strip(),
            "name": str(x.get("SEC_NAME", "")).strip(),
            "category": str(x.get("ETF_TYPE", "")).strip(),   # 单市/跨市/跨境/其他
            "shares_wan": vol,
        })
    return out


# --------------------------------------------------------------------------- #
# 2) 深交所：基金规模（ETF 份额，单位：万份）
# --------------------------------------------------------------------------- #
SZSE_URL = "https://www.szse.cn/api/report/ShowReport/data"
SZSE_HEAD = {
    "Referer": "https://www.szse.cn/www/market/fund/volume/etf/",
    "User-Agent": UA,
}

_szse_lock = threading.Lock()
_szse_last = [0.0]
SZSE_MIN_INTERVAL = 0.2      # 深交所接口有频率限制，被掐过一次，这里主动限速


def _szse_throttle() -> None:
    with _szse_lock:
        wait = SZSE_MIN_INTERVAL - (time.time() - _szse_last[0])
        if wait > 0:
            time.sleep(wait)
        _szse_last[0] = time.time()


def _szse_page(day: str, page: int) -> dict:
    params = {
        "SHOWTYPE": "JSON",
        "CATALOGID": "scsj_fund_jjgm",   # 基金规模
        "jjlb": "ETF",
        "txtStart": day,
        "txtEnd": day,
        "PAGENO": str(page),
    }
    _szse_throttle()
    r = _get(SZSE_URL, params, SZSE_HEAD, retries=4)
    payload = r.json()
    return payload[0] if payload else {}


def _szse_page_safe(day: str, page: int) -> dict | None:
    try:
        return _szse_page(day, page)
    except Exception:  # noqa: BLE001
        return None


def fetch_szse(day: str, workers: int = 4) -> list[dict]:
    first = _szse_page(day, 1)
    meta = first.get("metadata") or {}
    total = int(meta.get("recordcount") or 0)
    pages = int(meta.get("pagecount") or 0)
    if total == 0 or pages == 0:
        return []
    rows: list[dict] = list(first.get("data") or [])
    failed: list[int] = []
    if pages > 1:
        todo = list(range(2, pages + 1))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for p, payload in zip(todo, ex.map(lambda p: _szse_page_safe(day, p), todo)):
                if payload is None:
                    failed.append(p)
                else:
                    rows.extend(payload.get("data") or [])
        for p in failed:                     # 失败页隔一会儿串行重试
            for attempt in range(3):
                time.sleep(2.0 + attempt * 2)
                payload = _szse_page_safe(day, p)
                if payload is not None:
                    rows.extend(payload.get("data") or [])
                    break
    out: list[dict] = []
    for x in rows:
        vol = _num(x.get("current_size"))
        if vol is None:
            continue
        out.append({
            "date": str(x.get("size_date", day)),
            "market": "SZ",
            "code": str(x.get("fund_code", "")).strip(),
            "name": str(x.get("security_short_name", "")).strip(),
            "category": "ETF",
            "shares_wan": vol,
        })
    return out


# --------------------------------------------------------------------------- #
# 3) 行情（新浪财经）：收盘价、涨跌幅
#    东财 push2 有时会掐接口，新浪/腾讯更稳，这里统一用新浪
# --------------------------------------------------------------------------- #
SINA_HQ = "https://hq.sinajs.cn/list="
SINA_KLINE = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
SINA_HEAD = {"Referer": "https://finance.sina.com.cn", "User-Agent": UA}


def _sinacode(market: str, code: str) -> str:
    return ("sh" if market == "SH" else "sz") + code


def fetch_quotes_batch(codes: list[str], market: dict[str, str]) -> dict[str, dict]:
    """批量取最新价（收盘后调用 = 当日收盘价）。新浪支持一次几十只。"""
    out: dict[str, dict] = {}
    for i in range(0, len(codes), 60):
        chunk = codes[i:i + 60]
        url = SINA_HQ + ",".join(_sinacode(market.get(c, "SH"), c) for c in chunk)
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
            if not body:
                continue
            f = body.split(",")
            if len(f) < 4:
                continue
            code = left.strip().split("_")[-1][2:]     # var hq_str_sh510300 -> 510300
            price = _num(f[3])
            prev_close = _num(f[2])
            pct = None
            if price and prev_close:
                pct = (price - prev_close) / prev_close * 100.0
            out[code] = {"em_name": f[0], "price": price, "pct": pct}
    return out


def fetch_close(code: str, market: str, day: str) -> float | None:
    """某只 ETF 在指定交易日的收盘价（历史回补用）。"""
    params = {
        "symbol": _sinacode(market, code),
        "scale": "240",
        "ma": "no",
        "datalen": "30",
    }
    try:
        r = _get(SINA_KLINE, params, {"User-Agent": UA}, timeout=20)
        for k in r.json() or []:
            if k.get("day") == day:
                return _num(k.get("close"))
    except Exception:  # noqa: BLE001
        return None
    return None


# --------------------------------------------------------------------------- #
# 交易日 / 本地缓存
# --------------------------------------------------------------------------- #
_HAS_DAY: dict[str, tuple[bool, float]] = {}
_HAS_DAY_NEG_TTL = 180.0        # 「这天还没数据」只记 3 分钟：晚间公布后要能重查


def has_day(day: str) -> bool:
    now = time.time()
    hit = _HAS_DAY.get(day)
    if hit and (hit[0] or now - hit[1] < _HAS_DAY_NEG_TTL):
        # 缓存文件是唯一真实来源：文件出现后即使之前记过 False 也要重查
        if hit[0] or not day_csv(day).exists():
            return hit[0]
    if day_csv(day).exists():
        try:
            ok = bool(load_day(day))          # 只有完整缓存才会返回非空
        except Exception:  # noqa: BLE001
            ok = False
        _HAS_DAY[day] = (ok, now)
        return ok
    try:
        ok = len(fetch_sse(day)) > 0
    except Exception:  # noqa: BLE001
        ok = False
    _HAS_DAY[day] = (ok, now)
    return ok


def latest_trade_day(target: date | None = None, lookback: int = 15) -> str:
    d = target or date.today()
    for i in range(lookback):
        cand = d - timedelta(days=i)
        if cand.weekday() >= 5:
            continue
        ds = cand.isoformat()
        if has_day(ds):
            return ds
    raise RuntimeError("找不到可用交易日（交易所接口没数据？）")


def recent_trade_days(end_day: str, n: int) -> list[str]:
    """返回 [end_day 往前 n 个交易日]，升序。guard 防接口持续失败时无限回退。"""
    days = [end_day]
    d = date.fromisoformat(end_day)
    guard = 0
    while len(days) < n and guard < max(60, n * 10):
        guard += 1
        d -= timedelta(days=1)
        if d.weekday() >= 5:
            continue
        ds = d.isoformat()
        if has_day(ds):
            days.append(ds)
    if len(days) < n:
        raise RuntimeError(f"只找到 {len(days)}/{n} 个可用交易日（交易所接口没数据？）")
    return list(reversed(days))


def day_csv(day: str) -> Path:
    return DATA_DIR / f"etf_shares_{day.replace('-', '')}.csv"


def load_day(day: str, refresh: bool = False) -> dict[str, dict]:
    """读一天的 ETF 份额（本地有完整缓存就返回；否则抓两个交易所）。

    与 etf_flow.load_day 同范式：只有 SSE 与 SZSE 都非空才写缓存（tmp+replace
    原子写）；半快照不落盘，返回 {}，避免把「半个市场」当完整日永久缓存。
    """
    path = day_csv(day)
    if path.exists() and not refresh:
        with path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        mk = {str(r.get("market") or "").upper() for r in rows}
        if rows and "SH" in mk and "SZ" in mk:
            out = {}
            for r in rows:
                out[r["code"]] = {
                    "date": r["date"], "market": r["market"], "code": r["code"],
                    "name": r["name"], "category": r.get("category", ""),
                    "shares_wan": float(r["shares_wan"]),
                }
            return out
        # 旧版本可能落过半快照：不完整就当没有，重抓补全

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(fetch_sse, day)
        f2 = ex.submit(fetch_szse, day)
        sse, szse = f1.result(), f2.result()
    if not sse or not szse:
        return {}
    rows = sse + szse

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "market", "code", "name", "category", "shares_wan"])
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x["market"], x["code"])):
            w.writerow(r)
    tmp.replace(path)
    return {r["code"]: r for r in rows}


def append_history(day: str, shares: dict[str, dict]) -> None:
    """把某天的全市场份额追加进 shares_history.csv（同一天重复跑会去重）。"""
    path = DATA_DIR / "shares_history.csv"
    fieldnames = ["date", "market", "code", "name", "category", "shares_wan"]
    old: dict[tuple, dict] = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["date"] != day:
                    old[(r["date"], r["code"])] = r
    for code, r in shares.items():
        old[(day, code)] = {
            "date": day, "market": r["market"], "code": code, "name": r["name"],
            "category": r.get("category", ""), "shares_wan": r["shares_wan"],
        }
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for k in sorted(old, key=lambda x: (x[0], x[1])):
            w.writerow(old[k])
    tmp.replace(path)


# --------------------------------------------------------------------------- #
# 计算 + 报告
# --------------------------------------------------------------------------- #
def pct(a: float, b: float) -> float | None:
    if not b:
        return None
    return (a - b) / b * 100.0


def best_name(a: str | None, b: str | None) -> str:
    """交易所简称 vs 新浪简称，取信息量更大的那个（上交所简称经常被截断）。"""
    a, b = (a or "").strip(), (b or "").strip()
    return a if len(a) >= len(b) else b


def yi(wan: float) -> float:
    """万份 -> 亿份 / 万元 -> 亿元"""
    return wan / 10000.0


def _money(wan: float, price: float | None) -> float | None:
    if price is None:
        return None
    return wan * price / 10000.0     # 亿元


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def pool_rows(pool: list[dict], shares: dict[str, dict], prev: dict[str, dict],
              base: dict[str, dict], quotes: dict[str, dict]) -> list[dict]:
    out = []
    for item in pool:
        code = item["code"]
        cur = shares.get(code)
        pv = prev.get(code)
        bs = base.get(code)
        if not cur or not pv:
            out.append({"code": code, "alias": item.get("alias", ""), "missing": True})
            continue
        q = quotes.get(code, {})
        price = q.get("price")
        d_wan = cur["shares_wan"] - pv["shares_wan"]
        out.append({
            "code": code,
            "alias": item.get("alias") or best_name(cur["name"], q.get("em_name")),
            "name": cur["name"],
            "market": cur["market"],
            "shares_yi": yi(cur["shares_wan"]),
            "delta_yi": yi(d_wan),
            "delta_pct": pct(cur["shares_wan"], pv["shares_wan"]),
            "price": price,
            "pct_chg": q.get("pct"),
            "money_yi": _money(d_wan, price),
            "span_yi": (yi(cur["shares_wan"] - bs["shares_wan"])
                        if bs else None),
            "span_money_yi": (_money(cur["shares_wan"] - bs["shares_wan"], price)
                              if bs else None),
        })
    return out


def fmt(v, nd=2, dash="—"):
    if v is None:
        return dash
    return f"{v:,.{nd}f}"


def signed(v, nd=2, dash="—"):
    if v is None:
        return dash
    return f"{v:+,.{nd}f}"


def build_report(day: str, dates: list[str], shares: dict[str, dict], prev: dict[str, dict],
                 base: dict[str, dict], quotes: dict[str, dict], cfg: dict,
                 scan: bool = True) -> tuple[str, list[dict]]:

    core = pool_rows(cfg["core_pool"], shares, prev, base, quotes)
    watch = pool_rows(cfg.get("watch_pool", []), shares, prev, base, quotes)

    core_ok = [r for r in core if not r.get("missing")]
    total_shares = sum(r["shares_yi"] for r in core_ok)
    total_delta = sum(r["delta_yi"] for r in core_ok)
    total_money = sum(r["money_yi"] for r in core_ok if r["money_yi"] is not None)
    total_span = sum(r["span_money_yi"] for r in core_ok if r["span_money_yi"] is not None)

    lines: list[str] = []
    a = lines.append
    wd = "一二三四五六日"[date.fromisoformat(day).weekday()]
    a(f"# 国家队 ETF 资金追踪 · {day}（周{wd}）")
    a("")
    a(f"> 数据：上交所「ETF规模」+ 深交所「ETF规模」每日份额（收盘清算后公布）× 新浪财经收盘价")
    a(f"> 生成：{datetime.now():%Y-%m-%d %H:%M}　|　区间基准：{dates[0]}")
    a("")

    # 0. 一句话
    if core_ok:
        up = sum(1 for r in core_ok if r["delta_yi"] > 0)
        a("## 0. 一句话")
        a("")
        a(f"汇金核心池 {len(core_ok)} 只宽基 ETF 合计份额 **{total_shares:,.1f} 亿份**，"
          f"较前一交易日 **{signed(total_delta)} 亿份（{signed(pct(total_shares, total_shares - total_delta))}%）**，"
          f"估算净申购 **{signed(total_money, 1)} 亿元**；{up} 只份额增加、{len(core_ok) - up} 只减少。")
        a("")

    # 1. 核心池
    a("## 1. 汇金核心池（默认名单，可在 config.json 里改）")
    a("")
    a("| 代码 | 名称 | 份额(亿份) | 日变动(亿份) | 日变动% | 收盘价 | 当日估算净申购(亿元) | "
      f"{dates[0]}→{day} 累计(亿元) |")
    a("|---|---|---:|---:|---:|---:|---:|---:|")
    for r in core:
        if r.get("missing"):
            a(f"| {r['code']} | {r.get('alias','')} | — | — | — | — | — | — |")
            continue
        a(f"| {r['code']} | {r['alias']} | {fmt(r['shares_yi'])} | {signed(r['delta_yi'])} | "
          f"{signed(r['delta_pct'])}% | {fmt(r['price'], 3)} | {signed(r['money_yi'], 1)} | "
          f"{signed(r['span_money_yi'], 1)} |")
    if core_ok:
        a(f"| **合计** |  | **{total_shares:,.1f}** | **{signed(total_delta)}** | "
          f"**{signed(pct(total_shares, total_shares - total_delta))}%** |  | "
          f"**{signed(total_money, 1)}** | **{signed(total_span, 1)}** |")
    a("")

    # 2. 观察池
    if watch:
        a("## 2. 观察池（汇金曾持有 / 同赛道宽基）")
        a("")
        a("| 代码 | 名称 | 份额(亿份) | 日变动(亿份) | 日变动% | 收盘价 | 当日估算净申购(亿元) |")
        a("|---|---|---:|---:|---:|---:|---:|")
        for r in watch:
            if r.get("missing"):
                a(f"| {r['code']} | {r.get('alias','')} | — | — | — | — | — |")
                continue
            a(f"| {r['code']} | {r['alias']} | {fmt(r['shares_yi'])} | {signed(r['delta_yi'])} | "
              f"{signed(r['delta_pct'])}% | {fmt(r['price'], 3)} | {signed(r['money_yi'], 1)} |")
        a("")

    # 3. 全市场异动
    if scan:
        sc = cfg.get("scan", {})
        min_shares = sc.get("min_shares_yi", 20) * 10000
        min_pct = sc.get("min_delta_pct", 1.0)
        top_n = sc.get("top_n", 15)
        excl = sc.get("exclude_name_keywords", [])
        rows = []
        for code, cur in shares.items():
            pv = prev.get(code)
            if not pv:
                continue
            if cur["shares_wan"] < min_shares:
                continue
            nm = cur["name"]
            if any(k in nm for k in excl):
                continue
            dp = pct(cur["shares_wan"], pv["shares_wan"])
            if dp is None or dp < min_pct:
                continue
            price = (quotes.get(code) or {}).get("price")
            rows.append({
                "code": code, "name": best_name(nm, (quotes.get(code) or {}).get("em_name")),
                "shares_yi": yi(cur["shares_wan"]),
                "delta_yi": yi(cur["shares_wan"] - pv["shares_wan"]),
                "delta_pct": dp, "price": price,
                "money_yi": _money(cur["shares_wan"] - pv["shares_wan"], price),
            })
        rows.sort(key=lambda x: x["delta_pct"], reverse=True)
        a("## 3. 全市场异动榜（份额单日增幅 ≥ "
          f"{min_pct}%，且份额 ≥ {sc.get('min_shares_yi', 20)} 亿份）")
        a("")
        if not rows:
            a("无。")
            a("")
        else:
            a("| 代码 | 名称 | 份额(亿份) | 日变动(亿份) | 增幅% | 收盘价 | 估算净申购(亿元) |")
            a("|---|---|---:|---:|---:|---:|---:|")
            for r in rows[:top_n]:
                a(f"| {r['code']} | {r['name']} | {fmt(r['shares_yi'])} | {signed(r['delta_yi'])} | "
                  f"{signed(r['delta_pct'])}% | {fmt(r['price'], 3)} | {signed(r['money_yi'], 1)} |")
            a("")
            a(f"（共 {len(rows)} 只达标，这里列增幅前 {min(top_n, len(rows))}；"
              "完整数据见 data/etf_shares_*.csv）")
            a("")

    # 4. 口径
    a("## 4. 口径与注意事项")
    a("")
    a("- **份额变化 = 一级市场净申购**。买卖 ETF 的二级市场交易不会改变份额，所以「份额突然大增」= 有人在申购。"
      "国家队（汇金等）增持 ETF 走的就是申购。")
    a("- **只是「疑似」**：份额增加也可能是套利资金、机构配置、险资等。判断国家队要看：金额大、集中在宽基、"
      "持续性、且发生在市场下跌时。")
    a("- **单位口径**：上交所 TOT_VOL、深交所 current_size 都是「万份」；金额 ≈ 份额变动 × 当日收盘价（近似净值，"
      "不含申赎费用）。")
    a("- **T+1 公布**：交易所收盘清算后才更新，所以晚上才能看到当天的数据；当天盘中看不到。")
    a("- **避坑**：① 新发/合并/拆分、分红、ETF 联接基金申赎 都会造成份额变化；② 货币/债券/跨境 ETF 的份额变化"
      "与国家队无关，已从异动榜剔除；③ 单日份额增幅大 ≠ 一定买入（要配合价格走势）。")
    a("")
    a("---")
    a("")
    a("*由 tracker.py 自动生成。数据源：上交所 / 深交所 / 新浪财经公开数据，仅供参考，不构成投资建议。*")
    a("")

    return "\n".join(lines), core_ok


def write_summary(day: str, core_ok: list[dict]) -> None:
    path = DATA_DIR / "summary_history.csv"
    fieldnames = ["date", "n", "total_shares_yi", "delta_yi", "delta_pct", "money_yi",
                  "span_money_yi"]
    rows = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["date"] != day:
                    rows[r["date"]] = r
    total_shares = sum(r["shares_yi"] for r in core_ok)
    total_delta = sum(r["delta_yi"] for r in core_ok)
    rows[day] = {
        "date": day,
        "n": len(core_ok),
        "total_shares_yi": round(total_shares, 2),
        "delta_yi": round(total_delta, 2),
        "delta_pct": round(pct(total_shares, total_shares - total_delta) or 0, 3),
        "money_yi": round(sum(r["money_yi"] for r in core_ok if r["money_yi"] is not None), 2),
        "span_money_yi": round(sum(r["span_money_yi"] for r in core_ok
                                   if r["span_money_yi"] is not None), 2),
    }
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for k in sorted(rows):
            w.writerow(rows[k])
    tmp.replace(path)


def write_core_csv(day: str, core_ok: list[dict]) -> None:
    path = REPORT_DIR / f"core_pool_{day}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "name", "shares_yi", "delta_yi", "delta_pct", "price",
                    "money_yi", "span_money_yi"])
        for r in core_ok:
            w.writerow([r["code"], r["alias"], round(r["shares_yi"], 2),
                        round(r["delta_yi"], 2), None if r["delta_pct"] is None else round(r["delta_pct"], 2),
                        r["price"], None if r["money_yi"] is None else round(r["money_yi"], 2),
                        None if r["span_money_yi"] is None else round(r["span_money_yi"], 2)])


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    try:                      # Windows 控制台默认 GBK，这里统一按 UTF-8 输出
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="国家队 ETF 资金追踪（每日 ETF 份额法）")
    ap.add_argument("--date", help="交易日 YYYY-MM-DD，默认取最近一个已公布数据的交易日")
    ap.add_argument("--days", type=int, default=1,
                    help="回补几个交易日（含前一日），默认 1")
    ap.add_argument("--base", help="区间累计的基准日 YYYY-MM-DD（默认取回补的第一天）")
    ap.add_argument("--refresh", action="store_true", help="忽略本地缓存，重新抓取")
    ap.add_argument("--no-scan", action="store_true", help="不做全市场异动扫描")
    args = ap.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)

    cfg = load_config()

    end = args.date or latest_trade_day()
    if args.date and not has_day(args.date):
        raise SystemExit(f"{args.date} 没有 ETF 份额数据（非交易日？数据还没出？）")

    n = max(1, args.days) + 1          # 多取一天做「前一日」基准
    dates = recent_trade_days(end, n)
    if args.base and args.base not in dates:
        dates = sorted(set(dates + [args.base]))
    print(f"[跟踪] 交易日: {', '.join(dates)}")

    day_data: dict[str, dict[str, dict]] = {}
    for d in dates:
        print(f"[抓取] {d} ...", end=" ", flush=True)
        day_data[d] = load_day(d, refresh=args.refresh)
        if not day_data[d]:
            raise SystemExit(f"{d} 份额快照不完整（上交所/深交所至少一边没数据），不生成报告")
        print(f"{len(day_data[d])} 只 ETF")
        append_history(d, day_data[d])

    shares = day_data[end]
    prev = day_data[dates[-2]]
    base = day_data[dates[0]]

    # 行情：如果 end 就是最新交易日，抓全市场快照；否则对池子里的代码逐只回补收盘价
    quotes: dict[str, dict] = {}
    latest = latest_trade_day()
    market_map = {c: r["market"] for c, r in shares.items()}
    if end == latest:
        print("[行情] 拉取新浪 ETF 快照 ...", end=" ", flush=True)
        quotes = fetch_quotes_batch(list(shares), market_map)
        print(f"{len(quotes)} 只")
    else:
        codes = ([x["code"] for x in cfg["core_pool"]]
                 + [x["code"] for x in cfg.get("watch_pool", [])])
        print("[行情] 回补历史收盘价 ...", end=" ", flush=True)
        for c in codes:
            if c in shares:
                px = fetch_close(c, shares[c]["market"], end)
                if px:
                    quotes[c] = {"price": px, "pct": None, "em_name": None}
        print("ok")

    report, core_ok = build_report(end, dates, shares, prev, base, quotes, cfg,
                                   scan=not args.no_scan)
    rp = REPORT_DIR / f"{end}.md"
    rp.write_text(report, encoding="utf-8")
    if core_ok:
        write_core_csv(end, core_ok)
        write_summary(end, core_ok)

    print()
    print(report)
    print(f"\n[完成] 报告: {rp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

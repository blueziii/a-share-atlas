# -*- coding: utf-8 -*-
"""A 股今日：指数 / 涨跌家数 / 涨跌停 / 行业（新浪公开接口）。"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SINA_HEAD = {"Referer": "https://finance.sina.com.cn", "User-Agent": UA}

INDEXES = [
    ("sh000001", "上证指数"), ("sz399001", "深证成指"), ("sz399006", "创业板指"),
    ("sh000688", "科创50"), ("sh000300", "沪深300"), ("sh000905", "中证500"),
    ("sh000852", "中证1000"), ("sh000016", "上证50"), ("bj899050", "北证50"),
]


def _num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _get(url, params=None, timeout=25, retries=3):
    last = None
    for i in range(retries):
        try:
            s = requests.Session()
            s.trust_env = False
            r = s.get(url, params=params, headers=SINA_HEAD, timeout=timeout)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(0.6 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


# --------------------------------------------------------------------------- #
# 1) 指数行情
# --------------------------------------------------------------------------- #
def fetch_indexes() -> dict:
    """新浪行情：指数点位 / 涨跌幅 / 成交额 / 日期时间。"""
    codes = ",".join(c for c, _ in INDEXES)
    r = _get("https://hq.sinajs.cn/list=" + codes)
    r.encoding = "gbk"
    rows = []
    for line in r.text.splitlines():
        if '="' not in line:
            continue
        left, _, rest = line.partition('="')
        f = rest.rstrip('";').split(",")
        if len(f) < 32:
            continue
        sym = left.strip().split("_")[-1]
        name = dict(INDEXES).get(sym, f[0])
        prev = _num(f[2]); price = _num(f[3])
        pct = round((price / prev - 1) * 100, 2) if price and prev else None
        amt = _num(f[9])
        rows.append({
            "code": sym, "name": name, "price": price, "prev_close": prev,
            "pct": pct, "open": _num(f[1]), "high": _num(f[4]), "low": _num(f[5]),
            "amount_yi": round(amt / 1e8, 1) if amt else None,
            "date": f[30], "time": f[31],
        })
    return {"rows": rows, "date": rows[0]["date"] if rows else None,
            "time": rows[0]["time"] if rows else None}


# --------------------------------------------------------------------------- #
# 2) 全市场个股列表（新浪行情中心，56 页 × 100 只）
# --------------------------------------------------------------------------- #
SINA_LIST = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
             "Market_Center.getHQNodeData")
_TOTAL = {"n": None}


def _list_page(page: int) -> list[dict]:
    try:
        r = _get(SINA_LIST, {"page": str(page), "num": "100", "sort": "symbol", "asc": "1",
                             "node": "hs_a", "symbol": "", "_s_r_a": "page"}, timeout=30)
        arr = r.json() or []
    except Exception:  # noqa: BLE001
        return []
    out = []
    for x in arr:
        pct = _num(x.get("changepercent"))
        if pct is None:
            continue
        out.append({
            "code": str(x.get("code", "")).strip(),
            "name": str(x.get("name", "")).strip(),
            "pct": pct,
            "price": _num(x.get("trade")),
            "amount": _num(x.get("amount")) or 0.0,
        })
    return out


def fetch_stock_list(max_age: float = 240.0) -> dict:
    """全市场 A 股快照。带磁盘缓存（max_age 秒），返回 {rows, n, ts}。"""
    cache = DATA / "stocks_cache.json"
    if cache.exists():
        try:
            j = json.loads(cache.read_text(encoding="utf-8"))
            if time.time() - j.get("ts", 0) < max_age and j.get("rows"):
                return j
        except Exception:  # noqa: BLE001
            pass
    # 先拿总数（一次请求）→ 算页数
    try:
        rc = _get(SINA_LIST.replace("getHQNodeData", "getHQNodeStockCount"),
                  {"node": "hs_a"}, timeout=20)
        total = int(float(rc.text.strip().strip('"')))
    except Exception:  # noqa: BLE001
        total = 5600
    pages = (total + 99) // 100 + 1
    with ThreadPoolExecutor(max_workers=8) as ex:
        parts = list(ex.map(_list_page, range(1, pages + 1)))
    for attempt in range(3):                   # 有页失败（限流/超时）→ 补抓
        bad = [i for i, p in enumerate(parts) if not p]
        if not bad:
            break
        time.sleep(1.0 + attempt)
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, p in zip(bad, ex.map(_list_page, [i + 1 for i in bad])):
                parts[i] = p
    rows = [r for p in parts for r in p]
    out = {"rows": rows, "n": len(rows), "ts": time.time()}
    try:
        DATA.mkdir(exist_ok=True)
        cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return out


# --------------------------------------------------------------------------- #
# 3) 市场温度
# --------------------------------------------------------------------------- #
def _limit_threshold(code: str, name: str) -> float | None:
    """涨跌停幅度阈值（%）；新股无涨跌幅限制 → None。"""
    nm = name.upper()
    if name.startswith(("N", "C")) and len(name) >= 2:
        return None                       # 新股上市首日 N / 次日~5日 C 无限制
    if code.startswith(("30", "68")):
        return 19.5
    if code.startswith(("43", "83", "87", "92", "82")):
        return 29.5
    if "ST" in nm:
        return 4.9
    return 9.8


def compute_breadth(rows: list[dict]) -> dict:
    pcts = [r["pct"] for r in rows]
    up = sum(1 for p in pcts if p > 0)
    down = sum(1 for p in pcts if p < 0)
    flat = sum(1 for p in pcts if p == 0)
    lu = ld = 0
    for r in rows:
        th = _limit_threshold(r["code"], r["name"])
        if th is None:
            continue
        if r["pct"] >= th:
            lu += 1
        elif r["pct"] <= -th:
            ld += 1
    ps = sorted(pcts)
    med = ps[len(ps) // 2] if ps else 0.0
    # 分布
    edges = [-100, -9.5, -7, -5, -3, -1, -0.0001, 0.0001, 1, 3, 5, 7, 9.5, 100]
    labels = ["≤-9.5", "-9.5~-7", "-7~-5", "-5~-3", "-3~-1", "-1~0", "平", "0~1", "1~3",
              "3~5", "5~7", "7~9.5", "≥9.5"]
    counts = [0] * (len(edges) - 1)
    for p in pcts:
        if p == 0:
            counts[6] += 1
            continue
        for i in range(len(edges) - 1):
            if i == 6:
                continue
            if edges[i] <= p < edges[i + 1]:
                counts[i] += 1
                break
    dist = [{"label": labels[i], "n": counts[i]} for i in range(len(labels))]
    amount = sum(r.get("amount") or 0.0 for r in rows) / 1e8

    # 涨跌幅榜：新股（N/C 开头）不算，涨/跌各前 10
    cand = [r for r in rows if r["name"] and not r["name"].startswith(("N", "C"))]
    gainers = sorted(cand, key=lambda r: -r["pct"])[:10]
    losers = sorted(cand, key=lambda r: r["pct"])[:10]

    def _brief(r: dict) -> dict:
        return {"code": r["code"], "sym": _sym(r["code"]), "name": r["name"],
                "pct": round(r["pct"], 2), "price": r["price"],
                "amount_yi": round((r.get("amount") or 0.0) / 1e8, 2)}

    return {"n": len(rows), "up": up, "down": down, "flat": flat,
            "limit_up": lu, "limit_down": ld, "median_pct": round(med, 2),
            "amount_yi": round(amount, 1), "dist": dist,
            "gainers": [_brief(r) for r in gainers],
            "losers": [_brief(r) for r in losers]}


def _sym(code: str) -> str:
    """6 位代码 → 形态对比页里的 code（sh600000 / sz300979）；北交所返回空串。"""
    if code.startswith("6"):
        return "sh" + code
    if code.startswith(("0", "3")):
        return "sz" + code
    return ""


# --------------------------------------------------------------------------- #
# 4) 行业（申万一级，用 sw1_map.json 映射）
# --------------------------------------------------------------------------- #
_SW1 = None


def load_sw1() -> dict[str, str]:
    """{6位代码: 申万一级}。数据来自新浪节点树（见 scripts/fetch_industry.py）。"""
    global _SW1
    if _SW1 is None:
        j = json.loads((DATA / "sw1_map.json").read_text(encoding="utf-8"))
        m = j.get("map", j)
        out = {}
        for k, v in m.items():
            code = k[-6:] if len(k) > 6 else k
            sw1 = v.get("sw1") if isinstance(v, dict) else None
            if sw1:
                out[code] = sw1
        _SW1 = out
    return _SW1


def compute_sectors(rows: list[dict]) -> list[dict]:
    sw1 = load_sw1()
    agg: dict[str, list[float]] = {}
    for r in rows:
        s = sw1.get(r["code"])
        if s:
            agg.setdefault(s, []).append(r["pct"])
    out = []
    for name, vals in agg.items():
        out.append({"name": name, "pct": round(sum(vals) / len(vals), 2), "n": len(vals),
                    "up": sum(1 for v in vals if v > 0), "down": sum(1 for v in vals if v < 0)})
    out.sort(key=lambda x: -x["pct"])
    return out

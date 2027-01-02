# -*- coding: utf-8 -*-
"""新浪 / 东财公开接口抓取（无第三方依赖，只用标准库）。

口径（两个必须写对的点）：
  1. **前复权**：qfq.js 的 `f` 是「该事件日起应当使用的除数」（按事件日升序、最新事件之后为 1）。
     K 线日 d 的除数 = **最后一个 事件日 <= d 的 f**（`bisect_right - 1`）。
     取反了会把除权跳空留在 K 线里、又在下一个事件日凭空补一个反向跳变。
  2. 新浪 `datalen` 是接口上限参数：写 1023 就只能拿到 4 年日线；这里要 2000（约 8 年）。
"""
from __future__ import annotations

import bisect
import json
import re
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}


def http_get(url: str, timeout: int = 25, retries: int = 3,
             encoding: str = "utf-8") -> str | None:
    for a in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read().decode(encoding, "ignore")
        except Exception:
            # 指数退避：0.5 / 1.5 / 3.5s（原 0.3/0.6/0.9 太密，限流时越retry越糟）
            time.sleep(0.5 + a * 1.5)
    return None


# ---------------------------------------------------------------- 股票清单（新浪）
def fetch_universe() -> list[dict]:
    """返回 [{'code': 'sh600519', 'name': '贵州茅台'}, ...]（沪深 A 股，不含北交所）。"""
    base = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/"
            "json_v2.php/Market_Center.getHQNodeData"
            "?page=%d&num=100&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=page")
    cnt_txt = http_get("https://vip.stock.finance.sina.com.cn/quotes_service/api/"
                       "json_v2.php/Market_Center.getHQNodeStockCount?node=hs_a")
    try:
        total = int(str(cnt_txt).strip().strip('"'))
    except Exception:
        total = 6000
    out: list[dict] = []
    seen: set[str] = set()
    pages = int(total / 100) + 2
    for pn in range(1, pages + 1):
        txt = http_get(base % pn)
        if not txt or not txt.strip().startswith("["):
            continue
        try:
            arr = json.loads(txt)
        except Exception:
            continue
        for r in arr:
            sym = str(r.get("symbol") or "")
            name = str(r.get("name") or "")
            if not sym.startswith(("sh", "sz")) or sym in seen:
                continue
            seen.add(sym)
            out.append({"code": sym, "name": name})
    out.sort(key=lambda x: x["code"])
    return out


# ---------------------------------------------------------------- 日线 / 周线（新浪）
def sina_kline(sym: str, scale: int = 240, datalen: int = 2000) -> list[tuple]:
    """返回 [(date, open, high, low, close, volume), ...]（不复权，按日期升序）。"""
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           f"CN_MarketData.getKLineData?symbol={sym}&scale={scale}&ma=no&datalen={datalen}")
    txt = http_get(url)
    if not txt or not txt.strip().startswith("["):
        return []
    try:
        arr = json.loads(txt)
    except Exception:
        return []
    out = []
    for r in arr:
        try:
            o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
            v = float(r.get("volume") or 0)
        except Exception:
            continue
        if c > 0 and o > 0:
            out.append((str(r["day"])[:10], o, h, l, c, v))
    out.sort(key=lambda x: x[0])
    return out


def sina_qfq(sym: str) -> list[tuple]:
    """返回 [(date, factor), ...] 按事件日升序。拿不到返回 []。"""
    txt = http_get(f"https://finance.sina.com.cn/realstock/company/{sym}/qfq.js")
    if not txt:
        return []
    m = re.search(r"=\s*(\{.*\})", txt, re.S)
    if not m:
        return []
    try:
        d = json.loads(m.group(1))
    except Exception:
        return []
    out = []
    for e in d.get("data") or []:
        try:
            out.append((str(e["d"])[:10], float(e["f"])))
        except Exception:
            continue
    out.sort()
    return out


# ---------------------------------------------------------------- 行业分类（新浪）
def sina_industry_list() -> list[tuple]:
    """新浪行业分类列表：[(node, name, count), ...]。"""
    txt = http_get("https://vip.stock.finance.sina.com.cn/q/view/newSinaHy.php",
                   encoding="gb18030")
    if not txt or "{" not in txt:
        return []
    try:
        core = txt[txt.index("{"):].strip().rstrip(";")
        d = json.loads(core)
    except Exception:
        return []
    out = []
    for k, v in d.items():
        try:
            p = v.split(",")
            out.append((str(k), str(p[1]), int(p[2])))
        except Exception:
            continue
    out.sort()
    return out


def sina_industry_members(node: str, count: int) -> list[str]:
    """某个新浪行业节点下的成分股 symbol 列表（sh600108 / sz000001 …）。"""
    out: list[str] = []
    pages = count // 100 + 2
    base = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "Market_Center.getHQNodeData?page=%d&num=100&sort=symbol&asc=1"
            "&node=%s&symbol=&_s_r_a=page")
    for pn in range(1, pages + 1):
        txt = http_get(base % (pn, node))
        if not txt or not txt.strip().startswith("["):
            break
        try:
            arr = json.loads(txt)
        except Exception:
            break
        if not arr:
            break
        for r in arr:
            sym = str(r.get("symbol") or "")
            if sym:
                out.append(sym)
        if len(arr) < 100:
            break
    return out


def adjust(rows: list[tuple], fac: list[tuple]) -> list[tuple]:
    """前复权：把不复权日线按 qfq 因子除一下（口径见模块 docstring）。"""
    if not fac:
        return rows
    ds = [x[0] for x in fac]
    fs = [x[1] for x in fac]
    out = []
    for d, o, h, l, c, v in rows:
        j = bisect.bisect_right(ds, d) - 1
        f = fs[j] if j >= 0 else fs[0]
        if not (f > 0):
            f = 1.0
        out.append((d, o / f, h / f, l / f, c / f, v))
    return out

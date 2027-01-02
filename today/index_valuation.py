# -*- coding: utf-8 -*-
"""P5 · 7 个宽基 / 成长指数 月度 PE / PB 历史（乐咕乐股 legulegu）—— 「研究 · 指数估值」核心数据。

接口：GET /api/index_valuation[?refresh=1]
  · 7 个指数：上证50 / 沪深300 / 中证500 / 中证1000 / 中证2000 / 创业板指 / 科创50
  · 月度（月末）· 2005-01 起（各指数起点不同，见 coverage）
  · 字段：dates[], close[], pe(TTM 整体法 addTtmPe), pe_eq(等权滚动 ttmPe), pe_lyr(静态整体法 addLyrPe),
          pe_mid, pb(addPb 整体法), pb_eq(pb 等权), pb_mid, mv
  · 统计：stats[pe|pe_eq|pe_lyr|pb|pb_eq][5y|10y|all] = {available,n,start,end,cur,pctl,p20,p50,p80,min,max,min_date,max_date}
  · 数据覆盖不足的窗口（如 中证2000 无 10y、科创50 无 10y）→ available=False，不给分位
数据源：乐咕乐股 https://legulegu.com/api/stockdata/index-basic-pe / index-basic-pb
  使用 akshare 的 `stock_index_pe_lg` 同源 token 生成（本机 akshare 1.20.74 已安装）；无 akshare 时用缓存。
缓存：today/data/index_valuation.json；24h 内不重复抓；刷新失败沿用旧缓存并标 stale。

口径提醒（写进页面）：
  · 月度样本（月末），不是日频；
  · 字段名映射来自 akshare（addTtmPe=滚动市盈率 / addPb=市净率，整体法）；
  · 指数成分股口径、亏损公司处理方式未随接口披露 → 标「待核实」，不得写成已核实。
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

from _util import RefreshGate, dumps_clean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATA = HERE / "data"
PATH = DATA / "index_valuation.json"
FRESH_SEC = 24 * 3600

INDICES = [
    {"key": "sh50", "name": "上证50", "code": "000016.SH", "full": "上证50指数"},
    {"key": "hs300", "name": "沪深300", "code": "000300.SH", "full": "沪深300指数"},
    {"key": "zz500", "name": "中证500", "code": "000905.SH", "full": "中证500指数"},
    {"key": "zz1000", "name": "中证1000", "code": "000852.SH", "full": "中证1000指数"},
    {"key": "zz2000", "name": "中证2000", "code": "932000.CSI", "full": "中证2000指数"},
    {"key": "cyb", "name": "创业板指", "code": "399006.SZ", "full": "创业板指数"},
    {"key": "kcb50", "name": "科创50", "code": "000688.SH", "full": "科创50指数"},
]

FIELDS = {
    "pe": "addTtmPe：滚动市盈率（整体法/加权，按字段映射）",
    "pe_eq": "ttmPe：等权滚动市盈率",
    "pe_lyr": "addLyrPe：静态市盈率（整体法）",
    "pe_mid": "middleTtmPe：滚动市盈率中位数",
    "pb": "addPb：市净率（整体法）",
    "pb_eq": "pb：等权市净率",
    "pb_mid": "middlePb：市净率中位数",
}

SOURCE = {
    "name": "乐咕乐股 legulegu.com",
    "api": "https://legulegu.com/api/stockdata/index-basic-pe / index-basic-pb",
    "via": "akshare 1.20.74 stock_index_pe_lg / stock_index_pb_lg 同源 token",
    "freq": "月度（月末）",
}

NOTE = ("PE/PB 为乐咕乐股指数估值接口（月度·月末）；字段名映射来自 akshare：addTtmPe=滚动市盈率(整体法)、"
        "addPb=市净率(整体法)。指数成分股口径 / 亏损公司处理方式未随接口披露（待核实）。"
        "月度数据，不是日频；历史分位只是位置描述，不代表未来涨跌，不是买卖信号。")

_S = None


def _session():
    global _S
    if _S is None:
        _S = requests.Session()
        _S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"})
    return _S


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except Exception:  # noqa: BLE001
        return None


def _pctl(vals, x):
    if x is None or not vals:
        return None
    n = sum(1 for v in vals if v is not None and v < x)
    m = sum(1 for v in vals if v is not None)
    return round(n / m * 100.0, 1) if m >= 12 else None


def _quantile(vals, q):
    vs = sorted(v for v in vals if v is not None)
    if len(vs) < 12:
        return None
    k = (len(vs) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(vs) - 1)
    return round(vs[lo] + (vs[hi] - vs[lo]) * (k - lo), 2)


def _window_stats(dates, arr, years):
    rows = [(d, v) for d, v in zip(dates, arr) if v is not None]
    if not rows:
        return None
    # 窗口不足：数据起点晚于「末日期 - years」→ 这个窗口不成立，不给分位
    if years:
        end = rows[-1][0]
        cut = f"{int(end[:4]) - years}{end[4:]}"
        if rows[0][0] > cut:
            return {"available": False, "n": 0, "reason": "历史不足"}
        rows = [r for r in rows if r[0] >= cut]
    vals = [v for _, v in rows]
    if len(vals) < 12:
        return {"available": False, "n": len(vals)}
    cur = vals[-1]
    return {
        "available": True, "n": len(vals), "start": rows[0][0], "end": rows[-1][0],
        "cur": round(cur, 2), "pctl": _pctl(vals, cur),
        "p20": _quantile(vals, 0.2), "p50": _quantile(vals, 0.5), "p80": _quantile(vals, 0.8),
        "min": min(vals), "max": max(vals),
        "min_date": next(d for d, v in rows if v == min(vals)),
        "max_date": next(d for d, v in rows if v == max(vals)),
    }


def _token():
    """用 akshare 内部的 legulegu token（同源）。"""
    import akshare as ak  # noqa: PLC0415
    g = ak.stock_index_pe_lg.__globals__
    js = g["py_mini_racer"].MiniRacer()
    js.eval(g["hash_code"])
    token = js.call("hex", date.today().isoformat()).lower()
    return token, g["get_cookie_csrf"]


def _fetch(code: str, kind: str, token: str, get_cookie):
    url = "https://legulegu.com/api/stockdata/index-basic-" + kind
    r = _session().get(url, params={"token": token, "indexCode": code},
                       **get_cookie(url="https://legulegu.com/stockdata/sz50-ttm-lyr"), timeout=60)
    j = r.json() or {}
    return j.get("data") or []


def load() -> dict | None:
    try:
        j = json.loads(PATH.read_text(encoding="utf-8"))
        if isinstance(j, dict) and isinstance(j.get("indices"), list) and j.get("indices"):
            return j
    except Exception:  # noqa: BLE001
        pass
    return None


def save(st: dict) -> None:
    try:
        DATA.mkdir(exist_ok=True)
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(dumps_clean(st, separators=(",", ":")), encoding="utf-8")
        tmp.replace(PATH)
    except Exception:  # noqa: BLE001
        pass


_GATE = RefreshGate()
_FAIL_AT = [0.0]
_FAIL_NEG_TTL = 180.0        # 失败后 3 分钟内不重试（token 生成 + 14 次 HTTP 很重）


def refresh(force: bool = False) -> dict:
    """去重门 + 失败负 TTL 包装：同一时刻只抓一次；故障期不再每请求重抓。"""
    got, busy = _GATE.try_enter()
    if not got:
        return busy
    try:
        if not force and _FAIL_AT[0] and time.time() - _FAIL_AT[0] < _FAIL_NEG_TTL:
            return {"ok": False, "cached": True, "error": "上次刷新失败，稍后自动重试",
                    "retry_after_sec": round(_FAIL_NEG_TTL - (time.time() - _FAIL_AT[0]))}
        out = _refresh_impl(force)
        _FAIL_AT[0] = 0.0 if out.get("ok") else time.time()
        return out
    except Exception:
        _FAIL_AT[0] = time.time()
        raise
    finally:
        _GATE.leave()


def _refresh_impl(force: bool = False) -> dict:
    old = load()
    if old and not force:
        try:
            if time.time() - float(old.get("ts") or 0) < FRESH_SEC:
                return {"ok": True, "cached": True, "asof": old.get("asof")}
        except Exception:  # noqa: BLE001
            pass
    try:
        token, get_cookie = _token()
    except Exception as e:  # noqa: BLE001
        if old:
            return {"ok": True, "cached": True, "stale": True, "asof": old.get("asof"),
                    "error": "token 生成失败（akshare 不可用？）：" + str(e)[:120]}
        return {"ok": False, "error": "token 生成失败（需要 akshare 的 index token）：" + str(e)[:120]}

    out_indices, errs = [], []
    for ix in INDICES:
        try:
            pe_rows = _fetch(ix["code"], "pe", token, get_cookie)
            pb_rows = _fetch(ix["code"], "pb", token, get_cookie)
            pm = {str(r["date"])[:10]: r for r in pe_rows}
            bm = {str(r["date"])[:10]: r for r in pb_rows}
            dates = sorted(set(pm) | set(bm))   # sorted(set) 天然唯一+升序（原 assert 恒真，已移除）
            d = {
                "key": ix["key"], "name": ix["name"], "code": ix["code"], "full": ix["full"],
                "dates": dates,
                "close": [_f((pm.get(x) or bm.get(x) or {}).get("close")) for x in dates],
                "pe": [_f((pm.get(x) or {}).get("addTtmPe")) for x in dates],
                "pe_eq": [_f((pm.get(x) or {}).get("ttmPe")) for x in dates],
                "pe_lyr": [_f((pm.get(x) or {}).get("addLyrPe")) for x in dates],
                "pe_mid": [_f((pm.get(x) or {}).get("middleTtmPe")) for x in dates],
                "pb": [_f((bm.get(x) or {}).get("addPb")) for x in dates],
                "pb_eq": [_f((bm.get(x) or {}).get("pb")) for x in dates],
                "pb_mid": [_f((bm.get(x) or {}).get("middlePb")) for x in dates],
                "mv": [_f((pm.get(x) or {}).get("totalMv")) for x in dates],
                "coverage": {"start": dates[0], "end": dates[-1], "n": len(dates),
                             "years": round(len(dates) / 12.0, 1)},
            }
            stats = {}
            for mk in ("pe", "pe_eq", "pe_lyr", "pb", "pb_eq"):
                stats[mk] = {"5y": _window_stats(dates, d[mk], 5),
                             "10y": _window_stats(dates, d[mk], 10),
                             "all": _window_stats(dates, d[mk], None)}
            d["stats"] = stats
            roll = []
            for i, x in enumerate(dates):
                v = d["pe"][i]
                if v is None:
                    roll.append(None)
                    continue
                seg = [q for q in d["pe"][max(0, i - 59):i + 1] if q is not None]
                roll.append(_pctl(seg, v) if len(seg) >= 24 else None)
            d["pe_pctl_roll5y"] = roll
            out_indices.append(d)
        except Exception as e:  # noqa: BLE001
            errs.append(ix["name"] + ": " + str(e)[:60])

    if not out_indices:
        if old:
            return {"ok": True, "cached": True, "stale": True, "asof": old.get("asof"),
                    "error": "; ".join(errs)[:200]}
        return {"ok": False, "error": "指数估值抓取失败：" + "; ".join(errs)[:200]}

    asof = max(d["dates"][-1] for d in out_indices)
    st = {
        "ok": True, "asof": asof, "updated": _now(), "ts": time.time(),
        "source": SOURCE, "fields": FIELDS, "indices": out_indices,
        "missing": errs, "stale": False, "note": NOTE,
        "ranges": ["1y", "3y", "5y", "10y", "all"],
    }
    save(st)
    return {"ok": True, "cached": False, "asof": asof, "missing": errs}


def payload() -> dict:
    st = load()
    if st is None:
        return {"ok": False, "error": "指数估值数据还没准备好（请先调用 refresh）"}
    out = dict(st)
    out.setdefault("ok", True)
    return out


def ensure(force: bool = False) -> dict:
    try:
        refresh(force=force)
    except Exception:  # noqa: BLE001
        pass
    return payload()

# -*- coding: utf-8 -*-
"""P5 · 9 大指数日线（新浪财经 CN_MarketDataService.getKLineData）—— 市场 01 / 个股 02 的相对强弱基准。

界面：GET /api/index_history
  · 返回 9 个指数（market.INDEXES）的日线收盘：sh000001 / sz399001 / sz399006 / sh000688 /
    sh000300 / sh000905 / sh000852 / sh000016 / bj899050，最多 1,500 根（约 6 年）
  · 覆盖：实测 2026-12-31 时 datalen=1500 → 2020-10-29 起；800 → 2023-09-12 起
  · 字段：indices[i] = {code, name, dates[], close[], n, start, end}

数据源：新浪 https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData
      （symbol=sh000001, scale=240, ma=no, datalen=1500）—— 与旧「上证指数/ETF 日线」同源。
缓存：today/data/index_history.json；12h 内不重复抓（?refresh=1 强制）；抓失败回退旧缓存并标 stale。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import market as market_mod  # noqa: E402
from _util import RefreshGate, dumps_clean, num as _num  # noqa: E402

DATA = HERE / "data"
PATH = DATA / "index_history.json"
FRESH_SEC = 12 * 3600
URL = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
      "Referer": "https://finance.sina.com.cn"}
DATALEN = "1500"

NOTE = ("指数日线为新浪财经 K 线（不复权收盘）。sh000300 等用作「相对强弱」的基准；"
        "指数日线只用于走势对比，不做择时信号。")


def _session():
    s = requests.Session()
    s.trust_env = False
    s.headers.update(UA)
    return s


def _fetch_one(code: str) -> dict:
    """返回 {dates, close}；先 1500 根，空则 800 根。"""
    for dl in (DATALEN, "800"):
        r = _session().get(URL, params={"symbol": code, "scale": "240", "ma": "no", "datalen": dl},
                           timeout=30)
        arr = r.json() if r.status_code == 200 else None
        if isinstance(arr, list) and arr:
            ds, cl = [], []
            for x in arr:
                if not x.get("day"):
                    continue
                ds.append(str(x.get("day"))[:10])
                v = _num(x.get("close"))
                cl.append(round(v, 2) if v is not None else None)
            if ds:
                return {"dates": ds, "close": cl}
    raise RuntimeError("新浪 K 线为空: " + code)


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load() -> dict | None:
    try:
        j = json.loads(PATH.read_text(encoding="utf-8"))
        if isinstance(j, dict) and isinstance(j.get("indices"), list):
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
_FAIL_NEG_TTL = 180.0        # 全失败后 3 分钟内不重试：故障期不再每请求打上游


def refresh(force: bool = False) -> dict:
    """抓 9 个指数日线（去重门 + 失败负 TTL）；12h 内不重复抓。失败保留旧缓存并标 stale。"""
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

    indices, missing = [], []
    for code, name in market_mod.INDEXES:
        try:
            d = _fetch_one(code)
            indices.append({"code": code, "name": name, "dates": d["dates"], "close": d["close"],
                            "n": len(d["dates"]), "start": d["dates"][0], "end": d["dates"][-1]})
        except Exception as e:  # noqa: BLE001
            missing.append({"code": code, "name": name, "error": str(e)[:120]})
            # 旧缓存里有就沿用，保证不因一只失败而全空
            if old:
                for o in old.get("indices") or []:
                    if o.get("code") == code:
                        indices.append(o)
                        break

    if not indices:
        out = {"ok": False, "error": "指数日线全部抓取失败：" + "; ".join(m["code"] for m in missing)[:120],
               "asof": old.get("asof") if old else None,
               "indices": old.get("indices") if old else [], "missing": missing,
               "stale": bool(old), "ts": time.time()}
        return out

    missing_close = 0
    clean_indices = []
    for it in indices:
        ds = it.get("dates") or []
        cl = it.get("close") or []
        # 显式校验（assert 在 python -O 下会被剥离）：不合格的指数不入库，回退旧缓存
        if (len(ds) != len(cl) or len(set(ds)) != len(ds)
                or any(ds[k] >= ds[k + 1] for k in range(len(ds) - 1))):
            missing.append({"code": it.get("code"), "name": it.get("name"),
                            "error": "日期/长度校验失败（重复、非升序或长度不一致）"})
            if old:
                for o in old.get("indices") or []:
                    if o.get("code") == it.get("code"):
                        clean_indices.append(o)
                        break
            continue
        clean_indices.append(it)
        missing_close += sum(1 for v in cl if v is None)
    indices = clean_indices
    if not indices:
        return {"ok": False, "error": "指数日线全部无效", "asof": old.get("asof") if old else None,
                "indices": [], "missing": missing, "stale": bool(old), "ts": time.time()}

    all_last = max(i["end"] for i in indices)
    all_first = min(i["start"] for i in indices)
    out = {
        "ok": True, "asof": all_last, "generated_at": _now(), "ts": time.time(),
        "source": {"name": "新浪财经 · CN_MarketDataService.getKLineData",
                   "url": URL, "freq": "daily", "field": "close（不复权）"},
        "coverage": {"start": all_first, "end": all_last, "n_indices": len(indices),
                     "max_bars": max(i.get("n") or len(i.get("dates") or []) for i in indices)},
        "indices": indices, "missing": missing, "stale": False, "note": NOTE,
        "quality": {"dates_unique": True, "dates_ascending": True, "lengths_ok": True,
                    "missing_close": missing_close},
    }
    save(out)
    return {"ok": True, "cached": False, "asof": all_last, "missing": missing}


def payload() -> dict:
    st = load()
    if st is None:
        return {"ok": False, "error": "指数日线还没准备好（请先调用 refresh）"}
    return st


def ensure(force: bool = False) -> dict:
    """给 Flask 路由用：过期就刷新，返回 payload。"""
    try:
        refresh(force=force)
    except Exception:  # noqa: BLE001
        pass
    st = payload()
    if st.get("ok") is None and "ok" not in st:
        st = dict(st, ok=True)
    return st

# -*- coding: utf-8 -*-
"""P5 · 申万一级行业指数（日线 + 当日快照）—— 市场 04 行业地图 / 行业轮动 / 行业估值。

接口：
  GET /api/industry_history   → {dates[], indices[{code,name}], close{code:[]}, pe{code:[]}, pb{code:[]},
                                 snapshot[{code,name,pct,close,pe,pb,dp,turnover,mv_yi,amount_yi,up,n}], coverage, source}
  GET /api/industry_heat?mode=today|20d|60d → {ok, mode, asof, rows[{code,name,pct,mv_yi,pe,pb,up,n,close}]}

数据源：申万宏源研究「指数分析 · 日报表」接口
  https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/
  index_type=一级行业（31 个）；type=DAY；swindexcode=<801010…> 或 all；page_size=500
  字段：bargaindate / swindexcode / swindexname / closeindex / markup / turnoverrate / pe / pb / dp
        bargainamount / bargainsumrate / negotiablesharesum1(流通市值, 亿元) / negotiablesharesum2
  覆盖：1999-12-30 起有数据（本轮只落 2023-01-01 起 ≈3 年，够 20/60 日轮动与 3 年估值分位）
  口径：官方指数是【流通市值加权】，与 today.sectors 的「个股等权平均」不是同一个口径；
        两者在页面/接口里分开写清。
缓存：today/data/sw_industry.json；12h 内不重复抓（?refresh=1 强制）；抓失败回退旧缓存并标 stale。
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from _util import RefreshGate, dumps_clean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATA = HERE / "data"
PATH = DATA / "sw_industry.json"
API = "https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
FRESH_SEC = 12 * 3600
HIST_START = "2023-01-01"
PAGE = 2000
INDEX_TYPE = "一级行业"

NOTE = ("申万一级行业指数（流通市值加权）；当日 % 为 markup，近 20/60 日为收盘比；"
        "流通市值 mv_yi 单位亿元；PE/PB 为申万指数分析日报口径（整体法滚动）。"
        "「个股等权平均」（today.sectors）与本指数不是同一口径，不可混用。")

_S = None


def _sess():
    global _S
    if _S is None:
        _S = requests.Session()
        _S.verify = False
        _S.headers.update({"User-Agent": UA})
        try:
            import urllib3
            urllib3.disable_warnings()
        except Exception:  # noqa: BLE001
            pass
    return _S


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except Exception:  # noqa: BLE001
        return None


def _clean_pos(v):
    """PE/PB 只保留正数（亏损/负值为缺失，不补 0）。"""
    x = _f(v)
    return round(x, 4) if (x is not None and x > 0) else None


def _query(code: str, start: str, end: str, page_size: int = PAGE) -> list:
    """分页取 [start,end] 的 index_type=一级行业 记录。出错抛出。"""
    out, page = [], 1
    while True:
        p = {"page": page, "page_size": page_size, "index_type": INDEX_TYPE,
             "start_date": start, "end_date": end, "type": "DAY", "swindexcode": code}
        r = _sess().get(API, params=p, timeout=90)
        d = (r.json() or {}).get("data") or {}
        rows = d.get("results") or []
        out.extend(rows)
        total = int(d.get("count") or 0)
        if len(rows) < page_size or (total and len(out) >= total):
            break
        page += 1
    return out


def _query_retry(code: str, start: str, end: str, expect_codes: int | None = None) -> list:
    """带重试 + 完整度检查（SWS 偶发只返回一部分页/一部分行业）。

    expect_codes：期望覆盖的行业代码数（快照=31）。不足则重试；重试用尽仍不足
    时返回已拿到的部分（调用方按缺口降级），绝不把部分结果当完整。
    """
    last: list = []
    for attempt in range(3):
        try:
            rows = _query(code, start, end)
            if rows:
                if expect_codes is None:
                    return rows
                got = {str(x.get("swindexcode") or "") for x in rows} - {""}
                if len(got) >= expect_codes:
                    return rows
            last = rows or last
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.8 * (attempt + 1))
    return last


def load() -> dict | None:
    try:
        j = json.loads(PATH.read_text(encoding="utf-8"))
        if isinstance(j, dict) and j.get("dates") is not None:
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


def _today_asof() -> str:
    try:
        j = json.loads((DATA / "today_cache.json").read_text(encoding="utf-8"))
        if j.get("asof"):
            return str(j["asof"])
    except Exception:  # noqa: BLE001
        pass
    return date.today().isoformat()


def _build_snapshot(snap_rows: list) -> list:
    """SWS 当日快照 → [{code,name,pct,close,pe,pb,dp,turnover,mv_yi,amount_yi,up,n}]"""
    # 把 today.sectors 的等权 up/n 拼上（按 name 对应；没有就 None）
    up_n = {}
    try:
        tc = json.loads((DATA / "today_cache.json").read_text(encoding="utf-8"))
        for s in tc.get("sectors") or []:
            up_n[s.get("name")] = (s.get("up"), s.get("n"), s.get("down"))
    except Exception:  # noqa: BLE001
        pass
    out = []
    for x in snap_rows:
        name = str(x.get("swindexname") or "")
        up, n, down = up_n.get(name, (None, None, None))
        out.append({
            "code": str(x.get("swindexcode") or ""), "name": name,
            "pct": round(_f(x.get("markup")) or 0.0, 2) if x.get("markup") is not None else None,
            "close": _f(x.get("closeindex")), "pe": _clean_pos(x.get("pe")), "pb": _clean_pos(x.get("pb")),
            "dp": _f(x.get("dp")), "turnover": _f(x.get("turnoverrate")),
            "mv_yi": round(_f(x.get("negotiablessharesum1")) or 0.0, 1),
            "amount_yi": round(_f(x.get("bargainamount")) or 0.0, 2),
            "up": up, "n": n, "down": down,
        })
    return out


_GATE = RefreshGate()
_FAIL_AT = [0.0]
_FAIL_NEG_TTL = 180.0        # 抓取失败后 3 分钟内不重试，故障期不再每请求打上游
EXPECTED_IND = 31            # 申万一级行业总数


def refresh(force: bool = False) -> dict:
    """去重门 + 失败负 TTL 包装：同一时刻只抓一次。"""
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
    asof = _today_asof()
    # 1) 当日快照（完整度：必须覆盖 31 个行业，缺行业重试）
    snap_rows = _query_retry("all", asof, asof, expect_codes=EXPECTED_IND)
    if not snap_rows:
        # 可能今天还没出数据：往回找最近 14 天
        try:
            d = datetime.strptime(asof, "%Y-%m-%d").date() - timedelta(days=14)
            snap_rows = _query_retry("all", d.isoformat(), asof, expect_codes=EXPECTED_IND)
        except Exception:  # noqa: BLE001
            snap_rows = []
    if snap_rows:
        asof = max(str(x.get("bargaindate"))[:10] for x in snap_rows)
        # 回退区间查询会带回多天：快照只留最新一天（否则 snapshot 会有 14×31 行）
        snap_rows = [x for x in snap_rows if str(x.get("bargaindate"))[:10] == asof]
    if not snap_rows and old:
        return {"ok": True, "cached": True, "stale": True, "asof": old.get("asof"),
                "error": "当日行业快照抓取失败，沿用旧缓存"}

    # 2) 历史日线：有旧缓存则增量（末日期 − 10 天起重抓，识别修订），首次全量
    old_hist = _old_hist_maps(old)
    if old_hist:
        last_hist = max(old_hist["dates"])
        try:
            hist_start = (datetime.strptime(last_hist, "%Y-%m-%d")
                          - timedelta(days=10)).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            hist_start = HIST_START
        hist_start = max(HIST_START, hist_start)
    else:
        hist_start = HIST_START
    hist_rows = _query_retry("all", hist_start, asof)
    if not hist_rows:
        if old:
            return {"ok": True, "cached": True, "stale": True, "asof": old.get("asof"),
                    "error": "行业历史抓取失败，沿用旧缓存"}
        return {"ok": False, "error": "申万一级行业数据抓取失败", "asof": asof}

    # 3) 组装配列：新行覆盖旧值（识别修订），再按日期对齐
    by_code = old_hist["by_code"] if old_hist else {}
    for x in hist_rows:
        c = str(x.get("swindexcode") or "")
        dd = str(x.get("bargaindate") or "")[:10]
        if not c or not dd:
            continue
        by_code.setdefault(c, {})[dd] = x
    dates = sorted({d for m in by_code.values() for d in m})
    snap = _build_snapshot(snap_rows)
    codes = [s["code"] for s in snap] if snap else sorted(by_code)
    names = {s["code"]: s["name"] for s in snap} if snap else {}
    close, pe, pb = {}, {}, {}
    for c in codes:
        m = by_code.get(c) or {}
        close[c] = [round(_f((m.get(d) or {}).get("closeindex")), 2)
                    if (m.get(d) and _f((m.get(d) or {}).get("closeindex")) is not None) else None
                    for d in dates]
        pe[c] = [_clean_pos((m.get(d) or {}).get("pe")) for d in dates]
        pb[c] = [_clean_pos((m.get(d) or {}).get("pb")) for d in dates]

    # 显式校验（assert 在 python -O 下会被剥离）：失败回退旧缓存，不落非法数据
    def _invalid(msg):
        if old:
            return {"ok": True, "cached": True, "stale": True, "asof": old.get("asof"),
                    "error": "行业数据校验失败：" + msg}
        return {"ok": False, "error": "行业数据校验失败：" + msg, "asof": asof}

    if not dates or not codes:
        return _invalid("行业数据为空")
    if len(dates) != len(set(dates)) or dates != sorted(dates):
        return _invalid("日期非升序/有重复")
    for c in codes:
        if not (len(close[c]) == len(pe[c]) == len(pb[c]) == len(dates)):
            return _invalid("数组长度不一致: " + str(c))
        if any(v is not None and v <= 0 for v in pe[c] + pb[c]):
            return _invalid("PE/PB 出现 <=0 的非法值: " + str(c))
    missing_values = {
        "close": sum(1 for c in codes for v in (close[c] or []) if v is None),
        "pe": sum(1 for c in codes for v in (pe[c] or []) if v is None),
        "pb": sum(1 for c in codes for v in (pb[c] or []) if v is None),
    }

    st = {
        "ok": True, "asof": asof, "generated_at": _now(), "ts": time.time(),
        "source": {"name": "申万宏源研究 · 指数分析（日报表）", "url": API,
                   "index_type": INDEX_TYPE, "fields": "closeindex/markup/pe/pb/dp/turnoverrate/"
                                                          "negotiablessharesum1/bargainamount"},
        "coverage": {"start": dates[0], "end": dates[-1], "n_days": len(dates), "n_ind": len(codes)},
        "dates": dates,
        "indices": [{"code": c, "name": names.get(c, c)} for c in codes],
        "close": close, "pe": pe, "pb": pb,
        "snapshot": snap,
        "missing": [],
        "stale": False,
        "note": NOTE,
        "quality": {"dates_unique": True, "dates_ascending": True, "lengths_ok": True,
                    "missing_values": missing_values,
                    "snapshot_complete": len({s["code"] for s in snap}) >= EXPECTED_IND},
    }
    save(st)
    return {"ok": True, "cached": False, "asof": asof, "n_days": len(dates), "n_ind": len(codes)}


def _old_hist_maps(old: dict | None) -> dict | None:
    """把旧缓存的配列还原成 {code: {date: {closeindex/pe/pb}}}，供增量合并。"""
    if not old or not old.get("ok"):
        return None
    dates = old.get("dates") or []
    close, pe, pb = old.get("close") or {}, old.get("pe") or {}, old.get("pb") or {}
    codes = [i.get("code") for i in old.get("indices") or [] if i.get("code")]
    if not dates or not codes:
        return None
    by_code: dict = {}
    for c in codes:
        cl, pv, bv = close.get(c) or [], pe.get(c) or [], pb.get(c) or []
        if not (len(cl) == len(pv) == len(bv) == len(dates)):
            return None                     # 旧缓存结构不齐 → 放弃增量，全量重抓
        m = {}
        for i, d in enumerate(dates):
            m[d] = {"closeindex": cl[i], "pe": pv[i], "pb": bv[i]}
        by_code[c] = m
    return {"dates": dates, "by_code": by_code}


def payload() -> dict:
    st = load()
    if st is None:
        return {"ok": False, "error": "行业数据还没准备好（请先调用 refresh）"}
    return st


def _change_from_close(arr: list, n: int):
    """近 n 个交易日涨跌（收盘比，%）；样本不足 → None"""
    if not arr or len(arr) < n + 1:
        return None
    a, b = arr[-1], arr[-1 - n]
    if a is None or b is None or b == 0:
        return None
    return round((a / b - 1) * 100, 2)


def heat_payload(mode: str = "today") -> dict:
    """行业热力图数据：mode = today | 20d | 60d。"""
    mode = (mode or "today").lower()
    if mode not in ("today", "20d", "60d"):
        mode = "today"
    p = payload()
    if not p.get("ok"):
        return {"ok": False, "error": p.get("error") or "行业数据不可用"}
    rows = []
    snap_by = {s["code"]: s for s in p.get("snapshot") or []}
    for i in p.get("indices") or []:
        c = i["code"]
        s = snap_by.get(c) or {}
        if mode == "today":
            pct = s.get("pct")
        else:
            n = 20 if mode == "20d" else 60
            pct = _change_from_close((p.get("close") or {}).get(c) or [], n)
        rows.append({"code": c, "name": i.get("name"), "pct": pct,
                     "mv_yi": s.get("mv_yi"), "pe": s.get("pe"), "pb": s.get("pb"),
                     "up": s.get("up"), "n": s.get("n"), "down": s.get("down"),
                     "close": s.get("close")})
    return {"ok": True, "mode": mode,
            "asof": p.get("asof") if mode == "today" else p.get("dates", [None])[-1],
            "rows": rows,
            "source": {"name": "申万宏源研究 · 申万一级行业指数（流通市值加权）",
                       "note": "today=官方 markup；20d/60d=收盘比"},
            "note": ("行业指数为申万一级行业指数（流通市值加权）；"
                     "不是「个股等权平均」。历史估值位置不代表未来涨跌。")}


def ensure(force: bool = False) -> dict:
    try:
        refresh(force=force)
    except Exception:  # noqa: BLE001
        pass
    return payload()


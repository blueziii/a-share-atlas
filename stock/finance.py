# -*- coding: utf-8 -*-
"""A股图鉴 · 公司基本面数据层（P6）

数据源（2027-01-01 实测，免 key）：
  · 东方财富 F10 数据中心（datacenter.eastmoney.com/securities/api/data/v1/get，source=HSF10）——
      主要指标  RPT_F10_FINANCE_MAINFINADATA   （165 字段，104 期，最早 1998 年报）
      利润表    RPT_F10_FINANCE_GINCOME       （累计口径，104 期）
      现金流量表 RPT_F10_FINANCE_GCASHFLOW     （累计口径，100 期）
      资产负债表 RPT_F10_FINANCE_GBALANCE      （104 期）
      主营构成  RPT_F10_FN_MAINOP             （MAINOP_TYPE 1 按行业 / 2 按产品 / 3 按地区）
    每条带 REPORT_DATE / REPORT_TYPE(一季报|中报|三季报|年报) / NOTICE_DATE(披露日) / UPDATE_DATE / CURRENCY。
  · 巨潮公告（P5 的 data/announce/<code>.json）：把「定期报告公告」和报告期对上 → 原始公告链接。
  · 申万一级行业：data/industry.json（map: code → {sw1, sw2}）→ 同行比较的样本。

口径约定：
  · 利润表 / 现金流量表是**年初至今累计**（一季报=Q1，中报=H1，三季报=9M，年报=全年）——单季度 = 本期累计 − 上一期累计（Q1 即累计）。
  · 一律**合并报表**口径（数据源只有合并口径字段，没有母公司）。
  · 披露日 = NOTICE_DATE；**报告期结束日 ≠ 市场知道它的日子** —— 所有趋势表都带「披露日」列，任何按时间回看的用法必须以 NOTICE_DATE 为界。
  · 缺失 = None（不补 0）；数据源失败写进 source.em.error，保留旧缓存。
  · 「是否追溯调整」：数据源没有明确标记 → 只能提示 UPDATE_DATE 晚于 NOTICE_DATE 的期次（可能修订，需回原文核对）。
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "finance")
ANN_DIR = os.path.join(ROOT, "data", "announce")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
_API = "https://datacenter.eastmoney.com/securities/api/data/v1/get"

_LOCK = threading.RLock()
_SESSION = None
FRESH_SEC = 24 * 3600
PEER_TTL_SEC = 7 * 24 * 3600
_TZ8 = timezone(timedelta(hours=8))

# 审计修复 #2/#6：per-code / per-industry 事务锁（防并发重复抓取与互相覆盖）
_CODE_LOCKS: dict[str, threading.RLock] = {}
_PEER_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _named_lock(table: dict, key: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lk = table.get(key)
        if lk is None:
            lk = table[key] = threading.RLock()
        return lk


def _sess():
    global _SESSION
    with _LOCK:
        if _SESSION is None:
            _SESSION = requests.Session()
            _SESSION.headers.update({"User-Agent": UA})
    return _SESSION


def _now():
    return datetime.now(_TZ8).isoformat(timespec="seconds")


def _d10(s):
    return str(s or "")[:10] or None


# ---------------------------------------------------------------- 要保留的字段
MAIN_KEYS = ["REPORT_DATE", "REPORT_TYPE", "REPORT_DATE_NAME", "NOTICE_DATE", "UPDATE_DATE", "CURRENCY", "SECURITY_NAME_ABBR",
             "TOTALOPERATEREVE", "TOTALOPERATEREVETZ", "PARENTNETPROFIT", "PARENTNETPROFITTZ",
             "KCFJCXSYJLR", "KCFJCXSYJLRTZ", "XSMLL", "XSMLL_TB", "XSJLL", "ROEJQ", "ROEKCJQ",
             "ZCFZL", "LD", "SD", "EPSJB", "BPS", "MGJYXJJE", "JYXJLYYSR", "ZZCJLL"]
INC_KEYS = ["REPORT_DATE", "NOTICE_DATE", "TOTAL_OPERATE_INCOME", "OPERATE_INCOME", "OPERATE_COST",
            "TOTAL_OPERATE_COST", "OPERATE_PROFIT", "TOTAL_PROFIT", "NETPROFIT", "PARENT_NETPROFIT",
            "DEDUCT_PARENT_NETPROFIT", "SALE_EXPENSE", "MANAGE_EXPENSE", "FINANCE_EXPENSE", "RESEARCH_EXPENSE"]
CF_KEYS = ["REPORT_DATE", "NOTICE_DATE", "NETCASH_OPERATE", "NETCASH_INVEST", "NETCASH_FINANCE",
           "CONSTRUCT_LONG_ASSET", "OPERATE_INFLOW_BALANCE", "TOTAL_OPERATE_INFLOW"]
BAL_KEYS = ["REPORT_DATE", "NOTICE_DATE", "TOTAL_ASSETS", "TOTAL_LIABILITIES", "TOTAL_EQUITY",
            "MONETARYFUNDS", "ACCOUNTS_RECE", "NOTE_ACCOUNTS_RECE", "INVENTORY", "GOODWILL", "SHORT_LOAN",
            "CURRENT_ASSET_BALANCE", "CURRENT_LIAB_BALANCE", "CONTRACT_LIAB", "FIXED_ASSET"]

_REPORTS = [
    ("main", "RPT_F10_FINANCE_MAINFINADATA", MAIN_KEYS),
    ("inc", "RPT_F10_FINANCE_GINCOME", INC_KEYS),
    ("cf", "RPT_F10_FINANCE_GCASHFLOW", CF_KEYS),
    ("bal", "RPT_F10_FINANCE_GBALANCE", BAL_KEYS),
]


# 审计修复 #1（纵深防御）：code 会拼进文件路径，拒绝路径分隔符 / .. / 控制字符。
_CODE_SAFE_RE = re.compile(r"[A-Za-z0-9.\-]+")


def code_key(code: str) -> str:
    c = str(code or "").strip()
    if not c:
        return ""
    if "/" in c or "\\" in c or ".." in c or not _CODE_SAFE_RE.fullmatch(c):
        raise ValueError("非法股票代码：%r" % c[:40])
    low = c.lower()
    if low.startswith("us"):
        return "us" + c[2:]
    if low.startswith(("sh", "sz", "bj")):
        return low[:2] + c[2:]
    if c.isdigit() and len(c) == 6:
        if c.startswith(("6", "9")):
            return "sh" + c
        if c.startswith(("0", "2", "3")):
            return "sz" + c
    return c


def _secucode(code: str) -> str:
    c = code_key(code)
    return c[2:] + "." + c[:2].upper()


def path_of(code: str) -> str:
    return os.path.join(DATA, code_key(code) + ".json")


def load(code: str):
    p = path_of(code)
    try:
        with open(p, encoding="utf-8") as fh:
            j = json.load(fh)
        return j if isinstance(j, dict) and isinstance(j.get("periods"), dict) else None
    except Exception:  # noqa: BLE001
        return None


def save(store: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    p = path_of(store["code"])
    tmp = p + ".tmp"
    with _LOCK:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(store, fh, ensure_ascii=False)
        os.replace(tmp, p)


# ---------------------------------------------------------------- 抓取
def _fetch_report(report, secucode, keys, page_size=200, timeout=40):
    cols = ",".join(keys)
    flt = '(SECUCODE="%s")' % secucode
    params = {"reportName": report, "columns": cols, "filter": flt, "pageNumber": 1, "pageSize": page_size,
              "sortColumns": "REPORT_DATE", "sortTypes": -1, "source": "HSF10", "client": "PC"}
    r = _sess().get(_API, params=params, timeout=timeout)
    j = r.json() or {}
    res = j.get("result") or {}
    return res.get("data") or [], res.get("pages") or 0


def fetch_mainop(secucode, timeout=40):
    """主营构成：MAINOP_TYPE 1=按行业 2=按产品 3=按地区。失败返回 []。"""
    try:
        params = {"reportName": "RPT_F10_FN_MAINOP", "columns": "ALL",
                  "filter": '(SECUCODE="%s")' % secucode, "pageNumber": 1, "pageSize": 120,
                  "sortColumns": "REPORT_DATE", "sortTypes": -1, "source": "HSF10", "client": "PC"}
        j = _sess().get(_API, params=params, timeout=timeout).json() or {}
        rows = (j.get("result") or {}).get("data") or []
        out = []
        for x in rows:
            out.append({"d": _d10(x.get("REPORT_DATE")), "t": x.get("MAINOP_TYPE"), "name": x.get("ITEM_NAME"),
                        "inc": x.get("MAIN_BUSINESS_INCOME"), "ratio": x.get("MBI_RATIO"),
                        "gm": x.get("GROSS_RPOFIT_RATIO")})
        return out
    except Exception:  # noqa: BLE001
        return []


def refresh(code: str, force: bool = False) -> dict:
    """抓一只股票的财务数据并写缓存。返回 {ok, code, updated, periods, error}。"""
    ck = code_key(code)
    if not (ck.startswith("sh") or ck.startswith("sz")):
        return {"ok": False, "error": "基本面目前只覆盖 A 股（沪深）"}
    with _named_lock(_CODE_LOCKS, ck):
        old = load(ck)
        if old and not force:
            try:
                age = time.time() - datetime.fromisoformat(old["updated"]).timestamp()
                if age < FRESH_SEC:
                    return {"ok": True, "code": ck, "cached": True, "periods": len(old.get("periods") or {})}
            except Exception:  # noqa: BLE001
                pass
        secu = _secucode(ck)
        periods: dict = old.get("periods", {}) if old else {}
        errs, got = [], {}
        for key, report, keys in _REPORTS:
            try:
                rows, pages = _fetch_report(report, secu, keys)
                got[key] = {_d10(x.get("REPORT_DATE")): {k: x.get(k) for k in keys} for x in rows if x.get("REPORT_DATE")}
            except Exception as e:  # noqa: BLE001
                errs.append("%s: %s" % (key, str(e)[:80]))
                got[key] = {}
        if not any(got.values()):
            # 审计修复 #5：全表抓取失败 → 不推新 updated（保留旧缓存原样），显式 ok:False + stale
            if periods:
                return {"ok": False, "stale": True, "code": ck, "periods": len(periods),
                        "error": "财务数据抓取失败（沿用旧缓存）：" + ("; ".join(errs) or "空响应")}
            return {"ok": False, "error": "财务数据抓取失败：" + ("; ".join(errs) or "空响应")}
        # 合并进 periods（按报告期）
        for key in ("main", "inc", "cf", "bal"):
            for d, row in (got.get(key) or {}).items():
                p = periods.setdefault(d, {})
                p[key] = row
        # 统一元信息
        for d, p in periods.items():
            m = p.get("main") or {}
            p["type"] = m.get("REPORT_TYPE") or p.get("type")
            p["name"] = m.get("REPORT_DATE_NAME") or p.get("name")
            p["notice"] = _d10(m.get("NOTICE_DATE")) or _d10((p.get("inc") or {}).get("NOTICE_DATE")) or p.get("notice")
            p["update"] = _d10(m.get("UPDATE_DATE")) or p.get("update")
            p["cur"] = m.get("CURRENCY") or p.get("cur") or "CNY"
        mainop = fetch_mainop(secu) if (not old or force or not old.get("mainop")) else old.get("mainop")
        name = ""
        try:
            for d in sorted(periods, reverse=True):
                if (periods[d].get("main") or {}).get("SECURITY_NAME_ABBR"):
                    name = periods[d]["main"]["SECURITY_NAME_ABBR"]
                    break
        except Exception:  # noqa: BLE001
            pass
        store = {"v": 1, "code": ck, "name": name or (old or {}).get("name") or "",
                 "updated": _now(), "source": {"em": {"ok": not errs, "at": _now(), "error": "; ".join(errs)[:200]}},
                 "periods": periods, "mainop": mainop or []}
        save(store)
        return {"ok": True, "code": ck, "periods": len(periods), "error": "; ".join(errs)[:200]}


# ---------------------------------------------------------------- 数值小工具
def _f(v):
    try:
        if v is None:
            return None
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _yoy(a, b):
    """(a/b - 1)*100；b 缺失或 ≤0 → None（不拿负数基数硬算）。"""
    a, b = _f(a), _f(b)
    if a is None or b is None or b <= 0:
        return None
    return round((a / b - 1) * 100, 2)


def _r(v, n=2):
    v = _f(v)
    return None if v is None else round(v, n)


def _dsorted(store, typ=None, n=None, desc=True):
    ds = []
    for d, p in (store.get("periods") or {}).items():
        if typ and (p.get("type") or "") not in typ:
            continue
        ds.append(d)
    ds.sort(reverse=desc)
    return ds[:n] if n else ds


TYPE_CN = {"一季报": "Q1", "中报": "H1", "三季报": "Q3", "年报": "FY"}


def _row_from(p: dict, d: str) -> dict:
    """一期的关键数字（累计口径）。金额单位：元。"""
    m = p.get("main") or {}
    cf = p.get("cf") or {}
    bal = p.get("bal") or {}
    return {
        "d": d, "type": p.get("type"), "tcn": TYPE_CN.get(p.get("type") or "", p.get("type") or ""),
        "notice": p.get("notice"), "update": p.get("update"), "cur": p.get("cur") or "CNY",
        "rev": _f(m.get("TOTALOPERATEREVE")), "rev_yoy": _f(m.get("TOTALOPERATEREVETZ")),
        "np": _f(m.get("PARENTNETPROFIT")), "np_yoy": _f(m.get("PARENTNETPROFITTZ")),
        "kcf": _f(m.get("KCFJCXSYJLR")), "kcf_yoy": _f(m.get("KCFJCXSYJLRTZ")),
        "gross": _f(m.get("XSMLL")), "gross_tb": _f(m.get("XSMLL_TB")),
        "net_margin": _f(m.get("XSJLL")), "roe": _f(m.get("ROEJQ")), "roe_kcf": _f(m.get("ROEKCJQ")),
        "debt_ratio": _f(m.get("ZCFZL")), "cr": _f(m.get("LD")), "qr": _f(m.get("SD")),
        "eps": _f(m.get("EPSJB")), "bps": _f(m.get("BPS")), "ocf_ps": _f(m.get("MGJYXJJE")),
        "ocf": _f(cf.get("NETCASH_OPERATE")), "icf": _f(cf.get("NETCASH_INVEST")),
        "fcf": (None if _f(cf.get("NETCASH_OPERATE")) is None else
                round(_f(cf.get("NETCASH_OPERATE")) - (_f(cf.get("CONSTRUCT_LONG_ASSET")) or 0), 2)),
        "capex": _f(cf.get("CONSTRUCT_LONG_ASSET")),
        "assets": _f(bal.get("TOTAL_ASSETS")), "liab": _f(bal.get("TOTAL_LIABILITIES")),
        "equity": _f(bal.get("TOTAL_EQUITY")), "cash": _f(bal.get("MONETARYFUNDS")),
        "ar": _f(bal.get("ACCOUNTS_RECE")), "inv": _f(bal.get("INVENTORY")),
        "goodwill": _f(bal.get("GOODWILL")), "short_loan": _f(bal.get("SHORT_LOAN")),
        "ca": _f(bal.get("CURRENT_ASSET_BALANCE")), "cl": _f(bal.get("CURRENT_LIAB_BALANCE")),
    }


def _single_quarters(store: dict, n: int = 8) -> list:
    """单季度 = 本期累计 − 上一期累计（同一财年内）；Q1 = 累计。

    返回最近 n 个季度的单季数字（新→旧），含 单季同比（与去年同季单季比）与 环比（与上一季单季比）。
    去年同期/上一季数据缺失时给 None —— 不猜。
    """
    P = store.get("periods") or {}
    out = []
    for d in sorted(P.keys(), reverse=True):
        p = P[d]
        t = p.get("type") or ""
        if t not in TYPE_CN:
            continue
        y = int(d[:4])
        m = int(d[5:7])
        prev = None
        if t == "一季报":
            single = _row_from(p, d)
        else:
            # 找同一财年的上一期
            pd_ = {3: "%d-12-31" % (y - 1), 6: "%d-03-31" % y, 9: "%d-06-30" % y, 12: "%d-09-30" % y}.get(m)
            if not pd_ or pd_ not in P:
                continue
            prev = _row_from(P[pd_], pd_)
            cur = _row_from(p, d)
            single = dict(cur)
            for k in ("rev", "np", "kcf", "ocf"):
                a, b = cur.get(k), prev.get(k)
                single[k] = None if (a is None or b is None) else round(a - b, 2)
        label = "%dQ%d" % (y, {3: 1, 6: 2, 9: 3, 12: 4}[m])
        out.append({"d": d, "label": label, "type": t, "notice": p.get("notice"), "single": True,
                    "rev": single.get("rev"), "np": single.get("np"), "kcf": single.get("kcf"), "ocf": single.get("ocf")})
    # 单季同比 / 环比
    by = {o["label"]: o for o in out}
    for i, o in enumerate(out):
        y = int(o["label"][:4]); q = int(o["label"][-1])
        ly = by.get("%dQ%d" % (y - 1, q))
        if ly and ly.get("rev") is not None and o.get("rev") is not None:
            o["rev_yoy"] = _yoy(o["rev"], ly["rev"])
        if ly and ly.get("np") is not None and o.get("np") is not None:
            o["np_yoy"] = _yoy(o["np"], ly["np"])
        nq = by.get("%dQ%d" % ((y - 1, 4) if q == 1 else (y, q - 1)))
        if nq and nq.get("rev") is not None and o.get("rev") is not None and nq["rev"] > 0:
            o["rev_qoq"] = round((o["rev"] / nq["rev"] - 1) * 100, 2)
        if nq and nq.get("np") is not None and o.get("np") is not None and nq["np"] > 0:
            o["np_qoq"] = round((o["np"] / nq["np"] - 1) * 100, 2)
    return out[:n]


# ---------------------------------------------------------------- 异常变化提示（规则）
def _flags(annual: list, quarters: list, sq: list) -> list:
    out = []
    if not annual:
        return out
    a = annual[0]
    if a.get("rev_yoy") is not None and (a["rev_yoy"] <= -20 or a["rev_yoy"] >= 50):
        out.append({"k": "rev", "level": "warn", "text": "最新年报营业总收入同比 %+.1f%%（变动较大）" % a["rev_yoy"], "d": a["d"]})
    if a.get("np_yoy") is not None and (a["np_yoy"] <= -30 or a["np_yoy"] >= 100):
        out.append({"k": "np", "level": "warn", "text": "最新年报归母净利润同比 %+.1f%%（变动较大）" % a["np_yoy"], "d": a["d"]})
    if a.get("np") not in (None, 0) and a.get("kcf") is not None and a["np"] > 0:
        gap = (a["np"] - a["kcf"]) / abs(a["np"]) * 100
        if gap >= 30:
            out.append({"k": "kcf", "level": "info", "d": a["d"],
                        "text": "归母净利润比扣非净利润多 %.0f%%（含非经常性损益，需看原文里的构成）" % gap})
    if a.get("gross_tb") is not None and abs(a["gross_tb"]) >= 5:
        out.append({"k": "gross", "level": "warn", "text": "毛利率同比变化 %+.1f 个百分点" % a["gross_tb"], "d": a["d"]})
    if a.get("ocf") is not None and a["ocf"] < 0:
        out.append({"k": "ocf", "level": "warn", "text": "最新年报经营活动现金流净额为负（%.2f 亿元）" % (a["ocf"] / 1e8), "d": a["d"]})
    if a.get("np") not in (None, 0) and a.get("ocf") is not None and a["np"] > 0:
        r = a["ocf"] / a["np"]
        if r < 0.5 or r > 3:
            out.append({"k": "cash", "level": "info", "d": a["d"],
                        "text": "经营现金流净额 ÷ 归母净利润 = %.2f（偏低或偏高，值得看现金流表）" % r})
    if a.get("debt_ratio") is not None and a["debt_ratio"] >= 70:
        out.append({"k": "debt", "level": "warn", "text": "资产负债率 %.1f%%（≥70%%）" % a["debt_ratio"], "d": a["d"]})
    if a.get("goodwill") and a.get("equity") and a["equity"] > 0 and a["goodwill"] / a["equity"] * 100 >= 20:
        out.append({"k": "goodwill", "level": "warn", "d": a["d"],
                    "text": "商誉 %.1f 亿元，占所有者权益 %.0f%%" % (a["goodwill"] / 1e8, a["goodwill"] / a["equity"] * 100)})
    # 应收账款增速 vs 营收增速（年报）
    if a.get("ar") is not None and a.get("rev") is not None:
        prev = annual[1] if len(annual) > 1 else None
        if prev and prev.get("ar") and prev.get("rev") and prev["rev"] > 0 and prev["ar"] > 0:
            g_ar = (a["ar"] / prev["ar"] - 1) * 100
            g_rev = (a["rev"] / prev["rev"] - 1) * 100
            if g_ar - g_rev >= 20:
                out.append({"k": "ar", "level": "warn", "d": a["d"],
                            "text": "应收账款同比 +%.0f%%，比营收增速（%+.0f%%）快 %.0f 个百分点" % (g_ar, g_rev, g_ar - g_rev)})
    for x in (sq or [])[:1]:
        if x.get("np") is not None and x.get("np_yoy") is not None and abs(x["np_yoy"]) >= 80:
            out.append({"k": "sq", "level": "info", "d": x["d"],
                        "text": "最近一个单季（%s）归母净利润同比 %+.1f%%（单季波动大，别直接年化）" % (x["label"], x["np_yoy"])})
    return out[:10]


# ---------------------------------------------------------------- 公告 ↔ 报告期
_REPORT_WORDS = {"年报": ("年度报告", "年报"), "中报": ("半年度报告",), "三季报": ("三季度报告", "第三季度报告"),
                 "一季报": ("一季度报告", "第一季度报告")}


def _ann_index(code: str):
    """读 P5 的公告缓存（有就比对；没有返回 {}）。"""
    p = os.path.join(ANN_DIR, code_key(code) + ".json")
    try:
        with open(p, encoding="utf-8") as fh:
            j = json.load(fh)
        return j.get("items") or []
    except Exception:  # noqa: BLE001
        return []


def link_announcements(store: dict) -> int:
    """给每个报告期找「定期报告公告」（按 披露日 ±4 天 + 标题关键词）。返回命中数。"""
    items = _ann_index(store["code"])
    if not items:
        return 0
    hit = 0
    for d, p in (store.get("periods") or {}).items():
        if p.get("ann_id"):
            hit += 1
            continue
        t = p.get("type") or ""
        words = _REPORT_WORDS.get(t)
        if not words or not p.get("notice"):
            continue
        try:
            nd = datetime.strptime(p["notice"], "%Y-%m-%d").date()
        except Exception:  # noqa: BLE001
            continue
        # 同报告期可能匹配到多条（年报/摘要/修订…）：取披露日最近的那条，而不是列表里第一条
        best = None
        for it in items:
            title = it.get("title") or ""
            if not any(w in title for w in words):
                continue
            if "摘要" in title or "审计" in title or "英文" in title:
                continue
            try:
                ad = datetime.strptime((it.get("published_date") or "")[:10], "%Y-%m-%d").date()
            except Exception:  # noqa: BLE001
                continue
            gap = abs((ad - nd).days)
            if gap <= 6 and (best is None or gap < best[0]):
                best = (gap, it)
        if best:
            it = best[1]
            p["ann_id"] = it.get("id")
            p["ann_title"] = it.get("title")
            p["ann_url"] = it.get("page_url") or it.get("url")
            hit += 1
    return hit


# ---------------------------------------------------------------- 组装给前端的 payload
def _age_sec(st: dict):
    try:
        return time.time() - datetime.fromisoformat(st.get("updated") or "").timestamp()
    except (TypeError, ValueError):
        return None


def payload(code: str) -> dict:
    ck = code_key(code)
    st = load(ck)
    if st is None:
        r = refresh(ck)
        st = load(ck)
        if st is None:
            return {"ok": False, "error": r.get("error") or "财务数据暂缺"}
    # 审计修复 #5：读路径检查新鲜度；过期不同步重抓（避免请求线程长时间阻塞），
    # 返回 stale:true 让前端提示，并起一个后台线程刷新（同 code 由 refresh 的锁去重）。
    age = _age_sec(st)
    stale = age is None or age >= FRESH_SEC
    if stale:
        def _bg():
            try:
                refresh(ck)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=_bg, daemon=True).start()
    if link_announcements(st):
        save(st)
    P = st.get("periods") or {}
    annual_dates = _dsorted(st, typ=("年报",), n=5)
    annual = [_row_from(P[d], d) for d in annual_dates]
    q_dates = _dsorted(st, typ=("一季报", "中报", "三季报", "年报"), n=8)
    quarters = [_row_from(P[d], d) for d in q_dates]
    sq = _single_quarters(st, 8)
    latest_date = _dsorted(st, n=1)
    latest = _row_from(P[latest_date[0]], latest_date[0]) if latest_date else None
    # 营收/净利的多年变化：年报序列里的 CAGR（只有首尾都有、且都 >0 才给）
    cagr = None
    if len(annual) >= 2 and annual[-1].get("rev") and annual[0].get("rev") and annual[-1]["rev"] > 0:
        try:
            yrs = int(annual[0]["d"][:4]) - int(annual[-1]["d"][:4])
            if yrs > 0:
                cagr = round(((annual[0]["rev"] / annual[-1]["rev"]) ** (1.0 / yrs) - 1) * 100, 1)
        except Exception:  # noqa: BLE001
            cagr = None
    # 经营结构（主营构成）：最近一期，按类型分组
    mainop = {}
    for x in (st.get("mainop") or []):
        mainop.setdefault(str(x.get("t")), []).append(x)
    mo_latest = None
    if mainop:
        ds = sorted({x.get("d") for v in mainop.values() for x in v if x.get("d")}, reverse=True)
        if ds:
            mo_latest = {"d": ds[0],
                         "by": {k: [x for x in v if x.get("d") == ds[0]] for k, v in mainop.items()}}
    try:
        _sw1, _sw2, _ = _industry_of(ck)
    except Exception:  # noqa: BLE001
        _sw1 = _sw2 = None
    per = []
    for d in _dsorted(st, n=12):
        _p = P[d]
        per.append({"d": d, "type": _p.get("type"), "notice": _p.get("notice"), "update": _p.get("update"),
                    "cur": _p.get("cur"), "ann_title": _p.get("ann_title"), "ann_url": _p.get("ann_url")})
    return {
        "ok": True, "code": ck, "name": st.get("name") or "", "updated": st.get("updated"),
        "stale": bool(stale),
        "industry": {"sw1": _sw1, "sw2": _sw2},
        "periods": per,
        "source": st.get("source") or {},
        "periods_n": len(P), "first_period": (min(P) if P else None),
        "annual": annual, "quarters": quarters, "single_q": sq,
        "latest": latest, "cagr_rev": cagr,
        "flags": _flags(annual, quarters, sq),
        "mainop": mo_latest,
    }


# ---------------------------------------------------------------- 同行比较
def _industry_of(code: str):
    ck = code_key(code)
    c6 = ck[2:]
    for fn in ("industry.json", "sw1_map.json"):
        p = os.path.join(ROOT, "data", fn) if fn == "industry.json" else os.path.join(ROOT, "today", "data", fn)
        try:
            with open(p, encoding="utf-8") as fh:
                j = json.load(fh)
            mp = j.get("map") or j
            v = mp.get(ck) or mp.get(c6)
            if isinstance(v, dict) and v.get("sw1"):
                return v.get("sw1"), v.get("sw2"), mp
            if isinstance(v, str):
                return v, None, mp
        except Exception:  # noqa: BLE001
            continue
    return None, None, {}


PEER_METRICS = [
    ("rev_yoy", "营收同比", "%"), ("np_yoy", "归母净利润同比", "%"), ("gross", "毛利率", "%"),
    ("net_margin", "净利率", "%"), ("roe", "ROE（加权）", "%"), ("ocf_ps", "每股经营现金流", "元"),
    ("debt_ratio", "资产负债率", "%"),
]
PEER_LIMIT = 30


def _peer_snapshot(sw1: str, codes: list[str]) -> dict:
    """拉一个行业里（抽样后）的同行「最新年报」主要指标。缓存 7 天。
    审计修复 #6：per-industry 锁防并发重复抓取；tmp+replace 原子写防读到半截 JSON。"""
    os.makedirs(DATA, exist_ok=True)
    p = os.path.join(DATA, "peer_%s.json" % sw1)

    def _read_cached():
        try:
            with open(p, encoding="utf-8") as fh:
                j = json.load(fh)
            if time.time() - j.get("ts", 0) < PEER_TTL_SEC:
                return j
        except Exception:  # noqa: BLE001
            pass
        return None

    cached = _read_cached()
    if cached is not None:
        return cached
    with _named_lock(_PEER_LOCKS, sw1):
        cached = _read_cached()   # 等锁期间别人可能已经抓完
        if cached is not None:
            return cached
        sample = pick_sample(codes, PEER_LIMIT)
        rows = {}
        from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

        def one(c):
            try:
                secu = _secucode(c)
                data, _ = _fetch_report("RPT_F10_FINANCE_MAINFINADATA", secu, MAIN_KEYS, page_size=8)
                annuals = [x for x in data if x.get("REPORT_TYPE") == "年报"]
                if not annuals:
                    return c, None
                x = annuals[0]
                return c, {"d": _d10(x.get("REPORT_DATE")), "name": (x.get("SECURITY_NAME_ABBR") or ""),
                           "rev_yoy": _f(x.get("TOTALOPERATEREVETZ")), "np_yoy": _f(x.get("PARENTNETPROFITTZ")),
                           "gross": _f(x.get("XSMLL")), "net_margin": _f(x.get("XSJLL")), "roe": _f(x.get("ROEJQ")),
                           "ocf_ps": _f(x.get("MGJYXJJE")), "debt_ratio": _f(x.get("ZCFZL")),
                           "rev": _f(x.get("TOTALOPERATEREVE"))}
            except Exception:  # noqa: BLE001
                return c, None

        with ThreadPoolExecutor(max_workers=6) as ex:
            for c, r in ex.map(one, sample):
                if r:
                    rows[c] = r
        # 报告期众数 + 混期公司数（审计修复 #6：不同公司「最新年报」可能分属两个年度）
        from collections import Counter
        dc = Counter(r.get("d") for r in rows.values() if r.get("d"))
        mode_d = dc.most_common(1)[0][0] if dc else None
        mixed = sum(n for d, n in dc.items() if d != mode_d)
        out = {"sw1": sw1, "ts": time.time(), "at": _now(), "n_total": len(codes), "sample_n": len(rows),
               "sample_codes": list(rows.keys()), "rows": rows,
               "report_date": mode_d, "mixed_periods_n": mixed}
        try:
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(out, fh, ensure_ascii=False)
            os.replace(tmp, p)
        except Exception:  # noqa: BLE001
            pass
        return out


def pick_sample(codes: list[str], limit: int) -> list[str]:
    """行业太大时等距抽样（确定性，不含随机）。"""
    cs = sorted(codes)
    if len(cs) <= limit:
        return cs
    step = len(cs) / float(limit)
    return [cs[int(i * step)] for i in range(limit)]


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def peer_payload(code: str) -> dict:
    ck = code_key(code)
    sw1, sw2, mp = _industry_of(ck)
    if not sw1:
        return {"ok": False, "error": "没有申万一级行业映射（这只股票可能不在 A 股行业映射里）"}
    codes = [k for k, v in mp.items() if isinstance(v, dict) and v.get("sw1") == sw1 and str(k)[:2] in ("sh", "sz")]
    if ck not in codes:
        codes.append(ck)
    snap = _peer_snapshot(sw1, codes)
    rows = snap.get("rows") or {}
    me = rows.get(ck) or {}
    if not me:
        fin = payload(ck)
        a = (fin.get("annual") or [{}])[0]
        me = {"d": a.get("d"), "name": fin.get("name"), "rev_yoy": a.get("rev_yoy"), "np_yoy": a.get("np_yoy"),
              "gross": a.get("gross"), "net_margin": a.get("net_margin"), "roe": a.get("roe"),
              "ocf_ps": a.get("ocf_ps"), "debt_ratio": a.get("debt_ratio"), "rev": a.get("rev")}
    metrics = {}
    for k, lab, unit in PEER_METRICS:
        vals = [_f(r.get(k)) for r in rows.values()]
        vals = [v for v in vals if v is not None]
        mine = _f(me.get(k))
        item = {"label": lab, "unit": unit, "me": mine, "n": len(vals),
                "median": _r(_pct(vals, .5), 2), "p25": _r(_pct(vals, .25), 2), "p75": _r(_pct(vals, .75), 2),
                "min": _r(min(vals), 2) if vals else None, "max": _r(max(vals), 2) if vals else None}
        if mine is not None and len(vals) >= 5:
            item["below_pct"] = round(sum(1 for v in vals if v < mine) / len(vals) * 100)
        metrics[k] = item
    peers = sorted(((c, r) for c, r in rows.items()),
                   key=lambda x: (x[1].get("name") or ""))
    # 报告期取众数（审计修复 #6）；旧缓存没有该字段时现算
    from collections import Counter
    dc = Counter(r.get("d") for r in rows.values() if r.get("d"))
    mode_d = snap.get("report_date") or (dc.most_common(1)[0][0] if dc else None)
    mixed = snap.get("mixed_periods_n")
    if mixed is None:
        mixed = sum(n for d, n in dc.items() if d != mode_d)
    return {"ok": True, "code": ck, "sw1": sw1, "sw2": sw2, "n_total": snap.get("n_total"),
            "sample_n": snap.get("sample_n"), "report_date": mode_d, "mixed_periods_n": mixed,
            "at": snap.get("at"), "metrics": metrics,
            "peers": [{"code": c, "name": r.get("name"), "d": r.get("d"), "rev_yoy": r.get("rev_yoy"),
                       "np_yoy": r.get("np_yoy"), "gross": r.get("gross"), "net_margin": r.get("net_margin"),
                       "roe": r.get("roe"), "ocf_ps": r.get("ocf_ps"), "debt_ratio": r.get("debt_ratio"),
                       "rev": r.get("rev")} for c, r in peers]}


# -*- coding: utf-8 -*-
"""A股图鉴 · A股·今日 —— 一个页面看今天的 A 股：指数 / 涨跌家数 / 行业 / 国家队 ETF 资金。

启动：  项目根 python app.py          →  http://127.0.0.1:8600/home
        （也可 python today/app.py 只跑这个入口）

同一个 Flask 项目的三个功能：
    /home          A股·今日（本文件）
    /stock/        看股（项目根 stock/）
    /compare/      形态对比（项目根 compare/，用 DispatcherMiddleware 挂进来）
    /              → 302 /home

数据来源（全部免费、免 Key）：
  · 指数、全市场个股快照、ETF 行情：新浪财经 hq.sinajs.cn / 行情中心接口
  · ETF 份额（国家队那条线）：上交所「ETF规模」+ 深交所「基金规模」每日公布
  · 申万一级行业：data/sw1_map.json（新浪节点树抓的 代码→行业 映射）

接口：
  GET  /api/today    今天（或最近一个交易日）的全部数据（带缓存）
  POST /api/refresh  强制重抓
"""
from __future__ import annotations

import json
import copy
import threading
import time
from pathlib import Path

import importlib.util
import sys

from flask import Flask, jsonify, make_response, redirect, request
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.serving import run_simple

ROOT = Path(__file__).resolve().parent
# 自举 sys.path：today/ 与项目根都要在（tests / spec 加载方式不一定预先加 today/）。
# 必须在 import etf_flow 等平级模块之前执行。
for _p in (str(ROOT), str(ROOT.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import etf_flow
import insight
import style_pe
import market
import quality
import regime
import vol_regime
import market_history
import index_history
import sw_industry
import index_valuation
from _util import write_json

ROOT = Path(__file__).resolve().parent
import glossary  # noqa: E402  (项目根，统一指标解释)
DATA = ROOT / "data"
CACHE = DATA / "today_cache.json"
TTL = 300.0                      # 缓存 5 分钟

STATE = {"data": None, "building": False, "error": None}
_LOCK = threading.Lock()

app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")


def _data_quality(idx: dict, sl: dict, national: dict) -> dict:
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    rows = idx.get("rows") or []
    expected = {c for c, _ in market.INDEXES}
    got = {r.get("code") for r in rows}
    missing = sorted(expected - got)
    idx_status = "normal" if rows and not missing else ("partial" if rows else "failed")
    idx_mod = quality.module(
        "指数", idx_status, idx.get("date"), now,
        f"{len(rows)}/{len(expected)} 个指数" + (f" · 缺 {','.join(missing)}" if missing else ""),
        expected=len(expected), actual=len(rows), missing=missing, source="新浪 hq.sinajs.cn")

    sl = sl or {}
    st_status = sl.get("status", "failed")
    stock_mod = quality.module(
        "股票快照", st_status, idx.get("date"), sl.get("fetched_at"),
        sl.get("detail") or "",
        expected=sl.get("expected"), actual=sl.get("actual"), complete=bool(sl.get("complete")),
        pages_expected=sl.get("pages_expected"), pages_ok=sl.get("pages_ok"),
        missing_pages=sl.get("missing_pages") or [], duplicates=sl.get("duplicates", 0),
        dropped=sl.get("dropped", 0), source=sl.get("source"))

    etf_mod = dict(national.get("data_status") or {})
    etf_mod.setdefault("name", "ETF 份额")
    etf_mod.setdefault("status", "failed")
    etf_mod.setdefault("label", quality.label(etf_mod["status"]))
    etf_mod.setdefault("data_date", national.get("date"))
    etf_mod.setdefault("fetched_at", now)
    etf_mod.setdefault("detail", national.get("reason") or "")

    modules = {"indexes": idx_mod, "stocks": stock_mod, "etf": etf_mod}
    overall = quality.worst([m.get("status") for m in modules.values()])
    return {"overall": overall, "overall_label": quality.label(overall),
            "checked_at": now, "modules": modules}


def build() -> dict:
    """抓一轮全部数据，返回 today payload。"""
    t0 = time.time()
    idx = market.fetch_indexes()
    asof = idx["date"]
    sl = market.fetch_stock_list()
    breadth = market.compute_breadth(sl["rows"])
    sectors = market.compute_sectors(sl["rows"])
    national = etf_flow.build_panel(asof, n_days=10)
    try:
        from build_share_history import update_latest as _update_share_history
        share_update = _update_share_history()
    except Exception as e:  # noqa: BLE001
        share_update = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    data_quality = _data_quality(idx, sl, national)
    try:
        regime_data = regime.build(asof, breadth, sectors, national)
    except Exception as e:  # noqa: BLE001
        regime_data = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    payload = {
        "ok": True, "asof": asof, "asof_time": idx["time"],
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "took": round(time.time() - t0, 1),
        "indexes": idx["rows"], "breadth": breadth, "sectors": sectors,
        "national": national, "share_update": share_update,
        "data_quality": data_quality, "regime": regime_data, "_ts": time.time(),
    }
    try:
        payload["insight"] = insight.build(payload)
    except Exception as e:  # noqa: BLE001
        payload["insight"] = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    try:
        payload.update(vol_regime.build(regime_data))
        _sync_rotation(regime_data, payload.get("rotation_obs") or {})
    except Exception as e:  # noqa: BLE001
        payload["vol_env"] = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
        payload["rotation_obs"] = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    return payload


def _sync_rotation(regime_data: dict, ro: dict) -> None:
    """把 regime.industry 的 leader / leader_duration 对齐到 P2 研究口径（i_leader_dur）。

    原 `_industry` 的 leader_duration 用「均价 20 日收益 + 日收益 20 日滚动和」，与研究
    （等权复利 IR20、i_leader_dur）约 16% 的日期不一致（还可能为 0）。这里只做数据对齐，
    不动 _industry 的算法；P2 统计 / 卡片都用研究口径。
    """
    if not ro or not ro.get("ok"):
        return
    ind = regime_data.get("industry")
    if isinstance(ind, dict) and ind.get("available"):
        ind["leader"] = ro.get("leader")
        ind["leader_duration"] = ro.get("duration")
        ind["leader_source"] = "research_ir20"


def _read_cache() -> dict | None:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None
    return None


def _kick() -> None:
    with _LOCK:
        if STATE["building"]:
            return
        STATE["building"] = True

    def work():
        try:
            d = build()
            STATE["data"] = d
            STATE["error"] = None
            try:
                write_json(CACHE, d)      # 递归清洗 NaN/inf + tmp/replace 原子写
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            STATE["error"] = f"{type(e).__name__}: {e}"
        finally:
            STATE["building"] = False

    threading.Thread(target=work, daemon=True).start()


@app.get("/")
def index_root():
    """根路径 → 首页（/home）。"""
    return redirect("/home")


def _vt(name: str) -> int:
    try:
        return int((ROOT / "static" / name).stat().st_mtime)
    except OSError:
        return 0


import re as _re  # noqa: E402

_ASSET_RE = _re.compile(r'((?:href|src)=")(/static/[A-Za-z0-9_.\-]+)(")')


def _version_assets(html: str) -> str:
    """给 /static/xxx.css|js 统一加 ?v=<mtime>（改了就即时生效，不吃旧缓存）。"""
    def _rep(m):
        path = m.group(2)
        v = _vt(path.split("/static/", 1)[-1])
        return "%s%s?v=%d%s" % (m.group(1), path, v, m.group(3))
    return _ASSET_RE.sub(_rep, html)


def _guide_inject(html: str) -> str:
    """把统一指标解释（glossary JSON + guide.js）注入页面：替换 <!-- ATLAS_GUIDE -->。"""
    g = json.dumps(glossary.all_dict(), ensure_ascii=False).replace("</", "<\\/")
    js = (ROOT / "static" / "guide.js").read_text(encoding="utf-8")
    block = ("<script>window.ATLAS_GUIDE=" + g + ";</script>\n<script>" + js + "</script>")
    return html.replace("<!-- ATLAS_GUIDE -->", block)


@app.get("/home")
def index():
    """首页：读 index.html 并给 app.css / app.js 加上 mtime 版本号（改了样式立即生效，不吃旧缓存）。"""
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    html = _version_assets(html)
    html = _guide_inject(html)
    r = make_response(html)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/research")
def research():
    """我的研究：自选股 / 个股观察记录 / 历史分析记录（全部读本机 localStorage）。"""
    html = (ROOT / "static" / "research.html").read_text(encoding="utf-8")
    html = _version_assets(html)
    html = _guide_inject(html)
    r = make_response(html)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/watch")
def watch():
    """我的关注（P4）：自选分组 / 自选股列表 / 个股研究记录 —— 数据全在本机 localStorage（atlas-watch.js）。"""
    html = (ROOT / "static" / "watch.html").read_text(encoding="utf-8")
    html = _version_assets(html)
    html = _guide_inject(html)
    r = make_response(html)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/szzs", defaults={"rest": ""})
@app.route("/szzs/", defaults={"rest": ""})
@app.route("/szzs/<path:rest>")
def old_szzs_redirect(rest):
    """旧路径 /szzs/… → /compare/…（兼容之前分享出去的链接）。"""
    return redirect("/compare/" + rest if rest else "/compare/", code=301)


@app.get("/api/today")
def api_today():
    d = STATE["data"]
    if d is None:
        d = _read_cache()
        if d is not None:
            STATE["data"] = d
    if d is None:
        if not STATE["building"]:
            _kick()
        return jsonify({"ok": False, "loading": True, "building": STATE["building"],
                        "error": STATE["error"]})

    age = time.time() - float(d.get("_ts") or 0)
    stale = age > TTL
    if stale and not STATE["building"]:
        _kick()
    # 深拷贝：out 里的 insight/vol_regime/_sync_rotation 会改写嵌套 dict，
    # 浅拷贝会让请求线程改到 STATE["data"] 共享子树（与后台构建线程无锁竞争）。
    out = copy.deepcopy(d)
    if not out.get("insight"):
        try:
            out["insight"] = insight.build(out)
        except Exception as e:  # noqa: BLE001
            out["insight"] = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    if "vol_env" not in out or "rotation_obs" not in out:
        try:
            out.update(vol_regime.build(out.get("regime") or {}))
            _sync_rotation(out.get("regime") or {}, out.get("rotation_obs") or {})
        except Exception as e:  # noqa: BLE001
            out.setdefault("vol_env", {"ok": False, "reason": f"{type(e).__name__}: {e}"})
            out.setdefault("rotation_obs", {"ok": False, "reason": f"{type(e).__name__}: {e}"})
    out["stale"] = stale
    out["building"] = STATE["building"]
    out["error"] = STATE["error"]
    return jsonify(out)


@app.post("/api/refresh")
def api_refresh():
    _kick()
    return jsonify({"started": True, "building": STATE["building"]})


@app.get("/api/health")
def api_health():
    return jsonify({"ok": True, "building": STATE["building"], "error": STATE["error"],
                    "has_data": STATE["data"] is not None or CACHE.exists(),
                    "age_sec": round(time.time() - float((STATE["data"] or {}).get("_ts") or 0), 1)})


_SHARE = {"payload": None, "sig": None}
_SHARE_LOCK = threading.Lock()


def _share_files_sig():
    sig = []
    for name in ("share_hist.csv", "index_hist.csv", "core_close_hist.csv"):
        try:
            st = (DATA / name).stat()
            sig.append((st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append(None)
    return tuple(sig)


def load_share_payload() -> dict:
    """近 5 年核心池 ETF 份额 × 上证指数（日/周/月）—— 读 build_share_history.py 生成的 CSV。

    加锁防并发重复全量读；核心池无历史 → 友好错误；首日净申购 = None（不编造 0）；
    缺收盘价的日子在 missing_price 里标出（金额只按有价部分估算）。
    """
    sig = _share_files_sig()
    if _SHARE["payload"] is not None and _SHARE.get("sig") == sig:
        return _SHARE["payload"]
    with _SHARE_LOCK:
        sig = _share_files_sig()
        if _SHARE["payload"] is not None and _SHARE.get("sig") == sig:
            return _SHARE["payload"]
        out = _load_share_payload_impl(sig)
        return out


def _load_share_payload_impl(sig) -> dict:
    import csv as _csv
    from datetime import date as _date

    sd = DATA / "share_hist.csv"
    if not sd.exists():
        raise FileNotFoundError("还没有 data/share_hist.csv —— 先跑：python build_share_history.py")

    cfg = etf_flow.load_config()
    core = [(x["code"], x.get("alias") or x["code"]) for x in cfg["core_pool"]]
    core_codes = [c for c, _ in core]

    shares: dict[str, dict[str, float]] = {}
    with sd.open(encoding="utf-8") as fh:
        for r in _csv.DictReader(fh):
            shares.setdefault(r["code"], {})[r["date"]] = float(r["shares_wan"])
    idx: dict[str, float] = {}
    with (DATA / "index_hist.csv").open(encoding="utf-8") as fh:
        for r in _csv.DictReader(fh):
            idx[r["date"]] = float(r["close"])
    closes: dict[str, dict[str, float]] = {}
    if (DATA / "core_close_hist.csv").exists():
        with (DATA / "core_close_hist.csv").open(encoding="utf-8") as fh:
            for r in _csv.DictReader(fh):
                closes.setdefault(r["code"], {})[r["date"]] = float(r["close"])

    dates = sorted(idx)
    ok_dates: list[str] = []
    core_arr: list[float] = []
    idx_arr: list[float] = []
    for d in dates:
        vals = [shares.get(c, {}).get(d) for c in core_codes]
        if any(v is None for v in vals):
            continue                              # 有缺口的日子跳过
        ok_dates.append(d)
        core_arr.append(sum(vals) / 1e4)          # 亿份
        idx_arr.append(idx[d])
    if not ok_dates:
        missing_codes = [c for c in core_codes if not shares.get(c)]
        return {"ok": False,
                "error": "核心池 ETF 无可用历史数据（share_hist.csv 里没有覆盖全部核心池的交易日）",
                "missing_codes": missing_codes, "codes": core_codes}
    etf = {c: [shares[c][d] / 1e4 for d in ok_dates] for c in core_codes}

    net: list[float | None] = [None] * len(ok_dates)   # 首日没有前一日 → None，不编造 0
    missing_price: dict[str, list[str]] = {}
    for i in range(1, len(ok_dates)):
        d0, d1 = ok_dates[i - 1], ok_dates[i]
        s = 0.0
        for c in core_codes:
            dw = shares[c][d1] - shares[c][d0]     # 万份
            px = closes.get(c, {}).get(d1)
            if px:
                s += dw * px / 1e4                 # 万份×元 → 万元 → /1e4 → 亿元
            elif dw:
                missing_price.setdefault(d1, []).append(c)   # 缺价漏算要可见
        net[i] = round(s, 1)

    def _agg(period: str) -> dict:
        if period == "d":
            return {"x": ok_dates, "idx": [round(v, 2) for v in idx_arr],
                    "core": [round(v, 1) for v in core_arr],
                    "etf": {c: [round(v, 1) for v in arr] for c, arr in etf.items()},
                    "net": net}
        groups: list[list[int]] = []
        keys: list[str] = []
        for i, d in enumerate(ok_dates):
            if period == "m":
                k = d[:7]
            else:
                y, w, _ = _date.fromisoformat(d).isocalendar()
                k = f"{y}-W{w:02d}"
            if not keys or keys[-1] != k:
                keys.append(k)
                groups.append([])
            groups[-1].append(i)
        x = [ok_dates[g[-1]] for g in groups]
        # 组内净申购求和：None（首日无基准）不计入；整组都 None → None
        nets = []
        for g in groups:
            vals = [net[i] for i in g if net[i] is not None]
            nets.append(round(sum(vals), 1) if vals else None)
        return {"x": x,
                "idx": [round(idx_arr[g[-1]], 2) for g in groups],
                "core": [round(core_arr[g[-1]], 1) for g in groups],
                "etf": {c: [round(arr[g[-1]], 1) for g in groups] for c, arr in etf.items()},
                "net": nets}

    out = {"ok": True, "start": ok_dates[0], "end": ok_dates[-1], "n_days": len(ok_dates),
           "codes": core_codes, "names": {c: n for c, n in core},
           "missing_price": missing_price,
           "periods": {"d": _agg("d"), "w": _agg("w"), "m": _agg("m")}}
    _SHARE["payload"] = out
    _SHARE["sig"] = sig if _share_files_sig() == sig else None
    return out


@app.get("/api/style_pe")
def api_style_pe():
    """市场风格估值（P7）：申万大盘/中盘/小盘/新股 四条的 PE 历史（2000-01-04 起）+ 各窗口分位统计。

    数据源：申万宏源研究 指数分析日报（字段 pe）；本地缓存 today/data/style_pe.json；8h 内不重复抓，?refresh=1 强制。
    """
    try:
        style_pe.refresh(force=(request.args.get("refresh") == "1"))
    except Exception:  # noqa: BLE001
        pass
    p = style_pe.payload()
    r = make_response(jsonify(p))
    r.headers["Cache-Control"] = "no-store"
    return r


# =====================================================================
# P5 · Step 1 新数据层接口（只加，不改旧字段）
# =====================================================================
@app.get("/api/market_history")
def api_market_history():
    """市场温度 / 波动历史（从日线面板复算）+ 今日同口径对照。

    GET /api/market_history[?refresh=1]
    返回：dates[], up_ratio[], up_ratio_ma20[], median_pct[], vol20[], vol20_pctl[],
          limit_up[], limit_down[], panel{}, today{panel,all,match}, thresholds{}, note
    """
    try:
        j = market_history.payload(force=(request.args.get("refresh") == "1"))
    except Exception as e:  # noqa: BLE001
        j = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    r = make_response(jsonify(j))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/index_history")
def api_index_history():
    """9 大指数日线（新浪，最多 1,500 根）；12h 缓存。"""
    try:
        index_history.refresh(force=(request.args.get("refresh") == "1"))
    except Exception:  # noqa: BLE001
        pass
    p = index_history.payload()
    r = make_response(jsonify(p))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/industry_history")
def api_industry_history():
    """申万一级行业指数日线（2023-01-01 起）+ 当日快照；12h 缓存。"""
    try:
        sw_industry.refresh(force=(request.args.get("refresh") == "1"))
    except Exception:  # noqa: BLE001
        pass
    p = sw_industry.payload()
    r = make_response(jsonify(p))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/industry_heat")
def api_industry_heat():
    """行业热力图数据：?mode=today|20d|60d（默认 today）。"""
    mode = (request.args.get("mode") or "today").strip().lower()
    if sw_industry.load() is None:
        try:
            sw_industry.refresh()
        except Exception:  # noqa: BLE001
            pass
    j = sw_industry.heat_payload(mode)
    r = make_response(jsonify(j))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/index_valuation")
def api_index_valuation():
    """7 个宽基指数月度 PE/PB + 分位（乐咕乐股）；24h 缓存。"""
    try:
        index_valuation.refresh(force=(request.args.get("refresh") == "1"))
    except Exception:  # noqa: BLE001
        pass
    p = index_valuation.payload()
    r = make_response(jsonify(p))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/api/share_history")
def api_share_history():
    try:
        return jsonify(load_share_payload())
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 400


_SECTOR = {"sig": None, "sc": None, "code2sw1": None}
_SECTOR_LOCK = threading.Lock()


def _sector_snapshot():
    """stocks_cache + industry.json 的内存缓存（按 mtime/size 签名失效），
    避免每次 /api/sector_stocks 请求都全量读 MB 级 JSON。"""
    sc_path = DATA / "stocks_cache.json"
    ind_path = ROOT.parent / "data" / "industry.json"
    sig = []
    for p in (sc_path, ind_path):
        try:
            st = p.stat()
            sig.append((st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append(None)
    sig = tuple(sig)
    if _SECTOR["sig"] == sig and _SECTOR["sc"] is not None:
        return _SECTOR["sc"], _SECTOR["code2sw1"]
    with _SECTOR_LOCK:
        if _SECTOR["sig"] == sig and _SECTOR["sc"] is not None:
            return _SECTOR["sc"], _SECTOR["code2sw1"]
        sc = json.loads(sc_path.read_text(encoding="utf-8"))
        ind = json.loads(ind_path.read_text(encoding="utf-8"))
        amap = (ind or {}).get("map") or {}
        code2sw1 = {}
        for k, v in amap.items():
            if isinstance(v, dict) and v.get("sw1"):
                code2sw1[str(k)[-6:]] = v["sw1"]
        _SECTOR.update(sig=sig, sc=sc, code2sw1=code2sw1)
        return sc, code2sw1


@app.get("/api/sector_stocks")
def api_sector_stocks():
    """行业排行展开用：某申万一级行业「今日快照」涨幅前 n 只（只读 stocks_cache + industry.json，不抓新数据）。

    返回 {ok, name, n, total, snapshot:{date,time,status}, rows:[{code, code6, name, pct, price, amount_yi}]}
    快照是今天的盘中数（不是收盘价），页面会写明「今日快照 HH:MM」。
    """
    name = (request.args.get("name") or "").strip()
    try:
        n = int(request.args.get("n") or 6)
    except (TypeError, ValueError):
        n = 6
    n = max(1, min(12, n))
    if not name:
        return jsonify({"ok": False, "reason": "缺少行业名"}), 400
    try:
        sc, code2sw1 = _sector_snapshot()
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "reason": "行业数据暂缺：" + str(e)[:80]})
    rows = []
    for r in (sc or {}).get("rows") or []:
        try:
            c6 = str(r.get("code") or "")
            if code2sw1.get(c6) != name:
                continue
            pct = r.get("pct")
            if pct is None:
                continue
            sym = (market._sym(c6) or "")
            if not sym:
                continue                      # 北交所：不在看股 / 我的关注面板里，加了也打不开 → 不列
            rows.append({
                "code": sym, "code6": c6, "name": str(r.get("name") or ""),
                "pct": round(float(pct), 2), "price": r.get("price"),
                "amount_yi": round((r.get("amount") or 0.0) / 1e8, 2),
            })
        except Exception:  # noqa: BLE001
            continue
    rows.sort(key=lambda x: -x["pct"])
    ts = (sc or {}).get("ts")
    snap = {"date": "", "time": "", "status": str((sc or {}).get("status") or "")}
    if ts:
        try:
            snap["date"] = time.strftime("%Y-%m-%d", time.localtime(float(ts)))
            snap["time"] = time.strftime("%H:%M", time.localtime(float(ts)))
        except Exception:  # noqa: BLE001
            pass
    return jsonify({"ok": True, "name": name, "n": len(rows), "total": len(rows),
                    "snapshot": snap, "rows": rows[:n]})


def _mount_compare():
    """把项目根 compare/ 的 Flask app 挂到 /compare/ 下（同一项目的两个功能）。"""
    compare_dir = ROOT.parent / "compare"
    if not (compare_dir / "app.py").exists():
        return None
    if str(compare_dir) not in sys.path:
        sys.path.insert(0, str(compare_dir))
    spec = importlib.util.spec_from_file_location("atlas_compare_app", str(compare_dir / "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:                                   # 让它的面板/检索器在后台先热起来
        threading.Thread(target=getattr(mod, "_warm", lambda: None), daemon=True).start()
    except Exception:  # noqa: BLE001
        pass
    return mod.app


def _mount_stock():
    """把项目根 stock/ 的「看股」Flask app 挂到 /stock/ 下。"""
    stock_dir = ROOT.parent / "stock"
    if not (stock_dir / "app.py").exists():
        return None
    if str(stock_dir) not in sys.path:
        sys.path.insert(0, str(stock_dir))
    spec = importlib.util.spec_from_file_location("atlas_stock_app", str(stock_dir / "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.app


_WEB_APP = None


def _mount_web():
    """P5 Step 2C：v4 新前端成为主入口（同一实例同时挂 /v4 旁路，供 kit/lab 复验）。"""
    global _WEB_APP
    if _WEB_APP is not None:
        return _WEB_APP
    web_dir = ROOT.parent / "web"
    spec = importlib.util.spec_from_file_location("atlas_web_app", str(web_dir / "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _WEB_APP = mod.app
    return _WEB_APP


class _ApiMount:
    """把 /api/* 交回旧 app。

    DispatcherMiddleware 挂 /api 时会把 PATH_INFO 去掉前缀（/api/today → /today），
    而旧 app 的路由自带 /api 前缀；这里把 PATH_INFO 还原，旧路由/口径一行不改。
    """
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        environ["PATH_INFO"] = "/api" + environ.get("PATH_INFO", "")
        sn = environ.get("SCRIPT_NAME", "")
        if sn.endswith("/api"):
            environ["SCRIPT_NAME"] = sn[:-4]
        return self.wsgi_app(environ, start_response)


class _StockMount:
    """Step 3：/stock/ 换成新前端个股页，但 /stock/api/* 仍由旧「看股」app 提供。

    DispatcherMiddleware 挂 /stock 时会剥掉前缀：PATH_INFO=/api/stock 正好匹配旧 app 的
    /api/stock 路由，直接转交即可（旧路由、口径、返回体一行不改）。其余路径把 /stock 补回
    PATH_INFO 并清掉 SCRIPT_NAME，交给 web app 的 /stock/ 路由。
    """
    def __init__(self, legacy, web):
        self.legacy, self.web = legacy, web

    def __call__(self, environ, start_response):
        p = environ.get("PATH_INFO", "")
        if p.startswith("/api/"):
            return self.legacy(environ, start_response)
        environ["PATH_INFO"] = "/stock" + (p if p.startswith("/") else "/" + p)
        sn = environ.get("SCRIPT_NAME", "")
        if sn.endswith("/stock"):
            environ["SCRIPT_NAME"] = sn[:-6]
        return self.web(environ, start_response)


class _CompareMount:
    """Step 3 收尾：/compare/api/* 仍由旧形态 app 提供（一行不改）；其余 /compare/* 301 到新页。

    /compare/about → /data；其余 /compare/* → /research/patterns（保留 query string）。
    形态页剩余能力（回放/档案/更新/CSV/专业模式）已迁移后才启用此 301，避免丢能力。
    """
    def __init__(self, legacy, web):
        self.legacy, self.web = legacy, web

    def __call__(self, environ, start_response):
        p = environ.get("PATH_INFO", "")
        if p.startswith("/api/") or p == "/api":
            return self.legacy(environ, start_response)
        target = "/data" if p in ("/about", "/about/") else "/research/patterns"
        qs = environ.get("QUERY_STRING", "")
        # Location 带上外层前缀：整个应用再被反代挂到子前缀时不丢前缀。
        # DispatcherMiddleware 会把挂载点 "/compare" 追加进 SCRIPT_NAME，先剥掉。
        root = environ.get("SCRIPT_NAME", "")
        if root.endswith("/compare"):
            root = root[:-len("/compare")]
        loc = root + target + ("?" + qs if qs else "")
        start_response("301 Moved Permanently",
                       [("Location", loc), ("Content-Type", "text/plain; charset=utf-8")])
        return [b"moved"]


def make_wsgi():
    """Step 3 收尾路由：默认 = 新前端（/ = 市场首页），/api = 旧数据层，/stock/ = 新个股页，
    /stock/api/* = 旧看股 API，/compare/api/* = 旧形态 API、其余 /compare/* 301 到新形态页，
    /v4 = kit/lab 旁路。旧 Flask app 的路由、API、数据口径完全不动。
    """
    mounts = {}
    compare_legacy = None
    try:
        compare_legacy = _mount_compare()
    except Exception as e:  # noqa: BLE001
        print("[warn] 挂载 形态对比(/compare/) 失败：", e)
        compare_legacy = None
    stock_legacy = None
    try:
        stock_legacy = _mount_stock()
    except Exception as e:  # noqa: BLE001
        print("[warn] 挂载 看股(/stock/) 失败：", e)
    try:
        web = _mount_web()
    except Exception as e:  # noqa: BLE001
        print("[warn] 新前端挂载失败，回退旧首页：", e)
        web = None
    if web is None:
        if stock_legacy is not None:
            mounts["/stock"] = stock_legacy
        if compare_legacy is not None:
            mounts["/compare"] = compare_legacy
        return DispatcherMiddleware(app, mounts) if mounts else app
    if stock_legacy is not None:
        mounts["/stock"] = _StockMount(stock_legacy, web)
    if compare_legacy is not None:
        mounts["/compare"] = _CompareMount(compare_legacy, web)
    mounts["/api"] = _ApiMount(app)
    mounts["/v4"] = web
    return DispatcherMiddleware(web, mounts)


if __name__ == "__main__":
    _kick()                    # 启动就在后台抓一份
    print("A股图鉴 · A股·今日  →  http://127.0.0.1:8600/home")
    print("A股图鉴 · 看股     →  http://127.0.0.1:8600/stock/")
    print("A股图鉴 · 形态对比 →  http://127.0.0.1:8600/compare/")
    run_simple("127.0.0.1", 8600, make_wsgi(), threaded=True)

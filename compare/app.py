# -*- coding: utf-8 -*-
"""A股图鉴 · 形态对比 —— Flask 功能模块。

推荐：项目根 python app.py            →  http://127.0.0.1:8600/compare/
单独跑：python compare/app.py         →  http://127.0.0.1:8600/

接口：
  GET /                  页面
  GET /api/stocks        股票清单（当前周期）
  GET /api/overview      一只股票的全历史（画选区间图用）
  GET /api/analog        形态相似检索 + 风险参考
  GET /api/trend         紫线 + 80% 区间带
"""
from __future__ import annotations

import json
import os
import sys
import traceback
import time

import numpy as np
from flask import Flask, jsonify, make_response, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ssim import config, path as path_mod, risk as risk_mod  # noqa: E402
from ssim import combined  # noqa: E402
from ssim import industry as industry_mod  # noqa: E402
from ssim import mtf as mtf_mod  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402
from ssim import replay as replay_mod  # noqa: E402
from ssim.analog import searcher  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="")


def _guide_inject(html: str) -> str:
    """注入统一指标解释（glossary JSON + today/static/guide.js）。"""
    try:
        import glossary  # noqa: PLC0415
        g = json.dumps(glossary.all_dict(), ensure_ascii=False).replace("</", "<\\/")
        with open(os.path.join(ROOT, "today", "static", "guide.js"), encoding="utf-8") as fh:
            js = fh.read()
        return html.replace("<!-- ATLAS_GUIDE -->",
                            "<script>window.ATLAS_GUIDE=" + g + ";</script>\n<script>" + js + "</script>")
    except Exception:  # noqa: BLE001
        return html

import threading  # noqa: E402

UPD = {"running": False, "ok": None, "msg": "", "changed": None, "code": None,
       "mode": None, "percent": None, "detail": "", "phase": "",
       "done": 0, "total": 0, "ok_count": 0, "fail_count": 0,
       "started_at": None, "finished_at": None, "job_id": 0, "market": None}
_UPD_LOCK = threading.Lock()
_UPD_SEQ = 0


def _upd_snapshot() -> dict:
    """给前端/接口用的更新状态快照（补上已用时）。"""
    st = dict(UPD)
    start = st.get("started_at")
    end = st.get("finished_at") if not st.get("running") else time.time()
    st["elapsed_sec"] = round(max(0.0, end - start), 1) if start and end else None
    return st


def _upd_start(**kw) -> None:
    """在持有 _UPD_LOCK 时开启一轮新任务。"""
    global _UPD_SEQ
    _UPD_SEQ += 1
    UPD.update(running=True, ok=None, msg="", changed=None, code=None, mode=None,
               percent=None, detail="", phase="", done=0, total=0, ok_count=0,
               fail_count=0, started_at=time.time(), finished_at=None, job_id=_UPD_SEQ,
               market=None)
    UPD.update(kw)


def _period() -> str:
    p = (request.args.get("period") or "w").strip()
    if p not in config.PERIODS:
        raise ValueError("period 只能是 d / w / m")
    return p


def _arg_int(name: str, default=None, lo: int | None = None,
             hi: int | None = None) -> int:
    """整型参数校验：非数字 / 越界一律 ValueError（中文提示 → 400）。"""
    raw = request.args.get(name)
    if raw is None or str(raw).strip() == "":
        if default is None:
            raise ValueError("缺少参数 %s" % name)
        v = int(default)
    else:
        try:
            v = int(str(raw).strip())
        except (TypeError, ValueError):
            raise ValueError("参数 %s 必须是整数" % name) from None
    if lo is not None and v < lo:
        raise ValueError("参数 %s 不能小于 %d" % (name, lo))
    if hi is not None and v > hi:
        raise ValueError("参数 %s 不能大于 %d" % (name, hi))
    return v


def _market_arg(default: str = "cn", allow_all: bool = False) -> str:
    """market 白名单（与 /api/update_all 一致，防拼进文件名）。"""
    m = (request.args.get("market") or default).strip()
    allowed = ("cn", "us", "all") if allow_all else ("cn", "us")
    if m not in allowed:
        raise ValueError("market 只能是 %s" % " / ".join(allowed))
    return m


def _err(e: Exception):
    """用户输入错误 → 400 + 中文提示；其它异常 → 500 + 通用消息（详情进日志，不回显内部路径）。"""
    if isinstance(e, (ValueError, KeyError)):
        return jsonify({"error": str(e)}), 400
    app.logger.error("API %s 内部错误：\n%s", request.full_path,
                     "".join(traceback.format_exception(e)))
    return jsonify({"error": "内部错误，请稍后再试（详情见服务端日志）"}), 500


def _num(v: float, nd: int = 2):
    try:
        f = float(v)
    except Exception:
        return None
    return round(f, nd) if np.isfinite(f) else None


@app.get("/")
def index():
    fp = os.path.join(HERE, "static", "index.html")
    with open(fp, encoding="utf-8") as fh:
        html = fh.read()

    def vt(name):
        try:
            return int(os.path.getmtime(os.path.join(HERE, "static", name)))
        except OSError:
            return 0

    v_js, v_css = vt("app.js"), vt("app.css")
    stamp = time.strftime("%m-%d %H:%M", time.localtime(max(v_js, v_css)))
    html = html.replace('href="/app.css"', 'href="/app.css?v=%d"' % v_css)
    html = html.replace('src="/app.js"', 'src="/app.js?v=%d"' % v_js)
    html = html.replace("__BUILD__", "构建 %s" % stamp)
    # 单端口挂载（/szzs/）时，把页面里的绝对路径都带上 script_root 前缀
    root = request.script_root or ""
    if root:
        html = html.replace('href="/app.css', 'href="%s/app.css' % root)
        html = html.replace('src="/app.js', 'src="%s/app.js' % root)
        html = html.replace('href="/about"', 'href="%s/about"' % root)
    html = _guide_inject(html)
    r = make_response(html)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.after_request
def _no_cache(resp):
    p = request.path
    if p.startswith("/api/") or p in ("/", "/about") or p.endswith((".js", ".css", ".html")):
        resp.headers["Cache-Control"] = "no-store, max-age=0, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers.pop("ETag", None)
    return resp


@app.get("/about")
def about():
    """方法与验证：把 docs/method.md + docs/validation.md 渲染成一页。"""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from docview import md_to_html

    def _doc(name):
        fp = os.path.join(ROOT, "docs", name)
        try:
            with open(fp, encoding="utf-8") as fh:
                return md_to_html(fh.read())
        except OSError:
            return "<p>（docs/%s 缺失）</p>" % name

    root = request.script_root or ""
    head = ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='theme-color' content='#f1ece0'>"
            "<meta name='color-scheme' content='light'>"
            "<script>(function(){try{if(localStorage.getItem('atlas-theme')==='dark'){"
            "var d=document.documentElement;d.setAttribute('data-theme','dark');"
            "var m=document.querySelector('meta[name=color-scheme]');if(m)m.setAttribute('content','dark');"
            "var c=document.querySelector('meta[name=theme-color]');if(c)c.setAttribute('content','#101214');"
            "}}catch(e){}})();</script>"
            "<title>方法与验证 · A股图鉴</title>"
            "<!-- ATLAS_GUIDE -->"
            "<link rel='icon' href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='4' fill='%23b23a24'/%3E%3Ctext x='32' y='46' font-size='42' font-family='serif' font-weight='700' text-anchor='middle' fill='%23fbf6e9'%3E%E9%89%B4%3C/text%3E%3C/svg%3E\">"
            "<link rel='stylesheet' href='" + root + "/app.css'></head><body class='doc-body'>"
            "<header class='topbar'><div class='wrap topbar-in'><div class='topbar-left'>"
            "<a class='brandmark' href='/home' aria-label='A股图鉴 · 首页'><span>鉴</span></a>"
            "<a class='brandword' href='/home'>A股图鉴</a>"
            "<nav class='topnav'><a href='/home'>A股·今日</a>"
            "<a href='/stock/'>看股</a>"
            "<a href='" + root + "/' class='on' aria-current='page'>形态对比</a>"
            "<a href='/watch'>我的关注</a>"
            "<a href='/research'>我的研究</a></nav></div>"
            "<div class='topbar-right'><button id='proToggle' class='theme-toggle pro-toggle' type='button' "
            "title='专业模式：显示统计口径与验证'>专业模式</button>"
            "<button id='themeToggle' class='theme-toggle' type='button' "
            "title='切换 纸本浅色 / 夜版 主题' aria-label='切换主题'>☀ 白色</button>"
            "<a class='toplink' href='" + root + "/'>&larr; 返回对照</a></div>"
            "</div></header>"
            "<main class='doc-shell'><header class='doc-hero'><p class='eyebrow'>METHODOLOGY &amp; VALIDATION</p>"
            "<h1>方法与验证</h1><p class='doc-lede'>两页文档合并渲染：方法（怎么算）+ 验证（准不准）。"
            "内容来自 <code>docs/method.md</code> 与 <code>docs/validation.md</code>。</p></header>"
            "<article class='doc'>")
    page = head + _doc("method.md") + "<hr>" + _doc("validation.md") + "</article>"
    page += ("<p class='doc-foot'>文档为本地渲染；数据更新后请重跑 "
             "<code>scripts/report_validation.py</code> 刷新验证报告。</p></main>"
             "<script>(function(){var r=document.documentElement,b=document.getElementById('themeToggle');"
             "if(!b)return;function l(){var x=r.getAttribute('data-theme')==='dark';"
             "b.textContent=x?'☀ 白色':'☾ 深色';b.setAttribute('aria-pressed',x?'true':'false');}"
             "l();b.addEventListener('click',function(){var n=r.getAttribute('data-theme')==='dark'?'light':'dark';"
             "try{localStorage.setItem('atlas-theme',n);}catch(e){}"
             "if(n==='dark')r.setAttribute('data-theme','dark');else r.removeAttribute('data-theme');"
             "location.reload();});})();</script></body></html>")
    page = _guide_inject(page)
    r = make_response(page)
    r.headers["Content-Type"] = "text/html; charset=utf-8"
    return r


@app.get("/api/stocks")
def api_stocks():
    try:
        period = _period()
        stocks: list[dict] = []
        counts: dict[str, int] = {}
        last = ""
        for mk in ("cn", "us"):
            try:
                p = panel_mod.load(period, mk)
            except Exception:  # noqa: BLE001
                continue
            counts[mk] = len(p.codes)
            last = max(last, p.dates[-1])
            stocks.extend({"code": c, "name": n, "market": mk}
                          for c, n in zip(p.codes, p.names))
        if not stocks:
            raise FileNotFoundError("还没有任何市场面板")
        return jsonify({"period": period, "last": last, "counts": counts, "stocks": stocks})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.get("/api/overview")
def api_overview():
    try:
        period = _period()
        code = (request.args.get("code") or "").strip()
        market = combined.market_of(code)
        p = panel_mod.load(period, market)
        j = p.pos.get(code)
        if j is None:
            return jsonify({"error": "没有这只股票：%s" % code}), 404

        def col(a):
            return [_num(v) for v in a[:, j]]

        return jsonify({
            "period": period, "unit": config.UNIT[period],
            "period_cn": config.PERIOD_CN[period],
            "code": code, "name": p.names[j], "market": market,
            "currency": "USD" if market == "us" else "CNY",
            "dates": p.dates, "o": col(p.O), "h": col(p.H), "l": col(p.L),
            "c": col(p.C), "v": col(p.V),
            "T": p.T, "last": p.dates[-1],
            "partial_last": getattr(p, "partial_last", False),
            "defaultL": config.DEFAULT_L[period],
            "defaultH": config.DEFAULT_H[period],
            "horizons": config.HORIZONS[period],
            "price": _num(p.C[-1, j]),
        })
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.get("/api/analog")
def api_analog():
    try:
        period = _period()
        code = (request.args.get("code") or "").strip()
        i0 = _arg_int("i0", default=0, lo=0)
        i1 = _arg_int("i1", default=0, lo=0)
        H = _arg_int("H", default=config.DEFAULT_H[period], lo=1, hi=500)
        L = i1 - i0 + 1
        if L < 5:
            raise ValueError("区间至少要 5 根")
        if L > 1000:
            raise ValueError("区间最长 1000 根")
        market = combined.market_of(code)
        sr = combined.search(period, code, i1, L, H, top=10)
        rk = risk_mod.risk(period, code, i1, H, market=market)
        mt = mtf_mod.mtf(period, code, i1, market=market)
        ind = industry_mod.strength(period, code, i1, H, market=market)
        out = dict(sr)
        out.pop("kept", None)
        out["risk"] = rk
        out["mtf"] = mt
        out["industry"] = ind
        try:
            out["scan"] = combined.scan(period, code, i1, L, top=15)
        except Exception:
            out["scan"] = []
        out["i0"], out["i1"], out["L"], out["H"] = i0, i1, L, H
        out["market"] = market
        return jsonify(out)
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.get("/api/trend")
def api_trend():
    try:
        period = _period()
        code = (request.args.get("code") or "").strip()
        i1 = _arg_int("i1", default=0, lo=0)
        L = _arg_int("L", default=0, lo=1, hi=1000)
        H = _arg_int("H", default=config.DEFAULT_H[period], lo=1, hi=500)
        market = combined.market_of(code)
        kept = combined.kept_refs(period, code, i1, L, H, k=30)
        b = path_mod.band(period, code, i1, H, market=market)
        pa = path_mod.path(period, code, i1, L, H, market=market, kept_refs=kept)
        return jsonify({"band": b, "path": pa})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.get("/api/replay")
def api_replay():
    """回放：把时钟拨回 back 期，当时那条紫线 + 80% 区间 vs 后来实际。"""
    try:
        period = _period()
        code = (request.args.get("code") or "").strip()
        i1 = _arg_int("i1", default=0, lo=0)
        back = _arg_int("back", default=0, lo=1)
        H = _arg_int("H", default=config.DEFAULT_H[period], lo=1, hi=500)
        L = _arg_int("L", default=config.DEFAULT_L[period], lo=1, hi=1000)
        market = combined.market_of(code)
        kept = None
        try:
            i0 = i1 - back
            if back >= 1 and i0 >= 0:
                kept = combined.kept_refs(period, code, i0, L, H, k=30)
        except Exception:  # noqa: BLE001
            kept = None
        return jsonify(replay_mod.replay(period, code, i1, back, H=H, L=L,
                                         market=market, kept_refs=kept))
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.get("/api/track")
def api_track():
    """回放汇总（误差追踪）：该档位过去 n 次回放的平均紫线误差 / 平线误差 / 区间命中率。"""
    try:
        period = _period()
        H = _arg_int("H", default=config.DEFAULT_H[period], lo=1, hi=500)
        market = _market_arg()
        fp = config.DATA / ("track.json" if market == "cn" else f"track_{market}.json")
        if not fp.exists():
            return jsonify({"available": False,
                            "reason": "还没生成 %s（跑 scripts/build_track.py）" % fp.name})
        j = json.loads(fp.read_text(encoding="utf-8"))
        v = (j.get("by_period", {}).get(period) or {}).get(str(H))
        if not v or not v.get("n"):
            return jsonify({"available": False, "reason": "这个档位还没汇总"})
        rows = v.get("rows") or []
        v = {k: val for k, val in v.items() if k != "rows"}
        v["available"] = True
        v["generated_at"] = j.get("generated_at")
        if request.args.get("details"):
            v["rows"] = rows
        return jsonify(v)
    except Exception as e:  # noqa: BLE001
        return _err(e)


@app.post("/api/update")
def api_update():
    """核对当前这一只股票的最新日线（后台线程）。有新 K 线才写回并重建面板。"""
    code = (request.args.get("code") or "").strip()
    if not code:
        return jsonify({"error": "缺少 code"}), 400
    market = combined.market_of(code)
    with _UPD_LOCK:
        if UPD["running"]:
            msg = "正在更新全市场，完成后可核对单只" if UPD["mode"] == "all" else "已经在核对中"
            return jsonify({"error": msg, "busy": True, "status": _upd_snapshot()}), 409
        _upd_start(mode="one", msg="正在核对…", code=code, phase="one",
                   detail="只抓当前这一只最新日线", market=market)

    def work():
        try:
            if market == "us":
                from ssim import update_us as update_mod
            else:
                from ssim import update as update_mod
            res = update_mod.fetch_and_update(code)
            UPD["changed"] = bool(res["changed"])
            if res["changed"]:
                UPD["msg"] = ("有新数据：+%d 根，已重建面板" % res["n_new"]) if res["n_new"] > 0 \
                    else "复权数据有变化，已重建面板"
            else:
                UPD["msg"] = "没有新 K 线"
            UPD["phase"] = "done"
            if res["changed"]:
                # 面板 / σ / Searcher 全是进程内缓存，重建后必须清掉
                panel_mod.load.cache_clear()
                risk_mod._lc_sigma.cache_clear()
                searcher.cache_clear()
            UPD["ok"] = True
        except Exception as e:  # noqa: BLE001
            UPD["ok"] = False
            UPD["phase"] = "error"
            UPD["msg"] = "失败：%s" % e
        finally:
            UPD["running"] = False
            UPD["finished_at"] = time.time()

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"started": True, "code": code})


@app.post("/api/update_all")
def api_update_all():
    """更新全市场数据（后台线程，约 4 分钟）：重抓全部日线 → 重建面板 → 清缓存。"""
    market = (request.args.get("market") or "cn").strip()
    if market not in ("cn", "us"):
        return jsonify({"error": "market 只能是 cn / us"}), 400
    with _UPD_LOCK:
        if UPD["running"]:
            # 已有任务在跑：不报错，直接返回当前状态，前端据此接上进度条
            return jsonify({"started": False, "already": True, "status": _upd_snapshot()})
        _upd_start(mode="all", msg="正在更新全市场…", percent=0, phase="universe",
                   detail="抓取股票清单…", market=market)
        snapshot = _upd_snapshot()

    def work():
        try:
            if market == "us":
                from ssim import update_us as update_mod
            else:
                from ssim import update as update_mod

            def cb(i, n, ok, fail, secs):
                UPD.update(
                    phase="fetch",
                    percent=round(i / max(1, n) * 100, 1),
                    done=i, total=n, ok_count=ok, fail_count=fail,
                    detail=f"{i}/{n} 只（ok={ok} fail={fail}，{secs:.0f}s）",
                )

            res = update_mod.fetch_all(progress=cb)
            UPD.update(
                phase="panel", percent=100.0,
                done=res.get("total", UPD.get("done", 0)),
                total=res.get("total", UPD.get("total", 0)),
                ok_count=res.get("ok", UPD.get("ok_count", 0)),
                fail_count=res.get("fail", UPD.get("fail_count", 0)),
                detail="抓取完成，正在重建日 / 周 / 月面板…",
            )
            panel_mod.build_all(verbose=False, market=market)
            UPD.update(phase="cache", detail="清理旧缓存…")
            panel_mod.load.cache_clear()
            risk_mod._lc_sigma.cache_clear()
            searcher.cache_clear()
            UPD["changed"] = True
            UPD["ok"] = True
            UPD["phase"] = "done"
            UPD["percent"] = 100.0
            UPD["msg"] = ("全市场更新完成：ok=%d fail=%d，%s 秒" %
                          (res["ok"], res["fail"], res["secs"]))
        except Exception as e:  # noqa: BLE001
            UPD["ok"] = False
            UPD["phase"] = "error"
            UPD["msg"] = "全市场更新失败：%s" % e
        finally:
            UPD["running"] = False
            UPD["finished_at"] = time.time()

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"started": True, "status": snapshot})


@app.get("/api/update/status")
def api_update_status():
    resp = jsonify(_upd_snapshot())
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/health")
def api_health():
    """数据/标定自检：一眼看数据到哪天、面板多大、标定和汇总在不在。"""
    try:
        market = _market_arg(allow_all=True)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    out = {"ok": True, "last": None, "T": 0, "N": 0,
           "band_z": 0, "track": False, "industry": False, "markets": {}}
    try:
        if market == "all":
            ps = []
            for mk in ("cn", "us"):
                try:
                    ps.append((mk, panel_mod.load("w", mk)))
                except Exception:  # noqa: BLE001
                    continue
            if not ps:
                raise FileNotFoundError("还没有任何市场面板")
            pcn = panel_mod.load("w", "cn")
            out.update(last=max(p.dates[-1] for _, p in ps), T=pcn.T,
                       N=sum(p.N for _, p in ps),
                       markets={mk: {"N": p.N, "T": p.T, "last": p.dates[-1]} for mk, p in ps})
        else:
            p = panel_mod.load("w", market)
            out.update(last=p.dates[-1], T=p.T, N=p.N,
                       markets={market: {"N": p.N, "T": p.T, "last": p.dates[-1]}})
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["error"] = "面板暂不可用（详情见服务端日志）" if not isinstance(e, ValueError) else str(e)
        if not isinstance(e, ValueError):
            app.logger.error("api_health 内部错误：%s", e)
    out["band_z"] = len(list(config.DATA.glob("band_z_*.json")))
    out["track"] = (config.DATA / "track.json").exists()
    out["industry"] = (config.DATA / "industry.json").exists()
    try:
        if market == "all":
            files = [panel_mod.panel_path("w", mk) for mk in ("cn", "us")]
            files = [f for f in files if f.exists()]
            mt = max(f.stat().st_mtime for f in files)
        else:
            mt = panel_mod.panel_path("w", market).stat().st_mtime
        out["panel_mtime"] = time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(mt))
    except OSError:
        pass
    return jsonify(out)


def _warm():
    """启动预热：把面板 / 检索器 / 标定都在后台加载好，首个请求就不用等。"""
    try:
        for mk in ("cn", "us"):
            try:
                for per in config.PERIODS:
                    panel_mod.load(per, mk)
                    searcher(per, mk)
                for per in config.PERIODS:
                    for H in config.HORIZONS[per]:
                        path_mod.z_table(per, H, mk)
            except Exception:  # noqa: BLE001
                continue
    except Exception:
        pass


if __name__ == "__main__":
    threading.Thread(target=_warm, daemon=True).start()
    app.run(host="127.0.0.1", port=8600, threaded=True)

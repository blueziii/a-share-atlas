# -*- coding: utf-8 -*-
"""A股图鉴 · v4 新前端（Step 2A/2B 地基，独立 Flask app，零构建、零外链）。

独立运行：  python web/app.py            → http://127.0.0.1:8611/kit
挂载运行：  项目根 python app.py 时由 today/app.py 的 make_wsgi() 挂到 /v4
            → http://127.0.0.1:8600/v4/kit

独立性约定（验收点 1）：
  · 本 app 的模板只在 web/templates，样式/脚本只在 web/assets；
  · 不加载、不引用 today/static | stock/static | compare/static 的任何文件；
  · 旧 Flask app 的路由 / API / 数据口径完全不动，只多一个 /v4 挂载。
"""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory
from werkzeug.serving import run_simple

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"

# glossary 全量注入（Step 5）：根目录 glossary.py 的 33 词条供 shell 气泡与 /data 页使用
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))
import glossary  # noqa: E402
import json as _json  # noqa: E402
GLOSSARY_JSON = _json.dumps(glossary.all_dict(), ensure_ascii=False)

app = Flask(__name__, template_folder=str(HERE / "templates"))
app.jinja_env.auto_reload = True   # 开发期改模板即时生效（零构建，不依赖 debug 模式）


def asset(name: str) -> str:
    """资源 URL：挂载在 /v4 时自动带前缀；独立运行时不带。"""
    return request.script_root + "/a/" + name


def url(path: str) -> str:
    return request.script_root + (path if path.startswith("/") else "/" + path)


app.jinja_env.globals.update(asset=asset, url=url, glossary_json=GLOSSARY_JSON)


@app.get("/a/<path:name>")
def static_asset(name: str):
    resp = send_from_directory(str(ASSETS), name)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
def home():
    """Step 2C：v4 新前端成为主入口，/ 就是真正的市场首页。"""
    return render_template("market.html", page="market", crumb="市场",
                           page_name="今日全景", api_base="")


@app.get("/stock/")
def stock():
    """Step 3 第 1 页：个股交易台（真实数据来自 /stock/api/*，由主入口挂载提供）。"""
    return render_template("stock.html", page="stock", crumb="个股",
                           page_name="交易台", api_base="/stock/api")


@app.get("/research/valuation")
def valuation():
    """Step 3 第 2 页：指数估值研究（真实数据来自新数据层 /api/index_valuation）。"""
    return render_template("valuation.html", page="valuation", crumb="研究 / 指数估值",
                           page_name="估值研究", api_base="")


@app.get("/research/industry")
def industry():
    """Step 3 第 3 页：行业研究（申万一级行业指数 + 个股等权口径分列）。"""
    return render_template("industry.html", page="industry", crumb="研究 / 行业",
                           page_name="行业研究", api_base="",
                           sw=request.args.get("sw", "").strip())


@app.get("/research/flow")
def flow():
    """Step 3 第 4 页：资金研究（ETF 份额 / 估算净申购 / 分组结构 / 观察池）。"""
    return render_template("flow.html", page="flow", crumb="研究 / 资金",
                           page_name="资金研究", api_base="")


@app.get("/research/patterns")
def patterns():
    """Step 3 第 5 页：历史走势研究（原形态对比核心研究台）。

    旧 /compare/ 仍保留全部能力（回放 / 研究档案 / 数据更新 / CSV），
    待这些能力迁移完成后再做 301；本轮不接管旧路由，避免丢能力。
    """
    return render_template("patterns.html", page="patterns", crumb="研究 / 历史走势",
                           page_name="历史走势研究", api_base="/compare/api",
                           q_code=request.args.get("code", "").strip(),
                           q_period=request.args.get("period", "w").strip(),
                           q_i1=request.args.get("i1", "").strip(),
                           q_l=request.args.get("L", "").strip(),
                           q_h=request.args.get("H", "").strip())


@app.get("/research/regimes")
def regimes():
    """Step 3 收尾：市场历史阶段对比（描述性，只给已实现波动/广度，不给概率）。"""
    return render_template("regimes.html", page="regimes", crumb="研究 / 阶段对比",
                           page_name="历史阶段对比", api_base="")


@app.get("/watch/")
@app.get("/watch")
def watch():
    """Step 4：自选（分组/列表/记录/公告/档案/备份 + atlas3_* 迁移）。"""
    return render_template("watch.html", page="watch", crumb="自选",
                           page_name="我的自选", api_base="/stock/api")


@app.get("/data/")
@app.get("/data")
def data_page():
    """Step 5：数据与说明（来源/质量/口径/glossary/验证/缺口/变更记录）。"""
    return render_template("data.html", page="data", crumb="数据与说明",
                           page_name="数据与说明", api_base="")


@app.get("/research/")
@app.get("/research")
def research_index():
    """研究中心首页：当前已落地估值页，其余子页待 Step 3 后续逐页重建。"""
    return redirect(url("/research/valuation"), code=301)


@app.get("/kit")
def kit():
    return render_template("kit.html", page="kit", crumb="前端地基",
                           page_name="组件陈列室", api_base="")


@app.get("/lab")
def lab():
    return render_template("lab.html", page="lab", crumb="前端地基",
                           page_name="真实数据复用", api_base="")


@app.get("/health")
def health():
    return jsonify({"ok": True, "app": "atlas-v4-web", "stage": "step3-patterns",
                    "prefix": request.script_root, "home": "/",
                    "pages": ["market", "stock", "valuation", "industry", "flow", "patterns", "kit", "lab"],
                    "charts": ["line", "bars", "spark", "treemap", "bump", "kline"]})


# 旧 URL → 新路由的 301 映射（05 §2；Step 3 逐页落地后把占位目标换成真实页面）
_REDIRECTS = {
    "/home": "/",                 # 旧首页 → 新市场首页
    "/index.html": "/",
    "/market.html": "/",
    "/research": "/research/valuation",  # 旧「我的研究」→ 研究中心估值页（静态路由优先）
    "/watch": "/",                # 旧「我的关注」→ 占位到新首页
    "/compare/about": "/data",   # 旧形态对比说明 → 数据与说明（也由 _CompareMount 301）
    "/szzs": "/research/patterns",  # 旧形态对比短链 → 新形态页
}


@app.get("/<path:rest>")
def legacy_redirect(rest: str):
    if rest.startswith("szzs/"):        # 旧形态对比短链（含子路径）→ 新形态页
        return redirect(url("/research/patterns"), code=301)
    target = _REDIRECTS.get("/" + rest)
    if not target:
        return jsonify({"ok": False, "error": "not found", "path": "/" + rest}), 404
    return redirect(url(target), code=301)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    print("A股图鉴 · v4 前端地基  →  http://127.0.0.1:8611/kit")
    run_simple("127.0.0.1", 8611, app, threaded=True)

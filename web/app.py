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

app = Flask(__name__, template_folder=str(HERE / "templates"))


def asset(name: str) -> str:
    """资源 URL：挂载在 /v4 时自动带前缀；独立运行时不带。"""
    return request.script_root + "/a/" + name


def url(path: str) -> str:
    return request.script_root + (path if path.startswith("/") else "/" + path)


app.jinja_env.globals.update(asset=asset, url=url)


@app.get("/a/<path:name>")
def static_asset(name: str):
    resp = send_from_directory(str(ASSETS), name)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
def home():
    # Step 2C 才会在这里建「市场首页」；地基阶段指向组件验收页，不冒充市场页。
    return redirect(url("/kit"), code=302)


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
    return jsonify({"ok": True, "app": "atlas-v4-web", "stage": "step2a-2b",
                    "prefix": request.script_root,
                    "charts": ["line", "bars", "spark", "treemap", "bump", "kline"]})


# 旧 URL → 新路由的 301 映射（地基阶段先注册，Step 2C/3 逐页落地）
_REDIRECTS = {"/home": "/", "/compare/about": "/lab", "/research": "/lab"}


@app.get("/<path:rest>")
def legacy_redirect(rest: str):
    target = _REDIRECTS.get("/" + rest)
    if not target:
        return jsonify({"ok": False, "error": "not found", "path": "/" + rest}), 404
    return redirect(url(target), code=301)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    print("A股图鉴 · v4 前端地基  →  http://127.0.0.1:8611/kit")
    run_simple("127.0.0.1", 8611, app, threaded=True)

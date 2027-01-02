# -*- coding: utf-8 -*-
"""A股图鉴 · A-SHARE ATLAS — 单一项目入口。

    python app.py  →  http://127.0.0.1:8600/
        /          v4 市场首页（P5 Step 2C 起为主入口；旧 /home 301 → /）
        /api/*     旧数据层（P5 Step 1 新 API 也在这里）
        /stock/    v4 个股交易台（P5 Step 3 第 1 页；/stock/api/* 仍由旧看股 app 提供）
        /research/valuation  v4 指数估值研究（P5 Step 3 第 2 页；/research 301 到它）
        /research/industry   v4 行业研究（P5 Step 3 第 3 页；支持 ?sw=行业名 深链）
        /research/flow       v4 资金研究（P5 Step 3 第 4 页；ETF 份额 / 估算净申购）
        /research/patterns   v4 历史走势研究核心研究台（P5 Step 3 第 5 页；选窗/相似/80%区间/风险）
        /compare/  旧版：形态对比全能力（回放/档案/更新/CSV；待迁移后 301 到 /research/patterns）
        /v4/kit、/v4/lab   新前端组件验收台
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for _p in (ROOT, ROOT / "today"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from today.app import app, make_wsgi, _kick  # noqa: E402
from werkzeug.serving import run_simple  # noqa: E402

if __name__ == "__main__":
    _kick()                    # 启动后台先抓一份今日行情
    print("A股图鉴 · v4 市场首页 →  http://127.0.0.1:8600/")
    print("A股图鉴 · 看股     →  http://127.0.0.1:8600/stock/")
    print("A股图鉴 · 估值研究 →  http://127.0.0.1:8600/research/valuation")
    print("A股图鉴 · 行业研究 →  http://127.0.0.1:8600/research/industry")
    print("A股图鉴 · 资金研究 →  http://127.0.0.1:8600/research/flow")
    print("A股图鉴 · 历史走势 →  http://127.0.0.1:8600/research/patterns")
    print("A股图鉴 · 形态对比(旧全能力) →  http://127.0.0.1:8600/compare/")
    run_simple("127.0.0.1", 8600, make_wsgi(), threaded=True)

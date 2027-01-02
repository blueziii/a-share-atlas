# -*- coding: utf-8 -*-
"""A股图鉴 · A-SHARE ATLAS — 单一项目入口。

    python app.py  →  http://127.0.0.1:8600/
        /          v4 市场首页（P5 Step 2C 起为主入口；旧 /home 301 → /）
        /api/*     旧数据层（P5 Step 1 新 API 也在这里）
        /stock/    v4 个股交易台（P5 Step 3 第 1 页；/stock/api/* 仍由旧看股 app 提供）
        /research/valuation  v4 指数估值研究（P5 Step 3 第 2 页；/research 301 到它）
        /research/industry   v4 行业研究（P5 Step 3 第 3 页；支持 ?sw=行业名 深链）
        /research/flow       v4 资金研究（P5 Step 3 第 4 页；ETF 份额 / 估算净申购）
        /research/patterns   v4 历史走势研究（选窗/相似/80%区间/风险/回放/档案/更新/CSV/专业模式）
        /research/regimes    v4 历史阶段对比（描述性，只给已实现波动/广度）
        /watch/    v4 我的自选（分组/列表/记录/公告/档案/备份 + atlas3_* 迁移）
        /data/     v4 数据与说明（来源/质量/口径/glossary/验证/缺口/变更）
        /compare/* 301 → /research/patterns（/compare/about → /data）；/compare/api/* 仍由旧 app 零改动提供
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
    print("A股图鉴 · 阶段对比 →  http://127.0.0.1:8600/research/regimes")
    print("A股图鉴 · 我的自选 →  http://127.0.0.1:8600/watch/")
    print("A股图鉴 · 数据说明 →  http://127.0.0.1:8600/data/")
    run_simple("127.0.0.1", 8600, make_wsgi(), threaded=True)

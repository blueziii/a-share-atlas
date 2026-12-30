# -*- coding: utf-8 -*-
"""A股图鉴 · A-SHARE ATLAS — 单一项目入口。

    python app.py  →  http://127.0.0.1:8600/
        /home      功能一：A股·今日（今日全景）
        /stock/    功能：看股（单只股票 K 线 + 区间数据）
        /compare/  功能二：形态对比（历史相似行情与风险参考）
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
    print("A股图鉴 · A股·今日  →  http://127.0.0.1:8600/home")
    print("A股图鉴 · 看股     →  http://127.0.0.1:8600/stock/")
    print("A股图鉴 · 形态对比 →  http://127.0.0.1:8600/compare/")
    run_simple("127.0.0.1", 8600, make_wsgi(), threaded=True)

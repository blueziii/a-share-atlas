# -*- coding: utf-8 -*-
"""全局路径与常量。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
PANELS = DATA / "panels"

# 数据起点（更早的历史不参与比对，也不进面板）
START_DATE = "2019-01-01"

# 六个相似度通道的权重：形态是主角，其它是"顺带确认"（量能 / 振幅 / KDJ / MACD / 大盘）
WEIGHTS = {"price": 0.60, "vol": 0.12, "amp": 0.06, "kdj": 0.06, "macd": 0.06, "mkt": 0.10}
DIMS = tuple(WEIGHTS)
# 形态通道的入池门槛：低于它就不算"形态相似"（候选宁缺毋滥）
PRICE_GATE = 0.70

# 涨跌节奏（逐期收益相关）的入池门槛：形状像但节奏完全对不上，不算相似
RHYTHM_GATE = 0.20

PERIODS = ("d", "w", "m")
PERIOD_CN = {"d": "日线", "w": "周线", "m": "月线"}
UNIT = {"d": "天", "w": "周", "m": "月"}

# 「看未来 N 期」档位（页面下拉框）
HORIZONS = {"d": [5, 20, 60, 120], "w": [4, 13, 26, 52], "m": [1, 3, 6, 12, 24]}
DEFAULT_H = {"d": 60, "w": 26, "m": 12}

# 默认比对区间长度（可直接在图上拖动改）
DEFAULT_L = {"d": 120, "w": 52, "m": 24}

# EWMA 波动的衰减系数（日 0.94；周/月放慢，等价于更长的记忆）
EWMA_LAMBDA = {"d": 0.94, "w": 0.96, "m": 0.93}

# 单期跳动上限：紫线相邻两期的对数增量不得超过 ±STEP_CAP·σ（防止极端日画出断崖）
STEP_CAP = 2.0

# 80% 区间带的标称覆盖率
NOMINAL_COV = 80.0

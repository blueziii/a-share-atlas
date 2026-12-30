# -*- coding: utf-8 -*-
"""数据质量状态词表：正常 / 数据延迟 / 部分缺失 / 数据异常 / 接口失败。"""
from __future__ import annotations

STATUS_LABELS = {
    "normal": "正常",
    "delayed": "数据延迟",
    "partial": "部分缺失",
    "anomalous": "数据异常",
    "failed": "接口失败",
}
_RANK = {"normal": 0, "delayed": 1, "partial": 2, "anomalous": 3, "failed": 4}


def label(status: str) -> str:
    return STATUS_LABELS.get(status, status or "未知")


def worst(statuses) -> str:
    """多个模块 → 最差的那个状态（用于 overall）。"""
    ranked = [s for s in statuses if s]
    if not ranked:
        return "normal"
    return max(ranked, key=lambda s: _RANK.get(s, 0))


def module(name: str, status: str, data_date=None, fetched_at=None, detail: str = "",
           **extra) -> dict:
    d = {"name": name, "status": status, "label": label(status),
         "data_date": data_date, "fetched_at": fetched_at, "detail": detail}
    d.update(extra)
    return d

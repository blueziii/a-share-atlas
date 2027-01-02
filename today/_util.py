# -*- coding: utf-8 -*-
"""today/ 公共小工具：原子写 / NaN 清洗 / 刷新去重门。

审计修复（2027-01）引入，供 app / market / etf_flow / tracker / style_pe /
index_history / index_valuation / sw_industry / market_history 复用：

  · atomic_write_text / dumps_clean：缓存一律 tmp + os.replace 原子落盘，
    JSON 序列化前递归把 NaN / ±inf 清成 null（json.dumps 默认 allow_nan=True
    会产出非法 JSON，浏览器 JSON.parse 直接抛错）。
  · RefreshGate：请求线程里的同步刷新去重 —— 同一时刻只允许一个线程真正
    抓取，重复请求立即返回 {"building": True}，不再并发抓上游 / 并发写缓存。
"""
from __future__ import annotations

import json
import math
import os
import threading
from pathlib import Path


def num(v) -> float | None:
    """字符串/数字 → float；解析失败、NaN、±inf 一律 None（绝不外泄非法 JSON）。"""
    try:
        x = float(str(v).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def sanitize(obj):
    """递归把 float NaN / ±inf 换成 None（dict / list / tuple 深入，其余原样）。"""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(sanitize(v) for v in obj)
    return obj


def dumps_clean(obj, **kw) -> str:
    """json.dumps：先递归清洗 NaN/inf，再 allow_nan=False 兜底。"""
    kw.setdefault("ensure_ascii", False)
    return json.dumps(sanitize(obj), allow_nan=False, **kw)


def atomic_write_text(path, text: str, encoding: str = "utf-8") -> None:
    """tmp + os.replace 原子写：读侧永远只能看到完整的旧文件或完整的新文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding=encoding, newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_json(path, obj, **dumps_kw) -> None:
    """清洗 + 原子写 JSON 缓存。"""
    atomic_write_text(path, dumps_clean(obj, **dumps_kw))


class RefreshGate:
    """同步刷新去重门：同一模块同时只跑一个 refresh，其余请求立即返回。

    用法：
        _GATE = RefreshGate()
        def refresh(force=False):
            got, busy = _GATE.try_enter()
            if not got:
                return busy                      # {"ok": True, "building": True, ...}
            try:
                return _refresh_impl(force)
            finally:
                _GATE.leave()
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._building = False

    @property
    def building(self) -> bool:
        return self._building

    def try_enter(self) -> tuple[bool, dict]:
        with self._lock:
            if self._building:
                return False, {"ok": True, "building": True, "cached": True,
                               "note": "已有刷新在进行中，本次直接返回当前缓存"}
            self._building = True
            return True, {}

    def leave(self) -> None:
        with self._lock:
            self._building = False
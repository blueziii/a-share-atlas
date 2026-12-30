# -*- coding: utf-8 -*-
"""P2 可靠性审计回归：历史时点无泄漏、缺失不冒充、口径一致。

覆盖本轮修复：
  A. today/regime.py `_volatility` 的 vol20 分位窗口曾切到 t（多 20 天 / 历史时点看到未来 20 天）
  B. `_breadth` 在没有快照时把 up_ratio 当 0.0（会显示「普跌」）→ 改为面板重建 / 缺失留 None
  C. P2 `rotation_obs` 的 leader/duration 改用与 P1/P2 研究一致的 i_leader_dur 口径
  D. insight 在指数 / 股票快照不完整时不再生成解读
"""
from __future__ import annotations

import os
import sys
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "today"), os.path.join(ROOT, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import regime  # noqa: E402
import vol_regime  # noqa: E402
import insight  # noqa: E402
import validate_regime as vr  # noqa: E402
from ssim import panel as panel_mod  # noqa: E402

_C: dict = {}


def _ctx():
    if "d" not in _C:
        _C["d"] = vr.build_features()
        _C["p"] = panel_mod.load("d", "cn")
    return _C["d"], _C["p"]


def _idx(dt: str) -> int:
    d, _ = _ctx()
    return list(d["dates"]).index(dt)


# ---------------------------------------------------------------- A. 波动分位窗口
def test_vol_percentile_matches_research_on_sample_dates():
    d, p = _ctx()
    F = d["features"]
    dates = d["dates"]
    for i in range(60, len(dates), 53):
        v = regime._volatility(p, i)
        assert v["vol20_percentile"] == round(float(F["v_vol_pct"][i]), 1), dates[i]


def test_vol_percentile_uses_no_future():
    _, p = _ctx()
    t = 1100
    full = regime._volatility(p, t)
    sub = regime._volatility(types.SimpleNamespace(mkt=p.mkt[:t + 1]), t)
    assert sub["vol20_percentile"] == full["vol20_percentile"]
    assert sub["vol20_pct"] == full["vol20_pct"]
    assert sub["state"] == full["state"]


def test_vol_percentile_window_length():
    """分位样本应是 1,250 个（含当前），不是被切短的 1,230 个。"""
    _, p = _ctx()
    t = len(p.dates) - 1
    # 手工复算：当前 vol20 = w20[t-20]；历史 = w20[t-20-1249 : t-20+1]
    lr = np.diff(np.log(np.asarray(p.mkt, dtype=float)))
    w20 = regime._rolling_vol(lr, 20)
    end = t - 20
    hist = w20[max(0, end - 1250 + 1):end + 1]
    hist = hist[np.isfinite(hist)]
    expect = round(float(np.mean(hist <= w20[end]) * 100.0), 1)
    assert len(hist) == 1250
    assert regime._volatility(p, t)["vol20_percentile"] == expect


# ---------------------------------------------------------------- B. 缺失不冒充
def test_breadth_panel_fallback_when_no_snapshot():
    d, p = _ctx()
    F = d["features"]
    for dt in ("2022-06-30", "2024-02-05", "2025-01-02", "2026-12-30"):
        r = regime.build(dt)                      # 不传 breadth 快照
        i = _idx(dt)
        assert r["ok"] is True
        assert r["breadth"]["source"] == "panel"
        assert r["breadth"]["up_ratio"] is not None
        assert abs(r["breadth"]["up_ratio"] - float(F["b_up_ratio"][i])) < 0.15
        assert abs(r["breadth"]["up20_ratio"] - float(F["b_up20"][i])) < 0.15
        assert r["volatility"]["vol20_percentile"] == round(float(F["v_vol_pct"][i]), 1)


def test_breadth_missing_is_none_not_zero():
    T, N = 70, 3
    fake = types.SimpleNamespace(C=np.full((T, N), np.nan),
                                 codes=["sh600000", "sz000001", "sz300001"],
                                 names=["a", "b", "c"])
    r = regime._breadth("x", None, fake, 65)
    assert r["up_ratio"] is None and r["state"] == "—"
    assert r["source"] == "missing" and r["n"] == 0
    assert r["up5_ratio"] is None and r["up20_ratio"] is None


def test_breadth_snapshot_takes_precedence():
    d, p = _ctx()
    snap = {"n": 1000, "up": 600, "down": 350, "flat": 50, "median_pct": 0.5,
            "limit_up": 10, "limit_down": 3}
    r = regime._breadth("x", snap, p, 500)
    assert r["source"] == "snapshot" and r["up_ratio"] == 60.0 and r["n"] == 1000


# ---------------------------------------------------------------- C. 行业轮动口径
def test_rotation_obs_matches_research_i_leader_dur():
    d, _ = _ctx()
    F = d["features"]
    for dt in ("2022-07-04", "2024-02-05", "2026-12-30"):
        r = regime.build(dt)
        ro = vol_regime.rotation_obs(r)
        i = _idx(dt)
        assert ro["ok"] is True
        assert ro["leader_source"] == "research_ir20"
        assert ro["duration"] == int(F["i_leader_dur"][i]), (dt, ro["duration"], F["i_leader_dur"][i])


def test_rotation_obs_falls_back_when_date_not_in_lookup():
    r = {"ok": True, "asof": "1999-01-01", "panel_date": "1999-01-01",
         "industry": {"available": True, "leader": "某某行业", "leader_duration": 7,
                      "top": [{"name": "某某行业", "ret20": 1.2}]}}
    ro = vol_regime.rotation_obs(r)
    assert ro["ok"] and ro["duration"] == 7 and ro["leader"] == "某某行业"
    assert ro["leader_source"] == "regime_industry"
    assert ro["stage_label"] == "6–10 天"


def test_leader_lookup_equals_i_leader_dur_series():
    d, _ = _ctx()
    F = d["features"]
    lk = vol_regime._leader_lookup()
    dates = d["dates"]
    for i in range(200, len(dates), 137):
        v = F["i_leader_dur"][i]
        if np.isfinite(v):
            assert lk[dates[i]][1] == int(v), dates[i]


# ---------------------------------------------------------------- D. 不完整快照不生成解读
def test_insight_refuses_partial_snapshot():
    j = {"asof": "2026-12-30",
         "breadth": {"n": 3000, "up": 1000, "down": 1900, "flat": 100, "median_pct": -1.0,
                     "limit_up": 10, "limit_down": 20, "amount_yi": 5000},
         "indexes": [{"code": "sh000001", "name": "上证指数", "pct": 0.1}],
         "data_quality": {"overall": "partial", "modules": {
             "indexes": {"status": "normal", "label": "正常"},
             "stocks": {"status": "partial", "label": "部分缺失"}}}}
    r = insight.build(j)
    assert r["ok"] is False and "快照不完整" in r["reason"]
    # 只有 ETF delayed 不影响解读（已有真实缓存即如此）
    j["data_quality"]["modules"]["stocks"] = {"status": "normal", "label": "正常"}
    j["data_quality"]["modules"]["etf"] = {"status": "delayed", "label": "数据延迟"}
    assert insight.build(j)["ok"] is True

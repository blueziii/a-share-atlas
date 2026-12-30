# -*- coding: utf-8 -*-
"""P2 产品化测试：波动环境五档 + 行业轮动观察（统计表 / 卡片 payload / 页面 / 文案边界）。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "today")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import vol_regime  # noqa: E402

_STATS = os.path.join(ROOT, "docs", "vol-regime-stats.json")


def _stats():
    with open(_STATS, encoding="utf-8") as fh:
        return json.load(fh)


def _vol(x, pct, state="中性偏高"):
    return {"ok": True, "panel_date": "2026-12-30",
            "volatility": {"vol20_pct": x, "vol20_percentile": pct, "state": state}}


def test_stats_json_consistency():
    s = _stats()
    assert set(s) >= {"sample", "vol_grades", "rotation"}
    v = s["vol_grades"]["pct"]
    m20 = v["h"]["20"]["means"]
    assert len(m20) == 5 and m20 == sorted(m20) and m20[0] < m20[-1]
    assert v["h"]["5"]["monotonic"] is True and v["h"]["20"]["monotonic"] is True
    # 样本量充足
    assert all(n >= 300 for n in v["h"]["20"]["n"])
    # 年度差：2023 为负、剔除后单调
    assert v["yearly_spearman"]["20"]["2023"] < 0
    assert v["exclude"]["2023+2024"]["monotonic"] is True
    # 对收益/回撤不单调
    assert not v["direction_check"]["ret"]["20"] == sorted(v["direction_check"]["ret"]["20"])
    # 行业轮动阶段单调
    stages = s["rotation"]["stages"]
    assert [x["rot_mean"] for x in stages] == sorted(x["rot_mean"] for x in stages)
    assert s["rotation"]["ic"] > 0
    assert s["rotation"]["ret60_ic"] < 0.05


def test_vol_env_grade_mapping():
    assert vol_regime.vol_env(_vol(20, 10))["grade"] == "极低"
    assert vol_regime.vol_env(_vol(22, 30))["grade"] == "较低"
    assert vol_regime.vol_env(_vol(24, 50))["grade"] == "中等"
    r = vol_regime.vol_env(_vol(27.4, 78))
    assert r["grade"] == "较高" and r["grade_idx"] == 3
    assert r["vol20_pct"] == 27.4 and r["vol20_percentile"] == 78.0
    assert len(r["table"]) == 5 and r["table"][3]["grade"] == "较高"
    assert vol_regime.vol_env(_vol(30, 90))["grade"] == "高"
    for k in ("calc_date", "basis_text", "scope", "cannot", "caveat"):
        assert r[k], k
    assert r["calc_date"] == "2026-12-30"
    assert "不能说明未来涨跌方向" in r["cannot"]
    assert "买卖信号" in r["cannot"]


def test_vol_env_missing():
    assert vol_regime.vol_env({})["ok"] is False
    assert vol_regime.vol_env({"ok": False, "volatility": {}})["ok"] is False
    assert vol_regime.vol_env({"ok": True, "volatility": {}})["ok"] is False


def _rot(dur, leader="银行", ret20=3.0):
    # 用不在研究日序列里的日期做纯 mock，避免被 _leader_lookup 覆写
    return {"ok": True, "panel_date": "1999-01-01",
            "industry": {"available": True, "leader": leader, "leader_duration": dur,
                         "top": [{"name": leader, "ret20": ret20}]}}


def test_rotation_stage_mapping():
    r1 = vol_regime.rotation_obs(_rot(1))
    assert r1["ok"] and r1["stage_label"] == "1–2 天" and "新领涨" in r1["stage_name"]
    assert "银行" in r1["headline"] and r1["duration"] == 1
    assert vol_regime.rotation_obs(_rot(3))["stage_label"] == "3–5 天"
    assert vol_regime.rotation_obs(_rot(8))["stage_label"] == "6–10 天"
    r11 = vol_regime.rotation_obs(_rot(11))
    assert r11["stage_label"] == "11 天以上" and len(r11["stages"]) == 4
    for k in ("calc_date", "basis_text", "scope", "cannot", "caveat"):
        assert r11[k], k
    assert "不能推荐下一个领涨行业" in r11["cannot"]
    assert vol_regime.rotation_obs({})["ok"] is False


def test_no_prediction_language():
    r = vol_regime.vol_env(_vol(27.4, 78))
    t = vol_regime.rotation_obs(_rot(1))
    blob = json.dumps([r, t], ensure_ascii=False)
    for bad in ("上涨概率", "胜率", "目标价", "推荐买入", "推荐卖出"):
        assert bad not in blob, bad


def test_vol_regime_stats_match_runtime_reading():
    # 运行时读到的表就是研究脚本写出的表
    s = _stats()
    r = vol_regime.vol_env(_vol(27.4, 78))
    assert r["table"][3]["mean20"] == s["vol_grades"]["pct"]["h"]["20"]["means"][3]
    assert r["overall"]["20"] == s["vol_grades"]["pct"]["overall"]["20"]


def test_today_page_has_p2_panel_and_renderer():
    h = open(os.path.join(ROOT, "today/static/index.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "today/static/app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "today/static/app.css"), encoding="utf-8").read()
    assert 'id="p2Panel"' in h
    assert h.index('id="regimePanel"') < h.index('id="p2Panel"') < h.index('id="sectorTitle"')
    assert "function renderP2(" in js and "vol_env" in js and "rotation_obs" in js
    assert "renderP2(j);" in js
    assert ".p2-grid" in css and ".ve-row" in css and ".rt-stage" in css


def test_api_today_has_p2_fields():
    spec = importlib.util.spec_from_file_location("atlas_today_app_p2test",
                                                   os.path.join(ROOT, "today/app.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    c = m.app.test_client()
    j = c.get("/api/today").get_json()
    if j.get("ok"):
        assert "vol_env" in j and "rotation_obs" in j
        assert j["vol_env"].get("ok") in (True, False)

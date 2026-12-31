# -*- coding: utf-8 -*-
"""V1.0 产品升级测试：规则化解读 / 统一指标解释 / 三级信息与专业模式 / 我的研究入口。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "today")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import glossary  # noqa: E402
import insight  # noqa: E402


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------- glossary
def test_glossary_every_item_has_seven_fields():
    assert len(glossary.GUIDE) >= 20
    for key, g in glossary.GUIDE.items():
        for f in ("name", "what", "can", "cannot", "source", "caliber"):
            assert isinstance(g.get(f), str) and g[f].strip(), (key, f)
        assert any(w in g["cannot"] for w in ("不能", "不预测", "不代表")), key
        assert "买入" not in g["cannot"] and "卖出" not in g["can"], key


def test_glossary_describe_returns_seven_part_dict():
    d = glossary.describe("vol20", value="27.4%", state="中性偏高")
    assert d["key"] == "vol20" and d["name"] and d["value"] == "27.4%" and d["state"] == "中性偏高"
    for f in ("what", "can", "cannot", "source", "caliber"):
        assert d[f]
    for k in ("market_breadth", "rsi14", "band80", "purple_line", "similarity", "etf_net"):
        assert k in glossary.GUIDE


# ---------------------------------------------------------------- insight
def _payload(**kw):
    j = {
        "asof": "2026-12-30",
        "breadth": {"n": 5000, "up": 1365, "down": 4130, "flat": 89, "limit_up": 54,
                    "limit_down": 75, "median_pct": -1.79, "amount_yi": 12573.7},
        "indexes": [{"code": "sh000001", "name": "上证指数", "price": 3583.57, "pct": 0.59},
                    {"code": "sh000300", "name": "沪深300", "price": 3950.52, "pct": 0.98}],
        "sectors": [{"name": "银行", "pct": 1.0}, {"name": "电子", "pct": -2.0}, {"name": "煤炭", "pct": 0.2}],
        "regime": {"ok": True,
                   "volatility": {"vol20_pct": 27.4, "vol20_percentile": 78, "state": "中性偏高", "vol_trend": "收敛"},
                   "etf": {"available": True, "today_money_yi": 4.2, "last5_money_yi": 360.3,
                           "streak_days": 9, "streak_dir": "净申购", "date": "2026-12-29", "state": "持续净申购"}},
        "data_quality": {"overall": "normal", "overall_label": "正常"},
    }
    j.update(kw)
    return j


def test_insight_ok_and_three_layers():
    r = insight.build(_payload())
    assert r["ok"] is True
    assert r["tone"] == "weak" and r["label"] == "普跌"
    assert r["facts"] and any(f["label"] == "涨跌中位数" and "-1.79%" in f["value"] for f in r["facts"])
    assert any(x["title"] == "涨跌宽度" for x in r["inferences"])
    assert any("不是对后市的预测" in u for u in r["uncertainty"])
    assert any("波动率" in u for u in r["uncertainty"])


def test_insight_tone_thresholds():
    hi = _payload(breadth={"n": 5000, "up": 4000, "down": 900, "flat": 100, "median_pct": 1.2,
                           "limit_up": 88, "limit_down": 5, "amount_yi": 9000})
    r = insight.build(hi)
    assert r["ok"] and r["label"] == "普涨" and r["tone"] == "strong"
    mid = _payload(breadth={"n": 5000, "up": 2500, "down": 2400, "flat": 100, "median_pct": 0.0,
                            "limit_up": 20, "limit_down": 20, "amount_yi": 8000})
    assert insight.build(mid)["label"] == "分化"


def test_insight_refuses_when_data_missing():
    r = insight.build({"breadth": {"n": 10}, "indexes": []})
    assert r["ok"] is False and "数据不足" in r["reason"]
    assert "missing" in r and r["missing"]
    r2 = insight.build({})
    assert r2["ok"] is False


def test_insight_from_real_cache_if_present():
    p = os.path.join(ROOT, "today", "data", "today_cache.json")
    if not os.path.exists(p):
        return  # 数据不进 Git；本地有就顺手验一下
    j = json.load(open(p, encoding="utf-8"))
    r = insight.build(j)
    assert r["ok"] is True and r["facts"] and r["inferences"] and r["uncertainty"]
    assert r["headline"] and r["summary"]


# ---------------------------------------------------------------- pages
def test_today_page_new_hierarchy():
    h = _read("today/static/index.html")
    assert 'id="insightPanel"' in h
    # 首屏之后的顺序：解读 → 数据状态 → 01 指数 → 02 上涨与下跌 → 市场状态 → 04 行业排行 → 05 ETF → 06 历史比较
    order = ['id="insightPanel"', 'id="dataQuality"', 'id="idxTitle"', 'id="breadthTitle"',
             'id="regimePanel"', 'id="sectorTitle"', 'id="etfTitle"', 'id="shareTitle"']
    pos = [h.index(x) for x in order]
    assert pos == sorted(pos), pos
    assert "主要指数" in h and "行业排行" in h and "ETF 份额变化" in h and "历史比较" in h
    assert "<!-- ATLAS_GUIDE -->" in h and 'id="proToggle"' in h and 'href="/research"' in h


def test_stock_page_new_sections():
    h = _read("stock/static/index.html")
    for k in ('id="stockVerdict"', 'id="stockRisk"', 'id="stockIndustry"', 'id="stockSimilar"',
              'id="stockNotes"', 'id="noteSave"', 'id="noteText"'):
        assert k in h, k
    assert 'id="proToggle"' in h and 'href="/research"' in h and "<!-- ATLAS_GUIDE -->" in h


def test_compare_page_simplified_flow_and_pro_only():
    h = _read("compare/static/index.html")
    assert 'class="quick-flow"' in h and "1</b>" in h and "<!-- ATLAS_GUIDE -->" in h
    assert 'id="proToggle"' in h and 'href="/research"' in h
    js = _read("compare/static/app.js")
    assert "pro-only" in js and "_gp(" in js and "dimsRow(m)" in js
    css = _read("compare/static/app.css")
    assert 'data-pro="1"' in css and ".pro-only" in css
    assert "quick-flow" in css


def test_guide_js_and_css_present():
    g = _read("today/static/guide.js")
    assert "AtlasGuide" in g and "atlas-pro" in g and "能说明什么" in g and "不能说明什么" in g
    for rel in ("today/static/app.css", "compare/static/app.css"):
        c = _read(rel)
        assert ".gi " in c and ".pro-only" in c and "data-pro" in c


def test_research_page_and_script():
    h = _read("today/static/research.html")
    assert "我的研究" in h and "自选股" in h and "个股观察记录" in h and "历史分析记录" in h
    js = _read("today/static/research.js")
    # P4 起：研究页读共享的 AtlasWatch（atlas_watch_v2 / atlas_records_v2，旧键只在 atlas-watch.js 里做迁移）+ 历史分析 ssim_saved_v1
    for k in ("AtlasWatch", "ssim_saved_v1", "exportObject", "importObject"):
        assert k in js, k
    assert "atlas-watch.js" in h


# ---------------------------------------------------------------- served pages
def _load_mod(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_today_and_research_pages_inject_guide_and_insight():
    m = _load_mod("atlas_today_app_v1test", "today/app.py")
    c = m.app.test_client()
    for p in ("/home", "/research"):
        r = c.get(p)
        txt = r.get_data(as_text=True)
        assert r.status_code == 200, p
        assert "<!-- ATLAS_GUIDE -->" not in txt and "window.ATLAS_GUIDE" in txt and "AtlasGuide" in txt
    j = c.get("/api/today").get_json()
    assert j.get("insight", {}).get("ok") in (True, False)
    if j.get("ok"):
        assert "insight" in j


def test_stock_api_has_industry_and_page_injects_guide():
    m = _load_mod("atlas_stock_app_v1test", "stock/app.py")
    c = m.app.test_client()
    txt = c.get("/").get_data(as_text=True)
    assert "window.ATLAS_GUIDE" in txt and "<!-- ATLAS_GUIDE -->" not in txt
    j = c.get("/api/stock?code=sz300979&period=d").get_json()
    assert j["ok"] and "industry" in j
    ind = j["industry"]
    assert ind.get("available") and ind["items"][0].get("window") == 20
    assert ind["items"][0]["rank"] >= 1 and ind["items"][0]["n"] >= 3

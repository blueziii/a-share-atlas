# -*- coding: utf-8 -*-
"""P6 · 公司基本面 —— 不联网的回归测试（财务计算 / 口径 / 接口 / 页面结构）。"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "stock") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "stock"))

import finance as FIN  # noqa: E402


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _store():
    """合成 6 年的季度数据（累计口径）：营收每年 +10%，归母每年 +12%，方便验证单季/同比/环比。"""
    periods = {}
    for y in range(2021, 2027):
        for m, t in ((3, "一季报"), (6, "中报"), (9, "三季报"), (12, "年报")):
            d = "%d-%02d-%02d" % (y, m if m != 12 else 12, {3: 31, 6: 30, 9: 30, 12: 31}[m])
            k = (y - 2020) * 100 + m  # 季度序号
            rev = k * 10.0          # 每季度 10 → 累计 = k*10
            np_ = k * 2.0
            periods[d] = {
                "type": t, "notice": ("%d-04-20" % (y + 1)) if m == 12 else ("%d-%02d-20" % (y, {3: 4, 6: 8, 9: 10}[m])),
                "main": {"TOTALOPERATEREVE": rev, "TOTALOPERATEREVETZ": 10.0, "PARENTNETPROFIT": np_,
                         "PARENTNETPROFITTZ": 12.0, "KCFJCXSYJLR": np_ * 0.9, "KCFJCXSYJLRTZ": 12.0,
                         "XSMLL": 30.0, "XSMLL_TB": 0.5, "XSJLL": 20.0, "ROEJQ": 15.0, "ZCFZL": 40.0,
                         "LD": 2.0, "SD": 1.5, "MGJYXJJE": 1.0},
                "cf": {"NETCASH_OPERATE": np_ * 1.1, "CONSTRUCT_LONG_ASSET": np_ * 0.1},
                "bal": {"TOTAL_ASSETS": 1000.0, "TOTAL_LIABILITIES": 400.0, "TOTAL_EQUITY": 600.0,
                        "ACCOUNTS_RECE": 100.0, "INVENTORY": 50.0, "GOODWILL": 10.0, "SHORT_LOAN": 20.0,
                        "MONETARYFUNDS": 200.0},
            }
    return {"v": 1, "code": "sh600000", "name": "测试股", "updated": FIN._now(), "source": {"em": {"ok": True}},
            "periods": periods, "mainop": [{"d": "2026-09-30", "t": 2, "name": "产品A", "inc": 100.0, "ratio": 0.8, "gm": 0.3}]}


def _with_tmp(fn):
    old = FIN.DATA
    tmp = tempfile.mkdtemp(prefix="atlas_fin_")
    FIN.DATA = tmp
    try:
        return fn(tmp)
    finally:
        FIN.DATA = old


def test_code_key_and_secucode():
    assert FIN.code_key("600519") == "sh600519" and FIN.code_key("000001") == "sz000001"
    assert FIN.code_key("sz300979") == "sz300979" and FIN.code_key("usAAPL") == "usAAPL"
    assert FIN._secucode("sh600519") == "600519.SH" and FIN._secucode("000001") == "000001.SZ"


def test_single_quarter_is_difference_of_cumulative():
    st = _store()
    sq = FIN._single_quarters(st, 8)
    assert len(sq) == 8 and sq[0]["label"] == "2026Q4" and sq[0]["d"] == "2026-12-31"
    # 2026Q4 单季 = 年报累计 − 三季报累计 = (24*10) − (23.25*10)...
    k_annual = (2026 - 2020) * 100 + 12   # 612
    k_q3 = (2026 - 2020) * 100 + 9        # 609
    assert abs(sq[0]["rev"] - (k_annual - k_q3) * 10.0) < 1e-6
    # Q1 单季 = 一季报累计本身
    q1 = [x for x in sq if x["label"] == "2026Q1"][0]
    assert abs(q1["rev"] - ((2026 - 2020) * 100 + 3) * 10.0) < 1e-6
    # 单季同比 = 与去年同季单季比：每个季度固定 10 → 同比 0%
    assert sq[0]["rev_yoy"] == 0.0 or abs(sq[0]["rev_yoy"]) < 0.01
    # 不允许把累计值当单季：单季一定小于同年累计（Q1 除外）
    assert sq[0]["rev"] < FIN._row_from(st["periods"]["2026-12-31"], "2026-12-31")["rev"]


def test_row_and_yoy_helpers():
    assert FIN._yoy(110, 100) == 10.0
    assert FIN._yoy(90, 100) == -10.0
    assert FIN._yoy(5, -1) is None and FIN._yoy(None, 1) is None       # 负基数不硬算
    r = FIN._row_from(_store()["periods"]["2026-12-31"], "2026-12-31")
    assert r["type"] == "年报" and r["tcn"] == "FY" and r["rev"] is not None
    assert abs(r["fcf"] - (r["ocf"] - r["capex"])) < 1e-6


def test_flags_rules_are_thresholds_not_judgements():
    st = _store()
    A = [FIN._row_from(st["periods"][d], d) for d in FIN._dsorted(st, typ=("年报",), n=5)]
    fl = FIN._flags(A, [], [])
    txt = json.dumps(fl, ensure_ascii=False)
    for w in ("利好", "利空", "推荐", "买入", "目标价", "上涨概率"):
        assert w not in txt
    # 人为造一个「现金流为负 + 高负债」的年报 → 应该提示
    P = st["periods"]
    P["2026-12-31"]["cf"]["NETCASH_OPERATE"] = -500.0
    P["2026-12-31"]["main"]["ZCFZL"] = 80.0
    A2 = [FIN._row_from(P[d], d) for d in FIN._dsorted(st, typ=("年报",), n=5)]
    fl2 = FIN._flags(A2, [], [])
    ks = {f["k"] for f in fl2}
    assert "ocf" in ks and "debt" in ks


def test_pick_sample_and_pct_helpers():
    cs = ["c%03d" % i for i in range(100)]
    s = FIN.pick_sample(cs, 30)
    assert len(s) == 30 and len(set(s)) == 30 and all(x in cs for x in s)
    assert FIN.pick_sample(cs[:10], 30) == sorted(cs[:10])
    vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert FIN._pct(vals, .5) == 5.5 and FIN._pct(vals, .25) == 3.25
    assert FIN._pct([], .5) is None


def test_payload_structure_without_network():
    def run(tmp):
        FIN.save(_store())
        pl = FIN.payload("sh600000")
        assert pl["ok"] and pl["periods_n"] == 24 and pl["first_period"] == "2021-03-31"
        assert len(pl["annual"]) == 5 and pl["annual"][0]["d"] == "2026-12-31"
        assert len(pl["quarters"]) == 8 and len(pl["single_q"]) == 8
        assert pl["latest"]["d"] == "2026-12-31"
        for k in ("d", "type", "notice", "rev", "rev_yoy", "np", "np_yoy", "kcf", "gross", "roe", "ocf", "fcf", "debt_ratio", "ar", "goodwill"):
            assert k in pl["latest"], k
        assert pl["annual"][0]["notice"].startswith("2027-")        # 披露日在报告期之后（不是把报告期末当公布日）
        assert pl["cagr_rev"] is not None and pl["cagr_rev"] > 0
        assert pl["mainop"] and pl["mainop"]["d"] == "2026-09-30"
        assert isinstance(pl["flags"], list)
    _with_tmp(run)


def test_peer_payload_from_cached_snapshot():
    def run(tmp):
        # 写一份假 industry.json 覆盖：用临时 industry 映射很难（_industry_of 读项目 data/industry.json）
        # 这里只用真实 industry.json 里的一个行业映射 + 手写 peer 快照
        sw1, sw2, mp = FIN._industry_of("sh600519")
        assert sw1 and mp
        codes = [k for k, v in mp.items() if isinstance(v, dict) and v.get("sw1") == sw1 and str(k)[:2] in ("sh", "sz")]
        assert "sh600519" in codes and len(codes) > 5
        rows = {}
        for i, c in enumerate(codes[:5]):
            rows[c] = {"d": "2025-12-31", "name": "公司%d" % i, "rev_yoy": float(i), "np_yoy": float(i), "gross": 30.0 + i,
                       "net_margin": 10.0 + i, "roe": 5.0 + i, "ocf_ps": 1.0 + i, "debt_ratio": 40.0 - i, "rev": 1e9}
        rows["sh600519"] = {"d": "2025-12-31", "name": "贵州茅台", "rev_yoy": 3.0, "np_yoy": 3.0, "gross": 50.0,
                            "net_margin": 30.0, "roe": 30.0, "ocf_ps": 9.0, "debt_ratio": 20.0, "rev": 1e11}
        os.makedirs(tmp, exist_ok=True)
        with open(os.path.join(tmp, "peer_%s.json" % sw1), "w", encoding="utf-8") as fh:
            json.dump({"sw1": sw1, "ts": time.time(), "at": FIN._now(), "n_total": len(codes), "sample_n": len(rows),
                       "sample_codes": list(rows), "rows": rows}, fh, ensure_ascii=False)
        p = FIN.peer_payload("sh600519")
        assert p["ok"] and p["sw1"] == sw1 and p["sample_n"] == 6 and p["n_total"] == len(codes)
        m = p["metrics"]["gross"]
        assert m["me"] == 50.0 and m["median"] is not None and m["below_pct"] >= 80   # 5/6 的样本低于本股
        assert all(x["code"] for x in p["peers"]) and any(x["code"] == "sh600519" for x in p["peers"])
    _with_tmp(run)


# ---------------------------------------------------------------- 接口
def _client(tmp):
    spec = importlib.util.spec_from_file_location("atlas_stock_app_p6test", os.path.join(ROOT, "stock", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.app.test_client()


def test_api_finance_and_peer():
    def run(tmp):
        FIN.save(_store())
        c = _client(tmp)
        j = c.get("/api/finance?code=sh600000").get_json()
        assert j["ok"] and j["periods_n"] == 24 and len(j["annual"]) == 5
        assert j["industry"]["sw1"] in (None, "") or isinstance(j["industry"]["sw1"], str)
        assert len(j["periods"]) == 12 and j["periods"][0]["d"] == "2026-12-31"
        assert c.get("/api/finance").status_code == 400
        ju = c.get("/api/finance?code=usAAPL").get_json()
        assert ju["ok"] is False and "A 股" in ju["error"]
        jp = c.get("/api/finance/peer?code=usAAPL").get_json()
        assert jp["ok"] is False
    _with_tmp(run)


# ---------------------------------------------------------------- 页面 / 联动
def test_stock_page_fin_tab_markup_and_js():
    h = _read("stock/static/index.html")
    for k in ('data-stab="fin"', 'data-stab-pane="fin"', 'id="finCard"', 'id="finHead"', 'id="finTabs"',
              'id="finOverview"', 'id="finProfit"', 'id="finCash"', 'id="finPeer"', 'id="finSource"'):
        assert k in h, k
    js = _read("stock/static/app.js")
    for k in ("api/finance", "api/finance/peer", "renderFinance", "renderPeer", "finShowPane", "finOnStock",
              "单季度", "披露日", "不补 0"):
        assert k in js, k
    assert "不预测股价" in h and "不是排名" in js   # 文案：不预测、不排名
    css = _read("stock/static/app.css")
    for k in (".fin-ov4", ".fin-subtabs", ".fin-tbl", ".fin-block"):
        assert k in css, k


def test_finance_never_claims_advice():
    js = _read("stock/static/app.js")
    h = _read("stock/static/index.html")
    for w in ("目标价", "上涨概率", "买入评级", "推荐评级"):
        assert w not in js and w not in h


def test_docs_exist():
    d = _read("docs/p6-fundamental.md")
    for k in ("数据源", "单季度", "披露日", "同行", "限制"):
        assert k in d, k

# -*- coding: utf-8 -*-
"""P5 · 个股公告与重大事件时间线 —— 不联网的回归测试。

覆盖：分类规则 / 多来源去重 / 过滤与分页 / K 线标记聚合 / 抽取式摘要 / 失败降级 /
存储读写（临时目录）/ 接口（用临时 store，不走网络）/ 页面结构与联动。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "stock") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "stock"))

import announce as AN  # noqa: E402


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _item(i, date, title, **kw):
    c = AN.classify(title)
    d = {"id": "cn:%d" % i, "src": "cninfo", "ids": {"cninfo": str(i)}, "code": "sz300979", "code6": "300979",
         "name": "华利集团", "title": title, "published_at": date + "T10:00:00+08:00", "published_date": date,
         "category": c["category"], "category_cn": c["category_cn"], "subtype": c["subtype"], "tier": c["tier"],
         "type_codes": "", "event_date": None, "url": "http://x/%d.PDF" % i, "page_url": "", "size_kb": 10}
    d.update(kw)
    return d


# ---------------------------------------------------------------- 分类
def test_classify_rules():
    cases = [
        ("2025年第三季度报告", "fin", "major"),
        ("2025年度业绩预告", "fin", "major"),
        ("关于业绩快报的公告", "fin", "major"),
        ("关于收到中国证监会立案告知书的公告", "risk", "major"),
        ("关于公司涉及诉讼的公告", "risk", "major"),
        ("关于控股股东部分股份解除质押的公告", "risk", "major"),
        ("关于2025年半年度利润分配方案的公告", "dividend", "major"),
        ("关于2025年度权益分派实施公告", "dividend", "major"),
        ("关于限售股份上市流通的提示性公告", "dividend", "major"),
        ("关于控股股东增持股份结果的公告", "equity", "major"),
        ("关于回购注销部分限制性股票的公告", "equity", "major"),
        ("关于向特定对象发行股票方案的公告", "equity", "major"),
        ("关于签订重大合同的公告", "biz", "major"),
        ("关于中标项目的公告", "biz", "major"),
        ("关于召开2025年年度股东大会的通知", "gov", "routine"),
        ("关于董事会秘书辞职的公告", "gov", "routine"),
        ("关于变更公司注册资本并修订《公司章程》的公告", "gov", "routine"),
        ("关于公司实际控制人变更的公告", "gov", "major"),
        ("关于使用部分闲置募集资金进行现金管理的进展公告", "other", "routine"),
    ]
    for title, cat, tier in cases:
        r = AN.classify(title)
        assert r["category"] == cat, (title, r)
        assert r["tier"] == tier, (title, r)
    # 分类只按标题规则：同一类别不携带任何「利好/利空」字段
    r = AN.classify("关于收到中国证监会立案告知书的公告")
    assert set(r) == {"category", "category_cn", "subtype", "tier"}
    assert "利好" not in json.dumps(r, ensure_ascii=False) and "利空" not in json.dumps(r, ensure_ascii=False)


# ---------------------------------------------------------------- 去重 / 合并
def test_merge_dedupe_across_sources():
    store = AN._empty_store("sz300979", "华利集团")
    a = _item(1, "2026-11-30", "关于对外投资的进展公告")
    b = _item(2, "2026-11-17", "关于部分闲置募集资金现金管理到期赎回的公告")
    m = AN.merge_items(store, [a, b])
    assert m["added"] == 2 and m["dup"] == 0 and m["total"] == 2

    # ① 深交所同 annId → 同一条（命中的那条补上 szse 的 id）
    same = dict(a); same["id"] = "szse:1"; same["src"] = "szse"; same["ids"] = {"szse": "1"}
    m = AN.merge_items(store, [same])
    assert m["added"] == 0 and m["dup"] == 1
    hit = [x for x in store["items"] if x["id"] == "cn:1"][0]
    assert hit["ids"].get("szse") == "1"

    # ② 上交所没有 id → 同标题同日期也算同一条
    same2 = dict(b); same2["id"] = "sse:/x.pdf"; same2["src"] = "sse"; same2["ids"] = {"sse": "/x.pdf"}
    m = AN.merge_items(store, [same2])
    assert m["added"] == 0 and m["dup"] == 1

    # ③ 深交所标题带「华利集团：」前缀 → 仍是同一条
    same3 = dict(b); same3["title"] = "华利集团：" + b["title"]; same3["id"] = "szse:9"; same3["ids"] = {"szse": "9"}
    m = AN.merge_items(store, [same3])
    assert m["dup"] == 1 and m["added"] == 0

    # ④ 不同日期同标题 → 不是同一条（新增）
    other = dict(b); other["id"] = "cn:3"; other["ids"] = {"cninfo": "3"}; other["published_date"] = "2026-11-18"
    other["published_at"] = "2026-11-18T10:00:00+08:00"
    m = AN.merge_items(store, [other])
    assert m["added"] == 1

    # ⑤ 排好序（新→旧）
    ds = [x["published_date"] for x in store["items"]]
    assert ds == sorted(ds, reverse=True)


# ---------------------------------------------------------------- 过滤 / 分页 / 标记
def _store():
    st = AN._empty_store("sz300979", "华利集团")
    titles = [("2026-11-30", "关于对外投资的进展公告"), ("2026-11-17", "关于部分闲置募集资金现金管理到期赎回的公告"),
              ("2026-10-29", "2026年三季度报告"), ("2026-10-20", "关于2026年度日常关联交易预计的公告"),
              ("2026-09-10", "2026年半年度权益分派实施公告"), ("2026-08-21", "关于董事会秘书辞职的公告"),
              ("2026-03-10", "2025年度业绩快报"), ("2026-03-09", "关于收到中国证监会立案告知书的公告")]
    for i, (d, t) in enumerate(titles):
        st["items"].append(_item(100 + i, d, t))
    return st


def test_list_items_filter_and_paging():
    st = _store()
    r = AN.list_items(st, page=1, page_size=3)
    assert r["total"] == 8 and r["pages"] == 3 and len(r["items"]) == 3
    assert r["items"][0]["published_date"] == "2026-11-30"          # 新→旧
    r2 = AN.list_items(st, page=3, page_size=3)
    assert len(r2["items"]) == 2
    assert AN.list_items(st, page=99, page_size=3)["page"] == 3      # 越界 → 最后一页

    assert AN.list_items(st, category="fin")["total"] == 2            # 三季报 + 业绩快报
    assert AN.list_items(st, q="增持")["total"] == 0
    assert AN.list_items(st, q="业绩")["total"] == 2          # 三季度报告(类别=财务与业绩) + 业绩快报
    assert AN.list_items(st, date_from="2026-10-01")["total"] == 4
    assert AN.list_items(st, date_to="2026-03-31")["total"] == 2
    assert AN.list_items(st, date="2026-10-29")["total"] == 1
    assert AN.list_items(st, tier="routine")["total"] == 2      # 募集资金那条 + 董秘辞职
    # 锚点：给 id 自动翻到它所在的那一页
    tid = st["items"][5]["id"]
    ra = AN.list_items(st, page=1, page_size=3, anchor=tid)
    assert ra["page"] == 2 and any(x["id"] == tid for x in ra["items"])
    # 计数
    c = AN.list_items(st)["counts"]
    assert c["all"] == 8 and set(c) >= set(AN.CAT_ORDER)


def test_markers_aggregate():
    st = _store()
    mk = AN.markers(st, major_only=True)
    ds = [m["date"] for m in mk]
    assert ds == sorted(ds)
    assert "2026-08-21" not in ds          # 董事会秘书辞职 = routine，不做标记
    d = [m for m in mk if m["date"] == "2026-03-09"][0]
    assert d["n"] == 1 and d["major"] == 1 and d["ids"]
    n_all = sum(m["n"] for m in AN.markers(st, major_only=False))
    assert n_all == 8


# ---------------------------------------------------------------- 摘要（抽取式）
SAMPLE = (
    "证券代码：300979 证券简称：华利集团 公告编号：2026-045\n"
    "华利集团股份有限公司 关于对外投资的进展公告\n"
    "本公司及董事会全体成员保证信息披露的内容真实、准确、完整，不存在任何虚假记载。\n"
    "一、对外投资概述\n"
    "公司于 2026 年 11 月 10 日召开第三届董事会第八次会议审议通过了《关于对外投资的议案》，同意公司或公司全资子公司"
    "以自有资金不超过 5 亿美元，通过增资方式投资标的公司，取得标的公司不超过 25% 的股权。\n"
    "二、进展\n"
    "2026 年 11 月 29 日，公司的香港全资子公司与标的公司签署了《认购协议》。截至 2026 年 11 月 29 日，本次交易尚未完成交割。\n"
    "本次交易尚需取得相关政府部门备案，能否取得存在不确定性。\n"
    "三、风险提示\n"
    "本次投资存在市场风险与汇率风险。\n"
)


def test_summarize_text_extractive_and_verbatim():
    s = AN.summarize_text(SAMPLE, "关于对外投资的进展公告")
    assert s["method"] == "extract-v1" and s["generated"] == "rule"
    # 每条 highlight 都是原文逐字片段
    flat = SAMPLE.replace("\n", " ")
    for h in s["highlights"]:
        assert h[:18] in flat, h[:40]
    # 数字：value 必须能在原文里找到（不编造）
    assert any(f["kind"] == "金额" and "5亿美元" in f["value"] for f in s["figures"])
    assert any(f["kind"] == "比例" and f["value"] == "25%" for f in s["figures"])
    for f in s["figures"]:
        if f["kind"] != "日期":                    # 日期是归一化成 2026-11-10 的；原文里写作「2026 年 11 月 10 日」
            assert f["value"].replace(" ", "")[:6] in SAMPLE.replace(" ", ""), f
        assert f["quote"][:20] in flat or f["quote"] in flat, f
    # 进展阶段 + 尚未确定
    assert s["stage"] and ("签署" in s["stage"] or "完成" in s["stage"] or "审议" in s["stage"])
    assert any("尚需" in u for u in s["uncertain"])
    assert s["event_date"] == "2026-11-29" or s["event_date"] == "2026-11-10"
    # 套话（保证内容真实准确完整…）不进入要点
    assert not any("虚假记载" in h for h in s["highlights"])
    # 不能出现「利好 / 利空 / 目标价 / 上涨概率」
    dumped = json.dumps(s, ensure_ascii=False)
    for w in ("利好", "利空", "目标价", "上涨概率"):
        assert w not in dumped


def test_summary_failure_degrades_not_fabricates():
    tmp = tempfile.mkdtemp(prefix="atlas_ann_")
    old = AN.DATA
    try:
        AN.DATA = tmp
        st = AN._empty_store("sz300979", "华利集团")
        it = _item(1, "2026-11-30", "关于对外投资的进展公告")
        it["url"] = "http://127.0.0.1:9/none.pdf"      # 连不上 → 必须失败降级
        st["items"].append(it)
        AN.save(st)
        r = AN.summary_for("sz300979", it["id"])
        assert r["ok"] is False and r["status"] == "pdf_failed"
        assert r.get("reason")
        st2 = AN.load("sz300979")
        assert st2["summaries"][it["id"]]["status"] == "pdf_failed"
        # 没原文链接 → 也是失败，不是空摘要
        it2 = _item(2, "2026-11-29", "关于回购的公告", url="")
        st2["items"].append(it2); AN.save(st2)
        r2 = AN.summary_for("sz300979", it2["id"])
        assert r2["ok"] is False and r2["status"] == "pdf_failed"
        # 不存在的公告
        assert AN.summary_for("sz300979", "cn:nope")["status"] == "not-found"
    finally:
        AN.DATA = old


def test_store_roundtrip_and_status():
    tmp = tempfile.mkdtemp(prefix="atlas_ann_")
    old = AN.DATA
    try:
        AN.DATA = tmp
        assert AN.load("sz300979") is None
        st = _store()
        st["updated"] = "2027-01-01T08:00:00+08:00"
        st["sources"] = {"cninfo": {"ok": True, "at": "x", "fetched": 8, "total": 672}}
        AN.save(st)
        st2 = AN.load("sz300979")
        assert st2["code"] == "sz300979" and len(st2["items"]) == 8
        d = AN.digest(["sz300979", "sh600519"], limit=50, days=400)
        assert d["ok"] and d["missing"] == ["sh600519"] and d["have"] == ["sz300979"]
        assert all(x["tier"] == "major" for x in d["items"])          # 只要重要公告
        assert len(d["items"]) >= 5
        assert AN.status("sz300979")["cached"] and AN.status("sh600519") == {"cached": False}
    finally:
        AN.DATA = old


def test_code_normalisation():
    assert AN.code_key("300979") == "sz300979" and AN.code_key("600519") == "sh600519"
    assert AN.code_key("sz300979") == "sz300979" and AN.code_key("usAAPL") == "usAAPL"
    assert AN.code6("sz300979") == "300979" and AN.code6("sh600519") == "600519"


# ---------------------------------------------------------------- 接口（临时 store，不联网）
def _client_with_tmp_store():
    tmp = tempfile.mkdtemp(prefix="atlas_ann_")
    AN.DATA = tmp
    st = _store()
    st["updated"] = AN._now()                       # 12h 内 → 接口不会再触发抓取
    st["sources"] = {"cninfo": {"ok": True, "at": "x", "fetched": 8, "total": 672, "error": ""}}
    st["summaries"] = {"cn:%d" % (100 + 2): {"status": "ok", "at": "x", "highlights": ["要点一"], "figures": [],
                                               "parties": [], "stage": "已签署", "stage_quote": "", "uncertain": [],
                                               "event_date": None, "method": "extract-v1", "pages": 3}}
    AN.save(st)
    spec = importlib.util.spec_from_file_location("atlas_stock_app_p5test", os.path.join(ROOT, "stock", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.app.test_client(), tmp


def test_api_announce_list_markers_detail_digest():
    c, tmp = _client_with_tmp_store()
    old_today = AN.DATA
    try:
        j = c.get("/api/announce?code=sz300979&page=1&page_size=3").get_json()
        assert j["ok"] and j["total"] == 8 and j["pages"] == 3 and len(j["items"]) == 3
        assert j["all_total"] == 8 and j["counts"]["all"] == 8
        assert j["latest"]["published_date"] == "2026-11-30"
        assert j["sources"]["cninfo"]["ok"] is True
        for k in ("id", "title", "published_at", "published_date", "category", "category_cn", "subtype",
                  "tier", "url", "page_url", "src"):
            assert k in j["items"][0], k
        j2 = c.get("/api/announce?code=sz300979&category=fin&q=%E4%B8%9A%E7%BB%A9").get_json()
        assert j2["total"] == 2 and any(x["title"] == "2025年度业绩快报" for x in j2["items"])
        jm = c.get("/api/announce?code=sz300979&markers=1").get_json()
        assert jm["ok"] and any(x["date"] == "2026-03-09" for x in jm["dates"])
        jd = c.get("/api/announce/detail?code=sz300979&id=cn:102").get_json()
        assert jd["ok"] is True and jd["summary"]["highlights"] == ["要点一"]
        jd2 = c.get("/api/announce/detail?code=sz300979&id=cn:100").get_json()   # 没缓存摘要 → 会尝试下载（临时 store 里的 url 是本机不存在的 http://x/…）
        assert jd2["ok"] is False and jd2["status"] == "pdf_failed"
        jg = c.get("/api/announce/digest?codes=sz300979,sh600519&days=400").get_json()
        assert jg["ok"] and jg["missing"] == ["sh600519"] and jg["n"] >= 1
        assert c.get("/api/announce").status_code == 400
        ju = c.get("/api/announce?code=usAAPL").get_json()
        assert ju["ok"] is False and "A 股" in ju["error"]
    finally:
        pass


# ---------------------------------------------------------------- 页面结构 / 联动
def test_stock_page_ann_tab_markup_and_js():
    h = _read("stock/static/index.html")
    for k in ('data-stab="ann"', 'data-stab-pane="ann"', 'id="annCard"', 'id="annOverview"', 'id="annCats"',
              'id="annQ"', 'id="annRange"', 'id="annList"', 'id="annPager"', 'id="annRefresh"'):
        assert k in h, k
    js = _read("stock/static/app.js")
    for k in ("api/announce?", "ann-mark", "annToggleSummary", "annToNote", "annOpenDate", "PENDING_ANN",
              "机器抽取", "data-anndate"):
        assert k in js, k
    assert "不是利好利空判断" in h and "不是利好利空判断" not in js   # 这句声明在页面文案里
    css = _read("stock/static/app.css")
    for k in (".ann-item", ".ann-cat", ".ann-sum", ".ann-mark", ".ann-ov-grid"):
        assert k in css, k


def test_watch_ann_feed_and_read_state():
    h = _read("today/static/watch.html")
    for k in ('id="watchAnn"', 'id="wannList"', 'id="wannStock"', 'id="wannCat"'):
        assert k in h, k
    js = _read("today/static/watch.js")
    for k in ("loadWatchAnn", "renderWatchAnn", "atlas_ann_read_v1", "annMarkRead", "/stock/api/announce/digest"):
        assert k in js, k


def test_records_support_ann_reference():
    js = _read("today/static/atlas-watch.js")
    assert "function cleanAnn(" in js and "ann)" in js and "cleanAnn(ann)" in js
    sjs = _read("stock/static/app.js")
    assert "addRecord(D.code, D.name, text, NOTE_TAGS.slice(), PENDING_ANN)" in sjs
    wjs = _read("today/static/watch.js")
    assert "wrec-ann" in wjs
    rjs = _read("today/static/research.js")
    assert "r-note-ann" in rjs


def test_docs_exist():
    d = _read("docs/p5-announce.md")
    for k in ("cninfo", "sse", "szse", "assistant" if False else "可行性", "分类", "摘要"):
        assert k in d, k

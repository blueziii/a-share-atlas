# -*- coding: utf-8 -*-
"""IA v2 信息架构重组回归测试（纯静态检查 + 一次 Flask 页面冒烟）。

对应改动：
  今日 /home   hero 收紧 → 00 解读 → 数据状态 → 01 指数 + 02 涨跌（两列总览）
              → 盘面深看（5 个标签 + 速览条）→ METHOD
  看股 /stock/ 一眼看懂 → K 线 → 4 个标签（数据·表现 / 风险·行业 / 技术指标 / 相似走势）
              → 我的观察
  形态对比     结果区 4 个标签（统计区间 / 多周期·行业 / 历史相似片段 / 回放验证）
要求：重组只动 DOM 分组与展示，旧 id / 旧功能绑定保留。
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "today")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- 今日
def test_today_page_ia_groups_and_panes():
    h = _read("today/static/index.html")
    pos = [h.index(x) for x in
           ('id="insightPanel"', 'id="dataQuality"', 'id="todayOverview"', 'id="todayDepth"')]
    assert pos == sorted(pos), pos
    for k in ('id="glanceStrip"', 'id="depthTabs"', 'id="depthTitle"', 'id="regimePanel"',
              'id="p2Panel"', 'id="sectorTitle"', 'id="etfTitle"', 'id="shareTitle"'):
        assert k in h, k
    # 5 个深度标签与 5 个面板一一对应，默认只开「市场状态」
    for name in ("state", "p2", "sector", "etf", "history"):
        assert f'data-depth="{name}"' in h, name
        assert f'data-pane="{name}"' in h, name
    assert h.count('class="depth-pane"') == 5
    for name in ("p2", "sector", "etf", "history"):
        assert f'data-pane="{name}" hidden' in h, name
    assert 'data-pane="state" hidden' not in h          # 默认只开「市场状态」


def test_today_breadth_dedup_and_movers_folded():
    js = _read("today/static/app.js")
    h = _read("today/static/index.html")
    # 与 hero 温度卡重复的 bstats 行、bbar 条已删（数字首屏只有一处）；榜单收进折叠
    assert 'class="bstats"' not in js
    assert 'class="bbar"' not in js
    assert "fold fold-ranks" in js and "ranksHtml(b)" in js
    # 02 只讲「分布」，不再叫「上涨与下跌」（涨跌家数在首屏温度卡）
    assert '<h2 id="breadthTitle">涨跌分布</h2>' in h
    assert "13 桶分布" in js


def test_today_js_depth_switch_and_glance():
    js = _read("today/static/app.js")
    for k in ("function setDepthTab(name)", "function renderGlance(j)",
              "el.innerHTML = chips.map(", "data-depth=", "[data-depth]"):
        assert k in js, k
    assert "renderGlance(j);\n  setDepthTab(depthTab);" in js
    assert ".depth-pane" in js and "hidden" in js
    # 03 市场状态 / 04 波动·轮动 编号，01/02/05/06/07 在 HTML
    assert 'aria-hidden="true">03+' not in js
    h = _read("today/static/index.html")
    for n in ("01", "02", "05", "06", "07"):
        assert f'aria-hidden="true">{n}</span>' in h, n


def test_today_css_ia_components():
    css = _read("today/static/app.css")
    for k in (".today-overview", ".depth-tabs", ".glance-strip", ".glance-item",
              ".fold-ranks", ".depth-pane[hidden]"):
        assert k in css, k
    # ≤760 时深度标签横向滚动，速览条两列
    assert "grid-template-columns: 1fr 1fr" in css


# ---------------------------------------------------------------- 看股
def test_stock_page_tabs_and_panes():
    h = _read("stock/static/index.html")
    assert 'id="stockTabs"' in h
    for name in ("data", "risk", "tech", "research", "ann", "fin"):
        assert f'data-stab="{name}"' in h, name
        assert f'data-stab-pane="{name}"' in h, name
    assert h.count('class="stock-pane"') == 6          # P5 公告 · 事件 + P6 基本面
    for name in ("risk", "tech", "research", "ann", "fin"):
        assert f'data-stab-pane="{name}" hidden' in h, name
    assert 'data-stab-pane="data" hidden' not in h      # 默认只开「数据 · 表现」
    # 旧卡片 id 都在，且分到对应标签
    i_risk = h.index('data-stab-pane="risk"')
    i_tech = h.index('data-stab-pane="tech"')
    for k in ('id="stockRisk"', 'id="stockIndustry"'):
        assert i_risk < h.index(k) < i_tech, k
    assert i_tech < h.index('id="stockSimilar"') < h.index('id="stockNotesCard"')
    # 一眼看懂 / 关键数据仍在标签之上（第一层）
    assert h.index('id="stockVerdict"') < h.index('id="stockTabs"')
    js = _read("stock/static/app.js")
    assert "function setStockTab(name)" in js and "[data-stab]" in js
    assert "setStockTab('data')" in js


# ---------------------------------------------------------------- 形态对比
def test_compare_result_tabs():
    js = _read("compare/static/app.js")
    assert 'class="res-tabs"' in js
    for name in ("stats", "context", "cases", "replay"):
        assert f'data-res="{name}"' in js, name
        assert f'data-res-pane="{name}"' in js, name
    assert js.count('class="res-pane"') >= 4
    assert "function setResTab(name)" in js and "setResTab('stats')" in js
    # 全市场扫描仍在 cases 面板里；回放仍在 replay 面板；方法留在标签之外
    i_cases = js.index('data-res-pane="cases"')
    i_replay = js.index('data-res-pane="replay"')
    i_method = js.index('<details class="method pro-only">')
    assert i_cases < js.index("scanRows.length") < i_replay
    assert i_replay < js.index('id="replayFold"') < i_method
    css = _read("compare/static/app.css")
    for k in (".res-tabs", ".stock-tabs", ".res-pane[hidden]", ".stock-pane[hidden]"):
        assert k in css, k


# ---------------------------------------------------------------- 服务页冒烟
def test_served_home_has_new_ia_markup():
    spec = importlib.util.spec_from_file_location(
        "atlas_today_app_iatest", os.path.join(ROOT, "today/app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    r = mod.app.test_client().get("/home")
    txt = r.get_data(as_text=True)
    assert r.status_code == 200
    for k in ('id="todayOverview"', 'id="todayDepth"', 'id="glanceStrip"', "window.ATLAS_GUIDE"):
        assert k in txt, k

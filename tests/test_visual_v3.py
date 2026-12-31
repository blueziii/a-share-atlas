# -*- coding: utf-8 -*-
"""视觉 v3「纸本晨报」回归：六条设计约定不靠截图断言，靠 CSS / HTML 里的固定写法。

1. 纸本 token：纸色底 + 墨色字 + 靛蓝交互 + 朱砂印（--seal）
2. 刊头：hero 顶部粗-细双墨线，标题第二词朱砂红（.outline）
3. 版心：.panel 不再套卡片（无边、透明、顶部墨线）
4. 组件：分段按钮黑底反白、标签下划线墨色、速览条无框分栏
5. 刊头示意图 SVG 走 token（.hb-* class），不再写死旧配色
6. 品牌印 / favicon：朱砂印「鉴」
"""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------- today
def test_today_v3_skin_layer():
    css = _read("today/static/app.css")
    for k in ("视觉 v3 · 纸本晨报", "feTurbulence", "--seal: #b23a24",
              ".hero-title .outline { color: var(--seal); -webkit-text-stroke: 0; text-shadow: none; }",
              ".brandmark { border-radius: 0; background: var(--seal); border-color: var(--seal); color: #fbf6e9; }",
              ".hero-card { background: var(--panel); border: 1px solid var(--text); box-shadow: 7px 7px 0 rgba(var(--ink-rgb), .07); }",
              ".head-copy h2 { font-size: 27px; font-weight: 700; letter-spacing: .01em; }",
              ".seg button.on { color: var(--bg); background: var(--text); box-shadow: none; }",
              ".footer { border-top: 3px double var(--line-strong); background: transparent; }",
              ".research-hero h1 em { color: var(--seal); -webkit-text-stroke: 0; }"):
        assert k in css, k
    # 版心：panel 由「卡片」变「墨线分栏」
    i = css.index("视觉 v3 · 纸本晨报")
    layer = css[i:]
    assert ".panel {" in layer and "border-top: 1px solid var(--line-strong);" in layer
    assert "border-radius: 0;" in layer and "box-shadow: none;" in layer
    assert ".panel::before { display: none; }" in layer
    # 旧版荧光黄绿的渐变柱 / 高亮已改平涂
    assert ".pulse-up { background: var(--up); }" in layer
    assert ".hbar.hup { background: var(--up); opacity: .85; }" in layer


def test_today_v3_numerals_georgia():
    css = _read("today/static/app.css")
    assert '--font-num: "Georgia", "Noto Serif SC", "Times New Roman", serif;' in css
    assert "--font-serif: \"Noto Serif SC\"" in css


# ---------------------------------------------------------------- compare
def test_compare_v3_skin_layer():
    css = _read("compare/static/app.css")
    for k in ("视觉 v3 · 纸本晨报", "--seal: #b23a24",
              ".hero-title .outline { color: var(--seal); -webkit-text-stroke: 0; text-shadow: none; }",
              ".hero-card { background: var(--panel); border: 1px solid var(--text); box-shadow: 7px 7px 0 rgba(var(--ink-rgb), .07); }",
              ".toolbar { border-top: 1px solid var(--line); border-bottom: 1px solid var(--text); background: var(--bg); backdrop-filter: none;",
              ".doc { padding: 26px 0 34px; border: 0; background: transparent; box-shadow: none; }",
              ".footer { border-top: 3px double var(--line-strong); background: transparent; }"):
        assert k in css, k
    i = css.index("视觉 v3 · 纸本晨报")
    layer = css[i:]
    assert ".panel::before { display: none; }" in layer
    assert ".case { border: 1px solid var(--line); background: transparent; }" in layer
    assert ".btn-accent { background: var(--text); border-color: var(--text); color: var(--bg); }" in layer
    # 刊头小示意图的配色改走 token
    for k in (".hero-band .hb-band", ".hero-band .hb-edge", ".hero-band .hb-now", ".hero-band .hb-tnow"):
        assert k in layer, k


def test_hero_band_svg_uses_classes_not_literal_colors():
    h = _read("compare/static/index.html")
    for k in ('class="hb-band"', 'class="hb-edge"', 'class="hb-path"', 'class="hb-path2"',
              'class="hb-now"', 'class="hb-dot"', 'class="hb-tnow"', 'class="hb-trange"'):
        assert k in h, k
    i = h.index('<svg class="hero-band"')
    svg = h[i:h.index("</svg>", i)]
    for old in ("#d7f26b", "#c4abff", "#b79bff", "#8d79c8", "#eee9dc", "rgba(238,233,220"):
        assert old not in svg, old


# ---------------------------------------------------------------- stock
def test_stock_v3_skin_layer():
    css = _read("stock/static/app.css")
    for k in ("视觉 v3 · 纸本晨报", ".stock-hero { padding: 24px 0 20px; border-top: 3px solid var(--text); border-bottom: 1px solid var(--text); }",
              ".stock-hero h1 em { color: var(--seal); -webkit-text-stroke: 0; }",
              ".quote-card { border: 1px solid var(--text); background: transparent; box-shadow: 6px 6px 0 rgba(var(--ink-rgb), .06); }",
              ".vcard { background: transparent; border-top: 2px solid var(--text); }",
              ".chart-card .stock-chart { margin: 0; padding: 10px 0 4px; border: 0; border-top: 1px solid var(--line); background: transparent; box-shadow: none; }",
              ".watch-panel { border: 1px solid var(--line); border-top: 2px solid var(--text); background: transparent; }",
              ".stock-to-compare:hover { background: var(--text); color: var(--bg); border-color: var(--text); }"):
        assert k in css, k
    # 旧「浅色主题下把 K 线区压暗」的黑话规则已删（纸本 = 透明底）
    assert ':root[data-theme="light"]' not in css
    assert "--c-ma5: #b86a00;" in css.split(":root[data-theme=\"dark\"]")[0]


# ---------------------------------------------------------------- 品牌印
def test_brandmark_and_favicon_are_seal_red():
    for rel in ("today/static/index.html", "today/static/research.html",
                "compare/static/index.html", "stock/static/index.html"):
        h = _read(rel)
        assert "fill='%23b23a24'" in h, rel            # favicon 朱砂底
        assert "fill='%23d7f26b'" not in h, rel         # 旧荧光黄绿没了
    about = _read("compare/app.py")
    assert "fill='%23b23a24'" in about and "%23d7f26b" not in about


# ---------------------------------------------------------------- 服务端冒烟
def _today_app():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "atlas_today_app_v3test", os.path.join(ROOT, "today/app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_served_pages_default_light_and_research_ok():
    c = _today_app().app.test_client()
    for path in ("/home", "/research"):
        r = c.get(path)
        txt = r.get_data(as_text=True)
        assert r.status_code == 200, path
        assert "content='light'" in txt or 'content="light"' in txt, path
        assert "atlas-theme')==='dark'" in txt, path

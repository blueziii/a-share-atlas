# -*- coding: utf-8 -*-
"""视觉 v3「纸本晨报」主题冒烟：默认浅色（纸本）+ `data-theme="dark"` 夜版。

五个页面（今日 / 看股 / 形态对比 / 我的研究 / 方法与验证）共用一套 token：
- 默认（`<html>` 无属性）= 浅色纸本晨报；
- `<html data-theme="dark">` = 夜版（只覆盖 token，两套主题同一份 CSS）；
- 选择存 `localStorage['atlas-theme']`（'light' / 'dark'）。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAGES = ("today/static/index.html", "today/static/research.html", "today/static/watch.html",
         "compare/static/index.html", "stock/static/index.html")
CSS = ("today/static/app.css", "compare/static/app.css")
JS = ("today/static/app.js", "compare/static/app.js", "stock/static/app.js")
RESEARCH_JS = "today/static/research.js"


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_pages_have_theme_toggle_and_boot_script():
    for rel in PAGES:
        t = _read(rel)
        assert 'id="themeToggle"' in t, rel
        assert "atlas-theme" in t and "data-theme" in t, rel
        # 默认浅色：只有存了 'dark' 才切夜版
        assert "localStorage.getItem('atlas-theme')==='dark'" in t, rel
        assert '<meta name="color-scheme" content="light">' in t, rel
        assert '<meta name="theme-color" content="#f1ece0">' in t, rel
        # 切换按钮在顶栏右侧
        assert t.index('id="themeToggle"') < t.index("</header>"), rel


def test_default_light_tokens_defined():
    for rel in CSS:
        t = _read(rel)
        assert ':root[data-theme="dark"]' in t, rel
        assert ':root[data-theme="light"]' not in t, rel
        for tok in ("--bg: #f1ece0", "--text: #191713", "--accent: #1f4b8c",
                    "--ink-rgb: 28, 25, 19", "--seal: #b23a24",
                    "--surface-bar:", "--c-legend-bg:"):
            assert tok in t, (rel, tok)
        # 深色字面量（alpha 用）全部走 token
        assert "rgba(238, 233, 220," not in t, rel
        assert "rgba(215, 242, 107," not in t, rel
        assert "rgba(255, 255, 255," not in t, rel


def test_dark_tokens_are_override_block():
    t = _read("today/static/app.css")
    i = t.index(':root[data-theme="dark"] {')
    blk = t[i:i + 1600]
    for tok in ("--bg: #101214", "--text: #ece6d6", "--accent: #8fb2f2",
                "--ink-rgb: 236, 229, 213", "--seal: #dd5a3e"):
        assert tok in blk, tok
    # 旧「夜读研究档案」的墨绿 / 荧光黄绿不再出现（today + compare 已整体换新）
    for rel in CSS:
        c = _read(rel)
        assert "#0a0f0d" not in c, rel
        assert "#d7f26b" not in c, rel
        assert "#eee9dc" not in c, rel


def test_js_charts_read_theme_tokens():
    for rel in JS:
        t = _read(rel)
        assert "themeToggle" in t and "localStorage" in t, rel
        assert "--ink-rgb" in t, rel
        # 切换逻辑：默认浅色，点一下切夜版
        assert "getAttribute('data-theme') === 'dark' ? 'light' : 'dark'" in t, rel
    assert "getAttribute('data-theme') === 'dark'" in _read(RESEARCH_JS)
    assert "ma5: _cv('--c-ma5')" in _read("stock/static/app.js")
    assert "legendBg" in _read("compare/static/app.js")
    assert "bandText" in _read("compare/static/app.js")


def test_stock_css_chart_vars():
    t = _read("stock/static/app.css")
    # 浅色默认值 + 夜版覆盖值都在
    assert "--c-ma5: #b86a00;" in t and "--c-ma5: #ffb86b;" in t
    assert "--c-ma10: #1d7bae;" in t and "--c-ma10: #7dd3fc;" in t
    assert "background: var(--c-ma5);" in t and "background: var(--c-ma10);" in t


def test_about_page_has_theme_support():
    sys.path.insert(0, os.path.join(ROOT, "compare"))
    import app as compare_app  # noqa: PLC0415
    r = compare_app.app.test_client().get("/about")
    txt = r.get_data(as_text=True)
    assert "themeToggle" in txt and "atlas-theme" in txt
    assert "localStorage.getItem('atlas-theme')==='dark'" in txt

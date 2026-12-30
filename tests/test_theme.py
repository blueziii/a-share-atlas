# -*- coding: utf-8 -*-
"""白色主题（data-theme="light"）冒烟：三个页面的切换入口 + 三个 CSS 的 token + 图表调色板。"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAGES = ("today/static/index.html", "compare/static/index.html", "stock/static/index.html")
CSS = ("today/static/app.css", "compare/static/app.css")
JS = ("today/static/app.js", "compare/static/app.js", "stock/static/app.js")


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_pages_have_theme_toggle_and_boot_script():
    for rel in PAGES:
        t = _read(rel)
        assert 'id="themeToggle"' in t, rel
        assert "atlas-theme" in t and "data-theme" in t, rel
        # 切换按钮在顶栏右侧
        assert t.index('id="themeToggle"') < t.index("</header>"), rel


def test_light_theme_tokens_defined():
    for rel in CSS:
        t = _read(rel)
        assert ':root[data-theme="light"]' in t, rel
        for tok in ("--bg: #f4f0e4", "--text: #1b2620", "--accent: #557400",
                    "--ink-rgb: 30, 42, 34", "--surface-bar:", "--c-legend-bg:"):
            assert tok in t, (rel, tok)
        # 原来的深色字面量（alpha 用）已经全部改走 token
        assert "rgba(238, 233, 220," not in t, rel
        assert "rgba(215, 242, 107," not in t, rel
        assert "rgba(255, 255, 255," not in t, rel


def test_dark_theme_tokens_untouched():
    t = _read("today/static/app.css")
    assert "--bg: #0a0f0d;" in t and "--text: #eee9dc;" in t and "--accent: #d7f26b;" in t
    assert "--ink-rgb: 238, 233, 220;" in t


def test_js_charts_read_theme_tokens():
    for rel in JS:
        t = _read(rel)
        assert "themeToggle" in t and "localStorage" in t, rel
        assert "--ink-rgb" in t, rel
    assert "ma5: _cv('--c-ma5')" in _read("stock/static/app.js")
    assert "legendBg" in _read("compare/static/app.js")
    assert "bandText" in _read("compare/static/app.js")


def test_stock_css_chart_vars():
    t = _read("stock/static/app.css")
    assert "--c-ma5: #ffb86b;" in t and "--c-ma5: #b86a00;" in t
    assert "background: var(--c-ma5);" in t and "background: var(--c-ma10);" in t


def test_about_page_has_theme_support():
    sys.path.insert(0, os.path.join(ROOT, "compare"))
    import app as compare_app  # noqa: PLC0415
    r = compare_app.app.test_client().get("/about")
    txt = r.get_data(as_text=True)
    assert "themeToggle" in txt and "atlas-theme" in txt

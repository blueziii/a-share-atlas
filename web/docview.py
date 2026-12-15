# -*- coding: utf-8 -*-
"""极简 Markdown → HTML（只覆盖 docs/*.md 用到的语法：
标题 / 列表 / 表格 / 代码块 / 行内代码 / 粗体 / 链接）。不引第三方库。"""
from __future__ import annotations

import html
import re


def _inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    n = len(lines)
    out: list[str] = []
    i = 0

    def cells(row: str):
        return [c.strip() for c in row.strip().strip("|").split("|")]

    while i < n:
        ln = lines[i]
        if ln.strip().startswith("```"):
            j, buf = i + 1, []
            while j < n and not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(buf)) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,4})\s*(.*)$", ln)
        if m:
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if ln.strip().startswith("|") and i + 1 < n and re.match(r"^\|\s*:?-+", lines[i + 1].strip()):
            out.append("<table>")
            out.append("<tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cells(ln)) + "</tr>")
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells(lines[i])) + "</tr>")
                i += 1
            out.append("</table>")
            continue
        if ln.strip().startswith(("- ", "* ")):
            items = []
            while i < n and lines[i].strip().startswith(("- ", "* ")):
                items.append(lines[i].strip()[2:])
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            continue
        if not ln.strip():
            i += 1
            continue
        buf = [ln]
        i += 1
        while (i < n and lines[i].strip() and not lines[i].startswith(("#", "|", "```"))
               and not lines[i].strip().startswith(("- ", "* "))):
            buf.append(lines[i])
            i += 1
        out.append("<p>" + _inline(" ".join(x.strip() for x in buf)) + "</p>")
    return "\n".join(out)

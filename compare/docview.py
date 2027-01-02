# -*- coding: utf-8 -*-
"""极简 Markdown → HTML（只覆盖 docs/*.md 用到的语法：
    标题 / 无序列表 / 有序列表 / 引用 / 表格 / 代码块 / 行内代码 / 粗体 / 链接）。
不引第三方库。"""
from __future__ import annotations

import html
import re


def _safe_href(u: str) -> bool:
    """链接 scheme 白名单：http/https/mailto、相对路径、锚点；javascript: 等一律拒绝。
    输入已经过 html.escape（协议里的冒号不受影响）。"""
    u = u.strip()
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", u):
        return u.split(":", 1)[0].lower() in ("http", "https", "mailto")
    return True                    # 无 scheme：相对路径 / 锚点 / 协议相对，均放行


def _inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)

    def _link(m):
        text, href = m.group(1), m.group(2)
        if not _safe_href(href):
            return text            # 不安全 scheme → 只留纯文本
        return '<a href="%s">%s</a>' % (href, text)

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link, s)
    return s


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    n = len(lines)
    out: list[str] = []
    i = 0

    def cells(row: str):
        """按 | 切单元格，但不切反引号里的 |（例如 |Δlog C|）。"""
        s = row.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        out: list[str] = []
        buf: list[str] = []
        in_code = False
        for ch in s:
            if ch == "`":
                in_code = not in_code
                buf.append(ch)
            elif ch == "|" and not in_code:
                out.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        out.append("".join(buf).strip())
        return out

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
        if ln.strip().startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].lstrip())
                i += 1
            out.append("<blockquote>" + "".join(f"<p>{_inline(x)}</p>" for x in buf if x) + "</blockquote>")
            continue
        if ln.strip().startswith(("- ", "* ")):
            items = []
            while i < n and lines[i].strip().startswith(("- ", "* ")):
                item = lines[i].strip()[2:]
                i += 1
                while i < n and lines[i].strip() and lines[i].startswith(("  ", "\t")):
                    item += " " + lines[i].strip()
                    i += 1
                items.append(item)
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            continue
        m = re.match(r"^\s*\d+\.\s+(.*)$", ln)
        if m:
            items = []
            while i < n:
                mi = re.match(r"^\s*\d+\.\s+(.*)$", lines[i])
                if not mi:
                    break
                item = mi.group(1)
                i += 1
                while i < n and lines[i].strip() and lines[i].startswith(("  ", "\t")):
                    item += " " + lines[i].strip()
                    i += 1
                items.append(item)
            out.append("<ol>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ol>")
            continue
        if not ln.strip():
            i += 1
            continue
        buf = [ln]
        i += 1
        while (i < n and lines[i].strip() and not lines[i].startswith(("#", "|", "```", ">"))
               and not lines[i].strip().startswith(("- ", "* "))
               and not re.match(r"^\s*\d+\.\s+", lines[i])):
            buf.append(lines[i])
            i += 1
        out.append("<p>" + _inline(" ".join(x.strip() for x in buf)) + "</p>")
    return "\n".join(out)

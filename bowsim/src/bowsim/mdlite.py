"""A small, safe Markdown renderer for the wiki pages shown in the workspace.

It covers the subset the wiki uses: headings (with GitHub-style ids), paragraphs,
bold, italic, inline code, links, images, bullet and numbered lists (nested by
indentation), tables, block quotes, fenced code and horizontal rules. The only raw
HTML let through is an anchor of the form ``<a id="name"></a>``. Everything else
is escaped, and link targets are limited to relative paths, ``#`` anchors,
``http(s):`` and ``mailto:``.

Links and images are rewritten by two callables, so the same pages render on
GitHub (as plain ``.md`` files) and inside the app (as ``#learn/page`` routes).
"""
from __future__ import annotations

import html
import re
from typing import Callable, List, Optional

__all__ = ["render", "slugify", "title_of"]

_SAFE_URL = re.compile(r"^(https?:|mailto:|#|[\w./-])", re.I)
_ANCHOR = re.compile(r'&lt;a id="([\w-]+)"&gt;&lt;/a&gt;')


def slugify(text: str) -> str:
    """GitHub's heading-id rule: lower case, drop punctuation, spaces to hyphens."""
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def title_of(md: str) -> str:
    for line in md.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def _url_ok(url: str) -> bool:
    return bool(_SAFE_URL.match(url)) and not url.lower().startswith(("javascript:", "data:"))


class _Inline:
    def __init__(self, link: Callable[[str], str], image: Callable[[str], str]):
        self.link, self.image = link, image

    def __call__(self, text: str) -> str:
        codes: List[str] = []

        def keep(m):
            codes.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
            return f"\x00{len(codes) - 1}\x00"

        text = re.sub(r"`([^`]+)`", keep, text)
        text = html.escape(text, quote=False)
        text = _ANCHOR.sub(r'<a id="\1"></a>', text)

        def img(m):
            alt, url = m.group(1), html.unescape(m.group(2))
            if not _url_ok(url):
                return m.group(0)
            return f'<img src="{html.escape(self.image(url))}" alt="{html.escape(html.unescape(alt))}" loading="lazy">'

        def lnk(m):
            label, url = m.group(1), html.unescape(m.group(2))
            if not _url_ok(url):
                return label
            ext = url.lower().startswith(("http:", "https:"))
            extra = ' target="_blank" rel="noopener"' if ext else ""
            return f'<a href="{html.escape(self.link(url))}"{extra}>{label}</a>'

        text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", img, text)
        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lnk, text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])", r"<em>\1</em>", text)
        return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


_LIST = re.compile(r"^(\s*)([*-]|\d+\.)\s+(.*)$")
_HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HR = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")
_TSEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> List[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def _blocks(lines: List[str], inline: _Inline, ids: Optional[dict]) -> str:
    out: List[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.lstrip().startswith("```"):
            fence = line.strip()[3:].strip()
            body = []
            i += 1
            while i < n and not lines[i].lstrip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            cls = f' class="language-{html.escape(fence)}"' if re.match(r"^[\w+-]+$", fence) else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(body), quote=False)}</code></pre>")
            continue
        m = _HEAD.match(line)
        if m:
            level, text = len(m.group(1)), m.group(2)
            hid = slugify(text)
            if ids is not None:
                k = ids.get(hid, 0)
                ids[hid] = k + 1
                if k:
                    hid = f"{hid}-{k}"
            out.append(f'<h{level} id="{html.escape(hid)}">{inline(text)}</h{level}>')
            i += 1
            continue
        if _HR.match(line):
            out.append("<hr>")
            i += 1
            continue
        if line.lstrip().startswith(">"):
            body = []
            while i < n and lines[i].lstrip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{_blocks(body, inline, ids)}</blockquote>")
            continue
        if "|" in line and i + 1 < n and _TSEP.match(lines[i + 1]):
            head = _cells(line)
            aligns = []
            for c in _cells(lines[i + 1]):
                aligns.append("right" if c.endswith(":") and not c.startswith(":")
                              else "center" if c.startswith(":") and c.endswith(":") else "")
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_cells(lines[i]))
                i += 1

            def td(tag, c, j):
                a = aligns[j] if j < len(aligns) else ""
                st = f' style="text-align:{a}"' if a else ""
                return f"<{tag}{st}>{inline(c)}</{tag}>"

            th = "".join(td("th", c, j) for j, c in enumerate(head))
            body = "".join("<tr>" + "".join(td("td", c, j) for j, c in enumerate(r)) + "</tr>" for r in rows)
            out.append(f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')
            continue
        m = _LIST.match(line)
        if m:
            base = len(m.group(1))
            ordered = m.group(2)[0].isdigit()
            items: List[List[str]] = []
            while i < n:
                m2 = _LIST.match(lines[i])
                if m2 and len(m2.group(1)) == base and m2.group(2)[0].isdigit() == ordered:
                    items.append([m2.group(3)])
                    content_indent = len(lines[i]) - len(m2.group(3))
                    i += 1
                    continue
                if not lines[i].strip():
                    # a blank line continues the item only if indented text follows
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and len(lines[j]) - len(lines[j].lstrip()) > base:
                        items[-1].append("")
                        i += 1
                        continue
                    m3 = _LIST.match(lines[j]) if j < n else None
                    if m3 and len(m3.group(1)) == base and m3.group(2)[0].isdigit() == ordered:
                        i = j  # a loose list: the next item follows a blank line
                        continue
                    break
                indent = len(lines[i]) - len(lines[i].lstrip())
                if indent > base:
                    items[-1].append(lines[i][min(indent, content_indent):])
                    i += 1
                    continue
                if _LIST.match(lines[i]) or _HEAD.match(lines[i]) or _HR.match(lines[i]):
                    break
                items[-1].append(lines[i].strip())  # lazy continuation
                i += 1
            tag = "ol" if ordered else "ul"
            lis = []
            for it in items:
                inner = _blocks(it, inline, ids)
                if inner.startswith("<p>") and inner.count("<p>") == 1 and inner.endswith("</p>"):
                    inner = inner[3:-4]
                elif inner.startswith("<p>") and inner.find("</p>") > 0:
                    k = inner.find("</p>")
                    if "<p>" not in inner[k:]:
                        inner = inner[3:k] + inner[k + 4:]
                lis.append(f"<li>{inner}</li>")
            out.append(f"<{tag}>{''.join(lis)}</{tag}>")
            continue
        para = []
        while i < n and lines[i].strip() and not (
                _HEAD.match(lines[i]) or _HR.match(lines[i]) or _LIST.match(lines[i])
                or lines[i].lstrip().startswith((">", "```"))):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def render(md: str, link: Callable[[str], str] = lambda u: u,
           image: Callable[[str], str] = lambda u: u) -> str:
    """Render wiki Markdown to an HTML fragment.

    ``link`` and ``image`` rewrite link and image targets (for example ``page.md``
    to ``#learn/page`` and ``img/x.svg`` to ``/wiki/img/x.svg``).
    """
    return _blocks(md.replace("\r\n", "\n").split("\n"), _Inline(link, image), {})

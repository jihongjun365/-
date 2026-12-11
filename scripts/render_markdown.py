#!/usr/bin/env python3
"""Render the project Markdown guide to a standalone, readable HTML page.

This intentionally supports the small Markdown feature set used by the guide,
without requiring third-party packages or a network connection.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit


INLINE_RE = re.compile(
    r"(`[^`]+`|\[[^\]]+\]\([^\s)]+(?:\s+[^)]*)?\)|\*\*.+?\*\*|(?<!\*)\*[^*]+\*)"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def inline(text: str) -> str:
    """Render safe inline Markdown constructs used in the report."""
    out: list[str] = []
    pos = 0
    for match in INLINE_RE.finditer(text):
        out.append(html.escape(text[pos:match.start()], quote=False))
        token = match.group(0)
        if token.startswith("`"):
            out.append(f"<code>{html.escape(token[1:-1], quote=False)}</code>")
        elif token.startswith("["):
            link = re.fullmatch(r"\[([^\]]+)\]\(([^\s)]+)(?:\s+[^)]*)?\)", token)
            if link:
                label, href = link.groups()
                if urlsplit(href).scheme.lower() not in {"http", "https"}:
                    out.append(html.escape(label, quote=False))
                else:
                    safe_href = html.escape(href, quote=True)
                    out.append(f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer">{inline(label)}</a>')
            else:
                out.append(html.escape(token, quote=False))
        elif token.startswith("**"):
            out.append(f"<strong>{inline(token[2:-2])}</strong>")
        else:
            out.append(f"<em>{inline(token[1:-1])}</em>")
        pos = match.end()
    out.append(html.escape(text[pos:], quote=False))
    return "".join(out)


def slugify(text: str) -> str:
    # Keep Chinese and Latin text in IDs, dropping Markdown punctuation.
    plain = re.sub(r"[`*_\[\](){}]", "", text).strip().lower()
    plain = re.sub(r"[^\w\u4e00-\u9fff -]", "", plain)
    return re.sub(r"[\s]+", "-", plain) or "section"


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_table_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in cells)


def render_markdown(source: str) -> str:
    lines = source.splitlines()
    out: list[str] = []
    i = 0
    in_list = False
    list_tag = "ul"
    list_re = re.compile(r"^\s*(?:-\s+|\d+\.\s+)")

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            out.append(f"</{list_tag}>")
            in_list = False

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            close_list()
            i += 1
            continue

        if line.startswith("```"):
            close_list()
            language = line[3:].strip()
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            klass = f' class="language-{html.escape(language, quote=True)}"' if language else ""
            out.append(f"<pre><code{klass}>{html.escape(chr(10).join(code))}</code></pre>")
            continue

        heading = HEADING_RE.match(line)
        if heading:
            close_list()
            level = len(heading.group(1))
            title = heading.group(2)
            out.append(f'<h{level} id="{html.escape(slugify(title), quote=True)}">{inline(title)}</h{level}>')
            i += 1
            continue

        if line.lstrip().startswith(">"):
            close_list()
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            content = " ".join(part.strip() for part in quote_lines)
            out.append(f"<blockquote><p>{inline(content)}</p></blockquote>")
            continue

        if line.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]):
            close_list()
            headers = split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            out.append('<div class="table-wrap"><table><thead><tr>')
            out.extend(f"<th scope=\"col\">{inline(cell)}</th>" for cell in headers)
            out.append("</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>")
                for col in range(len(headers)):
                    cell = row[col] if col < len(row) else ""
                    out.append(f"<td>{inline(cell)}</td>")
                out.append("</tr>")
            out.append("</tbody></table></div>")
            continue

        if list_re.match(line):
            next_tag = "ol" if re.match(r"^\s*\d+\.\s+", line) else "ul"
            if in_list and list_tag != next_tag:
                close_list()
            if not in_list:
                list_tag = next_tag
                out.append(f'<{list_tag} class="content-list">')
                in_list = True
            item = re.sub(r"^\s*(?:-\s+|\d+\.\s+)", "", line)
            out.append(f"<li>{inline(item)}</li>")
            i += 1
            continue
        close_list()

        # Join ordinary wrapped source lines into a single paragraph.
        paragraph = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip():
            nxt = lines[i]
            if (HEADING_RE.match(nxt) or nxt.startswith("```") or
                    nxt.lstrip().startswith(">") or list_re.match(nxt) or
                    (nxt.startswith("|") and i + 1 < len(lines) and is_table_separator(lines[i + 1]))):
                break
            paragraph.append(nxt.strip())
            i += 1
        out.append(f"<p>{inline(' '.join(paragraph))}</p>")

    close_list()
    return "\n".join(out)


STYLE = r"""
:root{color-scheme:light;--bg:#f5f7fa;--paper:#fff;--text:#202832;--muted:#5b6875;--line:#dce3ea;--accent:#176b61;--accent-soft:#e8f3f0;--code:#f0f3f6;--shadow:0 10px 36px rgba(31,48,61,.08)}
:root[data-theme="dark"]{color-scheme:dark;--bg:#11171c;--paper:#192127;--text:#e8edf0;--muted:#aab6be;--line:#34414b;--accent:#72d2bd;--accent-soft:#203b38;--code:#11191f;--shadow:0 10px 36px rgba(0,0,0,.25)}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:88px}body{margin:0;background:var(--bg);color:var(--text);font:17px/1.78 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans SC","PingFang SC","Microsoft YaHei",sans-serif}
.topbar{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--paper) 93%,transparent);backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}.topbar-inner{max-width:1200px;margin:auto;padding:12px 24px;display:flex;align-items:center;justify-content:space-between;gap:14px}.brand{font-size:14px;font-weight:700;letter-spacing:.02em;color:var(--muted)}.tools{display:flex;gap:8px}.tool-btn{border:1px solid var(--line);background:var(--paper);color:var(--text);border-radius:9px;padding:8px 12px;font:inherit;font-size:14px;cursor:pointer}.tool-btn:hover{border-color:var(--accent);color:var(--accent)}
.layout{max-width:1200px;margin:38px auto;padding:0 24px;display:grid;grid-template-columns:245px minmax(0,1fr);gap:34px;align-items:start}.toc{position:sticky;top:78px;max-height:calc(100vh - 100px);overflow:auto;background:var(--paper);border:1px solid var(--line);border-radius:14px;padding:18px 16px;box-shadow:var(--shadow)}.toc h2{font-size:14px;margin:0 0 9px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}.toc ol{margin:0;padding-left:20px}.toc li{padding:2px 0;font-size:13px;line-height:1.45}.toc a{color:var(--muted);text-decoration:none}.toc a:hover{color:var(--accent)}.toc .level-3{margin-left:8px;font-size:12px}
article{min-width:0;background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:clamp(26px,5vw,68px);box-shadow:var(--shadow)}article h1{font-size:clamp(32px,4vw,48px);line-height:1.2;letter-spacing:-.035em;margin:0 0 24px;color:var(--text)}article h2{font-size:clamp(24px,3vw,32px);line-height:1.35;margin:2.3em 0 .7em;padding-bottom:.35em;border-bottom:1px solid var(--line);letter-spacing:-.02em}article h3{font-size:21px;line-height:1.4;margin:1.8em 0 .6em;color:var(--accent)}article h4{font-size:18px;margin:1.5em 0 .5em}p{margin:.8em 0}a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:3px}a:hover{text-decoration-thickness:2px}strong{font-weight:700}blockquote{margin:1.3em 0;padding:14px 20px;border-left:4px solid var(--accent);background:var(--accent-soft);border-radius:0 10px 10px 0;color:var(--text)}blockquote p{margin:.2em 0}.content-list{padding-left:1.5em;margin:.7em 0 1.1em}.content-list li{padding-left:.25em;margin:.35em 0}code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;background:var(--code);padding:.14em .38em;border-radius:5px;font-size:.88em}pre{overflow:auto;background:var(--code);padding:18px 20px;border-radius:10px;border:1px solid var(--line);font-size:14px;line-height:1.55}pre code{padding:0;background:none}.table-wrap{overflow-x:auto;margin:1.1em 0 1.6em;border:1px solid var(--line);border-radius:10px}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.6;min-width:560px}th,td{text-align:left;vertical-align:top;padding:11px 13px;border-bottom:1px solid var(--line)}th{background:var(--accent-soft);font-weight:700}tr:last-child td{border-bottom:0}td:first-child{font-weight:600}hr{border:0;border-top:1px solid var(--line);margin:2em 0}.back-top{position:fixed;right:22px;bottom:22px;background:var(--accent);color:#fff;text-decoration:none;padding:9px 13px;border-radius:999px;font-size:14px;box-shadow:var(--shadow)}footer{text-align:center;color:var(--muted);font-size:13px;padding:25px}
@media(max-width:900px){.layout{grid-template-columns:1fr;margin:18px auto}.toc{position:relative;top:auto;max-height:260px}.layout{gap:16px}article{padding:26px}}@media(max-width:600px){body{font-size:16px}.topbar-inner{padding:10px 14px}.brand{max-width:55%;line-height:1.3}.layout{padding:0 10px}.toc{padding:14px}article{padding:22px 18px;border-radius:12px}article h2{margin-top:1.8em}.tools .tool-btn{padding:7px 9px;font-size:12px}}
@media print{body{background:#fff;color:#111;font-size:11pt}.topbar,.toc,.back-top{display:none!important}.layout{display:block;max-width:none;margin:0;padding:0}article{border:0;box-shadow:none;padding:0}a{color:#111;text-decoration:underline}a[href^="http"]:after{content:" (" attr(href) ")";font-size:8pt;word-break:break-all}table{font-size:9pt;min-width:0}th,td{padding:6px;border:1px solid #bbb}h2,h3{break-after:avoid}tr,blockquote,pre{break-inside:avoid}}
"""


SCRIPT = r"""
const toc=document.querySelector('#toc-list');
const headings=[...document.querySelectorAll('article h2,article h3')];
headings.forEach((h,i)=>{if(!h.id)h.id='section-'+i;const li=document.createElement('li');if(h.tagName==='H3')li.className='level-3';const a=document.createElement('a');a.href='#'+h.id;a.textContent=h.textContent;li.appendChild(a);toc.appendChild(li)});
const root=document.documentElement;const saved=localStorage.getItem('reading-theme');if(saved)root.dataset.theme=saved;
document.querySelector('#theme-toggle').addEventListener('click',()=>{root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';localStorage.setItem('reading-theme',root.dataset.theme)});
document.querySelector('#print-page').addEventListener('click',()=>window.print());
"""


def page(title: str, body: str, source_name: str) -> str:
    safe_title = html.escape(title, quote=True)
    safe_source = html.escape(source_name, quote=False)
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="description" content="Anthropic 与 Ray Dalio 视角下重新理解 AI：中文阅读版">
<title>{safe_title}</title>
<style>{STYLE}</style>
</head>
<body id="top">
<header class="topbar"><div class="topbar-inner"><div class="brand">AI 重新理解手册 · 阅读版</div><div class="tools"><button class="tool-btn" id="theme-toggle" type="button" aria-label="切换明暗主题">切换明暗</button><button class="tool-btn" id="print-page" type="button">打印 / 保存 PDF</button></div></div></header>
<div class="layout"><nav class="toc" aria-label="页面目录"><h2>目录</h2><ol id="toc-list"></ol></nav><article>{body}<footer>由 <code>{safe_source}</code> 自动生成 · 可通过仓库中的 <code>python scripts/render_markdown.py</code> 重新生成</footer></article></div>
<a class="back-top" href="#top">回到顶部 ↑</a>
<script>{SCRIPT}</script>
</body></html>'''


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    source = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "AI_REFRAMED_ANTHROPIC_DALIO_CN.md"
    target = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else root / "AI_REFRAMED_ANTHROPIC_DALIO_CN.html"
    if not source.is_file():
        print(f"Markdown source not found: {source}", file=sys.stderr)
        return 2
    markdown = source.read_text(encoding="utf-8")
    title_match = re.search(r"^#\s+(.+)$", markdown, re.MULTILINE)
    title = title_match.group(1) if title_match else source.stem
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(title, render_markdown(markdown), source.name), encoding="utf-8")
    print(f"Rendered {source.relative_to(root) if source.is_relative_to(root) else source} -> {target.relative_to(root) if target.is_relative_to(root) else target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

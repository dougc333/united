"""Blocks to HTML. Every element carries its block id and its box, so any text can be traced back to the page.

Page style is cut down from geha/coverage_policy_kit/renderer.py.
"""
import html

CSS = """body{font:14px/1.45 -apple-system,"Segoe UI","Noto Sans",sans-serif;color:#111;margin:0;background:#fff}
article{max-width:820px;margin:0 auto;padding:28px 40px}
h1{font-size:1.7em;margin:.5em 0 .35em}h2{font-size:1.35em;margin:.8em 0 .3em}h3{font-size:1.1em;margin:.8em 0 .25em}
p{margin:.45em 0}ul,ol{list-style:none;margin:.3em 0;padding-left:1.5em}li{margin:.2em 0;position:relative}
li>.m{position:absolute;left:-1.5em}table{border-collapse:collapse;margin:.7em 0;width:100%}
td,th{border:1px solid #999;padding:4px 8px;vertical-align:top;text-align:left}
figure{border:1px dashed #bbb;height:40px;margin:.7em 0}footer{border-top:1px solid #ccc;margin-top:1.2em;color:#555;font-size:.85em}aside{color:#aaa}"""


def _attrs(b):
    box = f' data-box="{",".join(str(v) for v in b["box"])}"' if b.get("box") else ""
    return f' id="{b["id"]}"{box} data-size="{b.get("size") or 0}"'


def heading_level(b, blocks):
    """h1 to h3 from the size on this page. sections.py ranks sizes again over the whole document."""
    if b.get("level_set"):
        return b["level_set"]
    sizes = sorted({round(x["size"]) for x in blocks if x["type"] == "heading"}, reverse=True)
    return min(3, 1 + sizes.index(round(b["size"]))) if round(b["size"]) in sizes else 3


# checkbox and tick signs stay as they are, also when the PDF stores them as letters of a symbol font; other signs become a plain bullet
BOXES = {**{c: c for c in "☐□❏❑❒☑☒✓✔✗✘"}, "\uf0a8": "☐", "\uf06f": "☐", "\uf071": "❑", "\uf072": "❒", "\uf0fe": "☑", "\uf0fd": "☒", "\uf0fc": "✓"}
LEFT, UP = "<<", "^^"  # a cell that belongs to the wider cell on its left, or the taller cell above it


def table_rows(rows):
    """Table rows as HTML, with colspan and rowspan for the marks above."""
    out = []
    no_names = len(rows) > 1 and not any((c or "").replace(LEFT, "").strip() for c in rows[0]) and UP not in rows[1]  # a table without printed column names
    for i, r in enumerate(rows):
        if no_names and not i:
            continue
        line, t = "", "td" if i else "th"
        for j, c in enumerate(r):
            if c == LEFT and j or c == UP and i:
                continue
            wide = next((k for k in range(1, len(r) - j) if r[j + k] != LEFT), len(r) - j)
            tall = next((k for k in range(1, len(rows) - i) if j >= len(rows[i + k]) or rows[i + k][j] != UP), len(rows) - i)
            line += f"<{t}{f' colspan={wide}' if wide > 1 else ''}{f' rowspan={tall}' if tall > 1 else ''}>{html.escape(c or '').replace(chr(10), '<br>')}</{t}>"
        out.append(f"<tr>{line}</tr>")
    return "".join(out)


def body_html(blocks):
    out, open_lists = [], 0
    for b in blocks:
        e, a = html.escape(b.get("text") or "", quote=False), _attrs(b)
        want = b.get("level", 1) if b["type"] == "item" else 0
        while open_lists > want:
            out.append("</ul>")
            open_lists -= 1
        while open_lists < want:
            out.append("<ul>")
            open_lists += 1
        if b["type"] == "heading":
            n = heading_level(b, blocks)
            out.append(f"<h{n}{a}>{e}</h{n}>")
        elif b["type"] == "item":
            m = b.get("marker") or "\u2022"
            m = BOXES[m] if m in BOXES else m if m.isascii() and m != "o" else "\u2022" if m != "o" else "\u25e6"
            out.append(f'<li{a}><span class="m">{html.escape(m)}</span>{e}</li>')
        elif b["type"] == "table":
            out.append(f"<table{a}>{table_rows(b['rows'])}</table>")
        elif b["type"] == "figure":
            out.append(f'<figure{a}></figure>')
        elif b["type"] == "footer":
            out.append(f"<footer{a}>{e}</footer>")
        elif b["type"] == "watermark":
            out.append(f"<aside{a}>{e}</aside>")
        else:
            out.append(f"<p{a}>{e}</p>")
    out += ["</ul>"] * open_lists
    return "\n".join(out)


def page_html(blocks, title, page_no, language="en"):
    rtl = ' dir="rtl"' if language in ("ar", "fa", "ur", "he") else ""
    return (f'<!doctype html>\n<html lang="{language}"{rtl}><head><meta charset="utf-8"><title>{html.escape(title)} page {page_no}</title><style>{CSS}</style></head>\n'
            f'<body><article data-page="{page_no}">\n{body_html(blocks)}\n</article></body></html>\n')

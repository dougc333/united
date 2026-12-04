#!/usr/bin/env python3
"""Extract the UHC enrollment-guide PDF into one styled HTML page per PDF page."""
import os, html, re
import pdfplumber

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/Users/dc/united/pdfs/www.uhc.com/communityplan/assets/plandocuments/2025/enrollmentkit/en/2025-HI-EK-H2406-051-000-EN.pdf"

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e8e8ee;font-family:Georgia,'Times New Roman',serif;color:#3b3654}
.page{box-shadow:0 2px 18px rgba(0,0,0,.18);background:#fff;width:820px;max-width:calc(100vw - 24px);
  min-height:1140px;margin:0 auto 28px;padding:46px 52px;}
.page-top{display:flex;justify-content:space-between;font-family:'Helvetica Neue',Arial,sans-serif;
  font-size:12px;letter-spacing:1px;color:#7b6f9b;text-transform:uppercase;border-bottom:3px solid #2f2a5a;padding-bottom:10px}
h1.title{font-family:Georgia,serif;font-size:38px;line-height:1.1;color:#2f2a5a;margin:30px 0 8px;font-weight:700}
h2.sub{font-family:'Helvetica Neue',Arial,sans-serif;font-size:19px;font-weight:700;color:#2f2a5a;margin:22px 0 6px;line-height:1.3}
p.body{font-family:'Helvetica Neue',Arial,sans-serif;font-size:14.5px;line-height:1.62;color:#4a4663;margin:12px 0;max-width:66ch}
table.grid{width:100%;border-collapse:collapse;font-family:'Helvetica Neue',Arial,sans-serif;font-size:13.5px;margin:16px 0 4px;table-layout:auto}
table.grid td{padding:10px 12px;border-bottom:1px solid #d7d4e4;vertical-align:top;color:#3a3652}
table.grid tr:last-child td{border-bottom:1px solid #b9b4cc}
table.grid tr:nth-child(even) td{background:#faf9fd}
.pagenum{text-align:center;font-family:'Helvetica Neue',Arial,sans-serif;font-size:11px;color:#9a95ae;padding-top:18px;letter-spacing:1px}
.index-list a{display:block;padding:11px 16px;text-decoration:none;color:#2f2a5a;border-bottom:1px solid #e2dff0}
.index-list a:hover{background:#f4f2fb}
.index-list a b{font-family:'Helvetica Neue',Arial,sans-serif;font-size:14px}
.index-list a span{color:#8a85a0;font-size:12px;font-family:'Helvetica Neue',Arial,sans-serif;float:right}
"""

def esc(s):
    return html.escape(s, quote=False)

def split_lines(words):
    groups = {}
    for w in words:
        key = round(w["top"] / 2)
        groups.setdefault(key, []).append(w)
    lines = []
    for key in sorted(groups):
        ws = sorted(groups[key], key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in ws)
        lines.append({
            "text": text,
            "size": max(w.get("size", 12) for w in ws),
            "top": min(w["top"] for w in ws),
        })
    return lines

def classify(size):
    if size >= 26: return "title"
    if size >= 14: return "sub"
    return "body"

def table_html(tables):
    parts = []
    for t in tables:
        rows = [r for r in t if any((c or "").strip() for c in r)]
        if not rows:
            continue
        parts.append('<table class="grid">')
        for r in rows:
            cells = ["" if c is None else str(c) for c in r]
            parts.append("<tr>" + "".join(f"<td>{esc(c).replace(chr(10),'<br>')}</td>" for c in cells) + "</tr>")
        parts.append("</table>")
    return "\n".join(parts)

def body_blocks(page):
    words = page.extract_words(use_text_flow=False)
    blocks = []
    for ln in split_lines(words):
        t = ln["text"].strip()
        if not t:
            continue
        if re.fullmatch(r"Page\s+\d+\s+of\s+\d+", t) or re.fullmatch(r"\d{1,2}", t):
            continue
        cls = classify(ln["size"])
        esc_t = esc(t)
        if cls == "title":
            blocks.append(f'<h1 class="title">{esc_t}</h1>')
        elif cls == "sub":
            blocks.append(f'<h2 class="sub">{esc_t}</h2>')
        else:
            blocks.append(f'<p class="body">{esc_t}</p>')
    return blocks

def build():
    with pdfplumber.open(SRC) as pdf:
        total = len(pdf.pages)
        idx = []
        for i, page in enumerate(pdf.pages):
            pageno = i + 1
            tables = [t for t in page.extract_tables()
                      if any(any((c or "").strip() for c in r) for r in t)]
            blocks = body_blocks(page)
            t_html = table_html(tables)
            if t_html:
                blocks.append(t_html)
            content = "\n".join(blocks)
            html_page = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page {pageno} of {total} — UHC Dual Complete HI-S001</title>
<style>{CSS}</style>
</head>
<body>
<div class="page">
  <div class="page-top"><span>UHC Dual Complete HI-S001 (PPO D-SNP)</span><span>Page {pageno} of {total}</span></div>
  {content}
  <div class="pagenum">— {pageno} —</div>
</div>
</body></html>"""
            with open(os.path.join(HERE, f"page-{pageno:02d}.html"), "w") as f:
                f.write(html_page)
            idx.append((pageno, tables))
        links = "\n".join(
            f'<a href="page-{n:02d}.html"><b>Page {n:02d}</b><span>{len(t)} table(s)</span></a>'
            for n, t in idx)
        index = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UHC Dual Complete HI-S001 — Pages</title><style>{CSS}</style>
</head><body>
<div class="page">
<div class="page-top"><span>UHC Dual Complete HI-S001 (PPO D-SNP)</span><span>Enrollment Guide</span></div>
<h1 class="title">UHC Enrollment Guide</h1>
<p class="body">One HTML page per PDF page — {total} pages total.</p>
<div class="index-list" style="margin-top:18px">{links}</div>
</div></body></html>"""
        with open(os.path.join(HERE, "index.html"), "w") as f:
            f.write(index)
        print("generated", total, "pages + index")

if __name__ == "__main__":
    build()

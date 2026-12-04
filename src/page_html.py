#!/usr/bin/env python3
"""One PDF page as a self-contained HTML file (PyMuPDF only, a few ms to ~100 ms per page).

    bin/py src/page_html.py <pdf> <page> [--mode overlay] [--out file.html]

Modes
  image    the rendered page as an <img>: looks identical, text is not selectable
  overlay  the rendered page with the real text on top, invisible but selectable/searchable: looks identical AND has text
  text     PyMuPDF's own HTML: the text placed where it is on the page; shaded boxes, rules and tables are not drawn
  svg      the page as vector SVG: text and drawings kept, scales without blur (heavier)
  flow     semantic XHTML (headings, paragraphs); layout is not kept
Used by table-review/server.py (/api/pagehtml) and the page_html tool in src/mcp_server.py.
"""
from __future__ import annotations

import argparse
import base64
import html
from pathlib import Path

MODES = ("overlay", "image", "text", "svg", "flow")


def _png(page, dpi: int) -> str:
    return base64.b64encode(page.get_pixmap(dpi=dpi).tobytes("png")).decode()


def _overlay_spans(page) -> str:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for line in b.get("lines", []):
            for s in line["spans"]:
                if not s["text"].strip():
                    continue
                x0, y0, x1, y1 = s["bbox"]
                out.append(f'<span style="left:{x0:.1f}px;top:{y0:.1f}px;font-size:{s["size"]:.1f}px;'
                           f'width:{x1 - x0:.1f}px;height:{y1 - y0:.1f}px">{html.escape(s["text"])}</span>')
    return "".join(out)


def page_html(pdf: str | Path, page_no: int, mode: str = "overlay", dpi: int = 110) -> str:
    """HTML for page `page_no` (1-based) of `pdf`."""
    import pymupdf
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    with pymupdf.open(pdf) as doc:
        if not 1 <= page_no <= len(doc):
            raise ValueError(f"page {page_no} not in 1..{len(doc)}")
        page = doc[page_no - 1]
        w, h = page.rect.width, page.rect.height
        title = html.escape(f"{Path(pdf).name} - page {page_no}")
        head = f'<!doctype html><meta charset="utf-8"><title>{title}</title>'
        box = f"position:relative;width:{w:.0f}px;height:{h:.0f}px;margin:0 auto;background:#fff"
        if mode == "image":
            body = f'<img src="data:image/png;base64,{_png(page, dpi)}" style="width:{w:.0f}px;height:{h:.0f}px;display:block">'
        elif mode == "overlay":
            body = (f'<div style="{box}"><img src="data:image/png;base64,{_png(page, dpi)}" style="width:100%;height:100%;display:block">'
                    f'<div class="t">{_overlay_spans(page)}</div></div>')
            head += ('<style>.t span{position:absolute;color:transparent;white-space:pre;line-height:1;overflow:hidden}'
                     '.t span::selection{background:#1a56db55;color:transparent}</style>')
        elif mode == "text":
            body = page.get_text("html")
        elif mode == "svg":
            body = f'<div style="{box}">{page.get_svg_image()}</div>'
        else:
            body = f'<div style="max-width:800px;margin:1em auto;font:15px/1.4 sans-serif">{page.get_text("xhtml")}</div>'
        return head + body


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("page", type=int)
    ap.add_argument("--mode", choices=MODES, default="overlay")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = Path(a.out or f"{Path(a.pdf).stem}-p{a.page}-{a.mode}.html")
    out.write_text(page_html(a.pdf, a.page, a.mode), encoding="utf-8")
    print(f"{out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()

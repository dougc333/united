"""Reader 2: Docling. Its layout model finds the blocks and their order; the words still come from the PDF.

The rule "Docling decides structure, never wording" is from geha/table_reviewer/server/page_text.py.
"""
import pymupdf

from blocks import segments_of, text_of
from page_html import LEFT, UP
from read_pymupdf import _RTL, _mirror, list_levels, logical, number, words_on

_converter = None
_KINDS = {"title": "heading", "section_header": "heading", "list_item": "item", "page_footer": "footer", "page_header": "footer", "footnote": "paragraph"}


def _docling():
    global _converter
    if _converter is None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        options = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        _converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
    return _converter


def read(page_pdf):
    doc = _docling().convert(str(page_pdf)).document
    with pymupdf.open(page_pdf) as pdf:
        width, height = pdf[0].rect.width, pdf[0].rect.height
        words, slanted = words_on(pdf[0])
    rtl = sum(bool(_RTL.search(w[4])) for w in words) > 0.5 * max(1, len(words))
    words = words if rtl else logical(words)
    left_over, blocks = list(words), []

    def take(box, pad=1.5):
        inside = [w for w in left_over if box.l - pad <= (w[0] + w[2]) / 2 <= box.r + pad and box.t - pad <= (w[1] + w[3]) / 2 <= box.b + pad]
        for w in inside:
            left_over.remove(w)
        return inside

    from docling_core.types.doc import ContentLayer
    for item, _ in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}):
        kind = item.label.value
        if not getattr(item, "prov", None):
            continue
        box = item.prov[0].bbox.to_top_left_origin(height)
        where = [round(v, 1) for v in (box.l, box.t, box.r, box.b)]
        if kind == "table":
            grid = [["" for _ in range(item.data.num_cols)] for _ in range(item.data.num_rows)]
            for c in item.data.table_cells:
                for r in range(c.start_row_offset_idx, c.end_row_offset_idx):
                    for k in range(c.start_col_offset_idx, c.end_col_offset_idx):
                        grid[r][k] = LEFT if k > c.start_col_offset_idx else UP if r > c.start_row_offset_idx else " ".join(c.text.split())
            take(box)
            if item.data.num_cols >= 2 and item.data.num_rows >= 2:
                blocks.append({"type": "table", "rows": grid, "text": "", "box": where, "size": 10})
                continue
        if kind in ("picture", "chart"):
            continue  # printed words over a picture are picked up as left over
        own = take(box)
        if not own:
            continue
        blocks.append(_block(own, _KINDS.get(kind, "paragraph"), where, rtl, width))
    # Printed words no Docling box covers (it drops lines at times): put each back before the first block below it.
    rest = segments_of(_mirror(left_over, width) if rtl else left_over) if left_over else []
    for s in rest:
        b = _block(s["words"], "paragraph", [round(v, 1) for v in (s["left"], s["top"], s["right"], s["bottom"])], False, width)
        if s["top"] > 0.925 * height or s["bottom"] < 0.05 * height:
            blocks.append({**b, "type": "footer"})
            continue
        k = next((i for i, o in enumerate(blocks) if o["box"][1] >= s["top"] - 1 and o["type"] != "footer"), len(blocks))
        blocks.insert(k, b)
    list_levels(blocks)
    if slanted:
        blocks.append({"type": "watermark", "text": " ".join(slanted), "box": None, "size": 0})
    return number([b for b in blocks if b["type"] != "footer"] + [b for b in blocks if b["type"] == "footer"])


def _block(words, kind, where, rtl, width):
    segments = segments_of(_mirror(words, width) if rtl else words)
    first = segments[0]
    b = {"type": kind, "text": text_of(segments), "box": where, "size": first["size"], "bold": first["bold"], "lines": len(segments)}
    if kind == "item":
        b.update(marker=first.get("marker", "\u2022"), indent=round(first.get("mark_left", first["left"])))
    elif "marker" in first:
        b["text"] = f"{first['marker']} {b['text']}"
    return b

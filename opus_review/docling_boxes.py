"""Docling's reading of the 300 pages, with a box for every block: docling/<page id>.json. Finished pages are skipped.

    HF_HUB_OFFLINE=1 nice /Users/dc/geha/.venv/bin/python docling_boxes.py

Docling's standard settings (its own OCR where a page is a picture). Boxes are parts of the page's width and height, from the top-left.
The format follows colab_ui/docling_run.py.
"""
import json, logging, tempfile, time
from pathlib import Path
import pymupdf
from server import HERE, UNITED, pages


def main():
    from importlib.metadata import version
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc import ContentLayer, PictureItem
    logging.disable(logging.WARNING)
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=PdfPipelineOptions())})
    tmp, t = Path(tempfile.mkdtemp()) / "page.pdf", time.time()
    todo = [p for p in pages() if not (HERE / f"docling/{p['id']}.json").exists()]
    print(len(todo), "pages to read", flush=True)
    for i, p in enumerate(todo, 1):
        rec = {"reader": f"docling {version('docling')}", "items": []}
        try:
            with pymupdf.open(UNITED / p["rel_path"]) as d:
                d.select([p["page"] - 1])
                if d[0].rotation: d[0].remove_rotation()
                d.save(tmp)
            doc = conv.convert(str(tmp)).document
            wide, high = doc.pages[1].size.width, doc.pages[1].size.height
            for item, depth in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}, traverse_pictures=True):
                if not getattr(item, "prov", None): continue
                b = item.prov[0].bbox.to_top_left_origin(high)
                r = {"label": item.label.value, "level": getattr(item, "level", None), "marker": getattr(item, "marker", None), "text": getattr(item, "text", "") or "",
                     "box": [round(b.l / wide, 4), round(b.t / high, 4), round(b.r / wide, 4), round(b.b / high, 4)], "in_picture": bool(item.parent and isinstance(item.parent.resolve(doc), PictureItem))}
                if r["label"] in ("table", "document_index"):
                    r["rows"] = item.data.num_rows
                    r["cells"] = [{"r": c.start_row_offset_idx, "c": c.start_col_offset_idx, "rs": c.row_span, "cs": c.col_span, "text": " ".join(c.text.split()), "head": bool(c.column_header)} for c in item.data.table_cells]
                rec["items"].append(r)
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            print("FAILED", p["id"], rec["error"], flush=True)
        (HERE / f"docling/{p['id']}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        if i % 10 == 0: print(i, round(time.time() - t), "s", flush=True)


if __name__ == "__main__": main()

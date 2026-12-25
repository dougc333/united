"""Docling's own reading of every page of a set, with its standard settings (its own OCR where a page is a picture), one page at a time as the others got it.

    /Users/dc/geha/.venv/bin/python docling_run.py test [part of parts, such as 0/3]

Writes records/<set>/docling/<document>/page-NNN.json: Docling's items in its own order, boxes in points from the top-left. Finished pages are skipped.
"""
import json, logging, sys, tempfile, time
from pathlib import Path
import pymupdf

HERE = Path(__file__).resolve().parent


def main(name, part="0/1"):
    from importlib.metadata import version
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc import ContentLayer
    logging.disable(logging.WARNING)
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=PdfPipelineOptions())})
    a, b = map(int, part.split("/")); tmp = Path(tempfile.mkdtemp()) / "page.pdf"
    for p in json.loads((HERE / f"data/{name}/index.json").read_text())["pages"][a::b]:
        out = HERE / f"records/{name}/docling/{p['document']}/page-{p['page']:03d}.json"
        if out.exists(): continue
        out.parent.mkdir(parents=True, exist_ok=True); t = time.time(); rec = {"reader": f"docling {version('docling')}", "items": []}
        try:
            with pymupdf.open(HERE.parent / p["rel_path"]) as d:
                d.select([p["page"] - 1])
                if d[0].rotation: d[0].remove_rotation()
                d.save(tmp)
            doc = conv.convert(str(tmp)).document; high = doc.pages[1].size.height
            box = lambda bb: [round(v, 1) for v in bb.to_top_left_origin(high).as_tuple()]
            for item, depth in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}):
                if not getattr(item, "prov", None): continue
                r = {"label": item.label.value, "depth": depth, "level": getattr(item, "level", None), "marker": getattr(item, "marker", None), "text": getattr(item, "text", "") or "", "box": box(item.prov[0].bbox)}
                if r["label"] in ("table", "document_index"):
                    r.update(rows=item.data.num_rows, cols=item.data.num_cols, cells=[{"r": c.start_row_offset_idx, "c": c.start_col_offset_idx, "rowspan": c.row_span, "colspan": c.col_span, "text": " ".join(c.text.split()), "header": bool(c.column_header), "box": box(c.bbox) if c.bbox else None} for c in item.data.table_cells])
                rec["items"].append(r)
        except Exception as e: rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        rec["seconds"] = round(time.time() - t, 1); out.write_text(json.dumps(rec, ensure_ascii=False, indent=1))


if __name__ == "__main__": main(*sys.argv[1:])

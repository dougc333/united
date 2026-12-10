"""Activities for the Colab-page HTML backfill: Docling HTML for table pages whose Colab markdown exists but whose HTML does not.
Output mirrors the Colab layout:  <OUT>/<source path without .pdf>/page-NNN.html  and the same relative path under $BUCKET/md/."""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
from pathlib import Path

import requests
from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
TODO = ROOT / "table-extraction" / "table-pages-todo.json"
OUT = ROOT / "table-extraction" / "colab-md"
BUCKET = Path("/private/tmp/claude-501/s/410233268277/scratchpad/opt3/bucket.txt").read_text().strip()
import threading

PDFIUM = threading.Lock()      # PDFium is not thread-safe and the activities run as threads of one process
SERVE = os.environ.get("DOCLING_URL", "http://127.0.0.1:5001")


def rel(src: str, page: int) -> str:
    return f"{src[:-4]}/page-{page:03d}"


@activity.defn
def html_list() -> list[dict]:
    """PDFs with pages that have markdown in the bucket but no HTML yet (listing taken now; Colab keeps adding HTML to later pages)."""
    out = subprocess.run(["gcloud", "storage", "ls", "-r", f"{BUCKET}/md/**"], capture_output=True, text=True, check=True).stdout
    md, html = set(), set()
    for ln in out.splitlines():
        m = re.match(re.escape(BUCKET) + r"/md/(.+)/page-(\d+)\.(md|html)$", ln)
        if m:
            (md if m.group(3) == "md" else html).add((m.group(1), int(m.group(2))))
    need = md - html
    jobs = []
    for j in json.loads(TODO.read_text()):
        pages = sorted(p for p in j["pages"] if (j["source"][:-4], p) in need)
        if pages:
            jobs.append({"source": j["source"], "pages": pages})
    jobs.sort(key=lambda j: len(j["pages"]))
    return jobs


@activity.defn
def html_pdf(source: str, pages: list[int], chunk: int) -> dict:
    """Docling HTML for these pages of one PDF, `chunk` pages per request; writes locally and copies to the bucket."""
    import pypdfium2 as pdfium
    from docling_core.types.doc import DoclingDocument

    todo = [p for p in pages if not (OUT / (rel(source, p) + ".html")).exists()]
    written, errors = 0, []
    try:
        with PDFIUM:
            doc = pdfium.PdfDocument(str(ROOT / source))
    except Exception as e:  # noqa: BLE001
        return {"source": source, "written": 0, "errors": [f"open: {e}"[:150]]}
    for i in range(0, len(todo), chunk):
        c = todo[i:i + chunk]
        activity.heartbeat()
        try:
            with PDFIUM:
                n = pdfium.PdfDocument.new()
                n.import_pages(doc, [p - 1 for p in c])
                b = io.BytesIO()
                n.save(b)
                n.close()
            r = requests.post(SERVE + "/v1/convert/file", files={"files": ("pages.pdf", b.getvalue(), "application/pdf")}, timeout=1800,
                              data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
            r.raise_for_status()
            body = r.json()
            if body.get("status") not in ("success", "partial_success"):
                raise RuntimeError(str(body.get("errors"))[:150])
            d = DoclingDocument.model_validate(body["document"]["json_content"])
            if len(d.pages) != len(c):
                raise RuntimeError(f"expected {len(c)} pages, got {len(d.pages)}")
            for k, p in enumerate(c, 1):
                path = OUT / (rel(source, p) + ".html")
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + ".tmp")
                tmp.write_text(d.export_to_html(page_no=k), encoding="utf-8")
                os.replace(tmp, path)
                written += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"pages {c[0]}-{c[-1]}: {type(e).__name__}: {e}"[:200])
    with PDFIUM:
        doc.close()
    folder = OUT / source[:-4]
    if written and folder.exists():          # same relative path in the bucket as on Colab
        subprocess.run(["gcloud", "storage", "rsync", "-r", "--exclude", r".*\.(md|tmp)$", str(folder), f"{BUCKET}/md/{source[:-4]}"],
                       capture_output=True, check=False)
    return {"source": source, "written": written, "errors": errors}

"""Docling page.md for every table page, on Colab, resumable through a GCS bucket.

Colab terminal, once: a local docling-serve with no outside access (models must already be cached):
    HF_HUB_OFFLINE=1 DOCLING_DEVICE=cuda DOCLING_SERVE_ENG_LOC_NUM_WORKERS=8 DOCLING_PERF_PAGE_BATCH_SIZE=16 DOCLING_PERF_ELEMENTS_BATCH_SIZE=64 nohup docling-serve run --host 127.0.0.1 --port 5002 > /content/serve2.log 2>&1 &
Notebook cell (after `from google.colab import auth; auth.authenticate_user()`):
    !BUCKET=gs://united-tablepages-XXXX DOCLING_URL=http://127.0.0.1:5002 THREADS=8 python -u /content/run_pages.py
The only outside traffic is to the GCS bucket ($BUCKET): the PDFs in, the markdown out.

Reads  $BUCKET/todo_pages.json   [{source, group, document_id, pages:[...]}]
       $BUCKET/pdfs_tables.zip   the source PDFs, stored at their pdfs/... paths
Writes $BUCKET/md/<source path without .pdf>/page-NNN.md and page-NNN.html (Docling HTML; pages finished before this was added have only .md)
       (synced every few minutes; a page is skipped on restart if its .md is already there)
       $BUCKET/md/_progress.json, _errors.jsonl
"""
import concurrent.futures as cf
import io, json, os, subprocess, sys, threading, time, urllib.request, zipfile

BUCKET = os.environ["BUCKET"].rstrip("/")
HTML_ONLY = os.environ.get("HTML_ONLY") == "1"      # second pass: add page-NNN.html to pages that already have a .md; the .md files are not touched
SUF = "_html" if HTML_ONLY else ""              # bookkeeping files of the HTML pass are separate (_progress_html.json, _errors_html.jsonl)
W, OUT, THREADS, SYNC_S = "/content/work", "/content/out", int(os.environ.get("THREADS", "3")), 300
URLS = [u.strip().rstrip("/") for u in os.environ.get("DOCLING_URL", "http://127.0.0.1:5001").split(",")]   # several servers: one per process, spreads the CPU-bound work
URL = URLS[0]
_rr = __import__("itertools").count()


def next_url():
    return URLS[next(_rr) % len(URLS)]


def sh(cmd, check=True):
    return subprocess.run(cmd, shell=True, check=check, capture_output=True, text=True)


def serve_up():
    try:
        urllib.request.urlopen(URL + "/health", timeout=2)
        return True
    except Exception:
        return False


# No installs and no model downloads here: start docling-serve yourself in the Colab terminal (see docstring), listening on 127.0.0.1.
for _u in URLS:
    URL = _u
    if not serve_up():
        sys.exit(f"docling-serve is not answering at {_u}. Start it in the Colab terminal first.")
print("docling-serve up at", URLS, flush=True)

import pypdfium2 as pdfium  # noqa: E402
import requests  # noqa: E402
from docling_core.types.doc import DoclingDocument  # noqa: E402

os.makedirs(W, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
sh(f"gcloud storage cp {BUCKET}/todo_pages.json /content/todo_pages.json")
if not os.path.isdir(f"{W}/pdfs"):
    sh(f"gcloud storage cp {BUCKET}/pdfs_tables.zip /content/pdfs_tables.zip")
    zipfile.ZipFile("/content/pdfs_tables.zip").extractall(W)
    os.remove("/content/pdfs_tables.zip")
sh(f"gcloud storage rsync -r {BUCKET}/md {OUT}", check=False)      # resume: pull what earlier sessions finished
for f in (f"_errors{SUF}.jsonl", f"_progress{SUF}.json"):                      # stale bookkeeping from earlier attempts does not count
    if os.path.exists(f"{OUT}/{f}"):
        os.remove(f"{OUT}/{f}")
jobs = json.load(open("/content/todo_pages.json"))
total = sum(len(j["pages"]) for j in jobs)
done = errors = 0
lock = threading.Lock()
pdfium_lock = threading.Lock()      # PDFium is not thread-safe: every pypdfium2 call goes through this lock
t0 = time.time()


def md_path(src, page):
    return f"{OUT}/{src[:-4]}/page-{page:03d}." + ("html" if HTML_ONLY else "md")      # the file whose presence means "done"


def one_page_pdf(doc, i):
    with pdfium_lock:
        n = pdfium.PdfDocument.new()
        try:
            n.import_pages(doc, [i])
            b = io.BytesIO()
            n.save(b)
            return b.getvalue()
        finally:
            n.close()


CHUNK = int(os.environ.get("CHUNK", "16"))      # table pages of one PDF sent in a single request, so Docling can batch them


def pages_pdf(doc, idxs):
    """One PDF holding just these 0-based pages of doc, in order."""
    with pdfium_lock:
        n = pdfium.PdfDocument.new()
        try:
            n.import_pages(doc, list(idxs))
            b = io.BytesIO()
            n.save(b)
            return b.getvalue()
        finally:
            n.close()


def html_of(d, k=None):
    """Docling HTML for one page (or the whole document); '' if the export fails, so a bad HTML export never loses the markdown."""
    try:
        return d.export_to_html(page_no=k) if k else d.export_to_html()
    except Exception:  # noqa: BLE001
        return ""


def convert_many(pdf_bytes, count):
    """(markdown, html) for each page of a small multi-page PDF: list of `count` pairs."""
    r = requests.post(next_url() + "/v1/convert/file", files={"files": ("pages.pdf", pdf_bytes, "application/pdf")}, timeout=1800,
                      data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
    r.raise_for_status()
    body = r.json()
    if body.get("status") not in ("success", "partial_success"):
        raise RuntimeError(str(body.get("errors"))[:200])
    d = DoclingDocument.model_validate(body["document"]["json_content"])
    if len(d.pages) != count:
        raise RuntimeError(f"expected {count} pages, got {len(d.pages)}")
    return [(d.export_to_markdown(page_no=k), html_of(d, k)) for k in range(1, count + 1)]


def convert(pdf_bytes):
    r = requests.post(next_url() + "/v1/convert/file", files={"files": ("page.pdf", pdf_bytes, "application/pdf")}, timeout=900,
                      data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
    r.raise_for_status()
    body = r.json()
    if body.get("status") not in ("success", "partial_success"):
        raise RuntimeError(str(body.get("errors"))[:200])
    d = DoclingDocument.model_validate(body["document"]["json_content"])
    return d.export_to_markdown(), html_of(d)


def do_pdf(job):
    global done, errors
    src = job["source"]
    todo = [p for p in job["pages"] if not os.path.exists(md_path(src, p))]
    if not todo:
        with lock:
            done += len(job["pages"])
        return
    try:
        with pdfium_lock:
            doc = pdfium.PdfDocument(f"{W}/{src}")
    except Exception as e:  # noqa: BLE001
        with lock:
            errors += len(todo)
            open(f"{OUT}/_errors{SUF}.jsonl", "a").write(json.dumps({"source": src, "page": None, "error": f"open: {e}"[:200]}) + "\n")
        return
    def save(p, pair):
        md, html = pair
        path = md_path(src, p)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        base = path.rsplit(".", 1)[0]
        if html:                                                      # html first: a page with page-NNN.md always has its html
            open(base + ".html.tmp", "w", encoding="utf-8").write(html)
            os.replace(base + ".html.tmp", base + ".html")
        elif HTML_ONLY:
            raise RuntimeError("docling returned no HTML")
        if not HTML_ONLY:
            open(base + ".md.tmp", "w", encoding="utf-8").write(md)
            os.replace(base + ".md.tmp", base + ".md")

    def single(p):
        err = None
        for _ in (1, 2):
            try:
                save(p, convert(one_page_pdf(doc, p - 1)))
                return None
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:200]
        return err

    for i in range(0, len(todo), CHUNK):
        chunk = todo[i:i + CHUNK]
        errs = {}
        try:
            for p, pair in zip(chunk, convert_many(pages_pdf(doc, [p - 1 for p in chunk]), len(chunk))):
                save(p, pair)
        except Exception:  # noqa: BLE001      # whole chunk failed: fall back to one page per request
            for p in chunk:
                e = single(p)
                if e:
                    errs[p] = e
        with lock:
            for p, e in errs.items():
                errors += 1
                open(f"{OUT}/_errors{SUF}.jsonl", "a").write(json.dumps({"source": src, "page": p, "error": e}) + "\n")
            done += len(chunk)
    with pdfium_lock:
        doc.close()
    with lock:
        done += len(job["pages"]) - len(todo)


def progress():
    el = time.time() - t0
    return {"done": done, "total": total, "errors": errors, "elapsed_s": round(el), "pages_per_s": round(done / el, 2) if el else 0,
            "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}


stop = threading.Event()


def syncer():
    while not stop.wait(SYNC_S):
        json.dump(progress(), open(f"{OUT}/_progress{SUF}.json", "w"))
        sh(f"gcloud storage rsync -r {OUT} {BUCKET}/md", check=False)
        print("synced", progress(), flush=True)


threading.Thread(target=syncer, daemon=True).start()
with cf.ThreadPoolExecutor(THREADS) as ex:
    futs = [ex.submit(do_pdf, j) for j in jobs]
    last = 0
    while not all(f.done() for f in futs):
        time.sleep(30)
        if done - last >= 200:
            last = done
            print(progress(), flush=True)
stop.set()
json.dump(progress() | {"finished": True}, open(f"{OUT}/_progress{SUF}.json", "w"))
sh(f"gcloud storage rsync -r {OUT} {BUCKET}/md", check=False)
print("DONE", progress(), flush=True)

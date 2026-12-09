"""Docling page.md for every table page, on Colab, resumable through a GCS bucket.

Notebook cell (after `from google.colab import auth; auth.authenticate_user()`):
    BUCKET = "gs://united-tablepages-XXXX"
    !gcloud storage cp $BUCKET/run_pages.py /content/run_pages.py
    !BUCKET=$BUCKET python /content/run_pages.py

Reads  $BUCKET/todo_pages.json   [{source, group, document_id, pages:[...]}]
       $BUCKET/pdfs_tables.zip   the source PDFs, stored at their pdfs/... paths
Writes $BUCKET/md/<source path without .pdf>/page-NNN.md   (synced every few minutes; skipped on restart if already there)
       $BUCKET/md/_progress.json, _errors.jsonl
"""
import concurrent.futures as cf
import io, json, os, subprocess, sys, threading, time, urllib.request, zipfile

BUCKET = os.environ["BUCKET"].rstrip("/")
W, OUT, THREADS, SYNC_S = "/content/work", "/content/out", int(os.environ.get("THREADS", "3")), 300
URL = "http://127.0.0.1:5001"


def sh(cmd, check=True):
    return subprocess.run(cmd, shell=True, check=check, capture_output=True, text=True)


def serve_up():
    try:
        urllib.request.urlopen(URL + "/health", timeout=2)
        return True
    except Exception:
        return False


if not serve_up():
    print("installing docling-serve ...", flush=True)
    sh('pip -q install docling-serve "docling-slim[standard,service-client,models-remote,format-opendocument] @ git+https://github.com/dougc333/docling@main"')
    env = dict(os.environ, DOCLING_DEVICE="cuda", DOCLING_SERVE_ENG_LOC_NUM_WORKERS=str(THREADS))
    subprocess.Popen(["docling-serve", "run", "--host", "127.0.0.1", "--port", "5001"], env=env,
                     stdout=open("/content/serve.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(180):
        if serve_up():
            break
        time.sleep(2)
    else:
        sys.exit("docling-serve did not start:\n" + open("/content/serve.log").read()[-2000:])
print("docling-serve up", flush=True)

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
jobs = json.load(open("/content/todo_pages.json"))
total = sum(len(j["pages"]) for j in jobs)
done = errors = 0
lock = threading.Lock()
t0 = time.time()


def md_path(src, page):
    return f"{OUT}/{src[:-4]}/page-{page:03d}.md"


def one_page_pdf(doc, i):
    n = pdfium.PdfDocument.new()
    n.import_pages(doc, [i])
    b = io.BytesIO()
    n.save(b)
    return b.getvalue()


def convert(pdf_bytes):
    r = requests.post(URL + "/v1/convert/file", files={"files": ("page.pdf", pdf_bytes, "application/pdf")}, timeout=900,
                      data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
    r.raise_for_status()
    body = r.json()
    if body.get("status") not in ("success", "partial_success"):
        raise RuntimeError(str(body.get("errors"))[:200])
    return DoclingDocument.model_validate(body["document"]["json_content"]).export_to_markdown()


def do_pdf(job):
    global done, errors
    src = job["source"]
    todo = [p for p in job["pages"] if not os.path.exists(md_path(src, p))]
    if not todo:
        with lock:
            done += len(job["pages"])
        return
    try:
        doc = pdfium.PdfDocument(f"{W}/{src}")
    except Exception as e:  # noqa: BLE001
        with lock:
            errors += len(todo)
            open(f"{OUT}/_errors.jsonl", "a").write(json.dumps({"source": src, "page": None, "error": f"open: {e}"[:200]}) + "\n")
        return
    for p in todo:
        err = None
        for _ in (1, 2):
            try:
                md = convert(one_page_pdf(doc, p - 1))
                path = md_path(src, p)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path + ".tmp", "w", encoding="utf-8").write(md)
                os.replace(path + ".tmp", path)
                err = None
                break
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:200]
        with lock:
            if err:
                errors += 1
                open(f"{OUT}/_errors.jsonl", "a").write(json.dumps({"source": src, "page": p, "error": err}) + "\n")
            done += 1
    with lock:
        done += len(job["pages"]) - len(todo)


def progress():
    el = time.time() - t0
    return {"done": done, "total": total, "errors": errors, "elapsed_s": round(el), "pages_per_s": round(done / el, 2) if el else 0,
            "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}


stop = threading.Event()


def syncer():
    while not stop.wait(SYNC_S):
        json.dump(progress(), open(f"{OUT}/_progress.json", "w"))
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
json.dump(progress() | {"finished": True}, open(f"{OUT}/_progress.json", "w"))
sh(f"gcloud storage rsync -r {OUT} {BUCKET}/md", check=False)
print("DONE", progress(), flush=True)

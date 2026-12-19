"""Self-contained Docling benchmark for ANY runtime (Colab L4 GPU, Colab Enterprise CPU, a laptop). Same workload as bench_whole.py
(99 PDFs of pdfs100.zip, whole-PDF requests, do_ocr=false, table structure on, 3 in parallel, one warm server), so the numbers line up with the
README table. No bucket needed: put pdfs100.zip anywhere readable (upload it in the Colab file pane, or ZIP=gs://... / a Drive path).

    python bench_runtime.py                       # /content/pdfs100.zip, installs and starts docling-serve itself
    LIMIT=10 python bench_runtime.py              # first 10 PDFs only (use this first on a CPU runtime)
    THREADS=3 ZIP=/content/pdfs100.zip START_SERVER=0 python bench_runtime.py     # a docling-serve is already on :5001

Writes bench_<machine>_<threads>t.json next to the zip and prints one BENCH line: paste that line back."""
import concurrent.futures as cf, json, os, platform, shutil, subprocess, sys, time, urllib.request, zipfile

ZIP, T = os.environ.get("ZIP", "/content/pdfs100.zip"), int(os.environ.get("THREADS", "3"))
LIMIT, START = int(os.environ.get("LIMIT", "0")), os.environ.get("START_SERVER", "1") == "1"
URL, WORK = "http://127.0.0.1:5001", os.path.join(os.path.dirname(os.path.abspath(ZIP)), "bench_pdfs")


def sh(c):
    return subprocess.run(c, shell=True, capture_output=True, text=True).stdout.strip()


if ZIP.startswith("gs://"):
    sh(f"gcloud storage cp {ZIP} /content/pdfs100.zip"); ZIP = "/content/pdfs100.zip"
gpu = sh("nvidia-smi --query-gpu=name --format=csv,noheader").splitlines()[:1]
machine = (gpu[0] if gpu else "CPU").replace(" ", "")
cores = os.cpu_count()
ram = round(int(sh("grep MemTotal /proc/meminfo | awk '{print $2}'") or 0) / 1048576) if platform.system() == "Linux" else 0
print(f"machine={machine} cores={cores} ram={ram}GB threads={T}", flush=True)


def up():
    try:
        urllib.request.urlopen(URL + "/health", timeout=2); return True
    except Exception:
        return False


if START and not up():
    try:
        import docling_serve  # noqa: F401
    except ImportError:
        print("installing docling-serve (a few minutes)...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "-q", "install", "docling-serve"], check=True)
    env = dict(os.environ, DOCLING_DEVICE="cuda" if gpu else "cpu")
    subprocess.Popen(["docling-serve", "run", "--host", "127.0.0.1", "--port", "5001"], env=env,
                     stdout=open("/tmp/serve.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(300):
        if up(): break
        time.sleep(2)
if not up():
    sys.exit("docling-serve is not answering on :5001 (see /tmp/serve.log)")

import pypdfium2 as pdfium, requests  # noqa: E402  (installed with docling-serve)
from docling_core.types.doc import DoclingDocument  # noqa: E402

if not os.path.isdir(WORK):
    os.makedirs(WORK); zipfile.ZipFile(ZIP).extractall(WORK)
pdfs = sorted(os.path.join(r, f) for r, _, fs in os.walk(WORK) for f in fs if f.lower().endswith(".pdf"))
if LIMIT: pdfs = pdfs[:LIMIT]


def convert(src):
    t = time.perf_counter()
    try:
        with open(src, "rb") as fh:
            r = requests.post(URL + "/v1/convert/file", files={"files": (os.path.basename(src), fh, "application/pdf")}, timeout=5200,
                              data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
        r.raise_for_status(); body = r.json()
        if body.get("status") not in ("success", "partial_success"): raise RuntimeError(str(body.get("errors"))[:200])
        DoclingDocument.model_validate(body["document"]["json_content"]).export_to_markdown()
        err = None
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:200]}"
    return {"pdf": os.path.basename(src), "pages": len(pdfium.PdfDocument(src)), "seconds": round(time.perf_counter() - t, 2), "error": err}


convert(pdfs[0])                                   # warm-up, not counted
wall = time.perf_counter()
with cf.ThreadPoolExecutor(T) as ex:
    res = list(ex.map(convert, pdfs))
wall = time.perf_counter() - wall
ok = [r for r in res if not r["error"]]; pages = sum(r["pages"] for r in ok)
out = os.path.join(os.path.dirname(os.path.abspath(ZIP)), f"bench_{machine}_{T}t.json")
json.dump({"machine": machine, "cores": cores, "ram_gb": ram, "threads": T, "pdfs": len(res), "ok": len(ok), "pages": pages, "wall_s": round(wall, 1), "results": res}, open(out, "w"), indent=1)
print(f"BENCH {machine} cores={cores} ram={ram}GB {T} threads: {len(ok)}/{len(res)} PDFs, {pages} pages, wall {wall:.0f}s = "
      f"{wall/max(len(ok),1):.2f}s/PDF, {wall/max(pages,1):.2f}s/page = {pages/max(wall,1e-9):.2f} pages/s, {len(res)-len(ok)} errors  -> {out}")

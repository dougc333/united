"""Whole-PDF Docling benchmark on the 99 PDFs of pdfs100.zip: same workload as the T4 run in docling_md_l4.ipynb (cell 5), so the
numbers compare directly. Run after docling-serve is up (run_pages.py starts it; or run its first part).
    BUCKET=gs://... THREADS=3 python /content/bench_whole.py
Writes /content/bench_<GPU>_<THREADS>t.json and prints one summary line."""
import concurrent.futures as cf, json, os, shutil, subprocess, time, zipfile, requests
import pypdfium2 as pdfium
from docling_core.types.doc import DoclingDocument

B, T = os.environ["BUCKET"].rstrip("/"), int(os.environ.get("THREADS", "3"))
P = "/content/bench_pdfs"
if not os.path.isdir(P):
    subprocess.run(f"gcloud storage cp {B}/pdfs100.zip /content/pdfs100.zip", shell=True, check=True)
    os.makedirs(P); zipfile.ZipFile("/content/pdfs100.zip").extractall(P)
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip().replace(" ", "")
pdfs = sorted(p for p in os.listdir(P) if p.lower().endswith(".pdf"))


def convert(name):
    src, t = f"{P}/{name}", time.perf_counter()
    try:
        with open(src, "rb") as fh:
            r = requests.post("http://127.0.0.1:5001/v1/convert/file", files={"files": (name, fh, "application/pdf")}, timeout=5200,
                              data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
        r.raise_for_status(); body = r.json()
        if body.get("status") not in ("success", "partial_success"): raise RuntimeError(str(body.get("errors"))[:200])
        DoclingDocument.model_validate(body["document"]["json_content"]).export_to_markdown()
        err = None
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:200]}"
    return {"pdf": name, "pages": len(pdfium.PdfDocument(src)), "seconds": round(time.perf_counter() - t, 2), "error": err}


convert(pdfs[0])                                   # warm-up, not counted (the T4 run was also "server warm")
wall = time.perf_counter()
with cf.ThreadPoolExecutor(T) as ex:
    res = list(ex.map(convert, pdfs))
wall = time.perf_counter() - wall
ok = [r for r in res if not r["error"]]; pages = sum(r["pages"] for r in ok)
json.dump({"gpu": gpu, "threads": T, "pdfs": len(res), "ok": len(ok), "pages": pages, "wall_s": round(wall, 1), "results": res},
          open(f"/content/bench_{gpu}_{T}t.json", "w"), indent=1)
print(f"BENCH {gpu} {T} threads: {pages} pages, wall {wall:.0f}s = {wall/max(len(ok),1):.2f}s/PDF, {wall/max(pages,1):.2f}s/page, {len(res)-len(ok)} errors")

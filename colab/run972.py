import os, sys, time, json, zipfile, shutil, requests, concurrent.futures as cf
from docling_core.types.doc import DoclingDocument
P, M, LOG = "/content/pdfs972", "/content/md972", "/content/run972.log"
def log(*a):
    open(LOG, "a").write(" ".join(map(str, a)) + "\n")
D = "/content/parts"
shutil.rmtree(P, ignore_errors=True); shutil.rmtree(M, ignore_errors=True); os.makedirs(M); os.makedirs(P)
for z in sorted(f for f in os.listdir(D) if f.endswith(".zip")):
    zipfile.ZipFile(f"{D}/{z}").extractall(P); log("extracted", z)
pdfs = sorted(f for f in os.listdir(P) if f.lower().endswith(".pdf"))
log("unzipped", len(pdfs), "pdfs")
try:
    import pypdfium2 as pdfium
    def npages(p): return len(pdfium.PdfDocument(p))
except Exception:
    def npages(p): return 0
def convert(name):
    t = time.perf_counter()
    for attempt in (1, 2):
        try:
            with open(f"{P}/{name}", "rb") as fh:
                r = requests.post("http://127.0.0.1:5001/v1/convert/file", files={"files": (name, fh, "application/pdf")},
                                  data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"}, timeout=1500)
            r.raise_for_status(); body = r.json()
            if body.get("status") not in ("success", "partial_success"): raise RuntimeError(str(body.get("status")))
            doc = DoclingDocument.model_validate(body["document"]["json_content"])
            open(f"{M}/{name[:-4]}.md", "w", encoding="utf-8").write(doc.export_to_markdown())
            return {"pdf": name, "pages": npages(f"{P}/{name}"), "s": time.perf_counter() - t, "error": None}
        except Exception as e:
            err = f"{type(e).__name__}: {e}"[:200]
    return {"pdf": name, "pages": 0, "s": time.perf_counter() - t, "error": err}
wall = time.perf_counter(); res = []
with cf.ThreadPoolExecutor(3) as ex:
    for i, r in enumerate(ex.map(convert, pdfs), 1):
        res.append(r)
        if i % 25 == 0: log(f"{i}/{len(pdfs)} done, {time.perf_counter()-wall:.0f}s")
wall = time.perf_counter() - wall
ok = [r for r in res if not r["error"]]; pages = sum(r["pages"] for r in ok)
json.dump(res, open("/content/timing972.json", "w"), indent=1)
shutil.make_archive("/content/docling_md972", "zip", M)
log(f"DONE {len(ok)}/{len(res)} ok, {pages} pages, wall {wall:.0f}s = {wall/max(len(ok),1):.2f}s/PDF, {wall/max(pages,1):.2f}s/page")
log("errors:", [(r["pdf"], r["error"]) for r in res if r["error"]])

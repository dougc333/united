"""For the pages in leave_out_like.jsonl: would the page need the LLM (the same free checks as batch 2), what does a picture-only page say (tesseract, free), and what else is on it."""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, "../src")
import pymupdf
import run_tables
from config import PDFS
from leave_out_like import kind
pymupdf.TOOLS.mupdf_display_errors(False)
NOTICE = re.compile(r"language|interpret|translat|free of charge|no cost|\bTTY\b|\b711\b|discriminat|civil rights|large print|auxiliary|alternate format|member id|identification card|complain|grievance|Independence Avenue|HHH Building|hhs\.gov|coordinator|1-8\d\d", re.I)
STOP = set("the and of to for your you is are with or in on that this will be can have from our we".split())
def one(x):
    f = Path(tempfile.gettempdir()) / f"need_{os.getpid()}.pdf"
    try:
        with pymupdf.open(PDFS.parent / x["rel_path"]) as d:
            d.select([x["page"] - 1])
            if d[0].rotation: d[0].remove_rotation()
            d.save(f, garbage=2)
        with pymupdf.open(f) as d:
            pg = d[0]; bl = [b[4] for b in pg.get_text("blocks") if b[6] == 0]
            if x["kind"] == "no text":
                png = str(f) + ".png"; pg.get_pixmap(dpi=150).save(png)
                t = subprocess.run(["tesseract", png, "-", "-l", "eng"], capture_output=True, text=True, timeout=90, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout
                x["ocr"] = " ".join(t.split())[:300]; x["ocr_words"] = len(t.split()); x["ocr_kind"] = kind(t)
                if re.search(r"help in another language|free interpreter|language assistance", t, re.I): x["ocr_kind"] = "language help"
        x["else"] = " | ".join(" ".join(b.split()) for b in bl if not NOTICE.search(b) and sum(w.lower() in STOP for w in b.split()) >= 3)[:600]
        if not x["b2"]: s = run_tables.one_page(f, x["rel_path"], x["page"], "x"); x["status"], x["why"] = s[2], s[3][:3]
    except Exception as e: x["status"], x["why"] = "for the model", [f"error {e}"[:100]]
    return x
if __name__ == "__main__":
    b2 = {l.rstrip("\n").split("\t")[3] for l in open("batch2_kinds.tsv")}
    R = [json.loads(l) for l in open("leave_out_like.jsonl")]
    R = [{**x, "b2": x["rel_path"] in b2} for x in R if x["group"] != "text" and x["kind"] != "error"]
    R = [x for x in R if not x["b2"] or x["kind"] in ("language help", "no text")]
    print(len(R), flush=True)
    with ProcessPoolExecutor(4) as ex, open("leave_out_need.jsonl", "w") as o:
        for x in ex.map(one, R, chunksize=6): o.write(json.dumps(x, ensure_ascii=False) + "\n")

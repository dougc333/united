"""What the marked pages are, and pages that need the LLM and look like the marked ones that are not notices: a sample member card, a preventive care schedule."""
import json, re, sys, sqlite3
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "../src")
import pymupdf, pick
from config import PDFS
from leave_out_like import kind
pymupdf.TOOLS.mupdf_display_errors(False)
def other(t):
    n = sum(bool(re.search(p, t, re.I)) for p in (r"Member ID|ID del miembro", r"Group Number|N[uú]mero de grupo", r"Payer ID", r"Rx ?Bin", r"Rx ?Grp", r"Rx ?PCN", r"PCP (Name|Phone)", r"Administered by"))
    if n >= 4: return "sample member card"
    if len(re.findall(r"\b\d{1,2} (?:months?|mos?|years?|yrs?|meses|años)\b", t, re.I)) >= 12 and re.search(r"immuniz|screening|vacun|examen|well.child", t, re.I): return "schedule by age"
def doc(a):
    r, pages = a; out = []; p = PDFS.parent / r
    if not p.exists(): return out
    with pymupdf.open(p) as d:
        for i in pages or range(1, len(d) + 1):
            t = d[i - 1].get_text(); k = other(t)
            if k: out.append((r, i, k, len(t.split())))
    return out
if __name__ == "__main__":
    for x in json.load(open("/Users/dc/united/colab_ui/reviews/leave_out.json")):
        with pymupdf.open(PDFS.parent / x["rel_path"]) as d:
            for p in x["pages"]:
                t = d[p - 1].get_text(); print("MARKED", x["document"][:50], p, "of", len(d), "|", kind(t), other(t), len(t.split()), "|", " ".join(t.split())[:110])
    st = {}
    for r, p in sqlite3.connect("file:../out_batch2/run.db?mode=ro", uri=True).execute("select rel_path,page from pages where status!='passed by code'"): st.setdefault(r, []).append(p)
    later = [(r, None) for r, (g, n) in pick.groups().items() if g in ("figures", "forms", "mixed", "half text", "no words") and r not in {l.rstrip("\n").split("\t")[3] for l in open("batch2_kinds.tsv")}]
    import collections
    with ProcessPoolExecutor(6) as ex:
        for name, jobs in (("batch 2, waiting for the model", list(st.items())), ("later, all pages", later)):
            R = [y for x in ex.map(doc, jobs, chunksize=8) for y in x]
            print(name, collections.Counter(y[2] for y in R), [(y[0].split("/")[-1][:36], y[1], y[2][:8]) for y in R[::max(1, len(R) // 10)]])
            json.dump(R, open(f"leave_out_cards_{name.split()[0]}.json", "w"))

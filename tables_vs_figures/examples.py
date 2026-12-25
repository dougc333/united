"""The six example documents: what is on each page, judged by eye, against what rules.py says.   python examples.py"""
import collections, json, sys
from pathlib import Path
import pymupdf
from rules import look
R = "/Users/dc/geha/crawl_dir/raw/research/"
def span(s):
    out = set()
    for x in s.split(","):
        a, *b = x.split("-"); out |= set(range(int(a), int(b[0] if b else a) + 1)) if a else set()
    return out
# name: (path, the person's label, table pages, figure pages, pages left out because either answer is fair)
DOCS = {
 "EY-LIMRA": (R + "ey-limra-workforce-benefits-study-final-2025.pdf", "figure", "10", "4,5,7,8,9,11,13,14,16-25", "3,26,28"),
 "KPMG": (R + "kpmg.com/kpmg-us/content/dam/kpmg/pdf/2024/future-proofing-banking-enterprise-transformation-imperative.pdf", "figure", "", "7,8,9,12-16,18,19,21-23,25", "5,28,30"),
 "HCCI": (R + "healthcostinstitute.org/wp-content/uploads/images/pdfs/HCCI_2022_Health_Care_Cost_and_Utilization_Report.pdf", "figure", "", "5-13,15-28", "4,14,29"),
 "ICER": (R + "icer.org/wp-content/uploads/2025/10/ICER_2025_Launch-Price-and-Access-Final-Report_For-Publication.pdf", "table", "12,17,18,20-23,25-29,31,32,35-37,39,43,45,47,50,51,53,54,65,73-75,78,80-99,103-105,107,109,113,115-117", "25,27-29,33,34,48,54,63,64,76", "2,9"),
 "Doula": (R + "healthlaw.org/wp-content/uploads/2024/01/2024-01-22-BixbyNHeLP-Cost-Benefit-Analysis-of-Doula-Care.pdf", "table", "6,8,9", "10", ""),
 "CFPB": (R + "files.consumerfinance.gov/f/documents/201709_cfpb_financial-well-being-in-America.pdf", "table", "19,22,29,73-87,89-103,106,107,110", "20,25,27-30,32,34-36,38,40,42,43,45-47,50,52,53,56,57,59,60,63,65,68", "15"),
}
def one(job):
    name, i = job; pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(DOCS[name][0]) as d: return look(d[i])
if __name__ == "__main__":
    from multiprocessing import Pool
    jobs = [(n, i) for n, v in DOCS.items() for i in range(len(pymupdf.open(v[0])))]
    with Pool(6) as pool: done = dict(zip(jobs, pool.map(one, jobs, chunksize=4)))
    out = []; tot = collections.Counter()
    for name, (path, given, t, f, skip) in DOCS.items():
        T, F, S = span(t), span(f), span(skip); d = pymupdf.open(path); c = collections.Counter(); wrong = []
        for i in range(len(d)):
            p = i + 1; r = done[name, i]; r.update(doc=name, page=p, true=("both" if p in T & F else "table" if p in T else "figure" if p in F else "neither"), left_out=p in S); out.append(r)
            if p in S: continue
            for kind, truth in (("table", p in T), ("figure", p in F)):
                said = r["label"] in (kind, "both"); c[kind, truth, said] += 1; tot[kind, truth, said] += 1
            got = r["label"] if r["label"] in ("table", "figure", "both") else "neither"
            c["right"] += got == r["true"]; c["n"] += 1; tot["right"] += got == r["true"]; tot["n"] += 1
            if got != r["true"]: wrong.append(f"p{p} is {r['true']}, rules say {got}: " + "; ".join(x["why"] for x in r["regions"])[:110])
        pages = len(T), len(F)
        print(f"{name}: given {given}; {pages[0]} table pages, {pages[1]} figure pages; {c['right']}/{c['n']} pages right"); [print("   ", w) for w in wrong]
    for k in ("table", "figure"):
        tp, fn, fp = tot[k, True, True], tot[k, True, False], tot[k, False, True]
        print(f"{k}: found {tp} of {tp + fn}, {fp} false alarms")
    print("all:", tot["right"], "of", tot["n"])
    Path(__file__).with_name("examples_result.json").write_text(json.dumps(out))

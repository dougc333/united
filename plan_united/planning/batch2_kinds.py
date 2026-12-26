"""Batch 2 documents by kind, from the words on their first pages. Free, reads only. Writes batch2_kinds.tsv: kind, group, pages, rel_path."""
import collections, re, sys, os
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "../src")
import pick, pymupdf
from config import PDFS
DRUG = re.compile(r"pdl|drug.list|formular|preferred-drug|preventive-med|ppaca-prevent", re.I)
KINDS = [("SBC", r"Summary of Benefits and Coverage: What this Plan|Resumen de beneficios y cobertura"), ("Medicare summary of benefits", r"(20\d\d )?Summary of benefits.{0,400}(Medicare|H\d{4})|Resumen de beneficios.{0,400}H\d{4}"),
 ("evidence of coverage", r"Evidence of Coverage|Evidencia de Cobertura"), ("certificate or policy", r"Certificate of Coverage|Certificate of Insurance|Policy Form|Schedule of Benefits|Group Policy|Rider"),
 ("benefit summary", r"Benefit Summary|benefits at a glance|Your cost if you use|What You.ll Pay|Network Benefits|deductible.{0,600}(copay|coinsurance)"),
 ("handbook", r"Member Handbook|Manual para Miembros|Manual del miembro"), ("newsletter", r"newsletter|Health ?Talk|Hablemos de Salud"), ("form", r"\bform\b.{0,300}(signature|print)")]
def look(j):
    r, g, n = j
    try:
        d = pymupdf.open(PDFS.parent / r); t = " ".join(" ".join(d[i].get_text().split()) for i in range(min(3, len(d))))
        return next((k for k, p in KINDS if re.search(p, t[:9000], re.I | re.S)), "other"), g, len(d), r, t[:140]
    except Exception as e: return "error", g, 0, r, repr(e)[:100]
if __name__ == "__main__":
    jobs = [(r, g, n[0]) for r, (g, n) in pick.groups().items() if g in ("half text", "tables", "mixed") and not DRUG.search(r) and (PDFS.parent / r).exists()]
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(look, jobs, chunksize=10))
    open("../planning/batch2_kinds.tsv", "w").write("".join("\t".join(map(str, x[:4])) + "\n" for x in sorted(R)))
    c, p, e = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    for k, g, n, r, t in R: c[k, g] += 1; p[k, g] += n; e[k, g].append((n, r.split("/")[-1][:45], t[:110]))
    for k in sorted(c): print(k, c[k], p[k]); [print("     ", x) for x in e[k][5:200:70]]
    print(len(R), sum(p.values()))

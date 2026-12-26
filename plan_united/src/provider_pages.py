"""Pages that are lists of providers or facilities (doctors, hospitals, clinics, pharmacies, stores) outside the provider directory batch. No AI.

    python provider_pages.py list    -> planning/provider_pages.csv: the pages, and whether the whole document or only a part of it is such a list
    python provider_pages.py scan    -> planning/provider_scan.jsonl: counts of phones, addresses, ZIP codes and care words of every page of batch 1 and 2
"""
import csv
import json
import re
import sqlite3
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from config import HOME, PDFS

PHONE = re.compile(r"(?<!\d)(?:1[-. ])?\(?[2-9]\d{2}\)?[-. ]{0,2}\d{3}[-. ]\d{4}(?!\d)")
ZIP = re.compile(r"\b(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]|Tennessee|Texas|Florida|Ohio|New York|New Jersey|Virginia|Arizona|Kentucky|Nebraska|Kansas|Hawaii|Maryland|Michigan|Mississippi|Missouri|Washington|Wisconsin),?\s+\d{5}(?:-\d{4})?\b")
STREET = re.compile(r"\b\d{1,6}[A-Z]?\s+(?:[NSEW]\.?\s+|North |South |East |West )?(?:[A-Z0-9][\w.'’-]*\s+){1,4}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Hwy|Highway|Pkwy|Parkway|Way|Ct|Court|Pl|Place|Cir|Circle|Pike|Plaza|Loop|Trail|Trl|Ter|Terrace|Sq|Square|Broadway|Fwy|Freeway|Expy|Expressway)\b", re.I)
CARE = re.compile(r"\b(?:M\.?D|D\.?O|D\.?D\.?S|D\.?M\.?D|N\.?P|APRN|LCSW|Ph\.?D|hospital|clinic|pharmacy|medical center|health center|counseling|dental|dentist|physicians?|pediatrics|urgent care|laborator(?:y|ies)|nursing|rehab(?:ilitation)?|treatment center|walgreens|cvs|walmart|kroger|surgery center|family practice)\b", re.I)


# documents that are nothing but a list; found with the scan and looked at on 2026-12-25
WHOLE = re.compile(r"/(?:NJ-[a-z]+-smiles|optical_providers_adult_medicaid|AZ-UHCCP-MAT-OUD-Providers|AZ-(?:DD|LTC)-InNetwork-Dental-Providers-.*|MO-Hospitals-with-ER-Services-E[NS]|AZ-OOS-Facilities-List-EN|WA-Collaborative-Care-Model-E[NS]|GA-BA-Provider-Future-Term-Date.*)\.pdf$", re.I)
# lists of hospitals, clinics or suppliers inside a handbook or guide: (document, first page, last page)
PART = [("HI-QUEST-Integration-Handbook-EN", 140, 142), ("HI-QUEST-Integration-Handbook-EN", 144, 149), ("HI-QUEST-Handbook-Addendum-Transportation-EN", 140, 142), ("HI-QUEST-Handbook-Addendum-Transportation-EN", 144, 149),
        ("HI-QUEST-Integration-Handbook-IL", 154, 156), ("HI-QUEST-Integration-Handbook-IL", 158, 163), ("MO-HealthNet-Handbook-EN", 35, 42), ("MO-HealthNet-Handbook-ES", 35, 42),
        ("NM-Medicaid-TurquoiseCare-Handbook-EN", 117, 121), ("NM-Medicaid-TurquoiseCare-Handbook-ES", 122, 126), ("2026-UHC-Administrative-Guide", 76, 79)]


def kind(rel, page):
    """"whole", "part" or None."""
    if WHOLE.search(rel):
        return "whole"
    stem = rel.rsplit("/", 1)[-1][:-4]
    return "part" if any(stem == n and a <= page <= b for n, a, b in PART) else None


def look(job):
    batch, rel, pages = job
    out = []
    if not (PDFS.parent / rel).exists():
        return out  # deleted by the person (languages other than English and Spanish)
    with pymupdf.open(PDFS.parent / rel) as d:
        for p in pages:
            t = d[p - 1].get_text()
            flat = re.sub(r"\s+", " ", t)
            out.append({"batch": batch, "rel_path": rel, "page": p, "phones": len({re.sub(r"\D", "", x) for x in PHONE.findall(flat)}), "zips": len(ZIP.findall(flat)), "streets": len({m.group().casefold() for m in STREET.finditer(flat)}),
                        "care": len(CARE.findall(flat)), "words": len(flat.split()), "head": flat[:90]})
    return out


if __name__ == "__main__" and sys.argv[1] == "scan":
    todo = defaultdict(list)
    for batch, db in ((1, "out"), (2, "out_batch2")):
        for r, p in sqlite3.connect(f"file:{HOME / db / 'run.db'}?mode=ro", uri=True).execute("select rel_path,page from pages order by 1,2"):
            todo[batch, r].append(p)
    n = 0
    with open(HOME / "planning/provider_scan.jsonl", "w") as f, ProcessPoolExecutor(6) as ex:
        for found in ex.map(look, [(b, r, ps) for (b, r), ps in todo.items()], chunksize=4):
            for x in found:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
                n += 1
    print(n, "pages of", len(todo), "documents")

if __name__ == "__main__" and sys.argv[1] == "list":
    rows = [json.loads(line) for line in open(HOME / "planning/provider_scan.jsonl")]
    read = {(b, r, p): s for b, db in ((1, "out"), (2, "out_batch2")) for r, p, s in sqlite3.connect(f"file:{HOME / db / 'run.db'}?mode=ro", uri=True).execute("select rel_path,page,status from pages")}
    hard = {(r["rel_path"], int(r["page"])) for f in ("hard_pages.csv", "batch1_hard.csv") for r in csv.DictReader(open(HOME / "planning" / f, encoding="utf-8-sig"))}
    out = [{"rel_path": r["rel_path"], "page": r["page"], "batch": r["batch"], "document": k, "hard": "yes" if (r["rel_path"], r["page"]) in hard else "", "status": read[r["batch"], r["rel_path"], r["page"]], "phones": r["phones"], "addresses": max(r["zips"], r["streets"])} for r in rows if (k := kind(r["rel_path"], r["page"]))]
    with open(HOME / "planning/provider_pages.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader()
        w.writerows(out)
    for k in ("whole", "part"):
        a = [r for r in out if r["document"] == k]
        print(k, len(a), "pages of", len({r["rel_path"] for r in a}), "documents; hard:", [(r["rel_path"].rsplit("/", 1)[-1][:50], r["page"]) for r in a if r["hard"]])

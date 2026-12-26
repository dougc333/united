#!/usr/bin/env python3
"""Build the ~300-page table eval sample (read-only on corpus.db; writes sample_manifest.json).

Slices (each page used once, at most PER_DOC pages per document overall):
  router_table_docling_none  native_tables pages where precomputed Docling found 0 tables (router false-positive probe)
  ruled_table / borderless_or_multicol_table / indecisive_gray_zone   native_tables by structural stratum
  prose_random / prose_tableish   prose_or_skip pages (router-miss probe): random, and with aligned_table_rows >= 3
provider_directory and quant_chart_or_figure are excluded (the latter is charts, not tables; the former is 79% of
the corpus, one repetitive kind).
Split is by document (sha1 of doc_id+seed) so no document straddles tune/heldout.
Rebuild: python3 rsi/eval/build_sample.py   (fixed seed => identical output while corpus.db is unchanged)
"""
import hashlib, json, random, sqlite3
from pathlib import Path

SEED, PER_DOC, HELDOUT_PCT = 20261219, 3, 30
ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "rsi/data/corpus.db"
OUT = Path(__file__).with_name("sample_manifest.json")
NT = "route_category='native_tables'"
SLICES = [  # (name, n, where)
    ("router_table_docling_none", 50, f"{NT} AND has_precomputed_docling=1 AND docling_table_count=0 AND structural_stratum!='quant_chart_or_figure'"),
    ("ruled_table", 80, f"{NT} AND structural_stratum='ruled_table'"),
    ("borderless_or_multicol_table", 60, f"{NT} AND structural_stratum='borderless_or_multicol_table'"),
    ("indecisive_gray_zone", 50, f"{NT} AND structural_stratum='indecisive_gray_zone'"),
    ("prose_tableish", 15, "route_category='prose_or_skip' AND aligned_table_rows>=3"),
    ("prose_random", 15, "route_category='prose_or_skip'"),
]

def split_of(doc_id):
    h = int(hashlib.sha1(f"{doc_id}:{SEED}".encode()).hexdigest(), 16) % 100
    return "heldout" if h < HELDOUT_PCT else "tune"

def main():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rng = random.Random(SEED)
    used, per_doc, rows = set(), {}, []
    for name, n, where in SLICES:
        cand = c.execute(
            "SELECT dedup_key,doc_id,rel_path,page_num,route_category,structural_stratum,docling_table_count,has_precomputed_docling "
            f"FROM canonical_pages WHERE {where} ORDER BY dedup_key").fetchall()
        rng.shuffle(cand)
        got = 0
        for k, doc, rel, pg, cat, strat, dtc, hd in cand:
            if got >= n: break
            if k in used or per_doc.get(doc, 0) >= PER_DOC or not (ROOT / rel).is_file(): continue
            used.add(k); per_doc[doc] = per_doc.get(doc, 0) + 1; got += 1
            rows.append({"slice": name, "split": split_of(doc), "rel_path": rel, "page": pg, "doc_id": doc, "dedup_key": k,
                         "router_category": cat, "router_stratum": strat,
                         "docling_table_count": dtc if hd else None})
        if got < n: print(f"WARN {name}: only {got}/{n}")
    OUT.write_text(json.dumps({"seed": SEED, "per_doc_cap": PER_DOC, "heldout_pct": HELDOUT_PCT,
                               "labels": "none yet: label blind as correct | wrong | no_table", "pages": rows}, indent=1))
    from collections import Counter
    print(len(rows), "pages,", len(per_doc), "docs ->", OUT)
    print(Counter(r["slice"] for r in rows)); print(Counter(r["split"] for r in rows))

main()

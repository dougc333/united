"""Write pdf-layouts.json: one record per PDF with its layout class and the pages the two-column test flagged.

    bin/py src/make_60_groups/write_pdf_layouts.py

layout is the class used to form the groups (similar_harness_report.layout() on the 3 sampled pages, so it matches the folder names).
two_col_pages lists EVERY page flagged two-column. Source, in order: the all-page features in similar_harness_features.json (the scan
now records every page), else the all-pages flags already in the existing pdf-layouts.json, else only the 3 sampled pages; "scan"
says which ("all" or "sampled"). two_col_sampled_pages always keeps the sampled-page flags.

Reads similar_harness_features.json (from similar_harness_scan.py) and applies similar_harness_report.layout(), the rule used to
form the groups. Deterministic, no LLM. Paths are relative to the project root. Pages are 1-based.
"""
import json
from pathlib import Path

import similar_harness_report as rep

OUT = rep.HERE / "pdf-layouts.json"


def main() -> None:
    feats = rep.load_features()
    full = {}
    for r in feats:
        if "all_feat" in r:
            full[Path(r["path"]).relative_to(rep.HERE).as_posix()] = [i + 1 for i, x in enumerate(r["all_feat"]) if x["two_col"]]
    if not full and OUT.exists():   # features file still holds only the 3 sampled pages: keep the all-pages flags already written
        full = {r["path"]: r["two_col_pages"] for r in json.loads(OUT.read_text()) if r.get("scan") == "all"}
    rows = []
    for r in feats:
        rel = Path(r["path"]).relative_to(rep.HERE).as_posix()
        sampled_flags = [p + 1 for p, x in zip(r["sampled"], r["feat"]) if x["two_col"]]
        rows.append({
            "path": rel,
            "layout": rep.layout(r),
            "two_col_pages": full.get(rel, sampled_flags),
            "scan": "all" if rel in full else "sampled",
            "two_col_sampled_pages": sampled_flags,
            "sampled_pages": [p + 1 for p in r["sampled"]],
            "pages": r["pages"],
        })
    rows.sort(key=lambda x: x["path"])
    OUT.write_text("[\n" + ",\n".join(json.dumps(x) for x in rows) + "\n]\n")   # one record per line
    from collections import Counter
    c = Counter(x["layout"] for x in rows)
    print(f"{len(rows)} PDFs -> {OUT}")
    for k, v in c.most_common():
        print(f"  {k}: {v}")
    print(f"  full per-page scan available for {sum(x['scan'] == 'all' for x in rows)} PDFs, sampled pages only for the rest")
    print(f"  PDFs with a flagged page: {sum(bool(x['two_col_pages']) for x in rows)}")


if __name__ == "__main__":
    main()

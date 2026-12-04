"""Write pdf-layouts.json: one record per PDF with its layout class and the sampled pages the two-column test flagged.

    bin/py src/make_60_groups/write_pdf_layouts.py

Reads similar_harness_features.json (from similar_harness_scan.py) and applies similar_harness_report.layout(), the rule used to
form the groups. Deterministic, no LLM. Paths are relative to the project root. Pages are 1-based.
"""
import json
from pathlib import Path

import similar_harness_report as rep

OUT = rep.HERE / "pdf-layouts.json"


def main() -> None:
    feats = json.loads(rep.FEATS.read_text())
    rows = []
    for r in feats:
        rows.append({
            "path": Path(r["path"]).relative_to(rep.HERE).as_posix(),
            "layout": rep.layout(r),
            "two_col_pages": [p + 1 for p, x in zip(r["sampled"], r["feat"]) if x["two_col"]],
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
    print(f"  PDFs with a flagged page: {sum(bool(x['two_col_pages']) for x in rows)}")


if __name__ == "__main__":
    main()

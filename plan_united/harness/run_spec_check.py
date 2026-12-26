"""Check the tables of a finished run against specs/tables. No model, no cost; the run itself is only read.

  /Users/dc/geha/.venv/bin/python run_spec_check.py [run folder] [where to save]
"""
import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

from table_harness.pipelines import check_spec
from table_harness.pipelines.confirm import confirm

HERE = Path(__file__).resolve().parent
UNITED = Path("/Users/dc/united")
MARKED, AGREED = UNITED / "colab_ui/reviews/leave_out.json", HERE.parent / "planning/leave_out_agreed.json"
BY_EYE = json.loads((HERE / "specs/seen_by_eye.json").read_text())
FIELDS = ["verdict", "wrong_page", "rel_path", "document", "page_status", "spec", "rule", "level", "found_on_page", "block", "row", "col", "found", "how", "seen_by_eye"]


def one_document(job):
    run, document, rel, pages = job
    blocks = lambda p: json.loads((run / document / f"page-{p:03d}" / "blocks.json").read_text())  # noqa: E731
    status, tables, boxes = dict(pages), [], {}
    for p, _ in pages:
        for b in blocks(p):
            if b.get("rows"):
                tables.append((p, b["id"], b["rows"]))
                boxes[p, b["id"]] = b["rows"], b["box"]
    found, seen = check_spec.check_document(tables, check_spec.load(), document)
    if found:
        with pymupdf.open(UNITED / rel) as pdf:
            for f in found:
                kinds = lambda p: [(b["type"], b.get("text") or "") for b in blocks(p)]  # noqa: E731
                f["verdict"], f["how"], f["wrong_page"] = confirm(f, pdf, *boxes[f["page"], f["block"]], kinds)
                eye = next((e for e in BY_EYE if document.startswith(e["document"]) and e["page"] == f["wrong_page"] and e["rule"] == f["rule"]), None)
                if eye:
                    f.update(verdict=eye["verdict"], how=eye["how"], seen_by_eye="yes")
                f.update(document=document, rel_path=rel, page_status=status[f["page"]], found_on_page=f["page"])
    return found, [(document, p, b, s, status[p]) for p, b, s in seen]


def left_out():
    """{(rel_path, page or None)}: pages the person left out; None stands for the whole document."""
    out = set()
    for x in json.loads(MARKED.read_text()):
        out |= {(x["rel_path"], p) for p in ([None] if x["whole_document"] else x["pages"])}
    return out | {(x["rel_path"], x["page"]) for x in json.loads(AGREED.read_text())}


def main(run, save):
    db = sqlite3.connect(f"file:{run}/run.db?mode=ro", uri=True)
    out, jobs = left_out(), defaultdict(list)
    for d, p, rel, st in db.execute("select document,page,rel_path,status from pages where tables>0 order by document,page"):
        if (rel, None) not in out and (rel, p) not in out:
            jobs[d, rel].append((p, st))
    found, seen = [], []
    with ProcessPoolExecutor(6) as pool:
        for f, s in pool.map(one_document, [(run, d, rel, ps) for (d, rel), ps in jobs.items()], chunksize=16):
            found += f
            seen += s
    save.mkdir(parents=True, exist_ok=True)
    found.sort(key=lambda f: (f["page_status"] != "passed by code", ["real", "not settled", "rule's mistake"].index(f["verdict"]), f["spec"], f["rule"], f["document"], f["wrong_page"]))
    with open(save / "findings.csv", "w", newline="") as h:
        w = csv.DictWriter(h, FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(found)
    counts = {}
    for st in ("passed by code", "for the model"):
        for s in sorted({x[3] for x in seen}):
            S = [x for x in seen if x[3] == s and x[4] == st]
            F = [f for f in found if f["spec"] == s and f["page_status"] == st]
            real = [f for f in F if f["verdict"] == "real"]
            if S:
                counts[f"{s}, {st}"] = {"tables checked": len({x[:3] for x in S}), "pages checked": len({x[:2] for x in S}), "findings": len(F),
                    "verdicts": Counter(f["verdict"] for f in F), "pages really wrong": len({(f["document"], f["wrong_page"]) for f in real}),
                    "tables really wrong": len({(f["document"], f["wrong_page"], f["block"]) for f in real}),
                    "by rule": {f"{r}: {v}": n for (r, v), n in Counter((f["rule"], f["verdict"]) for f in F).items()}}
    (save / "counts.json").write_text(json.dumps(counts, indent=2))
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]) if a else HERE.parent / "out_batch2", Path(a[1]) if len(a) > 1 else HERE / "runs/spec-check")

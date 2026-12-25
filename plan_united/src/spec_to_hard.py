"""Passed pages of batch 2 on which the spec check still finds a real error get the status "for the model". No AI.

    python spec_to_hard.py SPEC_CHECK_FOLDER [run folder]      (made by harness/run_spec_check.py RUN_FOLDER SPEC_CHECK_FOLDER)
"""
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from config import HOME

if __name__ == "__main__":
    run = Path(sys.argv[2]) if len(sys.argv) > 2 else HOME / "out_batch2"
    bad = defaultdict(set)
    for r in csv.DictReader(open(Path(sys.argv[1]) / "findings.csv")):
        if r["verdict"] == "real" and r["page_status"] == "passed by code":
            bad[r["document"], int(r["wrong_page"])].add(f"{r['spec']}: {r['rule']}")
    db, n = sqlite3.connect(run / "run.db"), 0
    for (d, p), why in bad.items():
        text = "spec check, table: " + "; ".join(sorted(why))
        n += db.execute("update pages set status='for the model', why=? where document=? and page=? and status='passed by code'", (text, d, p)).rowcount
        f = run / d / f"page-{p:03d}/check.json"
        c = json.loads(f.read_text())
        f.write_text(json.dumps({**c, "status": "for the model", "why": [*c.get("why", []), text]}, ensure_ascii=False))
    db.commit()
    print(n, "pages moved to the hard pages")

"""Policy rules for the whole of batch 2, with the state machine in policy_rules.py. No AI.

    python run_rules.py        reads out_batch2/, writes out_batch2/rules.db

Tables in rules.db:
  rules       one row for each rule, only from complete documents
  documents   every document with its status: "loaded", or "not loaded" with the reason (pages waiting for the model, facts missing, words in no rule)
"""
import json
import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import join_tables
import policy_rules
from config import HOME, left_out
from run_tables import GOOD, OUT

SKIP = ("newsletter", "form")


def one(job):
    rel_path, kind, folder = job
    pages, waiting, out = {}, [], left_out(rel_path)
    for f in sorted((OUT / folder).glob("page-*/blocks.json")):
        n = int(f.parent.name[5:])
        read = json.loads((f.parent / "check.json").read_text())["status"] == "passed by code"
        if out(n, read=read):
            continue
        pages[n] = [b for b in json.loads(f.read_text()) if b["type"] != "table" or b.get("verdict", "correct") in GOOD]
        if not read:
            waiting.append(n)
    try:
        m = policy_rules.Machine(rel_path, join_tables.mend(pages), waiting).run()
        return rel_path, kind, folder, len(pages), waiting, policy_rules.missing(m, rel_path), m.unread, m.rules, ""
    except Exception as e:
        return rel_path, kind, folder, len(pages), waiting, [], [], [], f"{type(e).__name__}: {e}"


if __name__ == "__main__":
    run = sqlite3.connect(f"file:{OUT / 'run.db'}?mode=ro", uri=True)
    folders = dict(run.execute("select distinct rel_path, document from pages"))
    kinds = {r: k for k, _, _, r in (l.rstrip("\n").split("\t") for l in open(HOME / "planning/batch2_kinds.tsv"))}
    jobs = [(r, k, folders[r]) for r, k in kinds.items() if r in folders and k not in SKIP]
    (OUT / "rules.db").unlink(missing_ok=True)
    db = sqlite3.connect(OUT / "rules.db")
    db.execute("create table documents(rel_path primary key, document, kind, status, pages, rules, waiting, missing, unread, error)")
    c = Counter()
    with ProcessPoolExecutor(6) as pool:
        for rel_path, kind, folder, n, waiting, lack, unread, rules, error in pool.map(one, jobs):
            status = "loaded" if rules and not (waiting or lack or unread or error) else "no rules" if not (rules or waiting or lack or unread or error) else "not loaded"
            if status == "loaded":
                policy_rules.store(db, rel_path, rules)
            db.execute("insert into documents values(?,?,?,?,?,?,?,?,?,?)", (rel_path, folder, kind, status, n, len(rules), json.dumps(waiting), json.dumps(lack), json.dumps([(u["page"], u["block"], u["words"][:10]) for u in unread], ensure_ascii=False), error))
            c[kind, status] += 1
    db.commit()
    for k, v in sorted(c.items()):
        print(*k, v)
    print(db.execute("select count(*) from rules").fetchone()[0] if c else 0, "rules")

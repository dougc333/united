"""Makes data/v3.db: the final reading of the directories (providers/out/v3-all and extra-v3) with what the footnotes mean.

    bin/py provider_review/build_final.py

Only reads providers/out, provider_records/providers.db and data/index.db (the reading that the 60 test pages were answered on, which stays as it is).
Documents keep their number and the random check keeps its pages, so links and answers stay valid."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

import index

RUNS = index.FINAL_RUNS
RECORDS = index.ROOT / "provider_records/providers.db"
EXTRA = """
create table if not exists footsets(id integer primary key, here text, facing text, none text, unique(here, facing, none));
create table if not exists foot(row integer primary key, sets int);
"""


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def copy_unread(db) -> None:
    """Documents that the final runs do not have (tables read as a sample) come over from the earlier reading."""
    db.execute("attach ? as old", (f"file:{index.DB}?mode=ro",))
    for d in db.execute("select o.* from old.docs o join docs n on n.id=o.id where n.run='' and o.run<>''").fetchall():
        n = db.execute("select coalesce(max(id),0) from rows").fetchone()[0]
        cols = [c[1] for c in db.execute("pragma table_info(rows)")][1:]
        names = ",".join(f'"{c}"' for c in cols)
        old = db.execute(f"select {names} from old.rows where doc=? order by seq", (d["id"],)).fetchall()
        with db:
            db.executemany(f"insert into rows(id,{names}) values({','.join('?' * (len(cols) + 1))})", [(n + i, *r) for i, r in enumerate(old, 1)])
            db.executemany("insert into search(rowid,name,npi,place,specialty) values(?,?,?,?,?)",
                           [(n + i, f'{r["name"]} {r["group"]}', r["npi"], f'{r["city"]} {r["state"]} {r["zip"]}', f'{r["specialty"]} {r["section"]}') for i, r in enumerate(old, 1)])
            db.execute("insert into pages select * from old.pages where doc=?", (d["id"],))
            db.execute("update docs set layout=?,run=?,stamp=?,full=?,pages=?,checked=? where id=?", (d["layout"], d["run"], d["stamp"], d["full"], d["pages"], d["checked"], d["id"]))
    db.commit()
    db.execute("detach old")


def meanings(db) -> None:
    """Footnotes: the rows of a document are in the same order in the final data, and the names must agree too."""
    book = sqlite3.connect(f"file:{RECORDS}?mode=ro", uri=True)
    sets: dict[tuple, int] = {}
    for run in RUNS:
        theirs = sqlite3.connect(f"file:{index.OUT / run / 'providers.db'}?mode=ro", uri=True)
        got = {row: (a or "", b or "", c or "") for row, a, b, c in book.execute("select row,meanings,meanings_from_facing_page,codes_without_meaning from listings where run=?", (run,))}
        say(run, len(got), "entries with a record")
        for d in db.execute("select id,path from docs where run=?", (run,)).fetchall():
            mine = db.execute("select id,page,col,y,name from rows where doc=? order by seq", (d["id"],)).fetchall()
            new = theirs.execute("select id,page,col,y,name from rows where path=? order by id", (d["path"],)).fetchall()
            if len(mine) != len(new) or any((a["page"], a["col"], a["y"], a["name"]) != tuple(b[1:]) for a, b in zip(mine, new)):
                raise SystemExit(f"rows differ: {d['path']}")
            out = []
            for a, b in zip(mine, new):
                x = got.get(b[0])
                x = x and tuple("" if v in ("{}", "[]") else v for v in x)
                if x and any(x):
                    if x not in sets:
                        sets[x] = len(sets) + 1
                        db.execute("insert into footsets values(?,?,?,?)", (sets[x], *x))
                    out.append((a["id"], sets[x]))
            with db:
                db.executemany("insert into foot values(?,?)", out)
        theirs.close()


def main() -> None:
    part = index.FINAL.with_suffix(".part")
    for f in (part, Path(f"{part}-wal"), Path(f"{part}-shm")):
        f.unlink(missing_ok=True)
    old = index.connect()
    docs = old.execute("select id,path,title,state,source,total from docs").fetchall()
    rand = old.execute("select * from random").fetchall()
    old.close()
    db = sqlite3.connect(f"file:{part}", uri=True)
    db.row_factory = sqlite3.Row
    db.executescript("pragma journal_mode=off; pragma synchronous=off;" + index.SCHEMA + EXTRA)
    db.executemany("insert into docs(id,path,title,state,source,total) values(?,?,?,?,?,?)", [tuple(d) for d in docs])
    db.executemany("insert into random values(?,?,?,?)", [tuple(r) for r in rand])
    db.commit()
    index.TAKE = re.compile("|".join(RUNS))
    say(index.once(db), "documents loaded")
    copy_unread(db)
    meanings(db)
    with db:
        db.execute("insert or replace into meta values('runs',?)", (json.dumps(RUNS),))
    say(*[tuple(r) for r in db.execute("select run,count(*),sum(pages) from docs group by 1")], tuple(db.execute("select count(*) from foot").fetchone()), tuple(db.execute("select count(*) from footsets").fetchone()))
    db.close()
    os.replace(part, index.FINAL)
    say("done")


if __name__ == "__main__":
    sys.exit(main())

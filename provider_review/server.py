"""The review site for the provider directories.

    bin/py provider_review/server.py        then open http://127.0.0.1:8531

Only this Mac can open it. Answers are added to reviews/reviews.jsonl at once; nothing is overwritten, the last line for a page counts.
No model and no paid service."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import signal
import sys
import threading
import time
from collections import OrderedDict, defaultdict
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import index
import pdfwork

HERE = Path(__file__).resolve().parent
DIST = HERE / os.environ.get("DIST", "ui/dist")
REVIEWS = Path(os.environ.get("REVIEWS", HERE / "reviews/reviews.jsonl"))
PORT = int(os.environ.get("PORT", 8531))
ZOOM = 2.2
RANDOM_N = {"3 columns": 50, "4 columns": 50, "5 columns": 50, "New Jersey dentists": 25, "table": 25}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
FIELDS = {"entry", "name", "group", "npi", "provider_id", "license", "specialty", "section", "county", "address", "city", "state", "zip", "phone", "codes", "notes", "accepting", "other"}

SCORE = HERE.parent / "providers/score"                    # test pages drawn at random by the provider work
NJ_NEW = "2026-12-25T20:46"                                # New Jersey was read again then; earlier answers are kept but not counted

local = threading.local()


class Test:
    """The test pages. "first": the 60 for dc, mixed so that every part of them has all layouts. "secret": all test pages, also those not shown."""
    first: list[tuple[str, int]] = []
    kept: set[tuple[str, int]] = set()                      # the same 60, to look up
    secret: set[tuple[str, int]] = set()

    @classmethod
    def load(cls):
        if (SCORE / "first60.json").exists():
            pages = [(x["path"], x["page"], x["layout"]) for x in json.loads((SCORE / "first60.json").read_text())]
            place = defaultdict(int)
            order = []
            for x in sorted(pages, key=lambda x: hashlib.md5(f"test {x[0]} {x[1]}".encode()).digest()):
                order.append((place[x[2]], x[2], x))
                place[x[2]] += 1
            cls.first = [(x[0], x[1]) for _, _, x in sorted(order)]
        cls.kept = set(cls.first)
        cls.secret = set(cls.first)
        if (SCORE / "sets.json").exists():
            cls.secret |= {(x["path"], x["page"]) for x in json.loads((SCORE / "sets.json").read_text())["test"]}

    @classmethod
    def items(cls):
        ids = {d["path"]: d["id"] for d in Docs.get()}
        return [(ids[p], n) for p, n in cls.first if p in ids]

    @classmethod
    def state(cls) -> dict:
        path = {d["id"]: d for d in Docs.get()}
        got = [(d, n, current(path[d]["path"], n, d)) for d, n in cls.items()]
        done = [a for _, _, a in got if a and a["verdict"]]
        layouts = {}
        for d, n, a in got:
            x = layouts.setdefault(path[d]["layout"], {"all": 0, "done": 0})
            x["all"] += 1
            x["done"] += bool(a and a["verdict"])
        return {"all": len(got), "done": len(done), "wrong": sum(a["verdict"] == "wrong" for a in done), "layouts": layouts}

    @classmethod
    def blind(cls, path: str, page: int) -> bool:
        """No hints from the checks on a test page until all 60 are answered; the other test pages never give any."""
        if (path, page) not in cls.secret:
            return False
        s = cls.state()
        return not ((path, page) in cls.first and s["done"] == s["all"])


def db():
    if not hasattr(local, "db"):
        local.db = index.connect(file=index.FINAL)
    return local.db


def sql(q, *a):
    return db().execute(q, a).fetchall()


def old_sql(q, *a):
    """The earlier reading (data/index.db). The test pages and the pages that dc answered on it are still shown from there."""
    if not hasattr(local, "old"):
        local.old = index.connect()
    return local.old.execute(q, a).fetchall()


# ---------------------------------------------------------------- answers
class Answers:
    def __init__(self):
        self.lock = threading.Lock()
        self.by: dict[tuple[str, int], dict] = {}
        self.marks: dict[tuple, str] = {}                  # what was on screen, for answers given before answers carried it themselves
        side = REVIEWS.with_name("marks.jsonl")
        for line in side.read_text().splitlines() if side.exists() else []:
            m = json.loads(line)
            self.marks[(m["path"], m["page"], m["at"])] = m["seen"]
        if REVIEWS.exists():
            for line in REVIEWS.read_text().splitlines():
                if line.strip():
                    self.take(json.loads(line))

    def take(self, x):
        key = (x["path"], x["page"])
        if x["verdict"] or x["note"] or x["marks"] or x["missing"]:
            self.by[key] = x
        else:
            self.by.pop(key, None)

    def add(self, x):
        with self.lock:
            REVIEWS.parent.mkdir(exist_ok=True)
            with REVIEWS.open("a") as f:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
                f.flush()
            self.take(x)


answers: Answers


marks_now: dict[tuple, str] = {}


def mark_in(ask, doc: int, page: int) -> str:
    """The mark of a page in one of the two readings; "" when the page is not read there."""
    key = (ask is sql, doc, page)
    if key not in marks_now:
        rows = ask("select * from rows where doc=? and page=? order by seq", doc, page)
        read = rows or ask("select 1 from pages where doc=? and page=?", doc, page)
        marks_now[key] = index.mark_of(([r[c] for c in index.COLS], r["fields"]) for r in rows) if read else ""
    return marks_now[key]


def seen_of(x) -> str | None:
    return x.get("seen") or answers.marks.get((x["path"], x["page"], x["at"]))


def reading(path: str, page: int, doc: int):
    """Which reading a page shows, and why: the final one (sql), or the earlier one (old_sql) for the 60 test pages and for pages
    that were answered on it and read differently since. So no answer changes its meaning."""
    if (path, page) in Test.kept:
        return old_sql, "test"
    x = answers.by.get((path, page))
    if x and (seen := seen_of(x)) and seen != mark_in(sql, doc, page) and seen == mark_in(old_sql, doc, page):
        return old_sql, "answered"
    return sql, ""


def mark_now(path: str, doc: int, page: int) -> str:
    """The mark of what the page shows now."""
    return mark_in(reading(path, page, doc)[0], doc, page)


def stale(x, doc: int) -> bool:
    """Was the page read again, with another result, after this answer?"""
    if x["layout"] == "New Jersey dentists" and x["at"] < NJ_NEW:
        return True
    now = mark_now(x["path"], doc, x["page"])
    return bool(now) and seen_of(x) != now


def current(path: str, page: int, doc: int):
    """The answer for a page, if it is about what the page shows now."""
    x = answers.by.get((path, page))
    return None if x is None or stale(x, doc) else x


def wrong_entries(x) -> int:
    return len({m["entry"] for m in x["marks"] if m["entry"] != "page"}) + x["missing"] or int(x["verdict"] == "wrong")


# ---------------------------------------------------------------- documents and lists of pages
class Docs:
    """All documents with their counts, worked out again when the index has changed."""
    at = None
    lock = threading.Lock()
    rows: list[dict] = []

    @classmethod
    def get(cls) -> list[dict]:
        with cls.lock:
            now = sql("select (select count(*) from docs) || '/' || (select group_concat(stamp||':'||checked) from docs) as v")[0]["v"]
            if now != cls.at:
                sums = {r["doc"]: dict(r) for r in sql("""select doc, sum(rows) rows, sum(bad) bad, sum(npi) npi, sum(miss_npi) miss_npi, sum(miss_zip) miss_zip, sum(miss_phone) miss_phone,
                    sum(risk>0) risky, sum(rows>0 or npi+zip+phone>0) with_providers from pages group by doc""")}
                zero = dict(rows=0, bad=0, npi=0, miss_npi=0, miss_zip=0, miss_phone=0, risky=0, with_providers=0)
                cls.rows = [dict(r) | zero | {k: v for k, v in sums.get(r["id"], {}).items() if k != "doc"} for r in sql("select * from docs")]
                cls.at = now
                marks_now.clear()
            return cls.rows


def reviewed_by_doc():
    out, ids = defaultdict(lambda: [0, 0]), {d["path"]: d["id"] for d in Docs.get()}
    for (path, _), x in list(answers.by.items()):
        if x["verdict"] and path in ids and not stale(x, ids[path]):
            out[path][0] += 1
            out[path][1] += x["verdict"] == "wrong"
    return out


def status(d) -> str:
    return "all" if d["full"] or d["run"] and d["pages"] >= d["total"] else "sample" if d["run"] else "none" if d["layout"] in ("no list", "other list") else "waiting"


def documents():
    seen = reviewed_by_doc()
    return [{k: d[k] for k in ("id", "title", "state", "layout", "source", "total", "pages", "rows", "bad", "npi", "miss_npi", "miss_zip", "miss_phone", "risky")}
            | {"file": d["path"].rsplit("/", 1)[-1], "status": status(d), "reviewed": seen[d["path"]][0] if d["path"] in seen else 0, "wrong": seen[d["path"]][1] if d["path"] in seen else 0} for d in Docs.get()]


def random_pages(layout: str) -> tuple[list[tuple[int, int]], int]:
    """The random check of one layout: pages that can be reviewed now, and how many of the chosen ones are not read yet."""
    want, ready, waiting = RANDOM_N.get(layout, 25), [], 0
    path = {d["id"]: d["path"] for d in Docs.get()}
    for r in sql("""select r.doc, r.page, d.full, p.page is not null as have, p.rows>0 or p.npi+p.zip+p.phone>0 as useful
                    from random r join docs d on d.id=r.doc left join pages p on p.doc=r.doc and p.page=r.page where r.layout=? order by r.pos""", layout):
        if len(ready) + waiting >= want:
            break
        if (path[r["doc"]], r["page"]) in Test.secret:
            continue
        if r["have"]:
            if r["useful"]:
                ready.append((r["doc"], r["page"]))
        elif not r["full"] and layout != "table":          # tables with lines are only read as a sample
            waiting += 1
    return ready, waiting


def interval(bad: int, n: int) -> list[float]:
    """95% Wilson interval."""
    if not n:
        return [0, 1]
    z, p = 1.96, bad / n
    mid, half, scale = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)), 1 + z * z / n
    return [max(0, (mid - half) / scale), min(1, (mid + half) / scale)]


def random_check():
    path = {d["id"]: d["path"] for d in Docs.get()}
    totals = defaultdict(lambda: [0, 0])
    for d in Docs.get():
        totals[d["layout"]][0] += 1
        totals[d["layout"]][1] += d["total"]
    out = []
    for layout in sorted((l for l in totals if l and l not in ("no list", "other list")), key=lambda l: -totals[l][1]):
        ready, waiting = random_pages(layout)
        got = [(p, current(path[p[0]], p[1], p[0])) for p in ready]
        done = [(p, a) for p, a in got if a and a["verdict"]]
        wrong = [a for _, a in done if a["verdict"] == "wrong"]
        rows = sum(a["rows"] for _, a in done)
        out.append({"layout": layout, "documents": totals[layout][0], "all_pages": totals[layout][1], "ready": len(ready), "waiting": waiting, "reviewed": len(done), "wrong": len(wrong),
                    "range": interval(len(wrong), len(done)), "entries": rows, "wrong_entries": sum(wrong_entries(a) for a in wrong)})
    return out


def summary():
    docs = Docs.get()
    s = {k: sum(d[k] for d in docs) for k in ("pages", "rows", "bad", "npi", "miss_npi", "risky")}
    count = defaultdict(int)
    for d in docs:
        count[status(d)] += 1
    meta = {r["key"]: r["value"] for r in sql("select * from meta")}
    ids = {d["path"]: d["id"] for d in docs}
    given = [a for a in list(answers.by.values()) if a["verdict"] and a["path"] in ids]
    done = [a for a in given if not stale(a, ids[a["path"]])]
    return s | {"documents": len(docs), "total_pages": sum(d["total"] for d in docs), "status": count, "updated": float(meta.get("updated", 0)), "reviewed": len(done), "changed": len(given) - len(done),
                "wrong": sum(a["verdict"] == "wrong" for a in done), "test": Test.state(), "random": random_check()}


WHAT = {"npi": "miss_npi>0", "rows": "bad>0", "names": "miss_name+lost>0", "numbers": "miss_zip+miss_phone+miss_pid+extra>0", "odd": "odd>0", "any": "risk>0"}


PAGE_CAUSES = {"nothing": "rows=0 and miss_npi+miss_zip+miss_phone+miss_pid+miss_name>0", "missed npi": "miss_npi>0", "missed name": "miss_name+lost>0", "missed zip": "miss_zip>0",
               "missed phone": "miss_phone>0", "missed pid": "miss_pid>0", "extra": "extra>0", "odd": "odd>0"}


class Causes:
    """Pages by what is wrong with them, test pages left out. Worked out again when the index has changed."""
    at = None
    lock = threading.Lock()
    pages: dict[str, set] = {}

    @classmethod
    def get(cls) -> dict[str, set]:
        path = {d["id"]: d["path"] for d in Docs.get()}
        with cls.lock:
            if cls.at != Docs.at:
                got = defaultdict(set)
                for name, where in PAGE_CAUSES.items():
                    got[name] |= {(r["doc"], r["page"]) for r in sql(f"select doc,page from pages where risk>0 and {where}")}
                for r in sql("select r.doc,r.page,r.problems from pages p join rows r on r.doc=p.doc and r.page=p.page where p.bad>0 and r.problems<>''"):
                    for cause in r["problems"].split("; "):
                        got["row: " + cause].add((r["doc"], r["page"]))
                cls.pages = {k: {i for i in v if (path[i[0]], i[1]) not in Test.secret} for k, v in got.items()}
                cls.at = Docs.at
            return cls.pages

    @classmethod
    def counts(cls) -> list[dict]:
        return sorted(({"cause": k, "pages": len(v)} for k, v in cls.get().items() if v), key=lambda x: (x["cause"] != "nothing", x["cause"].startswith("row: "), -x["pages"]))


def queue(q) -> dict:
    """A list of pages to go through, as [document, page]. The order is worked out once, so it does not move while dc reviews."""
    kind, show = q.get("list", "risk"), q.get("show", "todo")
    path = {d["id"]: d["path"] for d in Docs.get()}
    if kind == "test":
        items, show = Test.items(), "all"
    elif kind == "random":
        items = random_pages(q.get("layout", "3 columns"))[0]
    elif kind == "doc":
        items = [(r["doc"], r["page"]) for r in sql(f"select doc,page from pages where doc=? {'and risk>0' if show == 'problems' else ''} order by page", int(q["doc"])) if show != "problems" or (path[r["doc"]], r["page"]) not in Test.secret]
    elif kind == "mine":
        ids = {d["path"]: d["id"] for d in Docs.get()}
        items = [(ids[p], n) for (p, n), a in sorted(list(answers.by.items()), key=lambda x: x[1]["at"], reverse=True) if p in ids]
    else:                                                  # the worst 3 pages of every document first, so that one bad document does not fill the list
        got, per = sql(f"select doc,page,risk from pages where risk>0 and {WHAT.get(q.get('what'), 'risk>0')} order by risk desc, doc, page"), defaultdict(int)
        first, rest = [], []
        only = Causes.get().get(q["cause"], set()) if q.get("cause") else None
        for r in got:
            if (path[r["doc"]], r["page"]) in Test.secret or only is not None and (r["doc"], r["page"]) not in only:
                continue
            per[r["doc"]] += 1
            (first if per[r["doc"]] <= 3 else rest).append((r["doc"], r["page"]))
        items = first + rest
    verdict = lambda i: (current(path[i[0]], i[1], i[0]) or {}).get("verdict")  # noqa: E731
    whole = len(items)
    if show == "todo":
        items = [i for i in items if not verdict(i)]
    elif show in ("wrong", "correct"):
        items = [i for i in items if verdict(i) == show]
    elif show == "changed":
        items = [i for i in items if (a := answers.by.get((path[i[0]], i[1]))) and stale(a, i[0])]
    return {"items": items[:30000], "start": next((n for n, i in enumerate(items) if not verdict(i)), 0) if kind == "test" else 0, "count": len(items), "whole": whole}


def cards(items) -> list[dict]:
    """What the lists show for some pages."""
    out, names = [], {d["id"]: d for d in Docs.get()}
    for doc, page in items[:100]:
        r = sql("select * from pages where doc=? and page=?", doc, page)
        d = names.get(doc)
        if not d:
            continue
        a = answers.by.get((d["path"], page))
        out.append({"doc": doc, "page": page, "title": d["title"], "layout": d["layout"], "review": a, "changed": bool(a) and stale(a, doc), "test": (d["path"], page) in Test.first})
    return out


# ---------------------------------------------------------------- one page
pool: ProcessPoolExecutor
pictures: OrderedDict = OrderedDict()
picture_lock = threading.Lock()


def picture(doc: int, page: int) -> bytes:
    key = (doc, page)
    with picture_lock:
        if key in pictures:
            pictures.move_to_end(key)
            return pictures[key]
    d = next(x for x in Docs.get() if x["id"] == doc)
    png = pool.submit(pdfwork.picture, d["path"], page, ZOOM).result(timeout=60)
    with picture_lock:
        pictures[key] = png
        while len(pictures) > 80:
            pictures.popitem(last=False)
    return png


def entry(r) -> dict:
    x = {k: r[k] for k in ("id", "page", *index.COLS, "col", "y")}
    return x | {"meanings": [], "more": bool(r["more"]), "fields": json.loads(r["fields"] or "{}"), "problems": [p for p in r["problems"].split("; ") if p], "odd": [p for p in r["odd"].split("; ") if p], "boxes": []}


def footnotes(rows: list[dict]) -> None:
    """What the footnotes of these entries mean, as printed: [code, meaning, where it is printed]."""
    if not rows:
        return
    got = {r["row"]: r for r in sql(f"""select f.row, s.here, s.facing, s.none from foot f join footsets s on s.id=f.sets where f.row in ({','.join('?' * len(rows))})""", *(r["id"] for r in rows))}
    for r in rows:
        if x := got.get(r["id"]):
            r["meanings"] = [[c, m, "page"] for c, m in json.loads(x["here"] or "{}").items()] + [[c, m, "facing"] for c, m in json.loads(x["facing"] or "{}").items()] + [[c.strip(), "", "none"] for c in x["none"].split(",") if c.strip()]


def join(boxes: list, line: list) -> None:
    col, y0, y1, x0, x1 = line
    if boxes and boxes[-1]["col"] == col:
        boxes[-1]["box"][3] = max(boxes[-1]["box"][3], y1)
    else:
        boxes.append({"col": col, "box": [x0, y0 - 1, x1, y1]})


def page_view(doc: int, page: int) -> dict:
    d = next((x for x in Docs.get() if x["id"] == doc), None)
    if not d:
        raise KeyError("no such document")
    ask, why = reading(d["path"], page, doc)
    if ask is old_sql:
        o = old_sql("select layout,run,stamp from docs where id=?", doc)[0]
        d = d | {"layout": o["layout"], "run": o["run"], "stamp": o["stamp"]}
    got = ask("select * from pages where doc=? and page=?", doc, page)
    info = dict(got[0]) if got else None
    rows = [entry(r) for r in ask("select * from rows where doc=? and page=? order by seq", doc, page)]
    if ask is sql:
        footnotes(rows)
    for i, r in enumerate(rows):
        r["n"], r["key"] = i + 1, f'{r["col"]}:{r["y"]}' + (f":{i}" if not r["y"] else "")
    layout = (info or {}).get("layout") or d["layout"]
    check = bool(info and info["miss_npi"] + info["miss_zip"] + info["miss_phone"] + info["miss_pid"] + info["miss_name"])
    seen = pool.submit(pdfwork.look, d["path"], page, layout, d["layout"], check).result(timeout=60)
    before, flows_on = None, False
    answer = answers.by.get((d["path"], page))
    changed = bool(answer) and stale(answer, doc)
    if layout == "table":
        at = 0
        for r in rows:                                     # rows come in printed order
            want, name = re.sub(r"\D", "", r["phone"]), re.sub(r"\W", "", r["name"]).lower()
            for i in range(at, len(seen["table"])):
                if want in seen["table"][i]["digits"] if want else name and name in seen["table"][i]["text"]:
                    r["boxes"], at = [{"col": 1, "box": seen["table"][i]["box"]}], i + 1
                    break
    else:
        starts, cur, carried = {(r["col"], round(r["y"], 1)): r for r in rows}, "before", []
        for col, y0, y1, x0, x1, heading in seen["lines"]:
            if heading:
                cur = None
                continue
            cur = starts.get((col, round(y0, 1)), cur)
            if cur is not None:
                join(carried if cur == "before" else cur["boxes"], [col, y0, y1, x0, x1])
        if carried:
            last = ask("select * from rows where doc=? and page=? order by seq desc limit 1", doc, page - 1)
            before = {"boxes": carried, "entry": entry(last[0]) if last else None}
        if seen["flows_on"] and not seen["flows_on"][2] and rows:
            nxt = ask("select col,y from rows where doc=? and page=? order by seq limit 1", doc, page + 1)
            flows_on = bool(nxt) and (nxt[0]["col"], round(nxt[0]["y"], 1)) != tuple(seen["flows_on"][:2])
    blind = Test.blind(d["path"], page)
    if blind:
        for r in rows + ([before["entry"]] if before and before["entry"] else []):
            r["problems"], r["odd"] = [], []
        seen["missed"], info = [], info and {k: 0 for k in info} | {"npi": info["npi"], "rows": info["rows"], "orphans": "[]"}
    near = {k: (sql(f"select {f}(page) p from pages where doc=? and page{op}?", doc, page)[0]["p"]) for k, f, op in (("previous", "max", "<"), ("next", "min", ">"))}
    return {"doc": {k: d[k] for k in ("id", "title", "state", "layout", "total", "pages")} | {"file": d["path"].rsplit("/", 1)[-1], "status": status(d)}, "page": page, "blind": blind, "test": (d["path"], page) in Test.first, "read": bool(info),
            "kind": (info or {}).get("kind"), "info": info and {k: info[k] for k in ("rows", "bad", "odd", "npi", "zip", "phone", "miss_npi", "miss_zip", "miss_phone", "miss_pid", "miss_name", "extra")}, "lost": json.loads(info["orphans"] or "[]") if info and info["lost"] else [],
            "w": seen["w"], "h": seen["h"], "rows": rows, "missed": seen["missed"], "before": before, "flows_on": flows_on, "near": near, "review": None if changed else answer, "old": answer if changed else None, "seen": mark_in(ask, doc, page),
            "version": {"run": d["run"], "at": d["stamp"], "final": ask is sql and d["run"] in index.FINAL_RUNS, "why": why}}


# ---------------------------------------------------------------- search
PLACES = {"name": "name", "npi": "npi", "city": "place", "specialty": "specialty"}


def search(q) -> dict:
    words = re.findall(r"\w+", q.get("q", ""))[:8]
    size, at = 50, max(0, int(q.get("from", 0)))
    if not words:
        return {"items": [], "count": 0, "more": False}
    col = PLACES.get(q.get("in", ""))
    match = " AND ".join((f"{col} : " if col else "") + f'"{w}"*' for w in words)
    join_docs, where, args = "", "", [match]
    if q.get("state"):
        where, args = where + " and d.state=?", args + [q["state"]]
    if q.get("show") == "problems":
        where += " and r.problems<>''"
    if where:
        join_docs = "join rows r on r.id=s.rowid join docs d on d.id=r.doc"
    base = f"from search s {join_docs} where s.search match ? {where}"
    db().set_progress_handler(lambda t=time.time() + 8: time.time() > t, 20000)       # give up after 8 seconds
    try:
        ids = [r[0] for r in db().execute(f"select s.rowid {base} order by s.rowid limit ? offset ?", (*args, size + 1, at))]
        count = db().execute(f"select count(*) from (select 1 {base} limit 100001)", args).fetchone()[0]
    except index.sqlite3.OperationalError as e:
        if "interrupt" not in str(e):
            raise
        return {"items": [], "count": 0, "more": False, "slow": True}
    finally:
        db().set_progress_handler(None, 0)
    title, path = {d["id"]: d["title"] for d in Docs.get()}, {d["id"]: d["path"] for d in Docs.get()}
    items = []
    for r in sql(f"select * from rows where id in ({','.join(map(str, ids[:size]))}) order by id") if ids else []:
        x = {k: r[k] for k in ("id", "doc", "page", "name", "group", "npi", "specialty", "section", "address", "city", "state", "zip", "phone", "problems")}
        if (path[r["doc"]], r["page"]) in Test.secret:
            x["problems"] = ""
        items.append(x | {"title": title[r["doc"]], "key": f'{r["col"]}:{r["y"]}' if r["y"] else ""})
    return {"items": items, "count": count, "more": len(ids) > size}


# ---------------------------------------------------------------- saving an answer
def save(x) -> dict:
    d = next((d for d in Docs.get() if d["id"] == x["doc"]), None)
    if not d or not isinstance(x["page"], int) or x["verdict"] not in ("correct", "wrong", None):
        raise ValueError("not a valid answer")
    marks = [{"entry": str(m["entry"])[:40], "field": str(m["field"])[:60], "name": str(m.get("name", ""))[:300], "npi": str(m.get("npi", ""))[:20], "value": str(m.get("value", ""))[:1000]} for m in x["marks"]][:500]
    ask = reading(d["path"], x["page"], d["id"])[0]
    page = ask("select rows from pages where doc=? and page=?", d["id"], x["page"])
    run = d["run"] if ask is sql else old_sql("select run from docs where id=?", d["id"])[0]["run"]
    seen = x.get("seen")
    if not isinstance(seen, str):
        seen = mark_in(ask, d["id"], x["page"])
    row = {"path": d["path"], "page": x["page"], "verdict": x["verdict"], "note": str(x["note"])[:5000], "marks": marks, "missing": max(0, min(200, int(x["missing"]))),
           "layout": d["layout"], "rows": page[0]["rows"] if page else 0, "run": run, "seen": seen, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    was = answers.by.get((d["path"], x["page"]))
    if was and stale(was, d["id"]):                        # keep the answer to the earlier result at hand
        row["earlier"] = {k: was[k] for k in ("verdict", "note", "marks", "missing", "at")}
    elif was and "earlier" in was:
        row["earlier"] = was["earlier"]
    answers.add(row)
    return row


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json", code=200, keep=False):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=86400" if keep else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def ours(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def answer(self, do):
        if not self.ours():
            return self.send({"error": "only from this Mac"}, code=403)
        try:
            do()
        except BrokenPipeError:
            pass
        except (KeyError, ValueError, TypeError, StopIteration) as e:
            self.send({"error": str(e) or "not found"}, code=400)
        except Exception as e:  # noqa: BLE001
            print(self.path, repr(e), flush=True)
            self.send({"error": repr(e)}, code=500)

    def do_GET(self):
        self.answer(self.get)

    def do_POST(self):
        self.answer(self.post)

    def get(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/summary":
            return self.send(summary())
        if u.path == "/api/test":
            return self.send(Test.state())
        if u.path == "/api/causes":
            return self.send(Causes.counts())
        if u.path == "/api/docs":
            return self.send(documents())
        if u.path == "/api/list":
            return self.send(queue(q))
        if u.path == "/api/page":
            return self.send(page_view(int(q["doc"]), int(q["page"])))
        if u.path == "/api/picture":
            return self.send(picture(int(q["doc"]), int(q["page"])), "image/png", keep=True)
        if u.path == "/api/search":
            return self.send(search(q))
        f = (DIST / unquote(u.path).lstrip("/")).resolve()
        if u.path == "/" or not f.is_file() or not f.is_relative_to(DIST):
            f = DIST / "index.html"
        if u.path.startswith("/api/") or not f.exists():
            return self.send({"error": "not found"}, code=404)
        self.send(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), keep="/assets/" in u.path)

    def post(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "json only"}, code=403)
        x = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 2_000_000)))
        if self.path == "/api/review":
            return self.send(save(x))
        if self.path == "/api/cards":
            return self.send(cards([(int(a), int(b)) for a, b in x]))
        self.send({"error": "not found"}, code=404)


if __name__ == "__main__":
    if not index.FINAL.exists() or not index.DB.exists():
        sys.exit("The data is missing. Make it with: bin/py provider_review/build_final.py")
    answers = Answers()
    Test.load()
    pool = ProcessPoolExecutor(2, initializer=pdfwork.helper)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"http://127.0.0.1:{PORT}", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

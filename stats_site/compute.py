"""The numbers behind the stats site. Reads files only, writes nothing but data/stats.json. No model, no network.

Each function in SECTIONS makes one part of the page and runs as one Temporal activity (see flow.py)."""
import heapq, json, math, os, sqlite3, threading, time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("UNITED_ROOT", HERE.parent))
DB = ROOT / "rsi/data/corpus.db"
OUT = HERE / "data"
STATS, HISTORY = OUT / "stats.json", OUT / "history.jsonl"
ROUTES = {"provider_directory": "Provider directories", "native_tables": "Other tables", "prose_or_skip": "Text", "kff_ey_figures": "Figures", "raster_scans": "Scans"}
# Seconds a page takes in ONE worker. Provider: about 110 pages a second on this Mac with 5 documents at a time (README.md), so 5/110.
# The others are starting guesses taken over from the GEHA scheduler; change them on the page.
SECONDS = {"provider_directory": 0.045, "native_tables": 0.35, "prose_or_skip": 0.35, "kff_ey_figures": 4.5, "raster_scans": 4.5}
PLAN = {"workers": 5, "shard_size": 50, "seconds": SECONDS}


def open_db(path):
    """Read only. If another program holds a lock but has nothing waiting to be written, read the file as it is."""
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    try: c.execute("SELECT count(*) FROM sqlite_master").fetchone(); return c
    except sqlite3.OperationalError as e:
        c.close(); wal = Path(f"{path}-wal")
        if "locked" not in str(e) or (wal.exists() and wal.stat().st_size): raise
        return sqlite3.connect(f"file:{path}?immutable=1", uri=True)


def db():
    if not DB.is_file(): raise FileNotFoundError(f"{DB} is missing. Run the page scan (step1_united) first.")
    return open_db(DB)


def pct(a, b, digits=1): return round(100 * a / b, digits) if b else 0.0
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")


def overview():
    with db() as c:
        docs, raw, whole, scanned = c.execute("SELECT count(*), sum(page_count), sum(is_canonical_doc=0), max(scanned_at) FROM documents").fetchone()
        unique, words, pending = c.execute("SELECT count(*), sum(word_count), sum(route_category IS NULL) FROM canonical_pages").fetchone()
        blank = c.execute("SELECT count(*) FROM page_occurrences WHERE kind IN ('blank','boilerplate_blank')").fetchone()[0]
    return {"pdfs": docs, "raw_pages": raw, "unique_pages": unique, "copies": raw - unique - blank, "blank": blank, "same_pdfs": whole, "words": words, "not_sorted": pending or 0, "scanned_at": scanned}


def routes():
    with db() as c:
        rows = c.execute("SELECT route_category, count(*), count(DISTINCT doc_id), sum(occurrence_count), sum(word_count) FROM canonical_pages WHERE route_category IS NOT NULL GROUP BY 1").fetchall()
        pages = {(p, n): k for p, n, k in c.execute("SELECT rel_path, page_num, route_category FROM canonical_pages")}
        top = c.execute("SELECT rel_path, count(*) n FROM canonical_pages WHERE route_category='provider_directory' GROUP BY doc_id ORDER BY n DESC LIMIT 10").fetchall()
    total = sum(r[1] for r in rows); copies = sum(r[3] for r in rows); words = sum(r[4] or 0 for r in rows)
    order = list(ROUTES)
    parts = sorted(({"id": k, "name": ROUTES.get(k, k), "pages": n, "pct": pct(n, total, 2), "pdfs": d, "with_copies": occ, "with_copies_pct": pct(occ, copies), "words_pct": pct(w or 0, words)} for k, n, d, occ, w in rows),
                   key=lambda r: order.index(r["id"]) if r["id"] in order else 99)
    p = next((r for r in parts if r["id"] == "provider_directory"), None) or {"pages": 0, "pct": 0, "pdfs": 0, "words_pct": 0, "with_copies_pct": 0}
    # The route goes by the folder and name of the PDF (src/dedup/router.py), so it counts indexes and covers too. What is on a page comes from the reader.
    listed = index = outside = None
    read = [f for f in (ROOT / "providers/out/v3-all/providers.db", ROOT / "providers/out/extra-v3/providers.db") if f.is_file()]
    if len(read) == 2:
        listed = index = outside = 0
        for f in read:
            with open_db(f) as d:
                for path, n, kind, rows in d.execute("SELECT path, page, kind, rows FROM pages"):
                    route = pages.get((path, n))
                    if route is None: continue
                    listed += bool(rows); index += kind == "index" and not rows; outside += bool(rows) and route != "provider_directory"
    return {"total": total, "parts": parts, "provider": {**p, "listed": listed, "listed_pct": pct(listed, total) if listed is not None else None, "index": index, "index_pct": pct(index, total) if index is not None else None, "listed_outside": outside, "rest": total - p["pages"], "top": [{"path": a, "pages": b} for a, b in top]}}


def curve(items):
    """Pareto numbers of [(pages, path)], largest first."""
    items = sorted((x for x in items if x[0] > 0), reverse=True); n = len(items); total = sum(p for p, _ in items)
    if n < 3: return None
    cum, line, step = 0, [[0, 0]], max(1, n // 60)
    for i, (p, _) in enumerate(items, 1):
        cum += p
        if i % step == 0 or i == n or i in (1, 5, 10, 20): line.append([round(100 * i / n, 2), round(100 * cum / total, 2)])
    top = {}
    for share in (1, 5, 10, 20, 50):
        k = max(1, round(n * share / 100)); top[str(share)] = {"pdfs": k, "pct": pct(sum(p for p, _ in items[:k]), total), "min_pages": items[k - 1][0]}
    xs = [math.log10(i) for i in range(1, n + 1)]; ys = [math.log10(p) for p, _ in items]; mx, my = sum(xs) / n, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    left = sum((y - my - slope * (x - mx)) ** 2 for x, y in zip(xs, ys)); r2 = 1 - left / (sum((y - my) ** 2 for y in ys) or 1)
    tail = [p for p, _ in items if p >= 10]; logs = sum(math.log(p / 10) for p in tail)
    points = [[i, p, path] for i, (p, path) in enumerate(items, 1) if i <= 25 or i % max(1, n // 60) == 0 or i == n]
    return {"pdfs": n, "pages": total, "line": line, "top": top, "median": items[n // 2][0], "mean": round(total / n, 1), "max": items[0][0], "zipf_slope": round(slope, 2), "zipf_r2": round(r2, 2), "hill": round(len(tail) / logs, 2) if logs else None, "points": points}


def pareto():
    with db() as c:
        docs = c.execute("SELECT doc_id, page_count, rel_path FROM documents").fetchall()
        kinds = defaultdict(Counter)
        for d, k, n in c.execute("SELECT doc_id, route_category, count(*) FROM canonical_pages GROUP BY 1, 2"): kinds[d][k] += n
    # A provider PDF is one where directory pages are the largest kind of page. PDFs with only repeated pages have no kind.
    provider = {d for d, k in kinds.items() if k.most_common(1)[0][0] == "provider_directory"}
    buckets = [{"name": name, "pdfs": 0, "pages": 0, "provider_pages": 0, "lo": lo, "hi": hi} for name, lo, hi in (("1-2", 1, 2), ("3-5", 3, 5), ("6-15", 6, 15), ("16-40", 16, 40), ("41-100", 41, 100), ("101-500", 101, 500), ("501+", 501, 10 ** 9))]
    for d, p, _ in docs:
        for b in buckets:
            if b["lo"] <= p <= b["hi"]: b["pdfs"] += 1; b["pages"] += p; b["provider_pages"] += p * (d in provider)
    return {"all": curve([(p, r) for _, p, r in docs]), "rest": curve([(p, r) for d, p, r in docs if d not in provider]), "provider_pdfs": len(provider), "buckets": buckets}


def copies():
    with db() as c:
        groups = c.execute("SELECT count(*) FROM (SELECT dup_cluster_id FROM documents WHERE dup_cluster_id IS NOT NULL GROUP BY 1 HAVING count(*)>1)").fetchone()[0]
        kinds = c.execute("SELECT route_category, sum(occurrence_count-1), sum(occurrence_count>1) FROM canonical_pages GROUP BY 1").fetchall()
        top = c.execute("SELECT rel_path, page_num, occurrence_count, doc_count FROM canonical_pages ORDER BY occurrence_count DESC LIMIT 10").fetchall()
    return {"pdf_groups": groups, "by_kind": [{"id": k, "name": ROUTES.get(k, k or "Not sorted"), "copies": n or 0, "pages_with_copies": m or 0} for k, n, m in sorted(kinds, key=lambda r: -(r[1] or 0))], "top": [{"path": a, "page": b, "times": n, "pdfs": d} for a, b, n, d in top]}


def longest_first(jobs, workers):
    """Seconds until the last worker is done when the longest job always goes to the first free worker."""
    free = [0.0] * workers
    for s in sorted(jobs, reverse=True): heapq.heappush(free, heapq.heappop(free) + s)
    return max(free)


def schedule(plan=None):
    plan = plan or {}
    workers = min(64, max(1, int(plan.get("workers") or PLAN["workers"]))); size = min(500, max(5, int(plan.get("shard_size") or PLAN["shard_size"])))
    seconds = {k: min(600.0, max(0.001, float((plan.get("seconds") or {}).get(k) or v))) for k, v in SECONDS.items()}
    with db() as c: rows = c.execute("SELECT doc_id, route_category, count(*) FROM canonical_pages WHERE route_category IS NOT NULL GROUP BY 1, 2").fetchall()
    whole, parts, queues = defaultdict(float), [], {k: {"id": k, "name": ROUTES[k], "pages": 0, "pdfs": 0, "jobs": 0, "work_s": 0.0} for k in ROUTES}
    for d, k, n in rows:
        if k not in queues: continue
        s, q = seconds[k], queues[k]; cut = [size] * (n // size) + ([n % size] if n % size else [])
        whole[d] += n * s; parts += [p * s for p in cut]; q["pages"] += n; q["pdfs"] += 1; q["jobs"] += len(cut); q["work_s"] += n * s
    for q in queues.values(): q["work_s"] = round(q["work_s"])
    a, b = longest_first(whole.values(), workers), longest_first(parts, workers)
    return {"plan": {"workers": workers, "shard_size": size, "seconds": seconds}, "queues": list(queues.values()), "whole_pdfs_s": round(a), "in_parts_s": round(b), "work_s": round(sum(parts)), "faster": round(a / b, 2) if b else None}


def datasets():
    """How much there is on each level: bronze (as read), silver (passed the checks), gold (a person said so). Missing files count as unknown."""
    def read(path, lines=False):
        f = ROOT / path
        if not f.is_file(): return None
        text = f.read_text(encoding="utf-8"); return [json.loads(x) for x in text.splitlines() if x.strip()] if lines else json.loads(text)
    out = {}
    counts = (read("provider_records/report.json") or {}).get("counts") or {}
    out["provider"] = {"entries_read": counts.get("listings read"), "entries_used": counts.get("listings used"), "providers": counts.get("providers"), "with_npi": counts.get("providers with an NPI"), "offices": counts.get("offices")}
    last = {(r["path"], r["page"]): r for r in read("provider_review/reviews/reviews.jsonl", True) or []}
    said = Counter(r.get("verdict") for r in last.values() if r.get("verdict")); first = read("providers/score/first60.json")
    first = first.get("pages") if isinstance(first, dict) else first
    out["provider_review"] = {"pages": sum(said.values()), "correct": said.get("correct", 0), "other": sum(said.values()) - said.get("correct", 0), "test_pages": len(first) if isinstance(first, list) else None}
    opus = Counter(v.get("verdict") for v in (read("opus_review/verdicts.json") or {}).values() if v.get("verdict"))
    out["opus_review"] = {"pages": sum(opus.values()), "correct": opus.get("correct", 0)}
    labels = Counter(v.get("label") for v in (read("rsi/eval/labels.json") or {}).values() if v.get("label")); sample = read("rsi/eval/sample_manifest.json")
    out["table_labels"] = {"pages": sum(labels.values()), **{k: labels.get(k, 0) for k in ("table", "no_table", "unsure")}, "of": len(sample["pages"]) if sample else None}
    sides = (read("dataflywheel/split.json") or {}).get("sides") or {}
    out["flywheel"] = {k: {"families": v.get("families"), "pages": v.get("pages")} for k, v in sides.items() if k in ("train", "dev", "test")}
    return out


def content():
    """Pages with and without tables and figures. Provider directories are counted, the other pages are labelled by page_kinds.py in random order."""
    with db() as c:
        total = c.execute("SELECT count(*) FROM canonical_pages WHERE route_category IS NOT NULL").fetchone()[0]
        directory = c.execute("SELECT count(*) FROM canonical_pages WHERE route_category='provider_directory'").fetchone()[0]
        docling = {(p, n): t or 0 for p, n, t in c.execute("SELECT rel_path, page_num, docling_table_count FROM canonical_pages WHERE has_precomputed_docling=1")}
    f, rest = OUT / "page_kinds.jsonl", total - directory; k, same, both = Counter(), 0, 0
    if f.is_file():
        for (path, n), label in {(r[0], r[1]): r[2] for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())}.items():
            k[label] += 1
            if (path, n) in docling and label not in ("not on disk", "error"): both += 1; same += (label in ("table", "both")) == (docling[path, n] > 0)
    seen = sum(v for x, v in k.items() if x not in ("not on disk", "error"))

    def row(name, about, labels):
        n = sum(k[x] for x in labels); s = n / seen if seen else 0; half = 1.96 * math.sqrt(s * (1 - s) / seen) * math.sqrt(max(0, 1 - seen / rest)) if seen else 0
        return {"name": name, "about": about, "checked": n, "pct": round(100 * s, 1), "margin": round(100 * half, 1), "pages": round(s * rest), "of_all_pct": pct(s * rest, total)}
    rows = [row("With a table", "Rows and columns of words, with or without drawn lines", ("table", "both")), row("With a figure", "Charts, diagrams and panels of large numbers", ("figure", "both")),
            row("Photo or drawing", "A large picture. No table or chart that code can see", ("picture",)), row("Text only", "Paragraphs, lists and forms", ("text",))]
    none = row("No table", "", ("figure", "picture", "text"))
    return {"total": total, "directory": directory, "directory_pct": pct(directory, total), "rest": rest, "checked": seen, "not_on_disk": k["not on disk"], "left": rest - sum(k.values()), "rows": rows, "no_table": none, "with_both": k["both"], "docling_same": pct(same, both), "docling_pages": both}


def types():
    f = OUT / "table_types.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def policies():
    f = OUT / "policy_docs.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


SECTIONS = {"overview": overview, "routes": routes, "pareto": pareto, "copies": copies, "content": content, "types": types, "policies": policies, "schedule": schedule, "datasets": datasets}
NAMES = {"overview": "Count PDFs and pages", "routes": "Share of provider directories", "pareto": "Pareto curves", "copies": "Repeated pages", "content": "Tables and figures", "types": "Types of tables", "policies": "Policy documents", "schedule": "Time to read everything", "datasets": "Bronze, silver and gold"}


def load(): return json.loads(STATS.read_text(encoding="utf-8")) if STATS.is_file() else {}


LOCK = threading.Lock()


def save(parts, run):
    with LOCK: return _save(parts, run)


def _save(parts, run):
    """Put the new parts into stats.json. The other parts stay as they were."""
    OUT.mkdir(exist_ok=True); stats = {k: v for k, v in load().items() if k in SECTIONS}; at = now()
    for name, value in parts.items(): stats[name] = {**value, "made_at": at, "run": run}
    tmp = STATS.with_suffix(f".{os.getpid()}.tmp"); tmp.write_text(json.dumps(stats), encoding="utf-8"); tmp.replace(STATS)
    line = {"at": at, "run": run, "parts": list(parts)}
    if "routes" in parts: line["provider_pct"] = parts["routes"]["provider"]["pct"]
    with HISTORY.open("a", encoding="utf-8") as f: f.write(json.dumps(line) + "\n")
    return line


if __name__ == "__main__":   # without Temporal:  bin/py stats_site/compute.py
    t = time.time(); print(save({k: f() for k, f in SECTIONS.items()}, "command line"), f"{time.time() - t:.1f} s")

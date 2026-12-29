"""Says for every page outside the provider directories: table, figure, both, picture or text. Code only (../tables_vs_figures/rules.py), no model.

    /Users/dc/united/bin/py stats_site/page_kinds.py        goes on where it stopped. The Temporal workflow runs the same function.
Writes data/page_kinds.jsonl, one line for a page: [path, page, label, how each table was found, words]"""
import json, os, sys, time
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path
from compute import db

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("UNITED_ROOT", HERE.parent))
OUT = Path(os.environ.get("KINDS_OUT", HERE / "data/page_kinds.jsonl"))


def scan(job):
    sys.path.insert(0, str(ROOT / "tables_vs_figures"))
    import pymupdf
    from rules import look
    pymupdf.TOOLS.mupdf_display_errors(False); path, pages = job; out = []
    try: pdf = pymupdf.open(ROOT / path)
    except Exception as e: return [[path, p, "not on disk" if not (ROOT / path).exists() else "error", [], 0] for p in pages]
    with pdf:
        for p in pages:
            try: r = look(pdf[p - 1]); out.append([path, p, r["label"], [x["why"][:60] for x in r["regions"] if x["kind"] == "table"][:4], r["words"]])
            except Exception as e: out.append([path, p, "error", [repr(e)[:60]], 0])
    return out


def done():
    if not OUT.is_file(): return set()
    return {(r[0], r[1]) for r in map(json.loads, OUT.read_text(encoding="utf-8").splitlines()) if r[2] != "not on disk" or not (ROOT / r[0]).exists()}


def label_all(workers=None, beat=lambda n, of: None, stop=lambda: False, block=1000):
    """Goes through the pages in a random but fixed order (by the hash of their words), a block at a time. So the pages done so far are always a random sample."""
    OUT.parent.mkdir(exist_ok=True); have = done()
    with db() as c:
        todo = [r for r in c.execute("SELECT rel_path, page_num FROM canonical_pages WHERE route_category IS NOT NULL AND route_category <> 'provider_directory' ORDER BY dedup_key") if r not in have]
    n = 0
    if not todo: return {"pages": 0}
    with get_context("spawn").Pool(workers or max(1, (os.cpu_count() or 4) - 2), maxtasksperchild=400) as pool:
        for i in range(0, len(todo), block):
            docs, rows = defaultdict(list), []
            for path, p in todo[i:i + block]: docs[path].append(p)
            for r in pool.imap_unordered(scan, list(docs.items())): rows += r; beat(n + len(rows), len(todo))
            with OUT.open("a", encoding="utf-8") as f: f.writelines(json.dumps(r) + "\n" for r in rows)   # only whole blocks, or slow pages would be missing more often
            n += len(rows)
            if stop(): break
    return {"pages": n}


if __name__ == "__main__":
    t = [time.time()]
    def say(n, of):
        if time.time() - t[0] > 3: t[0] = time.time(); print(f"{n} of {of}", flush=True)
    print(label_all(int(sys.argv[1]) if len(sys.argv) > 1 else None, say, block=int(sys.argv[2]) if len(sys.argv) > 2 else 1000))

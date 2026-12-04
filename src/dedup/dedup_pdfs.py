"""Find duplicate PDFs within each group using two signals (PyMuPDF only, no LLM, deterministic).

    python src/dedup/dedup_pdfs.py --groups 21,30            # writes dedup/group-NN-*.json for each group
    python src/dedup/dedup_pdfs.py --groups 21 --limit 10    # first 10 PDFs of the group (testing)
    python src/dedup/dedup_pdfs.py --paths-file list.txt --name test   # any list of PDFs (paths relative to the project root)

Per PDF it computes
  tables   : every table PyMuPDF finds (only pages with >= 8 vector drawings are tried, as in similar_harness_scan.py), each reduced to
             a hash of its normalised cell text; table_hash = hash of the sorted list. Two PDFs with the same table_hash have exactly
             the same tables. A PDF with no table has no table_hash and is never matched by this signal.
  shingles : the text is lower-cased and cut into words; every run of K=5 consecutive words is a shingle, hashed; shingle_hash = hash of
             the sorted set of distinct shingle hashes. Same shingle_hash = same shingle set (same text up to repeated runs and
             formatting). A PDF without text (scanned) has no shingle_hash.
PDFs that share a table_hash or a shingle_hash are duplicates of each other. Duplicate groups are the connected components of those
matches inside the group; each member lists which signals matched it, and the canonical copy is the smallest path.
Limits: exact matches only (a changed date or one extra paragraph breaks the shingle hash; near-duplicates need MinHash, not done here);
a table shared by two otherwise different PDFs counts only if their whole table sets are identical.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "dedup"
K = 5                 # words per shingle
MIN_DRAWINGS = 8      # find_tables only on pages with at least this many vector drawings
PAGE_HOOK = None      # optional callable run after every page (temporal/dedup_activities.py uses it for heartbeats)


def h(b: bytes) -> str:
    return hashlib.blake2b(b, digest_size=8).hexdigest()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def norm_cell(c) -> str:
    return " ".join(words(c or ""))


def shingles(ws: list[str]) -> set[str]:
    return {h(" ".join(ws[i:i + K]).encode()) for i in range(max(len(ws) - K + 1, 1))} if ws else set()


def fingerprint(rel: str) -> dict:
    rec = {"path": rel}
    try:
        with pymupdf.open(ROOT / rel) as doc:
            ws, tabs = [], []
            for page in doc:
                ws += words(page.get_text("text"))
                try:
                    if len(page.get_cdrawings()) >= MIN_DRAWINGS:
                        for t in page.find_tables().tables:
                            cells = [[norm_cell(c) for c in row] for row in t.extract()]
                            if len(cells) >= 2 and max(map(len, cells)) >= 2 and any(c for row in cells for c in row):
                                tabs.append(h(json.dumps(cells).encode()))
                except Exception:  # noqa: BLE001 - a page that PyMuPDF cannot analyse has no tables
                    pass
                if PAGE_HOOK:
                    PAGE_HOOK()
            sh = shingles(ws)
            rec.update(pages=len(doc), words=len(ws), shingles=len(sh), tables=len(tabs),
                       shingle_hash=h("".join(sorted(sh)).encode()) if sh else None,
                       table_hash=h("".join(sorted(tabs)).encode()) if tabs else None)
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {str(e)[:100]}"
    return rec


def cluster(recs: list[dict]) -> dict:
    """Duplicate groups among the records (connected components over equal table_hash / equal shingle_hash)."""
    recs = [r for r in recs if "error" not in r]
    parent = {r["path"]: r["path"] for r in recs}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    signals: dict[str, set] = defaultdict(set)
    for field, name in (("table_hash", "tables"), ("shingle_hash", "shingles")):
        by = defaultdict(list)
        for r in recs:
            if r.get(field):
                by[r[field]].append(r["path"])
        for members in by.values():
            if len(members) > 1:
                for m in members:
                    parent[find(m)] = find(members[0])
                    signals[m].add(name)
    comps = defaultdict(list)
    for r in recs:
        if r["path"] in signals:
            comps[find(r["path"])].append(r["path"])
    dups = []
    for members in comps.values():
        members.sort()
        sig = sorted(set().union(*(signals[m] for m in members)))
        dups.append({"canonical": members[0], "signals": sig, "size": len(members),
                     "members": [{"path": m, "signals": sorted(signals[m])} for m in members]})
    dups.sort(key=lambda d: (-d["size"], d["canonical"]))
    n_dup = sum(d["size"] - 1 for d in dups)     # PDFs that could be dropped, keeping one per group
    return {"pdfs": len(recs), "errors": 0, "duplicate_groups": len(dups), "duplicates_removable": n_dup,
            "by_signal": {s: sum(1 for d in dups if s in d["signals"]) for s in ("tables", "shingles")},
            "groups": dups}


def group_paths(group: str, limit: int | None = None) -> tuple[str, list[str]]:
    d = next(iter(sorted(ROOT.glob(f"group-{group}-*"))), None)
    if d is None:
        raise SystemExit(f"no folder group-{group}-*")
    return d.name, [l for l in (d / "files.txt").read_text().splitlines() if l.strip()][:limit]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--groups", help="comma-separated two-digit group numbers")
    ap.add_argument("--paths-file", type=Path)
    ap.add_argument("--name", default="paths", help="output name with --paths-file")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    jobs = []
    if a.paths_file:
        jobs.append((a.name, [l for l in a.paths_file.read_text().splitlines() if l.strip()][: a.limit]))
    for g in (a.groups or "").split(","):
        if g.strip():
            jobs.append(group_paths(g.strip(), a.limit))
    a.out.mkdir(parents=True, exist_ok=True)
    for name, paths in jobs:
        recs = [fingerprint(p) for p in paths]
        res = cluster(recs)
        res["errors"] = sum("error" in r for r in recs)
        res["records"] = recs
        (a.out / f"{name}.json").write_text(json.dumps(res, indent=1))
        print(f"{name}: {res['pdfs']} PDFs, {res['duplicate_groups']} duplicate groups "
              f"({res['by_signal']['tables']} by tables, {res['by_signal']['shingles']} by shingles), "
              f"{res['duplicates_removable']} removable, {res['errors']} errors -> {a.out / (name + '.json')}")


if __name__ == "__main__":
    main()

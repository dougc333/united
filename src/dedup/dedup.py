#!/usr/bin/env python3
"""Duplicate PDF detection, duplicate-group CSV export, and gold seed-set selection.

Subcommands:
    bin/py src/dedup/dedup.py run --groups 21,30 [--limit 10]
    bin/py src/dedup/dedup.py list-csv [out.csv]
    bin/py src/dedup/dedup.py seed-set
"""
from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import random
import re
from collections import defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "dedup"
EXT = ROOT / "table-extraction" / "pymupdf"
K = 5
MIN_DRAWINGS = 8
PAGE_HOOK = None


# ---------------------------------------------------------------- fingerprinting & clustering
def _hash(b: bytes) -> str:
    return hashlib.blake2b(b, digest_size=8).hexdigest()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def norm_cell(c) -> str:
    return " ".join(words(c or ""))


def shingles(ws: list[str]) -> set[str]:
    return {_hash(" ".join(ws[i:i + K]).encode()) for i in range(max(len(ws) - K + 1, 1))} if ws else set()


def fingerprint(rel: str) -> dict:
    rec: dict = {"path": rel}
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
                                tabs.append(_hash(json.dumps(cells).encode()))
                except Exception:  # noqa: BLE001
                    pass
                if PAGE_HOOK:
                    PAGE_HOOK()
            sh = shingles(ws)
            rec.update(
                pages=len(doc), words=len(ws), shingles=len(sh), tables=len(tabs),
                shingle_hash=_hash("".join(sorted(sh)).encode()) if sh else None,
                table_hash=_hash("".join(sorted(tabs)).encode()) if tabs else None,
            )
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {str(e)[:100]}"
    return rec


def cluster(recs: list[dict]) -> dict:
    recs = [r for r in recs if "error" not in r]
    parent = {r["path"]: r["path"] for r in recs}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    signals: dict[str, set[str]] = defaultdict(set)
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
    return {
        "pdfs": len(recs), "errors": 0, "duplicate_groups": len(dups),
        "duplicates_removable": sum(d["size"] - 1 for d in dups),
        "by_signal": {s: sum(1 for d in dups if s in d["signals"]) for s in ("tables", "shingles")},
        "groups": dups,
    }


def group_paths(group: str, limit: int | None = None) -> tuple[str, list[str]]:
    d = next(iter(sorted(ROOT.glob(f"group-{group}-*"))), None)
    if d is None:
        raise SystemExit(f"no folder group-{group}-*")
    return d.name, [l for l in (d / "files.txt").read_text().splitlines() if l.strip()][:limit]


# ---------------------------------------------------------------- subcommands
def cmd_run(args: argparse.Namespace) -> None:
    jobs = []
    if args.paths_file:
        jobs.append((args.name, [l for l in args.paths_file.read_text().splitlines() if l.strip()][:args.limit]))
    for g in (args.groups or "").split(","):
        if g.strip():
            jobs.append(group_paths(g.strip(), args.limit))
    args.out.mkdir(parents=True, exist_ok=True)
    for name, paths in jobs:
        recs = [fingerprint(p) for p in paths]
        res = cluster(recs)
        res["errors"] = sum("error" in r for r in recs)
        res["records"] = recs
        (args.out / f"{name}.json").write_text(json.dumps(res, indent=1))
        print(f"{name}: {res['pdfs']} PDFs, {res['duplicate_groups']} dup groups, {res['duplicates_removable']} removable -> {args.out / (name + '.json')}")


def cmd_list_csv(out_path: Path) -> None:
    rows, groups = 0, 0
    files = sorted(glob.glob(str(OUT / "group-*.json")))
    with out_path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "dup_id", "signals", "size", "canonical", "is_canonical", "path", "member_signals"])
        for f in files:
            d = json.loads(Path(f).read_text())
            for i, g in enumerate(d["groups"], 1):
                groups += 1
                for m in g["members"]:
                    w.writerow([Path(f).stem, i, "+".join(g["signals"]), g["size"], g["canonical"],
                                m["path"] == g["canonical"], m["path"], "+".join(m["signals"])])
                    rows += 1
    print(f"{len(files)} groups, {groups} duplicate groups, {rows} PDFs -> {out_path}")


def cmd_seed_set() -> None:
    boxes = json.loads((OUT / "split-boxes.json").read_text())
    items: list[dict] = []
    seen: set[str] = set()

    def page_size(pdf: str, page: int) -> tuple[float, float]:
        with pymupdf.open(ROOT / pdf) as d:
            r = d[page - 1].rect
            return round(r.width, 2), round(r.height, 2)

    def to_points(b: dict, w_pt: float) -> dict:
        k = w_pt / b["page_w"]
        out = {"bbox": [round(v * k, 2) for v in b["bbox"]]}
        if b.get("table_bottom") is not None:
            out["table_bottom"] = round(b["table_bottom"] * k, 2)
        if b.get("footnote"):
            out["footnote"] = b["footnote"]
        return out

    per_case: dict[str, list[str]] = {}
    for c in sorted(boxes, key=int):
        rnd = random.Random(int(c))
        whole = sorted(p for p, v in boxes[c].items() if v["pieces"] == 1)
        split = sorted(p for p, v in boxes[c].items() if v["pieces"] > 1)
        rnd.shuffle(whole); rnd.shuffle(split)
        per_case[c] = [x for pair in zip(split, whole) for x in pair] + split[len(whole):] + whole[len(split):]

    i = 0
    while len(items) < 40 and i < 6:
        for c, order in per_case.items():
            if i < len(order) and len(items) < 40:
                pdf = order[i]
                bx = boxes[c][pdf]["boxes"]
                page = bx[0]["page"]
                w, h = page_size(pdf, page)
                items.append({
                    "id": f"{pdf}|{page}", "pdf": pdf, "page": page, "kind": "table", "case": int(c),
                    "page_w": w, "page_h": h, "engine_boxes": [to_points(b, w) for b in bx if b["page"] == page],
                })
                seen.add(pdf)
        i += 1

    layouts = [json.loads((d / "layout.json").read_text()) for d in EXT.glob("*/*") if (d / "layout.json").exists()]
    extracted = {l["source"] for l in layouts}
    tabled = {(l["source"], t["page"]) for l in layouts for t in l["tables"].values()}
    cand = []
    for r in json.loads((ROOT / "similar_harness_features.json").read_text()):
        rel = str(Path(r["path"]).relative_to(ROOT))
        f = r.get("feat") or []
        if rel in extracted and rel not in seen and len(f) == r.get("pages"):
            for n, p in enumerate(f, 1):
                if (rel, n) not in tabled and p["has_text"] and p["words"] >= 80 and (p["drawings"] >= 8 or p["table_like"] > 0.25):
                    cand.append((rel, n))
    random.Random(7).shuffle(cand)
    used: set[str] = set()
    for rel, n in cand:
        if len(used) >= 10:
            break
        if rel not in used:
            used.add(rel)
            w, h = page_size(rel, n)
            items.append({"id": f"{rel}|{n}", "pdf": rel, "page": n, "kind": "no_table", "case": None, "page_w": w, "page_h": h, "engine_boxes": []})

    (OUT / "seed-set.json").write_text(json.dumps(items))
    print(f"{len(items)} items ({sum(x['kind'] == 'table' for x in items)} table, {sum(x['kind'] == 'no_table' for x in items)} no_table)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("run")
    pr.add_argument("--groups")
    pr.add_argument("--paths-file", type=Path)
    pr.add_argument("--name", default="paths")
    pr.add_argument("--limit", type=int)
    pr.add_argument("--out", type=Path, default=OUT)
    pl = sub.add_parser("list-csv")
    pl.add_argument("out", nargs="?", type=Path, default=ROOT / "duplicate-groups.csv")
    sub.add_parser("seed-set")
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_run(a)
    elif a.cmd == "list-csv":
        cmd_list_csv(a.out)
    else:
        cmd_seed_set()


if __name__ == "__main__":
    main()

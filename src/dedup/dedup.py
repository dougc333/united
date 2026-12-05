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
    import pymupdf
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


SEED_QUOTAS = {
    "two-column text": 20,
    "single-column text": 20,
    "table-heavy": 15,
    "graphic-heavy": 15,
    "scanned / image-only": 10,
    "fillable form": 10,
}


def _norm_rel(p: str) -> str:
    i = p.find("pdfs/")
    return p[i:] if i >= 0 else "pdfs/" + p.lstrip("/")


def cmd_seed_set(reset_gold: bool = False) -> None:
    """Build a stratified 90-page seed set across all 6 base templates (70% dev / 30% holdout per template)."""
    lays = {_norm_rel(r["path"]): r["layout"] for r in json.loads((ROOT / "pdf-layouts.json").read_text())}
    p2g: dict[str, str] = {}
    for gdir in sorted(ROOT.glob("group-*")):
        fl = gdir / "files.txt"
        if fl.exists():
            for line in fl.read_text().splitlines():
                p = line.strip()
                if p:
                    p2g[_norm_rel(p)] = gdir.name

    # Index any existing PyMuPDF extracted boxes by (pdf, page)
    ext_boxes: dict[tuple[str, int], list[dict]] = defaultdict(list)
    ext_pages: dict[str, list[int]] = defaultdict(list)
    if EXT.exists():
        for lp in EXT.glob("*/*/layout.json"):
            data = json.loads(lp.read_text())
            src = _norm_rel(data["source"])
            for t in data.get("tables", {}).values():
                pg = int(t["page"])
                rec: dict = {"bbox": [round(float(v), 2) for v in t["bbox"]]}
                if t.get("table_bottom") is not None:
                    rec["table_bottom"] = round(float(t["table_bottom"]), 2)
                if t.get("footnote"):
                    rec["footnote"] = t["footnote"]
                ext_boxes[(src, pg)].append(rec)
                if pg not in ext_pages[src]:
                    ext_pages[src].append(pg)

    # Group candidate PDFs by (layout, group) so every base template samples evenly across its doc-type groups
    by_lay_group: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in json.loads((ROOT / "similar_harness_features.json").read_text()):
        rel = _norm_rel(r["path"])
        if not (ROOT / rel).is_file() or r.get("encrypted") or not r.get("pages"):
            continue
        lay = lays.get(rel)
        grp = p2g.get(rel)
        if not lay or lay not in SEED_QUOTAS or not grp:
            continue
        by_lay_group[lay][grp].append({"pdf": rel, "group": grp, "layout": lay, **r})

    def pick_page(rec: dict) -> tuple[int, str, list[dict]]:
        pdf = rec["pdf"]
        if ext_pages.get(pdf):
            pg = sorted(ext_pages[pdf])[0]
            return pg, "table", ext_boxes[(pdf, pg)]
        feats = rec.get("feat") or []
        sampled = rec.get("sampled") or list(range(1, len(feats) + 1))
        if feats and len(feats) == len(sampled):
            best_i = max(range(len(feats)), key=lambda i: (feats[i].get("table_like", 0), feats[i].get("drawings", 0), feats[i].get("words", 0)))
            pg = int(sampled[best_i])
            f = feats[best_i]
            kind = "table" if (f.get("table_like", 0) >= 0.25 or f.get("drawings", 0) >= 8) else "no_table"
            return max(1, min(pg, int(rec["pages"]))), kind, []
        pg = min(2, int(rec["pages"]))
        return pg, "no_table", []

    items: list[dict] = []
    rnd = random.Random(42)
    for lay, quota in SEED_QUOTAS.items():
        groups = sorted(by_lay_group[lay].keys())
        for g in groups:
            rnd.shuffle(by_lay_group[lay][g])
            by_lay_group[lay][g].sort(key=lambda r: (0 if ext_pages.get(r["pdf"]) else 1))
        picked: list[dict] = []
        idx_map = {g: 0 for g in groups}
        while len(picked) < quota and groups:
            progressed = False
            for g in groups:
                if len(picked) >= quota:
                    break
                arr = by_lay_group[lay][g]
                if idx_map[g] < len(arr):
                    picked.append(arr[idx_map[g]])
                    idx_map[g] += 1
                    progressed = True
            if not progressed:
                break

        n_holdout = max(1, round(len(picked) * 0.30))
        for j, rec in enumerate(picked):
            pg, kind, eboxes = pick_page(rec)
            ps = rec.get("page_size") or [612.0, 792.0]
            w, h = round(float(ps[0]), 2), round(float(ps[1]), 2)
            split = "holdout" if j < n_holdout else "dev"
            items.append({
                "id": f"{rec['pdf']}|{pg}",
                "pdf": rec["pdf"],
                "page": pg,
                "kind": kind,
                "case": None,
                "layout": lay,
                "group": rec["group"],
                "split": split,
                "page_w": w,
                "page_h": h,
                "engine_boxes": eboxes,
            })

    OUT.mkdir(exist_ok=True)
    (OUT / "seed-set.json").write_text(json.dumps(items, indent=1))
    if reset_gold:
        (OUT / "gold-boxes.json").write_text("{}")
    by_l = defaultdict(int)
    by_s = defaultdict(int)
    for x in items:
        by_l[x["layout"]] += 1
        by_s[x["split"]] += 1
    print(f"{len(items)} stratified seed items (dev={by_s['dev']}, holdout={by_s['holdout']}): {dict(by_l)}")


TABLE_APPEND_QUOTAS = {
    "two-column text": 12,
    "single-column text": 8,
    "table-heavy": 10,
    "graphic-heavy": 6,
    "fillable form": 5,
    "scanned / image-only": 4,
}


def cmd_append_table_seeds() -> None:
    """Append ~45 table-targeted pages across all 6 templates to dedup/seed-set.json without touching gold-boxes.json."""
    seed_path = OUT / "seed-set.json"
    existing = json.loads(seed_path.read_text()) if seed_path.exists() else []
    seen_pdfs = {x["pdf"] for x in existing}

    lays = {_norm_rel(r["path"]): r["layout"] for r in json.loads((ROOT / "pdf-layouts.json").read_text())}
    p2g: dict[str, str] = {}
    for gdir in sorted(ROOT.glob("group-*")):
        fl = gdir / "files.txt"
        if fl.exists():
            for line in fl.read_text().splitlines():
                p = line.strip()
                if p:
                    p2g[_norm_rel(p)] = gdir.name

    scan_pages: dict[str, list[int]] = {}
    scan_path = ROOT / "pymupdf-table-scan" / "pdfs-with-tables.json"
    if scan_path.exists():
        for r in json.loads(scan_path.read_text()):
            src = _norm_rel(r["source"])
            if r.get("table_pages"):
                scan_pages[src] = [int(p) for p in r["table_pages"]]

    ext_boxes: dict[tuple[str, int], list[dict]] = defaultdict(list)
    if EXT.exists():
        for lp in EXT.glob("*/*/layout.json"):
            data = json.loads(lp.read_text())
            src = _norm_rel(data["source"])
            for t in data.get("tables", {}).values():
                pg = int(t["page"])
                rec: dict = {"bbox": [round(float(v), 2) for v in t["bbox"]]}
                if t.get("table_bottom") is not None:
                    rec["table_bottom"] = round(float(t["table_bottom"]), 2)
                if t.get("footnote"):
                    rec["footnote"] = t["footnote"]
                ext_boxes[(src, pg)].append(rec)

    by_lay_group: dict[str, dict[str, list[tuple[float, dict, int]]]] = defaultdict(lambda: defaultdict(list))
    for r in json.loads((ROOT / "similar_harness_features.json").read_text()):
        rel = _norm_rel(r["path"])
        if rel in seen_pdfs or not (ROOT / rel).is_file() or r.get("encrypted") or not r.get("pages"):
            continue
        lay = lays.get(rel)
        grp = p2g.get(rel)
        if not lay or lay not in TABLE_APPEND_QUOTAS or not grp:
            continue

        if rel in scan_pages:
            tpages = scan_pages[rel]
            pg = tpages[min(len(tpages) // 2, len(tpages) - 1)]
            score = 100.0 + min(len(tpages), 20) + (10.0 if ext_boxes.get((rel, pg)) else 0.0)
            by_lay_group[lay][grp].append((score, {"pdf": rel, "group": grp, "layout": lay, **r}, pg))
            continue

        feats = r.get("feat") or []
        sampled = r.get("sampled") or list(range(1, len(feats) + 1))
        if feats and len(feats) == len(sampled):
            best_i = max(
                range(len(feats)),
                key=lambda i: (
                    feats[i].get("table_like", 0.0) * 10.0
                    + min(feats[i].get("drawings", 0), 80) * 0.08
                    + (0.5 if int(sampled[i]) >= 2 else 0.0)
                    + (0.5 if feats[i].get("words", 0) >= 60 else 0.0)
                ),
            )
            f = feats[best_i]
            pg = max(1, min(int(sampled[best_i]), int(r["pages"])))
            score = f.get("table_like", 0.0) * 10.0 + min(f.get("drawings", 0), 80) * 0.08 + (1.0 if f.get("words", 0) >= 60 else 0.0)
            if lay == "scanned / image-only":
                score = (2.0 if int(r["pages"]) >= 3 else 0.0) + (1.0 if pg >= 2 else 0.0) + min(int(r["pages"]), 20) * 0.1
            by_lay_group[lay][grp].append((score, {"pdf": rel, "group": grp, "layout": lay, **r}, pg))

    added: list[dict] = []
    for lay, quota in TABLE_APPEND_QUOTAS.items():
        groups = sorted(by_lay_group[lay].keys())
        for g in groups:
            by_lay_group[lay][g].sort(key=lambda t: (-t[0], t[1]["pdf"]))
        picked: list[tuple[dict, int]] = []
        idx_map = {g: 0 for g in groups}
        while len(picked) < quota and groups:
            progressed = False
            for g in groups:
                if len(picked) >= quota:
                    break
                arr = by_lay_group[lay][g]
                if idx_map[g] < len(arr):
                    _, rec, pg = arr[idx_map[g]]
                    picked.append((rec, pg))
                    idx_map[g] += 1
                    progressed = True
            if not progressed:
                break

        n_holdout = max(1, round(len(picked) * 0.30))
        for j, (rec, pg) in enumerate(picked):
            ps = rec.get("page_size") or [612.0, 792.0]
            w, h = round(float(ps[0]), 2), round(float(ps[1]), 2)
            split = "holdout" if j < n_holdout else "dev"
            eboxes = ext_boxes.get((rec["pdf"], pg), [])
            added.append({
                "id": f"{rec['pdf']}|{pg}",
                "pdf": rec["pdf"],
                "page": pg,
                "kind": "table",
                "case": None,
                "layout": lay,
                "group": rec["group"],
                "split": split,
                "page_w": w,
                "page_h": h,
                "engine_boxes": eboxes,
            })

    combined = existing + added
    seed_path.write_text(json.dumps(combined, indent=1))
    by_l = defaultdict(int)
    by_s = defaultdict(int)
    with_boxes = sum(1 for x in added if x["engine_boxes"])
    for x in added:
        by_l[x["layout"]] += 1
        by_s[x["split"]] += 1
    print(f"Appended {len(added)} table-targeted items (dev={by_s['dev']}, holdout={by_s['holdout']}, with_engine_boxes={with_boxes}) -> total {len(combined)}: {dict(by_l)}")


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
    ps = sub.add_parser("seed-set")
    ps.add_argument("--reset-gold", action="store_true", help="Clear dedup/gold-boxes.json when rebuilding seed-set.json")
    ps.add_argument("--append-tables", action="store_true", help="Append ~45 table-targeted pages across all 6 templates")
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_run(a)
    elif a.cmd == "list-csv":
        cmd_list_csv(a.out)
    elif a.append_tables:
        cmd_append_table_seeds()
    else:
        cmd_seed_set(reset_gold=a.reset_gold)


if __name__ == "__main__":
    main()

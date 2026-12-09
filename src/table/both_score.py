"""Score PyMuPDF against Docling on a sample of PDFs and gate the result for human review.

  pick_sample()  random non-duplicate PDFs from the given groups (exact duplicates and near-duplicate copies are never picked,
                 nor are PDFs already scored), small enough to run Docling on every page
  score_pdf()    compare the two engines' table boxes for one PDF + record processing time per page (Docling model load excluded)
  write_scores() merge into table-extraction/both-engine-scores.json; every new row starts as gate = "pending_review"
  set_gate()     approve / reject / reset a row (used by the Table Review UI)

Run through temporal/table_workflow.py (BothScoreWorkflow); the functions are plain Python so they can also be run by hand.
"""
from __future__ import annotations

import csv
import json
import os
import random
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "table-extraction"
SCORES = OUT / "both-engine-scores.json"
GATES = ("pending_review", "approved", "rejected")
IOU_MATCH = 0.5
_lock = threading.Lock()


def safe(name: str) -> str:
    import re
    return re.sub(r"[^\w.\-]+", "_", name)[:120]


def row_key(group: str, document_id: str) -> str:
    return f"{group}/{safe(document_id)}"


# ---------------------------------------------------------------- duplicates
def duplicate_sources() -> set[str]:
    """Sources that are a copy of another PDF: non-canonical rows of duplicate-groups.csv and near-duplicate members."""
    dup: set[str] = set()
    f = ROOT / "duplicate-groups.csv"
    if f.exists():
        for r in csv.DictReader(f.open()):
            if r["is_canonical"] != "True":
                dup.add(r["path"])
    nd = ROOT / "dedup" / "near-dup-pdfs.json"
    if nd.exists():
        for g in json.loads(nd.read_text()).get("groups", {}).values():
            for path, m in (g.get("members") or {}).items():
                if m.get("label") == "near_dup_shingles" and path != g.get("anchor_path"):
                    dup.add(path)
    return dup


# ---------------------------------------------------------------- sample
def untimed_tasks(all_rows: bool = False) -> list[dict]:
    """Scored PDFs to re-extract with the current code: those run before per-page timing existed, or every scored PDF."""
    out = []
    for r in read_scores().values():
        if all_rows or any(r[e]["seconds_per_page"] is None for e in ("pymupdf", "docling")):
            out.append({"group": r["group"], "document_id": r["pdf"], "source": r["source"],
                        "table_pages": list(range(1, r["pages"] + 1)), "redo": True})
    return out


def pick_sample(groups: list[str], n: int, seed: int, max_pages: int, redo_untimed: bool = False, redo_all: bool = False, per_group: int = 0, min_pages: int = 1) -> dict:
    """per_group > 0: stratified sample, at most that many PDFs from each group (n stays the overall cap)."""
    import pymupdf
    if redo_untimed or redo_all:
        t = untimed_tasks(all_rows=redo_all)
        return {"tasks": t, "candidates": len(t), "skipped_duplicates": 0, "skipped_already_scored": 0, "skipped_too_long": 0, "unreadable": 0}
    import sys
    sys.path.insert(0, str(ROOT / "src" / "table"))
    import extract

    prefixes = tuple(f"group-{g.strip().zfill(2)}" for g in groups if g.strip())
    dup = duplicate_sources()
    done = read_scores()
    cand = extract._tasks_from_group_dirs(prefixes or None, None)
    skipped_dup = sum(1 for t in cand if t["source"] in dup)
    skipped_done = sum(1 for t in cand if t["source"] not in dup and row_key(t["group"], t["document_id"]) in done)
    cand = [t for t in cand if t["source"] not in dup and row_key(t["group"], t["document_id"]) not in done]
    random.Random(seed).shuffle(cand)
    picked, too_long, unreadable = [], 0, 0
    per: dict[str, int] = {}
    for t in cand:
        if len(picked) >= n:
            break
        if per_group and per.get(t["group"], 0) >= per_group:
            continue
        try:
            with pymupdf.open(ROOT / t["source"]) as d:
                pages = len(d)
        except Exception:  # noqa: BLE001
            unreadable += 1
            continue
        if not max(1, min_pages) <= pages <= max_pages:
            too_long += 1
            continue
        picked.append({**t, "table_pages": list(range(1, pages + 1))})   # the same pages for both engines
        per[t["group"]] = per.get(t["group"], 0) + 1
    return {"tasks": picked, "candidates": len(cand), "skipped_duplicates": skipped_dup, "skipped_already_scored": skipped_done,
            "skipped_too_long": too_long, "unreadable": unreadable, "per_group": per}


# ---------------------------------------------------------------- scoring
def _iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - ix
    return ix / u if u > 0 else 0.0


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return {}


def score_pdf(task: dict) -> dict:
    """Match the two engines' table boxes on each page (IoU >= 0.5, greedy best-first) and collect timings."""
    base = {e: OUT / e / task["group"] / safe(task["document_id"]) for e in ("pymupdf", "docling")}
    meta = {e: _read(base[e] / "tables.json") for e in base}
    lay = {e: (_read(base[e] / "layout.json").get("tables") or {}) for e in base}
    by_page: dict[int, dict[str, list[list[float]]]] = {}
    for e in lay:
        for t in lay[e].values():
            by_page.setdefault(t["page"], {"pymupdf": [], "docling": []})[e].append(t["bbox"])
    matched, ious = 0, []
    for boxes in by_page.values():
        pairs = sorted(((_iou(a, b), i, j) for i, a in enumerate(boxes["pymupdf"]) for j, b in enumerate(boxes["docling"])), reverse=True)
        ui, uj = set(), set()
        for v, i, j in pairs:
            if v >= IOU_MATCH and i not in ui and j not in uj:
                ui.add(i), uj.add(j), ious.append(v)
        matched += len(ui)
    n_py, n_dl = sum(len(b["pymupdf"]) for b in by_page.values()), sum(len(b["docling"]) for b in by_page.values())
    union = n_py + n_dl - matched

    def eng(e: str) -> dict:
        m = meta[e]
        return {"tables": len(m.get("tables") or []), "errors": len(m.get("errors") or []), "seconds": m.get("seconds"),
                "pages_processed": m.get("pages_processed") or len(task.get("table_pages") or []) or None,
                "seconds_per_page": m.get("seconds_per_page"), "model_load_seconds": m.get("model_load_seconds")}

    row = {
        "key": row_key(task["group"], task["document_id"]), "group": task["group"], "pdf": safe(task["document_id"]),
        "source": task["source"], "pages": len(task.get("table_pages") or []),
        "pymupdf": eng("pymupdf"), "docling": eng("docling"),
        "matched": matched, "pymupdf_only": n_py - matched, "docling_only": n_dl - matched,
        "agreement": round(matched / union, 3) if union else None,    # None = neither engine found a table
        "mean_iou": round(sum(ious) / len(ious), 3) if ious else None,
        "scored_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    row["needs_attention"] = bool(row["pymupdf"]["errors"] or row["docling"]["errors"]
                                  or (row["agreement"] is not None and row["agreement"] < 0.8))
    return row


# ---------------------------------------------------------------- store + gate
def read_scores() -> dict:
    return _read(SCORES).get("rows", {}) if SCORES.exists() else {}


def _save(rows: dict) -> None:
    tmp = SCORES.with_suffix(".tmp")
    tmp.write_text(json.dumps({"updated_at": datetime.now().astimezone().isoformat(timespec="seconds"), "rows": rows}, indent=1))
    os.replace(tmp, SCORES)


def write_scores(rows: list[dict], run_id: str = "") -> dict:
    """Add/refresh rows. A row that already has a human decision keeps it; new rows are gated as pending_review."""
    with _lock:
        cur = read_scores()
        for r in rows:
            old = cur.get(r["key"], {})
            cur[r["key"]] = {**r, "run_id": run_id, "gate": old.get("gate", "pending_review"),
                             "gate_note": old.get("gate_note", ""), "gate_at": old.get("gate_at")}
        OUT.mkdir(parents=True, exist_ok=True)
        _save(cur)
    return summary(cur, run_id)


def summary(rows: dict | None = None, run_id: str = "") -> dict:
    rows = read_scores() if rows is None else rows
    sel = [r for r in rows.values() if not run_id or r.get("run_id") == run_id]
    with_tables = [r for r in sel if r["agreement"] is not None]
    gates = {g: sum(1 for r in sel if r.get("gate") == g) for g in GATES}

    def avg(vals: list) -> float | None:
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 3) if vals else None
    return {"pdfs": len(sel), "pdfs_with_tables": len(with_tables), "gates": gates,
            "mean_agreement": avg([r["agreement"] for r in with_tables]),
            "needs_attention": sum(1 for r in sel if r.get("needs_attention")),
            "pymupdf_seconds_per_page": avg([r["pymupdf"]["seconds_per_page"] for r in sel]),
            "docling_seconds_per_page": avg([r["docling"]["seconds_per_page"] for r in sel])}


def set_gate(key: str, status: str, note: str = "") -> dict:
    if status not in GATES:
        raise ValueError(f"gate must be one of {GATES}")
    with _lock:
        rows = read_scores()
        if key not in rows:
            raise KeyError(key)
        rows[key].update(gate=status, gate_note=note, gate_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        _save(rows)
        return rows[key]

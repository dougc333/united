#!/usr/bin/env python3
"""Deterministic corpus scanners over group specs and PDFs.

Subcommands:
    bin/py src/corpus_scans.py continuations [--dry-run]
    bin/py src/corpus_scans.py table-stats
    bin/py src/corpus_scans.py forms
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterable
from urllib.parse import quote, unquote

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
STRUCTURED_TOKEN = re.compile(r"(?:[$%]|\b\d[\d,./:–—-]*\b|\b[A-Z]{1,5}[-/]?\d{2,}[A-Z0-9./-]*\b)")
HEADER_INTEGER = re.compile(r"(?<![A-Za-z])\d+(?![A-Za-z])")
LEADING_NONLETTER = re.compile(r"^[\s\"'“”‘’([{<,.;:!?%&*+\-/–—]+")


# ---------------------------------------------------------------- shared helpers
def group_directories() -> list[Path]:
    return sorted(
        (d for d in ROOT.glob("group-*") if (d / "qc-result.json").exists()),
        key=lambda d: int(d.name.split("-", 2)[1]),
    )


def spec_path(group: Path, document: dict[str, Any]) -> Path:
    rel = document.get("provenance", {}).get("spec", {}).get("file")
    return group / rel if rel else group / "specs" / f"{document['document_id']}.json"


def block_values(block: Any) -> tuple[str, int, str, int]:
    if isinstance(block, list):
        vals = list(block) + [None] * 4
        return str(vals[0] or ""), int(vals[1] or 0), str(vals[2] or ""), int(vals[3] or 0)
    if isinstance(block, dict):
        text = str(block.get("text") or "")
        return str(block.get("type") or ""), int(block.get("level") or 0), text, int(block.get("words") or len(text.split()))
    return "", 0, "", 0


def page_blocks(page: dict[str, Any]) -> list[tuple[str, int, str, int]]:
    return [b for raw in page.get("blocks", []) if (b := block_values(raw))[0]]


def page_table_metrics(page: dict[str, Any]) -> dict[str, Any]:
    blks = page_blocks(page)
    paras = [b for b in blks if b[0] == "paragraph"]
    dense_compact = sum(w <= 8 for _, _, _, w in paras)
    compact = sum(w <= 14 for _, _, _, w in paras)
    structured = sum(w <= 14 and bool(STRUCTURED_TOKEN.search(t)) for _, _, t, w in paras)
    ratio = structured / len(paras) if paras else 0.0
    cols = page.get("column_regions")
    is_table = (
        len(paras) >= 8
        and structured >= 6
        and ratio >= 0.25
        and ((bool(cols) and cols != 0) or dense_compact >= 12)
    )
    int_header = any(k == "heading" and HEADER_INTEGER.search(t) for k, _, t, _ in blks[:3])
    return {
        "table_like": is_table,
        "row_candidates": compact,
        "structured_row_candidates": structured,
        "paragraph_blocks": len(paras),
        "integer_header": bool(int_header),
    }


def consecutive_runs(values: Iterable[int]) -> list[tuple[int, int]]:
    nums = sorted(set(int(v) for v in values))
    if not nums:
        return []
    out: list[tuple[int, int]] = []
    start = end = nums[0]
    for n in nums[1:]:
        if n == end + 1:
            end = n
        else:
            out.append((start, end))
            start = end = n
    out.append((start, end))
    return out


def range_text(values: Iterable[int]) -> str:
    runs = consecutive_runs(values)
    return "—" if not runs else ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)


def write_json(path: Path, value: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


# ---------------------------------------------------------------- continuations
@dataclass(frozen=True)
class ContinuationDoc:
    document_id: str
    source: str
    pages: int
    bullet_item: tuple[int, ...]
    bullet_wrapped: tuple[int, ...]
    table: tuple[int, ...]

    @property
    def all_boundaries(self) -> tuple[int, ...]:
        return tuple(sorted(set(self.bullet_item) | set(self.bullet_wrapped) | set(self.table)))


def _starts_lowercase(text: str) -> bool:
    for ch in LEADING_NONLETTER.sub("", text):
        if ch.isalpha():
            return ch.islower()
    return False


def _matching_line_x(page: pymupdf.Page, target: str) -> float | None:
    target = re.sub(r"\s+", " ", target).strip().casefold()[:120]
    if not target:
        return None
    best_score, best_x = 0.0, None
    for blk in page.get_text("dict").get("blocks", []):
        for ln in blk.get("lines", []):
            txt = re.sub(r"\s+", " ", "".join(s.get("text", "") for s in ln.get("spans", []))).strip().casefold()
            if not txt:
                continue
            score = 1.0 if target.startswith(txt) or txt.startswith(target) else difflib.SequenceMatcher(
                None, target[:80], txt[:80], autojunk=False
            ).ratio()
            if score > best_score:
                best_score, best_x = score, float(ln.get("bbox", (0, 0, 0, 0))[0])
    return best_x if best_score >= 0.55 else None


def _analyze_continuations(doc_id: str, source: str, spec: dict[str, Any], pdf_path: Path) -> ContinuationDoc:
    pages = spec.get("page_specs") or []
    item_b, wrap_b, tab_b, wrap_cands = [], [], [], []
    for idx, (left, right) in enumerate(zip(pages, pages[1:]), start=1):
        if left.get("needs_ocr") or right.get("needs_ocr"):
            continue
        lb, rb = page_blocks(left), page_blocks(right)
        if not lb or not rb:
            continue
        if lb[-1][0] == "item" and rb[0][0] == "item" and abs(lb[-1][1] - rb[0][1]) <= 1:
            item_b.append(idx)
        elif lb[-1][0] == "item" and rb[0][0] == "paragraph" and _starts_lowercase(rb[0][2]):
            wrap_cands.append((idx, lb[-1], rb[0]))
        if page_table_metrics(left)["table_like"] and page_table_metrics(right)["table_like"] and page_table_metrics(right)["integer_header"]:
            tab_b.append(idx)
    if wrap_cands and pdf_path.exists():
        with pymupdf.open(pdf_path) as pdf:
            for idx, li, rp in wrap_cands:
                lx, rx = _matching_line_x(pdf[idx - 1], li[2]), _matching_line_x(pdf[idx], rp[2])
                if lx is not None and rx is not None and rx >= lx + 6.0:
                    wrap_b.append(idx)
    return ContinuationDoc(doc_id, source, int(spec.get("pages") or len(pages)), tuple(item_b), tuple(wrap_b), tuple(tab_b))


def run_continuations(dry_run: bool = False) -> int:
    groups: list[tuple[Path, list[ContinuationDoc]]] = []
    for g in group_directories():
        qc = json.loads((g / "qc-result.json").read_text())
        docs = []
        for d in qc.get("documents", []):
            sp = spec_path(g, d)
            spec = json.loads(sp.read_text())
            src = str(d.get("source") or spec.get("source") or "")
            docs.append(_analyze_continuations(str(d.get("document_id") or sp.stem), src, spec, ROOT / src))
        groups.append((g, docs))

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    total_docs = sum(len(ds) for _, ds in groups)
    total_cands = sum(bool(d.all_boundaries) for _, ds in groups for d in ds)
    total_b = sum(len(d.all_boundaries) for _, ds in groups for d in ds)
    print(f"{len(groups)} groups, {total_docs} documents, {total_cands} with {total_b} continuation boundaries")
    if dry_run:
        return 0

    lines = [
        "# Page continuation candidates", "", f"Generated: `{now}` by `src/corpus_scans.py continuations`.", "",
        "| Group | Documents | With candidates | List item | Wrapped list | Table | Unique |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    tlines = ["# Tables crossing page boundaries", "", f"Generated: `{now}` by `src/corpus_scans.py continuations`.", ""]
    for g, docs in groups:
        cands = [d for d in docs if d.all_boundaries]
        counts = {
            "documents": len(docs),
            "documents_with_candidates": len(cands),
            "bullet_item_boundaries": sum(len(d.bullet_item) for d in cands),
            "bullet_wrapped_boundaries": sum(len(d.bullet_wrapped) for d in cands),
            "table_boundaries": sum(len(d.table) for d in cands),
            "unique_boundaries": sum(len(d.all_boundaries) for d in cands),
        }
        lines.append(
            f"| {g.name} | {counts['documents']} | {counts['documents_with_candidates']} | "
            f"{counts['bullet_item_boundaries']} | {counts['bullet_wrapped_boundaries']} | "
            f"{counts['table_boundaries']} | {counts['unique_boundaries']} |"
        )
        tdocs = [d for d in docs if d.table]
        if tdocs:
            tlines += [f"## {g.name}", "", "| Document | PDF | Table ends | Continues on |", "|---|---|---:|---:|"]
            for d in tdocs:
                tgt = quote(d.source, safe="/")
                for p in d.table:
                    tlines.append(f"| `{d.document_id}` | [open](<{tgt}>) | [p{p}](<{tgt}#page={p}>) | [p{p+1}](<{tgt}#page={p+1}>) |")
            tlines.append("")

        qc_path = g / "qc-result.json"
        qc = json.loads(qc_path.read_text())
        qc["page_continuations"] = {
            "schema": "page-continuations/2",
            "generated_at": now,
            "detector": "src/corpus_scans.py",
            **counts,
            "documents": [
                {
                    "document_id": d.document_id,
                    "source": d.source,
                    "bullet_item_after_page_ranges": [list(r) for r in consecutive_runs(d.bullet_item)],
                    "bullet_wrapped_indented_after_page_ranges": [list(r) for r in consecutive_runs(d.bullet_wrapped)],
                    "table_candidate_after_page_ranges": [list(r) for r in consecutive_runs(d.table)],
                }
                for d in cands
            ],
        }
        qc.setdefault("summary", {}).update(
            page_continuation_boundaries=counts["unique_boundaries"],
            documents_with_page_continuations=counts["documents_with_candidates"],
        )
        write_json(qc_path, qc)

    (ROOT / "page-continuation.md").write_text("\n".join(lines) + "\n")
    (ROOT / "table-page-continuations.md").write_text("\n".join(tlines) + "\n")
    print(f"wrote page-continuation.md, table-page-continuations.md, and updated {len(groups)} qc-result.json files")
    return 0


# ---------------------------------------------------------------- table-stats
def _percentile(vals: list[int], q: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    i = (len(s) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] * (1 - (i - lo)) + s[hi] * (i - lo)


def _aggregate_table_stats(name: str, docs: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [c for d in docs for c in d["row_counts"]]
    return {
        "group": name,
        "documents": len(docs),
        "pages": sum(d["pages"] for d in docs),
        "documents_with_table_like_pages": sum(d["table_like_pages"] > 0 for d in docs),
        "table_like_pages": sum(d["table_like_pages"] for d in docs),
        "table_like_runs": sum(d["table_like_runs"] for d in docs),
        "multi_page_runs": sum(d["multi_page_runs"] for d in docs),
        "max_run_span": max((d["max_run_span"] for d in docs), default=0),
        "strict_boundaries": sum(d["strict_boundaries"] for d in docs),
        "strict_chains": sum(d["strict_chains"] for d in docs),
        "max_strict_span": max((d["max_strict_span"] for d in docs), default=0),
        "row_candidates": sum(d["row_candidates"] for d in docs),
        "structured_row_candidates": sum(d["structured_row_candidates"] for d in docs),
        "rows_per_table_like_page_median": round(median(rows), 1) if rows else 0,
        "rows_per_table_like_page_p95": round(_percentile(rows, 0.95), 1),
        "rows_per_table_like_page_max": max(rows, default=0),
    }


def run_table_stats() -> int:
    by_group: dict[str, list[dict[str, Any]]] = {}
    for g in group_directories():
        qc = json.loads((g / "qc-result.json").read_text())
        out = []
        for d in qc.get("documents", []):
            sp = spec_path(g, d)
            spec = json.loads(sp.read_text())
            pages = spec.get("page_specs") or []
            metrics = [page_table_metrics(p) for p in pages]
            tpages = [i for i, m in enumerate(metrics, 1) if m["table_like"]]
            runs = consecutive_runs(tpages)
            bounds = [i for i in range(1, len(metrics)) if metrics[i - 1]["table_like"] and metrics[i]["table_like"] and metrics[i]["integer_header"]]
            chains = [(a, b + 1) for a, b in consecutive_runs(bounds)]
            rcounts = [metrics[i - 1]["row_candidates"] for i in tpages]
            out.append({
                "document_id": str(d.get("document_id") or sp.stem),
                "source": str(d.get("source") or spec.get("source") or ""),
                "pages": len(pages),
                "table_like_pages": len(tpages),
                "table_like_runs": len(runs),
                "multi_page_runs": sum(b > a for a, b in runs),
                "max_run_span": max((b - a + 1 for a, b in runs), default=0),
                "strict_boundaries": len(bounds),
                "strict_chains": len(chains),
                "max_strict_span": max((b - a + 1 for a, b in chains), default=0),
                "row_candidates": sum(rcounts),
                "structured_row_candidates": sum(metrics[i - 1]["structured_row_candidates"] for i in tpages),
                "row_counts": rcounts,
            })
        by_group[g.name] = out

    gstats = [_aggregate_table_stats(name, ds) for name, ds in by_group.items()]
    total = _aggregate_table_stats("all-groups", [d for ds in by_group.values() for d in ds])
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    write_json(ROOT / "table-stats.json", {"schema": "table-stats/1", "generated_at": now, "total": total, "groups": gstats})

    lines = [
        "# Table-like structure statistics", "", f"Generated: `{now}` by `src/corpus_scans.py table-stats`.", "",
        f"- **{len(gstats)} groups, {total['documents']:,} documents, {total['pages']:,} pages scanned.**",
        f"- **{total['table_like_pages']:,} table-like pages**, **{total['strict_chains']:,} strict chains** (max span {total['max_strict_span']}).", "",
        "| Group | Docs | Pages | Table-like pages | Runs | Strict chains | Max strict span | Row candidates |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in gstats:
        lines.append(
            f"| {s['group']} | {s['documents']:,} | {s['pages']:,} | {s['table_like_pages']:,} | "
            f"{s['table_like_runs']:,} | {s['strict_chains']:,} | {s['max_strict_span']:,} | {s['row_candidates']:,} |"
        )
    (ROOT / "table-stats.md").write_text("\n".join(lines) + "\n")
    print(f"wrote table-stats.md and table-stats.json ({total['table_like_pages']:,} table-like pages)")
    return 0


# ---------------------------------------------------------------- fillable forms
def _form_dict(doc: pymupdf.Document) -> tuple[bool, bool]:
    try:
        kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    except Exception:
        return False, False
    if kind == "null":
        return False, False
    has_xfa = "/XFA" in val
    if kind == "xref" and (m := re.match(r"(\d+)\s+0\s+R", val)):
        try:
            xk, _ = doc.xref_get_key(int(m.group(1)), "XFA")
            has_xfa = xk != "null"
        except Exception:
            pass
    return True, has_xfa


def run_forms() -> int:
    docs: dict[Path, set[str]] = defaultdict(set)
    for manifest in sorted(ROOT.glob("group-*/files.txt")):
        for raw in manifest.read_text(errors="replace").splitlines():
            if raw.strip():
                docs[(ROOT / raw.strip()).resolve()].add(manifest.parent.name)

    records = []
    for path, grps in sorted(docs.items()):
        rec: dict[str, Any] = {
            "path": str(path), "relative_path": str(path.relative_to(ROOT)), "groups": sorted(grps),
            "page_count": 0, "has_acroform": False, "has_xfa": False, "widget_count": 0,
            "widget_pages": [], "field_types": {}, "error": None,
        }
        try:
            with pymupdf.open(path) as doc:
                rec["page_count"] = doc.page_count
                acro, xfa = _form_dict(doc)
                rec["has_acroform"] = bool(acro or doc.is_form_pdf)
                rec["has_xfa"] = xfa
                if rec["has_acroform"]:
                    types: Counter[str] = Counter()
                    wpages = []
                    for pno, pg in enumerate(doc, 1):
                        ws = list(pg.widgets() or [])
                        if ws:
                            wpages.append({"page": pno, "widgets": len(ws)})
                            for w in ws:
                                types[w.field_type_string or "unknown"] += 1
                    rec["widget_pages"] = wpages
                    rec["widget_count"] = sum(p["widgets"] for p in wpages)
                    rec["field_types"] = dict(sorted(types.items()))
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"
        records.append(rec)

    interactive = [r for r in records if r["widget_count"] > 0]
    field_types: Counter[str] = Counter()
    for r in interactive:
        field_types.update(r["field_types"])
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "documents_scanned": len(records),
        "interactive_pdfs": len(interactive),
        "acroform_pdfs": sum(r["has_acroform"] for r in records),
        "xfa_pdfs": sum(r["has_xfa"] for r in records),
        "total_widgets": sum(r["widget_count"] for r in interactive),
        "field_types": dict(sorted(field_types.items())),
        "errors": sum(bool(r["error"]) for r in records),
        "documents": records,
    }
    write_json(ROOT / "fillable-forms.json", payload)

    lines = [
        "# Fillable PDF forms", "",
        f"- Unique PDFs scanned: **{len(records):,}**",
        f"- PDFs with interactive widgets: **{len(interactive):,}** ({payload['total_widgets']:,} widgets)",
        f"- XFA forms: **{payload['xfa_pdfs']:,}**", "",
    ]
    by_group: dict[str, list[dict]] = defaultdict(list)
    for r in interactive:
        for g in r["groups"]:
            by_group[g].append(r)
    for g in sorted(by_group):
        lines += [f"## {g} ({len(by_group[g])} PDFs)", ""]
        for r in sorted(by_group[g], key=lambda x: x["path"].lower()):
            lbl = unquote(Path(r["path"]).stem).replace("_", " ").replace("-", " ")
            lines.append(f"- [{lbl}](<{r['path']}>) — **{r['widget_count']} fields**")
        lines.append("")
    (ROOT / "fillable-forms.md").write_text("\n".join(lines) + "\n")
    print(f"wrote fillable-forms.md and fillable-forms.json ({len(interactive)} interactive PDFs)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_cont = sub.add_parser("continuations")
    p_cont.add_argument("--dry-run", action="store_true")
    sub.add_parser("table-stats")
    sub.add_parser("forms")
    a = ap.parse_args()
    if a.cmd == "continuations":
        return run_continuations(a.dry_run)
    if a.cmd == "table-stats":
        return run_table_stats()
    return run_forms()


if __name__ == "__main__":
    raise SystemExit(main())

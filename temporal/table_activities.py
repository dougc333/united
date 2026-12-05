"""Temporal activities for table extraction and cross-page merging (src/table/{extract,merge}.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from temporalio import activity

TABLE_SRC = Path(__file__).resolve().parent.parent / "src" / "table"
sys.path.insert(0, str(TABLE_SRC))


@activity.defn
def table_tasks(groups: list[str], limit: int) -> list[dict]:
    """Return PDFs from group-NN-*/files.txt for the given groups (works across all 60 groups)."""
    import extract

    prefixes = tuple(f"group-{g.strip().zfill(2)}" for g in groups if g.strip())
    return extract._tasks_from_group_dirs(prefixes or None, limit or None)


@activity.defn
def extract_pdf(engine: str, task: dict, force: bool, layout_only: bool) -> dict:
    """Extract tables from one PDF with PyMuPDF, Docling, or MinerU."""
    import extract

    jobs = {"pymupdf": extract.pymupdf_job, "docling": extract.docling_job, "mineru": extract.mineru_job}
    result = jobs[engine](task, force, layout_only)
    return {
        "tables": result.get("tables", 0),
        "errors": result.get("errors", 0),
        "skipped": bool(result.get("skipped")),
    }


@activity.defn
def join_tables(engine: str, limit: int) -> str:
    """Join multi-page tables and rebuild table-extraction/index.{csv,json}."""
    import merge

    merge.postprocess(engine, limit or None)
    return "joined"


@activity.defn
def teacher_repair_groups(groups: list[str], max_usd: float, model: str) -> dict:
    """Run Gemini Vision Teacher repair on uncertain_pages emitted for the given groups (bounded by max_usd)."""
    import json
    import os
    from datetime import datetime

    root = Path(__file__).resolve().parents[1]
    for p in (root / "src", root / "src" / "dedup", root / "src" / "table"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import teacher_repair

    prov, _, api_key = teacher_repair.resolve_provider(model)
    if not api_key:
        env_name = teacher_repair.OPENAI_PROVIDERS[prov][1] if prov in teacher_repair.OPENAI_PROVIDERS else "GEMINI_API_KEY"
        return {"skipped": True, "reason": f"{env_name} not set in worker env", "repaired": 0, "spent_usd": 0.0}

    prefixes = tuple(f"group-{g.strip().zfill(2)}" for g in groups if g.strip())
    out_dir = root / "table-extraction" / "pymupdf"
    uncertain: list[dict] = []
    if out_dir.exists():
        for gdir in sorted(out_dir.glob("group-*")):
            if prefixes and gdir.name[:8] not in prefixes:
                continue
            for tj in sorted(gdir.glob("*/tables.json")):
                data = json.loads(tj.read_text())
                for u in data.get("uncertain_pages") or []:
                    uncertain.append({"group": gdir.name, "pdf": data["source"], "page": int(u["page"]), **u})

    cache = teacher_repair.load_json(teacher_repair.CACHE_FILE, {})
    budget = teacher_repair.load_json(teacher_repair.BUDGET_FILE, {"spent_usd": 0.0, "calls": 0})
    repaired_items, cache_hits, errors, sample_error = [], 0, 0, ""
    for rec in uncertain:
        try:
            boxes, from_cache = teacher_repair.repair_page(
                rec["pdf"], rec["page"], [], model, api_key, cache, budget, max_usd
            )
            cache_hits += int(from_cache)
            repaired_items.append({**rec, "repaired_boxes": boxes, "from_cache": from_cache})
        except RuntimeError:
            break  # hit --max-usd circuit breaker cleanly
        except Exception as exc:  # noqa: BLE001
            errors += 1
            if not sample_error:
                sample_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            if errors >= 5 and not repaired_items:
                break  # fail fast on bad model id / auth / endpoint errors

    out_file = root / "dedup" / f"rsi-repair-{'-'.join(g.strip().zfill(2) for g in groups)}.json"
    teacher_repair.save_json(out_file, {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "groups": groups,
        "model": model,
        "uncertain_total": len(uncertain),
        "repaired": len(repaired_items),
        "cache_hits": cache_hits,
        "errors": errors,
        "sample_error": sample_error,
        "spent_usd": budget["spent_usd"],
        "items": repaired_items,
    })
    return {
        "uncertain_total": len(uncertain),
        "repaired": len(repaired_items),
        "cache_hits": cache_hits,
        "errors": errors,
        "sample_error": sample_error,
        "spent_usd": budget["spent_usd"],
        "out_file": str(out_file.relative_to(root)),
    }


@activity.defn
def chunk_gate_groups(groups: list[str], max_rows: int = 25) -> dict:
    """Run automated Python table-detection audit & chunking quality gate (src/chunk_gate.py)."""
    root = Path(__file__).resolve().parents[1]
    if str(root / "src") not in sys.path:
        sys.path.insert(0, str(root / "src"))
    import chunk_gate

    prefixes = {f"group-{str(g).strip().zfill(2)}" for g in groups if str(g).strip()} if groups else None
    rep = chunk_gate.run_gate(prefixes, max_rows)
    return {k: v for k, v in rep.items() if k != "by_group"} | {"report_file": "dedup/chunk-gate-report.json"}

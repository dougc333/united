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
    """Extract tables from one PDF in an isolated subprocess so a single corrupt/OOM PDF never kills the worker."""
    import json
    import subprocess

    code = (
        "import json, sys; "
        f"sys.path.insert(0, {str(TABLE_SRC)!r}); "
        "import extract; "
        "jobs = {'pymupdf': extract.pymupdf_job, 'docling': extract.docling_job, 'mineru': extract.mineru_job}; "
        "args = json.loads(sys.stdin.read()); "
        "r = jobs[args['engine']](args['task'], args['force'], args['layout_only']); "
        "print(json.dumps({'tables': r.get('tables', 0), 'errors': r.get('errors', 0), 'skipped': bool(r.get('skipped'))}))"
    )
    payload = json.dumps({"engine": engine, "task": task, "force": force, "layout_only": layout_only})
    proc = subprocess.run(
        [sys.executable, "-c", code],
        input=payload,
        text=True,
        capture_output=True,
        cwd=str(TABLE_SRC.parents[1]),
        timeout=(task.get("timeout_s") or 540) if engine == "pymupdf" else 5200,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"subprocess exited with code {proc.returncode}").strip()
        raise RuntimeError(f"extract_pdf({engine}, {task.get('document_id')}) exited {proc.returncode}: {err[-300:]}")
    last_line = [ln for ln in proc.stdout.splitlines() if ln.strip()][-1]
    return json.loads(last_line)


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


@activity.defn
def tier1_eval_activity(with_pymupdf: bool = True) -> dict:
    """Run duplicate-aware Tier-1 Document Router eval across all 4,429 PDFs (src/tier1_eval.py)."""
    root = Path(__file__).resolve().parents[1]
    if str(root / "src") not in sys.path:
        sys.path.insert(0, str(root / "src"))
    import tier1_eval

    rep = tier1_eval.run_eval(with_pymupdf=with_pymupdf)
    return {
        "at": rep["at"],
        "corpus_pdfs": rep["corpus_pdfs"],
        "canonical_longest_vectors": rep["canonical_longest_vectors"],
        "docs_with_first3_text": rep["docs_with_first3_text"],
        "eval_queries": rep["eval_queries"],
        "modes": [{k: m[k] for k in ("mode", "indexed_vectors", "cluster_hit1", "cluster_hit5", "cluster_mrr", "dup_pollution_at5", "wrong_plan_top1", "wrong_year_top1")} for m in rep["modes"]],
        "report_file": "dedup/tier1-eval-report.json",
    }


@activity.defn
def pick_score_sample(groups: list[str], n: int, seed: int, max_pages: int, redo_untimed: bool = False, redo_all: bool = False, per_group: int = 0, min_pages: int = 1) -> dict:
    """Random non-duplicate PDFs from the groups that are not scored yet (src/table/both_score.py)."""
    import both_score

    return both_score.pick_sample(groups, n, seed, max_pages, redo_untimed, redo_all, per_group, min_pages)


@activity.defn
def score_both_engines(tasks: list[dict], run_id: str) -> dict:
    """Compare PyMuPDF and Docling on every task, store the rows gated as pending_review, return the run summary."""
    import both_score

    rows = [both_score.score_pdf(t) for t in tasks]
    return both_score.write_scores(rows, run_id)

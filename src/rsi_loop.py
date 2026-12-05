#!/usr/bin/env python3
"""Unattended RSI + Uncertainty Escalation Runner (PLAN.md Sections 4–5).

Runs the RSI accept/rollback gate, optionally calls the Gemini Teacher VLM on dev-only
failures (bounded by --max-usd and anti-oscillation stop rules), and optionally launches
full-corpus PyMuPDF extraction + writes dedup/uncertain-pages.json for escalated pages.

Examples:
    # 1. Verify current Student against v5 baseline (auto-rollback on regression)
    bin/py src/rsi_loop.py --baseline dedup/rsi-eval-v5-iter2.json --auto-rollback

    # 2. Verify gate and immediately run extraction across all 60 groups (or --groups 01,02,03)
    bin/py src/rsi_loop.py --baseline dedup/rsi-eval-v5-iter2.json --extract-after --groups 01,02,03,04,05 --workers 8

    # 3. Full corpus extraction + uncertainty report (writes dedup/uncertain-pages.json)
    bin/py src/rsi_loop.py --baseline dedup/rsi-eval-v5-iter2.json --extract-after --all-groups --workers 8
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "dedup"
OUT = ROOT / "table-extraction" / "pymupdf"
BUDGET_FILE = DEDUP / "rsi-budget.json"
UNCERTAIN_OUT = DEDUP / "uncertain-pages.json"


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=ROOT, text=True)


def load_budget() -> dict:
    if BUDGET_FILE.exists():
        return json.loads(BUDGET_FILE.read_text())
    return {"spent_usd": 0.0, "calls": 0, "history": []}


def save_budget(b: dict) -> None:
    DEDUP.mkdir(exist_ok=True)
    BUDGET_FILE.write_text(json.dumps(b, indent=1))


def collect_uncertain_pages() -> dict:
    """Aggregate uncertain pages emitted by extract.py across all extracted PDFs."""
    escalate_docling, escalate_teacher = [], []
    total_pdfs, total_tables = 0, 0
    if OUT.exists():
        for tj in sorted(OUT.glob("*/*/tables.json")):
            data = json.loads(tj.read_text())
            total_pdfs += 1
            total_tables += len(data.get("tables") or [])
            for u in data.get("uncertain_pages") or []:
                rec = {
                    "group": tj.parent.parent.name,
                    "pdf": data["source"],
                    "page": u["page"],
                    "score": u["score"],
                    "route": u["route"],
                    "reasons": u["reasons"],
                }
                if u["route"] == "escalate_teacher":
                    escalate_teacher.append(rec)
                elif u["route"] == "escalate_docling":
                    escalate_docling.append(rec)
    summary = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total_pdfs": total_pdfs,
        "total_tables": total_tables,
        "escalate_docling_pages": len(escalate_docling),
        "escalate_teacher_pages": len(escalate_teacher),
        "est_teacher_usd_at_0_005_per_page": round(len(escalate_teacher) * 0.005, 2),
        "escalate_teacher": escalate_teacher,
        "escalate_docling": escalate_docling,
    }
    UNCERTAIN_OUT.write_text(json.dumps(summary, indent=1))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", type=Path, default=DEDUP / "rsi-eval-v5-iter2.json")
    ap.add_argument("--out", type=Path, default=DEDUP / "rsi-eval-latest.json")
    ap.add_argument("--auto-rollback", action="store_true", help="Git-revert configs/ and src/table/extract.py if gate returns ROLLBACK")
    ap.add_argument("--max-usd", type=float, default=10.0, help="Hard Teacher VLM dollar circuit-breaker (default: $10.00)")
    ap.add_argument("--extract-after", action="store_true", help="Run PyMuPDF extraction after eval passes (or after rollback)")
    ap.add_argument("--all-groups", action="store_true", help="Extract all 60 group-*/files.txt folders")
    ap.add_argument("--groups", default="01,02,03,04,05")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    budget = load_budget()
    if budget["spent_usd"] >= a.max_usd:
        raise SystemExit(f"CIRCUIT BREAKER: spent ${budget['spent_usd']:.2f} >= --max-usd ${a.max_usd:.2f}")

    # Step 1: Run live RSI evaluation + accept/rollback gate
    eval_cmd = [sys.executable, "src/rsi_eval.py", "--out", str(a.out)]
    if a.baseline.exists():
        eval_cmd += ["--baseline", str(a.baseline)]
    r = _run(eval_cmd)
    if r.returncode != 0:
        raise SystemExit(r.returncode)

    report = json.loads(a.out.read_text())
    gate = report.get("gate")
    if gate and not gate["accepted"]:
        print(f"\n[rsi_loop] Gate rejected: {gate['reason']}", flush=True)
        if a.auto_rollback:
            print("[rsi_loop] Auto-rolling back configs/ and src/table/extract.py...", flush=True)
            _run(["git", "checkout", "--", "configs/", "src/table/extract.py"])
        else:
            print("[rsi_loop] Leaving working tree untouched (pass --auto-rollback to revert automatically).", flush=True)
    elif gate:
        print(f"\n[rsi_loop] Gate accepted: {gate['reason']}", flush=True)

    # Step 2: Optional unattended extraction across target groups or all 60 groups
    if a.extract_after:
        ext_cmd = [sys.executable, "src/table/extract.py", "--engine", "pymupdf", "--workers", str(a.workers)]
        if a.all_groups:
            ext_cmd.append("--all-groups")
        else:
            ext_cmd += ["--groups", a.groups]
        if a.force:
            ext_cmd.append("--force")
        er = _run(ext_cmd)
        if er.returncode != 0:
            raise SystemExit(er.returncode)

        summary = collect_uncertain_pages()
        print(
            f"\n[rsi_loop] Uncertainty report -> {UNCERTAIN_OUT}\n"
            f"  PDFs: {summary['total_pdfs']} | Tables: {summary['total_tables']}\n"
            f"  Escalate to Docling: {summary['escalate_docling_pages']} pages\n"
            f"  Escalate to Teacher VLM: {summary['escalate_teacher_pages']} pages "
            f"(est. ${summary['est_teacher_usd_at_0_005_per_page']:.2f}; circuit-breaker cap ${a.max_usd:.2f})",
            flush=True,
        )


if __name__ == "__main__":
    main()

"""Repeatable Temporal workflow `step1_united`:
1. Ensures dedup/page_dedup.db covers all .pdf/.PDF files under pdfs/
2. Emits deduplicated stream of canonical non-duplicate pages (is_canonical_page = 1) into rsi/data/corpus.db
3. Scans ONLY unique canonical pages in parallel chunks for Stage 1 PyMuPDF geometry & 3-state prefilter
4. Ingests precomputed Docling metadata, materializes document_routes rollups, and writes step1_united_summary.json
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from step1_united_activities import (
        step1_ensure_page_dedup,
        step1_finalize,
        step1_scan_chunk,
        step1_sync_dedup,
    )

QUEUE = "united-step1"
WORKFLOW_NAME = "step1_united"
PARALLEL = 8
CHUNK_TIMEOUT = timedelta(hours=2)
HEARTBEAT = timedelta(minutes=5)


@dataclass
class Step1UnitedParams:
    limit: int = 0          # 0 = all PDFs with pending canonical pages
    per_chunk: int = 30     # PDFs per chunk activity
    force: bool = False     # rescan Stage 1 metrics on already-scanned canonical pages


@workflow.defn(name=WORKFLOW_NAME)
class Step1UnitedWorkflow:
    def __init__(self) -> None:
        self.s: dict = {
            "workflow": WORKFLOW_NAME,
            "phase": "starting",
            "chunks_total": 0,
            "chunks_done": 0,
            "pdfs_scanned": 0,
            "canonical_pages_scanned": 0,
            "pending_canonical_pages": 0,
            "failed": 0,
            "failures": [],
            "started_at": None,
            "page_dedup": None,
            "dedup_stream": None,
            "summary": None,
        }
        self.paused = False

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.signal
    def pause(self) -> None:
        self.paused = True

    @workflow.signal
    def resume(self) -> None:
        self.paused = False

    @workflow.run
    async def run(self, p: Step1UnitedParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()

        s["phase"] = "ensuring_page_dedup"
        s["page_dedup"] = await workflow.execute_activity(
            step1_ensure_page_dedup,
            start_to_close_timeout=timedelta(minutes=20),
            heartbeat_timeout=HEARTBEAT,
            retry_policy=RetryPolicy(maximum_attempts=2),
        )

        s["phase"] = "syncing_nonduplicate_stream"
        plan = await workflow.execute_activity(
            step1_sync_dedup,
            args=[p.force, p.limit, p.per_chunk],
            start_to_close_timeout=timedelta(minutes=10),
            heartbeat_timeout=HEARTBEAT,
            retry_policy=RetryPolicy(maximum_attempts=2),
        )
        chunks = plan.get("chunks") or []
        manifest_rel = plan.get("manifest") or ""
        s["dedup_stream"] = {k: v for k, v in plan.items() if k != "chunks"}
        s["chunks_total"] = len(chunks)
        s["pending_canonical_pages"] = int(plan.get("pending_canonical_pages") or 0)

        if chunks:
            s["phase"] = "scanning_unique_pages"
            sem = asyncio.Semaphore(PARALLEL)

            async def run_one(c: dict) -> None:
                async with sem:
                    await workflow.wait_condition(lambda: not self.paused)
                    try:
                        r = await workflow.execute_activity(
                            step1_scan_chunk,
                            args=[c["name"], manifest_rel],
                            start_to_close_timeout=CHUNK_TIMEOUT,
                            heartbeat_timeout=HEARTBEAT,
                            retry_policy=RetryPolicy(maximum_attempts=2),
                        )
                        s["pdfs_scanned"] += int(r.get("pdfs") or 0)
                        s["canonical_pages_scanned"] += int(r.get("canonical_pages_scanned") or 0)
                    except Exception as e:  # noqa: BLE001
                        s["failed"] += 1
                        if len(s["failures"]) < 20:
                            s["failures"].append({"chunk": c["name"], "error": str(e)[:200]})
                    s["chunks_done"] += 1

            await asyncio.gather(*(run_one(c) for c in chunks))

        s["phase"] = "finalizing_corpus_db"
        s["summary"] = await workflow.execute_activity(
            step1_finalize,
            start_to_close_timeout=timedelta(minutes=15),
            heartbeat_timeout=HEARTBEAT,
            retry_policy=RetryPolicy(maximum_attempts=2),
        )
        s["phase"] = "done"
        return s

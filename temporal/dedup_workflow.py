"""Temporal workflow for page-level duplicate detection (src/dedup/page_dedup.py).

PageDedupWorkflow(PageDedupParams)
  1. activity page_dedup_plan     -> pending/changed PDFs under pdfs/ split into size-sorted chunks
  2. activity page_dedup_chunk    -> PARALLEL at a time, hashes every page (exact_hash + body_hash) into dedup/page_dedup.db
  3. activity page_dedup_finalize -> materializes page_clusters & exact_page_clusters + writes dedup/page_dedup_summary.json
  query  state  -> {phase, chunks_total, chunks_done, pdfs, pages, failed, failures[<=20], started_at, summary}
  signal pause / resume
Task queue: united-dedup (temporal/dedup_worker.py).
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from dedup_activities import (
        page_dedup_chunk,
        page_dedup_finalize,
        page_dedup_plan,
    )

QUEUE = "united-dedup"
PARALLEL = 6
CHUNK_TIMEOUT = timedelta(hours=6)
HEARTBEAT = timedelta(minutes=5)


@dataclass
class PageDedupParams:
    limit: int = 0          # max pending PDFs to scan (0 = all)
    per_chunk: int = 25     # PDFs per chunk activity
    force: bool = False     # rescan unchanged PDFs


@workflow.defn
class PageDedupWorkflow:
    """Page-level duplicate detection across pdfs/ -> dedup/page_dedup.db + page_dedup_summary.json."""

    def __init__(self) -> None:
        self.s: dict = {
            "phase": "starting",
            "chunks_total": 0,
            "chunks_done": 0,
            "pdfs": 0,
            "pages": 0,
            "failed": 0,
            "failures": [],
            "started_at": None,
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
    async def run(self, p: PageDedupParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        chunks = await workflow.execute_activity(
            page_dedup_plan,
            args=[p.limit, p.per_chunk, p.force],
            start_to_close_timeout=timedelta(minutes=5),
        )
        s.update(phase="hashing_pages", chunks_total=len(chunks))
        sem = asyncio.Semaphore(PARALLEL)

        async def run_chunk(c: dict) -> None:
            async with sem:
                await workflow.wait_condition(lambda: not self.paused)
                try:
                    r = await workflow.execute_activity(
                        page_dedup_chunk,
                        args=[c["name"], c["paths"]],
                        start_to_close_timeout=CHUNK_TIMEOUT,
                        heartbeat_timeout=HEARTBEAT,
                        retry_policy=RetryPolicy(maximum_attempts=2),
                    )
                    s["pdfs"] += r["pdfs"]
                    s["pages"] += r["pages"]
                except Exception as e:  # noqa: BLE001
                    s["failed"] += 1
                    if len(s["failures"]) < 20:
                        s["failures"].append({"chunk": c["name"], "error": str(e)[:200]})
                s["chunks_done"] += 1

        await asyncio.gather(*(run_chunk(c) for c in chunks))
        s["phase"] = "clustering_pages"
        s["summary"] = await workflow.execute_activity(
            page_dedup_finalize,
            start_to_close_timeout=timedelta(minutes=15),
        )
        s["phase"] = "done"
        return s

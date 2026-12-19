"""Temporal workflow that finds duplicate PDFs inside each group (src/dedup/dedup_pdfs.py): same tables or same shingle hash.

DedupWorkflow(DedupParams)
  1. activity dedup_plan    -> per group, its PDFs split into chunks (<= per_chunk PDFs / max_bytes), biggest first
  2. per group: one dedup_chunk activity per chunk, PARALLEL at a time across all groups, 2 attempts each; a chunk that fails twice
     is counted and the run goes on. A chunk whose result file exists is not redone (resume) unless force.
  3. per group: activity dedup_cluster -> dedup/<group-folder>.json (duplicate groups, signals, per-PDF fingerprints)
  4. optional (across_groups): activity dedup_cluster_all -> dedup/_all.json, duplicates between groups too
  query  state   -> {phase, groups_total, groups_done, chunks_total, chunks_done, pdfs, failed, failures[<=20], results{group: summary}}
  signal pause / resume (between chunks; running ones finish)
Workflow id: united-dedup-<groups or all>[-limit<N>].  Task queue: united-dedup (temporal/dedup_worker.py).
"""
import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from dedup_activities import (
        dedup_chunk,
        dedup_cluster,
        dedup_cluster_all,
        dedup_plan,
        page_dedup_chunk,
        page_dedup_finalize,
        page_dedup_plan,
    )

QUEUE = "united-dedup"
PARALLEL = 6
CHUNK_TIMEOUT = timedelta(hours=6)
HEARTBEAT = timedelta(minutes=5)


@dataclass
class DedupParams:
    groups: list[str] = field(default_factory=list)   # two-digit group numbers; empty = every group folder
    limit: int = 0                                    # only the first N PDFs of each group (0 = all)
    force: bool = False                               # fingerprint chunks again even if their result file exists
    across_groups: bool = False                       # also look for duplicates between groups (dedup/_all.json)
    out: str = ""                                     # output folder, default dedup/
    per_chunk: int = 20
    max_bytes: int = 60_000_000


@workflow.defn
class DedupWorkflow:
    def __init__(self) -> None:
        self.s = {"phase": "starting", "groups_total": 0, "groups_done": 0, "chunks_total": 0, "chunks_done": 0, "pdfs": 0,
                  "failed": 0, "failures": [], "started_at": None, "results": {}, "all": None}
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
    async def run(self, p: DedupParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        plan = await workflow.execute_activity(dedup_plan, args=[p.groups, p.limit, p.per_chunk, p.max_bytes],
                                               start_to_close_timeout=timedelta(minutes=5))
        s.update(phase="fingerprinting", groups_total=len(plan), chunks_total=sum(len(g["chunks"]) for g in plan))
        sem = asyncio.Semaphore(PARALLEL)
        all_files: list[str] = []

        async def chunk(g: dict, c: dict, files: dict) -> None:
            async with sem:
                await workflow.wait_condition(lambda: not self.paused)
                try:
                    r = await workflow.execute_activity(dedup_chunk, args=[g["group"], c["name"], c["paths"], p.force],
                                                        start_to_close_timeout=CHUNK_TIMEOUT, heartbeat_timeout=HEARTBEAT,
                                                        retry_policy=RetryPolicy(maximum_attempts=2))
                    files[c["name"]] = r["file"]
                    s["pdfs"] += r["pdfs"]
                except Exception as e:  # noqa: BLE001 - failed twice: count it, keep going
                    s["failed"] += 1
                    if len(s["failures"]) < 20:
                        s["failures"].append({"group": g["group"], "chunk": c["name"], "error": str(e)[:200]})
                s["chunks_done"] += 1

        async def group(g: dict) -> None:
            files: dict[str, str] = {}
            await asyncio.gather(*(chunk(g, c, files) for c in g["chunks"]))
            ordered = [files[c["name"]] for c in g["chunks"] if c["name"] in files]
            s["results"][g["group"]] = await workflow.execute_activity(dedup_cluster, args=[g["group"], ordered, p.out],
                                                                      start_to_close_timeout=timedelta(minutes=10))
            all_files.extend(ordered)
            s["groups_done"] += 1
        await asyncio.gather(*(group(g) for g in plan))
        if p.across_groups:
            s["phase"] = "clustering across groups"
            s["all"] = await workflow.execute_activity(dedup_cluster_all, args=[sorted(all_files), p.out],
                                                       start_to_close_timeout=timedelta(minutes=30))
        s["phase"] = "done"
        return s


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

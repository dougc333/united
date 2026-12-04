"""Temporal workflow for the PDF feature scan (src/make_60_groups/similar_harness_scan.py), one run per mode.

FeatureScanWorkflow(ScanParams)
  1. activity scan_list   -> the PDFs split into chunks (<= per_chunk PDFs / max_bytes), biggest first (only= filters the PDFs by path text)
  2. one scan_chunk activity per chunk, PARALLEL at a time, 2 attempts each; a chunk that fails twice is counted and the run goes on.
     A chunk whose result file already exists is not scanned again (resume) unless force.
  3. retry pass: every PDF that errored (timeouts) is scanned again alone with a 20x timeout
  4. activity scan_merge  -> the single output file similar_harness_features.json (temp file + rename)
  query  state   -> {phase, total, done, pdfs, errors, retried, failed, failures[<=20], started_at, result}
  signal pause / resume (between chunks; running ones finish)
Workflow id: united-scan-<all|sample>[-limit<N>].  Task queue: united-scan (temporal/scan_worker.py).
"""
import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from scan_activities import scan_chunk, scan_list, scan_merge

QUEUE = "united-scan"
PARALLEL = 8
CHUNK_TIMEOUT = timedelta(hours=6)
HEARTBEAT = timedelta(minutes=5)   # a dead worker is noticed after this; a page can take 30 s, so there is plenty of margin


@dataclass
class ScanParams:
    all_pages: bool = False       # False: 3 sampled pages per PDF; True: every page
    limit: int = 0                # 0 = every PDF
    force: bool = False           # scan chunks again even if their result file exists
    retry: bool = True            # rescan errored PDFs with a longer timeout
    overwrite: bool = False       # let a 3-page run replace an all-pages output file
    out: str = ""                 # output path, default similar_harness_features.json
    pdf_timeout: int = 90         # seconds per PDF (the scan adds 0.6 s per page with all_pages); the retry pass uses 20x
    only: str = ""                # only PDFs whose path contains this text (e.g. to rescan one PDF)
    per_chunk: int = 40
    max_bytes: int = 80_000_000


@workflow.defn
class FeatureScanWorkflow:
    def __init__(self) -> None:
        self.s = {"phase": "starting", "total": 0, "done": 0, "pdfs": 0, "errors": 0, "retried": 0, "failed": 0,
                  "failures": [], "started_at": None, "result": None}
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

    async def _run_chunks(self, p: ScanParams, chunks: list[dict], timeout: int, files: list[str], bad: list[str] | None) -> None:
        s = self.s
        sem = asyncio.Semaphore(PARALLEL)
        results: dict[str, str] = {}

        async def one(c: dict) -> None:
            async with sem:
                await workflow.wait_condition(lambda: not self.paused)
                try:
                    r = await workflow.execute_activity(scan_chunk, args=[p.all_pages, c["name"], c["paths"], timeout, p.force],
                                                        start_to_close_timeout=CHUNK_TIMEOUT, heartbeat_timeout=HEARTBEAT, retry_policy=RetryPolicy(maximum_attempts=2))
                    results[c["name"]] = r["file"]
                    if bad is not None:
                        s["pdfs"] += r["pdfs"]
                        bad.extend(r["errors"])
                except Exception as e:  # noqa: BLE001 - failed twice: count it, keep going
                    s["failed"] += 1
                    if len(s["failures"]) < 20:
                        s["failures"].append({"chunk": c["name"], "error": str(e)[:200]})
                s["done"] += 1
        await asyncio.gather(*(one(c) for c in chunks))
        files.extend(results[c["name"]] for c in chunks if c["name"] in results)

    @workflow.run
    async def run(self, p: ScanParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        chunks = await workflow.execute_activity(scan_list, args=[p.limit, p.per_chunk, p.max_bytes, p.only], start_to_close_timeout=timedelta(minutes=5))
        s.update(phase="scanning", total=len(chunks), done=0)
        files: list[str] = []
        bad: list[str] = []
        await self._run_chunks(p, chunks, p.pdf_timeout, files, bad)
        s["errors"] = len(bad)
        if bad and p.retry:
            s.update(phase="retrying errors", total=len(bad), done=0)
            retry = [{"name": f"r{i:04d}", "paths": [path]} for i, path in enumerate(sorted(bad))]
            await self._run_chunks(p, retry, p.pdf_timeout * 20, files, None)
            s["retried"] = len(bad)
        s["phase"] = "merging"
        s["result"] = await workflow.execute_activity(scan_merge, args=[p.all_pages, files, p.out, p.overwrite],
                                                      start_to_close_timeout=timedelta(minutes=30))
        s["phase"] = "done"
        s["errors"] = s["result"]["errors"]
        return s

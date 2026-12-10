"""Backfill Docling HTML for Colab table pages that finished before the HTML patch (markdown only), using docling-serve on the Mac.
HtmlBackfillWorkflow(HtmlParams): html_list -> one html_pdf activity per PDF (PARALLEL at a time) -> state query / pause / resume.
Workflow id united-html-backfill.  Task queue united-html (temporal/html_worker.py).  Needs docling-serve on :5001."""
import asyncio
from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from html_activities import html_list, html_pdf

QUEUE = "united-html"
PARALLEL = 3


@dataclass
class HtmlParams:
    limit: int = 0        # only the first N PDFs (0 = all); the list is smallest first
    chunk: int = 8        # pages per docling-serve request


@workflow.defn
class HtmlBackfillWorkflow:
    def __init__(self) -> None:
        self.s = {"phase": "starting", "pdfs": 0, "pdfs_done": 0, "pages": 0, "written": 0, "errors": 0, "failures": [], "started_at": None}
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
    async def run(self, p: HtmlParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        jobs = await workflow.execute_activity(html_list, start_to_close_timeout=timedelta(minutes=30))
        if p.limit:
            jobs = jobs[:p.limit]
        s.update(phase="converting", pdfs=len(jobs), pages=sum(len(j["pages"]) for j in jobs))
        sem = asyncio.Semaphore(PARALLEL)

        async def one(j: dict) -> None:
            async with sem:
                await workflow.wait_condition(lambda: not self.paused)
                try:
                    r = await workflow.execute_activity(html_pdf, args=[j["source"], j["pages"], p.chunk], start_to_close_timeout=timedelta(hours=3),
                                                        heartbeat_timeout=timedelta(minutes=35), retry_policy=RetryPolicy(maximum_attempts=2))
                    s["written"] += r["written"]
                    s["errors"] += len(r["errors"])
                    for e in r["errors"][:1]:
                        if len(s["failures"]) < 20:
                            s["failures"].append(f'{r["source"][-60:]}: {e}')
                except Exception as e:  # noqa: BLE001
                    s["errors"] += len(j["pages"])
                    if len(s["failures"]) < 20:
                        s["failures"].append(f'{j["source"][-60:]}: {str(e)[:120]}')
                s["pdfs_done"] += 1
        await asyncio.gather(*(one(j) for j in jobs))
        s["phase"] = "done"
        return s

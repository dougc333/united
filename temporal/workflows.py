"""Temporal workflows: one CategoryWorkflow per group, one AllCategoriesWorkflow that runs several as child workflows.

CategoryWorkflow(group)  -> activities: list_files, process_pdf (one per PDF, 2 attempts), finalize
  query  state    -> {group, phase, total, done, passed, failed, pages, failures[<=20], started_at}
  signal pause / resume
AllCategoriesWorkflow(groups) -> child CategoryWorkflow per group (id united-<group>); query state -> per-group phase
"""
import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from activities import finalize, list_files, process_pdf

PARALLEL = 8


@workflow.defn
class CategoryWorkflow:
    def __init__(self) -> None:
        self.s = {"group": "", "phase": "starting", "total": 0, "done": 0, "passed": 0, "failed": 0, "pages": 0,
                  "failures": [], "started_at": None}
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
    async def run(self, group: str) -> dict:
        s = self.s
        s["group"], s["started_at"] = group, workflow.now().isoformat()
        files = await workflow.execute_activity(list_files, group, start_to_close_timeout=timedelta(minutes=1))
        s["total"], s["phase"] = len(files), "processing"
        sem = asyncio.Semaphore(PARALLEL)

        async def one(rel: str) -> None:
            async with sem:
                await workflow.wait_condition(lambda: not self.paused)
                try:
                    r = await workflow.execute_activity(process_pdf, args=[group, rel], start_to_close_timeout=timedelta(minutes=30),
                                                        retry_policy=RetryPolicy(maximum_attempts=2))
                except Exception as e:  # noqa: BLE001 - activity failed twice: count it, keep going
                    r = {"stem": rel, "pages": 0, "ok": False, "error": str(e)[:200]}
                s["done"] += 1
                s["pages"] += r["pages"]
                s["passed" if r["ok"] else "failed"] += 1
                if not r["ok"] and len(s["failures"]) < 20:
                    s["failures"].append({"stem": r["stem"], "error": r.get("error", "")})
        await asyncio.gather(*(one(r) for r in files))
        s["phase"] = "finalizing"
        summary = await workflow.execute_activity(finalize, group, start_to_close_timeout=timedelta(minutes=30))
        s["phase"] = "done"
        return {**s, "qc": summary}


@workflow.defn
class AllCategoriesWorkflow:
    def __init__(self) -> None:
        self.phases: dict[str, str] = {}

    @workflow.query
    def state(self) -> dict:
        return self.phases

    @workflow.run
    async def run(self, groups: list[str]) -> dict:
        async def one(g: str) -> None:
            self.phases[g] = "running"
            r = await workflow.execute_child_workflow(CategoryWorkflow.run, g, id=f"united-{g}")
            self.phases[g] = f"done {r['passed']}/{r['total']}"
        await asyncio.gather(*(one(g) for g in groups))
        return self.phases

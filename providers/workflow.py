"""Temporal workflow `provider_directories`: directory PDFs -> one row per provider and address.

    group by layout -> read sample pages -> check -> merge duplicates          (mode "sample", the default)
    ... -> wait for the signal `approve` -> read all pages -> check -> merge   (mode "all")
    read the doubtful pages of an earlier run again -> check -> merge         (mode "repair", after a fix in the readers)

No step calls a language model or a paid service. In mode "all" nothing beyond the sample is read before a person has sent `approve`
with the layouts that are good enough.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from activities import providers_check, providers_group, providers_layouts, providers_merge, providers_plan, providers_read, providers_repair

QUEUE = "united-providers"
WORKFLOW_NAME = "provider_directories"
PARALLEL = 5                                # documents at a time; leaves half of the Mac's 10 cores free
UNREAD = ("no list", "other list")          # no provider list in it, or a one-off list without a reader


@dataclass
class Params:
    run: str = "sample"                     # folder under providers/out
    mode: str = "sample"                    # "sample", "all" or "repair": after a fix in the code, read the doubtful pages of the run again
    per_doc: int = 10                       # sample pages for each document
    source: str = "directories"             # "directories" or "extra" (extra_pages.csv)
    only: list[str] = field(default_factory=list)   # parts of file names, to try a few documents


@workflow.defn(name=WORKFLOW_NAME)
class ProviderDirectories:
    def __init__(self) -> None:
        self.s: dict = {"phase": "starting", "documents": 0, "done": 0, "pages": 0, "rows": 0, "failures": [], "report": None, "merge": None}
        self.approved: list[str] | None = None
        self.paused = False

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.signal
    def approve(self, layouts: list[str]) -> None:
        """Read all pages of these layouts."""
        self.approved = layouts

    @workflow.signal
    def pause(self) -> None:
        self.paused = True

    @workflow.signal
    def resume(self) -> None:
        self.paused = False

    async def step(self, fn, *args, minutes: int = 30):
        await workflow.wait_condition(lambda: not self.paused)
        return await workflow.execute_activity(fn, args=list(args), start_to_close_timeout=timedelta(minutes=minutes),
                                               heartbeat_timeout=timedelta(minutes=5) if fn in (providers_group, providers_read, providers_repair) else None,
                                               retry_policy=RetryPolicy(maximum_attempts=2))

    async def read_check_merge(self, run: str, groups: list[dict], todo: list[dict], per_doc: int, repair: bool = False) -> None:
        s = self.s
        s.update(phase=("repairing " if repair else "reading ") + run, documents=len(todo), done=0, pages=0, rows=0)
        sem = asyncio.Semaphore(PARALLEL)
        read: list[str] = []

        async def one(g: dict) -> None:
            async with sem:
                try:
                    if repair:
                        r = await self.step(providers_repair, run, g["path"], g["layout"], minutes=120)
                    else:
                        r = await self.step(providers_read, run, g["path"], g["layout"], per_doc, minutes=120)
                    s["pages"] += r["pages"]
                    s["rows"] += r["rows"]
                    read.append(g["path"])
                except Exception as e:  # noqa: BLE001
                    s["failures"].append(f'{g["path"][-60:]}: {str(getattr(e, "cause", None) or e)[:150]}')
                s["done"] += 1

        await asyncio.gather(*(one(g) for g in todo))
        s["phase"] = f"checking {run}"
        s["report"] = await self.step(providers_check, run, groups, sorted(read), minutes=180)
        s["phase"] = f"merging {run}"
        s["merge"] = await self.step(providers_merge, run, minutes=180)

    @workflow.run
    async def run(self, p: Params) -> dict:
        s = self.s
        if p.mode == "repair":
            groups = await self.step(providers_layouts, p.run)
            await self.read_check_merge(p.run, groups, [g for g in groups if g["read"]], 0, repair=True)
            s["phase"] = "done"
            return s
        s["phase"] = "grouping by layout"
        paths = await self.step(providers_plan, p.source, p.only)
        parts = await asyncio.gather(*(self.step(providers_group, paths[i::24]) for i in range(24) if paths[i::24]))
        groups = sorted((g for part in parts for g in part), key=lambda g: -g["pages"])
        readable = [g for g in groups if g["layout"] not in UNREAD]
        await self.read_check_merge(p.run, groups, readable, p.per_doc)
        if p.mode == "all":
            s["phase"] = "waiting for approve"
            await workflow.wait_condition(lambda: self.approved is not None)
            await self.read_check_merge(p.run + "-all", groups, [g for g in readable if g["layout"] in self.approved], 0)
        s["phase"] = "done"
        return s

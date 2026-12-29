"""Temporal workflow `united_stats`: long jobs first, if asked for, then each part of the stats is one activity, then all are saved together.

`jobs` are programs of this folder that read the PDFs and write a file in data/ (see JOBS). They go on where they stopped or can be run again.
With `scan` it first runs your page scan `step1_united` as a child workflow (its own worker must be running), so new PDFs are counted."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import activity, workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    import contextvars
    import os
    import re
    import signal
    import subprocess
    import sys
    import threading
    from pathlib import Path

    import compute

QUEUE, NAME, SCAN, SCAN_QUEUE = "united-stats", "united_stats", "step1_united", "united-step1"
JOBS = {"policies": ("policy_docs.py", ["policies"]), "content": ("page_kinds.py", ["content"]), "types": ("table_types.py", ["types"])}   # name: program, parts to calculate again
RUNNING = {}    # job: its program
PROGRESS = {}   # job: [pages or files done, of]. Only for the page; the worker runs in the same program as the site.


@dataclass
class Params:
    parts: list[str] = field(default_factory=lambda: list(compute.SECTIONS))
    plan: dict = field(default_factory=dict)   # workers, shard_size, seconds: only for `schedule`
    scan: bool = False
    jobs: list[str] = field(default_factory=list)


@activity.defn
def stats_part(name: str, plan: dict) -> dict: return compute.schedule(plan) if name == "schedule" else compute.SECTIONS[name]()


@activity.defn
def stats_save(parts: dict, run: str) -> dict: return compute.save(parts, run)


def kill(p):
    """The program and the processes that it started."""
    try: os.killpg(p.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError): pass


def kill_all():
    for p in list(RUNNING.values()): kill(p)


@activity.defn
def stats_job(name: str) -> str:
    """Run one program and pass its "120 of 4000" lines on. Stopping the workflow stops the program."""
    p = subprocess.Popen([sys.executable, "-u", str(Path(compute.HERE) / JOBS[name][0])], cwd=compute.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, start_new_session=True)
    last = ""; PROGRESS[name] = [0, 0]; RUNNING[name] = p

    def watch():
        while p.poll() is None:
            try: activity.heartbeat(PROGRESS.get(name))
            except Exception: pass
            if activity.is_cancelled(): kill(p); return
            try: p.wait(3)
            except subprocess.TimeoutExpired: pass
    threading.Thread(target=contextvars.copy_context().run, args=(watch,), daemon=True).start()
    try:
        for line in p.stdout:
            last = line.strip() or last
            if m := re.match(r"(\d+) of (\d+)", last): PROGRESS[name] = [int(m[1]), int(m[2])]
        if p.wait(): raise RuntimeError(f"{JOBS[name][0]} stopped: {last[:300]}")
        return last[:500]
    finally: PROGRESS.pop(name, None); RUNNING.pop(name, None); kill(p)


@workflow.defn(name=NAME)
class StatsFlow:
    def __init__(self) -> None: self.s = {"phase": "starting", "parts": {}, "jobs": []}

    @workflow.query
    def state(self) -> dict: return self.s

    @workflow.run
    async def run(self, p: Params) -> dict:
        s = self.s; s["parts"] = {n: "waiting" for n in p.parts}; s["jobs"] = p.jobs
        if p.scan:
            s["phase"] = "scanning PDFs"
            await workflow.execute_child_workflow(SCAN, {"limit": 0, "per_chunk": 30, "force": False}, id=f"{SCAN}-{workflow.info().run_id[:8]}", task_queue=SCAN_QUEUE)
        for job in p.jobs:
            s["phase"] = "reading PDFs"
            await workflow.execute_activity(stats_job, job, start_to_close_timeout=timedelta(hours=4), heartbeat_timeout=timedelta(seconds=60), retry_policy=RetryPolicy(maximum_attempts=2))
        s["phase"] = "calculating"

        async def one(name: str) -> dict:
            s["parts"][name] = "running"
            try: r = await workflow.execute_activity(stats_part, args=[name, p.plan], start_to_close_timeout=timedelta(minutes=10), retry_policy=RetryPolicy(maximum_attempts=2))
            except Exception: s["parts"][name] = "failed"; raise
            s["parts"][name] = "done"; return r

        done = await asyncio.gather(*(one(n) for n in p.parts), return_exceptions=True)
        good = {n: r for n, r in zip(p.parts, done) if not isinstance(r, BaseException)}
        s["phase"] = "saving"
        if good: await workflow.execute_activity(stats_save, args=[good, workflow.info().workflow_id + "/" + workflow.info().run_id[:8]], start_to_close_timeout=timedelta(minutes=1), retry_policy=RetryPolicy(maximum_attempts=2))
        bad = [r for r in done if isinstance(r, BaseException)]
        if bad: s["phase"] = "failed"; raise bad[0]
        s["phase"] = "done"; return s


ACTIVITIES = [stats_part, stats_save, stats_job]

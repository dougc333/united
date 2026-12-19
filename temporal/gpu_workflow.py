"""Workflows for GPU page jobs outside this machine.  Task queue united-gpu (temporal/gpu_worker.py).

RunPodJobWorkflow(RunPodParams): create a pod -> wait until it runs -> poll the job's progress JSON -> ALWAYS terminate the pod at the end
  (finished, stalled, over budget, stopped, failed or cancelled). Spend is capped: hours running x price per hour must stay under max_usd.
ColabJobWorkflow(ColabParams): Colab has no API to start or stop a runtime, so this only WATCHES one you start. It publishes the exact
  command to paste (state.commands), waits for progress to appear, flags a stall, and reminds you to disconnect the runtime at the end.
Both: query `state`; signal `stop` (RunPod then terminates the pod). Polling is one history entry pair per poll: keep poll_s >= 30 for
runs of many hours."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from gpu_activities import colab_commands, read_progress, runpod_create, runpod_terminate

QUEUE = "united-gpu"
ONCE = RetryPolicy(maximum_attempts=1)
FEW = RetryPolicy(maximum_attempts=5, initial_interval=timedelta(seconds=5), backoff_coefficient=2, maximum_interval=timedelta(minutes=2))


@dataclass
class RunPodParams:
    progress_uri: str                           # where the job writes its progress JSON
    image: str
    gpu_types: list[str] = field(default_factory=lambda: ["NVIDIA L4"])
    gpu_count: int = 1
    container_disk_gb: int = 50
    volume_gb: int = 0
    env: dict = field(default_factory=dict)
    start_cmd: list[str] = field(default_factory=list)
    usd_per_hr: float = 0.0                     # used for the cap when RunPod does not report a price
    max_usd: float = 10.0                       # hard spend cap: the pod is terminated when hours x price reaches it
    max_hours: float = 12.0
    stall_minutes: float = 30.0                 # terminate when `done` has not moved for this long (after the first progress)
    start_timeout_minutes: float = 30.0         # terminate when no progress file appears this long after the pod is running
    poll_s: float = 60.0


@dataclass
class ColabParams:
    progress_uri: str
    bucket: str = ""
    nservers: int = 6
    threads: int = 18
    html_only: bool = False
    stall_minutes: float = 30.0
    start_timeout_minutes: float = 24 * 60.0    # you start the runtime by hand: wait up to a day
    poll_s: float = 60.0


def _fin(p: dict) -> bool:
    return bool(p.get("finished")) or (bool(p.get("total")) and p.get("done", 0) >= p["total"])


class _Base:
    def __init__(self) -> None:
        self.s: dict = {"phase": "starting", "done": 0, "total": 0, "errors": 0, "note": "", "started_at": None}
        self.stop_requested = False

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.signal
    def stop(self) -> None:
        self.stop_requested = True

    async def _watch(self, uri: str, poll_s: float, first_deadline_min: float, stall_min: float, over_budget=None) -> str:
        """Poll progress until finished / stalled / never started / stopped / over budget. Returns the reason."""
        s, started = self.s, workflow.now()
        last_move, seen = workflow.now(), False
        while True:
            if self.stop_requested:
                return "stopped"
            if over_budget and over_budget():
                return "over_budget"
            p = await workflow.execute_activity(read_progress, uri, start_to_close_timeout=timedelta(minutes=3), retry_policy=FEW)
            if p:
                if not seen or p.get("done", 0) != s["done"]:
                    last_move = workflow.now()
                seen = True
                s.update(done=p.get("done", 0), total=p.get("total", 0), errors=p.get("errors", 0))
                if _fin(p):
                    return "finished"
            now = workflow.now()
            if not seen and now - started > timedelta(minutes=first_deadline_min):
                return "never_started"
            if seen and now - last_move > timedelta(minutes=stall_min):
                return "stalled"
            await workflow.sleep(timedelta(seconds=poll_s))


@workflow.defn
class RunPodJobWorkflow(_Base):
    @workflow.run
    async def run(self, p: RunPodParams) -> dict:
        s = self.s
        s.update(started_at=workflow.now().isoformat(), pod=None, usd=0.0, usd_cap=p.max_usd)
        name = f"united-{workflow.info().workflow_id}"[:60]
        pod_id, reason = None, "failed"
        try:
            s["phase"] = "creating pod"
            spec = {"name": name, "image": p.image, "gpu_types": p.gpu_types, "gpu_count": p.gpu_count, "container_disk_gb": p.container_disk_gb,
                    "volume_gb": p.volume_gb, "env": p.env, "start_cmd": p.start_cmd}
            pod = await workflow.execute_activity(runpod_create, spec, start_to_close_timeout=timedelta(minutes=5), retry_policy=ONCE)
            pod_id, rate = pod["id"], float(pod.get("cost_per_hr") or p.usd_per_hr or 0)
            billed_from = workflow.now()
            s.update(pod=pod_id, usd_per_hr=rate)

            def usd() -> float:
                return round(rate * (workflow.now() - billed_from).total_seconds() / 3600, 2)

            def over() -> bool:
                s["usd"] = usd()
                return s["usd"] >= p.max_usd or workflow.now() - billed_from > timedelta(hours=p.max_hours)
            s["phase"] = "running"
            reason = await self._watch(p.progress_uri, p.poll_s, p.start_timeout_minutes, p.stall_minutes, over)
        except asyncio.CancelledError:
            reason = "cancelled"
            raise
        except Exception as e:  # noqa: BLE001
            reason, s["note"] = "failed", str(e)[:300]
            raise
        finally:
            s["phase"] = f"terminating ({reason})"
            # runs even when the workflow was cancelled; also deletes any pod with this name whose create response was lost
            r = await asyncio.shield(workflow.execute_activity(runpod_terminate, args=[name, pod_id], start_to_close_timeout=timedelta(minutes=5),
                                                               retry_policy=RetryPolicy(maximum_attempts=10, maximum_interval=timedelta(minutes=2))))
            s.update(phase=f"done ({reason})", terminated=r["terminated"])
        return {**s, "reason": reason}


@workflow.defn
class ColabJobWorkflow(_Base):
    @workflow.run
    async def run(self, p: ColabParams) -> dict:
        s = self.s
        s.update(started_at=workflow.now().isoformat(), commands=colab_commands(p.bucket, p.nservers, p.threads, p.html_only) if p.bucket else "")
        s["phase"] = "waiting for you to start the Colab runtime (see state.commands)"
        reason = await self._watch(p.progress_uri, p.poll_s, p.start_timeout_minutes, p.stall_minutes)
        s.update(phase=f"done ({reason})", note="Disconnect the Colab runtime now: Runtime > Disconnect and delete runtime. Nothing here can do it for you.")
        return {**s, "reason": reason}

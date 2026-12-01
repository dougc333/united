"""Run group 5 through the shared Temporal dev server (127.0.0.1:7243, started from geha/temporal_crawler).

    python src/temporal_run.py worker    # keep running: executes the activities on task queue united-group05
    python src/temporal_run.py start     # start the workflow, wait for it, write processing-times.*; then run
                                         #   python src/qc.py build && python src/build_review.py

One activity per PDF (harness_text.run_pdf, retried twice). Each result is saved to out/temporal/<id>.json; the workflow
only passes file names, so no large payloads go through Temporal. Run with geha/temporal_crawler/src/.venv/bin/python.
Workflow id is united-group05; start fails while a run with that id is still open (use `start --new` for a fresh id).
"""
import asyncio
import json
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path

from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import RetryPolicy
from temporalio.worker import SharedStateManager, Worker

ADDRESS, QUEUE, WORKFLOW_ID, PARALLEL = "127.0.0.1:7243", "united-group05", "united-group05", 8


@activity.defn
def process_pdf(rel: str) -> dict:
    import harness_text as ht                       # imported in the worker process
    rec = ht.run_pdf(ht.ROOT / rel)
    out = ht.OUT / "temporal" / f"{ht.stem(ht.ROOT / rel)}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, default=list))
    return {"stem": rec["stem"], "pages": rec["pages"], "ok": not rec["errors"], "wall_s": rec["timing"]["wall_s"]}


@workflow.defn
class Group05Workflow:
    @workflow.run
    async def run(self, files: list[str]) -> list[dict]:
        sem = asyncio.Semaphore(PARALLEL)

        async def one(rel: str) -> dict:
            async with sem:
                return await workflow.execute_activity(
                    process_pdf, rel, start_to_close_timeout=timedelta(minutes=30),
                    retry_policy=RetryPolicy(maximum_attempts=2))
        return list(await asyncio.gather(*(one(r) for r in files)))


async def worker() -> None:
    client = await Client.connect(ADDRESS)
    with ProcessPoolExecutor(PARALLEL) as pool:
        print(f"worker on {QUEUE} ({PARALLEL} processes)", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[Group05Workflow], activities=[process_pdf],
                     activity_executor=pool, max_concurrent_activities=PARALLEL,
                     shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


async def start(new: bool) -> None:
    import harness_text as ht
    files = ht.files()
    client = await Client.connect(ADDRESS)
    wid = WORKFLOW_ID + (f"-{int(time.time())}" if new else "")
    t0 = time.perf_counter()
    handle = await client.start_workflow(Group05Workflow.run, files, id=wid, task_queue=QUEUE)
    print(f"started {wid}: {len(files)} PDFs; UI http://127.0.0.1:8243/namespaces/default/workflows/{wid}", flush=True)
    res = await handle.result()
    wall = time.perf_counter() - t0
    recs = [json.loads((ht.OUT / "temporal" / f"{ht.stem(ht.ROOT / r)}.json").read_text()) for r in files]
    ht.write_timing(recs, PARALLEL, wall)
    bad = [r["stem"] for r in res if not r["ok"]]
    print(f"{len(res) - len(bad)}/{len(res)} PDFs pass; {sum(r['pages'] for r in res)} pages; {wall:.0f}s wall")
    for s in bad[:30]:
        print("  FAIL", s)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "worker":
        asyncio.run(worker())
    elif cmd == "start":
        asyncio.run(start("--new" in sys.argv))
    else:
        print(__doc__)

"""Worker and CLI starter for the repeatable `step1_united` workflow (task queue united-step1):
    bin/py temporal/step1_united_worker.py                            # run worker
    bin/py temporal/step1_united_worker.py start [--force] [--wait]   # trigger step1_united
Needs the local Temporal server on 127.0.0.1:7243 (./temporal-server/start.sh).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

from step1_united_activities import (
    step1_ensure_page_dedup,
    step1_finalize,
    step1_scan_chunk,
    step1_sync_dedup,
)
from step1_united_workflow import (
    PARALLEL,
    QUEUE,
    WORKFLOW_NAME,
    Step1UnitedParams,
    Step1UnitedWorkflow,
)

ADDRESS = "127.0.0.1:7243"


async def run_worker(client: Client) -> None:
    with ProcessPoolExecutor(PARALLEL) as pool:
        print(f"step1_united worker listening on queue={QUEUE} (parallel={PARALLEL})", flush=True)
        await Worker(
            client,
            task_queue=QUEUE,
            workflows=[Step1UnitedWorkflow],
            activities=[
                step1_ensure_page_dedup,
                step1_sync_dedup,
                step1_scan_chunk,
                step1_finalize,
            ],
            activity_executor=pool,
            max_concurrent_activities=PARALLEL,
            shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager()),
        ).run()


async def start_workflow(client: Client, args: argparse.Namespace) -> None:
    wid = f"{WORKFLOW_NAME}-{int(time.time())}"
    handle = await client.start_workflow(
        Step1UnitedWorkflow.run,
        Step1UnitedParams(limit=args.limit, per_chunk=args.per_chunk, force=args.force),
        id=wid,
        task_queue=QUEUE,
    )
    print(f"started {handle.id} on queue={QUEUE}", flush=True)
    if not args.wait:
        return
    t0 = time.time()
    last_line = ""
    while True:
        desc = await handle.describe()
        status_name = desc.status.name if desc.status else "UNKNOWN"
        try:
            st = await handle.query(Step1UnitedWorkflow.state)
            line = (
                f"  [{time.time() - t0:5.1f}s] status={status_name} phase={st.get('phase')} "
                f"chunks={st.get('chunks_done')}/{st.get('chunks_total')} "
                f"unique_pages={st.get('canonical_pages_scanned')}/{st.get('pending_canonical_pages')} "
                f"failed={st.get('failed')}"
            )
            if line != last_line:
                print(line, flush=True)
                last_line = line
        except Exception:
            pass
        if status_name != "RUNNING":
            break
        await asyncio.sleep(2.0)

    res = await handle.result()
    print(f"completed {handle.id} in {time.time() - t0:.1f}s", flush=True)
    if res.get("summary"):
        print(json.dumps(res["summary"]["dedup_stream"], indent=2))
        print(json.dumps(res["summary"]["by_prefilter_state"], indent=2))
        print(json.dumps(res["summary"]["by_structural_stratum"], indent=2))


async def main() -> None:
    ap = argparse.ArgumentParser(description="Worker & launcher for step1_united")
    sub = ap.add_subparsers(dest="cmd")

    p_start = sub.add_parser("start")
    p_start.add_argument("--limit", type=int, default=0)
    p_start.add_argument("--per-chunk", type=int, default=30)
    p_start.add_argument("--force", action="store_true")
    p_start.add_argument("--wait", action="store_true")

    args = ap.parse_args()
    client = await Client.connect(ADDRESS)
    if args.cmd == "start":
        await start_workflow(client, args)
    else:
        await run_worker(client)


if __name__ == "__main__":
    asyncio.run(main())

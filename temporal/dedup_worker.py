"""Worker and starter for page-level duplicate detection (task queue united-dedup):
    bin/py temporal/dedup_worker.py                    # run worker
    bin/py temporal/dedup_worker.py start-pages [limit] # start PageDedupWorkflow
Needs the local Temporal server on 127.0.0.1:7243 (./temporal-server/start.sh).
"""
from __future__ import annotations

import asyncio
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

from dedup_activities import (
    page_dedup_chunk,
    page_dedup_finalize,
    page_dedup_plan,
)
from dedup_workflow import (
    PARALLEL,
    QUEUE,
    PageDedupParams,
    PageDedupWorkflow,
)

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    client = await Client.connect(ADDRESS)
    if sys.argv[1:2] in (["start-pages"], ["start"]):
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        wid = f"united-page-dedup-{int(time.time())}"
        h = await client.start_workflow(
            PageDedupWorkflow.run,
            PageDedupParams(limit=limit),
            id=wid,
            task_queue=QUEUE,
        )
        print("started", h.id)
        return
    with ProcessPoolExecutor(PARALLEL) as pool:
        print(f"page-dedup worker on {QUEUE}", flush=True)
        await Worker(
            client,
            task_queue=QUEUE,
            workflows=[PageDedupWorkflow],
            activities=[
                page_dedup_plan,
                page_dedup_chunk,
                page_dedup_finalize,
            ],
            activity_executor=pool,
            max_concurrent_activities=PARALLEL,
            shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager()),
        ).run()


if __name__ == "__main__":
    asyncio.run(main())

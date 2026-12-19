"""Worker and starter for the duplicate-detection workflow:
    bin/py temporal/dedup_worker.py              (task queue united-dedup)
    bin/py temporal/dedup_worker.py start [limit]
Needs the Temporal dev server on 127.0.0.1:7243.
"""
import asyncio
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

from dedup_activities import dedup_chunk, dedup_cluster, dedup_cluster_all, dedup_plan
from dedup_workflow import PARALLEL, QUEUE, DedupParams, DedupWorkflow

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    client = await Client.connect(ADDRESS)
    if sys.argv[1:2] == ["start"]:
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        wid = f"united-dedup-pdfs-{int(time.time())}"
        h = await client.start_workflow(
            DedupWorkflow.run,
            DedupParams(limit=limit),
            id=wid,
            task_queue=QUEUE,
        )
        print("started", h.id)
        return
    with ProcessPoolExecutor(PARALLEL) as pool:
        print(f"dedup worker on {QUEUE}", flush=True)
        await Worker(
            client,
            task_queue=QUEUE,
            workflows=[DedupWorkflow],
            activities=[dedup_plan, dedup_chunk, dedup_cluster, dedup_cluster_all],
            activity_executor=pool,
            max_concurrent_activities=PARALLEL,
            shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager()),
        ).run()


if __name__ == "__main__":
    asyncio.run(main())

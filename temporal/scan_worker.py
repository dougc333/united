"""Worker for the feature-scan workflow:  bin/py temporal/scan_worker.py   (task queue united-scan).
Needs the Temporal dev server on 127.0.0.1:7243 (see README). Separate from the table worker so scans and table extraction do not
compete for slots."""
import asyncio
import multiprocessing as mp
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

import categories as C
from scan_activities import scan_chunk, scan_list, scan_merge
from scan_workflow import PARALLEL, QUEUE, FeatureScanWorkflow


async def main() -> None:
    client = await Client.connect(C.ADDRESS)
    with ProcessPoolExecutor(PARALLEL) as pool:
        print(f"scan worker on {QUEUE}", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[FeatureScanWorkflow], activities=[scan_list, scan_chunk, scan_merge],
                     activity_executor=pool, max_concurrent_activities=PARALLEL,
                     shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


if __name__ == "__main__":
    asyncio.run(main())

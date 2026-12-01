"""Worker for all categories: python temporal/worker.py   (task queue united-categories, 8 processes).
Run with geha/temporal_crawler/src/.venv/bin/python (has temporalio, pymupdf, fastapi)."""
import asyncio
import multiprocessing as mp
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

import categories as C
from activities import list_files, process_pdf, qc_aggregate, qc_doc
from workflows import AllCategoriesWorkflow, CategoryWorkflow, QCWorkflow


async def main() -> None:
    client = await Client.connect(C.ADDRESS)
    with ProcessPoolExecutor(8) as pool:
        print(f"worker on {C.QUEUE}: {len(C.categories())} categories", flush=True)
        await Worker(client, task_queue=C.QUEUE, workflows=[CategoryWorkflow, QCWorkflow, AllCategoriesWorkflow],
                     activities=[list_files, process_pdf, qc_doc, qc_aggregate], activity_executor=pool, max_concurrent_activities=8,
                     shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


if __name__ == "__main__":
    asyncio.run(main())

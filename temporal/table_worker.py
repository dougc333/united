"""Worker for the table-extraction workflow:  bin/py temporal/table_worker.py   (task queue united-tables).
Needs the Temporal dev server on 127.0.0.1:7243 (see README)."""
import asyncio
import multiprocessing as mp
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import SharedStateManager, Worker

import categories as C
from table_activities import chunk_gate_groups, extract_pdf, join_tables, table_tasks, teacher_repair_groups
from table_workflow import QUEUE, ChunkGateWorkflow, TableExtractionWorkflow

SLOTS = 6   # activities at once; the workflow caps Docling at 3 of them


async def main() -> None:
    client = await Client.connect(C.ADDRESS)
    with ProcessPoolExecutor(SLOTS) as pool:
        print(f"table worker on {QUEUE}", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[TableExtractionWorkflow, ChunkGateWorkflow],
                     activities=[table_tasks, extract_pdf, join_tables, teacher_repair_groups, chunk_gate_groups], activity_executor=pool, max_concurrent_activities=SLOTS,
                     shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


if __name__ == "__main__":
    asyncio.run(main())

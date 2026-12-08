"""Worker for the table-extraction workflow:  bin/py temporal/table_worker.py   (task queue united-tables).
Needs the Temporal dev server on 127.0.0.1:7243 (see README)."""
import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import Worker

import categories as C
from table_activities import chunk_gate_groups, extract_pdf, join_tables, pick_score_sample, score_both_engines, table_tasks, teacher_repair_groups, tier1_eval_activity
from table_workflow import QUEUE, BothScoreWorkflow, ChunkGateWorkflow, TableExtractionWorkflow, Tier1EvalWorkflow

SLOTS = 6   # activities at once; each extract_pdf runs in its own isolated subprocess


async def main() -> None:
    client = await Client.connect(C.ADDRESS)
    with ThreadPoolExecutor(SLOTS) as pool:
        print(f"table worker on {QUEUE}", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[BothScoreWorkflow, TableExtractionWorkflow, ChunkGateWorkflow, Tier1EvalWorkflow],
                     activities=[pick_score_sample, score_both_engines, table_tasks, extract_pdf, join_tables, teacher_repair_groups, chunk_gate_groups, tier1_eval_activity], activity_executor=pool, max_concurrent_activities=SLOTS).run()


if __name__ == "__main__":
    asyncio.run(main())

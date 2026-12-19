"""Worker for the HTML backfill:  bin/py temporal/html_worker.py   (task queue united-html). Start the run: bin/py temporal/html_worker.py start [limit]"""
import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import Worker

from html_activities import html_list, html_pdf
from html_workflow import PARALLEL, QUEUE, HtmlBackfillWorkflow, HtmlParams

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    client = await Client.connect(ADDRESS)
    if sys.argv[1:2] == ["start"]:
        h = await client.start_workflow(HtmlBackfillWorkflow.run, HtmlParams(limit=int(sys.argv[2]) if len(sys.argv) > 2 else 0),
                                        id="united-html-backfill", task_queue=QUEUE)
        print("started", h.id)
        return
    with ThreadPoolExecutor(PARALLEL + 2) as pool:
        print(f"html worker on {QUEUE}", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[HtmlBackfillWorkflow], activities=[html_list, html_pdf],
                     activity_executor=pool, max_concurrent_activities=PARALLEL + 1).run()


if __name__ == "__main__":
    asyncio.run(main())

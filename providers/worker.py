"""Worker and starter. Needs the local Temporal server (./temporal-server/start.sh, 127.0.0.1:7243).

    bin/py providers/worker.py                                        run the worker
    bin/py providers/worker.py start --wait                           10 pages of every document
    bin/py providers/worker.py start --mode all --run full            the same, then wait for approve, then all pages
    bin/py providers/worker.py start --mode repair --run full-all     after a fix in the code: the doubtful pages again
    bin/py providers/worker.py approve <workflow id> "3 columns" "4 columns" "5 columns"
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
from temporalio.client import Client  # noqa: E402
from temporalio.worker import SharedStateManager, Worker  # noqa: E402

from activities import ALL  # noqa: E402
from workflow import PARALLEL, QUEUE, WORKFLOW_NAME, Params, ProviderDirectories  # noqa: E402

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    st = sub.add_parser("start")
    st.add_argument("--run", default="sample")
    st.add_argument("--mode", choices=["sample", "all", "repair"], default="sample")
    st.add_argument("--per-doc", type=int, default=10)
    st.add_argument("--source", choices=["directories", "extra"], default="directories")
    st.add_argument("--only", nargs="*", default=[])
    st.add_argument("--wait", action="store_true")
    ok = sub.add_parser("approve")
    ok.add_argument("id")
    ok.add_argument("layouts", nargs="+")
    a = ap.parse_args()
    client = await Client.connect(ADDRESS)
    if a.cmd == "approve":
        await client.get_workflow_handle(a.id).signal(ProviderDirectories.approve, a.layouts)
    elif a.cmd == "start":
        h = await client.start_workflow(ProviderDirectories.run, Params(a.run, a.mode, a.per_doc, a.source, a.only), id=f"{WORKFLOW_NAME}-{int(time.time())}", task_queue=QUEUE)
        print("started", h.id, flush=True)
        last = ""
        while a.wait:
            s = await h.query(ProviderDirectories.state)
            line = f'{s["phase"]}: {s["done"]}/{s["documents"]} documents, {s["pages"]} pages, {s["rows"]} rows, {len(s["failures"])} failed'
            if line != last:
                print(line, flush=True)
                last = line
            if s["phase"] in ("done", "waiting for approve"):
                print(json.dumps({"failures": s["failures"], "merge": s["merge"]}))
                break
            await asyncio.sleep(2)
    else:
        with ProcessPoolExecutor(PARALLEL) as pool:
            print(f"worker on {QUEUE}", flush=True)
            await Worker(client, task_queue=QUEUE, workflows=[ProviderDirectories], activities=ALL, activity_executor=pool, max_concurrent_activities=PARALLEL,
                         shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


if __name__ == "__main__":
    asyncio.run(main())

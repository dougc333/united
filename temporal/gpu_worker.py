"""Worker and starter for the GPU job workflows:  bin/py temporal/gpu_worker.py        (task queue united-gpu)
  RUNPOD_API_KEY=... bin/py temporal/gpu_worker.py runpod <progress_uri> <image> [max_usd]
  bin/py temporal/gpu_worker.py colab <progress_uri> <gs://bucket>"""
import asyncio
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client
from temporalio.worker import Worker

from gpu_activities import read_progress, runpod_create, runpod_terminate
from gpu_workflow import QUEUE, ColabJobWorkflow, ColabParams, RunPodJobWorkflow, RunPodParams

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    client = await Client.connect(ADDRESS)
    a = sys.argv[1:]
    if a[:1] == ["runpod"]:
        h = await client.start_workflow(RunPodJobWorkflow.run, RunPodParams(progress_uri=a[1], image=a[2], max_usd=float(a[3]) if len(a) > 3 else 10.0),
                                        id=f"gpu-runpod-{int(time.time())}", task_queue=QUEUE)
        print("started", h.id)
        return
    if a[:1] == ["colab"]:
        h = await client.start_workflow(ColabJobWorkflow.run, ColabParams(progress_uri=a[1], bucket=a[2] if len(a) > 2 else ""),
                                        id=f"gpu-colab-{int(time.time())}", task_queue=QUEUE)
        print("started", h.id)
        return
    with ThreadPoolExecutor(8) as pool:
        print(f"gpu worker on {QUEUE}", flush=True)
        await Worker(client, task_queue=QUEUE, workflows=[RunPodJobWorkflow, ColabJobWorkflow],
                     activities=[runpod_create, runpod_terminate, read_progress], activity_executor=pool).run()


if __name__ == "__main__":
    asyncio.run(main())

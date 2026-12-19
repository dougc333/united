"""GPU job workflows against a local Temporal dev server with fake activities (no RunPod account, no Colab, no network)."""
import asyncio
import shutil
import sys
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "temporal"))
from temporalio import activity
from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

import gpu_workflow as W

CLI = shutil.which("temporal")


class Fake:
    def __init__(self, progress):
        self.progress, self.i, self.created, self.terminated = progress, 0, [], []

    def activities(self):
        @activity.defn(name="runpod_create")
        def runpod_create(spec: dict) -> dict:
            self.created.append(spec)
            return {"id": "pod-1", "cost_per_hr": self.rate}

        @activity.defn(name="runpod_terminate")
        def runpod_terminate(name: str, pod_id: str | None = None) -> dict:
            self.terminated.append((name, pod_id))
            return {"terminated": [pod_id] if pod_id else []}

        @activity.defn(name="read_progress")
        def read_progress(uri: str) -> dict:
            p = self.progress[min(self.i, len(self.progress) - 1)]
            self.i += 1
            return p
        return [runpod_create, runpod_terminate, read_progress]

    rate = 1.0


@unittest.skipUnless(CLI, "temporal CLI not installed")
class GpuWorkflows(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env = await WorkflowEnvironment.start_local(dev_server_existing_path=CLI)

    async def asyncTearDown(self):
        await self.env.shutdown()

    async def run_wf(self, wf, params, fake, cancel_after=None):
        q = "t-" + uuid.uuid4().hex[:6]
        with ThreadPoolExecutor(4) as pool:
            async with Worker(self.env.client, task_queue=q, workflows=[W.RunPodJobWorkflow, W.ColabJobWorkflow], activities=fake.activities(), activity_executor=pool):
                h = await self.env.client.start_workflow(wf.run, params, id="wf-" + uuid.uuid4().hex[:6], task_queue=q)
                if cancel_after:
                    await asyncio.sleep(cancel_after)
                    await h.cancel()
                    with self.assertRaises(Exception):
                        await h.result()
                    return h
                return await h.result()

    def rp(self, **kw):
        return W.RunPodParams(progress_uri="x", image="img", poll_s=0.1, **kw)

    async def test_runpod_finishes_and_terminates_the_pod(self):
        f = Fake([{}, {"done": 5, "total": 10}, {"done": 10, "total": 10, "finished": True}])
        r = await self.run_wf(W.RunPodJobWorkflow, self.rp(), f)
        self.assertEqual((r["reason"], r["done"]), ("finished", 10))
        self.assertEqual(len(f.created), 1)
        self.assertEqual([p for _, p in f.terminated], ["pod-1"])

    async def test_runpod_over_budget_terminates(self):
        f = Fake([{"done": 1, "total": 10}])
        f.rate = 36000.0                                    # 10 USD per second
        r = await self.run_wf(W.RunPodJobWorkflow, self.rp(max_usd=0.5), f)
        self.assertEqual(r["reason"], "over_budget")
        self.assertEqual(len(f.terminated), 1)

    async def test_runpod_stall_terminates(self):
        f = Fake([{"done": 3, "total": 10}])
        r = await self.run_wf(W.RunPodJobWorkflow, self.rp(stall_minutes=0.02), f)
        self.assertEqual(r["reason"], "stalled")
        self.assertEqual(len(f.terminated), 1)

    async def test_runpod_never_started_terminates(self):
        f = Fake([{}])
        r = await self.run_wf(W.RunPodJobWorkflow, self.rp(start_timeout_minutes=0.02), f)
        self.assertEqual(r["reason"], "never_started")
        self.assertEqual(len(f.terminated), 1)

    async def test_runpod_cancel_still_terminates(self):
        f = Fake([{"done": 1, "total": 10}, {"done": 2, "total": 10}, {"done": 3, "total": 10}])
        await self.run_wf(W.RunPodJobWorkflow, self.rp(stall_minutes=60), f, cancel_after=1.0)
        await asyncio.sleep(0.5)
        self.assertEqual(len(f.terminated), 1)

    async def test_colab_publishes_command_and_reminds_to_disconnect(self):
        f = Fake([{}, {"done": 2, "total": 2, "finished": True}])
        r = await self.run_wf(W.ColabJobWorkflow, W.ColabParams(progress_uri="x", bucket="gs://b", html_only=True, poll_s=0.1), f)
        self.assertEqual(r["reason"], "finished")
        self.assertIn("HTML_ONLY=1", r["commands"])
        self.assertIn("Disconnect", r["note"])
        self.assertEqual(f.created, [])                     # Colab never provisions anything

    async def test_colab_stall(self):
        f = Fake([{"done": 3, "total": 10}])
        r = await self.run_wf(W.ColabJobWorkflow, W.ColabParams(progress_uri="x", poll_s=0.1, stall_minutes=0.02), f)
        self.assertEqual(r["reason"], "stalled")


if __name__ == "__main__":
    unittest.main()

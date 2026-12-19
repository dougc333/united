"""Activities for GPU jobs that run off this machine: RunPod pods (created and terminated through the RunPod REST API) and Colab runtimes
(no API: the workflow only watches a runtime you start yourself). Both are monitored the same way, through a small progress JSON the job
keeps writing: {"done": int, "total": int, "errors": int, "finished": bool}.  Read from gs://... (gcloud), http(s)://... or a local path.

RunPod calls are a thin client over https://rest.runpod.io/v1 (Bearer $RUNPOD_API_KEY). The request and response field names below follow
RunPod's documented pod API but were written without a live account: check them against a real create/terminate before trusting a long run.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import requests
from temporalio import activity
from temporalio.exceptions import ApplicationError

RUNPOD_API = os.environ.get("RUNPOD_API_URL", "https://rest.runpod.io/v1")


def colab_commands(bucket: str, nservers: int, threads: int, html_only: bool) -> str:
    """What to paste into the Colab terminal (after `from google.colab import auth; auth.authenticate_user()` in a notebook cell)."""
    return (f"gcloud storage cp {bucket}/bootstrap_pages.sh /content/ && "
            f"NSERVERS={nservers} THREADS={threads} HTML_ONLY={1 if html_only else 0} bash /content/bootstrap_pages.sh")


def _headers() -> dict:
    key = os.environ.get("RUNPOD_API_KEY")
    if not key:
        raise ApplicationError("RUNPOD_API_KEY is not set in the worker's environment", non_retryable=True)
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _rp(method: str, path: str, **kw):
    r = requests.request(method, RUNPOD_API + path, headers=_headers(), timeout=60, **kw)
    if r.status_code in (400, 401, 403, 404, 422):
        raise ApplicationError(f"RunPod {method} {path}: {r.status_code} {r.text[:200]}", non_retryable=True)
    r.raise_for_status()
    return r.json() if r.content else {}


def _pods(listing) -> list[dict]:
    return listing if isinstance(listing, list) else (listing or {}).get("pods", [])


@activity.defn
def runpod_create(spec: dict) -> dict:
    """spec: name, image, gpu_types [str], gpu_count, container_disk_gb, volume_gb, env {}, start_cmd [str] (optional), ports [str] (optional).
    NOT retried by the workflow (a retry after a lost response would start a second pod); `runpod_terminate` finds the pod by name."""
    body = {"name": spec["name"], "imageName": spec["image"], "gpuTypeIds": spec["gpu_types"], "gpuCount": spec.get("gpu_count", 1),
            "containerDiskInGb": spec.get("container_disk_gb", 50), "volumeInGb": spec.get("volume_gb", 0),
            "env": spec.get("env", {}), "ports": spec.get("ports", []), "cloudType": spec.get("cloud_type", "SECURE")}
    if spec.get("start_cmd"):
        body["dockerStartCmd"] = spec["start_cmd"]
    pod = _rp("POST", "/pods", json=body)
    return {"id": pod["id"], "cost_per_hr": pod.get("costPerHr")}


@activity.defn
def runpod_terminate(name: str, pod_id: str | None = None) -> dict:
    """Delete the pod by id, and any other pod with this name (covers a create whose response was lost). Safe to call twice."""
    ids = {pod_id} if pod_id else set()
    ids |= {p["id"] for p in _pods(_rp("GET", "/pods")) if p.get("name") == name}
    gone = []
    for i in sorted(ids):
        try:
            _rp("DELETE", f"/pods/{i}")
            gone.append(i)
        except ApplicationError as e:          # already gone
            if "404" not in str(e):
                raise
    return {"terminated": gone}


@activity.defn
def read_progress(uri: str) -> dict:
    """The job's progress JSON, or {} if it is not there yet."""
    try:
        if uri.startswith("gs://"):
            p = subprocess.run(["gcloud", "storage", "cat", uri], capture_output=True, text=True, timeout=120)
            return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else {}
        if uri.startswith(("http://", "https://")):
            r = requests.get(uri, timeout=30)
            return r.json() if r.ok else {}
        f = Path(uri)
        return json.loads(f.read_text()) if f.is_file() else {}
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return {}

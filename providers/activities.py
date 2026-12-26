"""Temporal activities: thin wrappers around steps.py."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from temporalio import activity

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402


def beater():
    last = [0.0]

    def beat(*info):
        if time.time() - last[0] > 5:
            last[0] = time.time()
            activity.heartbeat(*info)
    return beat


@activity.defn
def providers_plan(source: str, only: list[str]) -> list[str]:
    return steps.paths(source, only)


@activity.defn
def providers_group(paths: list[str]) -> list[dict]:
    beat, out = beater(), []
    for p in paths:
        out += steps.group_documents([p])
        beat(p)
    return out


@activity.defn
def providers_read(run: str, path: str, layout: str, per_doc: int) -> dict:
    return steps.read_document(run, path, layout, per_doc, beater())


@activity.defn
def providers_layouts(run: str) -> list[dict]:
    """The layouts found in an earlier run; "read" tells which documents have rows."""
    groups = json.loads((steps.OUT / run / "layouts.json").read_text())
    return [g | {"read": steps.file_of(run, g["path"]).exists()} for g in groups]


@activity.defn
def providers_repair(run: str, path: str, layout: str) -> dict:
    return steps.repair_document(run, path, layout, beater())


@activity.defn
def providers_check(run: str, layouts: list[dict], read: list[str]) -> dict:
    folder = steps.OUT / run
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "layouts.json").write_text(json.dumps(layouts, indent=1))
    return steps.check_run(run, layouts, read)


@activity.defn
def providers_merge(run: str) -> dict:
    return steps.merge_run(run)


ALL = [providers_plan, providers_group, providers_read, providers_layouts, providers_repair, providers_check, providers_merge]

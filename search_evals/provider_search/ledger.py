"""An append-only record of every run: results/ledger.jsonl, one JSON object per line.

A run has two lines: `plan` is written before anything is measured (what changes, the expected gain), `result` after it, also for a failed or dropped run.
Each line holds the hash of the line before it, so an edited or deleted line shows in `check`. Lines cut from the end, or a file rewritten as a whole, only show against a copy.
Mistakes are corrected with a new line."""
from __future__ import annotations

import fcntl
import hashlib
import json
from datetime import datetime
from pathlib import Path

START = "0" * 64


class Broken(ValueError):
    pass


def _hash(line: str) -> str:
    return hashlib.sha256(line.encode()).hexdigest()


def _check(lines: list[str]) -> list[dict]:
    before, out = START, []
    for n, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
        except ValueError:
            raise Broken(f"line {n} is not complete") from None
        if entry.get("before") != before:
            raise Broken(f"line {n} doesn't follow line {n - 1}: a line was edited, removed or added")
        before = _hash(line)
        out.append(entry)
    return out


def read(path: Path) -> list[dict]:
    """All lines, checked."""
    return _check(path.read_text().splitlines()) if path.exists() else []


def add(path: Path, entry: dict) -> dict:
    """Adds one line. A plan without a run number gets the next one."""
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        lines = f.read().splitlines()
        old = _check(lines)
        run = entry.get("run") or max((e["run"] for e in old if e.get("run")), default=0) + 1
        entry = {"run": run, "at": datetime.now().astimezone().isoformat(timespec="seconds"), **{k: v for k, v in entry.items() if k != "run"}, "before": _hash(lines[-1]) if lines else START}
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry

"""Models. Plan uses the Claude login (the plan), never an API key. ScriptedLM replays replies for tests. Cached keeps every reply on disk.
"""
import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path


class PlanUsed(RuntimeError):
    """The allowed share of the plan is used up, or an API key would have been used."""


class NotLive(RuntimeError):
    """A reply that isn't saved was needed in a run without --live."""


class ScriptedLM:
    """Replays replies in order. A reply may be a function of (system, content)."""

    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, system, content):
        self.seen.append((system, content))
        if not self.replies:
            raise AssertionError("more calls than scripted replies")
        r = self.replies.pop(0)
        return r(system, content) if callable(r) else r


class Plan:
    """The state of the allowance, shared by all models of a run."""

    def __init__(self, stop_at=0.80, folder=None):
        self.stop_at, self.stop, self.first, self.used, self.week = stop_at, "", None, 0.0, 0.0
        self.lock, self.cwd, self.rows = threading.Lock(), tempfile.mkdtemp(), []
        self.ledger = Path(folder) / "ledger.jsonl" if folder else None

    def model(self, name):
        return lambda system, content: self.ask(name, system, content)

    def ask(self, model, system, content):
        env = {k: os.environ[k] for k in ("HOME", "PATH", "USER") if k in os.environ} | {"TERM": "dumb"}  # no API key
        why = ""
        for attempt in range(3):
            if self.stop:
                raise PlanUsed(self.stop)
            t0 = time.time()
            r = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
                                "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"],
                               input=json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n", capture_output=True, text=True, env=env, cwd=self.cwd, timeout=900)
            text = self.read(r.stdout, model, time.time() - t0)
            if text:
                return text
            why = r.stderr[-300:]
            time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"no reply: {why}")

    def read(self, output, model, seconds):
        text, row = "", {"model": model, "answered": "", "in": 0, "cached": 0, "out": 0, "seconds": round(seconds, 1)}
        with self.lock:
            for line in output.splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                kind = e.get("type")
                if kind == "system" and e.get("apiKeySource", "none") != "none":
                    self.stop = "an API key would have been used"
                    raise PlanUsed(self.stop)
                if kind == "rate_limit_event":
                    i = e["rate_limit_info"]
                    w = i.get("unifiedWindows") or {}
                    now, week = [(w.get(k) or {}).get("utilization") or 0 for k in ("five_hour", "seven_day")]
                    self.first = now if self.first is None else self.first
                    self.used, self.week = max(self.used, now), max(self.week, week)
                    if self.used >= self.stop_at or self.week >= self.stop_at or i.get("status") == "rejected":
                        self.stop = f"{self.used:.0%} of the 5-hour allowance and {self.week:.0%} of the week's is used"
                if kind == "assistant" and (e.get("message") or {}).get("model"):
                    row["answered"] = e["message"]["model"]
                if kind == "result":
                    u = e.get("usage") or {}
                    row["out"] += u.get("output_tokens") or 0
                    row["cached"] += u.get("cache_read_input_tokens") or 0
                    row["in"] += sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens"))
                    text = "" if e.get("is_error") else e.get("result") or ""
            row.update(used=self.used, week=self.week)
            self.rows.append(row)
            if self.ledger:
                with open(self.ledger, "a") as f:
                    f.write(json.dumps(row) + "\n")
        return text


class Cached:
    """Every reply is saved under what was asked and how often it was asked before in this page's run, so a stopped page gets back to the same
    point for free, and a second judging of the same HTML is still a new one. Without a live model only saved replies are used."""

    def __init__(self, folder, name, live=None):
        self.folder, self.name, self.live, self.asked = Path(folder), name, live, {}
        self.folder.mkdir(parents=True, exist_ok=True)

    def __call__(self, system, content):
        key = hashlib.sha256(json.dumps([self.name, system, content], sort_keys=True).encode()).hexdigest()[:32]
        n = self.asked[key] = self.asked.get(key, 0) + 1
        f = self.folder / f"{key}-{n}.json"
        if f.exists():
            return json.loads(f.read_text())["reply"]
        if self.live is None:
            raise NotLive(f"{self.name}: no saved reply; start with --live")
        reply = self.live(system, content)
        part = f.with_suffix(f".{os.getpid()}-{threading.get_ident()}.part")
        part.write_text(json.dumps({"model": self.name, "reply": reply}, ensure_ascii=False))
        part.replace(f)
        return reply

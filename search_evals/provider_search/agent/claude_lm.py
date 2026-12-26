"""Claude through the Claude Code login, so it counts against the plan and never costs API money. One call is one new conversation without tools.

Stops for good at STOP_AT of the 5-hour or the weekly allowance. After the way plan_united/src/opus_run.py calls it."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time

STOP_AT = 0.80


class PlanUsed(RuntimeError):
    pass


def written(messages: list[dict]) -> str:
    """The conversation as text, because a new conversation can only start with one user message."""
    turns = "\n\n".join(f"<{m['role']}>\n{m['content']}\n</{m['role']}>" for m in messages)
    return f"The conversation so far. Tool results come as user turns.\n\n{turns}\n\nWrite only your next reply as the assistant, without tags around it."


class ClaudeLM:
    def __init__(self, model: str):
        self.model, self.cwd, self.lock = model, tempfile.mkdtemp(), threading.Lock()
        self.stop, self.used, self.week, self.first = "", 0.0, 0.0, None
        self.spent = {"calls": 0, "in": 0, "cached": 0, "out": 0}
        self.answered: set[str] = set()

    def __call__(self, messages: list[dict]) -> str:
        system, rest = messages[0]["content"], messages[1:]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "USER") if k in os.environ} | {"TERM": "dumb"}       # no API key
        content = json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": written(rest)}]}}) + "\n"
        why = ""
        for attempt in range(3):
            if self.stop:
                raise PlanUsed(self.stop)
            r = subprocess.run(["claude", "-p", "--model", self.model, "--tools", "", "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
                                "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"], input=content, capture_output=True, text=True, env=env, cwd=self.cwd, timeout=600)
            text, why = self.read(r.stdout), r.stderr[-300:]
            if text:
                return text
            time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"no reply: {why}")

    def read(self, output: str) -> str:
        text = ""
        with self.lock:
            for line in output.splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("type") == "system" and e.get("apiKeySource", "none") != "none":
                    self.stop = "an API key would have been used"
                    raise PlanUsed(self.stop)
                if e.get("type") == "rate_limit_event":
                    i = e["rate_limit_info"]
                    w = i.get("unifiedWindows") or {}
                    now, week = [(w.get(k) or {}).get("utilization") or 0 for k in ("five_hour", "seven_day")]
                    self.first = now if self.first is None else self.first
                    self.used, self.week = max(self.used, now), max(self.week, week)
                    if self.used >= STOP_AT or self.week >= STOP_AT or i.get("status") == "rejected":
                        self.stop = f"{self.used:.0%} of the 5-hour allowance and {self.week:.0%} of the week's is used"
                if e.get("type") == "assistant" and (e.get("message") or {}).get("model"):
                    self.answered.add(e["message"]["model"])
                if e.get("type") == "result":
                    u = e.get("usage") or {}
                    self.spent["calls"] += 1
                    self.spent["out"] += u.get("output_tokens") or 0
                    self.spent["cached"] += u.get("cache_read_input_tokens") or 0
                    self.spent["in"] += sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens"))
                    text = "" if e.get("is_error") else e.get("result") or ""
        return text

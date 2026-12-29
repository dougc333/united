"""Runs agent_ui/server.py in a container. Nothing in agent_ui or search_evals is changed; this file only sets it up:

- the search index is named by AGENT_INDEX. On the Mac it is found by file dates, which change when files are copied
- it listens on all addresses, and still refuses any Host that isn't in ALLOWED_HOSTS
- with MODEL_URL (and MODEL_KEY, if it asks for one), a real model can be chosen in the chat
- /healthz, /readyz and /metrics, and one JSON log line for each request. Questions and answers are never logged

Try it on the Mac, where AGENT_INDEX isn't needed:  PORT=8542 bin/py deploy/agent/serve.py"""
from __future__ import annotations

import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "agent_ui"), str(ROOT / "search_evals")]
sys.dont_write_bytecode = True

import provider_search.data as data  # noqa: E402

INDEX = data.RUNS / os.environ["AGENT_INDEX"] if os.environ.get("AGENT_INDEX") else data.index_path()
data.index_path = lambda *_: INDEX                 # before server.py and the search import it by name

import server  # noqa: E402
from provider_search.agent.lm import OutputTruncated  # noqa: E402
from provider_search.agent.protocol import format_call  # noqa: E402

PLATFORM = os.environ.get("PLATFORM", "local")     # k8s or substrate: the one label that tells the two apart in logs and metrics
server.OWN |= {h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()}
ROUTES = {"/api/setup", "/api/chat", "/api/page", "/api/picture", "/api/evals", "/api/climbing", "/api/measure"}
BUCKETS = (.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 30)
READY = threading.Event()


def log(severity: str, message: str, **more) -> None:
    print(json.dumps({"severity": severity, "message": message, "platform": PLATFORM, **more}), flush=True)


def in_our_format(message: dict) -> str:
    """Some models, such as gpt-oss, mean a tool call but write it in their own way: as vLLM's tool_calls, or as the bare JSON without its marks.
    That is put into the form of protocol.py. What is asked and answered stays the same, and the agent still checks every call."""
    text = (message.get("content") or "").strip()
    if "<TOOL_CALL>" in text:
        return text
    try:
        if calls := message.get("tool_calls"):
            f = calls[0]["function"]
            return format_call(f["name"].split(".")[-1], json.loads(f["arguments"]), text)
        x = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text))
    except (ValueError, KeyError, TypeError):
        return text
    if isinstance(x, dict) and isinstance(x.get("name"), str) and isinstance(x.get("args"), dict):
        return format_call(x["name"], x["args"])
    if isinstance(x, dict) and x.get("status") in ("found", "not_found", "unclear") and isinstance(x.get("text"), str):
        return format_call("answer", x)
    return text


class Model:
    """A model behind an OpenAI-style address, such as the one of ../model/colab_cell.py. The agent's tool calls are plain text in the reply."""
    def __call__(self, messages: list[dict]) -> str:
        body = json.dumps({"model": "agent-model", "messages": messages, "temperature": 0, "max_tokens": 4000, "stop": ["</TOOL_CALL>"], "chat_template_kwargs": {"enable_thinking": False}}).encode()
        # Cloudflare refuses Python's usual User-Agent
        head = {"Content-Type": "application/json", "User-Agent": "united-agent", "Authorization": f"Bearer {os.environ.get('MODEL_KEY', '')}"}
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(os.environ["MODEL_URL"].rstrip("/") + "/v1/chat/completions", body, head), timeout=100) as r:
                    choice = json.load(r)["choices"][0]
                text = in_our_format(choice["message"])
                if "<TOOL_CALL>" in text and "</TOOL_CALL>" not in text:
                    text = text + "</TOOL_CALL>"
                if choice.get("finish_reason") == "length" or not text:
                    raise OutputTruncated(text)      # the agent then asks once more
                return text
            except urllib.error.HTTPError as e:
                if e.code < 500 and e.code != 429 or attempt == 2:
                    raise RuntimeError(f"the model's server answered {e.code}") from None
            except OSError:
                if attempt == 2:
                    raise RuntimeError("the model's server can't be reached") from None
            time.sleep(2 * (attempt + 1))


if os.environ.get("MODEL_URL"):                    # without it nothing changes: only the fixed rules can be chosen
    server.MODELS["agent-model"] = {"name": os.environ.get("MODEL_NAME", "Model on our GPU"), "make": Model, "real": True, "about": "An open model on our own GPU."}


class Metrics:
    def __init__(self):
        self.lock, self.requests, self.buckets, self.sums, self.turns, self.busy = threading.Lock(), Counter(), Counter(), Counter(), Counter(), 0

    def request(self, route: str, status: int, seconds: float) -> None:
        with self.lock:
            self.requests[route, status] += 1
            self.sums[route] += seconds
            for b in BUCKETS:
                self.buckets[route, b] += seconds <= b

    def text(self) -> str:
        p, out = f'platform="{PLATFORM}"', []
        with self.lock:
            out += ["# TYPE agent_requests_total counter", *(f'agent_requests_total{{{p},route="{r}",status="{s}"}} {n}' for (r, s), n in sorted(self.requests.items()))]
            out += ["# TYPE agent_request_seconds histogram"]
            for r in sorted(self.sums):
                n = sum(v for (route, _), v in self.requests.items() if route == r)
                out += [f'agent_request_seconds_bucket{{{p},route="{r}",le="{b}"}} {self.buckets[r, b]}' for b in BUCKETS]
                out += [f'agent_request_seconds_bucket{{{p},route="{r}",le="+Inf"}} {n}', f'agent_request_seconds_sum{{{p},route="{r}"}} {self.sums[r]:.6f}', f'agent_request_seconds_count{{{p},route="{r}"}} {n}']
            out += ["# TYPE agent_turns_total counter", *(f'agent_turns_total{{{p},result="{k}"}} {n}' for k, n in sorted(self.turns.items()))]
            out += ["# TYPE agent_requests_in_flight gauge", f"agent_requests_in_flight{{{p}}} {self.busy}", "# TYPE agent_sessions gauge", f"agent_sessions{{{p}}} {len(server.CHATS)}"]
        return "\n".join(out) + "\n"


METRICS = Metrics()


def watched(talk):
    """A question can fail after the answer has begun with status 200, so the result is counted on its own."""
    def new(x: dict):
        events = talk(x)

        def each():
            for e in events:
                if e["type"] in ("end", "failed"):
                    METRICS.turns[e.get("status", "failed")] += 1
                    if e["type"] == "failed":
                        log("ERROR", "question failed", event="turn", error=str(e.get("content", "")).split(":")[0])
                yield e
        return each()
    return new


def no_measuring(version: str):
    raise ValueError("Measuring is switched off in the cluster: it would slow down everybody else.")


def with_pdf(checked):
    """The PDFs are 2 GB, so they are only in the image when it was built with WITH_PDFS=1."""
    def new(q: dict):
        path, page = checked(q)
        if not (ROOT / path).exists():
            raise ValueError("The PDF pages are not part of this image. Build it with WITH_PDFS=1.")
        return path, page
    return new


server.talk, server.measure, server.checked = watched(server.talk), no_measuring, with_pdf(server.checked)


class Handler(server.H):
    status = 0

    def send_response(self, code, message=None):
        self.status = code
        super().send_response(code, message)

    def answer(self, do):
        path = self.path.partition("?")[0]
        if path == "/healthz":
            return self.send({"ok": True})
        if path == "/readyz":
            return self.send({"ready": READY.is_set()}, code=200 if READY.is_set() else 503)
        if path == "/metrics":
            return self.send(METRICS.text().encode(), "text/plain; version=0.0.4")
        start, route = time.perf_counter(), path if path in ROUTES else "other"
        with METRICS.lock:
            METRICS.busy += 1
        try:
            super().answer(do)
        finally:
            seconds = time.perf_counter() - start
            with METRICS.lock:
                METRICS.busy -= 1
            METRICS.request(route, self.status, seconds)
            log("ERROR" if self.status >= 500 else "INFO", "request", event="request", route=route, status=self.status, ms=round(1000 * seconds, 1))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def main() -> None:
    start = time.perf_counter()
    web = Server(("0.0.0.0", server.PORT), Handler)
    # Process 1 in a container ignores SIGTERM unless it is handled. shutdown() must not run in the thread that serves.
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=web.shutdown).start())
    threading.Thread(target=warm, args=(start,), daemon=True).start()
    web.serve_forever()
    log("INFO", "stopped", event="stop")


def warm(start: float) -> None:
    """The first count over the index takes seconds. Done before "ready", so no visitor waits for it, and on Substrate it is part of the first snapshot."""
    try:
        path, _ = server.newest()
        if path != INDEX:
            raise FileNotFoundError(f"{INDEX.name} is not in this image")
        found = server.totals(path)
    except Exception as e:  # noqa: BLE001
        log("CRITICAL", f"not ready: {type(e).__name__}: {e}", event="start")
        os._exit(1)
    READY.set()
    log("INFO", "ready", event="start", index=INDEX.stem, seconds=round(time.perf_counter() - start, 2), entries=found["entries"])


if __name__ == "__main__":
    main()

"""Stands in for vLLM on the Mac: the rules of provider_search/agent/rules.py answer behind the same web address. Some replies fail on purpose.   python fake_server.py <old|new folder> <port>"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from provider_search.agent.rules import Rules  # noqa: E402

n, lock, seen = [0], threading.Lock(), {}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def give(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code), self.send_header("Content-Length", str(len(b))), self.end_headers(), self.wfile.write(b)

    def do_GET(self): self.give(200, {})

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with lock:
            n[0] += 1
            i = n[0]
        if i % 40 == 7:
            return self.give(500, {"error": "on purpose"})
        cut = i % 60 == 11
        text = "" if cut else Rules()(q["messages"])
        self.give(200, {"choices": [{"message": {"content": text, "reasoning": "hm"}, "finish_reason": "length" if cut else "stop"}], "usage": {"prompt_tokens": 100, "completion_tokens": 20, "prompt_tokens_details": None}})


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), H).serve_forever()

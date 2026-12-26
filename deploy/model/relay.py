"""Runs in the cluster. The agents call http://model.united-model.svc.cluster.local:8000, and this passes the question on to the model wherever it is now.
So the agents never hold the key, and a new tunnel address changes only the Secret that this reads."""
import os
import signal
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

URL, KEY = os.environ["MODEL_URL"].rstrip("/"), os.environ["MODEL_KEY"]


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def give(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.give(200 if self.path == "/healthz" else 404, b"{}")

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.give(404, b'{"error": "not found"}')
        body = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2_000_000))
        # Cloudflare refuses Python's usual User-Agent
        r = urllib.request.Request(URL + self.path, body, {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}", "User-Agent": "united-agent"})
        try:
            with urllib.request.urlopen(r, timeout=100) as a:
                self.give(200, a.read())
        except urllib.error.HTTPError as e:
            print(f"the model answered {e.code}", flush=True)
            self.give(e.code, b'{"error": "the model answered with an error"}')
        except OSError as e:
            print(f"the model can't be reached: {type(e).__name__}", flush=True)
            self.give(503, b'{"error": "the model can\'t be reached"}')


if __name__ == "__main__":
    web = ThreadingHTTPServer(("0.0.0.0", 8000), Relay)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=web.shutdown).start())
    web.serve_forever()

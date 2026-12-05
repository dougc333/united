"""Serve the group review UI and save page approvals to disk.

    python src/serve_review.py [PORT]    # default 8799
"""
from __future__ import annotations

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[2] / "src"
if str(ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC))

import harness_text as ht
import qc
from review_diagnostics import handle_get as handle_diag_get, handle_post as handle_diag_post

STEMS = {Path(r).stem for r in ht.files()}
MAX_BODY = 1_000_000


class ReviewHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, code: int, payload: object) -> None:
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if handle_diag_get(self, ht, qc, STEMS):
            return
        if self.path.split("?", 1)[0] == "/api/approvals":
            pages = {s: qc.load_approval(s)["pages"] for s in sorted(STEMS)}
            self._send_json(200, {s: p for s, p in pages.items() if p})
            return
        super().do_GET()

    def do_POST(self) -> None:
        if handle_diag_post(self, ht, qc, STEMS):
            return
        if not self.path.startswith("/api/approvals/"):
            self._send_json(404, {"error": "not found"})
            return
        stem = self.path[len("/api/approvals/"):].split("?", 1)[0]
        if stem not in STEMS:
            self._send_json(404, {"error": "unknown document"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._send_json(413, {"error": "too large"})
            return
        try:
            pages = json.loads(self.rfile.read(length))["pages"]
            base = json.loads(qc.BASE_CACHE.read_text())
            doc = next(d for d in base["documents"] if d["document_id"] == stem)
            rec = qc.save_approval(stem, pages, doc, base["harness"])
            summary = qc.refresh()["summary"]
        except Exception as exc:
            self._send_json(400, {"error": f"{type(exc).__name__}: {exc}"})
            return
        self._send_json(200, {"saved": stem, "pages": len(rec["pages"]), "summary": summary})

    def log_message(self, fmt: str, *args) -> None:
        if self.command == "POST":
            sys.stderr.write("save " + (fmt % args) + "\n")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    if not qc.BASE_CACHE.exists():
        sys.exit("run `python src/qc.py build` first (it creates out/qc-base.json)")
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(ReviewHandler, directory=str(ht.BASE)))
    print(f"serving {ht.BASE} at http://127.0.0.1:{port}/src/review.html  (Ctrl-C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()

"""Serve the review page and save approvals to disk.

    python src/serve_review.py [PORT]        # default 8778; then open http://127.0.0.1:8778/src/review.html

Opened this way, the review page loads approvals and error flags from approvals/ and flags/ and writes every change back
(plus qc-result.json). Opened as a plain file it cannot write files; approvals then stay in that browser until
you use Export approvals and `python src/qc.py ingest <export.json>`.

Binds to 127.0.0.1 only. Writes are limited to approvals/*.approval.json, flags/*.flags.json and qc-result.json.
"""
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[2] / "src"
if str(ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC))
from review_diagnostics import handle_get as handle_diagnostic_get, handle_post as handle_diagnostic_post

import harness_text as ht
import qc

STEMS = {ht.doc_id(ht.ROOT / r) for r in ht.files()}
MAX_BODY = 1_000_000


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code: int, obj) -> None:
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if handle_diagnostic_get(self, ht, qc, STEMS):
            return
        if self.path.split("?")[0] == "/api/flags":
            out = {s: qc.load_flags(s) for s in sorted(STEMS)}
            return self._json(200, {s: f for s, f in out.items() if f})
        if self.path.split("?")[0] == "/api/approvals":
            out = {s: qc.load_approval(s)["pages"] for s in sorted(STEMS)}
            return self._json(200, {s: p for s, p in out.items() if p})
        return super().do_GET()

    def do_POST(self):
        if handle_diagnostic_post(self, ht, qc, STEMS):
            return
        prefix, kind = "/api/approvals/", "approvals"
        if self.path.startswith("/api/flags/"):
            prefix, kind = "/api/flags/", "flags"
        if not self.path.startswith(prefix):
            return self._json(404, {"error": "not found"})
        stem = self.path[len(prefix):].split("?")[0]
        if stem not in STEMS:
            return self._json(404, {"error": "unknown document"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json(413, {"error": "too large"})
        try:
            body = json.loads(self.rfile.read(n))
            base = json.loads(qc.BASE_CACHE.read_text())
            doc = next(d for d in base["documents"] if d["document_id"] == stem)
            if kind == "flags":
                rec = qc.save_flags(stem, body["flags"], doc, base["harness"])
                rec = {"pages": rec["flags"]}
            else:
                rec = qc.save_approval(stem, body["pages"], doc, base["harness"])
            summary = qc.refresh()["summary"]
        except Exception as e:  # noqa: BLE001
            return self._json(400, {"error": f"{type(e).__name__}: {e}"})
        return self._json(200, {"saved": stem, "pages": len(rec["pages"]), "summary": summary})

    def log_message(self, fmt, *args):      # one short line per request, quiet for static files
        if self.command == "POST":
            sys.stderr.write("save " + (fmt % args) + "\n")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8778
    if not qc.BASE_CACHE.exists():
        sys.exit("run `python src/qc.py build` first (it creates out/qc-base.json)")
    srv = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ht.BASE)))
    print(f"serving {ht.BASE} at http://127.0.0.1:{port}/src/review.html  (Ctrl-C to stop)")
    srv.serve_forever()


if __name__ == "__main__":
    main()

"""The group review pages, served in this process under /g/<group-folder>/ (no per-group server or port).

Each group keeps its own src/harness_text.py and src/qc.py, which work on the folder they sit in, so they are loaded once per group
under group-specific module names. The routes are those the groups' src/serve_review.py had: the diagnostics and approval routes of
src/review_diagnostics.py, GET api/approvals, and the group folder's files.
"""
from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

import review_diagnostics

GROUP = re.compile(r"^group-(\d+)-[\w\-]+$")
API_URL = re.compile(r"""(['"`])/api/""")          # review.html calls absolute /api/... URLs
NO_STORE = {"Cache-Control": "no-store"}


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class _Handler:
    """The parts of an http.server request handler that review_diagnostics uses."""

    def __init__(self, path: str, body: bytes = b""):
        self.path, self.headers = path, {"Content-Length": str(len(body))}
        self.rfile, self.wfile = io.BytesIO(body), io.BytesIO()
        self.status, self.sent = 200, {}

    def send_response(self, code: int) -> None:
        self.status = code

    def send_header(self, key: str, value: str) -> None:
        self.sent[key] = value

    def end_headers(self) -> None:
        pass


class GroupReviews:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._loaded: dict[str, tuple] = {}
        self._load_lock = threading.Lock()
        self._pdf_lock = threading.Lock()          # PyMuPDF is not thread-safe

    def modules(self, name: str):
        """(harness_text, qc, document stems) of one group."""
        directory = self.root / name
        if not GROUP.match(name) or not (directory / "src" / "qc.py").is_file():
            raise HTTPException(404, "unknown group")
        with self._load_lock:
            if name not in self._loaded:
                if not (directory / "out" / "qc-base.json").exists():
                    raise HTTPException(503, f"{name} has no out/qc-base.json yet: run `python src/qc.py build` in that folder")
                key = re.sub(r"\W", "_", f"{self.root}/{name}")
                ht = _module(f"{key}_harness_text", directory / "src" / "harness_text.py")
                previous = sys.modules.get("harness_text")
                sys.modules["harness_text"] = ht    # qc.py does `import harness_text`: give it this group's
                try:
                    qc = _module(f"{key}_qc", directory / "src" / "qc.py")
                finally:
                    if previous is None:
                        sys.modules.pop("harness_text", None)
                    else:
                        sys.modules["harness_text"] = previous
                self._loaded[name] = (ht, qc, {Path(r).stem for r in ht.files()})
        return self._loaded[name]

    def handle(self, name: str, rest: str, method: str, body: bytes = b"") -> Response:
        ht, qc, stems = self.modules(name)
        handler = _Handler("/" + rest, body)
        if method == "POST":
            if not review_diagnostics.handle_post(handler, ht, qc, stems):
                return self._json(404, {"error": "not found"})
            return self._captured(name, handler)
        with self._pdf_lock:
            handled = review_diagnostics.handle_get(handler, ht, qc, stems)
        if handled:
            return self._captured(name, handler)
        if rest == "api/approvals":
            pages = {s: qc.load_approval(s)["pages"] for s in sorted(stems)}
            return self._json(200, {s: p for s, p in pages.items() if p})
        return self._file(name, rest)

    def _json(self, status: int, payload: object) -> Response:
        return Response(json.dumps(payload), status_code=status, media_type="application/json", headers=NO_STORE)

    def _rewrite(self, name: str, text: str) -> bytes:
        return API_URL.sub(lambda m: f"{m.group(1)}/g/{name}/api/", text).encode()

    def _captured(self, name: str, handler: _Handler) -> Response:
        content, ctype = handler.wfile.getvalue(), handler.sent.get("Content-Type", "")
        if "html" in ctype or "javascript" in ctype:
            content = self._rewrite(name, content.decode())
        headers = {k: v for k, v in handler.sent.items() if k != "Content-Length"}
        return Response(content, status_code=handler.status, headers=headers)

    def _file(self, name: str, rest: str) -> Response:
        directory = (self.root / name).resolve()
        path = (directory / unquote(rest)).resolve()
        if not path.is_relative_to(directory) or not path.is_file():
            raise HTTPException(404, "not found")
        if path.suffix.lower() in (".html", ".js"):
            media = "text/html" if path.suffix.lower() == ".html" else "text/javascript"
            return Response(self._rewrite(name, path.read_text(errors="replace")), media_type=media, headers=NO_STORE)
        return FileResponse(path, headers=NO_STORE)


def register(app: FastAPI, root: Path) -> GroupReviews:
    reviews = GroupReviews(root)

    @app.api_route("/g/{name}/{rest:path}", methods=["GET", "POST"])
    async def group_app(name: str, rest: str, request: Request):
        body = await request.body() if request.method == "POST" else b""
        return await run_in_threadpool(reviews.handle, name, rest, request.method, body)

    return reviews

"""The labeling page.   python3 server.py   then open http://127.0.0.1:8797
Every answer is added to labels.jsonl at once; nothing is ever overwritten. The last line for a page counts."""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
HERE = Path(__file__).parent; PAGES = json.loads((HERE / "pages.json").read_text()); BY = {p["id"]: p for p in PAGES}
LABELS = Path(os.environ.get("LABELS", HERE / "labels.jsonl")); PORT = int(os.environ.get("PORT", 8797)); KINDS = {"table", "figure", "both", "text", "picture", "skip", None}; LOCK = threading.Lock()

def current():
    out = {}
    if LABELS.exists():
        for line in LABELS.read_text().splitlines():
            x = json.loads(line); out[x["id"]] = x["label"]
    return {k: v for k, v in out.items() if v}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, kind="application/json", code=200):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400" if kind == "image/jpeg" else "no-store"); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/": return self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/state":  # the rules' own answer is sent only for pages that are already labelled
            got = current(); pages = [dict(id=p["id"], doc=p["rel"], page=p["page"], of=p["of"], label=got.get(p["id"]),
                rules=dict(label=p["label"], why=[r["why"] for r in p["regions"]][:4]) if p["id"] in got else None) for p in PAGES]
            return self.send(json.dumps(pages).encode())
        name = path.removeprefix("/img/")
        if path.startswith("/img/") and name.removesuffix(".jpg").removesuffix("s") in BY: return self.send((HERE / "img" / name).read_bytes(), "image/jpeg")
        self.send(b"not found", "text/plain", 404)
    def do_POST(self):
        host = self.headers.get("Host", "")
        if self.path != "/label" or host.split(":")[0] not in ("127.0.0.1", "localhost") or self.headers.get("Content-Type") != "application/json": return self.send(b"{}", code=403)
        rows = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not all(r["id"] in BY and r["label"] in KINDS for r in rows): return self.send(b"{}", code=400)
        with LOCK, LABELS.open("a") as f:
            for r in rows: f.write(json.dumps(dict(id=r["id"], label=r["label"], how=str(r.get("how", "page"))[:12], at=time.strftime("%Y-%m-%dT%H:%M:%S"), rel=BY[r["id"]]["rel"], page=BY[r["id"]]["page"])) + "\n")
        self.send(json.dumps({r["id"]: dict(label=BY[r["id"]]["label"], why=[x["why"] for x in BY[r["id"]]["regions"]][:4]) for r in rows}).encode())

if __name__ == "__main__":
    print(f"http://127.0.0.1:{PORT}"); ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()

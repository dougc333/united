"""The review page. Run: python3 server.py    then open http://localhost:8521
Needs nothing installed. Only this computer can open it. Reviews are saved to reviews/<set>.json at every click."""
import json, os, re, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA, REVIEWS, JUDGE, PDFS = HERE / "data", HERE / "reviews", HERE / "judge", HERE.parent / "pdfs"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8521
LOCK = threading.Lock()
QUESTIONS = {"words", "numbers", "complete", "order", "levels", "table_grid", "table_cells"}
FILES = {"source.png": "image/png", "before.html": "text/html; charset=utf-8", "after.html": "text/html; charset=utf-8", "nous.html": "text/html; charset=utf-8", "detail.json": "application/json",
         **{f"claude{t}.html": "text/html; charset=utf-8" for t in ("", "-sonnet", "-haiku")}}


def from_note(r):
    """A note that says "remove page" or "remove document" is a choice to leave it out."""
    m = re.fullmatch(r"\s*(?:remove|leave out|delete)\s+(?:this\s+|the\s+)?(?:whole\s+)?(page|document|doc|pdf)\s*[.!]?\s*", r.get("note") or "", re.I)
    return {**r, "note": "", "leave_out": "page" if m[1].lower() == "page" else "document"} if m else r


def reviews(name):
    f = REVIEWS / f"{name}.json"
    return {k: from_note(r) for k, r in json.loads(f.read_text()).items()} if f.exists() else {}


def claude(name):
    """What each Claude model made of the pages it did: {model: {page: {"first", "final" (serious errors), "issues"}}}."""
    out = {}
    for model, tag in (("opus", ""), ("sonnet", "-sonnet"), ("haiku", "-haiku")):
        s, j = HERE / "claude" / (name + tag) / "summary.json", JUDGE / f"{name}-claude{tag}.json"
        if s.exists() and j.exists():
            said = json.loads(j.read_text())
            out[model] = {k: {**v, "issues": [i for i in said.get(k, {}).get("issues", []) if i["check"] != "false"]} for k, v in json.loads(s.read_text()).items()}
    return out


def write(f, what):
    REVIEWS.mkdir(exist_ok=True)
    part = f.with_name(f.name + ".part"); part.write_text(json.dumps(what, ensure_ascii=False, indent=1)); os.replace(part, f)


def write_left_out():
    """reviews/leave_out.json: what not to put in the repository, from all sets. Only a list: no PDF is touched."""
    out = {}
    for f in DATA.glob("*/index.json"):
        r = reviews(f.parent.name)
        for p in json.loads(f.read_text())["pages"]:
            c = r.get(f"{p['document']}/page-{p['page']:03d}", {}); x, why = c.get("leave_out"), c.get("leave_out_reason") or ""
            if x:
                d = out.setdefault(p["rel_path"], {"rel_path": p["rel_path"], "document": p["document"], "whole_document": False, "pages": [], "document_reason": "", "page_reasons": {}})
                if x == "document": d["whole_document"] = True; d["document_reason"] = why or d["document_reason"]
                elif p["page"] not in d["pages"]: d["pages"].append(p["page"])
                if x == "page" and why: d["page_reasons"][str(p["page"])] = why
    write(REVIEWS / "leave_out.json", sorted(out.values(), key=lambda d: d["rel_path"]))


def write_errors(name):
    """reviews/<set>-errors.json: the serious errors to fix. "answer" is yes (the person said so), bulk (accepted all at once),
    added (the person found it) switched (the person pressed Wrong when that button was unclear; counted as an error since)
    or no (the person says it is not an error). Pages that were left out are not in it."""
    f, r, out = JUDGE / f"{name}.json", reviews(name), []
    marks = json.loads(f.read_text()) if f.exists() else {}
    pages = json.loads((DATA / name / "index.json").read_text())["pages"]
    key = lambda p: f"{p['document']}/page-{p['page']:03d}"
    whole = {p["document"] for p in pages if r.get(key(p), {}).get("leave_out") == "document"}
    for p in pages:
        mine, v = r.get(key(p), {}), marks.get(key(p), {})
        if p["document"] in whole or mine.get("leave_out"): continue
        base = {"document": p["document"], "rel_path": p["rel_path"], "page": p["page"], "reader": p.get("reader")}
        for i in v.get("issues", []):
            if i["check"] == "false" or not i.get("serious"): continue
            a = mine.get("marks", {}).get(i["id"])
            answer = "yes" if a == "right" else "no" if a == "wrong" else "switched" if i["id"] in mine.get("switched", []) else "bulk" if i["id"] in mine.get("bulk", []) else ""
            if answer: out.append({**base, "version": v.get("version", "after"), "answer": answer, **{k: i.get(k) for k in ("id", "question", "block", "printed", "shown", "why", "check", "boxes")}})
        for a in mine.get("added", []): out.append({**base, "answer": "added", **a})
    write(REVIEWS / f"{name}-errors.json", out)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, body, kind="application/json", code=200, extra=()):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-cache"), ("X-Content-Type-Options", "nosniff"), *extra): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def ours(self):  # another website open in the browser must not be able to read or write here
        host = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
        return self.headers.get("Host") in host and (self.headers.get("Origin") or "http://" + self.headers["Host"]) in {"http://" + h for h in host}

    def do_GET(self):
        if not self.ours(): return self.send({"error": "not allowed"}, code=403)
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        if path == "/": return self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/sets": return self.send(sorted((f.parent.name for f in DATA.glob("*/index.json")), key=lambda n: (n != "test", n)))
        if path == "/proof": return self.send((HERE / "proof.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/proof":
            f = HERE / "proof/index.json"; return self.send(f.read_bytes()) if f.exists() else self.send({"error": "nothing yet"}, code=404)
        if m := re.fullmatch(r"/proof-page/([A-Za-z0-9._+-]+)/(page-\d+)/(colab|opus)\.html", path):
            f = HERE / "proof" / m[1] / m[2] / f"{m[3]}.html"
            if m[1] not in (".", "..") and f.is_file(): return self.send(f.read_bytes(), "text/html; charset=utf-8", extra=[("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")])
        if path == "/boxes": return self.send((HERE / "boxes.html").read_bytes(), "text/html; charset=utf-8")
        if m := re.fullmatch(r"/api/records/([a-z0-9_-]+)", path):
            f = HERE / "records" / m[1] / "index.json"; return self.send(f.read_bytes()) if f.exists() else self.send({"error": "no records"}, code=404)
        if m := re.fullmatch(r"/api/record/([a-z0-9_-]+)/([A-Za-z0-9._+-]+)/(page-\d+)", path):
            f = HERE / "records" / m[1] / "pages" / m[2] / f"{m[3]}.json"
            return self.send(f.read_bytes()) if m[2] not in (".", "..") and f.is_file() else self.send({"error": "no record"}, code=404)
        if path == "/opus": return self.send((HERE / "bench.html").read_bytes(), "text/html; charset=utf-8")
        if m := re.fullmatch(r"/api/bench/([a-z0-9_-]+)", path):
            f, a = HERE / "bench" / f"{m[1]}.json", REVIEWS / f"opus-{m[1]}.json"
            return self.send({**json.loads(f.read_text()), "answers": json.loads(a.read_text()) if a.exists() else {}}) if f.exists() else self.send({"error": "no such set"}, code=404)
        if m := re.fullmatch(r"/api/set/([a-z0-9_-]+)", path):
            f = DATA / m[1] / "index.json"
            return self.send({**json.loads(f.read_text()), "reviews": reviews(m[1]), "claude": claude(m[1]), "judge": json.loads((JUDGE / f"{m[1]}.json").read_text()) if (JUDGE / f"{m[1]}.json").exists() else {}}) if f.exists() else self.send({"error": "no such set"}, code=404)
        if m := re.fullmatch(r"/data/([a-z0-9_-]+)/([A-Za-z0-9._+-]+)/(page-\d+)/([a-z.-]+)", path):
            f = DATA / m[1] / m[2] / m[3] / m[4]
            if m[4] in FILES and m[2] not in (".", "..") and f.is_file():
                return self.send(f.read_bytes(), FILES[m[4]], extra=[("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")] if m[4].endswith("html") else ())
        if path.startswith("/pdfs/"):
            f = (HERE.parent / path[1:]).resolve()
            if f.is_relative_to(PDFS.resolve()) and f.suffix.lower() == ".pdf" and f.is_file(): return self.send(f.read_bytes(), "application/pdf")
        self.send({"error": "not found"}, code=404)

    def bench(self, b):
        """One answer about the Opus version: reviews/opus-<set>.json."""
        name, row, answer = b["set"], b["id"], b["answer"]; f = HERE / "bench" / f"{name}.json"
        assert re.fullmatch(r"[a-z0-9_-]+", name) and answer in ("opus is right", "opus is wrong", "not an error", "") and any(r["id"] == row for r in json.loads(f.read_text())["rows"])
        with LOCK:
            a = REVIEWS / f"opus-{name}.json"; all_ = json.loads(a.read_text()) if a.exists() else {}
            if answer: all_[row] = {"answer": answer, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            else: all_.pop(row, None)
            write(a, all_)
        return self.send({"ok": True})

    def do_POST(self):
        if not self.ours() or self.headers.get("Content-Type") != "application/json": return self.send({"error": "not allowed"}, code=403)
        try:
            b = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 100_000)))
            if self.path == "/api/bench": return self.bench(b)
            name, key, note = b["set"], b["key"], str(b.get("note") or "")[:5000]
            assert self.path == "/api/review" and re.fullmatch(r"[a-z0-9_-]+", name) and (DATA / name / "index.json").exists() and re.fullmatch(r"[A-Za-z0-9._+-]+/page-\d+", key)
            new = {"note": note.strip()}
            if "marks" in b: new["marks"] = {str(k)[:20]: v for k, v in b["marks"].items() if v in ("right", "wrong")}
            if "added" in b: new["added"] = [{k: str(e.get(k) or "")[:1000] for k in ("id", "question", "block", "shown", "why", "version")} for e in b["added"][:100] if e.get("question") in QUESTIONS]
            if "leave_out" in b: new["leave_out"] = b["leave_out"] if b["leave_out"] in ("page", "document") else ""; new["leave_out_reason"] = "not worth the cost" if new["leave_out"] and b.get("leave_out_reason") == "not worth the cost" else ""
            if b.get("verdict"): new["verdict"] = str(b["verdict"])[:40]  # from a browser tab opened before the marks existed
        except Exception: return self.send({"error": "bad request"}, code=400)
        with LOCK:
            all_ = reviews(name)
            r = from_note({**{"marks": {}, "added": [], "leave_out": ""}, **all_.get(key, {}), **new})
            if any(r.get(k) for k in ("marks", "bulk", "switched", "added", "note", "leave_out", "verdict")): all_[key] = {**r, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            else: all_.pop(key, None)
            write(REVIEWS / f"{name}.json", all_); write_left_out(); write_errors(name)
        return self.send({"ok": True, "review": all_.get(key)})


if __name__ == "__main__":
    try: server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError: sys.exit(f"Port {PORT} is in use. The review page may already be running: open http://localhost:{PORT}\nOr choose another port: python3 server.py 8522")
    with LOCK:
        write_left_out()
        for f in DATA.glob("*/index.json"): write_errors(f.parent.name)
    print(f"Review page: http://localhost:{PORT}   (Ctrl+C stops it)", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass

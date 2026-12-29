"""Review the hard pages before Opus reads them.

    /Users/dc/geha/.venv/bin/python /Users/dc/united/opus_review/server.py      then open http://127.0.0.1:8799

Reads the list of 300 pages, the drafts, the causes and the instructions of plan_united; changes none of them. No model is called.
Writes  answers.json (the present answers), answers.jsonl (every click, in order) and, next to the original
instructions, instructions-to-revise.v2.md, .v3.md and so on. A page without an answer goes to Opus; "keep" keeps the draft and
skips Opus. In answers saved before "keep" existed, why_hard "fine" without an answer means the same: use decision().
"""
import csv, datetime, importlib.util, json, os, re, sqlite3, sys, threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
UNITED = HERE.parent
PORT = int(os.environ.get("REVIEW_PORT", 8799))
ANSWERS, LOG = Path(os.environ.get("REVIEW_DIR", HERE)) / "answers.json", Path(os.environ.get("REVIEW_DIR", HERE)) / "answers.jsonl"
CHOICES = ("opus", "keep", "leave_out", "provider", "figure")  # keep: the draft is the result, Opus doesn't read the page
LOCK, PDF_LOCK = threading.Lock(), threading.Lock()


def plan():
    """plan_united may move into united: look in both places."""
    return next((p for p in (UNITED / "plan_united", UNITED.parent / "plan_united") if (p / "planning").is_dir()), UNITED.parent / "plan_united")


# besides the causes the code knows, what a person may see
MORE = {"order": ("Columns or reading order", "Columns or boxes are read in the wrong order."), "symbols": ("Symbols or icons", "Symbols or icons carry meaning."),
        "colors": ("Colors carry meaning", "Colors, bars or lines say something the words don't."), "fine": ("The draft is fine", "Nothing is wrong with the draft.")}


def labels():
    """The causes in plain words, from plan_united/src/causes.py."""
    spec = importlib.util.spec_from_file_location("causes_labels", plan() / "src/causes.py")
    sys.path.insert(0, str(plan() / "src"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return {**{k: v for k, v in m.LABELS.items() if k != "other"}, **MORE, "other": m.LABELS["other"]}


@lru_cache(1)
def pages(name="opus_sample_300.csv"):
    p = plan()
    kinds = {}
    for line in open(p / "planning/batch2_kinds.tsv", encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if len(c) >= 4: kinds[c[3]] = c[0]
    hard = {(r["rel_path"], r["page"]): r for r in csv.DictReader(open(p / "planning/hard_causes.csv", encoding="utf-8-sig"))}
    out = []
    for r in csv.DictReader(open(p / "planning" / name, encoding="utf-8-sig")):
        h, n = hard[r["rel_path"], r["page"]], int(r["page"])
        out.append({"id": f"{h['document']}--{n}", "rel_path": r["rel_path"], "page": n, "document": h["document"], "name": r["rel_path"].rsplit("/", 1)[-1][:-4], "kind": kinds.get(r["rel_path"], "other"),
                    "causes": h["all"].split("; "), "code": h["why"]})
    return out


def marked(name):
    """Pages in one of the lists that the code writes, read each time because the lists grow."""
    f = plan() / "planning" / name
    return {(r["rel_path"], int(r["page"])): r for r in csv.DictReader(open(f, encoding="utf-8-sig"))} if f.exists() else {}


def decision(a):
    """What happens with a page, from its saved answer."""
    return a.get("answer") or ("keep" if a.get("why_hard") == "fine" else "opus")


def docling_file(p):
    return HERE / "docling" / f"{p['id']}.json"


def by_id(i):
    return next((p for n in ("opus_sample_300.csv", "opus_benefit.csv") if (plan() / "planning" / n).exists() for p in pages(n) if p["id"] == i), None)


@lru_cache(24)
def picture(i, dpi):
    import pymupdf
    p = by_id(i)
    with PDF_LOCK, pymupdf.open(UNITED / p["rel_path"]) as d:
        return d[p["page"] - 1].get_pixmap(dpi=dpi).tobytes("png")


def answers():
    return json.loads(ANSWERS.read_text()) if ANSWERS.exists() else {}


def write(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def versions():
    d = plan() / "planning"
    vs = sorted(((int(m[1]), f) for f in d.glob("instructions-to-revise.v*.md") if (m := re.fullmatch(r"instructions-to-revise\.v(\d+)\.md", f.name))))
    return [(1, d / "instructions-to-revise.md")] + vs


def text_draft(p, old=False):
    f = plan() / "out_batch2" / p["document"] / f"page-{p['page']:03d}" / ("before-rule/page.html" if old else "page.html")
    return f.read_text(encoding="utf-8") if f.exists() else ""


# --- the results after the Opus run
VERDICTS = ANSWERS.with_name("verdicts.json")
SAMPLE373 = HERE / "results_sample_benefit.json"  # the same for the 373 benefit and drug pages
SAMPLE20 = HERE / "results_sample.json"  # drawn once, when the run is finished, by results_sample.py


def out_folder(p):
    """(folder of the finished page, how it was made) or None. Opus's reading if there is one, else the page fixed by code or kept."""
    o = plan() / "out_opus" / p["document"] / f"page-{p['page']:03d}"
    if (o / "check.json").exists() and (o / "blocks.json").exists():
        return o, "opus"
    a = answers().get(p["id"], {})
    if decision(a) == "keep" or (p["rel_path"], p["page"]) in marked("fixed_by_code.csv") and not a.get("answer"):
        return plan() / "out_batch2" / p["document"] / f"page-{p['page']:03d}", "keep" if decision(a) == "keep" else "code"
    return None


def results(name="opus_sample_300.csv", sample_file=SAMPLE20):
    sample = json.loads(sample_file.read_text())["ids"] if sample_file.exists() else []
    out = []
    for p in pages(name):
        got = out_folder(p)
        if not got:
            continue
        folder, how = got
        c, figs = json.loads((folder / "check.json").read_text()), []
        if how == "opus" and (folder / "figures/check.json").exists():
            figs = [{k: x.get(k) for k in ("folder", "title", "kind", "state", "why_state", "box")} for x in json.loads((folder / "figures/check.json").read_text())]
        status = c.get("status") if how == "opus" else ""
        tables = any(b["type"] == "table" for b in json.loads((folder / "blocks.json").read_text()))
        risk = 3 * (status == "needs a person") + 2 * (status == "fixed") + 2 * any(x["state"] == "not converted" for x in figs) + bool(figs) + tables * (how == "opus")
        out.append({"id": p["id"], "name": p["name"], "page": p["page"], "how": how, "status": status, "serious": how == "opus" and any(i.get("serious") and i.get("check") != "false" for i in (c.get("judge") or {}).get("issues", [])), "figures": figs, "sample": p["id"] in sample, "round": 1 if sample_file == SAMPLE20 else 2, "risk": risk})
    order = {i: n for n, i in enumerate(sample)}
    return sorted(out, key=lambda x: (not x["sample"], order.get(x["id"], 0), -x["risk"], x["id"]))


def result_parts(p):
    """Every part with its box, as parts of the page's width and height."""
    import pymupdf
    folder, how = out_folder(p)
    with PDF_LOCK, pymupdf.open(UNITED / p["rel_path"]) as d:
        d.select([p["page"] - 1]); q = d[0]
        if q.rotation: q.remove_rotation()
        w, h = q.rect.width, q.rect.height
    parts = [{"type": b["type"], "text": (b.get("text") or "")[:200], "box": b.get("box")} for b in json.loads((folder / "blocks.json").read_text()) if b["type"] != "watermark"]
    f = folder / "figures/check.json"
    figs = [x["box"] for x in json.loads(f.read_text())] if how == "opus" and f.exists() else []  # what stands in a figure is replaced by it
    parts = [x for x in parts if not (x["box"] and any(g[0] <= (x["box"][0] + x["box"][2]) / 2 <= g[2] and g[1] <= (x["box"][1] + x["box"][3]) / 2 <= g[3] for g in figs))]
    if how == "opus" and f.exists(): parts += [{"type": "figure", "text": x.get("title") or x.get("kind"), "box": x["box"]} for x in json.loads(f.read_text())]
    return [{**x, "box": [round(x["box"][0] / w, 4), round(x["box"][1] / h, 4), round(x["box"][2] / w, 4), round(x["box"][3] / h, 4)] if x["box"] else None} for x in parts]


@lru_cache(24)
def flat_picture(i):
    import pymupdf
    p = by_id(i)
    with PDF_LOCK, pymupdf.open(UNITED / p["rel_path"]) as d:
        d.select([p["page"] - 1])
        if d[0].rotation: d[0].remove_rotation()
        return d[0].get_pixmap(dpi=150).tobytes("png")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, body, kind="application/json", code=200, extra=()):
        body = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind + ("" if kind.startswith("image") else "; charset=utf-8")), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), *extra): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def ours(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self.ours(): return self.send({"error": "wrong address"}, code=403)
        safe = (("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"),)
        if u.path == "/": return self.send((HERE / "index.html").read_text(encoding="utf-8"), "text/html")
        if u.path == "/results": return self.send((HERE / "results.html").read_text(encoding="utf-8"), "text/html")
        if u.path == "/results.json": return self.send({"pages": results() + (results("opus_benefit.csv", SAMPLE373) if (plan() / "planning/opus_benefit.csv").exists() else []), "verdicts": json.loads(VERDICTS.read_text()) if VERDICTS.exists() else {}})
        if u.path == "/pages":
            fixed, fine, partly = marked("fixed_by_code.csv"), marked("probably_fine_checked.csv"), marked("tables_fixed_by_code.csv")
            return self.send({"pages": [{**p, "docling": docling_file(p).exists(), "fixed": (p["rel_path"], p["page"]) in fixed, "fine": (p["rel_path"], p["page"]) in fine, "partly": (p["rel_path"], p["page"]) in partly, "arrows": fixed.get((p["rel_path"], p["page"]), {}).get("rule") == "women"} for p in pages()], "labels": labels(), "answers": answers(), "file": str(ANSWERS)})
        if u.path == "/instructions":
            vs = versions(); n = int(q.get("v", vs[-1][0])); f = dict(vs).get(n)
            return self.send({"v": n, "text": f.read_text(encoding="utf-8"), "path": str(f), "versions": [v for v, _ in vs]}) if f else self.send({"error": "no such version"}, code=404)
        p = by_id(q.get("id", ""))
        if not p: return self.send({"error": "not found"}, code=404)
        if u.path == "/picture": return self.send(picture(p["id"], 200 if q.get("big") else 130), "image/png")
        if u.path == "/draft": return self.send(text_draft(p, bool(q.get("old"))), "text/html", extra=safe)
        if u.path in ("/result", "/parts", "/figure", "/flat"):
            if u.path == "/flat": return self.send(flat_picture(p["id"]), "image/png")
            got = out_folder(p)
            if not got: return self.send({"error": "not finished"}, code=404)
            if u.path == "/parts": return self.send(result_parts(p))
            if u.path == "/result":
                f = next(x for x in (got[0] / "figures/page.html", got[0] / "page.html") if x.exists())
                return self.send(f.read_text(encoding="utf-8").replace("</head>", "<style>div[style*='zoom']{zoom:.7!important}</style></head>", 1), "text/html", extra=safe)
            f = got[0] / "figures" / (q.get("n") if re.fullmatch(r"figure-\d+", q.get("n", "")) else "none") / "figure.html"
            return self.send(f.read_text(encoding="utf-8") if f.exists() else "", "text/html", extra=safe)
        if u.path == "/docling":
            f = docling_file(p)
            return self.send(f.read_text(encoding="utf-8") if f.exists() else {"missing": True})
        self.send({"error": "not found"}, code=404)

    def do_POST(self):
        if not self.ours() or self.headers.get("Origin") not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}") or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "refused"}, code=403)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000: return self.send({"error": "too long"}, code=413)
        d, now = json.loads(self.rfile.read(n)), datetime.datetime.now().isoformat(timespec="seconds")
        with LOCK:
            if self.path == "/answer":
                p, a, cause, note = by_id(d.get("id")), d.get("answer"), d.get("cause"), str(d.get("note") or "").strip()[:5000]
                if not p or a not in (*CHOICES, None) or cause is not None and cause not in labels(): return self.send({"error": "not understood"}, code=400)
                all_ = answers()
                if a or note or cause: all_[p["id"]] = {"rel_path": p["rel_path"], "page": p["page"], "answer": a, "why_hard": cause, "why_hard_by_code": p["causes"][0], "note": note, "at": now}
                else: all_.pop(p["id"], None)
                with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps({"id": p["id"], "answer": a, "why_hard": cause, "note": note, "at": now}, ensure_ascii=False) + "\n")
                write(ANSWERS, json.dumps(all_, ensure_ascii=False, indent=1))
                return self.send({"answers": all_})
            if self.path == "/verdict":
                p, v, note = by_id(d.get("id")), d.get("verdict"), str(d.get("note") or "").strip()[:5000]
                if not p or v not in ("correct", "wrong", None): return self.send({"error": "not understood"}, code=400)
                got, all_ = out_folder(p), json.loads(VERDICTS.read_text()) if VERDICTS.exists() else {}
                one = {"verdict": v, "note": note, "how": got[1] if got else "", "at": now}
                if v or note: all_[p["id"]] = one
                else: all_.pop(p["id"], None)
                with open(VERDICTS.with_suffix(".jsonl"), "a", encoding="utf-8") as f: f.write(json.dumps({"id": p["id"], **one}, ensure_ascii=False) + "\n")
                write(VERDICTS, json.dumps(all_, ensure_ascii=False, indent=1))
                return self.send({"verdicts": all_})
            if self.path == "/instructions":
                text, vs = str(d.get("text") or ""), versions()
                if len(text.strip()) < 200: return self.send({"error": "The text is almost empty, so it was not saved."}, code=400)
                if text == vs[-1][1].read_text(encoding="utf-8"): return self.send({"error": f"Nothing changed since version {vs[-1][0]}."}, code=400)
                v = vs[-1][0] + 1; f = plan() / f"planning/instructions-to-revise.v{v}.md"
                write(f, text)
                return self.send({"v": v, "path": str(f), "versions": [x for x, _ in versions()]})
        self.send({"error": "not found"}, code=404)


if __name__ == "__main__":
    print(len(pages()), "pages, with Docling:", sum(docling_file(p).exists() for p in pages()))
    print(f"open http://127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

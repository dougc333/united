"""Front end for the provider search agent.   bin/py agent_ui/server.py   then open http://127.0.0.1:8541

The agent, its tools and its scores belong to ../search_evals and are only read here. No model is called and nothing costs money:
fixed rules stand in for the model. Only this Mac can open the page."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import urlopen

sys.dont_write_bytecode = True                      # leave no files in search_evals
HERE = Path(__file__).resolve().parent
ROOT, EVALS, DIST = HERE.parent, HERE.parent / "search_evals", HERE / "ui/dist"
sys.path[:0] = [str(HERE), str(EVALS)]

import pymupdf  # noqa: E402
from provider_search.agent.compaction import KEPT, Compactor  # noqa: E402
from provider_search.agent.rules import Rules  # noqa: E402
from provider_search.agent.session import Config, Session  # noqa: E402
from provider_search.agent.tokens import count_message_tokens, count_tokens  # noqa: E402
from provider_search.pipelines import plans  # noqa: E402
from provider_search.data import RUNS, digits, index_path, plain, read_only  # noqa: E402
from provider_search.stream import stream  # noqa: E402
from standin import StandIn  # noqa: E402

PORT = int(os.environ.get("PORT", 8541))
REVIEW = "http://127.0.0.1:8531"
OWN = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}

# The model is a setting. A real one is added here after a yes; until then it can be seen but not chosen.
MODELS = {"stand-in": {"name": "Stand-in for typed questions", "make": StandIn, "real": False, "about": "Fixed rules for a few kinds of question and follow-ups. No model, free."},
          "eval-rules": {"name": "Stand-in used in the evals", "make": Rules, "real": False, "search": "everyday", "about": "Fixed rules that fit the wording of the practice questions. No model, free."},
          "opus": {"name": "Claude Opus", "make": None, "real": True, "about": "Not switched on in this chat: a real model needs a yes first."}}
COMPACTION = {"A": ("Off", "Nothing is shortened."), "F": ("Keep my words and the NPIs", "No summary is written, so no model is needed."),
              "B": ("Summary, as in the first harness", ""), "C": ("Summary in pieces", ""), "D": ("Summary and saved notes", ""), "E": ("Summary and searchable history", "")}
FREE = ("A", "F")                                   # the others let a model write a summary
BUDGETS = (4_000, 12_000, 40_000)


# ---------------------------------------------------------------- the data
def newest() -> tuple[Path, bool]:
    """The index of the current provider data, or the newest one there is while the directories are being read again."""
    now = index_path()
    if now.exists():
        return now, True
    old = sorted(RUNS.glob("index-*.db"), key=lambda p: p.stat().st_mtime)
    if not old:
        raise RuntimeError("There is no search index yet. Run: bin/py search_evals/build.py")
    return old[-1], False


@lru_cache(maxsize=1)
def totals(path: Path) -> dict:
    con = read_only(path)
    one = lambda q: con.execute(q).fetchone()[0]  # noqa: E731
    return {"entries": one("select count(*) from records"), "providers": one("select count(distinct provider) from records"), "directories": one("select count(*) from documents")}


# ---------------------------------------------------------------- sessions
class Watched(Compactor):
    """The compactor as it is, which also notes what it was given and what came out."""
    def __call__(self, messages, current):
        new = super().__call__(messages, current)
        if new is not messages:
            stay = {m["content"] for m in new}
            gone = [m["content"] for m in messages[1:] if m["content"] not in stay and not m["content"].startswith("[")]
            tools = [g for g in gone if g.startswith("Tool ")]
            calls = [g for g in gone if "<TOOL_CALL>" in g]
            text = "\n".join(m["content"] for m in new[1:])
            numbers = lambda x: set(re.findall(r"NPI (\d{10})", x)) | set(re.findall(r"^- (\d{10}) ", x, re.M))  # noqa: E731
            before, after = numbers("\n".join(m["content"] for m in messages[1:])), numbers(text)
            self.last = {"tokens_before": count_message_tokens(messages), "tokens_after": count_message_tokens(new), "messages_out": len(gone), "results_out": len(tools), "steps_out": len(calls),
                         "npis_before": len(before), "npis_after": len(before & after), "phones_before": len(set(re.findall(r"\(\d{3}\) \d{3}-\d{4}", "\n".join(m["content"] for m in messages[1:])))),
                         "phones_after": len(set(re.findall(r"\(\d{3}\) \d{3}-\d{4}", text))), "sample": [g[:240] for g in tools[:3]]}
        return new


class Chat:
    def __init__(self, model: str, version: str, budget: int):
        path, _ = newest()
        self.path, self.con, self.lock, self.used = path, read_only(path, any_thread=True), threading.Lock(), time.time()
        self.session = Session(MODELS[model]["make"](), self.con, Config(version=version, context_budget=budget, search=MODELS[model].get("search", "better")))
        self.session.compactor.__class__ = Watched
        self.want = (model, version, budget)


CHATS: OrderedDict[str, Chat] = OrderedDict()
GUARD = threading.Lock()


def chat_for(x: dict) -> tuple[str, Chat]:
    want = (x.get("model", "stand-in"), x.get("version", "F"), int(x.get("budget", 12_000)))
    if want[0] not in MODELS or MODELS[want[0]]["make"] is None:
        raise ValueError("This model is not switched on.")
    if want[1] not in FREE or want[2] not in BUDGETS:
        raise ValueError("This setting needs a model.")
    with GUARD:
        key = str(x.get("session") or "")
        if key in CHATS and CHATS[key].want == want:
            CHATS.move_to_end(key)
            return key, CHATS[key]
        key = uuid.uuid4().hex
        CHATS[key] = Chat(*want)
        while len(CHATS) > 20:
            CHATS.popitem(last=False)
        return key, CHATS[key]


# ---------------------------------------------------------------- what the page shows about a step
def head(text: str) -> dict:
    """Numbers of a tool result, read from its first line."""
    for pattern, kind in ((r"(\d+) providers in total, (\d+) shown", "providers"), (r"(\d+) offices in total, (\d+) shown", "offices")):
        if m := re.match(pattern, text):
            names = re.search(r"NOT AN EXACT COUNT.*?By name there are (\d+)", text.partition("\n")[0])
            return {"total": int(m[1]), "shown": int(m[2]), "of": kind, "by_name": int(names[1]) if names else None}
    if m := re.match(r"(\d+) best results", text):
        return {"total": None, "shown": int(m[1]), "of": "best matches"}
    return {"total": 0, "shown": 0, "of": "results"} if re.match(r"No results|NPI \d+ is in no directory", text) else {}


def page_of(con, p: dict, given: set) -> dict | None:
    """The document and page that print this provider: one the agent named if it fits, else the first one in the index."""
    npi, name, where, args = digits(str(p.get("npi") or "")), str(p.get("name") or ""), "", []
    if npi:
        where, args = "npi=?", [npi]
    elif name:
        from provider_search.data import name_key
        where, args = "name_key=? and name=?", [name_key(name), name]
    else:
        return None
    rows = con.execute(f"select * from records where {where} limit 200", args).fetchall()
    if p.get("address"):
        said = plain(str(p["address"]))                  # an answer may give the street alone, or street, city and state
        rows = [r for r in rows if plain(r["address"]) and (plain(r["address"]) in said or said in plain(r["address"]))] or rows
    if p.get("phone"):
        rows = [r for r in rows if digits(str(p["phone"])) in r["phones"].split()] or rows
    first = None
    for r in rows:
        for s in con.execute("select document, path, page from sources join documents on id=document where record=? order by document, page limit 50", (r["id"],)):
            found = {"path": s["path"], "page": s["page"], "npi": r["npi"], "name": r["name"], "specialty": r["specialty"], "address": r["address"], "city": r["city"], "state": r["state"], "zip": r["zip"], "phones": r["phones"].split(), "accepting": r["accepting"]}
            if (s["path"], s["page"]) in given:
                return found
            first = first or found
    return first


def with_pages(con, answer: dict) -> list[dict]:
    """The providers of an answer, one entry for each, with the pages that print them."""
    given, out = {(s.get("path"), s.get("page")) for s in answer.get("sources") or []}, OrderedDict()
    for p in (answer.get("providers") or [])[:500]:
        key = p.get("npi") or p.get("name") or json.dumps(p)
        got = page_of(con, p, given)
        street = str(p.get("address") or (got["address"] if got else ""))
        if got and plain(got["city"]) not in plain(street):
            street = f"{street}, {got['city']}, {got['state']}"
        office = {"address": street, "zip": p.get("zip", ""), "phone": p.get("phone", "") or (got["phones"][0] if got and got["phones"] else ""),
                  "accepting": got["accepting"] if got else "", "page": got and {"path": got["path"], "page": got["page"], "plan": plans.load().get(got["path"], "")}}
        entry = out.setdefault(key, {"npi": p.get("npi", ""), "name": p.get("name") or (got["name"] if got else ""), "specialty": got["specialty"] if got else "", "offices": []})
        if not any((o["address"], o["phone"]) == (office["address"], office["phone"]) for o in entry["offices"]):
            entry["offices"].append(office)
    return list(out.values())


def memory(chat: Chat) -> dict:
    """What the agent still has in its conversation."""
    s = chat.session
    text = [m["content"] for m in s.messages[1:]]
    kept = next((t for t in text if t.startswith(KEPT)), "")
    words = re.findall(r"^- (?!\d{10} )(.*)", kept.partition("Providers that tools have shown")[0], re.M) + [m["content"] for m in s.messages[1:] if m["role"] == "user" and not m["content"].startswith(("Tool ", "["))]
    seen = OrderedDict()
    for t in text:
        for npi, name in re.findall(r"NPI (\d{10}) \| ([^|\n]+)", t) + re.findall(r"^- (\d{10}) (.+)", t, re.M):
            seen.pop(npi, None)
            seen[npi] = name.strip()
    return {"tokens": count_message_tokens(s.messages), "instructions": count_tokens(s.messages[0]["content"]) + 4, "budget": s.config.context_budget, "compactions": s.compactor.count, "words": words[-30:],
            "providers": [{"npi": k, "name": v} for k, v in reversed(seen.items())][:12], "providers_total": len(seen), "notes": s.compactor.notes[-20:], "archived": len(s.compactor.archive)}


def talk(x: dict):
    message = str(x.get("message") or "").strip()[:2000]
    if not message:
        raise ValueError("Write a question first.")
    key, chat = chat_for(x)
    if not chat.lock.acquire(blocking=False):
        raise ValueError("The last question is still being answered.")

    def events():
        try:
            chat.used, called = time.time(), 0.0
            yield {"type": "session", "session": key}
            for e in stream(chat.session, message):
                if e["type"] == "assistant":
                    called = e["time"]
                    e.pop("raw", None)
                elif e["type"] == "tool":
                    e |= {"ms": round(1000 * (e["time"] - called)), "cut": e["full_length"] > len(e["content"]), **head(e["content"])}
                elif e["type"] == "compaction":
                    e = {k: e[k] for k in ("n", "time", "type")} | getattr(chat.session.compactor, "last", {}) | {"version": chat.want[1]}
                elif e["type"] == "answer":
                    e["ms"] = round(1000 * (e["time"] - called))
                    e["cards"] = with_pages(chat.con, e["answer"])
                yield e
            yield {"type": "memory", **memory(chat)}
        finally:
            chat.lock.release()
    return events()


# ---------------------------------------------------------------- a PDF page
pdf = ThreadPoolExecutor(1)                         # PyMuPDF must stay in one thread


@lru_cache(maxsize=1)
def documents(path: Path) -> set:
    return {r[0] for r in read_only(path).execute("select path from documents")}


@lru_cache(maxsize=6)
def book(path: str):
    return pymupdf.open(ROOT / path)


def checked(q: dict) -> tuple[str, int]:
    path, page = q["path"], int(q["page"])
    if path not in documents(newest()[0]) or page < 1:
        raise ValueError("no such page")
    return path, page


def picture(path: str, page: int) -> bytes:
    return book(path)[page - 1].get_pixmap(matrix=pymupdf.Matrix(1.8, 1.8), alpha=False).tobytes("png")


def boxes(path: str, page: int, q: dict) -> dict:
    p, out = book(path)[page - 1], []
    for what, value in (("npi", q.get("npi", "")), ("name", q.get("name", ""))):
        if not value:
            continue
        hits = p.search_for(value)
        if not hits and what == "name":                  # a long name may be printed on two lines
            hits = p.search_for(",".join(value.split(",")[:2]))
        if hits:
            out = [{"what": what, "box": [round(v, 1) for v in h]} for h in hits[:4]]
            break
    return {"w": p.rect.width, "h": p.rect.height, "pages": len(book(path)), "boxes": out, "review": review_link(path, page)}


REVIEW_DOCS: dict = {"at": 0.0, "docs": {}}


def review_link(path: str, page: int) -> str | None:
    """The same page on the review site, if that site is running."""
    if time.time() - REVIEW_DOCS["at"] > 60:
        try:
            docs = json.loads(urlopen(REVIEW + "/api/docs", timeout=2).read())
            count = Counter(d["file"] for d in docs)
            REVIEW_DOCS.update(at=time.time(), docs={d["file"]: d["id"] for d in docs if count[d["file"]] == 1})
        except (OSError, ValueError):
            REVIEW_DOCS.update(at=time.time(), docs={})
    doc = REVIEW_DOCS["docs"].get(path.rsplit("/", 1)[-1])
    return f"{REVIEW}/#/page/{doc}/{page}" if doc else None


# ---------------------------------------------------------------- evals and hill climbing, from search_evals/results
def results(name: str) -> dict | None:
    f = EVALS / "results" / name
    return json.loads(f.read_text()) if f.exists() else None


def questions() -> dict:
    """Practice questions only. A test question never leaves this function."""
    return {q["id"]: q for q in json.loads((EVALS / "questions/questions.json").read_text())["questions"] if q["set"] == "practice"}


def expected(q: dict) -> str:
    people = list(q["key"]["providers"].values())
    if q["mode"] == "none":
        return "Not in the directories"
    if q["mode"] == "count":
        return f"{q['key']['count']} providers"
    phone = lambda p: f"({p[:3]}) {p[3:6]}-{p[6:]}"  # noqa: E731
    each = [f"{p['names'][0]}" + (f", NPI {p['npi']}" if p["npi"] else "") + (f", {phone(p['phones'][0])}" if q["ask"] == "phone" and p["phones"] else "") for p in people[:3]]
    return ("One of: " if q["mode"] == "any" and len(people) > 1 else "") + "; ".join(each) + (f" and {len(people) - 3} more" if len(people) > 3 else "")


SETS = {"answers.json": {"name": "Easy practice questions", "about": "The rules were written to fit the wording of these questions."},
        "answers-hard.json": {"name": "Harder practice questions", "about": "Everyday words, two conditions at once, follow-ups, missing details and wrong assumptions."},
        "answers-everyday.json": {"name": "Everyday questions", "about": "15 questions as people ask them, with a score of their own."}}


PRACTICE = {"hard", "everyday", "more"}              # the sets that may be shown; anything else could be held-out questions


def lines_of(name: str) -> list[dict]:
    f = EVALS / "results" / name
    lines = f.read_text().splitlines() if f.exists() else []
    out = []
    for i, x in enumerate(lines):
        try:
            out += [json.loads(x)] if x.strip() else []
        except ValueError:
            if i < len(lines) - 1:                       # the last line may be half written by a running job
                raise
    return out


def agent_runs() -> list[dict]:
    """The runs of the whole agent in the ledger, practice sets only, without the questions. Answers that were graded again count once, with their latest grading,
    and so do the fixed rules if they ran again under the same name: they always answer the same."""
    keep = ("run", "at", "kind", "name", "answers", "parent", "difference", "interval", "decision", "why", "total", "outcomes", "guardrails_broken")
    real = lambda r: r["settings"]["model"] != "rules"  # noqa: E731
    rows = [{k: r.get(k) for k in keep} | {"n": sum(r["outcomes"].values()), "sets": r["settings"]["sets"].split(","), "real": real(r), "root": r["parent"] if r["kind"] == "regrade" else r["run"]} for r in lines_of("ledger.jsonl")
            if r.get("track") == "agent" and r.get("line") == "result" and r.get("outcomes") and set(r["settings"]["sets"].split(",")) <= PRACTICE and not r["answers"].startswith("trial")]
    by_run = {r["run"]: r for r in rows}
    for r in rows:                                       # the answers are as old as the first grading, and that one is their baseline
        first = by_run.get(r["root"], r)
        r |= {"answered": first["at"], "right_at_first": first["outcomes"].get("right", 0), "graded_again": r is not first}
    return sorted({r["root"] if r["real"] else r["name"]: r for r in rows}.values(), key=lambda r: r["root"])


def failures(rows: list[dict]) -> list[dict]:
    out = [{k: r.get(k) for k in ("id", "type", "question", "expected", "got", "outcome", "layer", "tricky", "why")} | {"before": r.get("before") or []} for r in rows if r["outcome"] != "right"]
    for f in out:                                        # the grader looks for patterns; they mean nothing to a reader
        if "what it should" in (f["why"] or ""):
            f["why"] = "doesn't say what it should"
        f["got"] = (f["got"] or "")[:400] + (" ..." if len(f["got"] or "") > 400 else "")
    return out


def model_runs() -> list[dict]:
    """The answers of each run with a real model, the newest run first."""
    runs = [(run, [r for r in lines_of(f"agent/{run['answers']}.jsonl") if r.get("from") in PRACTICE]) for run in agent_runs() if run["real"]]
    out, right = [], lambda rows, ids: sum(r["outcome"] == "right" for r in rows if r["id"] in ids)
    for i, (run, rows) in enumerate(runs):
        by_type: dict = {}
        for r in rows:
            by_type.setdefault(r["type"], Counter())[r["outcome"]] += 1
        note = f"Each question was asked once, on {run['answered'][:10]}."
        if run["graded_again"]:
            note += f" The grader was corrected later: {run['right_at_first']} right at first, {run['outcomes'].get('right', 0)} now."
        if i:                                            # a fair comparison needs the same questions
            same = {r["id"] for r in rows} & {r["id"] for r in runs[i - 1][1]}
            note += f" On the {len(same)} questions that run {i} had too: {right(rows, same)} right, {right(runs[i - 1][1], same)} in run {i}."
        out.append({"id": run["answers"], "name": f"Claude Opus, run {i + 1}", "real": True, "about": note, "agent": "a model", "by_type": by_type, "total": Counter(r["outcome"] for r in rows), "n": len(rows), "failed": failures(rows)})
    return out[::-1]


def evals() -> dict:
    versions, asked = results("versions.json"), questions()
    out = {"versions": None, "agent": [], "compaction": [], "test": None}
    if versions:
        out["versions"] = {**{k: versions.get(k) for k in ("metric", "test_note")}, "list": [{k: v.get(k) for k in ("id", "name", "scores", "decision", "data")} | {"overall": mean(v), "n": len(v.get("questions") or {})} for v in versions["versions"]]}
        out["test"] = versions.get("test_total")
        out["misses"] = {str(v["id"]): [{"id": i, "type": kind(asked[i]), "question": asked[i]["text"], "before": [], "expected": expected(asked[i]), "share": s, "layer": "search"} for i, s in v["questions"].items() if s < 1 and i in asked]
                         for v in versions["versions"] if v.get("questions")}
    for name, about in SETS.items():                     # named one by one, so that a file of test questions is never read
        answers = results(name)
        if not answers:
            continue
        rows = answers["rows"] if name != "answers.json" else [r for r in answers["rows"] if r["id"] in asked]
        out["agent"].append({"id": answers["set"], **about, "agent": answers["agent"], "by_type": answers["by_type"], "total": Counter(r["outcome"] for r in rows), "n": len(rows), "failed": failures(rows)})
    out["agent"] = model_runs() + out["agent"]
    for f in sorted((EVALS / "results").glob("compaction*.json")):
        out["compaction"].append(json.loads(f.read_text()))
    return out


def kind(q: dict) -> str:
    return "everyday word" if q["type"] == "misspelled" and q["mode"] == "any" else q["type"]


def large() -> dict:
    """The large check: every part of the search one at a time, and the rounds after it. Everything comes from the files, so a running round shows up by itself."""
    first, rounds = results("large-parts.json"), {}
    for r in lines_of("ledger.jsonl"):
        if r.get("track") != "large check":
            continue
        if r["line"] == "plan" and r.get("kind") == "climb":
            rounds[r["run"]] = {k: r.get(k) for k in ("run", "at", "tries", "settings")} | {"expected": dict(x.split(": ", 1) for x in (r.get("expected") or "").split(" | ") if ": " in x), "done": [], "scores": None, "ended": None}
        elif r["run"] in rounds and r["line"] == "try":
            rounds[r["run"]]["done"].append({k: r.get(k) for k in ("round", "name", "decision", "why", "gains")})
        elif r["run"] in rounds and r["line"] == "result":
            rounds[r["run"]] |= {"scores": r["scores"], "settings": r["settings"], "ended": r["at"]}
    now = time.time()
    for r in rounds.values():                            # a job that stopped writes nothing, so an old one without a result isn't called running
        r["state"] = "done" if r["ended"] else "running" if now - datetime.fromisoformat(max([r["at"], *[x["at"] for x in lines_of("ledger.jsonl") if x.get("run") == r["run"]]])).timestamp() < 3 * 3600 else "silent"
    return {"first": first, "rounds": list(rounds.values())[::-1]}


SHOW_LARGE = False                                   # the large check, its rounds and its questions: True brings them back to the page
SNAPSHOT = HERE / "data/large-questions.json"
CHECKED = {"plain": "plain", "in use": "in use", "left": "left"}      # the versions of the large check, as large-parts.json names them


def large_questions() -> dict:
    """The questions of the large check, each with what every version scored on it. The single results are found through the code's fingerprint, so they
    are copied once, and only if they give the published scores: later changes in search_evals can't mix them up."""
    first, saved = results("large-parts.json"), json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else None
    if saved and (not first or saved["run"] == first["run"]):
        return saved
    if not first:
        raise ValueError("The large check has no results yet.")
    from provider_search.evals import big
    from provider_search.pipelines.search import Settings
    plan = next(r for r in lines_of("ledger.jsonl") if r["run"] == first["run"] and r["line"] == "plan")
    rows = {q["id"]: {k: q[k] for k in ("id", "set", "state", "type", "text", "mode", "right")} | {"got": {}} for q in json.loads(big.FILE.read_text())["questions"]}
    for name, settings in {"plain": {}, "in use": plan["settings"], "left": first["settings"]}.items():
        for b in big.batches():
            if b.startswith("asked"):
                f = big.stored(Settings.of(settings).dict(), b)
                if not f.exists():
                    raise ValueError("The single results of the large check can't be read any more.")
                for i, v in json.loads(f.read_text()).items():
                    rows[i]["got"][name] = v
        for side, published in first["scores"][name].items():
            values = [r["got"][name] for r in rows.values() if r["set"] == side]
            if len(values) != published["n"] or abs(sum(values) / len(values) - published["score"][0]) > 0.0001:
                raise ValueError("The single results don't fit the published scores, so they are not shown.")
    saved = {"run": first["run"], "questions": list(rows.values())}
    SNAPSHOT.parent.mkdir(exist_ok=True)
    part = SNAPSHOT.with_suffix(f".{uuid.uuid4().hex}.part")
    part.write_text(json.dumps(saved))
    os.replace(part, SNAPSHOT)
    return saved


@lru_cache(maxsize=1)
def large_rows(stamp: float) -> list[dict]:
    return large_questions()["questions"]


def large_all() -> list[dict]:
    if not SNAPSHOT.exists():
        large_questions()
    f = EVALS / "results/large-parts.json"
    return large_rows(max(SNAPSHOT.stat().st_mtime, f.stat().st_mtime if f.exists() else 0))


def right_answer(con, q: dict, most: int = 3) -> dict:
    """Who should have been found, by name."""
    who, said = [], f" {plain(q['text'])} "
    for p in q["right"][:most]:
        rs = con.execute("select npi, name, city, city_key, state, zip, specialties from records where provider=? order by id", (p,)).fetchall()
        r = max(rs, key=lambda x: (f" {x['zip'][:5]} " in said if x["zip"] else False, x["state"] == q["state"] and f" {x['city_key']} " in said, x["state"] == q["state"]), default=None)      # the office that was asked for
        who.append({"npi": r["npi"], "name": r["name"], "specialty": r["specialties"], "place": f"{r['city']}, {r['state']}"} if r else {"npi": p, "name": "", "specialty": "", "place": ""})
    return {"mode": q["mode"], "count": len(q["right"]), "who": who}


def shown(con, q: dict) -> dict:
    return {k: q[k] for k in ("id", "set", "state", "type", "text", "got")} | {"right": right_answer(con, q)}


OUTCOMES = {"": lambda g: True, "broken": lambda g: g["plain"] > g["in use"], "missed": lambda g: g["left"] < 1, "better": lambda g: g["left"] > g["plain"], "worse": lambda g: g["left"] < g["plain"]}
PER_PAGE = 25


def large_kinds() -> dict:
    con, kinds = read_only(newest()[0]), OrderedDict()
    for q in large_all():
        kinds.setdefault(q["type"], []).append(q)
    try:
        return {"total": sum(map(len, kinds.values())), "kinds": [{"kind": k, "n": len(qs), "scores": {v: sum(q["got"][v] for q in qs) / len(qs) for v in CHECKED}, "examples": [shown(con, q) for q in (qs[0], qs[1], qs[-1])]} for k, qs in kinds.items()],
                "states": {s: sorted({q["state"] for q in large_all() if q["set"] == s}) for s in ("tune", "check")}}
    finally:
        con.close()


def large_list(q: dict) -> dict:
    fits, words, start = OUTCOMES[q.get("result", "")], plain(q.get("text", "")).split(), max(0, int(q.get("start", 0)))
    rows = [r for r in large_all() if q.get("kind", "") in ("", r["type"]) and q.get("side", "") in ("", r["set"]) and fits(r["got"]) and all(w in plain(r["text"]) for w in words)]
    con = read_only(newest()[0])
    try:
        return {"total": len(rows), "start": start, "rows": [shown(con, r) for r in rows[start:start + PER_PAGE]]}
    finally:
        con.close()


def climbing() -> dict:
    versions, asked = results("versions.json"), questions()
    if not versions:
        return {"versions": []}
    text = lambda ids: [{"id": i, "type": kind(asked[i]), "question": asked[i]["text"]} for i in ids if i in asked] if isinstance(ids, list) else None  # noqa: E731
    return {**{k: v for k, v in versions.items() if k != "versions"}, "large": large() if SHOW_LARGE else None, "agent_runs": agent_runs(), "gamed": results("gamed.json"), "versions": [{**{k: v for k, v in x.items() if k != "questions"}, "overall": mean(x), "n": len(x.get("questions") or {}), "broke": text(x.get("broke")), "gained": text(x.get("gained"))} for x in versions["versions"]]}


def mean(version: dict) -> float | None:
    """The practice score over all questions. None if the single scores weren't saved."""
    values = list((version.get("questions") or {}).values())
    return sum(values) / len(values) if values else None


JOB: dict = {"state": "idle"}


def measure(version: str) -> dict:
    """Runs the free search eval of search_evals again. It only prints, so nothing in search_evals changes."""
    if version not in ("plain", "better", "everyday"):
        raise ValueError("unknown search version")
    with GUARD:
        if JOB["state"] == "running":
            raise ValueError("A run is already going.")
        JOB.clear()
        JOB.update(state="running", version=version, started=time.time())

    def work():
        try:
            r = subprocess.run(["nice", "-n", "10", sys.executable, "-B", str(EVALS / "hillclimb.py"), "search", version], capture_output=True, text=True, timeout=900, cwd=EVALS)
            if r.returncode:
                JOB.update(state="failed", error=(r.stderr.strip().splitlines() or ["The run failed."])[-1])
            else:
                got = json.loads(r.stdout.strip().splitlines()[-1])
                JOB.update(state="done", seconds=round(time.time() - JOB["started"]), scores=got["scores"], data=got["data"])
        except Exception as e:  # noqa: BLE001
            JOB.update(state="failed", error=f"{type(e).__name__}: {e}")
    threading.Thread(target=work, daemon=True).start()
    return JOB


# ---------------------------------------------------------------- the web server
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json", code=200, keep=False):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "private, max-age=86400" if keep else "no-store", "X-Frame-Options": "DENY"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def answer(self, do):
        if self.headers.get("Host") not in OWN:
            return self.send({"error": "only from this Mac"}, code=403)
        try:
            do()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, ValueError, TypeError, IndexError) as e:
            self.send({"error": str(e) or "not found"}, code=400)
        except Exception as e:  # noqa: BLE001
            print(self.path, repr(e), flush=True)
            self.send({"error": repr(e)}, code=500)

    def do_GET(self):
        self.answer(self.get)

    def do_POST(self):
        self.answer(self.post)

    def get(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/setup":
            path, current = newest()
            return self.send({"models": [{"id": k, "name": m["name"], "about": m["about"], "real": m["real"], "on": m["make"] is not None} for k, m in MODELS.items()],
                              "compaction": [{"id": k, "name": n, "about": a or "Needs a model to write the summary.", "on": k in FREE} for k, (n, a) in COMPACTION.items()],
                              "budgets": BUDGETS, "large": SHOW_LARGE, "data": {"index": path.stem, "current": current, **totals(path)}})
        if u.path == "/api/page":
            path, page = checked(q)
            return self.send(pdf.submit(boxes, path, page, q).result(timeout=60))
        if u.path == "/api/picture":
            return self.send(pdf.submit(picture, *checked(q)).result(timeout=60), "image/png", keep=True)
        if u.path == "/api/evals":
            return self.send(evals())
        if u.path == "/api/climbing":
            return self.send(climbing())
        if SHOW_LARGE and u.path == "/api/large/kinds":
            return self.send(large_kinds())
        if SHOW_LARGE and u.path == "/api/large":
            return self.send(large_list(q))
        if u.path == "/api/measure":
            return self.send(JOB)
        f = (DIST / unquote(u.path).lstrip("/")).resolve()
        if u.path == "/" or not f.is_file() or not f.is_relative_to(DIST):
            f = DIST / "index.html"
        if u.path.startswith("/api/") or not f.exists():
            return self.send({"error": "not found"}, code=404)
        self.send(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), keep="/assets/" in u.path)

    def post(self):
        if self.headers.get("Content-Type") != "application/json" or self.headers.get("Origin", f"http://127.0.0.1:{PORT}") not in {"http://" + h for h in OWN}:
            return self.send({"error": "not allowed"}, code=403)
        x = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000)))
        if self.path == "/api/measure":
            return self.send(measure(x.get("version", "")))
        if self.path != "/api/chat":
            return self.send({"error": "not found"}, code=404)
        events = talk(x)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        for e in events:
            self.wfile.write(json.dumps(e, ensure_ascii=False).encode() + b"\n")
            self.wfile.flush()


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        sys.exit(f"Port {PORT} is in use. The page may already be running: open http://127.0.0.1:{PORT}")
    print(f"Provider search agent: http://127.0.0.1:{PORT}   (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

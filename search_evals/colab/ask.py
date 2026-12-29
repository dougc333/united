"""Runs one stage of the comparison: every question to a new agent, each answer stored once as its own file. Works on the Mac with a fake server and in Colab.

python ask.py <old|new> <question file> <out folder> <versions.json> <server> <model> <parallel> [first=<n>] [until=<unix time>]
old: the code, prompt, data and settings of the run in which Opus got 141 of 149. new: the code and data of today. versions.json: {name: search settings or "better"}; a question is asked once with every version."""
import json
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / sys.argv[1]
sys.path[:0] = [str(ROOT), str(HERE)]

from provider_search import data  # noqa: E402

INDEX = data.RUNS / json.loads((HERE / "package.json").read_text())[sys.argv[1]]["index"]
data.index_path = lambda *a: INDEX                      # the source files aren't here, so the name can't be worked out; set before anything else is loaded

from provider_search import adapters  # noqa: E402
from provider_search.agent.session import Config, Session  # noqa: E402
from qwen_lm import QwenLM, ServerGone  # noqa: E402

lock, gone = threading.Lock(), threading.Event()


def one(q: dict, version: str, search, out: Path, url: str, model: str) -> str:
    f = out / version / f"{q['id']}.json"
    if f.exists():
        return "stored"
    con, start, lm = data.read_only(INDEX), time.time(), QwenLM(url, model, q["id"])
    try:
        s = Session(lm, con, Config(version="A", search=search))
        for earlier in q.get("before", []):
            s.send(earlier)
        r = s.send(q["text"])
    except ServerGone as e:
        gone.set()
        return f"server: {e}"[:200]
    except Exception as e:  # noqa: BLE001  not stored, so the next start asks it again
        return f"{type(e).__name__}: {e}"[:200]
    finally:
        con.close()
    g = adapters.run_grade(q, r.answer or {}, s.log())
    row = {"id": q["id"], "type": q["type"], "from": q.get("from"), "set": q.get("set"), "state": q.get("state"), "version": version, "question": q["text"], "status": r.status, "answer": r.answer, "text": r.text, "tokens": r.tokens, "tool_calls": len(r.calls),
           "calls": Counter(c["name"] for c in r.calls), "failed_calls": sum(c["status"] != "ok" for c in r.calls), "broken": sum(e["type"] == "error" for e in s.transcript), "seconds": round(time.time() - start, 1), **g, "spent": lm.spent, "log": s.transcript, "thoughts": lm.thoughts}
    part = f.with_suffix(".part")
    part.write_text(json.dumps(row, ensure_ascii=False))
    part.rename(f)
    return "asked"


def main(name: str, out: str, versions: str, url: str, model: str, parallel: str, *more: str) -> None:
    opts = dict(x.split("=") for x in more)
    asked, vs, out_ = json.loads((HERE / name).read_text())["questions"], json.loads((HERE / versions).read_text()), Path(out)
    asked = asked[:int(opts.get("first", len(asked)))]
    for v in vs:
        (out_ / v).mkdir(parents=True, exist_ok=True)
    told, start = Counter(), time.time()

    def both(q: dict) -> None:                          # the versions of one question one after the other, so that a stop leaves whole pairs
        if gone.is_set() or time.time() > float(opts.get("until", "inf")):
            return
        for v, search in vs.items():
            r = one(q, v, search, out_, url, model)
            with lock:
                told[r] += 1
                n = told["asked"]
                if r not in ("asked", "stored"):
                    print("  not answered:", r, flush=True)
                elif r == "asked" and n % 25 == 0:
                    print(f"  {n} answers in {(time.time() - start) / 60:.0f} minutes", flush=True)

    with ThreadPoolExecutor(int(parallel)) as pool:
        list(pool.map(both, asked))
    ids, seconds = {q["id"] for q in asked}, time.time() - start
    told_all = {}
    for v in vs:
        rows = [json.loads(f.read_text()) for f in (out_ / v).glob("*.json")]
        rows = [r for r in rows if r["id"] in ids]
        told_all[v] = {"answered": len(rows), "of": len(asked), "right": sum(r["outcome"] == "right" for r in rows), "ended with an answer": sum(r["answer"] is not None for r in rows), "broken tool calls": sum(r["broken"] for r in rows), "tokens out": sum(r["spent"]["out"] for r in rows)}
    print(json.dumps({"versions": told_all, "asked now": told["asked"], "seconds": round(seconds), "server gone": gone.is_set()}), flush=True)


if __name__ == "__main__":
    main(*sys.argv[2:])

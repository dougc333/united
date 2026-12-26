"""Asks the real agent practice questions with the model behind MODEL_URL, and grades the answers with the grader of search_evals. Changes nothing there.

bin/py deploy/model/try.py [questions, 10 if not given, or all] [at the same time, 4]
The questions are the harder and the everyday practice ones. Claude Opus had 141 of 149 right; a few questions and the grader have changed since. Answers: deploy/results/model-*.jsonl"""
import json
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent
if not os.environ.get("MODEL_URL"):
    sys.exit("First paste the two export lines that the Colab cell printed.")
sys.path.insert(0, str(DEPLOY / "agent"))
import serve  # noqa: E402  sets the index and the paths
from provider_search import adapters, data  # noqa: E402
from provider_search.agent.session import Config, Session  # noqa: E402


def questions(n: str) -> list[dict]:
    qs = [q for s in ("hard", "everyday") for q in json.loads((data.HOME / f"questions/{s}.json").read_text())["questions"] if q["set"] != "test"]
    if n == "all":
        return qs
    kinds = defaultdict(list)
    for q in qs:
        kinds[q["type"]].append(q)
    mixed = [q for i in range(max(map(len, kinds.values()))) for k in kinds.values() for q in k[i:i + 1]]      # one of each kind first
    return mixed[:int(n)]


def one(q: dict) -> dict:
    con, start = data.read_only(serve.INDEX), time.time()
    s = Session(serve.Model(), con, Config(version="A", search="better"))
    try:
        for earlier in q.get("before", []):
            s.send(earlier)
        r = s.send(q["text"])
        g = adapters.run_grade(q, r.answer or {}, s.log())
        row = {"outcome": g["outcome"], "why": g.get("why"), "text": r.text, "status": r.status, "searches": len(r.calls)}
    except RuntimeError as e:
        row = {"outcome": "no answer", "why": str(e), "text": "", "status": "failed", "searches": 0}
    finally:
        con.close()
    row = {"id": q["id"], "type": q["type"], "question": q["text"], **row, "broken_calls": sum(e["type"] == "error" for e in s.transcript), "seconds": round(time.time() - start, 1), "log": s.transcript}
    print(f"{row['outcome']:13} {row['seconds']:5.1f} s  {q['text'][:90]}", flush=True)
    return row


def main(n: str = "10", parallel: str = "4") -> None:
    try:
        print("The model says:", serve.Model()([{"role": "user", "content": "Reply with one word: ready"}])[:80], "\n")
    except RuntimeError as e:
        sys.exit(f"No connection: {e}. Is the Colab cell still running, and are both export lines from its last run?")
    asked, start = questions(n), time.time()
    with ThreadPoolExecutor(int(parallel)) as pool:
        rows = list(pool.map(one, asked))
    out = DEPLOY / f"results/model-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    right, seconds = sum(r["outcome"] == "right" for r in rows), sorted(r["seconds"] for r in rows)
    print(f"\n{right} of {len(rows)} right in {time.time() - start:.0f} s. Half of the answers came within {seconds[len(seconds) // 2]} s.")
    print("Outcomes:", dict(Counter(r["outcome"] for r in rows)), "| broken tool calls:", sum(r["broken_calls"] for r in rows))
    print("Saved:", out)


if __name__ == "__main__":
    main(*sys.argv[1:])

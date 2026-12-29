"""The held-out questions. Only this file opens them for an agent, and every opening is written into the ledger before the first answer.

bin/py search_evals/held_out.py lock                                   once, after they are made and checked
bin/py search_evals/held_out.py status                                 is the file unchanged, and how often was it opened
bin/py search_evals/held_out.py open <rules | model-id> "<why now>"    for a final version. Shows and saves only the total and the score of each kind
After MOST openings the set is worn out and needs new questions."""
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from agent_run import LEDGER, code_hash, grader_hash
from make_sets import HELD
from provider_search import adapters, ledger
from provider_search.evals.guardrails import fingerprint, pieces
from provider_search.data import index_path, read_only

MOST = 3


def digest() -> str:
    return hashlib.sha256(HELD.read_bytes()).hexdigest()


def state() -> tuple[dict | None, list[dict]]:
    lines = ledger.read(LEDGER)
    return next((e for e in lines if e["line"] == "locked"), None), [e for e in lines if e["line"] == "opened" and e["run"] not in {x["run"] for x in lines if x["line"] == "opening cancelled"}]


def fingerprints(questions: list[dict]) -> None:
    """So that the loop can look for held-out text in the code without opening the questions."""
    (HELD.parent / "fingerprints.json").write_text(json.dumps(sorted({fingerprint(p) for q in questions for p in pieces(q)})))


def main(args: list[str]) -> None:
    locked, openings = state()
    if args == ["lock"]:
        if locked:
            sys.exit("Already locked.")
        content = json.loads(gzip.decompress(HELD.read_bytes()))
        fingerprints(content["questions"])
        ledger.add(LEDGER, {"line": "locked", "name": "Held-out questions", "hash": digest(), "data": content["data"], "kinds": dict(Counter(q["type"] for q in content["questions"])), "n": len(content["questions"])})
        return print("locked", digest())
    if not locked or digest() != locked["hash"]:
        sys.exit("The held-out file is not locked, or it was changed after the lock.")
    if args == ["status"]:
        return print(f"unchanged, {locked['n']} questions, opened {len(openings)} of {MOST} times")
    if len(args) != 3 or args[0] != "open" or len(args[2].split()) < 3:
        sys.exit(__doc__)
    if len(openings) >= MOST:
        sys.exit(f"Opened {MOST} times already: worn out. Make new questions.")
    if locked["data"] != index_path().stem:
        sys.exit("The answers belong to older provider data.")
    from provider_search.agent.claude_lm import ClaudeLM
    from provider_search.agent.rules import Rules
    from provider_search.agent.session import Config, Session
    entry = ledger.add(LEDGER, {"line": "opened", "model": args[1], "why": args[2], "code": code_hash(), "grader": grader_hash(), "hash": locked["hash"]})
    lm = Rules() if args[1] == "rules" else ClaudeLM(args[1])

    def one(q: dict) -> tuple[str, str]:
        con = read_only(index_path())
        s = Session(lm, con, Config(version="A", search="better"))
        try:
            for earlier in q["before"]:
                s.send(earlier)
            return q["type"], adapters.run_grade(q, s.send(q["text"]).answer or {}, s.log())["outcome"]
        except Exception:  # noqa: BLE001  never print a question
            return q["type"], "failed"
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(one, json.loads(gzip.decompress(HELD.read_bytes()))["questions"]))
    kinds = defaultdict(Counter)
    for kind, outcome in got:
        kinds[kind][outcome] += 1
    ledger.add(LEDGER, {"run": entry["run"], "line": "held out result", "model": args[1], "total": round(sum(o == "right" for _, o in got) / len(got), 4), "kinds": kinds})
    print({k: dict(v) for k, v in kinds.items()}, dict(Counter(o for _, o in got)))


if __name__ == "__main__":
    main(sys.argv[1:])

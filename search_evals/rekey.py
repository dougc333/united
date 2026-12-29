"""Works all answer keys out again after new provider data, by code. Prints only numbers; a locked question or answer is never shown.

bin/py search_evals/rekey.py test <old index>      with the old data every old key must come out again
bin/py search_evals/rekey.py write <old index>     writes the new keys and a ledger line 'keys rebuilt'. Questions that no longer fit are left out and counted
Locked questions: the locked file stays. The new keys go into held_out/questions-<data>.json.gz. This is no opening: nothing is asked."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from provider_search import ledger
from provider_search.data import HOME, index_path, read_only
from provider_search.evals.rekey import rekey

HELD = HOME / "held_out/questions.json.gz"
FILES = {"practice": HOME / "questions/questions.json", "hard": HOME / "questions/hard.json", "more": HOME / "questions/more.json", "test 200": HOME / "held_out/test-200.json", "locked 150": HELD}


def load(f: Path) -> dict:
    return json.loads(gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_text())


def one(job: tuple) -> tuple:
    index, q, side = job
    try:
        return rekey(read_only(Path(index)), q, side)
    except Exception as e:  # noqa: BLE001  never print a question
        return q, True, f"failed: {type(e).__name__}"


def main(what: str, old: str) -> None:
    index = Path(old).resolve() if what == "test" else index_path()
    told = {}
    for name, f in FILES.items():
        content = load(f)
        if content["data"] != Path(old).stem:
            sys.exit(f"{name} belongs to {content['data']}")
        with ProcessPoolExecutor(5) as pool:
            got = list(pool.map(one, [(str(index), q, "test" if name == "locked 150" else "practice") for q in content["questions"]], chunksize=4))
        told[name] = {"questions": len(got), "keys changed": sum(c for _, c, _ in got), "providers or count changed": sum(answer(n) != answer(q) for (n, _, _), q in zip(got, content["questions"])),
                      "left out": dict(Counter(w for _, _, w in got if w))}
        print(name, told[name], flush=True)
        if what == "write":
            text = json.dumps({"data": index.stem, "questions": [q for q, _, w in got if not w]}, indent=1, ensure_ascii=False)
            if f.suffix == ".gz":
                out = f.with_name(f"questions-{index.stem.removeprefix('index-')}.json.gz")
                out.write_bytes(gzip.compress(text.encode(), mtime=0))
                told[name]["hash"] = hashlib.sha256(out.read_bytes()).hexdigest()
            else:
                f.write_text(text)
    if what == "write":
        ledger.add(HOME / "results/ledger.jsonl", {"line": "keys rebuilt", "name": "Answer keys worked out again for new provider data. Not an opening: no locked question was shown or asked", "old_data": Path(old).stem, "data": index.stem, "sets": told})


def answer(q: dict) -> tuple:
    """What the answer is, without the pages that print it."""
    k = q["key"]
    return sorted((p["npi"], *p["phones"], *p["offices"]) for p in k["providers"].values()), k["count"], *(json.dumps(k.get(x), sort_keys=True) for x in ("allowed", "counts", "count_is", "phones", "cities"))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("test", "write"):
        sys.exit(__doc__)
    main(*sys.argv[1:])

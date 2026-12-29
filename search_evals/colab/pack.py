"""Packs what the Colab run needs into colab/search.zip: harness, search data, questions with keys. A list of what goes in, so nothing private slips in; then a check that no locked or test question is inside.

bin/py search_evals/colab/pack.py <pairs per kind and group of states>        the kept search is the one in search_config.json"""
import gzip
import hashlib
import json
import random
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REAL = HERE.parent
sys.path.insert(0, str(REAL))
FROZEN, OUT = REAL / "held_out/frozen-141", HERE / "package"
CODE = ["provider_search/*.py", "provider_search/agent/*.py", "provider_search/pipelines/*.py", "provider_search/evals/__init__.py", "provider_search/evals/grade.py", "provider_search/evals/grade_open.py", "search_config.json", "plans.json", "zips.csv", "index_words.json"]


def copy_code(root: Path, to: Path) -> None:
    for pattern in CODE:
        for f in root.glob(pattern):
            (to / f.relative_to(root)).parent.mkdir(parents=True, exist_ok=True)
            (to / f.relative_to(root)).write_bytes(f.read_bytes())


def keys(con, rights: list[str]) -> dict:
    """The answer key as make_questions.with_keys writes it, from the providers that count as right."""
    out = {}
    for provider in rights:
        p = {"npi": "", "names": set(), "phones": set(), "offices": set(), "pages": {}}
        for r in con.execute("select * from records where provider=?", (provider,)):
            p["npi"] = r["npi"]
            p["names"].add(r["name"]), p["phones"].update(r["phones"].split()), p["offices"].add(r["office"])
            for path, page in con.execute("select path, page from sources join documents on id=document where record=?", (r["id"],)):
                p["pages"].setdefault(path, set()).add(page)
        out[provider] = {"npi": p["npi"], **{k: sorted(p[k]) for k in ("names", "phones", "offices")}, "pages": {k: sorted(v) for k, v in sorted(p["pages"].items())}}
    return {"providers": out, "count": len(out)}


def pairs(size: int) -> list[dict]:
    """The same number for each kind and group of states, in an order in which every part of the list is balanced."""
    from provider_search.data import index_path, read_only
    qs, groups = json.loads((REAL / "questions/large.json").read_text())["questions"], {}
    for q in qs:
        groups.setdefault((q["type"], q["set"]), []).append(q)
    rng, con = random.Random("pairs 2026-12-26"), read_only(index_path())
    drawn = [rng.sample(g, size) for _, g in sorted(groups.items())]
    return [{"id": q["id"], "set": q["set"], "state": q["state"], "type": q["type"], "text": q["text"], "mode": {"value": "any"}.get(q["mode"], q["mode"]), "ask": "provider", "before": [], "key": keys(con, q["right"])} for row in zip(*drawn) for q in row]


def main(size: int) -> None:
    from provider_search.data import index_path
    from provider_search.pipelines.search import Settings
    shutil.rmtree(OUT, ignore_errors=True)
    copy_code(FROZEN, OUT / "old"), copy_code(REAL, OUT / "new")
    for f in ("ask.py", "qwen_lm.py", "start.py", "first_cell.py"):
        shutil.copy(HERE / f, OUT / f)
    opus = [q | {"from": s} for s in ("hard", "everyday", "more") for q in json.loads((FROZEN / f"questions/{s}.json").read_text())["questions"] if q["set"] != "test"]
    first = {q["type"]: q for q in reversed(opus)}                       # the 10 questions of stage 1 are of different kinds
    head = list(first.values())[:10]
    opus = head + [q for q in opus if q not in head]
    two = pairs(size)
    kept = json.loads((REAL / "search_config.json").read_text())["settings"]
    for name, x in (("questions_179.json", {"questions": opus}), ("questions_pairs.json", {"questions": two}), ("one.json", {"same": "better"}), ("two.json", {"plain": Settings().dict(), "kept": kept})):
        (OUT / name).write_text(json.dumps(x, ensure_ascii=False))
    dbs = {"old": [FROZEN / "runs/index-340ad68f19.db", FROZEN / "runs/index-340ad68f19-text-e0bc4a5c.db"], "new": [index_path()]}
    if kept["index_text"] != "printed":
        sys.exit("the kept search needs another index file: add it to dbs")
    code = hashlib.sha256(b"\0".join(f.read_bytes() for f in sorted(OUT.rglob("*")) if f.is_file())).hexdigest()[:10]
    (OUT / "package.json").write_text(json.dumps({"hash": code, "pairs": len(two), **{k: {"index": v[0].name} for k, v in dbs.items()}}))
    for k, files in dbs.items():
        (OUT / k / "runs").mkdir()
        for f in files:
            subprocess.run(["cp", "-c", f, OUT / k / "runs" / f.name], check=True)
    check()
    with zipfile.ZipFile(HERE / "search.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(OUT.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, Path("search") / f.relative_to(OUT))
    print(len(opus), "questions that Opus had,", len(two), "pairs, package", code, f"{(HERE / 'search.zip').stat().st_size / 1e6:.0f} MB")


def check() -> None:
    """No locked and no test question, by text or id. Only numbers are printed. The provider data itself is whole, as Opus had it."""
    private = json.loads(gzip.decompress((REAL / "held_out/questions.json.gz").read_bytes()))
    private = (private["questions"] if isinstance(private, dict) else private) + json.loads((REAL / "held_out/test-200.json").read_text())["questions"]
    files = [f for f in OUT.rglob("*") if f.is_file() and f.suffix != ".db"]
    whole = "\0".join(f.read_text() for f in files)
    asked = {q["text"] for n in ("questions_179.json", "questions_pairs.json") for q in json.loads((OUT / n).read_text())["questions"]}
    bad = sum(q["text"] in asked or f'"{q["id"]}"' in whole for q in private)
    names = [str(f.relative_to(OUT)) for f in files if any(w in f.name for w in ("lock", "held", "draw", "test", "fingerprint", "companies", ".env"))]
    print(len(private), "locked and test questions checked,", bad, "found in the package;", len(names), "files with a private name")
    if bad or names:
        sys.exit("Refused: something private is in the package.")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 25)

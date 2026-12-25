"""How much does the judge miss on hard pages? One mistake is planted in 20 Opus results of the set "hard" that it found free of serious errors, and it judges them again.

    /Users/dc/geha/.venv/bin/python exam.py        results: judge/hard-exam.json; finished pages are skipped
"""
import json, random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from lxml import html
import judge as J

HERE = Path(__file__).resolve().parent


def main():
    out = HERE / "judge/hard-exam.json"; have = json.loads(out.read_text()) if out.exists() else {}
    pages = {f"{p['document']}/page-{p['page']:03d}": p for p in json.loads((HERE / "data/hard/index.json").read_text())["pages"]}
    clean = sorted(k for k, v in json.loads((HERE / "claude/hard/summary.json").read_text()).items() if not v["final"])
    rng, jobs, used = random.Random(11), [], set(); rng.shuffle(clean)
    for kind, n in (("cells", 5), ("row", 4), ("digit", 5), ("garble", 3), ("drop", 3)):
        for k in clean:
            if n and k not in used:
                art = html.document_fromstring((HERE / "claude/hard" / k / "page.html").read_text(encoding="utf-8")).find(".//article")
                if done := J.plant(art, kind, rng): used.add(k); n -= 1; jobs.append((k, art, {"kind": kind, **done}))
    judge = J.Judge()
    def work(j):
        if j[0] in have: return
        try: v = J.one(judge, pages[j[0]], j[1])
        except J.PlanUsed: return
        have[j[0]] = {"planted": j[2], "caught": any(i.get("serious") and i["check"] != "false" for i in v["issues"]), "noticed": any(i["check"] != "false" for i in v["issues"]), "issues": v["issues"]}
    with ThreadPoolExecutor(6) as pool: list(pool.map(work, jobs))
    out.write_text(json.dumps(have, ensure_ascii=False, indent=1))
    print(f"exam: {sum(v['caught'] for v in have.values())} of {len(have)} planted mistakes marked serious, {len(jobs)} planned. {judge.stop and 'Stopped: ' + judge.stop}")
    for k, v in have.items():
        if not v["caught"]: print("  missed:", k, v["planted"])


if __name__ == "__main__": main()

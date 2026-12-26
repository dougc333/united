"""Free evaluation steps.  bin/py search_evals/evaluate.py questions | refresh | exam | search [--test]

questions  draw practice and test questions once (questions/questions.json); refuses to draw them again
refresh    work the answers out again on the current data and list what changed
exam       the grader's own exam
search     search scores on the practice questions. --test uses the frozen test questions: only at the end of a round
"""
import json
import sys

from provider_search import adapters
from provider_search.data import HOME, index_path, read_only
from provider_search.evals import exam, report

FILE = HOME / "questions/questions.json"
TEST = HOME / "held_out/test-200.json"        # not in the repository


def save(questions: list[dict]) -> None:
    FILE.parent.mkdir(exist_ok=True)
    TEST.parent.mkdir(exist_ok=True)
    for file, test in ((FILE, False), (TEST, True)):
        if part := [q for q in questions if (q["set"] == "test") == test]:
            file.write_text(json.dumps({"data": index_path().stem, "questions": part}, indent=1, ensure_ascii=False))


def load() -> dict:
    stored = json.loads(FILE.read_text())
    return {**stored, "questions": stored["questions"] + (json.loads(TEST.read_text())["questions"] if TEST.exists() else [])}


step = sys.argv[1] if len(sys.argv) > 1 else ""
if not index_path().exists():
    sys.exit("The provider data has changed or was never indexed. Run: bin/py search_evals/build.py")
con = read_only(index_path())
if step == "questions":
    if FILE.exists():
        sys.exit(f"{FILE} exists. The test questions are drawn only once; use refresh for new data.")
    save(adapters.run_make_questions(con))
elif step == "refresh":
    old = load()
    before = {q["id"]: json.dumps(q["key"], sort_keys=True) for q in old["questions"]}
    new = adapters.run_answer_keys(con, old["questions"])
    changed = [q for q in new if json.dumps(q["key"], sort_keys=True) != before[q["id"]]]
    save(new)
    print(f"{old['data']} -> {index_path().stem}: {len(changed)} of {len(new)} answers changed")
    for q in changed:
        now, was = q["key"]["providers"], json.loads(before[q["id"]])["providers"]
        print(f"  {q['id']}: {len(was)} -> {len(now)} providers", "" if now or q["mode"] == "none" else "  NO ANSWER ANY MORE: replace or drop this question")
elif step in ("exam", "search"):
    stored = load()
    if stored["data"] != index_path().stem:
        sys.exit("The answers belong to older data. Run: refresh")
    if step == "exam":
        r = exam.exam(con, stored["questions"])
        for name, outcomes in r["results"].items():
            print(f"{name:36}", outcomes)
        print("grader mistakes:", r["failures"][:10] or "none")
    else:
        which = "test" if "--test" in sys.argv else "practice"
        print(which, stored["data"])
        print(report.table(report.score(con, [q for q in stored["questions"] if q["set"] == which])))
else:
    print(__doc__)

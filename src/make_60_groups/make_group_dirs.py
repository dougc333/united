"""Create the group-NN-* folders for the ranked groups that have no folder yet (no LLM, no randomness).

    python make_group_dirs.py                 # dry run: prints what would be created, writes nothing
    python make_group_dirs.py --write         # create the missing folders
    python make_group_dirs.py --template 30   # group whose src/ is copied (default 30, the newest copy)
    python make_group_dirs.py --tail          # also make groups 59 and 60 from the long tail (PDFs in groups of <5)

Long tail split (deterministic, by the layout class already assigned): group 59 = the tail PDFs with text layouts
(single-column or two-column text), group 60 = the tail PDFs with table-heavy, graphic-heavy, fillable-form or scanned layouts.

Groups come from similar_harness_groups.assign() applied to similar_harness_features.json, so rank N -> group-NN-*.
Existing folders are never touched. Each new folder gets:
  files.txt, files.csv (path,pages,bytes,complexity_score,producer), README.md,
  src/{harness_text,qc,build_review,serve_review}.py copied from the template group with its group number, label, folder
  name and review port (8770 + N - 1) substituted, and an empty out/.
specs/ is not created: specs are drafts generated per PDF from the harness output, a later step.
Naming check: the slug rule must reproduce the names of the existing folders; the script stops if it does not.
"""
import argparse
import csv
import json
import re
import statistics as st
import sys
from pathlib import Path

import similar_harness_groups as grp
import similar_harness_report as rep

ROOT = rep.HERE
SRC_FILES = ("harness_text.py", "qc.py", "build_review.py", "serve_review.py")
PORT0 = 8770


def slug(type_: str, layout: str) -> str:
    t = type_.lower()
    m = re.fullmatch(r"other \((?:www\.)?([a-z]+)(?:\.[a-z]+)+\)", t)      # other (www.medicare.gov) -> other-medicare
    t = f"other {m.group(1)}" if m else t
    s = lambda x: re.sub(r"[^a-z0-9]+", "-", x).strip("-")
    return f"{s(t)}-{s(layout)}"


def label(type_: str, layout: str) -> str:
    return f"{type_}: {layout}"


def build(ranked: list[tuple], template_n: int, write: bool) -> None:
    existing = {int(m.group(1)): p for p in ROOT.glob("group-*") if (m := re.match(r"group-(\d+)-", p.name))}
    tmpl = existing.get(template_n)
    if not tmpl:
        sys.exit(f"template group {template_n} has no folder")
    # 1. naming check against the folders that exist
    bad = 0
    for i, (k, _) in enumerate(ranked, 1):
        if i in existing:
            want = f"group-{i:02d}-{slug(*k)}"
            if existing[i].name != want and i not in (1, 5):   # groups 1 and 5 predate the rule: folder 1 has no layout suffix, folder 5 lacks "eg-h"
                print(f"name mismatch: folder {existing[i].name} vs rule {want}")
                bad += 1
    if bad:
        sys.exit("slug rule does not reproduce the existing folder names; nothing created")

    # 2. what is missing
    todo = [(i, k, v) for i, (k, v) in enumerate(ranked, 1) if i not in existing]
    print(f"{len(ranked)} ranked groups, {len(existing)} folders exist, {len(todo)} to create "
          f"({'WRITING' if write else 'dry run'}); template: {tmpl.name}\n")
    old_n, old_label = f"{template_n}", None
    for f in SRC_FILES:
        if not (tmpl / "src" / f).exists():
            sys.exit(f"template is missing src/{f}")
    for i, (t, lay), v in todo:
        name = f"group-{i:02d}-{slug(t, lay)}"
        port = PORT0 + i - 1
        paths = sorted(Path(r["path"]).relative_to(ROOT).as_posix() for r in v)
        pages = sum(r["pages"] for r in v)
        print(f"  {name}: {len(v)} PDFs, {pages} pages, review port {port}")
        if not write:
            continue
        d = ROOT / name
        (d / "src").mkdir(parents=True)
        (d / "out").mkdir()
        (d / "files.txt").write_text("\n".join(paths) + "\n")
        by_path = {Path(r["path"]).relative_to(ROOT).as_posix(): r for r in v}
        with (d / "files.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["path", "pages", "bytes", "complexity_score", "producer"])
            for p in paths:
                r = by_path[p]
                w.writerow([p, r["pages"], r["bytes"], r["score"], r.get("producer", "")])
        for f in SRC_FILES:
            s = (tmpl / "src" / f).read_text()
            s = s.replace(tmpl.name, name)
            s = re.sub(rf"[Gg]roup {template_n}\b", lambda m: f"{m.group(0)[:5]} {i}", s)
            s = re.sub(r"(group \d+: |Group \d+ review: )[^\"')\n]*?(?=\)|</title>)", lambda m: m.group(1) + label(t, lay), s, count=1)
            s = s.replace(str(PORT0 + template_n - 1), str(port))
            (d / "src" / f).write_text(s)
        med = st.median(r["score"] for r in v)
        (d / "README.md").write_text(
            f"# Group {i}: {label(t, lay)}\n\n"
            f"{len(v)} PDFs listed in `files.txt` (`files.csv` adds pages, size and complexity score), {pages} pages, group {i} of the ranked groups in\n"
            f"`../similar_harness_spec.md` (median complexity score {med:.2f}). The folder was created by `src/make_60_groups/make_group_dirs.py`;\n"
            f"`src/` is a copy of group {template_n}'s harness (a single-column text reader), so for other layouts expect order or precision failures that need layout logic. No LLM is used.\n\n"
            "```bash\n"
            "python src/harness_text.py all    # render + check every PDF, writes processing-times.*\n"
            "python src/qc.py build            # qc-result.json, out/qc-base.json\n"
            "python src/build_review.py        # src/review.html\n"
            f"python src/serve_review.py        # http://127.0.0.1:{port}/src/review.html\n"
            "```\n\n`out/` and `src/review.html` are generated and not committed. No specs exist yet for this group.\n")
    if not write:
        print("\nDry run only. Re-run with --write to create these folders.")


def tail_groups(tail: list[dict]) -> list[tuple]:
    text = [r for r in tail if r["lay"] in ("single-column text", "two-column text")]
    other = [r for r in tail if r not in text]
    return [(("long tail", "text layouts"), text), (("long tail", "other layouts"), other)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--template", type=int, default=30)
    ap.add_argument("--tail", action="store_true", help="also create groups 59 and 60 from the long tail")
    a = ap.parse_args()
    ranked, tail = grp.assign(json.loads(rep.FEATS.read_text()))
    if a.tail:
        ranked = ranked + tail_groups(tail)
    build(ranked, a.template, a.write)


if __name__ == "__main__":
    main()

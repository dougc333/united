"""Show how the PDF groups are made and check that the result is repeatable (no LLM, no randomness).

    python similar_harness_groups.py              # algorithm summary, group table, repeatability + folder checks

Reuses the rules in similar_harness_report.py (doc_type, layout, ranking) so there is one source of truth.
The grouping is rule-based, not a clustering model: group = document type (regex on the path) x layout class (rules on
page features from similar_harness_scan.py). Same features file in -> same groups out.
"""
import collections
import hashlib
import json
import random
import statistics as st
from pathlib import Path

import similar_harness_report as rep

HERE = rep.HERE


def assign(records: list[dict]) -> tuple[list[tuple], list[dict]]:
    """Return (ranked groups [((type, layout), [records])], long-tail records). Pure function of the records."""
    recs = [dict(r, type=rep.doc_type(r), lay=rep.layout(r)) for r in records if "error" not in r and r.get("feat")]
    groups = collections.defaultdict(list)
    for r in recs:
        groups[(r["type"], r["lay"])].append(r)
    big = {k: v for k, v in groups.items() if len(v) >= 5}
    tail = [r for k, v in groups.items() if k not in big for r in v]
    # same ordering as the report; the key (type, layout) as last element makes ties deterministic
    ranked = sorted(big.items(), key=lambda kv: (st.median(r["score"] for r in kv[1]), rep.LAYOUT_RANK.index(kv[0][1]), kv[0]))
    return ranked, tail


def fingerprint(ranked: list[tuple]) -> str:
    """Hash of {rank: (group, sorted paths)} so two runs can be compared exactly."""
    body = [[i, k[0], k[1], sorted(r["path"] for r in v)] for i, (k, v) in enumerate(ranked, 1)]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()[:16]


def main() -> None:
    records = json.loads(rep.FEATS.read_text())
    ranked, tail = assign(records)
    print(f"{len(records)} PDFs scanned -> {len(ranked)} groups (>=5 PDFs) covering "
          f"{sum(len(v) for _, v in ranked)} PDFs; long tail {len(tail)}\n")

    print("Step 1  type   = first regex in similar_harness_report.TYPES that matches the lower-cased path")
    print("Step 2  layout = first rule that fires on the 3 sampled pages: scanned > form > table-heavy > graphic-heavy > two-column > single-column")
    print("Step 3  group  = (type, layout); groups with <5 PDFs go to the long tail")
    print("Step 4  rank   = median page-complexity score, then layout order (rank N -> folder group-NN-*)\n")
    print(f"{'rank':>4}  {'PDFs':>4}  {'median':>6}  group")
    for i, ((t, lay), v) in enumerate(ranked, 1):
        print(f"{i:>4}  {len(v):>4}  {st.median(r['score'] for r in v):>6.2f}  {t}: {lay}")

    # 1. repeatability: shuffle the input order several times, groups and ranks must not change
    base = fingerprint(ranked)
    same = True
    for seed in range(5):
        shuffled = records[:]
        random.Random(seed).shuffle(shuffled)
        same &= fingerprint(assign(shuffled)[0]) == base
    print(f"\nRepeatability from the saved features (5 shuffled inputs): {'identical' if same else 'DIFFERENT'} (fingerprint {base})")

    # 2. does the saved similar_harness_spec.md still match what the code produces now?
    spec = (HERE / "similar_harness_spec.md").read_text()
    in_spec = sum(f"| {i} | {t}: {lay} | {len(v)} |" in spec for i, ((t, lay), v) in enumerate(ranked, 1))
    print(f"Rows of similar_harness_spec.md matching the recomputed groups: {in_spec}/{len(ranked)}")

    # 3. do the built group-NN folders hold exactly the PDFs of the recomputed group with that rank?
    print("\nBuilt folders vs recomputed groups:")
    bad = 0
    for i, (k, v) in enumerate(ranked, 1):
        folders = sorted(HERE.glob(f"group-{i:02d}-*"))
        if not folders:
            continue
        listed = {l.strip() for l in (folders[0] / "files.txt").read_text().splitlines() if l.strip()}
        want = {Path(r["path"]).relative_to(HERE).as_posix() for r in v}
        ok = listed == want
        bad += not ok
        if not ok:
            print(f"  {folders[0].name}: folder {len(listed)} PDFs, recomputed {len(want)} "
                  f"(only in folder {len(listed - want)}, only recomputed {len(want - listed)})")
    print(f"  {'all built folders match' if not bad else f'{bad} folder(s) differ (listed above)'}")


if __name__ == "__main__":
    main()

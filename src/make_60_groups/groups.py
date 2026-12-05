#!/usr/bin/env python3
"""Group PDFs by (document type x layout class), write reports, create group folders, and export layouts.

Subcommands:
    bin/py src/make_60_groups/groups.py report
    bin/py src/make_60_groups/groups.py summary
    bin/py src/make_60_groups/groups.py make-dirs [--write] [--template 30] [--tail]
    bin/py src/make_60_groups/groups.py layouts
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import random
import re
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FEATS = ROOT / "similar_harness_features.json"
SPEC_MD = ROOT / "similar_harness_spec.md"
LAYOUTS_OUT = ROOT / "pdf-layouts.json"
SRC_FILES = ("harness_text.py", "qc.py", "build_review.py", "serve_review.py")
PORT0 = 8770

TYPES = [
    ("newsletter", r"newsletter"),
    ("evidence-of-coverage (EG-H####)", r"-eg-h\d|\beg-h\d"),
    ("pre-sale material", r"pre-sale|presale"),
    ("drug list / formulary", r"pdl|drug-list|druglist|formulary|prescription-drug|updates-to-your-prescription"),
    ("provider directory", r"directory"),
    ("individual & family plan (IFP) docs", r"\bifp|ifp-|ifp\d"),
    ("sample medical policy", r"medical-policy|sample-medical"),
    ("member handbook / getting started", r"handbook|getting-started|member-guide|member-handbook"),
    ("forms", r"form(?!ula)|reimbursement|claim|authorization|enrol"),
    ("flyer / brochure / one-pager", r"flyer|flier|brochure|one-pager|onepager|poster|postcard"),
    ("summary / benefits / plan documents", r"summary|benefit|plan-doc|options-ppo|sbc|coverage"),
    ("notices / letters / addenda", r"notice|letter|addendum|update|bulletin|alert"),
    ("studies / reports / articles", r"study|report|article|survey|research|white-?paper|ey-|minutes|analysis"),
    ("guides / how-to", r"guide|how-to|faq|tip|manual"),
]

HARNESS = {
    "single-column text": "PyMuPDF line/heading/list reader (as harness_fullpage); no tables or columns to handle.",
    "two-column text": "Column-aware reader (XY-cut by gutter, left column then right), plus headings and lists.",
    "table-heavy": "Table harness (find_tables + header stacking, wrapped-row merge, page-break continuation) plus text blocks.",
    "fillable form": "Form harness (widgets + labels, harness_form.py) plus text blocks.",
    "graphic-heavy": "Text blocks plus image/figure placement; figures need a separate figure spec, text order needs care.",
    "scanned / image-only": "OCR first (not a PyMuPDF-only harness); then treat the OCR output as one of the layouts above.",
}
LAYOUT_RANK = list(HARNESS)


def doc_type(r: dict) -> str:
    p = re.sub(r"[_\s%]+", "-", r["path"].lower().split("/pdfs/", 1)[1])
    return next((n for n, rx in TYPES if re.search(rx, p)), f"other ({r['host']})" if r["host"] != "www.uhc.com" else "other (uhc.com)")


def layout(r: dict) -> str:
    f = r["feat"]
    n = len(f)
    if not f or sum(x["has_text"] for x in f) <= n / 2:
        return "scanned / image-only"
    if any(x["widgets"] for x in f):
        return "fillable form"
    if sum(bool(x["tables"] or x["table_like"] > 0.25) for x in f) >= max(1, n / 2):
        return "table-heavy"
    if sum(x["img_ratio"] > 0.25 or x["drawings"] > 150 for x in f) >= max(1, n / 2):
        return "graphic-heavy"
    if any(x["two_col"] for x in f):
        return "two-column text"
    return "single-column text"


def load_features() -> list[dict]:
    out = []
    for r in json.loads(FEATS.read_text()):
        f = r.get("feat")
        if f and len(f) == r.get("pages") and len(f) >= len(r["sampled"]):
            r["all_feat"], r["feat"] = f, [f[i] for i in r["sampled"]]
        out.append(r)
    return out


def assign(records: list[dict]) -> tuple[list[tuple], list[dict]]:
    recs = [dict(r, type=doc_type(r), lay=layout(r)) for r in records if "error" not in r and r.get("feat")]
    groups: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for r in recs:
        groups[(r["type"], r["lay"])].append(r)
    big = {k: v for k, v in groups.items() if len(v) >= 5}
    tail = [r for k, v in groups.items() if k not in big for r in v]
    ranked = sorted(big.items(), key=lambda kv: (st.median(r["score"] for r in kv[1]), LAYOUT_RANK.index(kv[0][1]), kv[0]))
    return ranked, tail


def fingerprint(ranked: list[tuple]) -> str:
    body = [[i, k[0], k[1], sorted(r["path"] for r in v)] for i, (k, v) in enumerate(ranked, 1)]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()[:16]


def slug(type_: str, lay: str) -> str:
    t = type_.lower()
    m = re.fullmatch(r"other \((?:www\.)?([a-z]+)(?:\.[a-z]+)+\)", t)
    t = f"other {m.group(1)}" if m else t
    clean = lambda x: re.sub(r"[^a-z0-9]+", "-", x).strip("-")
    return f"{clean(t)}-{clean(lay)}"


def _pct(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(int(len(s) * q), len(s) - 1)]


# ---------------------------------------------------------------- subcommands
def cmd_report() -> None:
    records = load_features()
    ranked, tail = assign(records)
    valid = [r for r in records if "error" not in r and r.get("feat")]
    for r in valid:
        r["lay"] = layout(r)

    lines = [
        f"# Similar-document groups for harness building: {ROOT / 'pdfs'}", "",
        f"Scanned {len(valid):,} PDFs. Generated by `src/make_60_groups/scan.py` and `groups.py report`. No LLM was used.", "",
        "## Overview", "", "| Layout class | PDFs | Median score |", "|---|---|---|",
    ]
    for lay in LAYOUT_RANK:
        xs = [r["score"] for r in valid if r["lay"] == lay]
        if xs:
            lines.append(f"| {lay} | {len(xs):,} | {st.median(xs):.2f} |")
    lines += [
        "", f"{sum(len(v) for _, v in ranked):,} of {len(valid):,} PDFs fall into the {len(ranked)} groups below; {len(tail):,} are in the long tail.", "",
        "## Ranked groups (simplest page content first)", "",
        "| Rank | Group | PDFs | Median score (p25-p75) | Pages median (range) | Consistency |",
        "|---|---|---|---|---|---|",
    ]
    for i, ((t, lay), v) in enumerate(ranked, 1):
        sc = [r["score"] for r in v]
        pg = [r["pages"] for r in v]
        mode = collections.Counter((r["producer"], tuple(r["page_size"])) for r in v).most_common(1)[0][1] / len(v)
        lines.append(
            f"| {i} | {t}: {lay} | {len(v)} | {st.median(sc):.2f} ({_pct(sc, .25):.2f}-{_pct(sc, .75):.2f}) | "
            f"{int(st.median(pg))} ({min(pg)}-{max(pg)}) | {mode:.0%} |"
        )
    SPEC_MD.write_text("\n".join(lines) + "\n")
    print(f"wrote {SPEC_MD}: {len(ranked)} groups cover {sum(len(v) for _, v in ranked)} of {len(valid)} PDFs; tail {len(tail)}")


def cmd_summary() -> None:
    records = load_features()
    ranked, tail = assign(records)
    print(f"{len(records)} PDFs scanned -> {len(ranked)} groups (>=5 PDFs) covering {sum(len(v) for _, v in ranked)} PDFs; long tail {len(tail)}\n")
    print(f"{'rank':>4}  {'PDFs':>4}  {'median':>6}  group")
    for i, ((t, lay), v) in enumerate(ranked, 1):
        print(f"{i:>4}  {len(v):>4}  {st.median(r['score'] for r in v):>6.2f}  {t}: {lay}")

    base = fingerprint(ranked)
    same = all(fingerprint(assign(random.Random(s).sample(records, len(records)))[0]) == base for s in range(5))
    print(f"\nRepeatability (5 shuffles): {'identical' if same else 'DIFFERENT'} ({base})")

    bad = 0
    for i, (_, v) in enumerate(ranked, 1):
        folders = sorted(ROOT.glob(f"group-{i:02d}-*"))
        if not folders:
            continue
        listed = {l.strip() for l in (folders[0] / "files.txt").read_text().splitlines() if l.strip()}
        want = {Path(r["path"]).relative_to(ROOT).as_posix() for r in v}
        if listed != want:
            bad += 1
            print(f"  {folders[0].name}: folder {len(listed)} vs recomputed {len(want)}")
    print("  all built folders match" if not bad else f"  {bad} folder(s) differ")


def cmd_make_dirs(template_n: int, write: bool, include_tail: bool) -> None:
    ranked, tail = assign(load_features())
    if include_tail:
        text = [r for r in tail if r["lay"] in ("single-column text", "two-column text")]
        other = [r for r in tail if r not in text]
        ranked = ranked + [(("long tail", "text layouts"), text), (("long tail", "other layouts"), other)]

    existing = {int(m.group(1)): p for p in ROOT.glob("group-*") if (m := re.match(r"group-(\d+)-", p.name))}
    tmpl = existing.get(template_n)
    if not tmpl:
        sys.exit(f"template group {template_n} has no folder")
    todo = [(i, k, v) for i, (k, v) in enumerate(ranked, 1) if i not in existing]
    print(f"{len(ranked)} groups, {len(existing)} exist, {len(todo)} to create ({'WRITING' if write else 'dry run'})")
    for i, (t, lay), v in todo:
        name = f"group-{i:02d}-{slug(t, lay)}"
        port = PORT0 + i - 1
        paths = sorted(Path(r["path"]).relative_to(ROOT).as_posix() for r in v)
        pages = sum(r["pages"] for r in v)
        print(f"  {name}: {len(v)} PDFs, {pages} pages, port {port}")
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
            s = (tmpl / "src" / f).read_text().replace(tmpl.name, name).replace(str(PORT0 + template_n - 1), str(port))
            s = re.sub(rf"[Gg]roup {template_n}\b", lambda m: f"{m.group(0)[:5]} {i}", s)
            (d / "src" / f).write_text(s)


def cmd_layouts() -> None:
    feats = load_features()
    full = {
        Path(r["path"]).relative_to(ROOT).as_posix(): [i + 1 for i, x in enumerate(r["all_feat"]) if x["two_col"]]
        for r in feats if "all_feat" in r
    }
    if not full and LAYOUTS_OUT.exists():
        full = {r["path"]: r["two_col_pages"] for r in json.loads(LAYOUTS_OUT.read_text()) if r.get("scan") == "all"}
    rows = []
    for r in feats:
        rel = Path(r["path"]).relative_to(ROOT).as_posix()
        sampled = [p + 1 for p, x in zip(r["sampled"], r["feat"]) if x["two_col"]]
        rows.append({
            "path": rel, "layout": layout(r), "two_col_pages": full.get(rel, sampled),
            "scan": "all" if rel in full else "sampled", "two_col_sampled_pages": sampled,
            "sampled_pages": [p + 1 for p in r["sampled"]], "pages": r["pages"],
        })
    rows.sort(key=lambda x: x["path"])
    LAYOUTS_OUT.write_text("[\n" + ",\n".join(json.dumps(x) for x in rows) + "\n]\n")
    print(f"{len(rows)} PDFs -> {LAYOUTS_OUT} ({sum(bool(x['two_col_pages']) for x in rows)} with two-column pages)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("report")
    sub.add_parser("summary")
    sub.add_parser("layouts")
    p_mk = sub.add_parser("make-dirs")
    p_mk.add_argument("--write", action="store_true")
    p_mk.add_argument("--template", type=int, default=30)
    p_mk.add_argument("--tail", action="store_true")
    a = ap.parse_args()
    if a.cmd == "report":
        cmd_report()
    elif a.cmd == "summary":
        cmd_summary()
    elif a.cmd == "layouts":
        cmd_layouts()
    else:
        cmd_make_dirs(a.template, a.write, a.tail)


if __name__ == "__main__":
    main()

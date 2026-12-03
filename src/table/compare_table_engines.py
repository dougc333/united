#!/usr/bin/env python3
"""Compare the PyMuPDF and Docling table extractions written by src/table/extract_tables.py.

    python3 src/table/compare_table_engines.py            # writes table-extraction/comparison.md and comparison.csv

Only PDFs that both engines finished (tables.json present) are compared, so it can run while Docling is still going.
For each page, tables from the two engines are paired greedily by cell-text overlap:

  similarity = shared non-empty cells / larger of the two cell counts   (cells lower-cased, whitespace collapsed,
               counted as a multiset, so repeated cells like "$0" count each time)

A pair with similarity >= 0.9 is a "close match"; the same row x column shape is reported separately. Tables left
unpaired are "only PyMuPDF" or "only Docling". Pure standard library; no LLM; no judgement of which engine is right
(that needs a person looking at the page), only how much they agree.
"""
from __future__ import annotations

import csv
import json
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "table-extraction"
CLOSE = 0.9
SPACE = re.compile(r"\s+")


def load(folder: Path, meta: dict) -> list[dict]:
    out = []
    for t in meta["tables"]:
        with (folder / f"{t['file']}.csv").open(newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        cells = Counter(SPACE.sub(" ", c).strip().lower() for r in rows for c in r)
        cells.pop("", None)
        out.append({"file": t["file"], "page": t["page"], "rows": t["rows"], "cols": t["cols"], "cells": cells})
    return out


def sim(a: Counter, b: Counter) -> float:
    na, nb = sum(a.values()), sum(b.values())
    return sum((a & b).values()) / max(na, nb) if max(na, nb) else 1.0


def pair_page(pm: list[dict], dl: list[dict]):
    """Greedy best-first pairing; returns (pairs[(pm, dl, sim)], only_pm, only_dl)."""
    cand = sorted(((sim(p["cells"], d["cells"]), i, j) for i, p in enumerate(pm) for j, d in enumerate(dl)), reverse=True)
    used_p, used_d, pairs = set(), set(), []
    for s, i, j in cand:
        if i in used_p or j in used_d or s == 0:
            continue
        used_p.add(i), used_d.add(j)
        pairs.append((pm[i], dl[j], s))
    return pairs, [p for i, p in enumerate(pm) if i not in used_p], [d for j, d in enumerate(dl) if j not in used_d]


def main() -> None:
    rows_out, per_group = [], defaultdict(lambda: Counter())
    only_pm, only_dl, docs, skipped = [], [], 0, Counter()
    sims_by_group = defaultdict(list)
    for pm_meta_path in sorted((EXT / "pymupdf").glob("*/*/tables.json")):
        group, doc = pm_meta_path.parent.parent.name, pm_meta_path.parent.name
        dl_dir = EXT / "docling" / group / doc
        if not (dl_dir / "tables.json").exists():
            skipped["docling not finished"] += 1
            continue
        pm_meta, dl_meta = json.loads(pm_meta_path.read_text()), json.loads((dl_dir / "tables.json").read_text())
        if dl_meta.get("errors"):
            skipped["docling error"] += 1
            continue
        docs += 1
        pm, dl = load(pm_meta_path.parent, pm_meta), load(dl_dir, dl_meta)
        by_page = defaultdict(lambda: ([], []))
        for t in pm:
            by_page[t["page"]][0].append(t)
        for t in dl:
            by_page[t["page"]][1].append(t)
        g = per_group[group]
        g["pdfs"] += 1
        g["pymupdf_tables"] += len(pm)
        g["docling_tables"] += len(dl)
        for page, (p_list, d_list) in sorted(by_page.items()):
            pairs, op, od = pair_page(p_list, d_list)
            for p, d, s in pairs:
                same_shape = (p["rows"], p["cols"]) == (d["rows"], d["cols"])
                g["pairs"] += 1
                g["close"] += s >= CLOSE
                g["same_shape"] += same_shape
                sims_by_group[group].append(s)
                rows_out.append([group, doc, page, p["file"], d["file"], round(s, 3), f"{p['rows']}x{p['cols']}",
                                 f"{d['rows']}x{d['cols']}", same_shape])
            for p in op:
                g["only_pymupdf"] += 1
                only_pm.append((group, doc, p["file"], p["rows"], p["cols"]))
            for d in od:
                g["only_docling"] += 1
                only_dl.append((group, doc, d["file"], d["rows"], d["cols"]))

    with (EXT / "comparison.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "pdf", "page", "pymupdf_table", "docling_table", "similarity", "pymupdf_shape", "docling_shape", "same_shape"])
        w.writerows(rows_out)

    tot = Counter()
    for g in per_group.values():
        tot.update(g)
    allsim = [r[5] for r in rows_out]
    L = ["# PyMuPDF vs Docling table extraction", "",
         f"Compared {docs} PDFs that both engines finished (skipped: {dict(skipped) or 'none'}). Source: "
         "`src/table/compare_table_engines.py`. Similarity = shared non-empty cells / the larger table's cell count "
         f"(lower-cased, whitespace collapsed); close match = similarity >= {CLOSE}. This measures agreement, not which "
         "engine is right.", "",
         "## Overall", "",
         f"- PyMuPDF found **{tot['pymupdf_tables']}** tables, Docling **{tot['docling_tables']}**.",
         f"- **{tot['pairs']}** tables paired by page and content; **{tot['close']}** "
         f"({tot['close'] / max(tot['pairs'], 1):.0%}) are close matches, **{tot['same_shape']}** "
         f"({tot['same_shape'] / max(tot['pairs'], 1):.0%}) have the same rows x columns.",
         f"- Median similarity of pairs: {st.median(allsim):.2f}." if allsim else "- No pairs yet.",
         f"- Only PyMuPDF: **{tot['only_pymupdf']}** tables. Only Docling: **{tot['only_docling']}** tables.", "",
         "## By group", "",
         "| Group | PDFs | PyMuPDF tables | Docling tables | Paired | Close | Same shape | Median sim | Only PyMuPDF | Only Docling |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for grp, g in sorted(per_group.items()):
        sims = sims_by_group[grp]
        L.append(f"| {grp} | {g['pdfs']} | {g['pymupdf_tables']} | {g['docling_tables']} | {g['pairs']} | {g['close']} | "
                 f"{g['same_shape']} | {st.median(sims):.2f} |" .replace("| nan", "| -") if sims else
                 f"| {grp} | {g['pdfs']} | {g['pymupdf_tables']} | {g['docling_tables']} | 0 | 0 | 0 | - |")
        L[-1] += f" {g['only_pymupdf']} | {g['only_docling']} |"
    worst = sorted(rows_out, key=lambda r: r[5])[:15]
    L += ["", "## 15 least similar pairs (look at these first)", "", "| Similarity | PDF | Page | PyMuPDF | Docling |", "|---:|---|---:|---|---|"]
    L += [f"| {r[5]} | {r[0][:8]}/{r[1]} | {r[2]} | {r[3]} ({r[6]}) | {r[4]} ({r[7]}) |" for r in worst]
    big_dl = sorted(only_dl, key=lambda r: -r[3] * r[4])[:10]
    big_pm = sorted(only_pm, key=lambda r: -r[3] * r[4])[:10]
    L += ["", "## Largest tables found by only one engine", "", "**Only Docling**", ""]
    L += [f"- {g[:8]}/{d} {f} ({r}x{c})" for g, d, f, r, c in big_dl] or ["- none"]
    L += ["", "**Only PyMuPDF**", ""]
    L += [f"- {g[:8]}/{d} {f} ({r}x{c})" for g, d, f, r, c in big_pm] or ["- none"]
    (EXT / "comparison.md").write_text("\n".join(L) + "\n")
    print(f"{docs} PDFs compared, {tot['pairs']} pairs ({tot['close']} close), only PyMuPDF {tot['only_pymupdf']}, "
          f"only Docling {tot['only_docling']}; wrote {EXT / 'comparison.md'} and comparison.csv")


if __name__ == "__main__":
    main()

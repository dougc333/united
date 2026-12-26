#!/usr/bin/env python3
"""Score the router, PyMuPDF and Docling against the human labels in labels.json.

  python3 rsi/eval/score.py                    # report to the console and rsi/eval/score_report.md
  python3 rsi/eval/score.py --labels FILE      # score a different labels file (used for testing)

Ground truth is the blind page label: table -> positive, no_table -> negative; "unsure" pages are counted but not scored.
Pages peeked before labelling are excluded from the headline numbers (they are scored in a separate section).
Predictions: router = route_category == native_tables; PyMuPDF / Docling = found at least one table on the page.
Intervals are 95% Wilson. The sample is stratified, not drawn from the corpus, so precision and the false-positive
rate describe THIS sample; do not read them as corpus rates. Per-slice and per-stratum rows show where errors sit.
Stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def rate(k: int, n: int) -> str:
    if n == 0:
        return "n/a (0)"
    lo, hi = wilson(k, n)
    return f"{k / n:.0%} ({k}/{n}, {lo:.0%}-{hi:.0%})"


def confusion(rows: list[tuple[bool, bool]]) -> dict:
    tp = sum(1 for p, t in rows if p and t)
    fp = sum(1 for p, t in rows if p and not t)
    fn = sum(1 for p, t in rows if not p and t)
    tn = sum(1 for p, t in rows if not p and not t)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def metrics_lines(c: dict) -> list[str]:
    return [
        f"| TP {c['tp']} | FP {c['fp']} | FN {c['fn']} | TN {c['tn']} |",
        f"precision {rate(c['tp'], c['tp'] + c['fp'])} · recall {rate(c['tp'], c['tp'] + c['fn'])} · "
        f"false-positive rate {rate(c['fp'], c['fp'] + c['tn'])}",
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=str(HERE / "labels.json"))
    ap.add_argument("--out", default=str(HERE / "score_report.md"))
    a = ap.parse_args()

    labels = json.loads(Path(a.labels).read_text()) if Path(a.labels).exists() else {}
    manifest = {p["dedup_key"]: p for p in json.loads((HERE / "sample_manifest.json").read_text())["pages"]}
    results = {}
    rp = HERE / "sample_results.jsonl"
    if rp.exists():
        results = {r["dedup_key"]: r for r in (json.loads(l) for l in rp.read_text().splitlines() if l.strip())}

    pages = []  # joined, scored pages
    unsure = peeked_only = 0
    for key, lab in labels.items():
        m, r = manifest.get(key), results.get(key)
        if not m:
            continue
        if not lab.get("label"):
            peeked_only += 1
            continue
        if lab["label"] == "unsure":
            unsure += 1
            continue
        if not r or r.get("error") or r.get("pymupdf") is None or r.get("docling") is None:
            continue
        pages.append({"truth": lab["label"] == "table", "peeked": bool(lab.get("peeked")), "m": m, "r": r,
                      "ratings": lab.get("detectors") or {}})

    L: list[str] = ["# Table eval: scoring report", ""]
    total = len(manifest)
    L.append(f"{len(labels)} pages with a label record of {total} in the sample · scored {len(pages)} · "
             f"unsure {unsure} · peeked without a label {peeked_only}")
    if not pages:
        L += ["", "No scored labels yet. Label pages in the review UI (http://127.0.0.1:8795), then re-run this script."]
        text = "\n".join(L)
        print(text)
        Path(a.out).write_text(text + "\n")
        return 0

    def section(title: str, rows: list[dict]) -> None:
        L.extend(["", f"## {title} ({len(rows)} pages, {sum(p['truth'] for p in rows)} with a table)", ""])
        if not rows:
            L.append("none")
            return
        preds = {
            "router (native_tables)": lambda p: p["m"]["router_category"] == "native_tables",
            "PyMuPDF find_tables": lambda p: len(p["r"]["pymupdf"]) > 0,
            "Docling": lambda p: len(p["r"]["docling"]) > 0,
            "either detector": lambda p: len(p["r"]["pymupdf"]) > 0 or len(p["r"]["docling"]) > 0,
            "both detectors": lambda p: len(p["r"]["pymupdf"]) > 0 and len(p["r"]["docling"]) > 0,
        }
        for name, f in preds.items():
            c = confusion([(f(p), p["truth"]) for p in rows])
            L.append(f"**{name}**  " + "  ".join(metrics_lines(c)))
            L.append("")

    blind = [p for p in pages if not p["peeked"]]
    peek = [p for p in pages if p["peeked"]]
    for sp in ("tune", "heldout"):
        section(f"{sp}, blind labels", [p for p in blind if p["m"]["split"] == sp])
    if peek:
        section("peeked before labelling (not blind, do not use for tuning claims)", peek)

    # where the router errs
    L += ["", "## Router errors by router stratum (blind + peeked, all splits)", "",
          "| stratum | pages | with a table | router says table | false positives | false negatives |", "|---|---|---|---|---|---|"]
    for s in sorted({p["m"]["router_stratum"] or "(none)" for p in pages}):
        rows = [p for p in pages if (p["m"]["router_stratum"] or "(none)") == s]
        rt = [p["m"]["router_category"] == "native_tables" for p in rows]
        fp = sum(1 for p, t in zip(rows, rt) if t and not p["truth"])
        fn = sum(1 for p, t in zip(rows, rt) if not t and p["truth"])
        L.append(f"| {s} | {len(rows)} | {sum(p['truth'] for p in rows)} | {sum(rt)} | {fp} | {fn} |")

    L += ["", "## By sample slice", "", "| slice | pages | with a table | router right | PyMuPDF right | Docling right |", "|---|---|---|---|---|---|"]
    for s in sorted({p["m"]["slice"] for p in pages}):
        rows = [p for p in pages if p["m"]["slice"] == s]
        rr = sum((p["m"]["router_category"] == "native_tables") == p["truth"] for p in rows)
        pr = sum((len(p["r"]["pymupdf"]) > 0) == p["truth"] for p in rows)
        dr = sum((len(p["r"]["docling"]) > 0) == p["truth"] for p in rows)
        L.append(f"| {s} | {len(rows)} | {sum(p['truth'] for p in rows)} | {rate(rr, len(rows))} | {rate(pr, len(rows))} | {rate(dr, len(rows))} |")

    # per-detector box/table ratings (only pages the reviewer rated)
    L += ["", "## Detector ratings (box and table quality, from the review UI)", "", "| detector | rated | ok | wrong | missed | na |", "|---|---|---|---|---|---|"]
    for d in ("pymupdf", "docling"):
        c = collections.Counter(p["ratings"].get(d) for p in pages if p["ratings"].get(d))
        n = sum(c.values())
        L.append(f"| {d} | {n} | {rate(c['ok'], n - c['na'])} | {c['wrong']} | {c['missed']} | {c['na']} |")
    L.append("")
    L.append("`ok` rate excludes `na`. `wrong` = a bad box or table. `missed` = a real table the detector did not find.")

    # every disagreement between the router and the label, so they can be inspected
    bad = [p for p in pages if (p["m"]["router_category"] == "native_tables") != p["truth"]]
    L += ["", f"## Router errors to inspect ({len(bad)})", ""]
    for p in sorted(bad, key=lambda p: (p["m"]["split"], p["m"]["rel_path"], p["m"]["page"]))[:60]:
        kind = "false positive" if p["m"]["router_category"] == "native_tables" else "false negative"
        L.append(f"- {kind} · {p['m']['split']} · {p['m']['router_stratum']} · {p['m']['rel_path'].split('/')[-1]} p{p['m']['page']}")
    if len(bad) > 60:
        L.append(f"- … {len(bad) - 60} more")

    L += ["", "Notes: intervals are 95% Wilson. The sample is stratified by slice, so precision and false-positive rates are for this sample, not the corpus.",
          "Tune thresholds on the tune split only and quote held-out numbers once, at the end."]
    text = "\n".join(L)
    print(text)
    Path(a.out).write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

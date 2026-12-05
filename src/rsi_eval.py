#!/usr/bin/env python3
"""RSI Gold-Box Evaluator: scores the deterministic Student detector against dedup/gold-boxes.json.

    bin/py src/rsi_eval.py                                    # live PyMuPDF + detector_config + boxes.py
    bin/py src/rsi_eval.py --baseline dedup/rsi-eval-v0.json  # accept/rollback gate check
    python3 src/rsi_eval.py --offline                         # score stored engine_boxes (no PyMuPDF)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "dedup"
SEED = DEDUP / "seed-set.json"
GOLD = DEDUP / "gold-boxes.json"

for _p in (ROOT / "src", ROOT / "src" / "dedup", ROOT / "src" / "table"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def iou(a: list[float], b: list[float]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)
    area_b = max((b[2] - b[0]) * (b[3] - b[1]), 1e-6)
    return inter / max(area_a + area_b - inter, 1e-6)


def match_boxes(pred: list[dict], gold: list[dict], iou_thr: float) -> dict:
    """Greedy 1-to-1 matching of predicted boxes to gold boxes by descending IoU."""
    pairs = []
    for pi, p in enumerate(pred):
        for gi, g in enumerate(gold):
            pairs.append((iou(p["bbox"], g["bbox"]), pi, gi))
    pairs.sort(reverse=True)
    used_p, used_g, matched_ious = set(), set(), []
    for score, pi, gi in pairs:
        if score < iou_thr or pi in used_p or gi in used_g:
            continue
        used_p.add(pi)
        used_g.add(gi)
        matched_ious.append(score)
    tp = len(matched_ious)
    fp = len(pred) - tp
    fn = len(gold) - tp
    best_any = max((s for s, _, _ in pairs), default=0.0)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "ious": matched_ious,
        "best_iou": round(best_any, 3),
        "exact_page": fp == 0 and fn == 0,
    }


def predict_live(pdf_rel: str, page_no: int, group: str) -> tuple[list[dict], str | None]:
    import pymupdf
    import boxes
    import detector_config
    import extract

    with pymupdf.open(ROOT / pdf_rel) as doc:
        if not 1 <= page_no <= len(doc):
            return [], None
        first_size = (doc[0].rect.width, doc[0].rect.height)
        cfg = detector_config.load_config(
            f"{group}/{pdf_rel}",
            producer=doc.metadata.get("producer", ""),
            page_size=first_size,
        )
        page = doc[page_no - 1]
        pw = round(page.rect.width, 2)
        out = []
        for tab, strat in extract._page_tables(page, cfg):
            rows = extract.clean_rows(tab.extract())
            if not rows:
                continue
            raw_bbox = [round(v, 2) for v in tab.bbox]
            fn = boxes.footnote(page, raw_bbox, pw, cfg=cfg)
            full_bbox = [raw_bbox[0], raw_bbox[1], raw_bbox[2], max(raw_bbox[3], fn["y1"])] if fn else raw_bbox
            nonempty_rows = [r for r in rows if any(c for c in r)]
            ncols = max((len(r) for r in nonempty_rows), default=0)
            filled = [c for r in nonempty_rows for c in r if c]
            col_ch = [sum(len(r[c]) for r in nonempty_rows if c < len(r)) for c in range(ncols)]
            out.append({
                "bbox": full_bbox,
                "table_bottom": raw_bbox[3],
                "strategy": strat,
                "rows": len(nonempty_rows),
                "cols": ncols,
                "filled": len(filled),
                "empty_ratio": round(1.0 - len(filled) / max(len(nonempty_rows) * ncols, 1), 2),
                "avg_words": round(sum(len(c.split()) for c in filled) / max(len(filled), 1), 1),
                "max_col_share": round(max(col_ch, default=0) / max(sum(col_ch), 1), 2),
                "sample": " | ".join(filled[:3])[:70],
                "has_footnote": bool(fn),
            })
        return out, cfg.get("family")


def summarize(records: list[dict]) -> dict:
    tp = sum(r["tp"] for r in records)
    fp = sum(r["fp"] for r in records)
    fn = sum(r["fn"] for r in records)
    ious = [x for r in records for x in r["ious"]]
    exact = sum(1 for r in records if r["exact_page"])
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return {
        "pages": len(records),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "mean_iou": round(sum(ious) / len(ious), 4) if ious else 0.0,
        "exact_page_rate": round(exact / len(records), 4) if records else 0.0,
    }


def gate_decision(curr: dict, prev: dict) -> dict:
    """PLAN.md Section 5 accept/rollback gate: dev F1 must improve >= 0.005 without holdout dropping > 0.01."""
    d_dev = round(curr["dev"]["f1"] - prev["dev"]["f1"], 4)
    d_hold = round(curr["holdout"]["f1"] - prev["holdout"]["f1"], 4)
    accepted = d_dev >= 0.005 and d_hold >= -0.01
    reason = (
        f"ACCEPT: dev F1 {d_dev:+.4f}, holdout F1 {d_hold:+.4f}"
        if accepted
        else f"ROLLBACK: dev F1 {d_dev:+.4f} (need >= +0.005), holdout F1 {d_hold:+.4f} (need >= -0.01)"
    )
    return {"accepted": accepted, "delta_dev_f1": d_dev, "delta_holdout_f1": d_hold, "reason": reason}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iou", type=float, default=0.70, help="IoU threshold for a matched table box (default: 0.70)")
    ap.add_argument("--offline", action="store_true", help="Score stored engine_boxes in gold-boxes.json without running PyMuPDF")
    ap.add_argument("--baseline", type=Path, help="Previous rsi-eval JSON to run accept/rollback gate against")
    ap.add_argument("--out", type=Path, default=DEDUP / "rsi-eval-latest.json")
    a = ap.parse_args()

    seed = {s["id"]: s for s in json.loads(SEED.read_text())}
    gold = json.loads(GOLD.read_text())

    t0 = time.perf_counter()
    results = []
    for key, rec in sorted(gold.items()):
        if rec.get("status") == "unsure":
            continue
        meta = seed.get(key, {})
        pdf, page = rec["pdf"], int(rec["page"])
        layout = meta.get("layout", "unknown")
        group = meta.get("group", "")
        split = meta.get("split", "dev")
        gboxes = rec.get("boxes") or []

        if a.offline:
            pboxes = rec.get("engine_boxes") or []
            family = None
        else:
            pboxes, family = predict_live(pdf, page, group)

        m = match_boxes(pboxes, gboxes, a.iou)
        results.append({
            "id": key,
            "pdf": pdf,
            "page": page,
            "layout": layout,
            "group": group,
            "family": family,
            "split": split,
            "gold_status": rec["status"],
            "gold_boxes": len(gboxes),
            "pred_boxes": len(pboxes),
            "pred_meta": [
                {k: p.get(k) for k in ("rows", "cols", "filled", "empty_ratio", "avg_words", "max_col_share", "strategy", "sample")}
                for p in pboxes
            ],
            **m,
        })

    elapsed = round(time.perf_counter() - t0, 2)
    by_split = {
        "all": summarize(results),
        "dev": summarize([r for r in results if r["split"] == "dev"]),
        "holdout": summarize([r for r in results if r["split"] == "holdout"]),
    }
    by_layout = {}
    layouts = sorted({r["layout"] for r in results})
    for lay in layouts:
        by_layout[lay] = summarize([r for r in results if r["layout"] == lay])

    failures = [
        {k: r[k] for k in ("id", "layout", "split", "gold_boxes", "pred_boxes", "fp", "fn", "best_iou", "pred_meta")}
        for r in results
        if not r["exact_page"]
    ]

    report = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": "offline_engine_boxes" if a.offline else "live_student",
        "iou_threshold": a.iou,
        "seconds": elapsed,
        "summary": by_split,
        "by_layout": by_layout,
        "failures": failures,
    }
    if a.baseline and a.baseline.exists():
        prev = json.loads(a.baseline.read_text())
        report["gate"] = gate_decision(by_split, prev["summary"])

    a.out.write_text(json.dumps(report, indent=1))

    print(f"RSI Eval ({report['mode']}, IoU>={a.iou}, {elapsed}s) -> {a.out}")
    for name in ("all", "dev", "holdout"):
        s = by_split[name]
        print(
            f"  {name:8s}: n={s['pages']:3d} | P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f} "
            f"| mIoU={s['mean_iou']:.3f} | exact={s['exact_page_rate']:.1%} (TP={s['tp']} FP={s['fp']} FN={s['fn']})"
        )
    print("\nBy base template:")
    for lay, s in by_layout.items():
        print(
            f"  {lay:22s}: n={s['pages']:2d} | P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f} "
            f"| exact={s['exact_page_rate']:.1%} (TP={s['tp']} FP={s['fp']} FN={s['fn']})"
        )
    print(f"\nFailures: {len(failures)} pages (showing up to 15):")
    for f in failures[:15]:
        print(
            f"  [{f['split']:7s}] {f['layout']:20s} | gold={f['gold_boxes']} pred={f['pred_boxes']} "
            f"FP={f['fp']} FN={f['fn']} best_iou={f['best_iou']:.2f} | {f['id']}"
        )
    if "gate" in report:
        print(f"\nGATE: {report['gate']['reason']}")


if __name__ == "__main__":
    main()

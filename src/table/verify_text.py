#!/usr/bin/env python3
"""Deterministic text-fidelity oracle for extracted table HTML.

Answers one question per table, with no LLM and no human: does the generated
HTML faithfully represent the PDF's text within the table region?

It reuses the project's own word normalization (``clean`` / ``LEADER`` from
``harness_text.py``) so its tokens match the existing page-level fidelity check,
and it reads each table's region straight from the sibling ``layout.json``
(``bbox`` is already in PyMuPDF top-left points; ``page`` is 1-based -> ``doc[page-1]``).

Three numbers, because each guards a different failure and they must not be
conflated (see the comment on ``score_table``):

  recall@bbox  every PDF word inside the table box is present in the HTML.
               Low  -> MISSING CONTENT (words dropped from the table).
  prec@page    every HTML word occurs somewhere on the page.
               Low  -> FABRICATION: a word the page never contained
               (the hallucinated-number guard; the safety net for a generator
               that transcribes a plausible-but-wrong figure).
  prec@bbox    diagnostic only: how much HTML text came from inside the box.
               Low while prec@page is high just means the HTML pulled in
               out-of-region text (a footnote stored outside the box, or
               bleed from a neighbouring table) -- a scope note, not an error.

Status per table:
  PASS            recall@bbox and prec@page both clear their thresholds.
  LOW_RECALL      recall@bbox below threshold (content missing).
  FABRICATION     prec@page below threshold (words not on the page).
  OUT_OF_REGION   both pass, but prec@bbox is low (footnote / neighbour bleed).
  BLANK           no PDF text in box and no HTML text (empty table, not a fault).
  NO_TEXT_LAYER   PDF has no text in the box but the HTML does -> cannot be
                  verified from the text layer; route to OCR + image diff.
  MISSING_HTML    layout.json lists the table but no HTML file exists.
  ERROR           could not be scored (message in ``error``).

This is the deterministic gate to wrap an LLM generate/repair loop around: the
loop stops when recall@bbox and prec@page clear threshold; a human only ever
sees LOW_RECALL / FABRICATION / NO_TEXT_LAYER, never the passing majority.

Usage:
  python src/table/verify_text.py table-extraction/pymupdf        # walk a tree
  python src/table/verify_text.py path/to/one/doc-dir             # a single doc
  python src/table/verify_text.py table-extraction --jsonl out.jsonl --csv out.csv
  python src/table/verify_text.py table-extraction --limit 500 --workers 8
  python src/table/verify_text.py table-extraction --fail-only    # print only misses
"""
from __future__ import annotations

import argparse
import csv
import difflib
import glob
import html as _html
import importlib.util
import json
import os
import re
import sys
import warnings
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

warnings.filterwarnings("ignore")  # silence PyMuPDF's fitz-alias deprecation notice
import pymupdf  # noqa: E402

# --------------------------------------------------------------------------- defaults
MIN_RECALL = 0.98        # recall@bbox: missing-content gate
MIN_PREC_PAGE = 0.98     # prec@page: fabrication gate (safety)
MIN_PREC_BBOX = 0.90     # prec@bbox: below this (with prec@page ok) -> OUT_OF_REGION note
MIN_ORDER = 0.0          # order is advisory for tables (cells are 2-D); off by default


# ------------------------------------------------- reuse the project's own tokenizer
def _load_norm():
    """Return (clean, LEADER) from the project's harness_text.py so our tokens match
    the existing page-level fidelity metric exactly. Fall back to local copies if the
    module cannot be found, so the oracle still runs standalone."""
    here = Path(__file__).resolve()
    root = here.parents[2] if len(here.parents) >= 2 else here.parent
    for cand in glob.glob(str(root / "**" / "harness_text.py"), recursive=True):
        try:
            spec = importlib.util.spec_from_file_location("_ht_norm", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.clean, mod.LEADER
        except Exception:
            continue
    JUNK = re.compile("[\x00-\x08\x0b-\x1f\xa0  ]")
    LEADER = re.compile(r"^[.…]+$")

    def clean(t: str) -> str:
        return re.sub(r"\s+", " ", JUNK.sub(" ", t)).strip()

    return clean, LEADER


clean, LEADER = _load_norm()
RTL = re.compile("[֐-ࣿיִ-﷿ﹰ-﻿]")
_CONTEXT = re.compile(r'<div class="table-context".*?</div>', re.S)  # heading: separate bbox
_TAG = re.compile(r"<[^>]+>")


def html_tokens(body: str) -> list[str]:
    """Words of the table HTML, minus the context heading (which has its own bbox in
    layout.json and is not part of the table region). Footnote / tfoot text is kept:
    it is real table-associated content and is scored by prec@page, not punished."""
    body = _CONTEXT.sub(" ", body)
    body = re.sub(r"</?(a|strong|em|b|i)\b[^>]*>", "", body)  # inline tags never split a word
    return [w.lower() for w in _html.unescape(_TAG.sub(" ", body)).split() if not LEADER.match(w)]


def pdf_tokens(page, bbox=None) -> list[str]:
    """PDF words in reading order (whole page, or clipped to bbox), normalized like
    page_words(). Kept ordered for the order check and as the positional reference."""
    out: list[str] = []
    clip = pymupdf.Rect(bbox) if bbox is not None else None
    for w in page.get_text("words", clip=clip):
        out += [t.lower() for t in clean(w[4]).split() if not LEADER.match(t)]
    return out


def text_tokens(page, bbox=None) -> list[str]:
    """Tokens from PyMuPDF 'text' extraction. On some PDFs this captures glyphs that
    'words' mode drops (labels drawn in a separate layer, e.g. "Branded Drug" column
    tags in drug formularies), so it is unioned with words mode below."""
    clip = pymupdf.Rect(bbox) if bbox is not None else None
    s = page.get_text("text", clip=clip)
    return [w.lower() for w in clean(s).split() if not LEADER.match(w)]


def page_supply(page, bbox=None) -> Counter:
    """Extraction-complete 'what is on the page' reference: the multiset union of
    words-mode and text-mode tokens (a token counts as present as many times as the
    more generous mode reports). Using the union stops a word the extractor legitimately
    read via one mode from reading as fabricated just because our reference used the
    other mode."""
    return Counter(pdf_tokens(page, bbox)) | Counter(text_tokens(page, bbox))


def _overlap(a: Counter, b: Counter) -> int:
    return sum((a & b).values())


# --------------------------------------------------------------------------- scoring
def score_table(tid, meta, html_path, page, page_sup, thr):
    """Score one table. ``page_sup`` is the whole-page supply Counter (cached per page).

    recall and prec@bbox are measured against the table box; prec@page against the
    whole page. Keeping the three apart is the point: a footnote stored outside the
    box must not read as 'fabricated' (prec@page catches real fabrication), and
    out-of-region bleed must not read as 'missing' (recall is box-scoped)."""
    rec = {
        "table_id": tid, "page": meta.get("page"), "rows": meta.get("rows"),
        "cols": meta.get("cols"), "bbox": meta.get("bbox"),
        "recall_bbox": None, "prec_page": None, "prec_bbox": None, "order": None,
        "metric": "words", "rtl": False, "n_pdf_bbox": 0, "n_html": 0,
        "status": None, "error": None, "html": str(html_path),
    }
    if not os.path.exists(html_path):
        rec["status"] = "MISSING_HTML"
        return rec
    try:
        body = Path(html_path).read_text(encoding="utf-8", errors="replace")
        got_seq = html_tokens(body)
        src_seq = pdf_tokens(page, meta["bbox"])      # ordered words-mode, for the order check
        # recall reference is words-mode, NOT the words∪text union: 'text' mode can
        # fragment glyphs on some PDFs ("mg"->"m g", "Drug"->"dru g") and those phantom
        # fragments would read as dropped content. The page-level union below is still
        # used for the fabrication check, where generosity is what we want.
        cs = Counter(src_seq)
        cg = Counter(got_seq)
        n_src = sum(cs.values())
        rec["n_pdf_bbox"], rec["n_html"] = n_src, len(got_seq)
        rec["rtl"] = bool(RTL.search(" ".join(cs) or " ".join(got_seq)))

        if not n_src and not got_seq:
            rec.update(recall_bbox=1.0, prec_page=1.0, prec_bbox=1.0, order=1.0, status="BLANK")
            return rec
        if not n_src and got_seq:
            # nothing in the text layer here but HTML has content: scanned/image table.
            rec.update(recall_bbox=0.0, prec_page=None, prec_bbox=0.0, status="NO_TEXT_LAYER")
            return rec

        cp = page_sup
        recall = _overlap(cs, cg) / max(1, n_src)
        prec_bbox = _overlap(cs, cg) / max(1, len(got_seq))
        prec_page = _overlap(cp, cg) / max(1, len(got_seq))
        metric = "words"

        # character-level fallback for shaped / RTL scripts, mirroring fidelity():
        # the PDF word list and the HTML split such scripts differently.
        if recall < thr["recall"] or prec_page < thr["prec_page"]:
            chs = Counter("".join(cs.elements())); chg = Counter("".join(got_seq)); chp = Counter("".join(cp.elements()))
            crec = _overlap(chs, chg) / max(1, sum(chs.values()))
            cpp = _overlap(chp, chg) / max(1, sum(chg.values()))
            cpb = _overlap(chs, chg) / max(1, sum(chg.values()))
            if crec >= thr["recall"] and cpp >= thr["prec_page"]:
                recall, prec_page, prec_bbox, metric = crec, cpp, cpb, "characters"

        order = 1.0 if rec["rtl"] else difflib.SequenceMatcher(None, src_seq, got_seq, autojunk=False).ratio()
        rec.update(recall_bbox=round(recall, 4), prec_page=round(prec_page, 4),
                   prec_bbox=round(prec_bbox, 4), order=round(order, 4), metric=metric)

        if recall < thr["recall"]:
            rec["status"] = "LOW_RECALL"
        elif prec_page < thr["prec_page"]:
            rec["status"] = "FABRICATION"
        elif order < thr["order"]:
            rec["status"] = "LOW_ORDER"
        elif prec_bbox < thr["prec_bbox"]:
            rec["status"] = "OUT_OF_REGION"
        else:
            rec["status"] = "PASS"
    except Exception as e:  # never let one table abort a 184k-table run
        rec["status"] = "ERROR"
        rec["error"] = f"{type(e).__name__}: {e}"
    return rec


def verify_doc(layout_path, thr):
    """Score every table in one layout.json. Opens the PDF once, caches page tokens."""
    out = []
    try:
        lj = json.loads(Path(layout_path).read_text(encoding="utf-8"))
    except Exception as e:
        return [{"status": "ERROR", "error": f"layout.json: {e}", "html": str(layout_path),
                 "table_id": None, "doc": str(Path(layout_path).parent)}]
    d = Path(layout_path).parent
    doc_name = d.name
    engine = lj.get("engine")
    pdf_path = lj.get("source_pdf") or lj.get("source")
    tables = lj.get("tables") or {}
    if not tables:
        return out
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as e:
        for tid, meta in tables.items():
            out.append({"doc": doc_name, "engine": engine, "table_id": tid,
                        "status": "ERROR", "error": f"open pdf: {e}", "html": str(d / f"{tid}.html")})
        return out
    page_cache: dict[int, list[str]] = {}
    try:
        for tid, meta in tables.items():
            pno = meta.get("page")
            try:
                pidx = int(pno) - 1  # layout.json page is 1-based
                page = doc[pidx]
            except Exception as e:
                out.append({"doc": doc_name, "engine": engine, "table_id": tid,
                            "status": "ERROR", "error": f"page {pno}: {e}",
                            "html": str(d / f"{tid}.html"), "page": pno})
                continue
            if pidx not in page_cache:
                page_cache[pidx] = page_supply(page, None)
            r = score_table(tid, meta, d / f"{tid}.html", page, page_cache[pidx], thr)
            r["doc"], r["engine"] = doc_name, engine
            out.append(r)
    finally:
        doc.close()
    return out


# --------------------------------------------------------------------------- CLI
def find_layouts(paths):
    for p in paths:
        p = Path(p)
        if p.is_file() and p.name == "layout.json":
            yield p
        elif (p / "layout.json").is_file():
            yield p / "layout.json"
        elif p.is_dir():
            for lp in sorted(p.rglob("layout.json")):
                yield lp


def main(argv=None):
    ap = argparse.ArgumentParser(description="Deterministic text-fidelity oracle for table HTML.")
    ap.add_argument("paths", nargs="+", help="extraction root(s), a doc dir, or a layout.json")
    ap.add_argument("--recall", type=float, default=MIN_RECALL, help="min recall@bbox (default %(default)s)")
    ap.add_argument("--prec-page", type=float, default=MIN_PREC_PAGE, help="min prec@page (default %(default)s)")
    ap.add_argument("--prec-bbox", type=float, default=MIN_PREC_BBOX, help="min prec@bbox (default %(default)s)")
    ap.add_argument("--order", type=float, default=MIN_ORDER, help="min order (default %(default)s, advisory)")
    ap.add_argument("--limit", type=int, default=0, help="score at most N docs (0 = all)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1), help="parallel docs")
    ap.add_argument("--jsonl", help="write one JSON record per table here")
    ap.add_argument("--csv", help="write a flat CSV of records here")
    ap.add_argument("--fail-only", action="store_true", help="print only non-PASS/BLANK tables")
    args = ap.parse_args(argv)

    thr = {"recall": args.recall, "prec_page": args.prec_page,
           "prec_bbox": args.prec_bbox, "order": args.order}

    layouts = list(find_layouts(args.paths))
    if args.limit:
        layouts = layouts[:args.limit]
    if not layouts:
        print("no layout.json found under: " + ", ".join(args.paths), file=sys.stderr)
        return 2

    records = []
    if args.workers > 1 and len(layouts) > 1:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(verify_doc, lp, thr): lp for lp in layouts}
            for i, fut in enumerate(as_completed(futs), 1):
                records.extend(fut.result())
                if i % 50 == 0 or i == len(layouts):
                    print(f"\r  scored {i}/{len(layouts)} docs...", end="", file=sys.stderr, flush=True)
        print("", file=sys.stderr)
    else:
        for i, lp in enumerate(layouts, 1):
            records.extend(verify_doc(lp, thr))
            if i % 50 == 0 or i == len(layouts):
                print(f"\r  scored {i}/{len(layouts)} docs...", end="", file=sys.stderr, flush=True)
        print("", file=sys.stderr)

    if args.jsonl:
        with open(args.jsonl, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if args.csv:
        cols = ["doc", "engine", "table_id", "page", "rows", "cols", "status",
                "recall_bbox", "prec_page", "prec_bbox", "order", "metric", "rtl",
                "n_pdf_bbox", "n_html", "error", "html"]
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in records:
                w.writerow(r)

    # ---- summary
    by_status = Counter(r["status"] for r in records)
    total = len(records)
    passing = by_status.get("PASS", 0) + by_status.get("BLANK", 0) + by_status.get("OUT_OF_REGION", 0)
    print(f"\n{total} tables in {len(layouts)} docs")
    for st in ["PASS", "OUT_OF_REGION", "BLANK", "LOW_RECALL", "FABRICATION",
               "LOW_ORDER", "NO_TEXT_LAYER", "MISSING_HTML", "ERROR"]:
        n = by_status.get(st, 0)
        if n:
            print(f"  {st:14s} {n:7d}  {100*n/max(1,total):5.1f}%")
    print(f"\n  auto-clearable (PASS+BLANK+OUT_OF_REGION): {passing}/{total} = {100*passing/max(1,total):.1f}%")
    needs_eye = total - passing
    print(f"  needs a human eye (recall/fabrication/no-text/missing/error): {needs_eye}/{total} = {100*needs_eye/max(1,total):.1f}%")

    if args.fail_only or needs_eye <= 40:
        shown = [r for r in records if r["status"] not in ("PASS", "BLANK", "OUT_OF_REGION")]
        if shown:
            print("\n  flagged tables:")
            for r in shown[:40]:
                print(f"    [{r['status']:13s}] {r.get('doc','?')}/{r.get('table_id','?')} "
                      f"r={r.get('recall_bbox')} pp={r.get('prec_page')} pb={r.get('prec_bbox')}"
                      + (f"  {r['error']}" if r.get("error") else ""))
            if len(shown) > 40:
                print(f"    ... and {len(shown)-40} more (see --jsonl / --csv)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

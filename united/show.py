"""See what `united/pipelines/` produce on real corpus PDFs (adapted from CS329Z `show.py`).

    bin/py -m united.show route <pdf> [page ...] [--all]
    bin/py -m united.show providers <pdf> <page> [--limit 10]
    bin/py -m united.show prose <pdf> <page>
    bin/py -m united.show tables <pdf> <page> [--with-lm]
    bin/py -m united.show figure <pdf> <page> [--bbox x0,y0,x1,y1]
    bin/py -m united.show scan <pdf> <page>
    bin/py -m united.show bm25 "prior authorization bariatric" [--k 5] [--limit-runs 400]

Every command calls `united/adapters.py` identically to `tests/test_pipelines.py` and prints the
result alongside `[N model calls, M from the cache; $cost; elapsed]`. Re-running an unchanged LM
command costs $0 because `united/llm.py` caches every reply under `.lm_cache/`.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import sys
import time

from united import adapters, data
from united.llm import LM

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
_CODES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
}

CATEGORY_STYLE: dict[str, tuple[str, ...]] = {
    "provider_directory": ("cyan", "bold"),
    "native_tables": ("blue", "bold"),
    "prose": ("green",),
    "kff_ey_figures": ("yellow", "bold"),
    "raster_scans": ("magenta", "bold"),
    "ignore": ("dim",),
}


def paint(text: object, *styles: str) -> str:
    if not _COLOR or not styles:
        return str(text)
    return "".join(f"\033[{_CODES[s]}m" for s in styles) + str(text) + "\033[0m"


def badge(category: str) -> str:
    return paint(category, *CATEGORY_STYLE.get(category, ("yellow",)))


def _finish(started: float, lm: LM | None = None) -> None:
    elapsed = time.time() - started
    if lm is None:
        print(paint(f"\n[0 model calls; $0.0000; {elapsed:.2f} s]", "dim"))
        return
    u = lm.usage()
    cached = f", {u['cached_calls']} from the cache" if u["cached_calls"] else ""
    print(paint(f"\n[{u['calls']} model calls{cached}; ${u['cost_usd']:.4f}; {elapsed:.2f} s]", "dim"))


def show_route(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    print(paint(rel, "cyan", "bold"))

    if args.all or not args.pages:
        feats = data.load_all_page_features(rel)
        counts: Counter[str] = Counter()
        for feat in feats:
            res = adapters.run_route_page(feat)
            counts[res["category"]] += 1
            pnum = feat.get("page_num", 0)
            flags = []
            if res["is_blank_form"]:
                flags.append("blank_form")
            if res["has_kff_ey_figure"]:
                flags.append("kff_ey_fig")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            print(f"  p.{pnum:4d}  {badge(res['category']):<20}  {res['reason']}{flag_str}")
        print(paint(f"\nSummary ({len(feats)} pages):", "bold"))
        for cat, cnt in counts.most_common():
            print(f"  {badge(cat):<20}  {cnt:5d} ({100.0 * cnt / max(len(feats), 1):5.1f}%)")
    else:
        for pnum in args.pages:
            feat = data.load_page_features(rel, pnum)
            res = adapters.run_route_page(feat)
            print(f"  p.{pnum} -> {badge(res['category'])}: {res['reason']}")
            print("  " + json.dumps(res))
    _finish(started)


def show_providers(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page)
    rows = adapters.run_extract_providers(page)
    shown = rows[: args.limit] if args.limit > 0 else rows
    print(f"{paint(rel, 'cyan')}  p.{args.page} -> {paint(len(rows), 'bold')} provider SQL rows (showing {len(shown)}):")
    print(json.dumps(shown, indent=2))
    _finish(started)


def show_prose(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page)
    chunks = adapters.run_extract_prose(page)
    print(f"{paint(rel, 'cyan')}  p.{args.page} -> {paint(len(chunks), 'bold')} prose chunk(s):")
    for ch in chunks:
        words = ch["text"].split()
        preview = " ".join(words[:70]) + (" ..." if len(words) > 70 else "")
        print(f"  {paint(ch['chunk_hash'], 'green')} ({len(words)} words)\n    {preview}")
    _finish(started)


def show_tables(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page, render_dpi=150 if args.with_lm else 0)
    lm = LM("vision", tag="show/tables") if args.with_lm else None
    res = adapters.run_extract_tables(page, docling=data.load_precomputed_docling_tables, lm=lm)
    status = paint("PASS", "green", "bold") if res["qa_passed"] else paint("FAIL", "red", "bold")
    print(f"{paint(rel, 'cyan')}  p.{args.page}")
    print(
        f"  QA={status}  qa_issues={res['qa_issues']}  "
        f"used_lm_fallback={res['used_lm_fallback']}  chunks={len(res['tables'])}"
    )
    for ch in res["tables"]:
        print(f"  [{ch['kind']} {paint(ch['chunk_hash'], 'blue')}]")
    print(res["html"][:1400] + ("\n..." if len(res["html"]) > 1400 else ""))
    _finish(started, lm)


def _parse_bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if not raw:
        return None
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--bbox expects 4 comma-separated floats x0,y0,x1,y1, got {raw!r}")
    return (parts[0], parts[1], parts[2], parts[3])


def show_figure(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    bbox = _parse_bbox(args.bbox)
    crop_png, expected_tokens = data.crop_page_region(rel, args.page, bbox=bbox, dpi=180)
    lm = LM("vision", tag="show/figure")
    print(f"{paint(rel, 'cyan')}  p.{args.page}  (expected chart tokens: {expected_tokens[:15]})")
    res = adapters.run_extract_figure(
        crop_png=crop_png,
        expected_tokens=expected_tokens,
        render_png=None,
        lm=lm,
    )
    verdict = paint("VERIFIED", "green", "bold") if res["passed"] else paint("UNVERIFIED", "yellow", "bold")
    print(f"  status={verdict}  attempts={res['attempts']}  missing_tokens={res['missing_tokens']}")
    print(res["html"][:1500])
    _finish(started, lm)


def show_scan(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page, render_dpi=180)
    lm = LM("vision", tag="show/scan")
    out_html = adapters.run_extract_scan(page.get("png_bytes") or b"", lm=lm)
    print(f"{paint(rel, 'cyan')}  p.{args.page}\n{out_html[:1500]}")
    _finish(started, lm)


def show_bm25(args: argparse.Namespace) -> None:
    started = time.time()
    raw_chunks = data.load_precomputed_table_chunks(limit_runs=args.limit_runs)
    deduped = adapters.run_deduplicate_chunks(raw_chunks)
    index = adapters.run_bm25_build([c["text"] for c in deduped])
    build_elapsed = time.time() - started

    t0 = time.time()
    hits = adapters.run_bm25_search(index, args.query, k=args.k)
    query_ms = (time.time() - t0) * 1000.0

    saved = len(raw_chunks) - len(deduped)
    print(
        paint(
            f"[deduped {len(raw_chunks)} -> {len(deduped)} unique table chunks (-{saved} clones) & built BM25 in {build_elapsed:.2f} s]",
            "dim",
        )
    )
    print(paint(f"bm25({args.query!r}, k={args.k}) -> {len(hits)} results in {query_ms:.2f} ms\n", "bold"))
    for idx, score in hits:
        ch = deduped[idx]
        docs = ch["doc_ids"]
        prov = f"{docs[0]}" + (f" (+{len(docs) - 1} duplicate PDFs)" if len(docs) > 1 else "")
        snippet = " ".join(ch["text"].split()[:45])
        print(
            f"{paint(f'{score:8.3f}', 'yellow', 'bold')}  {paint(ch['chunk_hash'], 'cyan')}  "
            f"p.{ch['page_num']}  {paint(prov, 'dim')}\n  {snippet} ...\n"
        )
    _finish(started)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run `united/pipelines/` on real corpus PDFs.")
    sub = parser.add_subparsers(dest="command", required=True)

    pr = sub.add_parser("route", help="classify one or more pages (or --all pages) of a PDF")
    pr.add_argument("pdf")
    pr.add_argument("pages", nargs="*", type=int)
    pr.add_argument("--all", action="store_true", help="classify every page of the PDF and print a summary")
    pr.set_defaults(fn=show_route)

    pp = sub.add_parser("providers", help="extract structured SQL provider rows from a directory page ($0)")
    pp.add_argument("pdf")
    pp.add_argument("page", type=int)
    pp.add_argument("--limit", type=int, default=10)
    pp.set_defaults(fn=show_providers)

    ppr = sub.add_parser("prose", help="extract column-aware prose chunks with reflow-safe chunk_hash ($0)")
    ppr.add_argument("pdf")
    ppr.add_argument("page", type=int)
    ppr.set_defaults(fn=show_prose)

    pt = sub.add_parser("tables", help="run $0 Docling cleanup + footnote capture + Row-Bleed QA")
    pt.add_argument("pdf")
    pt.add_argument("page", type=int)
    pt.add_argument("--with-lm", action="store_true", help="escalate to VLM fallback if Structural QA fails")
    pt.set_defaults(fn=show_tables)

    pf = sub.add_parser("figure", help="run 3-attempt HTML <-> annotated-token verification loop on a chart")
    pf.add_argument("pdf")
    pf.add_argument("page", type=int)
    pf.add_argument("--bbox", default=None, help="optional crop x0,y0,x1,y1 in PDF points")
    pf.set_defaults(fn=show_figure)

    ps = sub.add_parser("scan", help="transcribe a raster scan page to clean HTML via VLM")
    ps.add_argument("pdf")
    ps.add_argument("page", type=int)
    ps.set_defaults(fn=show_scan)

    pb = sub.add_parser("bm25", help="deduplicate corpus table chunks by chunk_hash and search with BM25 ($0)")
    pb.add_argument("query")
    pb.add_argument("--k", type=int, default=5)
    pb.add_argument("--limit-runs", type=int, default=400, help="number of Docling runs to index (0 = all 3,098)")
    pb.set_defaults(fn=show_bm25)

    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

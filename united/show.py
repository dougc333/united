"""Inspect what `united/pipelines/` produce on real corpus PDFs (mirrors CS329Z `show.py`).

    bin/py -m united.show route <pdf> <page>
    bin/py -m united.show providers <pdf> <page>
    bin/py -m united.show prose <pdf> <page>
    bin/py -m united.show tables <pdf> <page> [--with-lm]
    bin/py -m united.show scan <pdf> <page>
"""
from __future__ import annotations

import argparse
import json
import time

from united import adapters, data
from united.llm import LM


def _print_footer(started: float, lm: LM | None = None) -> None:
    if lm is not None:
        u = lm.usage()
        print(f"\n[{u['calls']} LM calls ({u['cached_calls']} cached); ${u['cost_usd']:.4f}; {time.time() - started:.2f}s]")
    else:
        print(f"\n[0 LM calls; $0.0000; {time.time() - started:.2f}s]")


def cmd_route(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    feat = data.load_page_features(rel, args.page)
    res = adapters.run_route_page(feat)
    print(f"{rel}  p.{args.page}")
    print(json.dumps(res, indent=2))
    _print_footer(started)


def cmd_providers(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page)
    rows = adapters.run_extract_providers(page)
    print(f"{rel}  p.{args.page} -> {len(rows)} provider SQL rows:")
    print(json.dumps(rows[:10], indent=2))
    _print_footer(started)


def cmd_prose(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page)
    chunks = adapters.run_extract_prose(page)
    print(f"{rel}  p.{args.page} -> {len(chunks)} prose chunk(s):")
    for ch in chunks:
        print(f"  [{ch['chunk_hash']}] ({len(ch['text'].split())} words): {ch['text'][:240]}...")
    _print_footer(started)


def cmd_tables(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page, render_dpi=150 if args.with_lm else 0)
    lm = LM("vision", tag="show/tables") if args.with_lm else None
    res = adapters.run_extract_tables(page, docling=data.load_precomputed_docling_tables, lm=lm)
    print(f"{rel}  p.{args.page}")
    print(f"  qa_passed={res['qa_passed']}  qa_issues={res['qa_issues']}  used_lm_fallback={res['used_lm_fallback']}")
    print(f"  extracted_chunks={len(res['tables'])}")
    print(res["html"][:1200])
    _print_footer(started, lm)


def cmd_scan(args: argparse.Namespace) -> None:
    started = time.time()
    rel = data.resolve_rel_path(args.pdf)
    page = data.load_page_data(rel, args.page, render_dpi=180)
    lm = LM("vision", tag="show/scan")
    out_html = adapters.run_extract_scan(page.get("png_bytes") or b"", lm=lm)
    print(f"{rel}  p.{args.page}\n{out_html[:1500]}")
    _print_footer(started, lm)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run `united/pipelines/` on any corpus PDF page")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, fn in (("route", cmd_route), ("providers", cmd_providers), ("prose", cmd_prose), ("scan", cmd_scan)):
        p = sub.add_parser(name)
        p.add_argument("pdf")
        p.add_argument("page", type=int)
        p.set_defaults(func=fn)

    pt = sub.add_parser("tables")
    pt.add_argument("pdf")
    pt.add_argument("page", type=int)
    pt.add_argument("--with-lm", action="store_true", help="Enable VLM repair fallback if Structural QA fails")
    pt.set_defaults(func=cmd_tables)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

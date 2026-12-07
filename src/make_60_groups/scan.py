"""Fingerprint every PDF under /Users/dc/united/pdfs for harness grouping (PyMuPDF only, no LLM).

    python similar_harness_scan.py                  # default: 3 sampled pages per PDF -> similar_harness_features.json
    python similar_harness_scan.py --all-pages      # every page of every PDF -> the same file
    python similar_harness_scan.py --retry-errors   # rescan only the PDFs that errored (e.g. timeouts) with a longer timeout, merge them in
    python similar_harness_scan.py --limit 5 --out /tmp/x.json    # quick test

Per PDF it records page-content features: "feat" has one entry per scanned page (3 by default, every page with --all-pages) and
"sampled" lists the 3 pages (first, middle, last) the group rules look at. similar_harness_report.load_features() gives the rules
those 3 pages in both cases, so the groups and the complexity "score" (a mean over the sampled pages only, so page count does not
enter it) do not depend on the option.

--all-pages costs about 150 ms per page: about 544k pages is roughly 22 hours on one process, about 2.5-3 hours with the 9 workers,
and the output is a few hundred MB. The per-PDF timeout grows with the page count. Because both modes write the same file, a default
run refuses to overwrite an all-pages file unless you pass --force.
"""
import argparse
import json
import multiprocessing as mp
import re
import signal
import sys
import time
from pathlib import Path

import pymupdf

ROOT = Path("/Users/dc/united/pdfs")
OUT = Path("/Users/dc/united/similar_harness_features.json")
GAP = 14.0          # pt: gap inside a text line that separates cells/columns
SAMPLE = 3
TIMEOUT = 90
PAGE_HOOK = None    # optional callable run after every page (temporal/scan_activities.py uses it for heartbeats)
ALL_PAGES = False   # set in each worker by _init (macOS starts workers with spawn, so module globals are not inherited)


def _init(all_pages: bool, timeout: int) -> None:
    global ALL_PAGES, TIMEOUT
    ALL_PAGES, TIMEOUT = all_pages, timeout


def family(meta: dict) -> str:
    p = ((meta.get("producer") or "") + " " + (meta.get("creator") or "")).lower()
    for key, name in [("word", "word"), ("indesign", "indesign"), ("acrobat", "adobe"), ("adobe", "adobe"),
                      ("pdfium", "pdfium"), ("print to pdf", "print-to-pdf"), ("skia", "chrome-skia"),
                      ("quartz", "macos-quartz"), ("libreoffice", "libreoffice"), ("prince", "prince"),
                      ("itext", "itext"), ("wkhtml", "wkhtml"), ("ghostscript", "ghostscript"),
                      ("tcpdf", "tcpdf"), ("fop", "fop"), ("scan", "scanner"), ("xerox", "scanner"),
                      ("canon", "scanner"), ("hp ", "scanner")]:
        if key in p:
            return name
    return "other" if p.strip() else "none"


def detect_two_columns(lines: list[tuple[tuple[float, float, float, float], int]], page_width: float) -> bool:
    """Return whether text lines form substantial left and right columns without many cross-column lines."""
    mid = page_width / 2
    left = [bb for bb, _ in lines if bb[2] <= mid + 4 and bb[2] - bb[0] > 40]
    right = [bb for bb, _ in lines if bb[0] >= mid - 4 and bb[2] - bb[0] > 40]
    cross = [bb for bb, _ in lines if bb[0] < mid - 30 and bb[2] > mid + 30]
    return len(left) >= 6 and len(right) >= 6 and len(cross) <= 0.25 * len(lines)


def page_features(page) -> dict:
    area = page.rect.width * page.rect.height
    d = page.get_text("dict")
    lines, sizes, words = [], set(), 0
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        for ln in b["lines"]:
            sp = [s for s in ln["spans"] if s["text"].strip()]
            if not sp:
                continue
            words += sum(len(s["text"].split()) for s in sp)
            sizes.update(round(s["size"]) for s in sp)
            segs = 1 + sum(1 for a, b2 in zip(sp, sp[1:]) if b2["bbox"][0] - a["bbox"][2] > GAP)
            lines.append((ln["bbox"], segs))
    img_area = sum(max(0, min(i["bbox"][2], page.rect.x1) - max(i["bbox"][0], page.rect.x0)) *
                   max(0, min(i["bbox"][3], page.rect.y1) - max(i["bbox"][1], page.rect.y0)) for i in page.get_image_info())
    two_col = detect_two_columns(lines, page.rect.width)
    multi_seg = sum(1 for _, s in lines if s >= 3)
    n_draw = len(page.get_cdrawings())
    tables = 0
    if n_draw >= 8 and words:
        try:
            tables = len(page.find_tables().tables)
        except Exception:
            tables = 0
    return dict(words=words, lines=len(lines), has_text=words >= 20, images=len(page.get_image_info()),
                img_ratio=round(min(img_area / area, 1.0), 3) if area else 0, drawings=n_draw, tables=tables,
                table_like=round(multi_seg / max(len(lines), 1), 3), two_col=bool(two_col),
                widgets=len(list(page.widgets() or [])), links=len(page.get_links()),
                size_variety=len(sizes), fonts=len(page.get_fonts()))


def page_score(f: dict) -> float:
    if not f["has_text"]:
        return 6 + min(f["img_ratio"] * 2, 2)
    s = 1.0
    s += 1.0 if f["two_col"] else 0
    s += min(f["drawings"] / 150, 2.0)
    s += (1.5 + min(f["tables"], 3) * 0.5) if (f["tables"] or f["table_like"] > 0.25) else 0
    s += 2.0 if f["widgets"] else 0
    s += min(f["img_ratio"] * 4, 3.0) + (0.5 if f["images"] > 3 else 0)
    s += min(f["size_variety"] / 8, 1.0)
    return round(s, 2)


class Timeout(Exception):
    pass


def _alarm(*_):
    raise Timeout()


def scan(path: str) -> dict:
    rec = dict(path=path, host=Path(path).relative_to(ROOT).parts[0], bytes=Path(path).stat().st_size)
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(TIMEOUT)
    try:
        with pymupdf.open(path) as doc:
            n = len(doc)
            if ALL_PAGES:
                signal.alarm(TIMEOUT + int(0.6 * n))    # about 150 ms per page, with margin
            rec.update(pages=n, producer=family(doc.metadata), encrypted=bool(doc.is_encrypted),
                       page_size=[round(doc[0].rect.width), round(doc[0].rect.height)] if n else [0, 0])
            idx = sorted({0, n // 2, n - 1}) if n else []
            rec["sampled"] = idx[:SAMPLE]
            feats = []
            for i in (range(n) if ALL_PAGES else rec["sampled"]):
                feats.append(page_features(doc[i]))
                if PAGE_HOOK:
                    PAGE_HOOK()
            rec["feat"] = feats
            sample = feats if not ALL_PAGES else [feats[i] for i in rec["sampled"]]
            rec["score"] = round(sum(page_score(f) for f in sample) / max(len(sample), 1), 2)
    except Timeout:
        rec["error"] = "timeout"
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {str(e)[:80]}"
    finally:
        signal.alarm(0)
    return rec


def pdf_paths(limit: int | None = None) -> list[str]:
    """Every PDF under ROOT, sorted (the scan order; also used by temporal/scan_activities.py)."""
    return sorted(str(p) for p in ROOT.rglob("*") if p.suffix.lower() == ".pdf" and "quarantine" not in p.relative_to(ROOT).parts[:1])[:limit]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all-pages", action="store_true", help="scan every page instead of the 3 sampled pages")
    ap.add_argument("--force", action="store_true", help="let a 3-page run overwrite an all-pages file")
    ap.add_argument("--retry-errors", action="store_true", help="rescan only the PDFs with an error in the output file, then merge")
    ap.add_argument("--timeout", type=int, default=TIMEOUT, help="seconds per PDF (plus 0.6 s per page with --all-pages); --retry-errors uses 20x")
    ap.add_argument("--limit", type=int, help="only the first N PDFs (testing)")
    ap.add_argument("--out", type=Path, help="output file (default: similar_harness_features.json)")
    a = ap.parse_args()
    dest = a.out or OUT
    if not a.all_pages and not a.force and not a.retry_errors and dest.exists():
        old = json.loads(dest.read_text())
        if any(r.get("feat") and len(r["feat"]) > len(r["sampled"]) for r in old):
            sys.exit(f"{dest} holds all-pages data; a 3-page run would overwrite it. Use --out, --all-pages or --force.")
    paths = pdf_paths(a.limit)
    kept, timeout = [], a.timeout
    if a.retry_errors:
        existing = json.loads(dest.read_text())
        bad = {r["path"] for r in existing if "error" in r}
        kept, paths, timeout = [r for r in existing if r["path"] not in bad], sorted(bad), a.timeout * 20
        a.all_pages = a.all_pages or any(r.get("feat") and len(r["feat"]) > len(r["sampled"]) for r in kept)   # same mode as the file
        print(f"retrying {len(paths)} PDFs with timeout {timeout}s, all_pages={a.all_pages}", flush=True)
    t0, out = time.time(), list(kept)
    with mp.Pool(9, initializer=_init, initargs=(a.all_pages, timeout)) as pool:
        for i, rec in enumerate(pool.imap_unordered(scan, paths, chunksize=4), 1):
            out.append(rec)
            if i % 200 == 0:
                print(f"{i}/{len(paths)} {time.time() - t0:.0f}s", flush=True)
    out.sort(key=lambda r: r["path"])
    dest.write_text(json.dumps(out))
    print(f"wrote {dest} ({len(out)} PDFs, {sum('error' in r for r in out)} errors) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()

"""Quarantine list for PDFs the pipeline cannot process yet, plus a per-page splitter.

    bin/py src/quarantine.py list
    bin/py src/quarantine.py add    pdfs/.../X.pdf
    bin/py src/quarantine.py remove pdfs/.../X.pdf
    bin/py src/quarantine.py timeout pdfs/.../X.pdf 3600   # per-PDF extract_pdf timeout in seconds (default 540)
    bin/py src/quarantine.py split  pdfs/.../X.pdf      # -> quarantine/X/page-0001.pdf, page-0002.pdf, ...

Quarantining does not move the PDF. It adds the path to quarantine.json, which extract.py's task builders read so
new table-extraction runs skip it. Split pages go to quarantine/<pdf name without .pdf>/ (not next to the original under
pdfs/, because the scan and RAG scripts rglob every *.pdf under the project root and would pick up thousands of pages;
they skip the quarantine/ folder).
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QFILE = ROOT / "quarantine.json"
QDIR = ROOT / "quarantine"
TFILE = ROOT / "pdf-timeouts.json"   # source path -> extract_pdf timeout in seconds (default DEFAULT_TIMEOUT)
DEFAULT_TIMEOUT = 540


def _load() -> dict:
    return json.loads(QFILE.read_text()) if QFILE.exists() else {}


def _save(d: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=ROOT, delete=False, suffix=".tmp") as f:
        json.dump(d, f, indent=1, sort_keys=True)
    Path(f.name).replace(QFILE)


def quarantined() -> dict[str, dict]:
    """source path (relative to ROOT) -> {"at": iso time, "reason": str}"""
    return _load()


def is_quarantined(source: str) -> bool:
    return source in _load()


def add(source: str, reason: str = "") -> None:
    d = _load()
    d[source] = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "reason": reason}
    _save(d)


def remove(source: str) -> bool:
    d = _load()
    had = d.pop(source, None) is not None
    _save(d)
    return had


def timeouts() -> dict[str, int]:
    return json.loads(TFILE.read_text()) if TFILE.exists() else {}


def get_timeout(source: str) -> int | None:
    """The per-PDF extract_pdf timeout in seconds, or None for the default."""
    return timeouts().get(source)


def set_timeout(source: str, seconds: int | None) -> None:
    d = timeouts()
    if seconds is None or seconds <= DEFAULT_TIMEOUT:
        d.pop(source, None)
    else:
        d[source] = int(seconds)
    with tempfile.NamedTemporaryFile("w", dir=ROOT, delete=False, suffix=".tmp") as f:
        json.dump(d, f, indent=1, sort_keys=True)
    Path(f.name).replace(TFILE)


def split_dir(source: str) -> Path:
    return QDIR / Path(source).stem


def split_pdf(source: str, progress=None) -> int:
    """One single-page PDF per page into quarantine/<name>/page-NNNN.pdf; pages already written are kept. Returns the page count."""
    import pymupdf

    out = split_dir(source)
    out.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(ROOT / source) as src:
        n = len(src)
        width = max(4, len(str(n)))
        for i in range(n):
            dest = out / f"page-{i + 1:0{width}d}.pdf"
            if dest.exists() and dest.stat().st_size:
                continue
            with pymupdf.open() as one:
                one.insert_pdf(src, from_page=i, to_page=i)
                tmp = dest.with_suffix(".tmp")
                one.save(tmp, garbage=3, deflate=True)
            tmp.replace(dest)
            if progress and (i + 1) % 25 == 0:
                progress(i + 1, n)
    return n


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["list"]
    if cmd == "list":
        for k, v in sorted(quarantined().items()):
            print(k, v["at"], v["reason"])
    elif cmd == "add":
        add(rest[0], " ".join(rest[1:]))
    elif cmd == "remove":
        print("removed" if remove(rest[0]) else "not quarantined")
    elif cmd == "timeout":
        set_timeout(rest[0], int(rest[1]))
    elif cmd == "split":
        print(split_pdf(rest[0], lambda i, n: print(f"{i}/{n}", flush=True)), "pages")
    else:
        sys.exit(__doc__)

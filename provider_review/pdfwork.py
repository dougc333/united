"""Work on the PDF itself, run in helper processes: the page picture, and where each printed line sits.

Uses the reader in ../providers (read only), so a box is exactly the lines that the reader gave to an entry."""
from __future__ import annotations

import importlib
import inspect
import os
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True                    # leave no files in providers/
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "providers"))

import pymupdf  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402

import grid  # noqa: E402
import reader  # noqa: E402
import records  # noqa: E402
import steps  # noqa: E402


def ours() -> dict:
    return {m: Path(x.__file__) for m, x in list(sys.modules.items()) if getattr(x, "__file__", None) and Path(x.__file__).parent == ROOT / "providers"}


def newest() -> float:
    return max(f.stat().st_mtime for f in ours().values())


loaded = newest()


def fresh() -> None:
    """The reader is still being improved: take over a new version without a restart. A half-saved file is tried again next time."""
    global loaded
    now = newest()
    if now != loaded:
        for m in [*ours(), *ours()]:                       # twice, because they use each other
            importlib.reload(sys.modules[m])
        loaded = now


def with_layout(f, *args, layout: str):
    """Newer versions of the reader also want the design of the whole document."""
    return f(*args, layout) if "layout" in inspect.signature(f).parameters else f(*args)


def helper() -> None:
    """Runs once in every helper process: end it when the server is gone, however the server was stopped."""
    parent = os.getppid()

    def watch():
        while os.getppid() == parent:
            time.sleep(2)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


@lru_cache(maxsize=6)
def book(path: str):
    return pymupdf.open(ROOT / path)


@lru_cache(maxsize=6)
def second(path: str):
    return pdfium.PdfDocument(str(ROOT / path))


def picture(path: str, num: int, zoom: float) -> bytes:
    return book(path)[num - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


def starts_of(page, body, layout) -> tuple:
    sp = [s for s in reader.spans(page) if s["size"] >= 4 and s["bbox"][0] < page.rect.width * .92 and body[1] - 1 < (s["bbox"][1] + s["bbox"][3]) / 2 < body[3]]
    more = [layout if layout == "New Jersey dentists" else ""] if len(inspect.signature(reader.best_columns).parameters) > 1 else []
    return reader.best_columns(sp, *more)[1]


def find(page, kind: str, value: str) -> list:
    """Where a number is printed on the page."""
    if kind == "name":
        lines = [l for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])]
        return [[round(v, 1) for v in l["bbox"]] for l in lines if value in re.sub(r"[^a-z]", "", "".join(s["text"] for s in l["spans"]).lower())]
    tries = [value] if kind != "phone" else [f"{value[:3]}-{value[3:6]}-{value[6:]}", f"({value[:3]}) {value[3:6]}-{value[6:]}", f"{value[3:6]}-{value[6:]}", value]
    for t in tries:
        hits = page.search_for(t)
        if hits:
            return [[round(v, 1) for v in h] for h in hits]
    return []


def look(path: str, num: int, layout: str, whole: str, check: bool) -> dict:
    """The lines of one page with their places. check: also which printed numbers the reader did not take."""
    try:
        fresh()
    except Exception as e:  # noqa: BLE001
        print("the new reader code does not load yet:", repr(e), flush=True)
    doc = book(path)
    page = doc[num - 1]
    out = {"w": page.rect.width, "h": page.rect.height, "lines": [], "table": [], "flows_on": None, "missed": []}
    if layout == "table":
        for t in page.find_tables().tables:
            for r, cells in zip(t.rows, t.extract()):
                out["table"].append({"box": [round(v, 1) for v in r.bbox], "digits": re.sub(r"\D", "", " ".join(c or "" for c in cells)), "text": re.sub(r"\W", "", "".join(c or "" for c in cells)).lower()})
        if check:
            head, width = grid.find_header(doc)
            mine = Counter(v for r in grid.read(doc, num, head, width) for _, v, _ in r["seen"])
            have = steps.printed(second(path), num, (0, 0, 0, 0), 0)["phone"]
            out["missed"] = [{"kind": "phone", "value": v, "times": n, "boxes": find(page, "phone", v)} for v, n in (have - mine).items()]
        return out
    p = with_layout(reader.read, doc, num, layout=whole)
    out["kind"] = p.kind
    if p.kind == "list":
        starts = starts_of(page, p.body, whole)
        for l in p.lines:
            x0 = starts[l.col] - 4 if l.col < len(starts) else 0
            x1 = starts[l.col + 1] - 6 if l.col + 1 < len(starts) else min(page.rect.width * .95, x0 + (starts[1] - starts[0] if len(starts) > 1 else 200))
            out["lines"].append([l.col + 1, l.y, round(l.y + l.size * 1.3, 1), round(x0, 1), round(x1, 1), l.heading])
        if num < len(doc):
            after = with_layout(reader.read, doc, num + 1, layout=whole)
            if after.kind == "list" and after.lines:
                out["flows_on"] = [after.lines[0].col + 1, after.lines[0].y, after.lines[0].heading]
    if check and p.kind != "index":
        near = [with_layout(reader.read, doc, n, layout=whole) for n in range(max(1, num - 1), min(len(doc), num + 2) + 1)]
        mine: dict[str, Counter] = defaultdict(Counter)
        got = records.rows_from(near)[0]
        for r in got:
            for kind, value, pg in r["seen"]:
                if pg == num:
                    mine["zip" if kind == "zip_extra" else kind][value[:5] if kind.startswith("zip") else value] += 1
        have_all = steps.printed(second(path), num, p.body, page.rect.height)
        if p.kind == "list" and hasattr(steps, "printed_ids"):
            have_all["pid"] = steps.printed_ids(second(path), num, p.body, page.rect.height)
        if p.kind == "list" and p.layout == "New Jersey dentists" and hasattr(steps, "printed_names"):
            have_all["name"] = steps.printed_names(second(path), num)
            mine["name"] = Counter(steps.plain(re.split(r",? (?:DDS|DMD)\b", r["name"])[0]) for r in got if r["page"] == num and not r["more_address"] and re.search(r"\b(?:DDS|DMD)\b", r["name"]))
        for kind, have in have_all.items():
            out["missed"] += [{"kind": kind, "value": v, "times": n, "boxes": find(page, kind, v)} for v, n in (have - mine[kind]).items()]
    return out

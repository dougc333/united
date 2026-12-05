#!/usr/bin/env python3
"""Table bounding boxes with footnotes (Rule 2 in tabledetect.md) for split-table cases.

    bin/py src/dedup/boxes.py    # writes dedup/split-boxes.json
"""
from __future__ import annotations

import csv
import json
import re
import statistics as st
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "table-extraction" / "pymupdf"

MAX_START_GAP = 14
MAX_LINE_GAP = 6
SMALLER = 0.93


# ---------------------------------------------------------------- footnote & context helpers
def _lines(page) -> list[dict]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for ln in b["lines"]:
            sp = [s for s in ln["spans"] if s["text"].strip()]
            if not sp:
                continue
            max_sz = max(s["size"] for s in sp)
            bold = any(bool(s.get("flags", 0) & 16) or "bold" in (s.get("font") or "").lower() for s in sp)
            # Dominant RGB luminance (0=black, 255=white) for muted/gray footnote detection
            colors = [s.get("color", 0) for s in sp]
            c = colors[0]
            r, g, bl = (c >> 16) & 255, (c >> 8) & 255, c & 255
            lum = 0.299 * r + 0.587 * g + 0.114 * bl
            out.append({
                "bbox": ln["bbox"],
                "size": max_sz,
                "bold": bold,
                "lum": lum,
                "spans": sp,
                "text": "".join(s["text"] for s in sp).strip(),
            })
    return out


def _filled_banners(page, x0: float, x1: float) -> list:
    """Wide non-white filled rectangles (e.g. blue section headers) that terminate a footnote band."""
    banners = []
    min_w = max(80.0, (x1 - x0) * 0.45)
    for d in page.get_drawings():
        fill = d.get("fill")
        if not fill or len(fill) < 3:
            continue
        if fill[0] > 0.96 and fill[1] > 0.96 and fill[2] > 0.96:
            continue
        rect = d.get("rect")
        if rect and rect.width >= min_w and rect.height >= 10:
            banners.append(rect)
    return banners


def footnote(page, bbox: list[float], page_w: float, cfg: dict | None = None) -> dict | None:
    fn_cfg = (cfg or {}).get("footnote", cfg or {})
    max_start_gap = fn_cfg.get("max_start_gap", MAX_START_GAP)
    max_line_gap = fn_cfg.get("max_line_gap", MAX_LINE_GAP)
    smaller = fn_cfg.get("smaller_ratio", SMALLER)
    allow_same_size_marker = fn_cfg.get("allow_same_size_marker", True)
    allow_muted_color = fn_cfg.get("allow_muted_color", True)
    stop_at_filled = fn_cfg.get("stop_at_filled_rect", True)
    marker_pat = re.compile(
        fn_cfg.get("marker_regex", r"^(\*|†|‡|Ω|\d+[.)]?\s|note:|source:|medicaid coverage|for complete information)"),
        re.IGNORECASE,
    )

    k = page.rect.width / page_w
    x0, y0, x1, y1 = [v * k for v in bbox]
    lines = _lines(page)
    inside = [l for l in lines if l["bbox"][1] >= y0 - 1 and l["bbox"][3] <= y1 + 1 and l["bbox"][0] >= x0 - 2 and l["bbox"][2] <= x1 + 2]
    if not inside:
        return None
    body_size = st.median(l["size"] for l in inside)
    body_lum = st.median(l["lum"] for l in inside)
    images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    banners = _filled_banners(page, x0, x1) if stop_at_filled else []
    below = sorted(
        (l for l in lines if l["bbox"][1] >= y1 - 2 and l["bbox"][0] < x1 and l["bbox"][2] > x0
         and not any(pymupdf.Rect(l["bbox"]).intersects(r) for r in images)),
        key=lambda l: l["bbox"][1],
    )
    got, bottom = [], y1
    for l in below:
        gap = l["bbox"][1] - bottom
        if gap > (max_start_gap if not got else max_line_gap):
            break
        # Hard-stop if a filled section banner sits between bottom and this line (or encloses this line)
        if any(b.y0 < l["bbox"][3] and b.y1 > bottom - 1 and b.x0 < x1 and b.x1 > x0 for b in banners):
            break
        is_smaller = l["size"] <= body_size * smaller
        is_muted = allow_muted_color and not l["bold"] and l["size"] <= body_size * 1.02 and (l["lum"] - body_lum) >= 25
        is_marked = allow_same_size_marker and l["size"] <= body_size * 1.02 and bool(marker_pat.match(l["text"]))
        # Continuation lines inherit footnote status if same size/non-bold as the first footnote line
        is_cont = bool(got) and not l["bold"] and l["size"] <= got[0]["size"] * 1.05
        if not (is_smaller or is_muted or is_marked or is_cont):
            break
        got.append(l)
        bottom = max(bottom, l["bbox"][3])
    if not got:
        return None
    fx0 = round(min(l["bbox"][0] for l in got) / k, 2)
    fy0 = round(min(l["bbox"][1] for l in got) / k, 2)
    fx1 = round(max(l["bbox"][2] for l in got) / k, 2)
    fy1 = round(bottom / k + 1.5, 2)
    return {"y1": fy1, "bbox": [fx0, fy0, fx1, fy1], "text": " ".join(l["text"] for l in got)}


def context_above(page, bbox: list[float], page_w: float, cfg: dict | None = None, prev_y1: float = 0.0) -> dict | None:
    """Capture heading / subheading / short description immediately above a table (as metadata, not CSV rows)."""
    c_cfg = (cfg or {}).get("context_above", {})
    if c_cfg.get("enabled") is False:
        return None
    max_gap = c_cfg.get("max_gap", 24)
    max_block_gap = c_cfg.get("max_block_gap", 18)
    max_lines = c_cfg.get("max_lines", 8)

    k = page.rect.width / page_w
    x0, y0, x1, _ = [v * k for v in bbox]
    floor_y = prev_y1 * k
    lines = _lines(page)
    above = sorted(
        (l for l in lines if l["bbox"][3] <= y0 + 2 and l["bbox"][1] >= floor_y
         and l["bbox"][0] < x1 and l["bbox"][2] > x0),
        key=lambda l: l["bbox"][3],
        reverse=True,
    )
    picked: list[dict] = []
    cursor = y0
    for l in above:
        gap = cursor - l["bbox"][3]
        limit = max_gap if not picked else max_block_gap
        if gap > limit or len(picked) >= max_lines:
            break
        picked.append(l)
        cursor = min(cursor, l["bbox"][1])
    if not picked:
        return None
    picked.reverse()
    headings = [l["text"] for l in picked if l["bold"] or l["size"] >= 12.5]
    caption = [l["text"] for l in picked if not (l["bold"] or l["size"] >= 12.5)]
    return {
        "heading": " — ".join(headings) if headings else "",
        "caption": " ".join(caption) if caption else "",
        "text": " ".join(l["text"] for l in picked),
        "bbox": [
            round(min(l["bbox"][0] for l in picked) / k, 2),
            round(min(l["bbox"][1] for l in picked) / k, 2),
            round(max(l["bbox"][2] for l in picked) / k, 2),
            round(max(l["bbox"][3] for l in picked) / k, 2),
        ],
    }


def check_footnote_markers(page, table_bbox: list[float], page_w: float, footnote_text: str | None) -> dict:
    """Extract superscript/symbol footnote markers inside a table and verify whether each appears in footnote_text."""
    k = page.rect.width / page_w
    x0, y0, x1, y1 = [v * k for v in table_bbox]
    markers: list[str] = []
    seen: set[str] = set()
    for l in _lines(page):
        if not (l["bbox"][1] >= y0 - 2 and l["bbox"][3] <= y1 + 2 and l["bbox"][0] >= x0 - 2 and l["bbox"][2] <= x1 + 2):
            continue
        for s in l["spans"]:
            txt = s["text"].strip()
            if not txt:
                continue
            # Superscript flag (bit 0) or explicit footnote symbols
            if (s.get("flags", 0) & 1) and len(txt) <= 3 and re.fullmatch(r"[\d*†‡Ω§]+", txt):
                if txt not in seen:
                    seen.add(txt)
                    markers.append(txt)
            for m in re.findall(r"([*†‡Ω])", txt):
                if m not in seen:
                    seen.add(m)
                    markers.append(m)
    fn = (footnote_text or "").strip()
    resolved, unresolved = [], []
    for m in markers:
        if m in fn or (m.isdigit() and re.search(rf"(^|\s){re.escape(m)}[.)]?\s", fn)):
            resolved.append(m)
        else:
            unresolved.append(m)
    return {"markers": markers, "resolved": resolved, "unresolved": unresolved}


def tail(text: str, n: int = 6) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())[-n:]


def has_sequence(tokens: list[str], seq: list[str]) -> bool:
    return bool(seq) and any(tokens[i:i + len(seq)] == seq for i in range(len(tokens) - len(seq) + 1))


# ---------------------------------------------------------------- split-table boxes
def _csv_rows(p: Path) -> int:
    with p.open(newline="", encoding="utf-8") as fh:
        return sum(1 for _ in csv.reader(fh))


def with_footnote(pdf: Path, box: dict) -> dict:
    with pymupdf.open(pdf) as doc:
        fn = footnote(doc[box["page"] - 1], box["bbox"], box["page_w"])
    out = {**box, "table_bottom": box["bbox"][3]}
    if fn:
        out["bbox"] = [box["bbox"][0], box["bbox"][1], box["bbox"][2], max(box["bbox"][3], fn["y1"])]
        out["footnote"] = fn["text"]
    return out


def _toks(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", t.lower())


def expected_labels(folder: Path, files: list[str]) -> list[list[str]]:
    out = []
    for f in files:
        with (folder / f"{f}.csv").open(newline="", encoding="utf-8") as fh:
            for row in csv.reader(fh):
                t = _toks(row[0])[:4] if row and row[0].strip() else []
                if t:
                    out.append(t)
    return out


def check(pdf: Path, boxes: list[dict], labels: list[list[str]]) -> dict:
    inside: list[str] = []
    with pymupdf.open(pdf) as doc:
        for b in boxes:
            pg = doc[b["page"] - 1]
            sx = pg.rect.width / b["page_w"]
            r = pymupdf.Rect(*[v * sx for v in b["bbox"]]) + (-2, -2, 2, 2)
            inside += _toks(" ".join(w[4] for w in sorted(pg.get_text("words", clip=r), key=lambda w: (w[5], w[6], w[7]))))
    have = set(inside)
    fns = [tail(b["footnote"]) for b in boxes if b.get("footnote")]
    return {
        "rows_found": sum(all(t in have for t in lab) for lab in labels),
        "rows_expected": len(labels),
        "footnote": None if not fns else all(has_sequence(inside, f) for f in fns),
    }


def main() -> None:
    folders = {json.loads((d / "layout.json").read_text())["source"]: d for d in EXT.glob("*/*") if (d / "layout.json").exists()}
    out: dict[str, dict] = {}
    labels: dict[str, list[list[str]]] = {}
    pending: list[tuple] = []
    missing = 0
    for r in csv.DictReader((ROOT / "split-table-cases.csv").open(encoding="utf-8")):
        d = folders.get(r["pdf_path"])
        first, last, n = int(r["first_page"]), int(r["last_page"]), int(r["table_rows"])
        files: list[str] = []
        if d:
            lay = json.loads((d / "layout.json").read_text())["tables"]
            if r["pieces"] != "1":
                mj = d / "merged" / "merged.json"
                for m in json.loads(mj.read_text())["merged"] if mj.exists() else []:
                    if m["pages"] == [first, last] and len(m["members"]) == int(r["pieces"]):
                        files = m["members"]
                        break
            else:
                files = [f for f, l in lay.items() if l["page"] == first and _csv_rows(d / f"{f}.csv") == n][:1]
            boxes = [
                with_footnote(ROOT / r["pdf_path"], {"page": lay[f]["page"], "bbox": lay[f]["bbox"], "page_w": lay[f]["page_w"], "page_h": lay[f]["page_h"]})
                for f in files if f in lay
            ]
        else:
            boxes = []
        missing += not boxes
        rec = {"pieces": int(r["pieces"]), "boxes": boxes}
        if boxes and d:
            if r["pieces"] == "1" and not labels.get(r["case"]):
                labels[r["case"]] = expected_labels(d, files)
            pending.append((r["case"], r["pdf_path"], rec))
        out.setdefault(r["case"], {})[r["pdf_path"]] = rec
    for c, path, rec in pending:
        if labels.get(c):
            rec["check"] = check(ROOT / path, rec["boxes"], labels[c])
    (ROOT / "dedup" / "split-boxes.json").write_text(json.dumps(out))
    print(f"{sum(len(v) for v in out.values())} PDFs, {missing} without a box")


if __name__ == "__main__":
    main()

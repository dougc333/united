"""Table cases, the frozen scorer and its self-test.

    .venv/bin/python core.py build      # copy the sample PDFs in and freeze the cases
    .venv/bin/python core.py selftest   # plant errors and measure what the scorer catches
    .venv/bin/python core.py figures    # copy the figure documents in (needs the source folder)

Everything runs from inside rsi/. Source PDFs are copied into rsi/data/ by `build`.
No model is called here: the answers come from each PDF's own text layer.
"""

from __future__ import annotations

import bisect
import collections
import hashlib
import html
import json
import random
import re
import shutil
import sys
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
REPO = HERE.parent
GROUP = "group-11-summary-benefits-plan-documents-single-column-text"
DPI = 180

# Sample from one group. Documents that share a template stay in one split, so
# a lesson learned on dev is never scored on a near-copy of the same page.
# (file-name stem, split, template family, most pages to take)
SAMPLE = [
    ("RI_RIte_Care_Benefit_Summary_English_072013", "dev", "rite-care", 4),
    ("RI_RIte_Care_Benefit_Summary_Spanish_072013", "dev", "rite-care", 3),
    ("badgercare-plus-covered-benefits-chart", "dev", "wisconsin-chart", 3),
    ("medicaid-ssi-covered-benefits-chart", "dev", "wisconsin-chart", 2),
    ("RI_Rhody_Health_Partners_Benefit_Summary_English_072013", "test", "rhody", 3),
    ("RI_Rhody_Health_Partners_Benefit_Summary_Spanish_072013", "test", "rhody", 2),
    ("RI_Rhody_Health_Partners_ACA_Expansion_Benefit_Summary_EN", "test", "rhody", 3),
    ("2024-01-22-BixbyNHeLP-Cost-Benefit-Analysis-of-Doula-Care", "shift", "research-paper", 3),
]

# Harder pages: ruled drug lists with many columns. (file-name stem, split, family, pages)
GROUP_18 = "group-18-drug-list-formulary-single-column-text"
SAMPLE_18 = [
    ("nm-2026-ifp-pdl-booklet-Spanish", "dev", "nm-booklet", [29, 67, 105]),
    ("pharmacy-pdl-advantage-lg-4t-may-2026-nm", "dev", "advantage-nm", [37, 85, 134]),
    ("CO-Large-Grp-Access-3-and-4-Tier-PDL-Eff-Sept2026", "dev", "co-large", [51, 119]),
    ("static-pharmacy-pdl-ca-large-group-4t-essential-dmhc-sept", "dev", "ca-dmhc", [54, 125]),
    ("pharmacy-pdl-oxford-ny-lg-access-3t-sept-2026", "dev", "oxford-ny", [89, 206]),
    ("pharmacy-pdl-essential-sm-4t-nm", "test", "essential-nm", [82, 129, 35]),
    ("CO-Small-Grp-Essential-5-Tier-PDL-Eff-Jan2026", "test", "co-small", [49, 114, 179]),
    ("pharmacy-pdl-illinois-essential-4t-large-group-sept-2026", "test", "illinois", [49, 114]),
]

# --------------------------------------------------------------------- storage

def read_json(name: str, default):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def write_json(name: str, value) -> None:
    DATA.mkdir(exist_ok=True)
    temp = DATA / (name + ".tmp")
    temp.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    temp.replace(DATA / name)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

# ------------------------------------------------------------------- the cases

def render_page(source: Path, page: int, output: Path, dpi: int = DPI) -> Path:
    """Rasterize one page with PyMuPDF (as document_ingestion_workflow does)."""
    with pymupdf.open(source) as document:
        output.parent.mkdir(parents=True, exist_ok=True)
        document[page - 1].get_pixmap(
            matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False
        ).save(output)
    return output


def banded_table(page: pymupdf.Page) -> dict | None:
    """The benefit tables: a grey header band over two columns, rows without rules.

    find_tables() sees only the shaded block on these pages and loses the rows
    above and below it, so take everything from the header band to the last text.
    """
    heads = [d["rect"] for d in page.get_drawings()
             if d.get("fill") and 0.25 <= d["fill"][0] <= 0.35
             and d["rect"].width > 400 and 20 < d["rect"].height < 45]
    if not heads:
        return None
    head = min(heads, key=lambda r: r.y0)
    words = [w for w in page.get_text("words")
             if head.x0 <= (w[0] + w[2]) / 2 <= head.x1
             and head.y0 <= (w[1] + w[3]) / 2 <= page.rect.height - 55]
    title = [w for w in words if w[3] <= head.y1 + 2]
    body = [w for w in words if w[3] > head.y1 + 2]
    if len(title) < 2 or not body:
        return None
    # The second column starts at the second heading word cluster.
    ordered = sorted(title, key=lambda w: w[0])
    split = max(ordered[1:], key=lambda w: w[0] - ordered[ordered.index(w) - 1][2])[0] - 6
    # A row starts where a left-column label follows a clear vertical gap.
    starts, bottom = [], head.y1
    for w in sorted((w for w in body if w[0] < split), key=lambda w: (w[1], w[0])):
        if not starts or w[1] - bottom > 8:
            starts.append(w[1] - 5)
        bottom = max(bottom, w[3])
    if not starts:
        return None
    starts[0] = head.y1
    rows = [[" ".join(w[4] for w in title if w[0] < split), " ".join(w[4] for w in title if w[0] >= split)]]
    for top, end in zip(starts, starts[1:] + [page.rect.height]):
        inside = [w for w in body if top <= (w[1] + w[3]) / 2 < end]
        rows.append([" ".join(w[4] for w in inside if w[0] < split),
                     " ".join(w[4] for w in inside if w[0] >= split)])
    box = [head.x0, head.y0, head.x1, max(w[3] for w in body) + 4]
    return {"bbox": [round(v, 1) for v in box], "rows": rows, "words": [w[4] for w in words],
            "method": "header-band"}


def phrases(page: pymupdf.Page, edges=(), bands=()) -> list[tuple[float, float, str]]:
    """(x, y, text) runs read letter by letter.

    Some PDFs carry false spaces ("V ALACYCLOVIR"), so words are split on the
    actual gap between letters (or explicit spaces that actually advance). A run
    ends at a gap wide enough to change column. It also ends at a column edge,
    except inside a section-heading band, whose title runs across columns.
    """
    # A word can be split over several text objects, so group letters by baseline.
    # Screen-reader labels are runs of letters squeezed to almost no width; drop those runs.
    # Zero-width ligature continuations (e.g. the "i" of an "fi" ligature) attach directly
    # to the preceding letter so negative kerning on the next glyph cannot reorder them.
    chars = []  # (baseline_y, x0, x1, text, size, had_space_before)
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            if abs(line.get("dir", (1.0, 0.0))[0]) < 0.5:  # skip vertical/rotated margin text
                continue
            pending_space_x = None
            line_started = False
            for span in line["spans"]:
                raw = span["chars"]
                nonspace_idx = [i for i, c in enumerate(raw) if not c["c"].isspace()]
                tiny = [raw[i]["bbox"][2] - raw[i]["bbox"][0] <= span["size"] * 0.08 for i in nonspace_idx]
                drop = set()
                i = 0
                while i < len(nonspace_idx):
                    if tiny[i]:
                        j = i
                        while j + 1 < len(nonspace_idx) and tiny[j + 1]:
                            j += 1
                        if j - i + 1 >= 3:
                            drop.update(nonspace_idx[i:j + 1])
                        i = j + 1
                    else:
                        i += 1
                span_started = False
                for idx, c in enumerate(raw):
                    if c["c"].isspace():
                        if line_started and pending_space_x is None:
                            pending_space_x = c["bbox"][0]
                        continue
                    if idx in drop or unicodedata.category(c["c"]) == "Cc":
                        continue
                    x0, x1 = c["bbox"][0], c["bbox"][2]
                    if span_started and x1 - x0 <= 1e-3 and pending_space_x is None and chars:
                        by, px0, px1, ptext, psize, psp = chars[-1]
                        chars[-1] = (by, px0, max(px1, x1), ptext + c["c"], psize, psp)
                        continue
                    had_space = pending_space_x is not None and (x0 - pending_space_x) > span["size"] * 0.08
                    pending_space_x = None
                    chars.append((c["origin"][1], x0, x1, c["c"], span["size"], had_space))
                    line_started = True
                    span_started = True
    chars.sort(key=lambda c: c[0])
    lines: list[list] = []
    for char in chars:
        if not lines or char[0] - lines[-1][-1][0] > 2:
            lines.append([])
        lines[-1].append(char)
    out = []
    for line in lines:
        run, start, end, y = "", 0.0, 0.0, 0.0
        for base, x0, x1, text, size, had_space in sorted(line, key=lambda c: c[1]):
            gap = x0 - end
            crossed = (gap > 1 and any(end - 1 <= x <= x0 + 1 for x in edges)
                       and not any(top <= y <= bottom for top, bottom in bands))
            if run and (gap > 6 or crossed):
                out.append((start, y, run))
                run = ""
            if not run:
                start, y = x0, base - size / 3
            elif had_space or gap > size * 0.15:
                run += " "
            run += text
            end = max(end, x1)
        if run:
            out.append((start, y, run))
    return out


def cluster(values, tolerance: float = 4) -> list[float]:
    found: list[float] = []
    for value in sorted(values):
        if not found or value - found[-1] > tolerance:
            found.append(value)
    return found


def grid_table(page: pymupdf.Page) -> dict | None:
    """The drug-list tables: a dark header band and a rule under every row.

    Vertical lines are missing between some columns, but the row rules are drawn
    cell by cell, so their end points give every column boundary.
    """
    drawings = page.get_drawings()
    dark = [d["rect"] for d in drawings
            if d.get("fill") and sum(d["fill"]) < 2 and d["rect"].height > 10 and d["rect"].y0 < 200]
    if not dark:
        return None
    top = min(r.y0 for r in dark)
    band = [r for r in dark if r.y0 - top < 4]
    bottom, left, right = max(r.y1 for r in band), min(r.x0 for r in band), max(r.x1 for r in band)
    flat = [d["rect"] for d in drawings
            if d["rect"].height < 1.5 and d["rect"].width > 15 and d["rect"].y0 > bottom + 2]
    upright = [d["rect"] for d in drawings if d["rect"].width < 1.5 and d["rect"].height > 8 and d["rect"].y1 > top]
    # Section headings are full-width shaded strips, often with no rule of their own.
    bands = [(i[1].y0, i[1].y1) for d in drawings if d.get("fill") for i in d["items"]
             if i[0] == "re" and i[1].width > 400 and 6 < i[1].height < 40 and i[1].y0 >= bottom]
    ys = [top, bottom] + cluster([r.y0 for r in flat] + [y for band_ in bands for y in band_])
    xs = cluster([x for r in flat for x in (r.x0, r.x1)] + [r.x0 for r in upright]
                 + [x for r in band for x in (r.x0, r.x1)])
    xs = [x for x in xs if left - 4 <= x <= right + 4]
    if len(ys) < 4 or len(xs) < 3 or right - left < 400:
        return None
    cells: dict[tuple[int, int], list] = collections.defaultdict(list)
    for x, y, text in phrases(page, xs, bands):
        if ys[0] <= y < ys[-1] and left - 4 <= x < right:
            cells[bisect.bisect_right(ys, y) - 1, max(0, bisect.bisect_right(xs, x + 1) - 1)].append((y, x, text))
    used = sorted({column for _, column in cells})
    rows = [[" ".join(t for _, _, t in sorted(cells.get((r, c), []), key=lambda v: (round(v[0] / 4), v[1])))
             for c in used] for r in range(len(ys) - 1)]
    rows = [row for row in rows if any(row)]
    # Notes and legends printed under the table, without the page number and form code.
    lines: dict[int, list] = collections.defaultdict(list)
    for x, y, text in phrases(page):
        if ys[-1] + 1 < y < page.rect.height - 10 and not re.fullmatch(r"\d{1,3}|[A-Z]{1,3}\d{6,}(?:-\w+)?", text):
            lines[round(y / 3)].append((x, text))
    notes = " ".join(t for key in sorted(lines) for _, t in sorted(lines[key]))
    return {"bbox": [round(v, 1) for v in (left, top, right, ys[-1])], "rows": rows, "notes": notes,
            "words": [cell for row in rows for cell in row if cell], "method": "row-rules"}


def page_truth(page: pymupdf.Page, banded_ok: bool = True) -> dict | None:
    """Table answers for one page: cell grids, plus every word inside each table."""
    if not banded_ok:  # group 18 pages
        grid = grid_table(page)
        return {"tables": [grid]} if grid else None
    banded = banded_table(page)
    if banded:
        return {"tables": [banded]}
    tables = []
    # Cell text comes from the page's words: Table.extract() scrambles ligatures
    # and can lose a leading "$".
    page_words = page.get_text("words")

    def inside(box):
        return [w[4] for w in page_words
                if box.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2))]

    # Real ruled lines only: the default also splits cells on text alignment.
    for table in page.find_tables(strategy="lines_strict").tables:
        rows = [[" ".join(inside(pymupdf.Rect(cell))) if cell else "" for cell in row.cells]
                for row in table.rows]
        if len(rows) < 2 or max(len(row) for row in rows) < 2:
            continue
        box = pymupdf.Rect(table.bbox)
        words = inside(box)
        tables.append({"bbox": [round(v, 1) for v in box], "rows": rows, "words": words,
                       "method": "find_tables"})
    return {"tables": tables} if tables else None


def build(force: bool = False) -> None:
    if (DATA / "cases.json").exists() and not force:
        sys.exit("Cases are frozen. Use `build --force` to replace them (and start a new test set).")
    cases, skipped = [], []
    wanted = ([(GROUP, stem, split, family, limit) for stem, split, family, limit in SAMPLE]
              + [(GROUP_18, stem, split, family, pages) for stem, split, family, pages in SAMPLE_18])
    listings = {g: (REPO / g / "files.txt").read_text(encoding="utf-8").split() for g in (GROUP, GROUP_18)}
    for group, stem, split, family, choose in wanted:
        source = next(REPO / p for p in listings[group] if Path(p).stem == stem)
        copy = DATA / "pdfs" / f"{stem}.pdf"
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, copy)
        taken = 0
        with pymupdf.open(copy) as document:
            # A number means "the first N table pages"; a list names the pages.
            numbers = choose if isinstance(choose, list) else range(1, document.page_count + 1)
            limit = len(choose) if isinstance(choose, list) else choose
            for number in numbers:
                if taken >= limit:
                    break
                truth = page_truth(document[number - 1], banded_ok=group == GROUP)
                if not truth:
                    continue
                case_id = f"{family}-{len(cases) + 1:02d}"
                render_page(copy, number, DATA / "pages" / f"{case_id}.png")
                cases.append({"id": case_id, "doc": stem, "page": number, "split": split,
                              "family": family, "group": group, "truth": truth})
                taken += 1
        if not taken:
            skipped.append(stem)
    write_json("cases.json", {"group": "Table pages from groups 11 and 18", "frozen_at": now(),
                              "pdf_sha256": {c["doc"]: sha256(DATA / "pdfs" / f"{c['doc']}.pdf") for c in cases},
                              "cases": cases})
    print(f"{len(cases)} cases", dict(collections.Counter(c["split"] for c in cases)), "skipped:", skipped)

# ------------------------------------------------------------------ the scorer

class TableParser(HTMLParser):
    """Collect the rows of every <table> as lists of cell text."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.text: list[str] = []  # all visible text, in or out of tables
        self.outside: list[str] = []  # the part that is not inside a table cell
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "title", "head"}:
            self.hidden += 1
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []
        elif tag in {"br", "p", "li"} and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in {"style", "script", "title", "head"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)
            if self.cell is None:
                self.outside.append(data)
        if self.cell is not None:
            self.cell.append(data)


def tokens(text: str) -> list[str]:
    """Words and numbers, ignoring case, ligatures, bullets and punctuation."""
    text = re.sub(r"\u00ad\s*", "", unicodedata.normalize("NFKC", text)).casefold()
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<=[^\W\d_])-\s*(?=[^\W\d_])", "", text)  # "male-\nate" is one word
    text = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", text)  # "10- 25MG" wrapped after the hyphen is "10-25MG"
    return re.findall(r"\$?\d+(?:[.:/-]\d+)*%?|[^\W\d_]+", text)


def has_digit(token: str) -> bool:
    return any(ch.isdigit() for ch in token)


def overlap(truth: collections.Counter, got: collections.Counter) -> tuple[float, float]:
    common = sum((truth & got).values())
    return (common / sum(truth.values()) if truth else 1.0,
            common / sum(got.values()) if got else (1.0 if not truth else 0.0))


def score(truth: dict, candidate_html: str) -> dict:
    parser = TableParser()
    parser.feed(candidate_html)
    notes = " ".join(table.get("notes", "") for table in truth["tables"])
    want = collections.Counter(t for table in truth["tables"] for w in table["words"] for t in tokens(w))
    want += collections.Counter(tokens(notes))
    got = collections.Counter(tokens(" ".join(parser.text)))  # tables and any text around them
    number_recall, number_precision = overlap(
        collections.Counter({t: n for t, n in want.items() if has_digit(t)}),
        collections.Counter({t: n for t, n in got.items() if has_digit(t)}))
    word_recall, word_precision = overlap(want, got)

    # A truth row is right when one output row holds its words and every number in it.
    out_rows = [collections.Counter(t for cell in row for t in tokens(cell)) for row in parser.rows]
    out_numbers = [[t for cell in row for t in tokens(cell) if has_digit(t)] for row in parser.rows]
    matched = total = 0
    used: set[int] = set()
    positions: list[int] = []
    for table in truth["tables"]:
        for row in table["rows"]:
            expect = collections.Counter(t for cell in row for t in tokens(cell))
            if sum(expect.values()) < 2:
                continue
            numbers = [t for cell in row for t in tokens(cell) if has_digit(t)]
            total += 1
            for index, found in enumerate(out_rows):
                if index in used:
                    continue
                remaining = iter(out_numbers[index])
                digits_ok = all(n in remaining for n in numbers)  # all present, same order
                if digits_ok and sum((expect & found).values()) >= 0.9 * sum(expect.values()):
                    used.add(index)
                    matched += 1
                    positions.append(index)
                    break
    # Share of matched rows that are still in reading order (longest increasing run).
    tails: list[int] = []
    for index in positions:
        slot = bisect.bisect_left(tails, index)
        tails[slot:slot + 1] = [index]
    row_order = len(tails) / len(positions) if positions else 1.0
    # Names must be exact: one wrong letter in a name cell fails the page.
    spoken = collections.Counter(tuple(tokens(cell)) for row in parser.rows for cell in row)
    names = [tuple(tokens(cell)) for table in truth["tables"] for cell in name_cells(table["rows"]) if tokens(cell)]
    exact = 0
    for name in names:
        if spoken[name] > 0:
            spoken[name] -= 1
            exact += 1
    note_words = collections.Counter(tokens(notes))
    # Notes must appear as text outside the table, as the prompt asks; words that merely
    # also occur in the table must not count as the note being there.
    outside = collections.Counter(tokens(" ".join(parser.outside)))
    note_recall = sum((note_words & outside).values()) / sum(note_words.values()) if note_words else 1.0
    result = {"number_recall": number_recall, "number_precision": number_precision,
              "word_recall": word_recall, "word_precision": word_precision,
              "row_accuracy": matched / total if total else 1.0, "row_order": row_order,
              "name_accuracy": exact / len(names) if names else 1.0, "note_recall": note_recall,
              "rows": total}
    result["passed"] = (number_recall == 1 and number_precision == 1 and word_recall >= 0.98
                        and word_precision >= 0.98 and result["row_accuracy"] == 1 and row_order == 1
                        and result["name_accuracy"] == 1 and note_recall >= 0.9)
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in result.items()}


NAME_WORDS = ("name", "medication", "drug", "medicamento", "nombre", "generic", "gen\u00e9rico",
              "benefit", "beneficio", "service", "therapeutic", "class")


def name_cells(rows: list[list[str]]) -> list[str]:
    """Cells that hold names (first column, and columns headed like a name), header row excluded."""
    if len(rows) < 2:
        return []
    columns = {0} | {i for i, head in enumerate(rows[0]) if any(w in head.casefold() for w in NAME_WORDS)}
    return [row[i] for row in rows[1:] for i in columns if i < len(row) and row[i]]


def truth_html(tables: list[list[list[str]]], notes: str = "") -> str:
    return "".join(
        "<table>" + "".join(
            "<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>" for row in rows
        ) + "</table>" for rows in tables) + (f"<p>{html.escape(notes)}</p>" if notes else "")

# ------------------------------------------------------------------- self-test

def _number_cells(tables):
    return [(t, r, c, m) for t, rows in enumerate(tables) for r, row in enumerate(rows)
            for c, cell in enumerate(row) for m in [re.search(r"\d+", cell)] if m]


def change_digit(tables, rng):
    spots = _number_cells(tables)
    if not spots:
        return False
    t, r, c, m = rng.choice(spots)
    i = m.start()
    cell = tables[t][r][c]
    tables[t][r][c] = cell[:i] + str((int(cell[i]) + 3) % 10) + cell[i + 1:]
    return True


def drop_number(tables, rng):
    spots = _number_cells(tables)
    if not spots:
        return False
    t, r, c, m = rng.choice(spots)
    cell = tables[t][r][c]
    tables[t][r][c] = cell[:m.start()] + cell[m.end():]
    return True


def invent_amount(tables, rng):
    t = rng.randrange(len(tables))
    r = rng.randrange(len(tables[t]))
    tables[t][r][-1] += f" ${rng.randrange(7000, 9999)}"
    return True


def swap_between_rows(tables, rng):
    spots = _number_cells(tables)
    pairs = [(a, b) for a in spots for b in spots
             if a[0] == b[0] and a[1] < b[1] and a[2] == b[2]
             and tokens(tables[a[0]][a[1]][a[2]]) != tokens(tables[b[0]][b[1]][b[2]])
             and {t for t in tokens(tables[a[0]][a[1]][a[2]]) if has_digit(t)}
             != {t for t in tokens(tables[b[0]][b[1]][b[2]]) if has_digit(t)}]
    if not pairs:
        return False
    (t, r1, c, _), (_, r2, _, _) = rng.choice(pairs)
    tables[t][r1][c], tables[t][r2][c] = tables[t][r2][c], tables[t][r1][c]
    return True


def drop_row(tables, rng):
    spots = [(t, r) for t, rows in enumerate(tables) for r, row in enumerate(rows)
             if sum(1 for cell in row if tokens(cell)) >= 2]
    if not spots:
        return False
    t, r = rng.choice(spots)
    del tables[t][r]
    return True


def swap_within_row(tables, rng):
    """Put a row's values under the wrong columns."""
    pairs = []
    for t, rows in enumerate(tables):
        for r, row in enumerate(rows):
            numbers = [[x for x in tokens(cell) if has_digit(x)] for cell in row]
            pairs += [(t, r, i, j) for i in range(len(row)) for j in range(i + 1, len(row))
                      if numbers[i] and numbers[j] and numbers[i] != numbers[j]]
    if not pairs:
        return False
    t, r, i, j = rng.choice(pairs)
    tables[t][r][i], tables[t][r][j] = tables[t][r][j], tables[t][r][i]
    return True


def typo_name(tables, rng):
    """One wrong letter inside a name."""
    spots = [(t, r, c) for t, rows in enumerate(tables) for r, row in enumerate(rows[1:], 1)
             for c, cell in enumerate(row) if c == 0 and re.search(r"[A-Za-z]{4}", cell)]
    if not spots:
        return False
    t, r, c = rng.choice(spots)
    cell = tables[t][r][c]
    letters = [m.start() + 1 for m in re.finditer(r"[A-Za-z]{3}", cell)]
    i = rng.choice(letters)
    tables[t][r][c] = cell[:i] + ("e" if cell[i].lower() != "e" else "a") + cell[i + 1:]
    return True


MUTATIONS = [change_digit, drop_number, invent_amount, swap_between_rows, swap_within_row, drop_row, typo_name]


def drop_notes(tables, rng):  # counted in selftest(), which leaves the notes out of the output
    return True


def selftest() -> dict:
    cases = read_json("cases.json", {}).get("cases", [])
    if not cases:
        sys.exit("No cases. Run `core.py build` first.")
    caught = {m.__name__: [0, 0] for m in [*MUTATIONS, drop_notes]}
    inconsistent, misses = [], []
    for case in cases:
        grids = [t["rows"] for t in case["truth"]["tables"]]
        notes = " ".join(t.get("notes", "") for t in case["truth"]["tables"])
        clean = score(case["truth"], truth_html(grids, notes))
        if notes.strip():  # leaving the notes out must fail the page
            caught["drop_notes"][1] += 1
            caught["drop_notes"][0] += not score(case["truth"], truth_html(grids))["passed"]
        if not clean["passed"]:
            inconsistent.append({"id": case["id"], **clean})
        for mutation in MUTATIONS:
            for trial in range(5):
                rng = random.Random(f"{case['id']}-{mutation.__name__}-{trial}")
                tables = [[list(row) for row in rows] for rows in grids]
                if not mutation(tables, rng):
                    continue
                result = score(case["truth"], truth_html(tables, notes))
                # On an inconsistent case "failed" proves nothing, so require a drop.
                detected = not result["passed"] if clean["passed"] else any(
                    result[k] < clean[k] for k in
                    ("number_recall", "number_precision", "word_recall", "row_accuracy", "row_order"))
                caught[mutation.__name__][1] += 1
                caught[mutation.__name__][0] += detected
                if not detected:
                    misses.append({"id": case["id"], "mutation": mutation.__name__, "trial": trial})
    report = {"ran_at": now(), "cases": len(cases),
              "consistent_cases": len(cases) - len(inconsistent),
              "inconsistent": inconsistent, "misses": misses,
              "caught": {name: {"detected": d, "planted": n} for name, (d, n) in caught.items()}}
    write_json("selftest.json", report)
    return report

# --------------------------------------------------------------- figure inputs

def figures(source_root: Path) -> None:
    """Copy the figure documents into data/figures/ (a one-time file copy, no imports)."""
    wanted = {
        "ey": "research/ey-limra-workforce-benefits-study-final-2025.pdf",
        "kff": "benefits_research/files.kff.org/attachment/Employer-Health-Benefits-Survey-2025-Annual-Survey.pdf",
    }
    for folder in ("ADP_Benefits_Survey", "Vivvi", "hac-white-paper", "2024_white_paper",
                   "Pandemic-Effect", "CRI_WP"):
        match = next((p for p in sorted((source_root / "benefits_research").rglob("*.pdf"))
                      if folder in p.name), None)
        if match:
            wanted[folder] = str(match.relative_to(source_root))
    documents = []
    for name, relative in wanted.items():
        target = DATA / "figures" / f"{name}.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_root / relative, target)
        with pymupdf.open(target) as document:
            visual = [n for n, page in enumerate(document, 1)
                      if page.get_images() or len(page.get_drawings()) > 25]
            documents.append({"name": name, "file": Path(relative).name, "pages": document.page_count,
                              "visual_pages": visual, "sha256": sha256(target)})
        print(name, documents[-1]["pages"], "pages,", len(visual), "with images or drawings")
    write_json("figures.json", documents)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "build":
        build("--force" in sys.argv)
    elif command == "selftest":
        print(json.dumps({k: v for k, v in selftest().items() if k != "misses"}, indent=1))
    elif command == "figures":
        figures(Path(sys.argv[2]).expanduser())
    else:
        print(__doc__)

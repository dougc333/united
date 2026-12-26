"""Which flagged pages probably had a right draft all along, because only the check or a merged cell was the trouble.

    python harmless.py      writes planning/probably_fine.csv (rel_path, page, document, reason)

Looks at the pages in planning/fixed_by_code.csv, old version beside new. A page is listed if every row holds the same texts in
the same order, and each text stands in a column that its cell covers in the new version. Not listed: a cell with several
amounts or answers one after the other, a label cell that holds several list items over several rows, a chart, a legend,
or a column that is empty under its heading (its cells may say something by color).
"""
import csv, json, re

from config import HOME
from table_review import LEFT, UP, spans

AMOUNT = r"(?:\$[\d,.]+|[\d,.]+%|Yes|No|None)"
SEVERAL = re.compile(rf"(?<!\S){AMOUNT}(?:\s+{AMOUNT})+(?!\S)")
real = lambda c: str(c).strip() not in ("", LEFT, UP)  # noqa: E731


def text(blocks):
    return [" ".join(str(b.get("text", "")).split()) for b in blocks if b["type"] != "table"]


def places(rows):
    """For each row its texts, each with the columns that its cell covers."""
    return [[(" ".join(str(x).split()), c, c + spans(rows, r, c)[0]) for c, x in enumerate(row) if real(x)] for r, row in enumerate(rows)]


def doubtful(rows):
    for r, row in enumerate(rows):
        for c, x in enumerate(row):
            if real(x) and (SEVERAL.search(str(x)) or spans(rows, r, c)[1] > 1 and re.search(r"\S.*[•·]", str(x))):
                return True
    wide = max(map(len, rows))
    return len(rows) > 3 and any(real(rows[0][c]) and not any(len(r) > c and str(r[c]).strip() for r in rows[1:]) for c in range(min(wide, len(rows[0]))))


def harmless(old, new):
    a, b = ([t["rows"] for t in x if t["type"] == "table"] for x in (old, new))
    if text(old) != text(new) or len(a) != len(b) or any(doubtful(t) for t in b) or any(t["type"] == "figure" for t in new):
        return None
    if a == b:
        return "only the check was mistaken"
    for x, y in zip(a, b):
        x, y = places(x), places(y)
        if len(x) != len(y) or any(len(p) != len(q) or any(s[0] != t[0] or not (t[1] <= s[1] < t[2] or s[1] <= t[1] < s[2]) for s, t in zip(p, q)) for p, q in zip(x, y)):
            return None
    return "only a merged cell differs"


def main():
    out = []
    for r in csv.DictReader(open(HOME / "planning/fixed_by_code.csv")):
        d = HOME / "out_batch2" / r["document"] / f"page-{int(r['page']):03d}"
        new, old = (json.loads((x / "blocks.json").read_text()) for x in (d, d / "before-rule"))
        why = harmless(old, new)
        if why:
            out.append({**{k: r[k] for k in ("rel_path", "page", "document")}, "reason": why})
    with open(HOME / "planning/probably_fine.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["rel_path", "page", "document", "reason"])
        w.writeheader()
        w.writerows(out)
    return out


if __name__ == "__main__":
    print(len(main()))

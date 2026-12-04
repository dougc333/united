# UHC Dual Complete HI-S001 — HTML build

One styled HTML page per PDF page (52 pages + index), generated from
`2025-HI-EK-H2406-051-000-EN.pdf` (702×810 pt, portrait).

## Directory

| Path | What it is |
|---|---|
| `index.html` | Page index — links to all 52 pages |
| `page-01.html … page-52.html` | One page per PDF page |
| `spec.yaml` | Declarative spec: typography, layout rules, table handling, output format |
| `build_html.py` | Generic generator (raw pdfplumber extraction) |
| `tune.py` | Hand-tuned generator for the 10 table-heavy pages |

## What `tune.py` does

`tune.py` is the hand-tuning generator for the 10 table-heavy pages:
**pages 5, 6, 7, 10, 11, 12, 13, 14, 29, 39**.

It does **not** read the PDF at all — it rewrites those pages with HTML built
from the actual page renders. Its pieces:

- **`page()`** — wraps any HTML fragment in the shared shell (head, title,
  teal header bar, page-number footer).
- **Helpers** — `band()` for the teal section header, `td` / `td_lbl` / `tr` /
  `table_open` / `table_close` for building tables, `secrow()` for the bold
  section-title rows, `body_row()` for label/in-network/out-of-network rows.
- **Per-page content functions** — `s5()`, `s6()`, `s7()`, `s10()`, `s11()`,
  `s12()`, `s13()`, `s14()`, `s29()`, `s39()`. Each builds the exact header
  bands and table rows for that page. E.g. `s5()` produces the "Plan costs"
  and "Medical benefits" bands with their rows; `s29()` and `s39()` produce the
  form pages (checklists, signature lines, applicant form).
- **`PAGES` dict** — maps page number → builder function. Running the script
  calls each builder and writes `page-NN.html` in its own directory.

When you re-run it, it regenerates exactly the 10 tuned pages using the same
hard-coded content — overwriting whatever was in those files. It is
intentionally **not** the generic extractor (that is `build_html.py`, which
would regenerate everything from raw pdfplumber output and clobber these
hand-tuned versions).

To change a page, edit the matching `sN()` function in `tune.py` and re-run it:

```bash
python tune.py
```

> ⚠ Order matters. `build_html.py` regenerates **all 52** pages from raw
> pdfplumber output and will overwrite the hand-tuned pages with worse
> versions. Run it first (if you need to refresh the plain pages), then
> re-run `tune.py` to re-apply the hand-tuned tables.

## What `build_html.py` does

Generic generator: extracts each page with `pdfplumber`, groups words into
lines by font size (title ≥26 pt → `h1`, ≥14 pt → `h2`, else `p`), extracts
tables as `<table>` elements, and renders one `page-NN.html` per PDF page plus
an `index.html`. It reads the PDF at the absolute path hard-coded in the file
(`SRC = …/2025-HI-EK-H2406-051-000-EN.pdf`).

```bash
python build_html.py    # regenerates ALL pages (overwrites hand-tuned pages)
python tune.py          # re-applies the 10 hand-tuned pages
```

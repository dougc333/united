# Table detection: what a correct box is

Status: the rules marked **decided** come from the reviewer. The rest are proposals to confirm before they are coded.

## Rules

1. **One box per table per page.** A box holds exactly one table: every row, nothing cut off, no second table inside it. (decided)
2. **Always include the footnote.** The footnote text directly under a table belongs to the table, so the box includes it. A box that stops above its footnote is wrong. (decided)
3. **A table that continues on the next page** gets one box on each page. The footnote goes with the piece that sits on the page where it is printed, normally the last piece. (proposed)
4. **Small margins are fine.** A few points of white space around the table does not make a box wrong. (proposed)

### What counts as the footnote (proposed)

- Text that starts right under the table's last row with no heading in between.
- Usually set in a smaller type size than the table, and often starting with a superscript number or symbol (`1`, `*`, `†`) that matches a mark in the table.
- It ends at the next heading, the next table, a larger vertical gap than the line spacing, or the page footer.
- QR codes, logos and "scan this code" callouts are not footnotes and stay outside the box.

## Defect types

| Defect | Meaning |
|---|---|
| truncated | rows at the end are outside the box |
| shifted | the box starts or ends in the wrong place, cutting off top rows |
| oversized | the box takes in a second table or a lot of unrelated text |
| wrong_table | the box marks a different table |
| missing_piece | the table continues on another page that has no box |
| footnote_missing | all rows are inside, but the footnote under the table is outside |

`footnote_missing` is new and follows from rule 2.

## Status in the code

Done:
- `src/dedup/footnote.py` finds the footnote under a table (smaller type, directly under the last row, stops at a gap, larger type or an image such as a QR code).
- `src/dedup/split_boxes.py` extends every box down to the end of its footnote. one union box is the label; `table_bottom` records where the table itself ends (the footnote lies between that line and the box bottom), and `footnote` keeps its text, and the check reports `footnote: true` when the footnote is inside the box.
- The box judge (`box_judge.py`) uses footnote-inclusive boxes as the correct answer, has a `footnote_missing` defect and mutation, and tells the model to expect the footnote. `test_box_judge.py` has footnote tests (26 tests, all pass).
- Box review shows "+ footnote" on each PDF and lists any box with the footnote outside under "box check failed".

Result on the 537 PDFs in `dedup/split-boxes.json`: 444 have a footnote and it is inside the box; 93 have none found.

Known gaps:
- **Footnotes set in the same type size as the table are missed** (the rule needs smaller type). Case 5 (the SafeTrip pre-sale PDFs, 28 PDFs) looks like this: a definition line sits under the table at body size. Those boxes are probably missing their footnote.
- Where nothing sits under the table (end of page) or another table starts right below it (case 6), no footnote is found, which is correct.
- The row check uses PyMuPDF's own boxes, so the footnote rule is only as good as the footnote finder. A human-drawn box is the check on that.

## Human drawn boxes

A box drawn by a person is the gold for that table. Store one box (table plus footnote) and the table's bottom edge, not a separate footnote box. It follows the same rules, and the review page should show whether the footnote is inside.

## Gate for the self-improving loop

A change to the detection code is adopted only if it raises the score on the human-confirmed boxes and does not break any table that was already correct. The scorer, the gold boxes and the judge prompt are not changed by the loop.

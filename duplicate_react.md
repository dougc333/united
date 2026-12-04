# Duplicate correction loop and human review

Plan only; nothing in this file is built yet. The duplicate detection it builds on exists: `src/dedup/dedup_pdfs.py`, the
`united-dedup` Temporal queue (`temporal/dedup_*.py`), and the results in `dedup/<group-folder>.json`.

## Why the tables disagree today

`dedup_pdfs.py` hashes each table as PyMuPDF `find_tables` returns it, page by page. If two copies of a document paginate
differently, the same table is split at different rows and the hashes differ even though the content is identical. Cell text
differences cause the same problem: hyphenated line breaks, repeated header rows, currency formats, merged cells. A group of
documents that look like duplicates but whose tables do not match are probably re-flowed copies, so a table's identity has to stop
depending on pagination.

## Correction loop (a Temporal workflow on the dedup queue)

1. **Candidate pairs.** Pairs that disagree between signals: same shingle hash but different table hash; shingle Jaccard of 0.8 or
   more (needs MinHash, which is not built); pairs a human has already marked as duplicates.
2. **Diagnose each pair.** Align the two PDFs' tables by order and position. Label the mismatch:
   - page split or join (row totals match),
   - formatting difference (cells match after stronger cleaning),
   - structure difference (column counts differ),
   - missing table (one side found none).
3. **Fix ladder.** Apply in this order and rehash after each; stop at the first level where the pair matches.
   - L1 cleaner normalisation: Unicode normalisation, strip punctuation and currency symbols, undo hyphen breaks, drop empty rows
     and columns.
   - L2 join page-spanning tables before hashing: reuse `continues()` and `repeated_header_rows()` from
     `src/table/merge_tables.py`, so a table's identity is the joined table.
   - L3 row-level similarity: hash each row and compare the sets (for example 90% row overlap), which survives splits and column
     reordering.
   - L4 re-extract only the mismatched pages with Docling or MinerU on the existing table queue.
   - L5 send to a human.
4. **Record evidence.** For every pair save the level that matched and a cell-level diff in `dedup/refine/<group>.json`. Status per
   pair: auto-confirmed, needs review, or rejected.
5. **Adopt rules only through a gate.** When a new fix (for example a new L1 rule) would match more pairs, rerun the dedup on the
   human-labelled pairs first and adopt it only if precision on confirmed-not-duplicate pairs does not drop. This stops aggressive
   normalisation from merging different tables.
6. **Loop control.** The workflow runs rounds until no new pairs are auto-confirmed or a round limit is reached, then publishes the
   review queue.

## Human review in the React app

Extend the table review app (`table-review/ui`, server `table-review/server.py`) instead of creating a third app: it already has the
PDF pane, the table views and saved choices.

- **New "Duplicates" tab.** Candidate clusters, filterable by signal, correction level and status, sorted by uncertainty so the
  least certain pairs come first.
- **Cluster view.** Member PDFs side by side with their table boxes highlighted; below them an aligned table diff with differing
  cells marked, a "joined across pages" flag, and the level that matched.
- **Buttons.** Duplicate, Not duplicate, Choose canonical copy, and "these two tables are the same" / "different", with keyboard
  shortcuts like the existing 1-5 keys.
- **Storage.** Decisions are saved to `dedup/decisions.json` (like `choices.json` today) through new endpoints on
  `table-review/server.py`: list clusters, pair diff, save decision.
- **Feedback into the loop.** Confirmed equivalences become matches the loop skips; "not duplicate" labels become the negative cases
  for the gate in step 5 above.
- **Badge on existing items.** A duplicate-cluster badge on table items, next to the identical-table marker that `mark_duplicates`
  already shows.

## Build order

1. Candidates, diagnosis and levels L1-L2 (no re-extraction needed), written to `dedup/refine/`.
2. The decisions file, the server endpoints and the Duplicates tab.
3. L3-L5 and the Temporal loop that runs the rounds.
4. The gate that adopts a rule from human labels.

## Limits to keep in mind

- The existing dedup is exact: a changed word breaks the shingle hash, and tables match only when a PDF's whole set of tables is
  identical.
- `merge_tables.py` thresholds (page edges, column agreement) are heuristics, so a wrong join has to be traceable; its `merged.json`
  already records the member files.
- Auto-confirmed pairs are only as good as the gate's labelled set, so the human labels come first.

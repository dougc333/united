# Group 1: pre-sale material (UnitedHealthcare Global SafeTrip policy documents)

52 single-column text PDFs listed in `files.txt` (`files.csv` adds pages, size and complexity score).
From `similar_harness_spec.md`, group 1 of the ranked groups. No LLM is used anywhere in this folder.

| Path | What it is |
|---|---|
| `src/harness_text.py` | PDF to HTML harness; `python src/harness_text.py all` renders and checks every PDF |
| `specs/<pdf>.json` | one draft spec per PDF (`draft-unreviewed`, generated from the harness's own output) |
| `src/build_review.py` | builds `src/review.html`: PDF page on the left, extracted HTML on the right, approval buttons |
| `src/serve_review.py` | serves the review page and saves approvals as `approvals/<pdf>.approval.json` |
| `src/qc.py` | builds `qc-result.json` (provenance, harness result, approval status per document) |
| `qc-result.json` | one record per document; regenerate with `python src/qc.py build` |

Review workflow (run from this folder):

```bash
python src/qc.py build          # harness results + provenance -> qc-result.json, out/qc-base.json
python src/build_review.py      # -> src/review.html (and out/pages, out/html)
python src/serve_review.py      # open http://127.0.0.1:8770/src/review.html; approvals are saved as JSON
```

`out/` and `src/review.html` are generated and not committed. 29 pages in 5 PDFs (7003, 7009, 9903, 9906, 9909)
have no text layer; they are flagged `needs OCR` and have no HTML. The PDFs live in `../pdfs/` (not in git).

## Processing time

This group's harness has no timing code, so there is no `processing-times.csv`. These figures come from the per-PDF
`process_pdf` activity durations in the Temporal run `united-group-01-pre-sale-material` (harness processing only, not QC).
The 8 worker processes run documents in parallel, so each time includes contention from the others.

| Measure | Value |
|---|---|
| Documents | 52 |
| Average per document | 0.88 s |
| Median | 0.80 s |
| Worst case | 1.97 s (`9903_Pre-Sale.pdf`) |
| Next slowest | 1.80 s (`9906_Pre-Sale.pdf`), 1.60 s (`4003v1_Pre-Sale.pdf`) |
| Total work | 46 s, spread across the 8 worker processes |

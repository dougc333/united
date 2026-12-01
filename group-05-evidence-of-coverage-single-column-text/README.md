# Group 5: evidence of coverage (EG-H####), single-column text

329 PDFs listed in `files.txt` (`files.csv` adds pages, size and complexity score): UnitedHealthcare Evidence of Coverage
documents (EG-H#### form numbers, 16,420 pages) with single-column text on the sampled pages, group 5 of the ranked groups in
`../similar_harness_spec.md`. Same pipeline as groups 1-4, but the PDFs are processed by a Temporal workflow (one activity per
PDF, retried twice) on the shared dev server; no LLM is used.

```bash
T=/Users/dc/geha/temporal_crawler/src/.venv/bin/python     # has temporalio + pymupdf; dev server on 127.0.0.1:7243
$T src/temporal_run.py worker &                            # task queue united-group05, 8 processes
$T src/temporal_run.py start                               # run the workflow, writes processing-times.*
python src/qc.py build && python src/build_review.py       # qc-result.json, src/review.html
```

| Path | What it is |
|---|---|
| `src/harness_text.py` | PDF to HTML harness; `python src/harness_text.py all` renders and checks every PDF |
| `specs/<pdf>.json` | one draft spec per PDF (`draft-unreviewed`, generated from the harness's own output) |
| `processing-times.csv` | processing time per document, latest run (wall, CPU, parse/render/check seconds, per page) |
| `processing-times.jsonl` | one line appended per run, with every document's timing, so runs can be compared |
| `src/build_review.py` | builds `src/review.html`: PDF page left, extracted HTML right, approval buttons |
| `src/serve_review.py` | serves the review page (port 8774) and saves approvals as `approvals/<pdf>.approval.json` |
| `approvals/<pdf>.approval.json` | page approvals saved from the review page (page, HTML hash, time, reviewer) |
| `flags/<pdf>.flags.json` | error flags drawn on the review page: page, bounding box in PDF points, error type, note, resolved |
| `src/qc.py` | builds `qc-result.json` (provenance incl. processing time, harness result, approval status) |

```bash
python src/qc.py build          # harness results + provenance -> qc-result.json, out/qc-base.json
python src/build_review.py      # -> src/review.html (and out/pages, out/html)
python src/serve_review.py      # open http://127.0.0.1:8774/src/review.html; approvals are saved as JSON
```

Processing times are measured inside each worker process while 8 documents run in parallel, so they include CPU and
disk contention; `cpu_s` is less affected. On the review page, **Flag error** draws a bounding box on a page image and records an error type and note; flags and
approvals are saved only when the page is opened through `serve_review.py`.

`out/` and `src/review.html` are generated and not committed.

# Group 22: member handbook / getting started: single-column text

> **Generation notice:** ChatGPT restored/generated this bootstrap harness, document manifest, and draft page specifications on 2026-12-01. The specifications are `draft-unreviewed` artifacts derived from the harness output and require independent human approval; they are not ground truth.

124 PDFs listed in `files.txt` (`files.csv` adds pages, size and complexity score), 8828 pages, group 22 of the ranked groups in
`../similar_harness_spec.md` (single-column text). The harness is the group 6 single-column text reader; for multi-column or table-heavy layouts expect order or precision failures that need layout logic. No LLM is used.

Run it from the dashboard (`temporal/`: category workflow, then the QC workflow) or by hand:

```bash
python src/harness_text.py all    # render + check every PDF, writes processing-times.*
python src/qc.py build            # qc-result.json, out/qc-base.json
python src/build_review.py        # src/review.html
python src/serve_review.py        # http://127.0.0.1:8791/src/review.html (approvals and flags saved as JSON)
```

| Path | What it is |
|---|---|
| `src/harness_text.py` | PDF to HTML harness; `python src/harness_text.py all` renders and checks every PDF |
| `specs/<pdf>.json` | one draft spec per PDF (`draft-unreviewed`, generated from the harness's own output) |
| `processing-times.csv` | processing time per document, latest run (wall, CPU, parse/render/check seconds, per page) |
| `processing-times.jsonl` | one line appended per run, with every document's timing, so runs can be compared |
| `src/build_review.py` | builds `src/review.html`: PDF page left, extracted HTML right, approval buttons |
| `src/serve_review.py` | serves the review page (port 8791) and saves approvals as `approvals/<pdf>.approval.json` |
| `approvals/<pdf>.approval.json` | page approvals saved from the review page (page, HTML hash, time, reviewer) |
| `flags/<pdf>.flags.json` | error flags drawn on the review page: page, bounding box in PDF points, error type, note, resolved |
| `src/qc.py` | builds `qc-result.json` (provenance incl. processing time, harness result, approval status) |

```bash
python src/qc.py build          # harness results + provenance -> qc-result.json, out/qc-base.json
python src/build_review.py      # -> src/review.html (and out/pages, out/html)
python src/serve_review.py      # open http://127.0.0.1:8791/src/review.html; approvals are saved as JSON
```

Processing times are measured inside each worker process while 8 documents run in parallel, so they include CPU and
disk contention; `cpu_s` is less affected. On the review page, **Flag error** draws a bounding box on a page image and records an error type and note; flags and
approvals are saved only when the page is opened through `serve_review.py`.

`out/` and `src/review.html` are generated and not committed.

# Review before Opus

A page on this Mac to look at the 300 hard pages before Opus reads them. No model is called.

Start: `/Users/dc/geha/.venv/bin/python /Users/dc/united/opus_review/server.py`, then open http://127.0.0.1:8799

- `answers.json`: the present answers. `answers.jsonl`: every click, in order. A page without an answer goes to Opus.
- `docling/`: Docling's reading of each page with its boxes, made by `docling_boxes.py` (finished pages are skipped).
- The "Instructions" tab saves new versions next to the original: `plan_united/planning/instructions-to-revise.v2.md` and so on. Opus uses a version only after it is put into `plan_united/src/english_run.json` and `figures_run.json`.
- The causes come from `plan_united/src/causes.py` and `plan_united/planning/hard_causes.csv`.
- Answers: Opus, "The draft is fine" (keep), "Has a figure", "Leave out", "Provider list". Pages marked "Fixed by code" skip Opus unless they have an answer.

## Results after Opus

Open http://127.0.0.1:8799/results. PDF with the boxes on the left, finished page on the right, one button for each figure's HTML version, and Correct or Wrong with a note.

- `results_sample.json`: the fixed random 20 of all 300 finished pages (drawn once by `results_sample.py`). Only these give the error rate. The other groups are riskier pages on purpose.
- `verdicts.json` and `verdicts.jsonl`: the judgments. The answers from before Opus stay in `answers.json`.
- The 373 benefit and drug pages have their own fixed random 20 (`results_sample_benefit.json`). The newest server code runs at http://127.0.0.1:8872 (REVIEW_PORT=8872); a server started before 25 Dec 2026, 21:00 on port 8799 doesn't show these pages until it is restarted. Both save to the same files.

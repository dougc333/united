# Stopped on Dec 26, 2026, about 1:40 AM PT

Nothing here runs until there is a new go. No model runs, no upload to the bucket, no Colab run, no opening of the locked set (0 of 3 openings used).

## 1. Second round of the hill climbing (Temporal): stopped, not finished
- Starts from the two parts that held up (filler words out, numbers decide) and tries 6 changes, one at a time, on 7,800 questions in two forms: as asked, and as keywords.
- Measured and stored in `runs/large/`: the starting version, plain BM25, the old version and 5 changes completely; the everyday word list 43 of 52 batches. No change has been judged yet, so there is no result.
- The workflow is terminated and its worker is stopped. The ledger has the plan (run 58) and a line that it was stopped.
- **To go on:** start the worker (`bin/py search_evals/temporal_check.py`), then `temporal_check.py climb search_evals/runs/climb-1.json`, then `wait <id>`. It writes a new plan line and skips everything measured.
- **Don't change these before it is finished**, or everything is measured again: search.py, everyday.py and the other files in `CODE` of `provider_search/evals/big.py`, the index, `questions/large.json`.
- Afterwards: set the result as the version in use, refresh `results/versions.json` (`loop.py versions`), README, FRONT_END.md, design.md. The first round's result is `results/large-parts.json` (run 57).
- Warning: `search_config.json` still holds the old version (26% on the 7,800 questions). The climb replaces it when it finishes.

## 2. Phone numbers and NPIs: written, not connected
- `provider_search/pipelines/numbers.py` turns every way of writing them into plain digits, by code. Tests on made-up numbers pass (`tests/test_numbers.py`).
- `check_numbers.py` tests 22 phone and 8 NPI forms on both tools; the result before the change is `results/numbers-before.json`.
- **To go on, after round 2:** use `find` in search.py, `one` in the filter and in get_provider; list the matches for 7 digits and tell the agent to ask for the area code; run `check_numbers.py` again; add all forms as practice questions in both groups of states.

## 3. Replay of Opus's own searches: done
- `replay.py`, `results/replay.json`: 86 saved searches, 75 with a right provider in the answer key. Right provider in the first 10: plain BM25 68, the two kept parts 68, the old version 56.
- So for the agent the kept parts are no better than plain BM25 on these searches. Only taking out the old changes helps. A search change counts for the agent only if it also helps here.

## 4. Colab model in the place of Opus: packed, not tested, not uploaded
- `colab/`: `qwen_lm.py` (the model), `ask.py` (the questions), `start.py` (three stages: 10 questions, the 179 that Opus had, 650 pairs of plain BM25 against the kept search), `first_cell.py` (install and load the model), `cell.txt` (second cell), `pack.py`, `fake_server.py`.
- `colab/search.zip`, 742 MB, only on the Mac. Checked by code: none of the 350 locked and test questions is inside.
- **Open:** the test with the fake server didn't start (bin/py changes the folder: give `fake_server.py` and `ask.py` absolute paths, and call them without a shell variable that holds two words). `kept` in the package is still the old version from `search_config.json`: pack again after round 2.
- A100 with 40 GB: by vLLM's documentation FP8 weights work there with 16-bit computing; about 6 GB for conversations and about 8 questions at once are calculated, not measured. Time and units are not known yet: stage 2 measures them.
- The upload to the bucket was asked for and not answered with a yes. Ask again.

## 5. Later
Practice questions for hospitals, hours and ages (`provider_search/evals/sources_set.py`, not run yet), one loop run for each source, and the ranked list of outside sources.

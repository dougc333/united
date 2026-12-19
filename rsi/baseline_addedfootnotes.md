# Baseline with footnotes in the task

DeepSeek `deepseek/deepseek-v4.1-flash` on the 24 dev pages, three runs, one prompt, no lessons, no tuning. The task now includes the notes and footnotes printed under a table (as `<p>` paragraphs), and every name must be copied exactly. Run 172103 to 173935 (times are UTC clock times).

## Result

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Pages passed | 17/24 | 17/24 | 20/24 |

- Mean pass rate **75%**, median 17/24, range 17 to 20 pages (spread 3).
- **14 pages passed all three runs, 7 passed some runs and failed others, 3 failed every run.**
- Cost $0.240 for 72 page-runs; 77,976 input and 452,258 output tokens; 27 minutes of model time.
- 6 page-runs ended because DeepSeek hit the 16,000-token output limit.

## Compared with the first baseline (tables only, old scorer)

| | First baseline (v1) | This baseline |
|---|---|---|
| Prompt | tables only | tables, notes and exact names |
| Pages passed per run | 18/24, 20/24, 20/24 | 17/24, 17/24, 20/24 |
| Mean pass rate | 81% | 75% |

The two are not like for like: the task, the prompt and the scorer all changed.

## Why pages failed

A failed page-run can fail on several checks at once.

| Check that failed | Page-runs | Pages |
|---|---|---|
| names | 8 | 4 |
| ran out of output budget | 6 | 6 |
| words | 4 | 2 |
| numbers | 2 | 1 |
| rows | 2 | 1 |

## Every dev page

| Page | Document | Pass | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|
| rite-care-01 | RI_RIte_Care_Benefit_Summary_Engli | 3/3 | pass | pass | pass |
| rite-care-02 | RI_RIte_Care_Benefit_Summary_Engli | 3/3 | pass | pass | pass |
| rite-care-03 | RI_RIte_Care_Benefit_Summary_Engli | 3/3 | pass | pass | pass |
| rite-care-04 | RI_RIte_Care_Benefit_Summary_Engli | 3/3 | pass | pass | pass |
| rite-care-05 | RI_RIte_Care_Benefit_Summary_Spani | 3/3 | pass | pass | pass |
| rite-care-06 | RI_RIte_Care_Benefit_Summary_Spani | 3/3 | pass | pass | pass |
| rite-care-07 | RI_RIte_Care_Benefit_Summary_Spani | 3/3 | pass | pass | pass |
| wisconsin-chart-08 | badgercare-plus-covered-benefits-c | 1/3 | words | words | pass |
| wisconsin-chart-09 | badgercare-plus-covered-benefits-c | 3/3 | pass | pass | pass |
| wisconsin-chart-10 | badgercare-plus-covered-benefits-c | 3/3 | pass | pass | pass |
| wisconsin-chart-11 | medicaid-ssi-covered-benefits-char | 1/3 | numbers, words | numbers, words | pass |
| wisconsin-chart-12 | medicaid-ssi-covered-benefits-char | 3/3 | pass | pass | pass |
| nm-booklet-24 | nm-2026-ifp-pdl-booklet-Spanish | 0/3 | names | names | ran out of output budget |
| nm-booklet-25 | nm-2026-ifp-pdl-booklet-Spanish | 3/3 | pass | pass | pass |
| nm-booklet-26 | nm-2026-ifp-pdl-booklet-Spanish | 2/3 | pass | pass | names |
| advantage-nm-27 | pharmacy-pdl-advantage-lg-4t-may-2 | 0/3 | names, rows | names, rows | ran out of output budget |
| advantage-nm-28 | pharmacy-pdl-advantage-lg-4t-may-2 | 3/3 | pass | pass | pass |
| advantage-nm-29 | pharmacy-pdl-advantage-lg-4t-may-2 | 3/3 | pass | pass | pass |
| co-large-30 | CO-Large-Grp-Access-3-and-4-Tier-P | 2/3 | pass | ran out of output budget | pass |
| co-large-31 | CO-Large-Grp-Access-3-and-4-Tier-P | 3/3 | pass | pass | pass |
| ca-dmhc-32 | static-pharmacy-pdl-ca-large-group | 2/3 | pass | ran out of output budget | pass |
| ca-dmhc-33 | static-pharmacy-pdl-ca-large-group | 2/3 | ran out of output budget | pass | pass |
| oxford-ny-34 | pharmacy-pdl-oxford-ny-lg-access-3 | 0/3 | names | names | names |
| oxford-ny-35 | pharmacy-pdl-oxford-ny-lg-access-3 | 2/3 | ran out of output budget | pass | pass |

## What went wrong, in detail

- **wisconsin-chart-08, run 1**: words. Scores: numbers 100%/100%, names 100%, rows 100%, notes 100%.
- **wisconsin-chart-08, run 2**: words. Scores: numbers 100%/100%, names 100%, rows 100%, notes 100%.
- **wisconsin-chart-11, run 1**: numbers; words. Scores: numbers 100%/40%, names 100%, rows 100%, notes 100%.
- **wisconsin-chart-11, run 2**: numbers; words. Scores: numbers 100%/40%, names 100%, rows 100%, notes 100%.
- **nm-booklet-24, run 1**: names. Scores: numbers 100%/100%, names 98%, rows 100%, notes 100%. Names: “Antidepressants” → “antidepresants” (1 cells).
- **nm-booklet-24, run 2**: names. Scores: numbers 100%/100%, names 98%, rows 100%, notes 100%. Names: “Antidepressants” → “antidepresants” (1 cells).
- **nm-booklet-26, run 3**: names. Scores: numbers 100%/100%, names 96%, rows 100%, notes 100%. Names: “DROSPIRENONE-ETHINYL ESTRAD- LEVOMEFOLAT” → “drospirenoneethinyl estradiollevomefolat”; “DROSPIRENONE-ETHINYL ESTRAD- LEVOMEFOLAT” → “drospirenoneethinyl estradiollevomefolat” (2 cells).
- **advantage-nm-27, run 1**: names; rows. Scores: numbers 100%/100%, names 99%, rows 97%, notes 100%. Names: “Antiherpetic Agents - Herpes Drugs” → “antiviral agents herpes drugs” (1 cells).
- **advantage-nm-27, run 2**: names; rows. Scores: numbers 100%/100%, names 99%, rows 97%, notes 100%. Names: “Antiherpetic Agents - Herpes Drugs” → “antiberpetic agents herpes drugs” (1 cells).
- **oxford-ny-34, run 1**: names. Scores: numbers 100%/100%, names 92%, rows 100%, notes 100%. Names: “Antiherpetic Agents - Herpes Drugs” → “antherapeutic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherapeutic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherapeutic agents herpes drugs” … (7 cells).
- **oxford-ny-34, run 2**: names. Scores: numbers 100%/100%, names 92%, rows 100%, notes 100%. Names: “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs” … (7 cells).
- **oxford-ny-34, run 3**: names. Scores: numbers 100%/100%, names 92%, rows 100%, notes 100%. Names: “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs”; “Antiherpetic Agents - Herpes Drugs” → “antherpetic agents herpes drugs” … (7 cells).

## Reading the failures

| What | Pages | Real DeepSeek mistake? |
|---|---|---|
| Misread the same heading every run: "Antiherpetic" became "Antherpetic" (7 cells on `oxford-ny-34`, all 3 runs), "Antiviral" or "antiberpetic" (`advantage-nm-27`) | `oxford-ny-34`, `advantage-nm-27` | Yes: small print read wrongly |
| "Antidepresants" for "Antidepressants" | `nm-booklet-24` | Yes |
| Changed `ESTRAD-LEVOMEFOLATE` to `ESTRADIOL-LEVOMEFOLATE` | `nm-booklet-26` run 3 | Yes |
| Ran out of the 16,000-token output limit | 6 page-runs on 6 pages | A harness limit |
| Copied the bullet list above the table and the note below it on the Wisconsin pages (extra words and numbers) | `wisconsin-chart-08` (2 runs), `wisconsin-chart-11` (2 runs) | Yes, by the rule you set: text above the table is left out of the answer. The prompt said "notes directly below" but not "nothing above", so this is a good lesson for the loop to learn. |

The footnotes themselves did not cause a single failure: on every page where the answer key has footnotes, DeepSeek copied them as paragraphs.

## Decision on text above a table

Text above a table (introductions, bullet lists) is **not** part of the answer; only the table and the notes printed directly under it are. The baseline numbers above stand unchanged, and the two Wisconsin pages count as DeepSeek failures.

## What this means for the next phase

- Failures to learn from: names (8), ran out of output budget (6), words (4), numbers (2), rows (2).
- Pages that fail every run point at a prompt or task problem; pages that fail some runs point at variation or at limits such as the output cap.
- No lessons or harness changes have been tried yet. This is the baseline they have to beat, by more than the run-to-run spread.

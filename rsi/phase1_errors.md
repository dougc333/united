# Phase 1: DeepSeek errors

Source: the three `baseline-v1` runs on the 24 dev pages (72 page-runs), with the first prompt, which asked for tables only. Each saved output was rescored with the current scorer (exact names, wrapped number ranges fixed), leaving the footnotes out of the answer because that prompt did not ask for them.

**6 pages with at least one error, 20 distinct errors** (4 of them are one cause: running out of output budget).

## What these come to, by cause

| Cause | Where | Real model mistake? |
|---|---|---|
| Ran out of output budget (stopped at 16,000 tokens, no table) | advantage-nm-27 run 1, advantage-nm-29 run 1, co-large-31 run 2, oxford-ny-35 run 1 | A harness limit, not a reading error |
| Typo in a name: "Antidepresants" for "Antidepressants" | nm-booklet-24, all 3 runs | Yes |
| Typo in a name: "antiberpetic" for "Antiherpetic" | advantage-nm-27 run 3 | Yes |
| "Fixed" an abbreviated name: the page prints ESTRAD-LEVOMEFOLATE and DeepSeek wrote ESTRADIOL-LEVOMEFOLATE, in two rows | nm-booklet-26, all 3 runs | Yes (it changed what the page says) |
| Copied the footnotes under the table | nm-booklet-24 run 1, nm-booklet-26 run 3 | No: the first prompt asked for tables only. The current prompt asks for them |
| Scorer misread the wrapped range "10- 25MG" as two numbers | nm-booklet-25, all 3 runs | No: my scorer's bug, now fixed |

## Count by kind

| Kind | Distinct errors |
|---|---|
| name not copied exactly | 4 |
| ran out of output budget | 4 |
| words missing | 3 |
| words added | 3 |
| numbers added | 2 |
| copied text that is not in the table | 2 |
| row differs | 2 |

## Pages


### nm-booklet-24 — nm-2026-ifp-pdl-booklet-Spanish, page 29

Failed in 3 of 3 runs under the original scorer.

- **name not copied exactly** (run 1, run 2, run 3): key “Antidepressants” → DeepSeek “antidepresants”
- **numbers added** (run 1): “7”
- **copied text that is not in the table** (run 1): 119 extra words, which match the footnotes under the table (the tables-only prompt did not ask for them)
- **words missing** (run 1, run 2, run 3): “antidepressants”
- **words added** (run 2, run 3): “antidepresants”

### nm-booklet-26 — nm-2026-ifp-pdl-booklet-Spanish, page 105

Failed in 3 of 3 runs under the original scorer.

- **name not copied exactly** (run 1, run 2, run 3): key “DROSPIRENONE-ETHINYL ESTRAD- LEVOMEFOLATE TAB 3-0.02-0.451 M” → DeepSeek “drospirenoneethinyl estradiollevomefolate tab 3-0.02-0.451 m”
- **name not copied exactly** (run 1, run 2, run 3): key “DROSPIRENONE-ETHINYL ESTRAD- LEVOMEFOLATE TAB 3-0.03-0.451 M” → DeepSeek “drospirenoneethinyl estradiollevomefolate tab 3-0.03-0.451 m”
- **words added** (run 1, run 2): “estradiollevomefolate”
- **words missing** (run 1, run 2, run 3): “estradlevomefolate”
- **row differs** (run 1, run 1, run 2, run 2, run 3, run 3): key row “DROS/ETH EST TAB LE- VOMEFO | DROSPIRENONE-ETHINYL ESTRAD- LEVOMEFOLAT” is missing {'estradlevomefolate': 1}
- **numbers added** (run 3): “7”
- **copied text that is not in the table** (run 3): 120 extra words, which match the footnotes under the table (the tables-only prompt did not ask for them)

### advantage-nm-27 — pharmacy-pdl-advantage-lg-4t-may-2026-nm, page 37

Failed in 2 of 3 runs under the original scorer.

- **ran out of output budget** (run 1): stopped at 16,000 tokens (the limit) with no complete table; every row and name was lost
- **name not copied exactly** (run 3): key “Antiherpetic Agents - Herpes Drugs” → DeepSeek “antiberpetic agents herpes drugs”
- **words added** (run 3): “antiberpetic”
- **words missing** (run 3): “antiherpetic”
- **row differs** (run 3): key row “Antiherpetic Agents - Herpes Drugs” is missing {'antiherpetic': 1}

### advantage-nm-29 — pharmacy-pdl-advantage-lg-4t-may-2026-nm, page 134

Failed in 1 of 3 runs under the original scorer.

- **ran out of output budget** (run 1): stopped at 16,000 tokens (the limit) with no complete table; every row and name was lost

### co-large-31 — CO-Large-Grp-Access-3-and-4-Tier-PDL-Eff-Sept2026, page 119

Failed in 1 of 3 runs under the original scorer.

- **ran out of output budget** (run 2): stopped at 16,000 tokens (the limit) with no complete table; every row and name was lost

### oxford-ny-35 — pharmacy-pdl-oxford-ny-lg-access-3t-sept-2026, page 206

Failed in 1 of 3 runs under the original scorer.

- **ran out of output budget** (run 1): stopped at 16,000 tokens (the limit) with no complete table; every row and name was lost

## Failed under the original scorer, fine under the current one

- nm-booklet-25: failed 3 of 3 runs only because the scorer read the wrapped range “10- 25MG” as two numbers (now fixed)

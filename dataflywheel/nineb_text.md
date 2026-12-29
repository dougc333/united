# Training Qwen3.5-9B on your table pages: results, data preparation and approved tables

Run on 25 December 2026 on Colab, finished at 6:12 PM Pacific.

**Result:** training on 802 pages cut the pages with a wrong table by 66% on dev and by 73% on test. This was measured on pages that we damaged ourselves. The error rate on real hard pages is still unknown.

1. [Results](#1-results)
2. [Data preparation](#2-data-preparation)
3. [Training and measuring](#3-training-and-measuring)
4. [Limits](#4-limits)
5. [Approved tables](#5-approved-tables)

## 1. Results

A page counts as wrong when any table row differs from the known answer, or when the reply can't be read.

| Training pages | Dev, wrong of 373 | 95% range | Test, wrong of 372 | 95% range | Real hard pages that pass the code checks, of 100 |
|---|---|---|---|---|---|
| 0 (untrained) | 199 (53.4%) | 40% to 68% | 158 (42.5%) | 31% to 54% | 11 |
| 200 | 100 (26.8%) | 16% to 40% | not measured | | 13 |
| 400 | 94 (25.2%) | 15% to 38% | not measured | | 15 |
| 802 | 68 (18.2%) | 10% to 29% | 42 (11.3%) | 7% to 17% | 31 |

**Stop rule: passed.** The rule, fixed before any answer of the 9B was seen, asked for at least a third fewer wrong dev pages than the untrained 9B, beyond chance.

| Comparison | Pages fixed | Pages broken | Chance of this by luck |
|---|---|---|---|
| Dev, 802 pages against untrained | 132 | 1 | under 0.0001 |
| Test, 802 pages against untrained | 119 | 3 | under 0.0001 |
| Dev, 802 pages against 200 | 41 | 9 | under 0.0001 |
| Dev, 400 pages against 200 | 23 | 17 | 0.21, so it could be luck |

**Smaller groups of pages**

| Pages | Untrained 9B, wrong | Trained on 802, wrong |
|---|---|---|
| Dev, answer also confirmed by position (330) | 165 (50.0%) | 50 (15.2%) |
| Test, answer also confirmed by position (349) | 137 (39.3%) | 32 (9.2%) |
| Dev, English only (278) | 154 (55.4%) | 56 (20.1%) |
| Test, English only (266) | 105 (39.5%) | 34 (12.8%) |

**Against the 27B.** Qwen3.8-27B was not trained. It read the same pages alone, and with rules, spec files and code checks. This comparison was not planned before the run.

| Pages with a wrong table | 27B alone | 27B with rules, specs and checks | 9B trained on 802 pages |
|---|---|---|---|
| Dev, 373 pages | 92 (24.7%) | 70 (18.8%) | 68 (18.2%) |
| Test, 372 pages | 73 (19.6%) | 63 (16.9%) | 42 (11.3%) |
| Test, English only, 266 pages | 45 (16.9%) | 37 (13.9%) | 34 (12.8%) |
| Dev, confirmed by position, 330 pages | 60 (18.2%) | 36 (10.9%) | 50 (15.2%) |

On dev, the trained 9B and the 27B with rules are level. On test the 9B is ahead (chance 0.003), but on the English test pages alone the difference could be luck. On the confirmed dev pages the 27B with rules is ahead.

**The last column of the first table is not an error rate and not a comparison with Opus.** See [Limits](#4-limits).

## 2. Data preparation

No AI language model wrote or corrected any training, dev or test answer. Nothing from Claude was used for training.

### 2.1 Sources

- Public PDFs from uhc.com and the documents they link to, already on the Mac.
- **Batch 2:** 1,409 documents, read earlier by our code. Dev, test and 69 of the 802 training pages come from here.
- **The rest of the corpus:** 929 more documents with 50,162 pages on which Docling saw a table. The other 733 training pages come from here.

### 2.2 The known answer: two readers must agree

1. **Reader 1** is PyMuPDF 1.28.2 with our own code. It uses the words stored in the PDF and the lines drawn on the page.
2. **Reader 2** is Docling, run earlier on Colab with text recognition (OCR) off. It finds rows and columns with its own layout and table models. The exact version was not saved.
3. **Same text:** for every table on the page, at least 97% of the cells hold the same text in both readers, spaces and punctuation aside. The page must also pass all of our code checks.
4. **Same position (`position.py`), training pages only:** every text must also stand in the same row and column. A merged cell counts at every place it covers. Empty rows and columns don't count. Two cells match when at least 95% of their letters and digits are the same. A watermark such as SAMPLE counts as empty.

The answer that is kept is always reader 1's. Dev and test had been chosen before step 4 existed: 43 dev answers and 23 test answers are not confirmed by it. That is why section 1 also gives the confirmed pages alone.

### 2.3 Keeping dev and test apart

- **Document families.** Two documents are one family when their names are equal without numbers, dates, states and language codes. They are also one family when they share at least two pages, and at least a fifth of the shorter document, with the same words, numbers aside. Pages found in more than 30 documents, such as notices, don't join documents.
- **Whole families** go to one side. No family is both in training and in dev or test, and none is in both dev and test.
- For the last two runs, 88 whole families moved out of training into dev or test. No page of those families was trained on.
- A family tied to any held-out document through the rest of the corpus was closed too.
- A training page with the same words as a held-out page was dropped. So was one with more than half of its table rows, numbers aside, on a dev, test or real hard page.
- **Dev:** 373 pages, 63 families, 100 documents. **Test:** 372 pages, 70 families, 91 documents. At most 40 pages a family. Test was read only as totals.
- **Real hard pages:** 100 dev pages from 28 families that our code could not read. They have no known answer.

### 2.4 From 50,162 pages to 802

**Pages with a table outside batch 2**

| Step | Pages left out | Pages left |
|---|---|---|
| Docling saw a table | | 50,162 |
| Same words as another page, numbers aside | 14,776 | |
| Not English | 3,496 | |
| Family tied to a held-out document | 1,227 | |
| Same words as a held-out page | 8 | |
| Under 25 words | 5 | 30,650 |
| Not read: mostly rows that other pages already have, or no table rows | 22,282 | 8,368 |
| Our code could not read the page safely | 3,313 | 5,055 |
| The two readers don't have the same text in every table, or our code found no table | 3,712 | 1,343 |
| Has a figure, or is over 60,000 characters | 23 | 1,320 |
| A text at another position | 94 | 1,226 |

**Together with batch 2**

| Step | Pages left out | Pages left |
|---|---|---|
| Batch 2, same filters: 217 pages with the same text, 168 at the same position | 49 | 168 |
| Both together | | 1,394 |
| More than half of the rows are on a dev, test or real hard page | 77 | 1,317 |
| More than half of the rows are on pages already chosen | 155 | 1,162 |
| More than 25 pages of one layout | 360 | **802** |

At most 300 pages a family were allowed; no page was left out for that. A layout is one family with the same number of columns and the same first row.

### 2.5 The training sets

The order is random with a fixed seed (20261225). The set of 200 is the first part of the set of 400, and that is the first part of the 802. So only the number of pages changes, not the way they were chosen.

| | 200 pages | 400 pages | 802 pages |
|---|---|---|---|
| Drug lists | 175 | 340 | 627 |
| Other | 8 | 21 | 61 |
| Handbooks | 5 | 12 | 52 |
| Evidence of coverage | 8 | 15 | 30 |
| Provider directories | 4 | 9 | 22 |
| Certificates or policies | 0 | 3 | 10 |
| Document families | 55 | 81 | 105 |
| Table layouts | 62 | 104 | 163 |

### 2.6 How the pages were damaged

The model gets three things: a picture of the page (1,700 pixels on the long side), the words stored in the PDF, and a first draft of the page. The picture and the known answer stay untouched. Only the words and the draft are damaged (`damage.py`), and the same page is always damaged the same way.

| Kind of damage | What is done | Training, 802 | Dev, 373 | Test, 372 |
|---|---|---|---|---|
| Table | Mistakes in the draft's tables: two columns merged, a column split, a column shifted by a row, two rows merged, two cells swapped, or a table turned into plain text | 456 | 214 | 211 |
| Garbled | 30%, 60% or all of the words get wrong signs, as with a font that has no letter table | 126 | 45 | 53 |
| Table and words | Both kinds | 99 | 54 | 43 |
| Words | One to three groups of three to eight words are missing, and one word is doubled | 63 | 29 | 35 |
| Scan | No stored words and no draft, only the picture | 58 | 31 | 30 |

Training pages get one to five tries at a table mistake, dev and test pages three to five. A try that doesn't fit the table changes nothing. The mix of kinds follows the real hard pages of batch 2. Without any model, the damaged draft alone is wrong on 782 of the 802 training pages.

### 2.7 Checked by a person

Before the training, dc looked at 36 pages beside their PDF pages and marked all of them correct: 20 from the first training set, then 16 from drug lists, provider directories and handbooks. They are in section 5.

## 3. Training and measuring

| Setting | Value |
|---|---|
| Model | Qwen/Qwen3.5-9B |
| Method | LoRA on the text part, rank 16, alpha 32, no dropout. The picture part is unchanged |
| Learning rate | 1e-4, with 10 warm-up steps, then falling along a cosine to 5% |
| Optimizer | AdamW, no weight decay, gradients clipped at 1.0 |
| Passes and step size | 3 passes, 8 pages a step |
| Steps | 75, 150 and 300 for the three sets |
| Longest page | 12,000 tokens; no page was left out |
| Number format | bfloat16, with the trained part in 32 bits |
| What is learned | Only the answer, not the question |
| Start | Each set starts again from the untrained model |
| Time | About 10 seconds a step |
| Software | torch 2.14.0, transformers 5.27.1, peft 0.22.0 |

**Measuring:** vLLM 0.36.0, temperature 0, repeatable answers switched on, at most 6,000 tokens an answer, one try. The server forces correctly formed JSON and forbids empty lists. Spaces, line breaks, dashes, quotes and merge marks don't count as differences. Letters, digits, $, %, points and commas do.

**95% ranges** come from drawing whole document families again and again, because pages of one family are alike. **Chance** is a one-sided sign test on the pages fixed and broken.

**Fixed before the run:** the page sets, the settings, the single use of test and the stop rule (`curve/plan.md`). Nothing was tuned on dev. The whole project had used 5.5 of the 12 agreed Colab hours when this run ended.

**To repeat it**, in this order, from `/Users/dc/united/dataflywheel`:

1. `families.py`, `pick_exp1.py`, `pick_exp2.py`: families, dev and test
2. `corpus_list.py`, `corpus_keys.py`, `corpus_families.py`, `corpus_rows.py`: the pages that may be read
3. `corpus_read.py`, `next_pages.py`, then `corpus_read.py` again: reader 1 and the comparison with Docling
4. `make_sets.py`: the three training sets, saved in `curve/sets.json`
5. `pack3.py`: damage and packing
6. `colab3/start3.py` on Colab, with training switched on

The answers, scores and trained parts are in `curve/results/`.

## 4. Limits

- **Damaged pages, not real errors.** Dev and test were damaged by the same program as the training pages. The curve shows how well the 9B learns to repair this damage, not how often it is wrong on real hard pages.
- **Real hard pages have no known answer.** The 31 of 100 only means that the code checks found no fault. The untrained 27B passes 32, or 37 with rules and checks.
- **The code checks don't show the distance to Opus.** Opus itself passes them on only 42 of 108 other real hard pages (39%), because they also mark many good pages. So 31, 32 or 37 of 100 doesn't mean that a model is close to Opus.
- **No comparison with Opus** on these pages.
- **78% of the training pages are drug lists.** Dev and test are mostly policy, benefit and handbook tables.
- **Only easy pages can have a known answer,** because both readers must agree. Hard layouts are missing from training, dev and test.
- **English only in training.** 95 of the 373 dev pages and 106 of the 372 test pages are Spanish.
- **One training run for each size.** A second run with another random start could give somewhat different numbers.
- **Wide ranges.** Dev has 63 families and test 70, so a few large families weigh a lot.
- **36 checked pages are a sample.** They don't prove that all 802 answers are right.

## 5. Approved tables

dc marked these 36 pages correct on 25 December 2026. Pages 1 to 20 are the first sample. Pages 21 to 36 are the second one, from new kinds of documents. The answers come from PyMuPDF with our own code, and Docling agreed.

Not every approved page was used to train the 9B. The first 20 were drawn before the dev and test families were enlarged, and before the English and position filters existed.

*(joined with left)* and *(joined with above)* mark a merged cell: it belongs to the cell on its left or above it. An empty cell is empty in the answer. The first row is shown as the header only because Markdown needs one. Headings and text around the tables are left out.

@INDEX@


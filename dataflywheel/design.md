# Data flywheel: can a small open model beat Opus on these pages?

25 December 2026.

> **Changed the same day, after your messages.** The flywheel starts on the connected Colab with **Qwen3.8-27B-FP8**, which is already loaded there. Round 1 changes only the harness. Training comes after, with the 27B if a timing test shows it fits the card and the hours, otherwise with the 9B described below. Section 7a has what runs now. Where it differs from the rest of this file, 7a counts.

## 1. Short answer

- **The flywheel can work. Beating Opus on accuracy over all hard pages is unlikely.** Qwen3.5-9B may match Opus on a few table layouts that repeat, and it should be far cheaper per page.
- **Warning sign:** a larger open model, Qwen3.8-27B, already ran on Colab with up to 8 correction rounds. 32 of the 199 test pages you kept had serious errors (16%). On those 32 pages, Opus had a serious error on 1 at its first try, judged by Sonnet and code, not by a person. Those pages were picked because the 27B failed on them, so this is not a fair score between the two.
- **Little money is at stake in this batch.** Reading all its hard pages with Opus is estimated at $258 to $410 (`plan_united/cost.md`, assumed token counts). The flywheel pays off only if the model is reused, for example on next year's documents.
- **So start small:** one experiment, at most 12 Colab hours, with a clear stop rule (section 7).

## 2. The model

[Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) exists, reads pictures and text, and is open to download. Its licence is Apache 2.0, which allows training it and using the result commercially.

Training uses LoRA: a small set of extra weights is trained and the original stays as it is. [Unsloth's guide](https://unsloth.ai/docs/de/modelle/qwen3.5/fine-tune) lists about 22 GB for the 9B at full 16-bit precision, so the 96 GB card has ample room. The trained part is merged into the model before it is run, because I found no confirmation that vLLM (the program that runs it) applies LoRA to the picture part of this model.

## 3. What changes in a round

You asked what in the harness changes. Two things can change, and they are measured apart:

| | What | Example |
|---|---|---|
| **Harness** | spec: one JSON file per layout, read by code | "enrollment guide, costs table: 3 columns, these headings, amounts in column 2 and 3" |
| | code check | every number must stand in the PDF's own text |
| | code repair | split two columns that a drawn line separates |
| | prompt and examples | one solved page of the same layout |
| **Weights** | LoRA, trained again from the original model on all training pages so far | |

A confirmed error goes to the cheapest fix that works: spec or check first, then prompt, then training. A page that a spec solves needs no model at all, and that beats both Qwen and Opus on cost.

**One round**

```
run on dev -> collect errors -> fix harness (dev and train pages only) -> add training pages of the failing kinds -> train
    -> run the four versions on dev -> keep only what lowers serious errors -> freeze -> run once on test
```

**Four versions of the small model, on the same pages every round**

| | Original weights | Trained weights |
|---|---|---|
| **First harness** | S0: start | S2: effect of training alone |
| **New harness** | S1: effect of the harness alone | S3: both |

If S3 improves and S1 improves just as much, the training did nothing.

The harness around the small model uses code checks only, with no Claude judge inside. Otherwise part of the gain would be Claude's.

## 4. Train, dev and test

`families.py` splits by document family. Two documents are one family when their names match without numbers, state and language, or when they share enough pages. 1,409 documents make 543 families. Pages left out by agreement are not used.

| Side | Families | Documents | Hard pages, copies counted once | Of the 112 pages Opus reads | Used for |
|---|---|---|---|---|---|
| train | 388 | 1,020 | 985 | 0 | training, examples, specs |
| dev | 59 | 121 | 478 | 19 | choosing what to keep, as often as needed |
| **test** | 96 | 154 | 1,108 | 44 | the real score: **layouts never seen** |
| known | 3 | 114 | 302 | 48 | second score: **new documents in layouts it trained on** |

- **Why "known" exists:** one family, the yearly enrollment guides, has 341 documents and 18,148 pages. In a normal test it would decide the score alone. The small model has its best chance here, so it gets its own score, never mixed with the test.
- **Copies:** 8,993 pages were dropped because the same words stand in a stricter side (8,784 of them from train). One of the 112 pages went this way.
- **Pages already used:** families with any of the 209 Colab test pages can't be in test, because prompts and checks were tuned on them. In the three largest families, only those documents are kept out of "known".
- **Test is frozen.** It is run once at the end of a round, at most three times in all. Nobody reads its errors until the last round is over. Better on dev alone does not count.

## 5. Correct answers

### For training: made by code
All 39,316 finished pages of batch 2 were read by code, but they are not all right: about 30 of 36 random tables were right by eye, before some later fixes. So only the safest are used: pages where **the drawn lines and Docling, two unrelated readers, gave the same table**. That leaves 1,043 different train pages in 91 families. How many of these are right has not been checked by eye; the experiment starts with that.

**The catch:** these are pages that code can already read. Training on them as they are would teach nothing about hard pages. So the *input* is damaged the way real hard pages are, while the picture and the right answer stay the same:

| Damage | Real hard pages of this kind in the split (3,383) |
|---|---|
| draft table with cells merged, shifted or split | 1,924 with a table problem, 290 of them also with word problems |
| garbled letters in the PDF's stored text | 928, most of them only symbols: see 7a |
| words missing or added | 168 |
| no stored text at all, only the picture | 140 |

The other 223 have mixed causes. The model has to learn to trust the picture over a bad draft. Damaged pages are still not real hard pages, which is why the experiment also looks at real ones.

### For the test: checked by you
- Every place where any two versions differ is shown next to the PDF, without saying which is which. You pick what is printed, or type it.
- 20 random pages where all agree are checked in full, for errors they share.
- No Claude or Qwen judge decides. A judge may only point at places to look.
- The answers are made once and reused in later rounds. For 200 pages I guess 3 to 7 hours of your time. That is the largest cost of the whole plan, so it comes only after the first experiment succeeds.

Your confirmed errors in `colab_ui/reviews` decide which kinds of damage and which checks come first. Order (13), heading levels (13) and words (10) lead there, ahead of table grid (8). They come from easier pages, so tables stay first for the hard ones.

### Claude's output is not training data
- The [Commercial Terms](https://www.anthropic.com/legal/commercial-terms) (D.4) forbid using the services to build a competing product, including training competing models. The [Consumer Terms](https://www.anthropic.com/legal/consumer-terms), which cover your Claude plan, say much the same.
- [Anthropic's help page](https://support.claude.com/en/articles/12326764-can-i-use-my) is less clear. It allows training models that don't compete and names information extraction tools. It also says training needs written permission, and lists "using Outputs as training targets for models" among prohibited uses.
- **My reading, not legal advice:** a narrow page reader may be allowed, but it isn't certain. This plan doesn't need it, so no Claude output is used for training. That also rules out the phase 1 pages, because Claude models repaired some of them through Nous.

## 6. Comparison with Opus

Same pages, same pictures, same stored text and draft for everyone.

| Version | From |
|---|---|
| Code draft, no model | `plan_united/out_batch2` |
| Opus, one try | the review thread, first try only |
| Opus in the harness | the harness thread, if it is built |
| S0 to S3 | this plan |

**Reported for each:** pages with a serious error, serious errors per page, cost per page, and the range of uncertainty.

**What would count as beating Opus**, fixed now:
1. **More accurate:** fewer test pages with a serious error than Opus on one try, by more than chance (one-sided sign test, 5% shared over at most three looks).
2. **Cheaper and as good:** at most 5 points more pages with errors, counting the uncertainty, and at most a tenth of the cost per page. This is the likelier win.

Each is reported separately for "test" and "known". Winning only on "known" means "better on layouts it has trained on", and is reported in those words.

### How many pages are needed
Chance of showing a real advantage, for a single look (simulated, assuming the two models partly fail on the same pages):

| Pages with a serious error, Opus / small model | 60 pages | 112 pages | 200 pages | 400 pages |
|---|---|---|---|---|
| 5% / 2% | 6% | 21% | 44% | 78% |
| 10% / 5% | 16% | 37% | 62% | 90% |
| 15% / 5% | 50% | 82% | 98% | 100% |
| 30% / 15% | 64% | 89% | 99% | 100% |

- Three looks and related pages lower these numbers.
- The 44 Opus pages in test are too few. 200 are needed, so Opus must read about 156 more: roughly $7 in half-price batches at an assumed 10,000 tokens in and 2,500 out per page, or your Claude plan. That needs your yes later.
- **If Opus makes serious errors on 5% of pages or fewer, claim 1 is practically out of reach** and only claim 2 is worth pursuing. The 112 pages will tell us, before any training.

### Where the small model has a chance
| Plausible | Not plausible |
|---|---|
| enrollment guide tables and other layouts with many copies | layouts seen once |
| cost per page | scans, dense tables without lines, forms |
| repeated kinds of draft errors | reading order on designed flyers and figures |

These are expectations, not measurements.

## 7. First experiment

**Question:** does training help at all on families the model has never seen? Only dev is used. Test and "known" stay closed.

| Step | What | Colab hours (guess) |
|---|---|---|
| 0 | You look at 20 of the training answers. If more than 1 is wrong, the page choice is fixed first | 0 |
| 1 | Original 9B on 88 dev pages with exact answers (damaged input) and 100 real hard dev pages | 1 |
| 2 | Train on 1,313 pages: 1,013 with tables, 300 text | 2 to 5 |
| 3 | The trained model on the same 188 pages, and the comparison | 1 |
| | Setup and one restart | 2 |
| | **Hard limit** | **12** |

The pages are drawn (`exp1.json`), and no family is on both sides. After 100 training steps the notebook prints the measured time and stops by itself if the total would pass 12 hours.

**Units:** Google publishes no rate for this card. [One user measured about 10 units an hour](https://aliteq.com/google-ai-ultra-colab-gpu-hours). At that rate, 12 hours is about 120 units, or about $12 at [$9.99 per 100 units](https://quantacloud.net/guides/google-colab-pricing-vs-renting-a-gpu). If your 2,000 are units, that is about 200 hours in all.

**Go on only if all three hold:**
1. On the 88 exact pages, those with a wrong table cell fall by at least a third, by more than chance.
2. After training, at most 40% of the 88 still have a wrong table cell.
3. On the 100 real hard pages, at least 10 more pass the code checks, and no more pages lose words.

**Otherwise stop.** No second try with other settings. The limits are my choice; change them before the run, not after.

**What it can't show:** 88 pages from 17 families is a small sample, so only a large gain will be visible. Passing the code checks is not the same as being right. It says nothing yet about Opus.

## 7a. What runs now

**Pages:** 88 dev and 158 test pages with known answers, spoiled as in section 5, and 100 real hard dev pages. Pages where the later spec check found errors in the code's tables are left out.

| Version | Harness |
|---|---|
| v0 | the page picture, one try |
| v1 | v0, then code checks each table against the PDF; what doesn't fit goes back, at most two times |
| v2 | v1 with the page enlarged in two halves |

- **Error rate:** pages where any table row differs from the known answer. The 95% range is drawn over whole document families.
- **Test:** the version with the fewest wrong dev pages runs on test once, with v0, and only if it beats v0 on dev.
- **The checks don't peek:** on pages whose stored words were spoiled, the checks are off, because the clean PDF would give the answer away.
- **Real hard pages:** there is no known answer, only "passes the code checks". v1 and v2 use those same checks, so their pass rate there is no proof of fewer errors.
- **Limits:** 6,000 tokens an answer, 5 minutes a call, a long answer is never asked again, 12 hours in all from 12:41 PM Pacific, idle time included.

**Then:** `colab/timing.py` measures 8 training steps with the 27B and the 9B and throws the result away. Real training starts only after you have checked the 20 answers.

**Changes to section 7:** the real hard pages now all have usable stored text, because the code checks can't judge the others. Only the text part of the model is trained, not the part that sees pictures. Rule 3 is kept.

**Found on the way:** most pages marked "garbled letters" are not garbled. On 747 of the 4,709 hard pages the words are intact and the only fault is symbols such as a wheelchair or a check box. A list of about 39 symbols in code would settle that fault without a model.

## 8. If it succeeds

| Step | Colab hours, at most | Needs your yes |
|---|---|---|
| 200 test answers, Opus on about 156 more pages | 0 | yes: about $7 and your checking time |
| Round 1: harness and training, then test | 16 | yes |
| Round 2 | 16 | yes |
| Round 3, only if round 2 helped | 16 | yes |
| **Total with the first experiment** | **60, about 600 units** | |

**Give up when any of these happens:**
- a round lowers pages with serious errors on dev by less than 2 points;
- test does not improve although dev does, which means it is learning the dev pages;
- after round 2, the small model still has more than twice as many bad test pages as Opus on one try;
- 60 hours are used.

If the harness alone (S1) brings the gain, keep the harness, drop the training, and give the same specs and checks to Opus.

## 9. Files

| File | State |
|---|---|
| `design.md` | this file |
| `families.py`, `split.json` | done: the split and its counts. `pages.jsonl` has one line per page |
| `pick_exp1.py`, `exp1.json` | done: pages of the first experiment |
| `damage.py`, `pack.py`, `colab/` | done: spoiling, packing, the Colab code. `colab/cell_1.txt` and `cell_2.txt` are the cells to paste |
| `twenty.py`, `check20/` | done: the 20 training answers to check |
| `specs/`, `rounds/` | from round 1 |

`plan_united` and `colab_ui` are only read. The notebook reuses the start-up fix from `plan_united/colab/united_colab_2.ipynb`.

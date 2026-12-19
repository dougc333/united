# RSI conversation history, part 1

Messages from the first RSI question onward, copied from the session transcript. Tool calls, their output and screenshots are left out.

## User

hwo to make document_ingestion_workflow implement RSI do nto change code give me plan only

## Claude

This is a plan only; I changed no code. I'm taking RSI to mean recursive self-improvement: the pipeline gets better from its own runs, and eventually the part doing the improving gets better too.

## Where you are now

Each page is generated, reviewed and corrected, but nothing carries over to the next page or run. You already have material to learn from, in 1,581 page review histories:

- 1,542 ended as `match` and 39 as `mismatch`.
- 631 had a single review; 62 had seven.
- The most common errors are wrong text (564), chart data (523), layout (522) and missing text (363).

Those verdicts are a model's opinion, not proof of accuracy. A loop that optimises them will learn to please the reviewer.

## Phase 1: a scorer the loop can't change

This comes first. Use answers that don't depend on a model:

| Source | How it scores |
|---|---|
| Pages with native PDF text (most of KFF) | Give the vision route only the image, then compare its output with the embedded text |
| Bill of lading | Generate synthetic forms, so every field value is known |
| EY figure specs | Compare chart values and labels with the authored specs |
| Charts and tables without these | Label a small set by hand |

Split by document or template into dev, held-out test and a shift set of unfamiliar layouts. Measure accuracy, corrections per page, cost and time.

**Done when:** repeated baseline runs show how large the noise is.

## Phase 2: remember lessons

After a run, turn repeated errors into short rules per layout type, such as "keep footnote markers in table cells". Keep a rule only if it beats the noise on dev. Version the rules and allow them to be removed.

## Phase 3: tune the harness

An optimiser reads failed traces and proposes one change at a time: a prompt, model, DPI, rasterizer, iteration limit or routing rule. Each runs on dev and is logged, including losers. Your `.claude/skills/agent-evals` skill already has split and ledger scripts for this.

## Phase 4: turn fixes into code

Where a model keeps doing the same correction, have it propose deterministic code instead, such as a table repair or a crop fix. Uncertain pages still go to the model.

## Phase 5: the recursive step

Let the optimiser change its own instructions: how it picks failures and proposes fixes. Judge an optimiser version by how much held-out improvement it gets from the same budget. Phases 1–4 are self-improvement; only this one is recursive.

## Guardrails

- The optimiser can't edit the scorer, test set, budget or approval step.
- Changes arrive as pull requests that you approve.
- Use the test set rarely; once it guides choices, replace it.
- Treat PDF text as untrusted, so a document can't write itself into the rules.
- Set a spending cap per cycle, and estimate it from a small run first.

## Where to start

Do Phase 1 on the bill of lading and KFF's native-text pages. If the score can't tell a good change from noise, the later phases aren't worth building.

Do you want me to work out Phase 1 in detail: the test cases, metrics and estimated cost?

## User

Detail Phase 1

do noit write code only plan

## Claude

Understood: plan only. I haven't written or changed any project code; the commands so far only read and count your files. I'll finish the count that's running and then give you the plan.

**Phase 1 goal:** one command that scores the pipeline against answers no model wrote, plus a measure of how often the reviewer is wrong. This is a plan only.

One correction first: I said most KFF pages have native text. Only 109 of its 226 have more than 200 characters, so take the text cases from the wider corpus.

## Step 0: audit the reviewer (no model calls)

Score saved vision-route pages that have native text or specs, and count pages the reviewer passed as `match` that contain errors. That **false-match rate** tells you how far to trust today's loop.

## Test cases

| Set | Source | Dev | Test | Shift |
|---|---|---|---|---|
| Text pages | 3,426 text-rich pages without raster images | 60 | 30 | 20 |
| Bill of lading | `generate_synthetic_bol.py` (seeded, with answers) | 20 | 10 | 10 |
| Charts | EY specs: 27 figures on 21 pages | 14 | 7 | 0 |
| **Total** | | **94** | **47** | **30** |

- Give the pipeline the page image only. Force text pages down the vision route, or it reads the answer.
- Sample text pages across families, since `medical` has 2,176 of them. No document goes in two sets.
- The shift set uses another family and image-only or altered forms.
- EY is one document, so its test pages aren't truly independent. Treat chart scores as weak until you label a second report.
- Check 30 text pages by eye: hidden text and odd reading order make bad answers.

## Metrics

| Metric | Meaning |
|---|---|
| **Numbers exact** (primary) | Share of amounts, codes and dates reproduced exactly, with no invented ones |
| Text recall and precision | Words missing or added, after normalising spaces and ligatures |
| Field and row accuracy | Bill of lading values, each in the right row |
| Chart accuracy | Each value attached to the right label |
| False-match rate | Reviewer passes a page the scorer fails |
| Cost per page | Tokens, dollars, corrections and time |

Native text doesn't prove table structure. Hand-label about 15 tables for that.

## Baseline and noise

Run dev three times unchanged. The spread between runs is the smallest improvement you can trust. Run test and shift once.

## Cost (rough estimate)

This assumes Sonnet 5.5 for pages at about $0.20 each, from 2.3 reviews per page in your saved histories and assumed token counts. Bill of lading OCR uses Opus 5.5, at about $0.35 a form, and chart pages about $0.40.

| Run | Cost |
|---|---|
| Pilot, 10 pages | about $3 |
| Three dev runs | about $75 |
| Test and shift, once | about $20 |
| **Total** | **about $100, plausibly $60–200** |

Run the pilot first and replace these figures with recorded usage; `collect_model_usage` in `model_client.py` already collects it. Your eval skill caps a session at $5 by default, so approve a higher budget before the full runs.

## What would be built, in order

1. A case list with file hashes and fixed splits.
2. The scorer, with its own tests using deliberately broken HTML.
3. The reviewer audit.
4. A runner that records outputs and usage.
5. The pilot, then the baseline report.

## Done when

- The scorer catches every planted error and passes correct pages.
- The false-match rate is known.
- The three dev runs give a noise band.
- The test set is frozen, and nothing in the improvement loop can edit it or the scorer.

## User

create a separate ui and set of python files in /Users/dc/united/rsi. Do not make pytnon calls outside this directory. minimize the files and copy files and code from document_ingestion_workflow to make table pdf and figure pdfs using RSI plan and use the same layout as document ingestion pipeline with the source documnent coming from the 60 groups. process one group at a time. The earlier groups 1-30 should have mostly table format pdfs. pick a sample of table documents where we can demostrate teh feasiublity of RSI.  create a plan and ui to manage the scoring, .create a ui where we can remember the lessons and autotune the harness. create 2 tabs one for table tuning pdfs and a sedond tab for figure tuning and include ey.pdf and kff.pdf as source documents. expand this set to include other pdfs with figures also before adding more documents. Use deepseek LLM for cost savings and track token usage for tables and figures. Get teh table RSI look working first. Stop and measure at each phase and measure the success/failure of each stage. Once approved continue to the next stage\

## Claude

The cases are built and the scorer catches most planted errors; now checking why it misses some swapped values and why 7 pages disagree with their own answers.

All 23 answer boxes now cover their whole tables, and the scorer catches all 500 planted errors. Next, the server and the UI.

The UI is up, but the page viewer comes up empty on first load; fixing that now.

**Phase 1 (table scorer and test cases) is built in `united/rsi` and passes its checks, and I've stopped there.** No model has been called, so token use is zero. The app is running at <http://127.0.0.1:8620>, in [terminal tab "RSI server 8620"](#terminal/c2).

## Phase 1 results

| Measure | Result |
|---|---|
| Test pages, all from group 11 | 23: 12 dev, 8 test, 3 shift |
| Planted errors caught | 485 of 485 (I said 500 earlier; 485 is correct) |
| Answers that pass their own scorer | 23 of 23 |

The first version failed, which is why this stage was worth measuring:
- **Missing rows:** most benefit page answers left out the top and bottom of the table. I now read from the header band down.
- **Missed swaps:** 15 of 55 reordered rows went unnoticed until I added a row-order check.
- **Bad pages:** I dropped the CHIP application, which is a form with fields rather than tables.

## What you get
- **Table tuning tab:** source page beside its answer key, buttons to mark each answer right or wrong, saved lessons, harness settings and phase gates. Autotune is switched off until phase 4.
- **Figure tuning tab:** EY, KFF and six other figure reports, with their own token count. Nothing is scored yet.
- **Plan:** `rsi/PLAN.md` covers all five phases.

## Limits
- I checked by eye that each answer covers its whole table, not every word. Please spot-check a few in the app. `research-paper-21` also includes footnotes, so you may want to mark it wrong.
- The test pages share a page design and wording with the dev pages, so they aren't fully unseen.
- The scorer checks rows and number order, not which column each word is in.

Nothing is committed. The copied PDFs are in `rsi/data/`, which git ignores.

## Next: phase 2
I'd use `deepseek/deepseek-v4.1-flash` through your Nous key, which accepts images at $0.11 in and $0.51 out per million tokens. It starts with a 3-page pilot, then runs the 12 dev pages three times. My rough estimate is under $0.50 in total, and the pilot will replace that with measured usage. The page images, all from public documents, would be sent to Nous.

Do you approve phase 1 and want me to run the 3-page DeepSeek pilot?

## User

Run the pilot

## Claude

The pilot results are in the app; checking that the model output panel actually renders.

**The pilot passed all 3 pages**, with every number, word and row right and in order. I also compared the first page's output with the source by eye, and it matches.

| Page | Result | Tokens in / out | Cost | Time |
|---|---|---|---|---|
| RIte Care, English | passed | 1,051 / 2,079 | $0.0012 | 11.3s |
| RIte Care, Spanish | passed | 1,051 / 721 | $0.0005 | 5.8s |
| BadgerCare co-payments | passed | 1,051 / 635 | $0.0004 | 4.0s |
| **Total** | **3 of 3** | **3,153 / 3,435** | **$0.0021** | |

The results are in the app at <http://127.0.0.1:8620>, with the model's output beside each source page. I recorded phase 1 as approved. Phase 2 isn't finished, because the full baseline hasn't run.

**This is a problem for showing RSI.** A loop can only show improvement where the first attempt fails, and so far nothing has. DeepSeek reads these simple two-column benefit tables correctly with a one-line prompt. Three pages don't show that all of them will pass.

My suggestion:
1. **Run the dev baseline:** 12 pages, three times. At pilot rates that's about $0.03, and it will show whether any pages fail or vary between runs.
2. **If they nearly all pass, add harder tables** before building lessons or autotuning: many columns, merged cells, tables split across pages. Group 11 has few of these, so we'd probably move to another group, such as evidence of coverage (group 05) or drug lists (group 18).

Lowering the image quality to force errors would give the loop something to fix, but it wouldn't prove anything useful.

Do you want me to run the dev baseline of 12 pages, three times?

## User

this answer is wrong. does the frame on the right shwo extracted text?

## Claude

No, it isn't showing the text, and it should. That's a bug in my UI. I put it down to my screenshot tool earlier, and I was wrong. Fixing it now.

**Yes, the right frame should show the text taken from the PDF, and now it does.** It was blank because of a setting on that frame in my UI, not because the answer was empty. Scripts are still blocked in it.

For that page (`rite-care-05`), the answer key has four rows: the header, abortion services, adult day services, and substance abuse treatment. I checked them against your screenshot and they match the table. Paragraph breaks and bold aren't kept, and the scorer ignores both.

**Your "Answer is wrong" click was saved**, so that page is currently left out of the baseline. Reload the app, look at the text, and click **Answer is right** if you agree. If something in it is wrong, tell me what.

Do you want me to run the dev baseline after you've re-marked that page?

## User

what is 485/485 planted errors?

## Claude

It's a test of the scorer, the part that grades the model. It says nothing about DeepSeek.

I took each page's correct answer, deliberately broke a copy of it, and checked that the scorer marked the copy down. Each broken copy is one "planted error". The scorer caught all 485.

| Kind of error | What was broken | Caught |
|---|---|---|
| Change digit | one digit altered, such as `$3.00` to `$6.00` | 95/95 |
| Drop number | a number deleted | 95/95 |
| Invent amount | a dollar amount added that isn't on the page | 115/115 |
| Swap between rows | two rows' entries exchanged | 55/55 |
| Swap within row | a row's values put under the wrong columns | 10/10 |
| Drop row | a whole row removed | 115/115 |

Each kind was tried up to five times per page across the 23 pages. Some pages can't take some errors, for example where there aren't two different numbers to swap, so the counts differ.

This matters because the self-improvement loop trusts the scorer to say whether a change helped. A scorer that misses errors would reward bad changes.

It doesn't show that the answer keys are correct, which is why the **Answer is right** and **Answer is wrong** buttons are there. It also only covers these six kinds of error. For example, a word moved to the wrong column in a row without numbers would still slip through.

## User

can we add more test cases?

## Claude

Yes, but adding more from group 11 won't make the test much harder. It has 45 unused pages where a table is detected:

- **37 pages** are the same two-column benefit layout that DeepSeek just read perfectly.
- **8 pages** are from the CHIP application, which I dropped because its automatic answers come out as fragments.

So there are two different things we could add:

| Option | What it gives you | Cost |
|---|---|---|
| More group 11 pages | A steadier score, little chance of new failures | No model calls to build; about $0.001 a page per run |
| Harder tables from another group | Many columns and dense numbers, where failures are more likely | The same, plus work to check the answer keys |

I recommend the second, starting with about 20 pages from **group 18, drug lists**. Those are likely to be long tables with drug names and codes, though I haven't checked them yet. I'd keep the current 23 pages as they are, so your pilot results still compare, and split the new pages into dev and test. Building them calls no model, and I'd show you the answer keys before any run.

If you meant more kinds of planted errors, I can add those too, such as a word moved to the wrong column or two rows merged.

Should I add about 20 harder table pages from group 18?

## User

this table is wrong

## Claude

You're right. The values themselves are correct, but the layout isn't: there are six columns where the page has two, the header is split into two rows, and the labels and amounts sit in the wrong columns. I'll look at why.

**Fixed.** The table now has the page's two columns, with each amount beside its label and both header lines in one row.

The cause was the table detector, which added columns wherever text happened to line up. It now uses only the lines drawn on the page. That changed the answers for all three pages from this paper. The other two now come out as tables with two and three columns.

The other 20 answers are unchanged. The scorer still catches all 485 planted errors, and the three pilot pages still pass.

**For your review:**
- `research-paper-21` is still marked wrong from your click. Reload and click **Answer is right** if it now looks correct.
- Its last row is the block of footnotes, because the page draws them inside the table. If you'd rather not require the model to copy footnotes, tell me and I'll leave that row out.
- You've approved 14 pages so far. `rite-care-01` to `04`, `06` and `07`, and `research-paper-22` and `23`, aren't marked yet.

## User

how does this error help RSI?

## Claude

**It doesn't help. Left in place, it would have misled the loop.** I checked: a perfectly correct output for that page, graded against the old answer, **failed**, matching only 78% of rows.

RSI learns from what the scorer marks as wrong. With that answer key:

1. DeepSeek reads the page correctly.
2. The scorer says it failed.
3. The loop writes a "lesson" to fix a mistake that didn't happen.
4. Any change that moved the output closer to the broken layout would score better and be kept.

So the loop would have got worse while its numbers improved.

**Catching it is what helps.** It shows two gaps:

- **My planted-error test can't find a wrong answer key.** It breaks copies of the key and checks that the scorer notices, so it assumes the key is right. All 485 passed while this key was broken. Only your review found it.
- **The scorer doesn't really check columns.** It compares the contents of each row and the order of numbers, not which column holds a word.

This gives the loop two rules. Only pages whose answer you've approved should count towards a score. And the loop may change the prompt and settings, but never the answer keys or the scorer, or it could "improve" by changing what counts as correct.

Real RSI material is a failure where the answer is right and DeepSeek is wrong. We haven't seen one yet: the pilot passed all 3 pages.

## User

we cant use LLM as a judge?

## Claude

Yes, we can. The risk is letting it be the only judge of a loop that's trying to get higher scores from it: the loop learns what the judge accepts, including its mistakes.

| Use | LLM judge? |
|---|---|
| Numbers and words, where the PDF has text | No. The text comparison is exact, free and repeatable |
| Columns, merged cells and headers | Yes, this fills a gap in my scorer |
| Checking answer keys before you review them | Yes. It might have flagged the six-column table |
| Figures, charts and scanned pages with no text answer | Yes, probably needed |

For it to be trustworthy:

- **Measure it first.** Give it the same broken copies as the scorer, plus good copies, and count the errors it misses and the good pages it rejects. Unlike my scorer, it can't be assumed to catch all of them.
- **Use a different model from the one being tuned.** DeepSeek judging DeepSeek is likely to miss the same things in both.
- **Freeze it.** The loop can't change the judge's model or prompt.
- **Let you settle disputes.** Where the judge and the text scorer disagree, the page goes to you.

Your earlier pipeline already works this way: a model reviewer passed 1,542 of 1,581 pages. We don't yet know how many of those passes were wrong.

This adds cost, though with a cheap model it should be well under a dollar to test on these pages. Choosing a different model means going beyond DeepSeek, which you asked me to use to save money.

Do you want me to test an LLM judge against the planted errors, and if so, may it be a cheap model other than DeepSeek?

## User

use google neon as a judge

## Claude

**Gemini 4 Neon did well on this test.** It caught all 30 planted errors and passed all 6 correct copies.

| | Gemini 4 Neon | My text scorer |
|---|---|---|
| Planted errors caught | 30 of 30 | 24 of 30 |
| Words moved to the wrong column | 6 of 6 | 0 of 6 |
| Correct copies wrongly rejected | 0 of 6 | 0 of 6 |
| Cost | $0.62 for 36 calls | free |

The six errors my scorer missed were all the column swaps, so the judge fills that gap.

**Limits:**
- This is only 6 pages, from two benefit layouts.
- Planted errors are fairly obvious. It hasn't been tested on subtle ones, such as a single wrong letter.
- The correct copies were the answer keys themselves, not DeepSeek's differently formatted output.

At about $0.017 a page, the judge costs far more than DeepSeek, which was about $0.0007. I'd use it only as a second check, on pages the free scorer passes, and keep your decision as the tie-breaker when the two disagree. I've added this to `rsi/PLAN.md`; the judge's results aren't shown in the app yet.

So far Gemini has used $0.62 of the $1 cap, and DeepSeek $0.002.

Do you want me to run the 12-page dev baseline three times with DeepSeek, with Gemini checking the first run's outputs (about $0.25 in total)?

## User

should we run the baseline or add more test data option 2

## Claude

**Add the harder test data first (option 2), then run the baseline.**

- **The baseline depends on the test set.** It measures the pass rate and run-to-run variation for particular pages. If we add pages afterwards, we have to run it again.
- **The current pages are probably too easy.** DeepSeek passed all 3 pilot pages, and most of the 23 share one two-column layout. If nearly everything passes, there's nothing for lessons or autotuning to improve.
- **Cost isn't the deciding factor.** Both are cheap. Building the new pages calls no model.

The case for running the baseline now is that 3 pages don't prove the other 9 dev pages pass. It would cost about $0.03 with DeepSeek alone, so it's a fair check if you want to see that first.

Option 2 does need your time, because every new answer key needs checking by eye. Detecting columns correctly may also take fixes, as the research paper did.

For the new set, I'd take about 20 pages from group 18, the drug lists:

- **Choose pages that are hard for different reasons:** many columns, long code and dose strings, merged category rows and tables that continue across pages.
- **Keep whole documents in one split,** so dev and test don't share near-copies.
- **Keep the current 23 pages** as an easy control, to show that a change doesn't break what already works.

I haven't looked at group 18's pages yet. If they turn out to be as easy as these, I'll tell you and suggest another group.

Should I build about 20 harder pages from group 18 for you to review?

## User

how many options are there after this? I thought using LLM as a judge reduces teh amount I have to review

## Claude

**You're right: the judge can cut your review a lot.** I should have said so when I mentioned your time.

Gemini compares each new answer key with the page image. Where it says they match, the page is accepted. You review only the pages it flags, plus a few random accepted ones as a check on the judge. For 20 pages, that might be around 5 to review instead of all 20, though I can't know until it runs.

Two limits:

- **It hasn't been tested on real answer-key errors,** only on planted ones. Before relying on it, I'd give it the broken six-column table you found and see whether it flags it. That's one call.
- **It costs more on dense pages.** You have $0.38 left under the $1 cap, and 20 drug list pages could need more than that.

**As for what comes after, there are no more data options, just the remaining phases:**

| Phase | What happens | Status |
|---|---|---|
| 1 | Scorer and test pages | done |
| 2 | Baseline | pilot only; the harder pages (option 2) go here |
| 3 | Lessons from failures | not started |
| 4 | Autotune the prompt and settings | not started |
| 5 | Figures: EY, KFF and the other reports | not started |

Option 1, more group 11 pages, is one I'd skip. Extra kinds of planted errors can be added at any point.

Should I test the judge on the six-column table, then build the group 18 pages and have it check them, with the judge cap raised to $2?

## User

is teh gemini neon flag in teh UI put a next and prev button on those pages so I can review those quickly

## Claude

No, Gemini's flags aren't in the app yet; it has only been run on broken test copies. I'll add the flags with Previous and Next buttons, then have Gemini check the pages you haven't marked, plus the six-column table. That's about 7 calls, roughly $0.15, within the $1 cap.

**Previous and Next are in the app now.** They step through all 23 pages, across documents, and I tried them in the browser. Reload your tab to see them.

A new dropdown beside them filters to **All pages**, **Flagged by Gemini** or **Not marked by you**, and each checked page shows Gemini's verdict and reasons.

**There are no flags to review yet.** You've already approved all 23 pages, so Gemini had nothing unmarked to check. It will have pages once we add new ones.

**Gemini did catch the six-column table.** Given the old broken answer, it reported that the headers sat in the wrong columns and that there were six columns instead of two. That's one real error it has caught, after the 30 planted ones, and a good sign for using it to check new pages. It cost $0.05.

Gemini has now used $0.66 of the $1 cap. The token total at the top of the app includes both models.

Should I build about 20 harder pages from group 18 and have Gemini check their answers, with its cap raised to $2, so you only review the ones it flags and a few others?

## User

Yes, build them

## Claude

A real gap showed up: on dense pages the scorer caught only 14 of 85 column swaps, because it let up to 5% of rows be wrong. I'm tightening that to every row, then retesting.

The drug list answers are not good enough to use. Lines are missing between some columns, so cells merge or get scrambled. I'm looking at how these pages are drawn so I can build the grid properly.

Nearly all of them now come out clean, with three or seven columns as printed. One document still has false word breaks ("V ALACYCLOVIR"), and wrapped words need joining. Fixing both.

All 20 new pages now have complete grids with the right headers. Next, Gemini checks them, with the cap raised to $2 as we agreed.

The 20 new pages are built and already in the app; reload to see them. Gemini is checking them now, and I'll report its flags when it finishes. The first 23 pages and their approvals are unchanged, so please hold off reviewing the new ones until the flags are in.

## User

write this conversation history to rsi_hist1.md


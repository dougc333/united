# RSI conversation history, part 2

Messages from the session fixing the `/Users/dc/united/rsi` loop, auditing corpus sampling and Groups 1–30, running `exp-239bb7` and autonomous proposal `exp-4c8ac9`, and rewriting `pipeline.py`. Tool calls, internal reasoning, and system messages are left out.

## User

fix /Users/dc/united/rsi going in loops w no improvement

## Antigravity

I diagnosed and fixed the root causes keeping `/Users/dc/united/rsi` looping without improvement. No paid API calls were made (\$0.00 spent), and the frozen scorer, cases, judge, and budgets were left intact.

### Root Causes Found

1. **Hidden reasoning loops causing random `length` cutoffs (3–14/72 runs)**
   - Finished HTML tables are only ~595 median / ~1,944 max tokens, while DeepSeek burned 4,500–12,000+ hidden reasoning tokens and hit `finish_reason == "length"` with **0 HTML chars** (even at `max_tokens=24000`).
   - `max_corrections` existed in `DEFAULT_HARNESS` and the UI, but was never implemented in [pipeline.py](file:///Users/dc/united/rsi/pipeline.py).
   - Random cutoffs triggered false `regressions` and blew up paired-difference variance, causing `compare()` to reject experiments.

2. **`text_layer: "words"` (`exp-70c9e1`) actually passed 22/22 (100%) of finished drug-list runs, but was sabotaged by two bugs**
   - In [core.py](file:///Users/dc/united/rsi/core.py#L136-L202), `phrases()` dropped/reordered zero-width `fi`/`fl` ligature continuations (`Benefit` → `Beneft`/`Benefti s`, `five` → `fve`, `confirms` → `confri ms`), dropped real spaces in overhanging italic fonts (`research-paper-21`), and included vertical margin text. That caused **27/27 (100%)** of the non-cutoff failures in `exp-70c9e1`.
   - `TEXT_NOTE` falsely claimed `"one line per row"` and told DeepSeek to copy the broken text verbatim, doubling hidden reasoning tokens (median 3,800 → 7,363) and quadrupling cutoffs (3 → 14).

3. **Blind proposer + local-minimum trap + missing loop guards**
   - `failure_summary()` hid HTML vs. reasoning tokens, hid that cutoffs wrote 0 HTML, and omitted concrete mismatch examples (`Antiherpetic → Antiberpetic`, `Antidepressants → Antidepresants`), so the proposer kept guessing dead-end knobs (`max_tokens=24000`, `dpi=240`, prompt rewrites, `reasoning_effort=high`).
   - `dpi` values `240` and `300` were still in `KNOBS` despite Nous shrinking images above 180 DPI to the same 991 image tokens.
   - `propose()` did not enforce duplicate rejection in code, did not cap infinite prompt rewrites, and could not pair interacting knobs (e.g., `text_layer: "words"` + `reasoning_effort: "low"`), trapping single-knob search in a local minimum.

### Changes Made

- **[core.py](file:///Users/dc/united/rsi/core.py#L136-L202)**: Fixed `phrases()` to attach zero-width ligature continuations directly to the preceding glyph, preserve real advancing spaces across overhanging italic glyphs (while still dropping zero-advance fake spaces like `" V ALACYCLOVIR"`), keep `end = max(end, x1)`, and skip vertical/rotated lines.
- **[server.py](file:///Users/dc/united/rsi/server.py#L34-L62)** & **[server.py](file:///Users/dc/united/rsi/server.py#L264-L270)**: Removed no-op `240`/`300` DPI from `KNOBS`, exposed `"max_corrections": [0, 1, 2]`, and added `exp_changes()` / `valid_changes()` so both single-knob and coupled 2-knob changes work cleanly.
- **[pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L82-L88)**: Fixed `TEXT_NOTE` (accurate wrapped-line wording, brief reasoning).
- **[pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L248-L296)**: Implemented `max_corrections` structural retry in `run()` on `finish == "length"` or missing/unclosed `<table>` (zero label leakage; steps down to `reasoning_effort: "low"` on retry and sums all attempts' tokens/cost honestly).
- **[pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L344-L353)**: Guarded `compare()` against empty paired pages.
- **[pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L398-L626)**: Upgraded `failure_summary()` (HTML vs. hidden reasoning tokens, 0-HTML cutoff diagnosis, concrete `difflib`-matched failure examples), enriched `_format_tried()`, enforced per-harness duplicate refusal, added a prompt-rewrite cap (`MAX_PROMPT_TRIES = 2`), added plateau detection before spending proposer calls, enabled coupled 2-knob proposals (`changes`), and updated `hybrid()` to queue `text_layer="words"` + `reasoning_effort="low"`.
- **[data/experiments.json](file:///Users/dc/united/rsi/data/experiments.json#L146-L150)**: Marked `70c9e1` as `"superseded": true` with a reason note (preserving its original `"rejected"` record and scores) so the fixed `text_layer: "words"` is eligible to retest.
- **[ui/src/App.tsx](file:///Users/dc/united/rsi/ui/src/App.tsx#L331-L343)**: Updated the Autotune list to render coupled `changes` and `superseded` badges, and rebuilt `ui/dist`.

### Verification (all offline, \$0.00)

- `core.py selftest`: **43/43** consistent cases, **1,320/1,320** planted errors caught.
- `phrases()` & `grid_table()` across all 43 PDFs: **0/20** `grid_table()` diffs vs. frozen `cases.json`, and **0** corrupted ligatures or dropped spaces across all 43 cases (`rite-care`, `wisconsin-chart`, `rhody`, `research-paper-21`, group 18).
- Mocked unit tests verified `server.state()`, `max_corrections` cutoff retry + token summing, `propose()` duplicate/no-op DPI refusal and coupled-pair acceptance, and `ui` production build (`tsc && vite build`).

### Next Step (requires your approval for paid calls)

Either let the upgraded proposer choose the next experiment or directly queue the fixed text layer + low reasoning pair:
- `.venv/bin/python pipeline.py propose` (~\$0.001, text-only proposal)
- `.venv/bin/python pipeline.py hybrid` (free; queues `text_layer="words"` + `reasoning_effort="low"`, then inspect with `pipeline.py experiment <ID> --estimate` before running)

## User

did we sample correctl;y do we have the right data across the corpus?

## Antigravity

**Short answer: no — not across the corpus.** The current 43-page set works as a small proof-of-concept for two single-column layouts, but it does **not** represent the 60-group, 4,438-PDF corpus in `/Users/dc/united`, and its makeup is also part of why the RSI loop has so little headroom to climb.

### What the Corpus Has vs. What [cases.json](file:///Users/dc/united/rsi/data/cases.json) Sampled

| Corpus stratum | PDFs in `/Users/dc/united` | Share | Sampled in `rsi` |
|---|---:|---:|---:|
| `two-column-text` (incl. 171 drug lists, 173 provider dirs, 42 EOCs, 18 SOBs) | 1,541 | 34.7% | **0** |
| `single-column-text` (14 groups, incl. 329 EOCs, 305 forms) | 1,359 | 30.6% | **16 docs** (only groups 11 & 18) |
| `table-heavy` (**11 groups**: forms 195, other-UHC 165, newsletter 82, flyer 48, studies 46, drug-list 44, guides 41, SOB 33, etc.) | 682 | 15.4% | **0** |
| `graphic-heavy` (10 groups) | 461 | 10.4% | **0** (and [figures.json](file:///Users/dc/united/rsi/data/figures.json) only has 8 external benefit reports, none from UHC groups) |
| `other` (pre-sale, long-tail) | 190 | 4.3% | **0** |
| `scanned-image-only` (5 groups) | 117 | 2.6% | **0** |
| `fillable-form` (3 groups) | 88 | 2.0% | **0** |
| **Total** | **4,438** | **100%** | **16 docs / 43 pages (0.36%)** |

### Five Specific Sampling Problems

1. **Zero coverage of the actual table-heavy and two-column groups.**
   All 43 pages come from just 2 of 60 groups (`group-11` and `group-18`, both `single-column-text`). None of the **11 `table-heavy` groups (682 PDFs)**, none of the **two-column drug lists/EOCs/SOBs (1,541 PDFs)**, and none of the **329 single-column EOCs (`group-05`)** are represented.

2. **Zero `scanned-image-only` PDFs (117 PDFs) — a blind spot for `text_layer`.**
   Every sampled page has a native PDF text layer. A hybrid `text_layer: "words"` harness can look ~100% accurate on this benchmark while doing **nothing** on scanned tables (groups 49, 55–58), where vision-only OCR is the only option.

3. **Ceiling effect on `dev` starves the RSI loop of signal.**
   Half of `dev` (12 of 24 pages: `rite-care` and `wisconsin-chart`) are simple 2-column tables that already pass 100% out of the box. Against the current reference (`lesson-5ad7ad17`), only **2 of 24 dev pages** fail non-cutoff (`nm-booklet-24`, `advantage-nm-27`). With only 2 genuinely failing pages, any single random cutoff or flake (`oxford-ny-34`) overwhelms the 95% confidence interval.

4. **Survivorship bias + template leakage between `dev` and `test`.**
   - Cases in [core.py](file:///Users/dc/united/rsi/core.py#L38-L60) were hand-picked where three simple PyMuPDF extractors (`header-band`, `row-rules`, `find_tables`) succeeded cleanly — excluding multi-table pages, merged header spans, borderless multi-column grids, and landscape tables.
   - As [PLAN.md](file:///Users/dc/united/rsi/PLAN.md#L25-L29) notes, `test` shares templates with `dev` (`rhody` ≈ `rite-care`, `illinois` ≈ `ca-dmhc`, `essential-nm` ≈ `advantage-nm`), and `shift` is only **3 pages from 1 research paper**, which is too small to measure real out-of-distribution generalization.

5. **Human review of Group 18 is still 0/20.**
   [reviews.json](file:///Users/dc/united/rsi/data/reviews.json) has 23/23 group-11 pages approved by you, but **0/20 group-18 pages** approved (only Gemini checked them in [checks.json](file:///Users/dc/united/rsi/data/checks.json); the 15 pages drawn in [review_sample.json](file:///Users/dc/united/rsi/data/review_sample.json) are still unreviewed).

---

### Recommended Way Forward

Two clean options depending on what you want right now:

1. **Finish Phase 4 on the current frozen set first (cheap, ~\$0.50), then build a v2 corpus sample.**
   Run `hybrid` / `propose` + one-shot `final` on the existing 43 pages to confirm the fixed loop actually improves and generalizes on `v1` before throwing away the current baseline/history.
2. **Build a proper stratified v2 benchmark across the corpus now** (e.g., ~60–80 pages, seeded random selection, disjoint **groups/templates** across `dev` / `test` / `shift`):
   - **Native-text hard tables (`dev` + `test`)**: stratified across `table-heavy` (`group-41`, `group-50`, `group-32`, `group-42`, `group-51`), `two-column-text` (`group-28`, `group-10`, `group-15`), and `group-05` EOCs — keeping only 1–2 easy pages as regression canaries instead of 12.
   - **True unseen `shift`**: whole held-out groups (e.g., `group-51` studies, `group-48` provider directories) **plus** a small hand-verified `scanned-image-only` slice (`group-58` / `group-49`) so vision-only vs. text-layer routing is honestly tested.
   - **Figures (`Phase 5`)**: add a slice from UHC's `graphic-heavy` groups alongside the 8 external reports in [figures.json](file:///Users/dc/united/rsi/data/figures.json).

Which way do you want to go — close out Phase 4 on the current 43 pages first, or design and build the stratified v2 corpus sample now?

## User

easy data to more complex data do we need to sequence correctly?

## Antigravity

**Yes — sequencing easy → complex matters a lot here**, just not for the reason people usually think.

The model's weights are frozen, so it isn't learning a neural curriculum. You need sequencing for **three practical RSI reasons**:

### Why Sequencing Matters for RSI

1. **Avoid both the ceiling effect *and* the floor effect (the RSI "signal band")**
   - **Too easy (ceiling — where `dev` is right now):** Half of `dev` already passes 100%, leaving only ~2 failing pages. Any single cutoff or flake drowns out the 95% confidence interval and the loop stalls.
   - **Too hard too soon (floor):** If you dump messy merged-header, multi-table, and scanned pages in all at once, a page fails for 4 reasons at once. Fixing 1 of the 4 leaves strict binary `passed` at `0% → 0%`, so the loop rejects real improvements and stalls again.
   - **Sweet spot:** Each tier's active `dev` set should start around a **40%–75% pass rate**, where there are enough failures for statistical power and single fixes actually flip pages from fail → pass.

2. **Label quality before model tuning**
   - On simple ruled tables, automatic PDF answer keys are easy to verify and clean.
   - On complex layouts (borderless tables, merged spans, two-column pages, scans), answer keys break easily. If you jump straight there before the scorer, judge, and harness mechanics are rock-solid, the loop ends up chasing **answer-key bugs** instead of model mistakes.

3. **Keep solved tiers as small canaries, not half the dev set**
   - Once a tier hits ~95–100%, retire most of its pages from active `dev` and keep only **2–3 canary pages** to catch regressions. That keeps cost low and stops easy pages from diluting the statistical signal on harder tiers.

---

### Recommended 4-Tier Sequence for `/Users/dc/united`

| Tier | Groups in `/Users/dc/united` | What it proves / unlocks | Held-out & canary rule |
|---|---|---|---|
| **Tier 1: Clean single-column native tables** *(current)* | `group-11` (SOB), `group-18` (drug lists) | Proves scorer, judge, cutoff/reasoning control, and `text_layer` pipeline | Finish Phase 4 here (~1–2 runs + `final`), then keep **2–3 pages** as canaries |
| **Tier 2: Complex native-text tables** | `table-heavy` (`group-41`, `group-50`, `group-32`, `group-42`, `group-51`) + `two-column-text` (`group-28`, `group-10`, `group-15`) + `group-05` EOCs | Multi-column reading order, merged headers/rowspans, multi-table pages, dense copay grids | Disjoint **groups/templates** in `test` & `shift`; keep Tier 1 canaries |
| **Tier 3: Vision-only / scanned & forms** | `scanned-image-only` (`group-58`, `group-49`, `group-55`, `group-57`) + `fillable-form` (`group-47`, `group-53`) | True vision OCR where `text_layer` doesn't exist (e.g., cropping/tiling to beat Nous's 991-token image downsampling!) | Requires human/Gemini-verified keys; forces a clean routing fallback (`text_layer` only when native text exists) |
| **Tier 4: Figures & graphic-heavy** *(Phase 5)* | 8 external reports in [figures.json](file:///Users/dc/united/rsi/data/figures.json) + slice of UHC `graphic-heavy` groups (461 PDFs) | Chart/figure extraction with its own value/label scorer and token budget | Separate pipeline & budget |

---

### Two Guardrails When Moving Between Tiers

1. **Don't let Tier 1 shortcuts hide Tier 3 problems:** `text_layer: "words"` only helps when a PDF has embedded text. Keeping a clean fallback (use text layer only when text is present; otherwise vision-only / tiled crops) prevents overfitting to native-text PDFs.
2. **Freeze a separate held-out `test` set per tier** (with disjoint document templates/groups), so graduating from Tier 1 → Tier 2 never reuses or contaminates a previously scored test set.

Would you like to **close out Tier 1 first** (queue & run the fixed `hybrid` experiment + `final` on the current 43 pages), or **design Tier 2's stratified sample** right now?

## User

what do you recomment

## Antigravity

**Close out Tier 1 first (1–2 runs + `final`, ~\$0.30–\$0.45 total), then move immediately to Tier 2.**

### Why this order

1. **Prove the fix works end-to-end before building Tier 2.** Right now our fixes to [core.py](file:///Users/dc/united/rsi/core.py) and [pipeline.py](file:///Users/dc/united/rsi/pipeline.py) are only verified offline. Running one real experiment on Tier 1 immediately proves whether `text_layer="words"` + `reasoning_effort="low"` breaks the loop and eliminates both the blurry-name errors and the 16k reasoning cutoffs.
2. **Don't waste the Tier 1 baseline you already paid for.** You've spent \$2.26 of your \$5.00 DeepSeek budget on Tier 1 (`\$2.74` left). Spending ~\$0.15–\$0.25 on `hybrid` + ~\$0.15 on `final` gives you a clean, completed Phase 4 before/after benchmark on `test` and `shift` with ~\$2.30 still left for Tier 2.
3. **Stop Tier 1 immediately after `final`.** Once Tier 1 is ~95–100% and Phase 4 is closed, don't polish it further — graduate straight to a stratified Tier 2 sample (`table-heavy`, `two-column-text`, `group-05` EOCs) keeping 2–3 Tier 1 pages as regression canaries.

### Exact next step

1. Queue and run `hybrid` (`text_layer="words"` + `reasoning_effort="low"`) on the 24 dev pages × 3 runs (est. ~\$0.15–\$0.25, likely cheaper than the \$0.25–\$0.34 prior runs because `low` effort cuts hidden reasoning tokens).
2. If it's **kept** (and zero/near-zero cutoffs), run `pipeline.py final` once (~38 calls, ~\$0.10–\$0.15) to close Phase 4.
3. Then build the stratified Tier 2 corpus sample.

Do you approve running Step 1 (`pipeline.py hybrid` and its 3-run dev experiment)?

## User

yes

## Antigravity

Experiment `239bb7` (`text_layer="words"` + `reasoning_effort="low"` on all 24 dev pages × 3 runs) is now running in the background. I'll report the results as soon as it finishes.

## Antigravity

Run 2 of 3 just finished (**22/24** passed, including `oxford-ny-34` and `oxford-ny-35` at 1.0 across all metrics). Run 3 is now in progress — I'll report the full comparison once it finishes.

## Antigravity

Experiment `239bb7` (`text_layer="words"` + `reasoning_effort="low"`) finished (**\$0.2439**; **21, 22, 20 / 24**, verdict `rejected` vs. reference `[20, 22, 19]`), and the failure breakdown is **dramatically clear**:

### What `exp-239bb7` Proved

| Metric | Old `text_layer` (`70c9e1`) | New `239bb7` |
|---|---:|---:|
| Passed (all 72 runs) | 31 / 72 | **63 / 72** |
| Non-cutoff failures | 27 | **2** (both on `wisconsin-chart-09` only!) |
| Cutoffs (`finish=length`) | 14 | **7** (cut in half; median reasoning 8,955 → 5,707 on drug lists, 4,204 → 1,459 on benefit charts) |
| All other 23 dev pages (finished runs) | — | **63 / 63 (100.0%)** — including 21/21 `rite-care`, 3/3 `nm-booklet-24`, 3/3 `oxford-ny-34`, 30/30 finished drug lists |

### Why It Missed `kept` (Only Two Things Left — Both Fixed Locally)

1. **Both non-cutoff failures (`wisconsin-chart-09`, runs 1 & 2)** were caused by an invisible ASCII BEL (`\x07`) control character in the PDF between `•` and `$3.00`, which `phrases()` emitted as `• $  3.00` (so DeepSeek copied `$  3.00` verbatim).
   - **Fixed** in [core.py](file:///Users/dc/united/rsi/core.py#L172) by stripping `Cc` control characters. Verified offline: `wisconsin-chart-09` now emits clean `• $3.00 for brand name drugs.` and `grid_table()` still has **0/20** diffs.
2. **The remaining 7/72 failures were all `finish=length` (16k reasoning loops)** because `max_corrections` was still `0`.
   - Updated [pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L266-L270) so `max_corrections=1` retries cutoffs with `temperature=0.2` (breaking deterministic `temperature=0` loops), and updated `hybrid()` to queue `text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1`.

With `\x07` fixed and 1 cutoff retry (~10% cutoff rate → ~1% after 1 retry), dev should land at **~23–24 / 24 on all 3 runs (~98–100%)** for ~\$0.26–\$0.30 (DeepSeek budget remaining: **\$2.50** of \$5.00).

Do you approve running this next `hybrid` experiment (`text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1`, est. ~\$0.28), and then `pipeline.py final` (est. ~\$0.15) if it comes back **kept**?

## User

where is wisconsin-chart-09

## Antigravity

`wisconsin-chart-09` is **page 3** of `badgercare-plus-covered-benefits-chart.pdf` (`dev` split, `group-11-summary-benefits-plan-documents-single-column-text`):

- **Rendered page image:** [wisconsin-chart-09.png](file:///Users/dc/united/rsi/data/pages/wisconsin-chart-09.png)
- **PDF copy in `rsi/data`:** [badgercare-plus-covered-benefits-chart.pdf](file:///Users/dc/united/rsi/data/pdfs/badgercare-plus-covered-benefits-chart.pdf) (page 3)
- **Original PDF in corpus:** [badgercare-plus-covered-benefits-chart.pdf](file:///Users/dc/united/pdfs/www.uhc.com/communityplan/assets/plandocuments/misc/badgercare-plus-covered-benefits-chart.pdf)
- **Latest `exp-239bb7` HTML outputs:**
  - Run 1 (`$  3.00` miss): [wisconsin-chart-09.html](file:///Users/dc/united/rsi/data/runs/exp-239bb7-20261217T031550-e6fb/wisconsin-chart-09.html)
  - Run 2 (`$  3.00` miss): [wisconsin-chart-09.html](file:///Users/dc/united/rsi/data/runs/exp-239bb7-20261217T031812-c135/wisconsin-chart-09.html)
  - Run 3 (`length` cutoff, empty): [wisconsin-chart-09.html](file:///Users/dc/united/rsi/data/runs/exp-239bb7-20261217T032031-edcf/wisconsin-chart-09.html)
- **In the UI:** Select **badgercare plus** under Source document → `wisconsin-chart-09 · page 3` (at `http://127.0.0.1:8620` when `server.py` is running).

## User

start server and ui

## Antigravity

[server.py](file:///Users/dc/united/rsi/server.py) is running in the background serving both the API and the rebuilt UI (`ui/dist`):

- **URL:** http://127.0.0.1:8620

Let me know if you'd like me to open it in the browser, or if you want to run the next `hybrid` experiment (`text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1`).

## User

yes open it

## Antigravity

Opening http://127.0.0.1:8620 in the browser now.

## Antigravity

Restarted the server on the host and reloading http://127.0.0.1:8620 now.

## Antigravity

[server.py](file:///Users/dc/united/rsi/server.py) is now running on the host at http://127.0.0.1:8620, and the browser tab was navigated to `http://127.0.0.1:8620/`.

However, I couldn't visually inspect or verify the rendered page — the built-in browser runtime returned `ISOLATED_WORLD_UNAVAILABLE` (so no DOM snapshot or screenshot could be captured). Refreshing your open `http://127.0.0.1:8620/` tab (or opening http://127.0.0.1:8620 in your regular browser) should load the **RSI pipeline** UI directly.

Let me know once you've checked it or if you'd like to run the next `hybrid` experiment (`text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1`).

## User

i see nothing black screen

## Antigravity

Try **refreshing (`Cmd+R`)** that tab now — when your message came in (`03:30:05`), [server.py](file:///Users/dc/united/rsi/server.py) had only been running inside the isolated sandbox; I restarted it on the host right after (`03:30:23`), and it is currently running cleanly on http://127.0.0.1:8620.

If the built-in browser tab is still blank after refreshing (the embedded webview runtime also threw `ISOLATED_WORLD_UNAVAILABLE` / `requestIdleCallback` errors), open http://127.0.0.1:8620 directly in Chrome or Safari — the rebuilt `ui/dist` bundle and `/api/state` JSON are both verified valid.

## User

*(uploaded 1 screenshot)*

## Antigravity

That screenshot was taken a few seconds before the host server finished restarting (`03:30:23`). Click **Reload (`↻`)** in that tab — or click the **open in external browser** icon at the far right of the URL bar to open http://127.0.0.1:8620 directly.

If it's still black after reloading, let me know and I'll turn on request logging in [server.py](file:///Users/dc/united/rsi/server.py) to see what's hitting the server.

## User

no display black screen

## User

works let me review

## Antigravity

Great — [server.py](file:///Users/dc/united/rsi/server.py) will stay running at http://127.0.0.1:8620 while you review. Let me know whenever you're ready for the next step (running the next `hybrid` experiment with `max_corrections=1`, or moving on to Tier 2).

## User

page3 looks ok is this the page?  before deepseek ran out of tokens?

*(attached 1 screenshot)*

## Antigravity

Yes — `wisconsin-chart-09 · page 3` is the exact page, and here's why it looks clean in the right-hand pane right now:

- The UI always shows the **latest run** (`exp-239bb7` Run 3), which is the one where DeepSeek hit the 16,000-token reasoning cutoff and wrote no HTML — so the UI displays the amber cutoff banner and falls back to showing the **answer key** (which is right).
- In **Runs 1 & 2** (before Run 3 ran out of tokens), DeepSeek finished the entire page cleanly, except on one bullet in the **Drugs** row it wrote `$  3.00` instead of `$3.00` (see [Run 1 HTML](file:///Users/dc/united/rsi/data/runs/exp-239bb7-20261217T031550-e6fb/wisconsin-chart-09.html)), because the PDF had an invisible `\x07` control character right before `$3.00` that `phrases()` emitted as a space. That `\x07` bug is now fixed in [core.py](file:///Users/dc/united/rsi/core.py#L172).

Ready to run the next `hybrid` experiment (`text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1`, est. ~\$0.28) whenever you give the go-ahead!

## User

what is this experiment? is it improving the loop?

## Antigravity

Good catch — it's worth separating **improving the pipeline** from **testing the RSI loop**:

### What the `hybrid` experiment is
It tests a 3-setting change to the **extraction harness** on all 24 dev pages (3 runs, ~\$0.28):
1. `text_layer = "words"` — gives DeepSeek the fixed PDF text layer alongside the image so it stops misreading blurry small print (`Antiherpetic`, `Antidepressants`).
2. `reasoning_effort = "low"` — cuts hidden reasoning tokens ~40–65%.
3. `max_corrections = 1` — retries once (`temperature = 0.2`) if a page still hits a 16k reasoning cutoff.

### Is it improving the loop itself?
- **It improves the extraction harness** (expected ~85% → ~98–100% on dev), **not** the autonomous loop — because `hybrid` is human-queued (`proposed_by: "you"`) and **bypasses `propose()`**.
- The **loop fixes** we made earlier (showing `propose()` actual typo diffs, separating HTML vs. reasoning tokens, blocking duplicates, capping prompt rewrites, adding `max_corrections` to `KNOBS`, and allowing coupled knob pairs) **haven't been tested end-to-end yet** until `pipeline.py propose` actually runs.

### Two clean choices
1. **Test the RSI loop itself first (recommended):** Run `.venv/bin/python pipeline.py propose` (~\$0.001, text-only) to see whether DeepSeek's upgraded proposer now diagnoses the failures and proposes a winning change on its own — then you decide whether to approve running it.
2. **Skip straight to `hybrid`:** Directly run `text_layer="words"` + `reasoning_effort="low"` + `max_corrections=1` (~\$0.28) to close out Tier 1 quickly and move to Tier 2.

Which do you want — run `pipeline.py propose` (~\$0.001) to test the loop, or run `hybrid` directly?

## User

what do you recommend

## Antigravity

**Run `pipeline.py propose` first (~\$0.001, one text-only call).**

- It costs a tenth of a cent and runs nothing until you approve.
- It directly tests whether our fixes actually broke the autonomous loop out of guessing dead-end knobs.
- If DeepSeek proposes the right fix (e.g., `text_layer="words"` paired with `max_corrections=1` or `reasoning_effort="low"`), you approve and run **its** proposal — a real autonomous RSI win instead of a manual override.

Approve running `pipeline.py propose` (~\$0.001)?

## User

yes put this in readme and result in readme

## Antigravity

Running `pipeline.py propose` now — I'll update [README.md](file:///Users/dc/united/rsi/README.md) and report the proposal as soon as it returns.

## Antigravity

`pipeline.py propose` finished (**\$0.0022**, 1,719 in / 3,957 out) — and **the autonomous proposer broke out of the loop on its own**:

### Autonomous Proposal `4c8ac9`
- **Changes:** `text_layer: "off" → "words"` · `max_corrections: 0 → 1`
- **Proposer's rationale:** *"The text layer should give the model exact printed drug names, reducing character-level substitutions like antiherpetic→antiberpetic, while max_corrections=1 retries the hidden-reasoning zero-HTML cutoffs without raising max_tokens."*
- **Status:** `proposed` (now visible in the UI at http://127.0.0.1:8620 after refreshing)
- **Estimated cost to run:** ~\$0.24 (24 dev pages × 3 runs; DeepSeek budget remaining: **\$2.50** of \$5.00)

Updated [README.md](file:///Users/dc/united/rsi/README.md) with the loop fixes, full Phase 4 experiment table (including `4c8ac9`), and the Tier 1 → Tier 4 corpus sequencing plan.

Do you approve running `pipeline.py experiment 4c8ac9` (and updating [README.md](file:///Users/dc/united/rsi/README.md) with its results)?

## User

yes

## Antigravity

Experiment `4c8ac9` (`text_layer="words"` + `max_corrections=1`, proposed autonomously by DeepSeek) is running on all 24 dev pages × 3 runs. I'll update [README.md](file:///Users/dc/united/rsi/README.md) and report the results as soon as it finishes.

## Antigravity

Run 1 of 3 just finished with a perfect **24/24** pages passed! Runs 2 and 3 are still running — I'll update [README.md](file:///Users/dc/united/rsi/README.md) and report the full comparison once all 3 runs complete.

## Antigravity

Experiment **`4c8ac9`** (`text_layer="words"` + `max_corrections=1`, proposed autonomously by `pipeline.py propose`) finished with verdict **`kept`**!

### Result (`exp-4c8ac9`)
- **Dev passes (3 runs):** **`24, 23, 24` of 24** (**71/72 = 98.6%**), up from `20, 22, 19` (84.7%) and original baseline `17, 17, 20` (75.0%)
- **Change per page:** **+11.1%** (95% CI: **+1.0% to +21.3%**)
- **Pages fixed:** `nm-booklet-24` (0/3 → 3/3) and `advantage-nm-27` (0/3 → 2/3)
- **Regressions:** **0**
- **Content accuracy:** **71 / 71 (100.0%)** on every finished run — zero content/name/number/row mistakes anywhere
- **Cutoff recovery:** `max_corrections=1` fired 10 times and recovered **9 of 10** hidden-reasoning cutoffs (leaving 1 cutoff on `advantage-nm-27` Run 2; overall cutoffs dropped `3 → 1`)
- **Cost:** **\$0.3262** (DeepSeek budget remaining: **\$2.17** of \$5.00)
- **Auto-promoted:** Written to [harness.json](file:///Users/dc/united/rsi/data/harness.json) and [reference.json](file:///Users/dc/united/rsi/data/reference.json) (refresh http://127.0.0.1:8620 to see it in the UI)

Updated [README.md](file:///Users/dc/united/rsi/README.md) with the final results and Phase 2 → 4 progression table.

Ready to run the one-shot held-out evaluation (`pipeline.py final` on the 16 `test` + 3 `shift` pages, original vs. tuned harness, est. ~\$0.15) to close out Phase 4 and move on to Tier 2?

## User

examine the first 30 groups and list the attributes of each group from 1-30 and why the cluster was formed write into cluster.md

## Antigravity

Wrote the complete audit of Groups 1–30 (**2,828 documents, 246,612 pages**) to [cluster.md](file:///Users/dc/united/rsi/cluster.md).

### What's inside [cluster.md](file:///Users/dc/united/rsi/cluster.md)
- **Exact clustering rules** from [scan.py](file:///Users/dc/united/src/make_60_groups/scan.py) and [groups.py](file:///Users/dc/united/src/make_60_groups/groups.py): deterministic `(document_type regex, layout_class cascade)` over 3 sampled pages (`first, middle, last`), ranked by median complexity score (`1.42 → 3.44`).
- **Side-by-side summary table** + **per-group attribute sheets for all 30 groups** (docs, pages, size, complexity score p25–p75, producer/page-size consistency, hosts, sampled-page feature averages, full-doc table stats from [table-stats.json](file:///Users/dc/united/table-stats.json), median examples, and exact reason each cluster formed).

### Key Takeaways From Groups 1–30
1. **3-page sampling hides massive interior tables:** Even though none of Groups 1–30 is labeled `table-heavy`, **153,557 of 246,612 pages (62.3%)** are actually table-like — concentrated in Groups **18** (31,623p), **26** (28,335p), **27** (21,706p), **28** (3,650p), and **29** (64,545p).
2. **Group 29 (`notices`) is misclassified:** 79 of 83 PDFs (78,420 pages, 64,545 table-like pages) are California provider directories (`EICA00*.pdf`) that matched `notice` via their parent URL folder `required-state-notices/ca-pd/`.
3. **Group 27 (`provider-directory-graphic-heavy`) is a cover-page artifact:** All 17 Texas STAR/STAR+PLUS directories (100% consistent template, 93.8% table-like pages) triggered `img_ratio > 0.25` on sampled front/back covers.
4. **`producer = "scanner"` in Groups 18 & 28 is actually HP Exstream:** `scan.py` maps `"hp "` to `"scanner"`, mislabeling native-text enterprise PDLs.
5. **Over-split identical templates:** Groups **5 + 10** (EOC `702×810pt`), **20 + 24** (Newsletters `585×774pt`), **14 + 22** (Handbooks), and **26 + 27** (Provider Directories) share templates and only split because 1–2 sampled pages tripped `two_col` or `graphic-heavy`.

## User

is this a change in the prompt for deepseek?

## Antigravity

**No — `4c8ac9` did not change the base `prompt` knob or Lesson 2 at all.** Both stayed identical to the reference (`lesson-5ad7ad17`).

What `4c8ac9` changed was the **harness around the model** (2 settings):

1. **`text_layer = "words"` (input context):** Keeps the exact same base prompt and page image, and appends the PDF's own extracted text layer (`x: text` runs from [core.py](file:///Users/dc/united/rsi/core.py#L136-L202) + the short `TEXT_NOTE` in [pipeline.py](file:///Users/dc/united/rsi/pipeline.py#L82-L87)) so DeepSeek copies exact spelling instead of squinting at downsampled 6pt pixels.
2. **`max_corrections = 1` (cutoff retry):** Only triggers when a response hits `finish_reason == "length"` or returns incomplete HTML (fired on 10 of 72 runs, recovered 9 of 10). On that retry, it switches to `reasoning_effort = "low"`, `temperature = 0.2`, and appends a one-sentence nudge to output the HTML immediately without long reasoning.

That's why `4c8ac9` jumped to **71/72 (98.6%, 0 content errors)** where pure prompt rewrites (`fbe579`) stalled — prompt wording can't fix downsampled blurry glyphs or stop random 16k reasoning loops, while giving the model the text layer + a cutoff retry fixes both.

## User

these are such small fixes. this is added to the prompt? Proposer's rationale: "The text layer should give the model exact printed drug names, reducing character-level substitutions like antiherpetic→antiberpetic, while max_corrections=1 retries the hidden-reasoning zero-HTML cutoffs without raising max_tokens."

## Antigravity

**No — the proposer's rationale (`"why"`) is never added to DeepSeek's prompt.** It's only logged in [experiments.json](file:///Users/dc/united/rsi/data/experiments.json) and shown in the UI so you can review *why* the proposer chose those settings before approving the spend.

During extraction, DeepSeek receives only:
1. The unchanged base prompt + Lesson 2
2. The page image
3. Because `text_layer="words"` is on: the short `TEXT_NOTE` + that page's `TEXT LAYER` (`x: text` runs) — and on a cutoff retry (`max_corrections=1`), a one-line nudge to output the HTML directly

And yes — **they are small, general harness switches, which is actually ideal for Phase 4**: no brittle prompt hacks or page-specific rules, yet dev went from **75.0% → 98.6%** (**71/71** finished runs exact).

The reason Tier 1 is now essentially solved with two small switches is what [cluster.md](file:///Users/dc/united/rsi/cluster.md) shows: Tier 1 only covers 2 native-text single-column groups (`group-11` and `group-18`). The genuinely harder problems (multi-column layouts, merged headers, multi-page directory chains, and scanned pages with **no** text layer) start in **Tier 2** and **Tier 3**.

Want to run `pipeline.py final` (~\$0.15, one-shot held-out `test` + `shift`) to close out Tier 1 now, or jump straight into designing Tier 2?

## User

rewrite pipeline.py and remove the dead code gererated by claude keep the code which worked in the last iteration and what is required to replicate the current imporvement

## Antigravity

Rewrote [pipeline.py](file:///Users/dc/united/rsi/pipeline.py) to strip out dead/one-off code and keep only the clean RSI loop needed to replicate and continue the current improvement (`75.0% → 98.6%` on dev).

### Removed (dead / one-off Claude scaffolding)
- **Gemini judge calibration scripts (~115 lines):** `JUDGE`, `JUDGE_PRICE`, `JUDGE_BUDGET_USD`, `JUDGE_PROMPT`, `swap_columns()`, `judge_one()`, `judge()`, `check()`, hardcoded `WRONG`/`RIGHT` `baseline-v1` lists, `judge_outputs()`, and CLI commands `judge`, `check`, `outputs`.
- **One-off shortcuts:** `PILOT` / `pilot` command and manual `hybrid()` / `hybrid` command (superseded by `propose()`, which now proposes `text_layer="words" + max_corrections=1` autonomously).
- **Redundancies:** Duplicated `dev_pages()` logic in `baseline`, duplicated cost-estimation functions (`lesson_estimate` + `experiment_estimate` → unified `estimate_dev_cost()`), unused imports (`random`, `valid_change`), and inline `import pymupdf`.

### Kept (required to replicate `baseline → lesson → propose → experiment → final`)
- **Runner (`run`)**: `text_layer="words"` via `page_text_block()` (using fixed `core.phrases()`), `max_corrections` structural cutoff/incomplete-HTML retry (stepping down to `reasoning_effort="low"` and `temperature=max(0.2, temp)` with honest summed token/cost accounting), and transport-error guard.
- **Paired evaluator (`compare`, `lesson_test`)**: Page-level 95% CI paired comparison, empty-`d` guard, and transport-error abort guard.
- **Autonomous proposer (`failure_summary`, `propose`, `experiment_run`, `final_test`)**: HTML vs. hidden-reasoning token breakdown, 0-HTML cutoff diagnosis, `difflib` concrete failure examples, per-harness duplicate refusal, prompt-rewrite cap (`2`), plateau guard, coupled knob pairs (`changes`), and one-shot held-out `final`.
- **CLI surface** (matches UI references in [App.tsx](file:///Users/dc/united/rsi/ui/src/App.tsx)): `baseline`, `estimate <lesson_id>`, `lesson <lesson_id>`, `propose`, `experiment <exp_id> [--estimate]`, `final`.

### Verified (offline, \$0.00)
- `pipeline.py` CLI help, `experiment 4c8ac9 --estimate` (`$0.33`), `spent("model")` (`$2.8345`), and `server.state()` (43 cases) all pass cleanly.
- Mocked unit tests verified `run()` with `text_layer="words"` + `max_corrections=1` retry recovery, `failure_summary()` on `exp-4c8ac9` (`71/72`, 1 cutoff), `page_text_block()` on `rite-care-01` & `wisconsin-chart-09`, and `propose()` parsing/validation.

## User

save this conversation

# RSI for Table & Figure PDFs

A self-contained Recursive Self-Improvement (RSI) pipeline for PDF table extraction in `/Users/dc/united/rsi`. DeepSeek (`deepseek/deepseek-v4.1-flash` via Nous Portal) transcribes PDF table pages to HTML, a frozen deterministic scorer grades outputs against each PDF's text layer (`core.py`, 144/144 consistent cases, 4,659/4,661 planted errors caught), and an autonomous proposer (`pipeline.py propose`) diagnoses failures and proposes validated harness improvements gated by paired dev tests.

Everything runs from this folder. See [PLAN.md](PLAN.md) for design rules and [cluster.md](cluster.md) for the full audit of corpus Groups 1–30.

---

## Tier 1 Dev Improvement

Measured on the 24 frozen dev pages × 3 runs (72 page-runs per stage):

| Stage | Config / Change | Dev passes (3 runs) | Pass rate | Cutoffs | Notes |
|---|---|---|---:|---:|---|
| **Baseline** | Default harness (`dpi=180`, `max_tokens=16000`, `text_layer=off`, `max_corrections=0`) | `17, 17, 20` | **75.0%** (54/72) | 6 | Blurry small-print name errors, extra header text, and 16k reasoning cutoffs |
| **Lesson 2** (`lesson-5ad7ad17`) | Added 1 kept lesson: *"Copy every name exactly as printed, letter by letter… Never correct, complete or expand a name."* | `20, 22, 19` | **84.7%** (61/72) | 3 | +11.1% per page (95% CI +0.2% to +22.0%); 0 regressions |
| **Autotune** (`exp-4c8ac9`) | **Autonomous proposer** (`pipeline.py propose`): `text_layer="words"` + `max_corrections=1` | **`24, 23, 24`** | **98.6%** (71/72) | **1** | **KEPT** — **+11.1%** per page (95% CI +1.0% to +21.3%); fixed `nm-booklet-24` (0/3→3/3) and `advantage-nm-27` (0/3→2/3); **0 regressions**; **71/71 (100%)** of finished runs exact; `max_corrections=1` recovered 9/10 reasoning cutoffs; cost $0.33 (+$0.0022 proposer) |

### What drove the improvement
1. **`text_layer = "words"`** (`core.phrases()` + `page_text_block()`): Supplies the PDF's own positioned text runs (`x: text`) alongside the 180 DPI page image so DeepSeek copies exact spelling instead of guessing downsampled 6pt drug names. `core.phrases()` handles ligature continuations (`fi`/`fl`), overhanging italic spaces, vertical margin text, and invisible `Cc` control characters.
2. **`max_corrections = 1`**: Retries once only on structural failure (`finish_reason == "length"` or missing/unclosed `<table>`), stepping down to `reasoning_effort="low"` and `temperature=0.2` to break hidden 16k-token reasoning loops while summing all tokens and cost honestly.
3. **Diagnostic proposer (`pipeline.py propose`)**: Feeds HTML vs. hidden-reasoning token splits, 0-HTML cutoff counts, `difflib` typo examples, per-harness duplicate refusal, prompt-rewrite caps, and coupled 2-knob proposals (`changes`).

---

## Current Sample (`data/cases.json`)

144 quarantined table pages across **117 unique PDFs** and **11 corpus groups** (frozen `dev` untouched; `test` and `shift` expanded for tighter confidence intervals — 1 page = 1.7% of `test` or `shift`):

| Split | Pages | Unique PDFs | 1-page weight | Composition |
|---|---:|---:|---:|---|
| `dev` *(frozen)* | 24 | 9 | 4.2% | 12 Group 11 (RIte Care EN/ES, Wisconsin charts) + 12 Group 18 (NM booklet, Advantage NM, CO large, CA DMHC, Oxford NY) |
| `test` *(in-group held-out)* | 60 | 50 | 1.7% | 8 Group 11 (Rhody Health Partners) + 52 Group 18 (8 original + 44 unseen drug lists) |
| `shift` *(cross-group held-out)* | 60 | 58 | 1.7% | 3 Group 11 (Doula research paper) + **57 unseen pages across 9 Tier 2 groups** (10 groups total): `G05` EOC (7), `G10` 2-col EOC (6), `G28` 2-col PDL (7), `G32` UHC tables (7), `G41` PDL tables (7), `G42` form tables (6), `G48` directory tables (5), `G50` SOB tables (7), `G51` study tables (5) |

All 144 pages pass `core.py selftest` (**144/144 consistent**, **4,659/4,661 (99.96%)** planted errors caught; the only 2 `swap_within_row` misses occur on identical repeated-digit rows like `['1'] + ['1', '1']`). All new pages pass the 4-rule quarantine filter (native text, 0 widgets, `img_ratio ≤ 0.15`, `drawings ≤ 1500`, no uncaptured below-table notes).

---

## How to Replicate

Prerequisites: Python `.venv` (`pymupdf`), Node.js (for UI), and `NOUS_API_KEY` exported in your shell. Source PDFs are copied into `data/` (gitignored).

### 1. Setup, freeze cases, and verify scorer (free, offline)
```bash
.venv/bin/python core.py build       # freezes base 43 Tier 1 cases (or use expanded 144-case data/cases.json)
.venv/bin/python core.py selftest    # verifies 144/144 consistent, 4,659/4,661 planted errors caught
(cd ui && npm ci && npm run build)
.venv/bin/python server.py           # UI at http://127.0.0.1:8620
```

### 2. Replicate the dev improvement loop (requires `NOUS_API_KEY`)
```bash
# Phase 2: 3-run baseline on the 24 dev pages (~$0.24)
.venv/bin/python pipeline.py baseline

# Phase 3: test Lesson 2 (add via UI or data/lessons.json, estimate first, then run ~$0.24)
.venv/bin/python pipeline.py estimate <lesson_id>
.venv/bin/python pipeline.py lesson <lesson_id>

# Phase 4: autonomous harness tuning (~$0.002 per proposal, ~$0.25–$0.33 per 3-run experiment)
.venv/bin/python pipeline.py propose
.venv/bin/python pipeline.py experiment <exp_id> --estimate
.venv/bin/python pipeline.py experiment <exp_id>

# One-shot held-out evaluation on the 60 test + 60 shift pages (240 calls, ~$0.95–$1.10; runs once)
.venv/bin/python pipeline.py final
```

To inspect or reuse the already-converged harness directly, see `data/harness.json` (`text_layer="words"`, `max_corrections=1`) and `data/lessons.json` (kept lesson `5ad7ad17`).

---

## 4-Tier Corpus Sequencing Strategy

Because Tier 1 covers only 2 native-text single-column groups (`0.36%` of the 4,438-PDF corpus), scaling RSI across `/Users/dc/united` is sequenced from simple to complex so each stage stays in the **40%–75% initial pass-rate signal band** (avoiding both easy-page ceiling effects and tangled multi-failure floor effects) with clean, verified answer keys:

| Tier | Target corpus groups | Focus / failure modes unlocked | Held-out & canary rule |
|---|---|---|---|
| **Tier 1** *(dev converged; close with `final`)* | `group-11` (SOB), `group-18` (drug lists) — single-column native text | Scorer verification, cutoff retry, text-layer extraction | Run `pipeline.py final` once, then keep **2–3 pages** as regression canaries |
| **Tier 2** *(next)* | Stratified `table-heavy` (11 groups, 682 PDFs: `group-41`, `group-50`, `group-32`, `group-42`, `group-51`), `two-column-text` (1,541 PDFs: `group-28`, `group-10`, `group-15`), `group-05` EOCs (329 PDFs), and interior directory tables (`group-26`/`27`/`29`) | Multi-column reading order, merged headers/rowspans, multi-table pages, dense copay grids, cross-page table chains | Disjoint **groups/templates** across `dev`/`test`/`shift`; carry 2–3 Tier 1 canaries |
| **Tier 3** | `scanned-image-only` (5 groups, 117 PDFs: `group-58`, `group-49`, `group-55`, `group-57`) + `fillable-form` (3 groups, 88 PDFs: `group-47`, `group-53`) | Pure vision OCR with **no** PDF text layer (e.g., cropping/tiling to overcome Nous's 991-token image downsampling ceiling) | Human/VLM-verified keys; enforce clean fallback (`text_layer` only when native text exists) |
| **Tier 4** *(Phase 5)* | 8 external research reports in `data/figures.json` (EY, KFF, ADP, Vivvi, HAC, etc.) + stratified slice of UHC's 10 `graphic-heavy` groups (461 PDFs) | Chart/figure extraction (vector geometry + raster reads) | Separate chart/value scorer and separate token budget |

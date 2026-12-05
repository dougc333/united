# RSI + Student–Teacher PDF Parsing Architecture Plan

Architecture demo for bounding-box detection (tables + figures), structured extraction (tables → CSV/MD, annotated histograms/figures → tables), and **Recursive Self-Improvement (RSI)** on public UHC/EY PDFs, designed to stay under a **\$100 budget** while measuring empirical metrics to extrapolate **500k → 1M–10M page** performance.

## 1. Two-Phase Student–Teacher + RSI Pipeline

```mermaid
flowchart LR
  P["PDF Page"] --> A1["Phase A: Local Box Detector<br/>(PyMuPDF / Docling + boxes.py)"]
  A1 --> G1{"Deterministic Check<br/>(rows, footnote, drawings)"}
  G1 -- "Pass" --> B1
  G1 -- "Fail / Uncertain" --> Q["Stop & Batch Gate<br/>(dedup/teacher-queue.json,<br/>dedup + pack into 1 request)"]
  Q --> T["Teacher VLM<br/>(Batched Hard BBoxes + Defect Labels)"]
  T --> RSI["RSI Loop<br/>(Tune config.json / boxes.py<br/>against frozen gold gate)"]
  RSI -. "Converged Detector" .-> A1
  T --> B1["Phase B: Extraction<br/>Tables -> CSV/MD<br/>Figures -> Vector/Crop -> Table"]
  B1 --> S["Student LLM<br/>(PNG <-> HTML/Table Correction)"]
  S --> V{"Deterministic Verifier<br/>(PDF text recall, verify_figure)"}
  V -- "Pass" --> OUT["Verified Output + Spec"]
  V -- "Fail (max 2 retries)" --> S
  V -- "Still Fail" --> Q
```

### Phase A — Bounding Box Determination (Teacher-Guided RSI)
* **Local detector:** PyMuPDF / Docling (`src/table/extract.py`) + footnote/box extender (`src/dedup/boxes.py`) proposes table+footnote boxes (Rule 2 in `tabledetect.md`) and figure boxes.
* **Deterministic pre-check:** Verifies row-label coverage, footnote inclusion, and non-table vector/image density before calling any VLM.
* **Stop & Batch Gate (before Teacher VLM calls):** Pause before dispatching any Teacher API calls; collect all failing/uncertain pages into a staging queue (`dedup/teacher-queue.json`), deduplicate by structural template fingerprint (sending 1 exemplar per repeated failure), and pack multiple failing pages into **1 multi-image Teacher request** (or Batch API job at 50% off) sharing a single system prompt and JSON schema. This eliminates repeated prompt-token overhead and lets you inspect queue size and estimated cost before spending tokens.
* **Teacher VLM (Coordinate-Repair Mode):** Runs only on the batched hard/failing exemplars (and initially to seed/verify gold boxes via `src/dedup/box_judge.py`). Returns per-image `{correct, defect, reason}` **plus** normalized `[x0, y0, x1, y1]` (0–1000 scale) and `table_bottom`, allowing RSI to measure exact IoU deltas and point offsets.
* **RSI convergence loop:**
  1. Cluster Teacher-flagged failures by `(template, defect_type)`.
  2. **Tier 1 (isolated, zero cross-group risk):** Mutate the template's `detector_config.json` thresholds (`max_start_gap`, `smaller_ratio`, `allow_same_size_marker`, `bottom`/`top`/`edge_tol`, `strategy`).
  3. **Tier 2 (global):** Edit shared detector Python (`src/dedup/boxes.py`, `src/table/merge.py`, `src/table/extract.py`) only when config tuning cannot resolve a failure cluster.
  4. **Frozen Dev / Holdout Adoption Gate:** Split `dedup/gold-boxes.json` into **70% `dev-gold`** (used by the RSI adoption gate) and **30% `holdout-gold`** (touched once at the end for unbiased 10M-page generalization). Keep a change only if it passes `tests/test_box_judge.py`, raises score on `dev-gold`, and causes **zero regressions** on previously passing tables. Neither the scorer, gold sets, nor judge prompt are modified by the loop.
  5. **Automatic Stop & Anti-Oscillation Rules (for autonomous runs without human pauses):**
     * *Strict monotonic adoption:* Only accept a patch if `dev_score > best_score` and `regressions == 0` (accepted state never oscillates backward).
     * *Patience / plateau stop:* Terminate a template's loop after **2–3 consecutive rejected rounds** (or `< +1%` IoU/accuracy gain on `dev-gold`).
     * *Config-hash loop detector:* Hash each proposed `detector_config.json` / code diff; abort that template's loop immediately if a previously tried state is repeated.
     * *Hard caps:* Enforce `max_rounds = 10` per template and `max_budget_usd` workflow-wide; then evaluate once on `holdout-gold` to measure true out-of-sample generalization and final $E_T$.

### Phase B — Structured Extraction & Conversion (Student Correction Loop)
* **Tables → CSV / Markdown:** Extracted via `src/table/extract.py` and joined across page breaks via `src/table/merge.py`.
* **Template-level caching before Student:** Hash each table's structural signature (column x-positions + normalized header row) and cache verified Student fixes per template so repetitive formularies and provider directories only invoke the Student on exemplar pages (5–20× cost reduction at 10M-page scale).
* **Figures (histograms + annotated text) → Tables:**
  * Classify **vector vs. raster** first using `page.get_drawings()` vs. `page.get_images()`.
  * For vector charts, extract bar/segment geometry and fill colors deterministically (as in `figure-spec-test/scripts/measure_p24.py`) paired with native PDF words inside the verified box.
  * For raster charts, pass the cropped PNG + any native text to the Student VLM (`value_evidence: raster_visual_read`).
* **Student LLM PNG ↔ HTML/Table correction loop:**
  * A fast, low-cost VLM compares the cropped PDF PNG against the rendered HTML/Markdown table, fixes cell alignment or missed chart annotations, and re-runs deterministic verification.
  * **Row-band alignment verifier:** Beyond bag-of-words recall/precision and `verify_figure`, check that each CSV/Markdown row's tokens match the PDF words inside that row's horizontal y-band—catching column/row swaps (e.g., `$25` vs `$50` swapped across columns) without extra LLM calls.
  * Up to **2 Student retries**; escalates to the Phase A `Stop & Batch Gate` only if deterministic verification still fails.

## 2. Template Strategy (~12–15 Structural Templates)

Keep the 60 `group-NN-*` folders for corpus organization and review, but map PDFs at runtime to **~12–15 structural templates** instead of 60 separate Python harnesses:

* **6 Base Layout Templates (`configs/templates/<layout>.json`):**
  1. `single-column-text`
  2. `two-column-text`
  3. `table-heavy`
  4. `graphic-heavy` (runs figure detection and masks figure boxes *before* table/text extraction)
  5. `fillable-form`
  6. `scanned-image-only`
* **~6–9 High-Volume Family Overrides** (combining over-split families and partitioning low-consistency `<60%` grab-bags by `(producer, orientation)`):
  * `newsletter-585x774` (combines Groups 20, 24, 36, 44 — 1,071 InDesign PDFs)
  * `eoc-702x810` (combines Groups 5, 10 — 371 PDFs)
  * `provider-dir` (combines Groups 26, 27, 39 — 213 PDFs, ~250k+ pages)
  * `formulary-pdl` (Groups 18, 28, 37, 41)
  * `pre-sale-safetrip` (Group 1 — enables same-size footnote markers)
  * `medical-policy` (Group 4)
  * `ey-charts` (Groups 35, 46 — vector/raster figure specs)
  * `forms-word` / `forms-indesign` (partitions low-consistency Groups 2, 23, 33, 42, 53)
* **Page-level triggers & uncertainty score:** Because `similar_harness_features.json` sampled 3 pages per PDF, compute `has_tables`, `has_figures`, `is_two_col`, `needs_ocr`, and a continuous **uncertainty score** (PyMuPDF/Docling disagreement + empty-cell ratio + drawing density) per page at runtime. Sweeping the escalation threshold produces a **cost vs. accuracy Pareto curve** for 500k / 1M / 10M extrapolation.

## 3. Stratified Demo Slice & \$100 Budget

Run the end-to-end RSI + Student–Teacher loop on **~250–300 pages** spanning all 6 layout classes:

* **50 pages — Group 1:** single-column text + Case 5 same-size footnotes
* **50 pages — Groups 5 & 24:** high-consistency EOC / Newsletter templates
* **50 pages — Groups 18 & 26:** dense multi-page formulary / provider-directory chains
* **50 pages — Groups 35 & 46:** EY/LIMRA graphic-heavy histograms & annotated figures
* **50 pages — Groups 42 & 55:** mixed table-heavy forms + scanned pages

| Budget Item | Model Tier | Est. Calls | Est. Cost |
|---|---|---:|---:|
| **Teacher (Phase A hard boxes + RSI diagnosis)** | Frontier VLM (e.g., Gemini Pro / 3.8 Flash) | ~300–500 | \$15 – \$25 |
| **Student (Phase B PNG ↔ HTML/Table loop)** | Low-cost VLM (e.g., Gemini 2.5 Flash-Lite / Flash) | ~1,500–2,500 | \$10 – \$20 |
| **RSI mutation iterations** | Coding LLM (10–20 rounds) | ~200 | \$15 – \$25 |
| **Re-run / ablation buffer** | — | — | \$30 – \$60 |
| **Total** | | | **\$40 – \$70 (≤ \$100 cap)** |

## 4. Metrics & 500k → 1M–10M Page Extrapolation Model

Log these 5 metrics per RSI iteration ($t = 0, 1, 2, \dots$) in Temporal workflow state / JSONL:

1. **Structural Dedup Factor ($D$):** Unique template pages ÷ total pages.
2. **Teacher Escalation Rate ($E_T(t)$):** % of pages needing Teacher box intervention before vs. after RSI convergence.
3. **Student Retry & Pass Rate ($R_S$):** Mean PNG ↔ HTML iterations per page and % passing deterministic verification without Teacher fallback.
4. **Latency & Cost per 1,000 Pages by Layout Class:** Local CPU ms/page, Student token cost/page, and Teacher token cost/page across the 6 layout classes.
5. **Gold Accuracy & Holdout Generalization:** Box IoU / defect rate (`src/dedup/box_judge.py`) and row-band / `verify_figure` fidelity on `dev-gold` per RSI round, plus final unbiased score on `holdout-gold`.
6. **Cost–Accuracy Pareto Frontier:** Accuracy vs. $/1k pages across uncertainty escalation thresholds.

Extrapolation formula for corpus size $N \in \{500\text{k}, 1\text{M}, 10\text{M}\}$:

$$\text{Total Cost}(N) = \text{Fixed RSI Cost}(\text{templates}) + N \times \sum_{c \in \text{classes}} w_c \Big(\text{CPU}_c + E_{S,c}\,\text{Student}_c + E_{T,c}\,\text{Teacher}_c\Big)$$

where $w_c$ is each layout class's share of pages from `similar_harness_features.json`.

## 5. Implementation Milestones

1. **Config & Template Layer:** Wire `src/detector_config.py` + `configs/templates/*.json` + `configs/families/*.json` (with continuous uncertainty score) into `src/dedup/boxes.py`, `src/table/extract.py`, and `src/table/merge.py`.
2. **Freeze Dev + Holdout Gold Set:** Label/confirm ~50–100 stratified boxes via `table-review` (`#/gold` → `dedup/gold-boxes.json`, 70% `dev-gold` / 30% `holdout-gold`) covering all 6 layout classes + figures.
3. **Phase A RSI Runner (`temporal/rsi_workflow.py`):** Temporal workflow orchestrating local box detection → deterministic check → `Stop & Batch Gate` (`dedup/teacher-queue.json`) → batched Teacher VLM coordinate repair → config/code proposal → frozen `dev-gold` gate, with a **hard dollar circuit-breaker** (tracks cumulative token spend in workflow state and auto-pauses at `max_budget_usd`).
4. **Phase B Student Loop:** Temporal activity with template-level fix caching, running Student PNG ↔ HTML/Table correction for tables and vector/raster figures, gated by row-band alignment and `verify_figure`.
5. **Extrapolation Report:** Evaluate converged pipeline once on `holdout-gold` and aggregate JSONL telemetry from the 250–300 page demo slice into a 500k / 1M / 10M page cost, latency, and Pareto accuracy report.

## 6. Reproducibility & Runbook

### Prerequisites
* Python virtualenv: `bin/py` (`.venv-united/bin/python` with `pymupdf`, `docling`, `fastapi`, `temporalio`)
* Node.js (for React review UIs)
* Temporal dev server running on `127.0.0.1:7243` (UI `8243`)
* VLM provider credentials set in the environment only for live Teacher/Student calls (offline mock tests require no network or keys)

### Step-by-Step Commands

```bash
# 1. Verify offline unit tests (box judge + RAG eval)
bin/py tests/test_box_judge.py
PYTHONPATH=. bin/py -m unittest tests/test_eval_pipeline.py

# 2. Refresh corpus feature scan, groups, and layout metadata (if PDFs changed)
bin/py src/make_60_groups/scan.py
bin/py src/make_60_groups/groups.py report
bin/py src/make_60_groups/groups.py layouts

# 3. Run table extraction + cross-page merge on target groups
bin/py src/table/extract.py --engine both --groups 01,02,03,04,05 --workers 4
bin/py src/table/scan_compare.py compare

# 4. Generate duplicate groups, split-table boxes, and seed gold set
bin/py src/dedup/dedup.py list-csv
bin/py src/dedup/boxes.py
bin/py src/dedup/dedup.py seed-set

# 5. Start the review & gold-labeling UI (port 8790, routes #/gold and #/judge)
bin/py -m uvicorn server:app --app-dir table-review --port 8790
# Optional Vite dev server (hot reload on port 5190):
(cd table-review/ui && npm run dev)

# 6. Run box-judge evaluation (offline mock first, then live Teacher with call cap)
bin/py src/dedup/box_judge.py --provider mock-perfect --provider mock-noisy
bin/py src/dedup/box_judge.py --live nous:<model-id> --max-calls 40

# 7. Run figure-spec benchmark (vector bar measurement + verify_figure)
(cd figure-spec-test/scripts && python3 make_crops.py && python3 measure_p24.py && python3 compare.py)
```

### Key Output Artifacts
* `similar_harness_features.json`, `similar_harness_spec.md`, `pdf-layouts.json` — corpus layout & class weights ($w_c$)
* `dedup/split-boxes.json`, `dedup/seed-set.json`, `dedup/gold-boxes.json` — engine boxes & frozen human gold set
* `dedup/box-judge/tests.json`, `dedup/box-judge/run-*.json` — offline test results & Teacher/Student judge runs
* `table-extraction/{pymupdf,docling,mineru}/<group>/<pdf>/` — extracted CSV/HTML/MD tables + `merged/` chains
* `figure-spec-test/specs/page-NNN.json`, `figure-spec-test/diff-report.txt` — figure-to-table specs & verification diff

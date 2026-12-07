# RSI Session 1 — Table Extraction, Student–Teacher Hybrid & Temporal Pipeline

**Date:** 2026-12-05  
**Repo:** `/Users/dc/united` (`main` @ `9f8e31b`)  
**Goal:** Scale accurate PDF table extraction across the 4,429-PDF / 544,590-page UHC corpus using a fast rule/layout Student (`PyMuPDF 2.2` + `pymupdf-layout`), uncertainty-routed LLM Teacher repair (Fireworks AI DeepSeek / Nous / Gemini), a unified React/Tailwind UI, and Temporal workflows—within a `$100` demo LLM budget.

## 1. Git Milestones on `main`

| Commit | Summary |
| --- | --- |
| `933ffbc` | Merged PR #28 (`unified-ui-and-src-consolidation`): consolidated `table-review/ui` and `temporal/ui` into `/Users/dc/united/ui/`, fixed Vite CSS/routing. |
| `6a8f8d6` | **RSI `v5` Milestone:** upgraded `.venv-united` to `pymupdf==2.2` + `pymupdf-layout==2.2` + `pymupdf4llm==2.2`; built 135-page 6-template stratified gold benchmark (`dedup/seed-set.json`, `dedup/gold-boxes.json`); added `src/rsi_eval.py`, `configs/families/eoc-702x810.json`, `context_above` + `footnote` + `check_footnote_markers` in `src/dedup/boxes.py`, TOC/checklist filters in `src/table/extract.py`, and GoldPage UI upgrades. |
| `34cbe33` | **Milestone 3 (Student–Teacher Hybrid):** added `page_uncertainty()` + `--all-groups` to `src/table/extract.py`, `src/rsi_loop.py`, `src/teacher_repair.py`, and hybrid eval reports (`dedup/rsi-eval-hybrid.json`, `dedup/rsi-eval-hybrid-routed-v2.json`). |
| `9f8e31b` | **Temporal Table+RSI UI & Fireworks AI DeepSeek Teacher:** wired 1-click **Table Extraction + RSI (Temporal)** into `temporal/{api,table_activities,table_workflow,table_worker}.py` and `ui/src/pages/WorkflowsPage.tsx`, and added Fireworks AI (`fireworks:accounts/fireworks/models/deepseek-v3`) + Nous Research + Gemini provider routing in `src/teacher_repair.py`. |

## 2. Corpus Template Power Law (4,429 PDFs / 544,590 Pages)

From `similar_harness_features.json` + `pdf-layouts.json`:

- **6 base layouts:**
  - `two-column text`: 1,557 PDFs / 375,761 pages (69.0%)
  - `single-column text`: 1,454 PDFs / 123,189 pages (22.6%)
  - `graphic-heavy`: 469 PDFs / 27,623 pages (5.1%)
  - `scanned / image-only`: 130 PDFs / 10,501 pages (1.9%)
  - `table-heavy`: 719 PDFs / 6,751 pages (1.2%)
  - `fillable form`: 100 PDFs / 765 pages (0.1%)
- **By `DocType + Producer + PageSize` (238 unique families):** 3 families cover 80% of pages, 8 cover 90%, 15 cover 95%, and 50 cover 99%.
- **Enrollment Kit (`eoc-702x810`):** 373 PDFs / 19,092 pages (346 at exact `702×810`).

## 3. 135-Page Stratified Gold Benchmark & RSI Progression

- **Gold set (`dedup/seed-set.json` + `dedup/gold-boxes.json`):** 135/135 pages labeled (`0 unsure`) — 27 table pages (30 boxes: 18 dev / 9 holdout) + 108 `no_table` pages (77 dev / 31 holdout).
- **Accept/Rollback Gate (`src/rsi_eval.py`):**

| Version | Description | Precision | Recall | All F1 | Dev F1 | Holdout F1 | Exact Page | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v0` | Offline baseline | 0.611 | 0.367 | 0.458 | 0.444 | 0.476 | 85.9% | Baseline (`TP=11 FP=7 FN=19`) |
| `v1` | Global `hlines+text` | 0.309 | 0.833 | 0.451 | — | — | — | **ROLLBACK** (56 FPs) |
| `v2` | `_is_real_table` + opt-in fallback | 0.457 | 0.700 | 0.553 | 0.578 | 0.516 | — | **ACCEPT** |
| `v3` | `pymupdf==2.2` + `pymupdf-layout==2.2` | 0.605 | 0.767 | 0.676 | 0.667 | 0.696 | 87.4% | **ACCEPT** |
| `v5` | TOC + blank-checklist filters | 0.676 | 0.767 | **0.719** | 0.732 | 0.696 | **89.6%** | **ACCEPT** (`TP=23 FP=11 FN=7`) |
| `v6` | Closed-border + hlines on 1/2-col | 0.676 | 0.767 | 0.719 | 0.732 | 0.696 | 89.6% | **ROLLBACK** (Student converged) |
| **Hybrid `v5` + Gemini 2.5 Flash** | `--only-failures` (14 pages, `$0.056`) | **0.757** | **0.933** | **0.836** | **0.857** | **0.800** | **94.1%** | `TP=28 FP=9 FN=2` |
| Auto-routed hybrid (`routed-v2`) | Uncertainty-routed | 0.622 | 0.767 | 0.687 | — | 0.696 | — | Reference |

Per-layout highlights on Student `v5`: `fillable form` 100%, `scanned` 100%, `two-column text` 96.9% exact (`0.909 F1`, 0 FP), `single-column text` `0.923 P / 0.800 F1`.

## 4. Teacher LLM & Temporal Pipeline Architecture

- **Teacher provider routing (`src/teacher_repair.py`):**
  - **Fireworks AI (default):** `fireworks:accounts/fireworks/models/deepseek-v3` (`https://api.fireworks.ai/inference/v1`, `FIREWORKS_API_KEY`, est. `$0.0008`/page).
  - **Nous Research:** `nous:<model>` (`https://inference-api.nousresearch.com/v1`, `NOUS_API_KEY`, est. `$0.0010`/page).
  - **Gemini Vision:** `gemini:gemini-2.5-flash` (`GEMINI_API_KEY`, est. `$0.004`/page).
  - **Page representation:** `render_page_layout_text()` serializes `0..1000` normalized PyMuPDF text lines, wide horizontal rules, and Student candidate boxes for text-only models like DeepSeek; automatically sends rendered PNGs if a VL/vision model name is used.
  - **Caching & circuit breaker:** `dedup/teacher-cache.json` + hard dollar cap in `dedup/rsi-budget.json`.
  - **Environment:** keys are read from `os.environ` (`~/.zshrc` works; no `.env` needed). Restart `table_worker.py` (and `api.py` if keys were newly added to `~/.zshrc`) so child workers inherit the env.
- **Temporal workflow (`temporal/table_workflow.py`, queue `united-tables`):**
  - `table_tasks` reads `group-NN-*/files.txt` across all 60 groups.
  - `extract_pdf` runs in parallel (`PARALLEL["pymupdf"] = 6`), skipping already-extracted PDFs unless `force=True`.
  - `join_tables` merges tables across page breaks and updates `table-extraction/index.csv`.
  - `teacher_repair_groups` runs post-merge RSI Teacher repair on uncertain pages up to `max_usd`.
  - `temporal/api.py` auto-spawns `table_worker.py` on demand and exposes `POST /api/extract-tables` and `GET /api/extract-tables/{wid}`.
  - Launched directly from the **Table Extraction + RSI (Temporal)** card on `#/workflows`.

## 5. Current Extraction & Budget Status on Disk

- **Groups `01–05`:** Re-extracted with `v5` (552 PDFs, 391 with merged tables, 1,115 merged).
- **Groups `06–12`:** Extracted via Temporal (`united-tables-pymupdf-06-07-08-09-10-11-12-112122`, `COMPLETED`).
  - First RSI Teacher repair pass (`gemini-2.5-flash`) saved to `dedup/rsi-repair-06-07-08-09-10-11-12.json`: `469 / 732` uncertain pages repaired (`305` with tables → `388` boxes, `164` confirmed `no_table`), `0` errors, paused cleanly at `$2.00` cap (`263` uncertain pages remaining in groups `10–12`).
- **Groups `13–30`:** Not extracted yet (**1,731 PDFs** across 18 groups; largest are `group-24-newsletter-two-column-text` with 728 PDFs, `group-28-drug-list-formulary-two-column-text` with 171, and `group-18-drug-list-formulary-single-column-text` with 149).
- **Budget (`dedup/rsi-budget.json`):** `$2.00` spent (`500` Gemini calls). With UI default `Max $ = 5.00`, `$3.00` of headroom remains (~3,750 Fireworks DeepSeek pages).

## 6. Local Services & Ports

| Service | Host / Port | Notes |
| --- | --- | --- |
| Unified React UI (Vite) | `localhost:5190` | Routes: `#/`, `#/review`, `#/gold`, `#/duplicates`, `#/judge`, `#/workflows` (use the **Workflows** sub-tab at top-right to see completed `TableExtractionWorkflow` runs). |
| Table Review API (`table-review/server.py`) | `localhost:8790` | Proxied via `/api` and `/g`. |
| Temporal API (`temporal/api.py`) | `localhost:8780` | Proxied via `/temporal-api`; raw workflow list at `/api/workflows`. |
| Temporal Server (from `/Users/dc/geha/temporal_crawler`) | gRPC `127.0.0.1:7243`, UI `8243` (or default `8233`) | Verify active port with `lsof -nP -iTCP -sTCP:LISTEN \| grep -i temporal`. |

## 7. Next Steps

1. Push `main` (`9f8e31b`) from Ghostty (`git push`) when ready.
2. Verify active Temporal Web UI port with `lsof -nP -iTCP -sTCP:LISTEN | grep -i temporal`.
3. Launch **Table Extraction + RSI (Temporal)** from `#/workflows` with Fireworks DeepSeek (`fireworks:accounts/fireworks/models/deepseek-v3`, `Force` unchecked, `Max $ = 5.00`) on:
   - Groups `10,11,12` (or `10–30`) to finish the remaining 263 uncertain pages from `10–12` and extract + repair groups `13–30` (1,731 PDFs).
4. Evaluate Fireworks DeepSeek on the 135-page gold benchmark (`--eval-hybrid --only-failures`) to compare against Gemini 2.5 Flash's `0.836 F1 / 94.1% exact`.
5. Keep large untracked files (`group-29-.../specs/` 589 MB, `similar_harness_features.json` 105 MB) out of git commits.

## 8. Checkpoint — 2026-12-05 07:10

- **Root cause found for 04:45 Fireworks RSI run (`dedup/rsi-repair-06-07-08-09-10-11-12.json`):** `fireworks:accounts/fireworks/models/deepseek-v3` returned `0/732 repaired, 732 errors` (`spent_usd` stayed `$2.00`) because Fireworks AI restricts `deepseek-v3` to on-demand deployments (serverless not supported); serverless DeepSeek V3.2 uses `accounts/fireworks/models/deepseek-v3p2`.
- **Fixes applied (uncommitted):**
  - Switched default model to `fireworks:accounts/fireworks/models/deepseek-v3p2` in `src/teacher_repair.py`, `temporal/api.py`, `temporal/table_workflow.py`, and `ui/src/pages/WorkflowsPage.tsx`.
  - Updated `temporal/table_activities.py` (`teacher_repair_groups`) to record `sample_error` and fail fast after 5 consecutive errors with 0 successes, and surfaced `sample_error` in `ui/src/pages/WorkflowsPage.tsx`.
- **Current extraction state:** Groups `01–12` show `extracted` on `#/`; groups `13–30` (1,731 PDFs) have not been extracted yet (green dots on `review` for groups 11/18/21/28/30 are HTML-harness review status, not table extraction).

## 9. Checkpoint — 2026-12-05 07:32

- **Launched Temporal workflows on `united-tables`:**
  - `united-tables-pymupdf-10-11-12-153250`: `groups=["10","11","12"]`, `engine="pymupdf"`, `force=false`, `rsi_repair=true`, `model="fireworks:accounts/fireworks/models/deepseek-v3p2"`, `max_usd=5.0` (581 uncertain pages on disk, est. `$0.46`–`$0.65`).
  - `united-tables-pymupdf-13-14-15-16-17-18-19-20-21-22-23-24-25-26-27-28-29-30-153250`: `groups=["13".."30"]` (1,731 PDFs / 214,887 pages), `engine="pymupdf"`, `force=false`, `rsi_repair=false` (`$0` extraction to measure exact uncertain-page count before LLM spend).

## 10. Checkpoint — 2026-12-05 08:10

- **Fireworks model fix:** `accounts/fireworks/models/deepseek-v3p2` returned `404 NOT_FOUND` (`Model not found, inaccessible, and/or not deployed`). Fireworks' current serverless DeepSeek model is **`accounts/fireworks/models/deepseek-v4p1-flash`** (native Vision + Serverless, `$0.30`/1M input, `$0.006`/1M cached input, `$1.20`/1M output).
- **Updated files (syntax-checked):**
  - Switched default model to `fireworks:accounts/fireworks/models/deepseek-v4p1-flash` in `src/teacher_repair.py`, `temporal/api.py`, `temporal/table_workflow.py`, and `ui/src/pages/WorkflowsPage.tsx`.
  - Enabled native Vision PNG mode for `deepseek-v4` in `src/teacher_repair.py` (`call_openai_compat`) and updated Fireworks est. cost/page to `$0.0005` (`~6,000` pages per `$3.00` headroom).
- **Cost accounting documented:** Wrote `README_COST.md` with full paid API accounting (`$2.00` Gemini across 500 calls, `$0.00` Fireworks, `$0.00` Nous, `$0.00` other paid APIs; `$98.00` remaining of `$100` budget) and the `$0` PyMuPDF Student–Teacher strategy.
- **Verified & launched Fireworks V4.1 Flash RSI (`10–12`):** Confirmed `accounts/fireworks/models/deepseek-v4p1-flash` live via curl (`36` tokens), restarted `table_worker.py`, and triggered `united-tables-pymupdf-10-11-12-162003` (`groups=["10","11","12"]`, `force=false`, `rsi_repair=true`, `model="fireworks:accounts/fireworks/models/deepseek-v4p1-flash"`, `max_usd=5.0`).

## 11. Checkpoint — 2026-12-05 08:31

- **Built `src/chunk_gate.py` (Step 1 automated Python table-detection audit + chunking quality gate):** Pure-stdlib script reading logical tables (`.csv` + `.md` + `layout.json` + `merged/merged.json` + `manual/manual.json` + `duplicate-groups.csv`).
- **Dry-run on Groups `01–12` (`python3 src/chunk_gate.py --groups 01-12`):**
  - `789` PDFs scanned (`35` non-canonical duplicate PDFs skipped / `144` tables)
  - `6,346` logical tables → **`2,968` exact duplicate tables collapsed** (`46.8%`, provenance preserved in `also_in[]`)
  - **`451` quarantined** (`too_small_grid: 298`, `empty_table: 90`, `too_small_text: 33`, `low_density: 28`, `no_context_anchor: 2`)
  - **`3,297` clean chunks accepted** (`p50 = 389` tokens, `p95 = 825` tokens)
  - Outputs: `dedup/chunk-gate-report.json`, `dedup/chunks-ready.jsonl`, `dedup/chunk-gate-quarantine.jsonl`.
- **Wired `ChunkGateWorkflow` into Temporal (`united-tables` queue) + UI:**
  - Added `chunk_gate_groups` activity (`temporal/table_activities.py`), `ChunkGateWorkflow` + `ChunkGateParams` (`temporal/table_workflow.py`), registered in `temporal/table_worker.py`, added `POST /api/chunk-gate` & `GET /api/chunk-gate/{wid}` (`temporal/api.py`), and added the 1-click **Chunk Quality Gate (Temporal, $0)** card to `ui/src/pages/WorkflowsPage.tsx` (defaults to `01-17`, `max_rows=25`).
- **Completed Temporal Chunk Gate run (`united-chunk-gate-01-17-171328`, `$0`):**
  - Groups `01–17`: **`4,178` chunks accepted**, **`3,034` exact duplicate tables collapsed**, **`452` quarantined** (`p50 = 402` / `p95 = 794` tokens) — only 1 additional table quarantined across all 5 newly extracted groups `13–17`.
  - Outputs updated: `dedup/chunk-gate-report.json`, `dedup/chunks-ready.jsonl`, `dedup/chunk-gate-quarantine.jsonl`.
- **Merged PR #29 (`14a6ec8` on `main`):** `https://github.com/dougc333/united/pull/29` (`9f8e31b` + `741c888` merged cleanly, branch `rsi-chunk-gate-fireworks` deleted).

## 12. Checkpoint — 2026-12-05 09:24

- **Added `#/chunks` (Chunk Review) page:**
  - `table-review/server.py`: added `GET /api/chunk-gate-summary`, `GET /api/chunks`, and `GET /api/chunk-quarantine` (paginated, filterable by `group`, `reason`, `q`; `py_compile` verified).
  - `ui/src/pages/ChunksPage.tsx`, `ui/src/components/Navbar.tsx`, `ui/src/App.tsx`: added **Scorecard**, **Ready Chunks**, and **Quarantine Inspector** sub-tabs with inline PDF page preview (`/api/render`).

## 13. Checkpoint — 2026-12-05 17:15

- **Completed `10–12` Fireworks DeepSeek V4.1 Flash Vision RSI:** `581` pages repaired for `+$0.2905` (`dedup/rsi-budget.json`: `1,081` cumulative calls = `500` Gemini `$2.00` + `581` Fireworks `$0.2905` → **`$2.2905` total**).
- **Added full demo & eval suite (uncommitted, ready for PR #30):**
  - `src/resolve_chunks.py` + `ui/src/pages/ResolvedChunksPage.tsx` (`#/resolved`, near-dup table resolution `-17%` chunks)
  - `src/dedup/near_dup_tables.py` + `ui/src/pages/DuplicatesPage.tsx` (5-word shingle scoring across `tables`-only dup groups: `55` `near_dup_shingles`, `21` `partial_overlap`, `41` `tables_only_distinct`)
  - `src/chunk_gate.py` (longest-PDF cluster selection + optional nullable `program`/`state`/`plan_id`/`year`/`scope` routing metadata) + `ui/src/pages/ChunksPage.tsx` (cluster browse drawer, clickable blue `Dups Collapsed` tab, inline quarantine Markdown, colored `Document:`/`Section:` + `Verify JSONL` modal)
  - `src/tier1_eval.py` + `Tier1EvalWorkflow` (`cluster_bm25_routed`: `83.8% @1`, `91.2% @5`, `0.862 MRR`, `0.00% Dup@5`, `0` wrong plans) + `ui/src/pages/BenchmarksPage.tsx` (`#/benchmarks` automated 1-click demo dashboard + 80-query Tier-1 eval inspector).
- **Queued `$0` PyMuPDF full-corpus extraction on Temporal (`united-tables`):**
  - `united-tables-pymupdf-21-24-26-27-28-29-30-033654` (`groups=["21","24","26","27","28","29","30"]`, `force=false`, `rsi_repair=false`)
  - `united-tables-pymupdf-31-32-...-60-033654` (`groups=["31".."60"]`, `force=false`, `rsi_repair=false`).
- **Added near-duplicate resolver (`src/resolve_chunks.py`) & `#/resolved` (Resolved Chunks) page (leaving `#/chunks` untouched for before/after demo):**
  - Ran `python3 src/resolve_chunks.py` over `dedup/chunks-ready.jsonl` (`01–17`): **`4,178` → `3,467` resolved chunks (`-17.0%`)**, **`711` near-duplicate chunks collapsed across `181` clusters**, **`7,211` source links preserved** (`p50 = 397 / p95 = 831` tokens).
  - Example verified: `3309_Pre-Sale/p0010-t0#part1` merged `4` near-duplicate chunks (including `4003v1_Pre-Sale/p0045-t0`), recovered `+3` missing rows, and preserved all `19` source PDFs on one canonical chunk.
  - Added `GET /api/resolved-summary`, `GET /api/resolved-chunks`, `POST /api/resolve-chunks` (`table-review/server.py`) and `ui/src/pages/ResolvedChunksPage.tsx` (`#/resolved`).

  

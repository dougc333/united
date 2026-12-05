# LLM & API Cost Accounting — United PDF Pipeline

**Last Updated:** 2026-12-05  
**Demo Budget Cap:** `$100.00`  
**Total Spend to Date:** **`$2.00`** (`2.0%` of budget; **`$98.00` remaining**)

---

## 1. Total Paid API Cost Accounting (All Providers)

Verified across `dedup/rsi-budget.json`, `dedup/teacher-cache.json`, `dedup/rsi-repair-*.json`, `dedup/rsi-eval-hybrid*.json`, `dedup/box-judge/run-*.json`, and all API callers in `src/` and `temporal/`.

| Provider | Env Var | Endpoint / Code Path | Model(s) | Billable Calls | Rate / Est. Cost | Total Spend (USD) | Notes |
| --- | --- | --- | --- | ---: | --- | ---: | --- |
| **Google Gemini** | `GEMINI_API_KEY` | `src/teacher_repair.py` (`generativelanguage.googleapis.com`) | `gemini-2.5-flash` | **500** | `~$0.0040` / page | **`$2.000`** | 31 gold-eval pages (`$0.124`) + 469 uncertain pages in groups `06–12` (`$1.876`); stopped cleanly at `$2.00` cap. |
| **Fireworks AI** | `FIREWORKS_API_KEY` | `src/teacher_repair.py` (`api.fireworks.ai/inference/v1`) | `accounts/fireworks/models/deepseek-v4p1-flash` *(active default)* | **0** | `$0.30`/1M in, `$0.006`/1M cached, `$1.20`/1M out (`~$0.0005`/page) | **`$0.000`** | Prior `deepseek-v3` (732 errs) & `deepseek-v3p2` (5 errs) returned HTTP `404 NOT_FOUND` before billing; switched to serverless Vision `deepseek-v4p1-flash`. |
| **Nous Research** | `NOUS_API_KEY` | `src/teacher_repair.py` & `src/dedup/box_judge.py` (`inference-api.nousresearch.com/v1`) | Configurable (`nous:<model>`) | **0** | `~$0.0010` / page | **`$0.000`** | Wired as fallback Teacher & live `box_judge` provider; all 4 `dedup/box-judge/run-*.json` runs so far are `$0` mock runs. |
| **PyMuPDF / Docling / Temporal** | *(none)* | Local macOS compute (`src/table/extract.py`, `temporal/`) | `pymupdf==2.2` + `pymupdf-layout==2.2` | 2,525+ PDFs | `$0.00` | **`$0.000`** | Runs 100% locally; no cloud OCR, no OpenAI, no Anthropic, no OpenRouter calls exist in the codebase. |
| **TOTAL** | | | | **500** | | **`$2.000`** | **`$98.00` remaining** under `$100` demo cap. |

### Breakdown of the `$2.00` Gemini Spend (`500` Cached Calls)

1. **135-Page Stratified Gold Benchmark Evals (`31` billable calls = `$0.124`):**
   - `dedup/rsi-eval-hybrid.json` (`--only-failures`): `14` calls (`$0.056`) → lifted Student `v5` from `0.719 F1 / 89.6% exact` to **`0.836 F1 / 93.3% recall / 94.1% exact`**.
   - `dedup/rsi-eval-hybrid-routed.json`: `10` new calls (`$0.040`, cumulative `$0.096`).
   - `dedup/rsi-eval-hybrid-routed-v2.json`: `9` pages, all `9` cache hits (`$0.00`, cumulative `$0.124` after 7 additional cached benchmark pages).
2. **Groups `06–12` First RSI Teacher Repair Pass (`469` billable calls = `$1.876`):**
   - Repaired `469 / 732` uncertain pages (`305` with tables → `388` boxes; `164` confirmed `no_table`; `0` errors) before hitting the `$2.00` circuit breaker.

---

## 2. Zero-Cost Strategy: How We Used PyMuPDF to Eliminate ~85%+ of LLM Spend

Running a vision LLM on all **544,590 pages** (4,429 PDFs) directly would cost **`~$2,178`** on Gemini Flash (`$0.004`/page) or **`~$272`** even on Fireworks DeepSeek V4.1 Flash (`$0.0005`/page). Instead, we built a **Student–Teacher cascade** where local **`$0` PyMuPDF** does the heavy lifting and LLMs only touch genuinely uncertain pages:

### A. Exploit the Corpus Template Power Law (`$0` Structural Analysis)
- Fingerprinting all 4,429 PDFs (`similar_harness_features.json` + `pdf-layouts.json`) revealed a steep power law: across 238 `DocType + Producer + PageSize` families, **3 families cover 80% of all pages, 8 cover 90%, 15 cover 95%, and 50 cover 99%**.
- Improving a single family config (e.g., `configs/families/eoc-702x810.json` for 373 Enrollment Kit PDFs / 19,092 pages) fixes thousands of pages at **`$0`** marginal cost.

### B. Iterate the Local PyMuPDF Student via RSI (`v0 → v5`, `$0` Compute)
- Built a 135-page, 6-template stratified gold benchmark (`dedup/seed-set.json`, `dedup/gold-boxes.json`) with a strict `dev`/`holdout` accept/rollback gate (`src/rsi_eval.py`).
- Upgraded to **`pymupdf==2.2` + `pymupdf-layout==2.2` + `pymupdf4llm==2.2`** and added deterministic `_is_real_table` filters (Tables of Contents dot-leaders, blank form checklists) plus footnote-marker attachment (`src/dedup/boxes.py`) and cross-page table merging (`src/table/merge.py`).
- **Result at `$0`:** Student accuracy jumped from **`0.458 F1 / 85.9% exact` (`v0`)** to **`0.719 F1 / 89.6% exact` (`v5`)**—hitting **100%** on `fillable form` and `scanned`, **96.9% exact (`0.909 F1`, `0 FP`)** on `two-column text` (which is **69.0% of the entire corpus**), and **`0.923` precision** on `single-column text`.

### C. Uncertainty Routing (`page_uncertainty()`) Instead of Whole-Corpus LLM Calls
- During PyMuPDF extraction, `src/table/extract.py` scores every page locally and emits `uncertain_pages` only when layout signals conflict (e.g., dense aligned text or horizontal rules with 0 detected tables, or borderline boxes).
- Confident pages (~83%+ on single-column groups, and higher on two-column groups) are accepted immediately at **`$0`**.

### D. Extract-First (`$0`), Measure Exact Uncertainty, Then Budget LLM Repair
- Temporal workflows (`temporal/table_workflow.py`) separate free PyMuPDF extraction (`rsi_repair: false`) from paid Teacher repair (`rsi_repair: true`).
- For large batches like **Groups `13–30`** (1,731 PDFs / 214,887 pages), running PyMuPDF-only first costs **`$0`** and yields the exact count of `uncertain_pages` on disk before spending a single cent on Fireworks or Nous.

### E. Built-In Cost Guardrails
1. **Persistent Response Cache (`dedup/teacher-cache.json`):** Keyed by `pdf|page|provider:model` so re-runs never pay twice for the same page.
2. **Hard Dollar Circuit Breaker (`dedup/rsi-budget.json` + `--max-usd`):** Halts cleanly before exceeding the configured cap (e.g., stopped groups `06–12` at exactly `$2.00`).
3. **Fail-Fast Error Guard (`temporal/table_activities.py`):** Stops after 5 consecutive API errors with 0 successes so misconfigured models or auth issues fail in seconds without burning retries.

---

## 3. Projected Cost for Upcoming Batches

| Batch | Scope | Uncertain Pages | Fireworks `deepseek-v4p1-flash` (`~$0.0005`/pg) | Nous Research (`~$0.0010`/pg) | Gemini `2.5-flash` (`~$0.0040`/pg) |
| --- | --- | ---: | ---: | ---: | ---: |
| **Groups `10–12`** | 77 PDFs / 3,056 pages | **581** *(exact on disk)* | **`~$0.29`** | `~$0.58` | `~$2.32` |
| **Groups `13–30`** | 1,731 PDFs / 214,887 pages | *~10k–35k (measuring via `$0` PyMuPDF run)* | **`~$5`–`$18`** | `~$10`–`$36` | `~$40`–`$143` |
| **Full Corpus (all 60 groups)** | 4,429 PDFs / 544,590 pages | *~50k–80k est. before template dedup* | **`~$25`–`$40`** | `~$50`–`$80` | `~$200`–`$320` |

*Note: Costs for `13–30` and the full corpus can be cut further by deduplicating identical template pages before calling the Teacher LLM.*

---

## 4. How to Recompute Live Cost Accounting

```bash
python3 -c '
import json
from collections import Counter
from pathlib import Path
b = json.loads(Path("dedup/rsi-budget.json").read_text())
c = json.loads(Path("dedup/teacher-cache.json").read_text())
print("Budget ledger:", b)
print("Cached calls by model:", Counter(k.split("|")[2] for k in c))
'
```

# RSI Plan: Page-Level 4-Root Router & Extraction Pipeline

Self-contained in `/Users/dc/united/rsi/` (zero imports from `../src` or other repos). All source copies, SQLite metadata, JSON configs, and run logs live under `rsi/data/` (gitignored).

```bash
.venv/bin/python core.py selftest    # verify frozen deterministic scorer
(cd ui && npm ci && npm run build)   # build React UI
.venv/bin/python server.py           # UI at http://127.0.0.1:8620
```

---

## 1. Prior Experiment Summary (Tier 1 Native Tables)

### What ran and what worked
- **Frozen dev set:** 24 native-text table pages from 9 PDFs across 2 single-column groups (`G11` summaries of benefits, `G18` drug lists), scored deterministically by `core.py` (exact numbers, exact name cells, ≥98% words, exact row match & order, ≥90% below-table notes).
- **Autonomous dev progression** (24 pages × 3 runs = 72 page-runs per stage):
  - **Baseline:** `17, 17, 20` / 24 (**75.0%**, 6 reasoning cutoffs)
  - **Lesson 2** (`5ad7ad17`, copy names letter-by-letter): `20, 22, 19` / 24 (**84.7%**, +11.1% per page, 95% CI +0.2% to +22.0%, 0 regressions)
  - **Autotune** (`exp-4c8ac9`, autonomous `pipeline.py propose` → `text_layer="words"` + `max_corrections=1`): **`24, 23, 24` / 24 (98.6%**, +11.1% per page, 95% CI +1.0% to +21.3%, 0 regressions, 71/71 finished runs exact, 9/10 cutoffs recovered; $0.33)
- **Held-out set expanded** (`data/cases.json`, 144 cases, `core.py selftest`: 144/144 consistent, 4,659/4,661 planted errors caught):
  - `dev`: 24 pages (9 PDFs, untouched)
  - `test`: 16 → **60** pages (50 unseen `G11`/`G18` PDFs; 1 page = 1.7%)
  - `shift`: 3 → **60** quarantined pages across 10 unseen corpus groups (`G05`, `G10`, `G11`, `G28`, `G32`, `G41`, `G42`, `G48`, `G50`, `G51`)
- **Spend so far:** ~$2.84 of the $5.00 Tier 1 DeepSeek cap (~$2.16 remaining; one-shot `pipeline.py final` not yet run).

### Key lessons learned from Tier 1 + full 60-group corpus audit (4,429 PDFs / 544,590 pages)
1. **24 dev pages is too narrow:** `75.0% → 98.6%` is in-sample on 9 native-text PDFs where `text_layer="words"` reads the same embedded text stream the scorer uses. It proves the RSI loop works mechanically, not corpus-wide generalization.
2. **Static doc-level 60-group clustering fails:** 29.5% of PDFs (1,306 / 4,429) disagree with their 3-page doc-level group when evaluated across all pages (`G05` 0% doc match, `G27` 0% doc match, `G49` placed 42 native-text handbooks inside `scanned`). Real PDFs are mixed-mode page-by-page.
3. **PyMuPDF `find_tables()` is not reliable enough for Tier 2:** On the 38 `shift` pages with precomputed Docling HTML, `find_tables()` missed entire tables (`g05-eoc-089` dropped `Costos del plan`; `g32-uhc-tbl-112` missed a 26-row table), split wrapped rows (`g05-eoc-093`: 15 fake rows for 7 real rows), and segfaulted (`onnxruntime`) on dense pages. **Docling** nailed `g05-eoc-089`, `g05-eoc-093`, and `g32-uhc-tbl-112` at $0 local cost, while PyMuPDF `header-band` caught 2 pages Docling missed (`g51-study-tbl-139`, `g42-form-tbl-127`).
4. **Large JSON files do not scale:** `similar_harness_features.json` (110 MB) and `figure-detection.jsonl` (181 MB) are slow to query and unsafe to update incrementally.
5. **Ultra-dense vector pages must be quarantined early:** 535 pages across 401 PDFs have `drawings > 1,500` (up to 287,510 drawings on bookmarks/newsletters) and must be guarded before calling `cluster_drawings()` or table detectors.

---

## 2. Target Architecture: Page-Level 4-Root Router + Hybrid RSI

### Core principle: Route by page, stitch & split by document
- **Route & extract per page** using multi-label signals across **4 roots** (`No tables`, `Tables`, `Vector`, `Image`) rather than forcing 1 label per PDF across 60 static groups.
- **Keep document identity only for:**
  1. **Cross-page table continuations** (carry column headers from page `N` to `N+1` when both route to `Tables`), and
  2. **Document-disjoint `dev`/`test` splits** (duplicate-cluster aware via `duplicate-groups.csv`, so no PDF or near-duplicate leaks across splits).

### The 4 multi-label page roots (mixed-mode aware)
A single page may carry multiple root flags (e.g., `has_table=1` AND `has_vector_chart=1`). On mixed-mode pages, regions are cropped/masked so each lane processes only its own content:

| Root | Sub-types discovered / handled | Primary extractor | Escalation / RSI target |
|---|---|---|---|
| **1. `No tables` (Prose)** | Single-column prose, multi-column prose | PyMuPDF reading-order text ($0) | Column-order check only |
| **2. `Tables` (Native text)** | Clean ruled/banner grids; dense 6pt formularies w/ footnotes; 2-col / multi-table grids | **Docling** ($0 local) + PyMuPDF text-layer coverage QA | **RSI-tuned DeepSeek** only when Docling fails coverage QA or drops footnotes |
| **3. `Vector` (Drawings)** | Decorative clip art / logos / outlined bookmarks (`drawings > 1,500`); quantitative vector charts (EY, KFF, UHC); vector-drawn tables; flowcharts/diagrams | Fast geometry filter skips decorative art ($0) | **RSI-tuned DeepSeek** for quantitative charts, vector-drawn tables, and diagrams |
| **4. `Image` (Raster / Forms)** | Scanned/no-text pages; fillable/raster forms (widgets/boxes); embedded raster charts; decorative cover photos | Skip pure cover/decorative photos ($0) | **RSI-tuned DeepSeek** (tiled high-DPI OCR for scans, form harness, raster chart harness) |

### 3-Stage Chained Routing Pipeline (Precomputed Stage 1 → `docling-serve` → PyMuPDF QA)
PyMuPDF runs in-process locally (never as a network server) and chains with `docling-serve` through `rsi/data/corpus.db` so every stage is resumable and independently re-runnable:

1. **Stage 1 — Precomputed Local PyMuPDF 3-State Pre-Filter (`~5ms/page`, `$0`, no `find_tables`):**
   - Scans all 4,429 PDFs / 544,590 pages once across local CPU workers, committing raw metrics per PDF into `documents` + `pages` (resumable via `(file_size, mtime_ns)`).
   - Assigns an explicit 3-state `prefilter_state` (recomputable across all 544k pages in ~0.2s via SQL whenever thresholds change, without re-opening PDFs):
     - **`clear_skip`** *(strict fast-exits — never sent to `docling-serve`)*:
       - `clear_prose`: `has_text=1`, `aligned_table_rows=0`, `n_hlines<2`, `n_rect<3`, `n_curve<10`, `n_fills<=1`, `geha_img_count=0`, `widget_count=0`, `caption_cue=0`.
       - `clear_scan`: `word_count<15` and `img_ratio>=0.50` *(routed straight to DeepSeek VLM; `docling-serve` with `do_ocr=false` skips scans)*.
       - `clear_decor`: `cdrawings>1,500`, `word_count<15`, `num_count<3` *(e.g. 287k-drawing bookmarks; quarantined to prevent timeouts)*.
     - **`clear_forward`**: strong table (`aligned_table_rows>=3` or `n_hlines>=2` or `n_rect>=3`), vector/chart (`n_curve>=15` or `n_fills>=3` or `draw_frac>=0.06` or `caption_cue=1`), embedded figure (`geha_img_count>=1` with `has_text=1`), or multi-col numeric (`num_count>=8` across ≥2 columns).
     - **`indecisive`**: everything in the gray zone between `clear_skip` and `clear_forward`. **Always forwarded to `docling-serve`** (unless `cdrawings>1,500` with `num_count>=3`, which routes directly to a safe 120-DPI PNG → DeepSeek VLM) so PyMuPDF indecision never causes a False Negative.
2. **Stage 2 — `docling-serve` Layout + Tables (`$0` local/GPU, 1 pass):**
   - Pulls `prefilter_state IN ('clear_forward', 'indecisive')` page ranges (and ingests the 3,100 existing `table-extraction/docling/*/*/layout.json` files already on disk).
   - Extracts **both** `TableItem` HTML + bboxes **and** `PictureItem` / `Caption` / `Footnote` bboxes in a single `DocLayNet` pass.
3. **Stage 3 — Local PyMuPDF QA & Commit (`~5ms/page`, `$0`):**
   - Clips PyMuPDF text inside each Docling `PictureItem` bbox (`numbers>=3 and labels>=2`) to separate **real quantitative charts** from decorative logos/photos.
   - Compares Docling `TableItem` HTML against PyMuPDF's raw text layer (`num_coverage`, `residual_nums`, missing footnotes).
   - Writes `page_routes`, materialized `document_routes`, `extractions`, and `contradictions` atomically to `corpus.db`.

### Route (`page_routes`) vs. Tool Call (`extractions`) Dispatch
Keep **what is on the page** (`page_routes`) cleanly decoupled from **which extractor executes** (`extractions`) so tools can be upgraded without re-routing 544k pages:

| Page Route *(declarative, `page_routes`)* | Tool Call(s) Executed *(operational, `extractions`)* | Cost |
|---|---|---:|
| `has_vector_decor` / `has_image_photo` only | **0 tool calls** (skip) | $0 |
| `has_prose` only | `pymupdf_text(page)` | $0 |
| `has_table` only | `docling_table(page)` → *only if `num_coverage < 0.95` or missed notes*, escalate to **`deepseek_table(page)`** | $0 *(or ~$0.0045)* |
| `has_vector_chart` only | `deepseek_chart(chart_crop)` *(or authored `figure_spec` if present)* | ~$0.008 |
| `has_image_scan` or `has_form` | `deepseek_tiled_ocr(page)` / `deepseek_form(page)` | ~$0.009 |
| **Mixed-mode** (`has_table` + `has_vector_chart`) | **2 tool calls on cropped regions:** `docling_table(table_box)` + `deepseek_chart(chart_box)` | ~$0.008 |

### What we adapt from existing code (self-contained inside `rsi/router.py`)
Reviewed `/Users/dc/geha/document_ingestion_workflow` and `/Users/dc/united/src/figures/detect_figures.py` before writing code:
- **Adopt:**
  - Multi-label `ScanDecision` + file fingerprint staleness guard (`st_size:st_mtime_ns` + `page_count`).
  - `significant_images()` filter (`area >= 4%`, `w >= 30%`, `h >= 8%` or `>= 100×70 pt`).
  - `detect_figures.py` vector-chart vs. ruled-table filter (`n_curve >= 50 and n_fills >= 3 and draw_frac >= 0.10`).
  - `vector_chart_regions()` quantitative text check (`cluster_drawings()` region with `numbers >= 3 and labels >= 2`) to distinguish real charts from clip art.
  - Auditable `LayoutToolRouter` trace pattern (candidate lanes considered + explicit selection reason).
- **Fix all 6 GEHA router gaps:**
  1. Remove all hardcoded `DEMO_DOCUMENTS` / `family` / filename allowlists → 100% geometry + text features.
  2. Detect `table` pages directly from PDF geometry (aligned multi-column numeric rows, horizontal rules, shaded bands) — no dependence on pre-existing `page.md` and no ONNX `page.find_tables()`.
  3. Add a C-level `len(page.get_cdrawings()) > 1,500` fast guard **before** `cluster_drawings()` so 287k-drawing pages never stall.
  4. Route scanned/image-only pages to **RSI-tuned DeepSeek VLM** (multilingual + preserves `<table>`), never plain-text `tesseract -l eng`.
  5. Add a **Docling-vs-PyMuPDF text-coverage QA gate** to catch Docling drops and missing below-table footnotes.
  6. Persist all per-page decisions and contradiction flags in SQLite (`rsi/data/corpus.db`).

---

## 3. Storage Architecture: SQLite + JSON + Filesystem

| Layer | Location | Contents |
|---|---|---|
| **SQLite (WAL mode)** | `rsi/data/corpus.db` | All 4,429 PDFs / 544,590 pages: per-page geometry metrics, 4-root route decisions, Docling/DeepSeek extraction status, text-coverage QA scores, contradiction flags, human triage tags |
| **Small JSON files** | `rsi/data/*.json` | `cases.json`, `router_gold.json`, `harness.json`, `lessons.json`, `experiments.json`, `reviews.json`, `usage.jsonl`, `phases.json` (<1 MB each, human-readable & diffable) |
| **Filesystem** | `rsi/data/{pdfs,pages,runs,vector-pages,figures}/` | Binary PDFs, rendered PNGs, extracted HTML; SQLite stores only relative paths + SHA-256 |

### Proposed SQLite schema (`rsi/data/corpus.db`)
- **`documents`**: `doc_id` (PK), `rel_path` (UNIQUE), `sha256`, `file_size`, `mtime_ns`, `page_count`, `producer`, `dup_cluster_id`, `is_canonical`, `scanned_at`
- **`pages`** *(Stage 1 precomputed metrics)*: `(doc_id, page_num)` (PK), `width`, `height`, `word_count`, `num_count`, `has_text`, `widget_count`, `img_count`, `img_ratio`, `geha_img_count`, `cdrawings`, `n_rect`, `n_line`, `n_hlines`, `n_curve`, `n_fills`, `draw_frac`, `aligned_table_rows`, `quant_vector_regions`, `caption_cue`, `prefilter_state` (`clear_prose | clear_scan | clear_decor | clear_forward | indecisive`), `prefilter_reason`
- **`page_routes`** *(source of truth — 1 row per page, versioned)*: `(doc_id, page_num, router_version)` (PK), `has_prose`, `has_table`, `has_vector_chart`, `has_vector_decor`, `has_image_scan`, `has_image_photo`, `has_form`, `is_mixed_mode`, `is_quarantined`, `primary_lane`, `reason`, `regions_json`
- **`document_routes`** *(materialized per-document rollup — 1 row per PDF, versioned alongside `page_routes`)*: `(doc_id, router_version)` (PK), `prose_pages`, `table_pages`, `vector_chart_pages`, `vector_decor_pages`, `image_scan_pages`, `image_photo_pages`, `form_pages`, `mixed_mode_pages`, `quarantined_pages`, `table_page_list_json`, `vector_chart_page_list_json`, `image_scan_page_list_json`, `form_page_list_json`, `table_runs_json` *(contiguous multi-page table ranges e.g. `[[12, 95]]` for cross-page header stitching)*, `doc_profile` (`pure_prose | native_tables | mixed_tables_figures | full_scan | mixed_scan | fillable_form | quarantined`), `routed_at`
- **`extractions`** *(operational tool-call log)*: `(doc_id, page_num, engine, version)` (PK), `status`, `html_path`, `table_count`, `picture_count`, `num_coverage`, `word_coverage`, `residual_nums`, `cost_usd`, `seconds`, `created_at`
- **`contradictions`**: `id` (PK), `doc_id`, `page_num`, `signal_type`, `severity`, `detail_json`, `triage_status`, `triaged_at`

Indexes on `pages(prefilter_state, cdrawings)`, `page_routes(primary_lane, is_quarantined)`, `page_routes(has_table, has_vector_chart, has_image_scan)`, `document_routes(doc_profile, router_version)`, and `contradictions(signal_type, triage_status)` keep both page-level and document-level queries under ~5 ms across all 544k pages.

---

## 4. Measuring & Fixing Incorrect Routing Decisions

Routing accuracy is measured **separately from extraction accuracy** using two mechanisms:

### A. Frozen multi-label Router Gold Set (`rsi/data/router_gold.json`)
- **~150–200 hand-verified pages** stratified across pure prose, native tables (bordered, borderless/banner, 2-col, dense PDL), quantitative charts (EY, KFF, UHC), decorative ultra-dense vectors, scanned pages, fillable forms, and mixed-mode pages (document-disjoint `router_dev` vs. `router_test`).
  - Existing `table-extraction/figure-page-reviews.json` (200 unverified Claude contact-sheet preloads) and `table-page-reviews.json` (35 reviews) can seed candidate sampling, with human verification in the UI before freezing.
- **Asymmetric target metrics per root:**
  - **Recall ≥ 98%** (primary gate — a False Negative silently loses a real table or chart).
  - **Precision ≥ 85–90%** (False Positives are cheap and caught downstream).

### B. Six zero-cost automated contradiction signals (logged to SQLite `contradictions`)
1. **`possible_missed_table` (`No tables` → `Tables`):** ≥4 horizontally aligned rows with repeated column X-starts and `$`/`%`/numeric tokens.
2. **`possible_fake_table` (`Tables` → `No tables`):** Docling returns 0 tables, `cols < 2`, `empty_cell_ratio > 0.6`, or median cell length > 200 chars (boxed prose).
3. **`decorative_vector_fp` (`Vector` → `Skip`):** Vector cluster has `<3` numbers or `<2` text labels, or VLM returns `"no quantitative figure"`.
4. **`possible_missed_chart` (`No tables`/`Tables` → `Vector`):** Page has `Figure`/`Exhibit`/`Chart` caption cue or `n_curve >= 20` + `>= 3` fills + `%` tokens.
5. **`native_no_text_mismatch` (`Native` → `Image`):** `word_count < 15` with `img_ratio > 0.50`, or `cdrawings > 1,500` with `word_count < 15` (outlined glyphs).
6. **`mixed_mode_residual_nums` (single lane → multi-lane):** After Docling extracts tables, `>= 5` page numbers remain outside extracted tables inside a vector cluster or raster image.

Every contradiction surfaces in a dedicated UI triage queue so routing drift is fixed systematically without manually inspecting 544k pages.

---

## 5. Closed-Ended Error-Driven Sub-Clustering & RSI Loop

Once pages are cleanly routed into the 4 roots, extraction improves via a **closed-ended hierarchical RSI loop**:

1. **Score open clusters** on verified keys (Docling + PyMuPDF coverage consensus for native tables; human-verified gold keys for scans, forms, and figures).
   - If cluster error `<= ε` (2%) → **Converged (close)**.
   - If cluster support `< M_min` (25 unique canonical PDFs) → **Terminal (escalate tail to VLM)**.
2. **Try fixing the shared parent harness/spec first** (`pipeline.py propose` → paired test on document-disjoint `dev`).
3. **Sub-cluster only when the parent plateaus:** Compare failing vs. passing pages on **observable structural features only** (`page_size`, `col_count`, ruling style, shaded banner, drawing density, font size — never filename regexes or test labels).
4. **Unseen-PDF acceptance gate:** Keep split `C → (C_a, C_b)` only if child harnesses beat the parent on **held-out unseen PDFs** by `>= Δ_min` (3% error reduction, 95% CI > 0, 0 regressions).
5. **Granularity discipline:**
   - **Local / Docling / spec layer:** Fine-grained structural families (~10–15 specs, $0 inference).
   - **DeepSeek VLM layer:** Coarse macro harnesses (**~4–6 total**: native simple, native complex/Docling-escalation, scanned tiled OCR, fillable forms, quantitative charts/figures) to avoid overfitting and keep R&D spend bounded.

---

## 6. Execution Phases, Gates & Budget

Stop after each phase, report metrics, and proceed only on explicit approval. **No paid API call runs without user approval.**

| Phase | Deliverable | API Cost | Exit Gate |
|---|---|---:|---|
| **R0. SQLite + `rsi/router.py` (Stage 1 Precompute)** *(next)* | Create `rsi/data/corpus.db` (all 6 tables including `page_routes` + `document_routes`) and self-contained `rsi/router.py`; precompute Stage 1 PyMuPDF metrics & 3-state `prefilter_state` across PDFs + ingest `duplicate-groups.csv` and existing 3,100 Docling `layout.json` files | **$0** | Schema & unit tests pass; 535 ultra-dense vector pages guarded cleanly; `<5ms` page & doc queries |
| **R1. Router Gold Set & Calibration** | Build & verify `rsi/data/router_gold.json` (~150–200 pages) in a UI Router tab; audit 1% of `clear_skip` pages against Docling; tune thresholds on `router_dev` and score once on `router_test` | **$0** | **Recall ≥ 98%** (`clear_skip` FN rate `< 1%`), **Precision ≥ 85%** per root on unseen PDFs |
| **R2. `docling-serve` (Tables + Pictures) + Coverage QA** | Run `docling-serve` (`page_range`) on `prefilter_state IN ('clear_forward', 'indecisive')` sample (including remaining 22 `shift` pages), saving both `TableItem` HTML and `PictureItem` boxes; run Stage 3 PyMuPDF QA (`num_coverage`, `residual_nums`, chart-vs-logo clip check) into `corpus.db`; add `PyMuPDF \| Docling` key toggle in UI | **$0** | Clean verified `SHIFT` keys + exact measurement of Docling's real fail tail |
| **R3. Tier 1 Close-Out (`pipeline.py final`)** | One-shot evaluation (`original` vs. `tuned`) on clean 60 `test` + clean `shift` pages | **~$1.00** *(within current $5 cap)* | Honest out-of-sample Tier 1 `test` & `shift` pass rates logged |
| **R4. Targeted DeepSeek RSI Lanes** | Run `pipeline.py` (1-run `temp=0` screening + 2nd-run confirm on winners, 60–120 unique PDFs per lane) on: (a) Docling-escalation tables, (b) Tier 3 scanned/forms, (c) Tier 4 figures (EY, KFF, UHC) | **~$30–$45 R&D** *(recommended $50 cap)* | Each active lane beats baseline on unseen held-out PDFs with 95% CI > 0 and 0 regressions |

### Full-corpus production projection (4,429 PDFs / 544,590 pages)
- ~460k prose pages → PyMuPDF (**$0**)
- ~62k clean native table pages (85–90%) → Docling passing text-coverage QA (**$0**)
- ~8.6k Docling-escalation table pages + ~7.5k scanned/form pages + ~6.4k figure/mixed pages → RSI-tuned DeepSeek (**~$160 total**, >93% cheaper than running VLM across all pages).

### Frozen invariants (never modified by RSI)
- `core.score()` deterministic grading rules remain frozen.
- `dev` / `test` splits are always document-disjoint and duplicate-cluster aware.
- Every DeepSeek call is logged to `data/usage.jsonl` with explicit `kind` and budget cap enforcement.

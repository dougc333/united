# Multi-Agent Architecture Plan: Parsing 4,429 UHC PDFs with Minimal LLM Calls

**Target Corpus:** `/Users/dc/united/pdfs/` (`4,429` PDFs / `544,590` raw pages → `4,327` canonical PDFs / `452,317` unique canonical pages in `rsi/data/corpus.db`)  
**Design Goal:** Process the entire corpus into structured SQL tables, clean HTML/CSV/Markdown tables, and deduplicated RAG chunks using existing `pymupdf`, `docling`, `temporal`, and `united/pipelines/` components while **eliminating >99.4% of potential LLM/VLM API calls**.

---

## 1. Core Architectural Principle: Deterministic-First Escalation

A naive LLM-first multi-agent pipeline over `544,590` pages would require `500K+` VLM calls (`$1,000–$5,000+`, days of rate-limited API traffic, and high hallucination risk on dense numeric tables).

This architecture flips the default: **every page starts on a `$0` deterministic path (PyMuPDF or Docling), and LLM/VLM agents are strictly bounded exception handlers** triggered only when a deterministic QA gate fails or a page is genuinely visual (raster scan or quantitative chart).

### Funnel from Raw Corpus to Minimal LLM Calls

| Stage / Filter | Pages Entering | Pages Resolved at `$0` | Pages Escalated to LLM/VLM | Mechanism in `/Users/dc/united` |
| :--- | ---: | ---: | ---: | :--- |
| **0. Raw Corpus** | 544,590 | — | — | `4,429` PDFs under `pdfs/` |
| **1. D1 + D2 Dedup & Blank Filter** | 544,590 | 92,273 skipped (`16.94%`) | 0 | `src/dedup/page_dedup.py`, `step1_united` → `rsi/data/corpus.db` |
| **2. Provider Directories** | 359,490 *(360,954 w/ dental/rx)* | 359,490 (`100%`) | 0 | `united/pipelines/providers.py` (PyMuPDF 1/2/3-col gutter parser → SQL) |
| **3. Prose & Ignored Pages** | 16,376 | 16,376 (`100%`) | 0 | `united/pipelines/prose.py` + `route_page.py` (`747` blank forms & `446` vector bombs skipped) |
| **4. Native Tables** | 66,462 | ~65,800 (`~99%`) | ~660 (`~1%` QA fail tail) | `table-extraction/docling/` (`13,869` cached) + GPU `docling-serve` + `tables.py` QA gate |
| **5. Quantitative Figures (`kff_ey_figures`)** | 9,452 candidates | ~8,380 filtered out | ~1,072 confirmed charts | Deterministic chart gate + `united/data.py::crop_page_region` + `figures.py` |
| **6. Raster Scans (`raster_scans`)** | 537 | 0 | 537 (`100%`) | `united/pipelines/scans.py` (1-shot VLM → HTML) |
| **Total Unique Pages Processed** | **452,317** | **~450,048 (`99.50%`)** | **~2,269 (`0.50%`)** | **~2,500–3,200 total API calls** (incl. bounded figure retries) |

---

## 2. Multi-Agent System Topology

The system is organized into **four tiers** of specialized agents communicating exclusively through durable state (`rsi/data/corpus.db`, Temporal task queues, and content-addressed artifact caches). No agent calls another agent's internals directly; all extraction agents invoke the pure stateless functions behind `united/adapters.py`.

```mermaid
flowchart TD
    Sup["1. Supervisor / Orchestrator Agent<br/>(Temporal Workflows + Budget & Quarantine Control)"]

    subgraph Tier1["Tier 1: Zero-LLM Ingest & Triage ($0 CPU)"]
        Dedup["2. Ingest & Dedup Agent<br/>page_dedup.py + step1_united"]
        Router["3. Geometry Triage Agent<br/>route_page.py + src/dedup/router.py"]
    end

    subgraph Tier2["Tier 2: Zero-LLM Specialist Workers ($0 CPU / Ephemeral GPU)"]
        Prov["4a. Provider Directory Agent<br/>providers.py (PyMuPDF -> SQL)"]
        Prose["4b. Prose Chunker Agent<br/>prose.py (PyMuPDF -> Chunks)"]
        Docling["4c. Docling Table & Stitch Agent<br/>extract.py + RunPod GPU + merge.py"]
        Ignore["Skip / Ignore Sink<br/>(Blank Forms, Covers, Vector Bombs)"]
    end

    subgraph Tier3["Tier 3: Deterministic QA & Gatekeeper ($0 CPU)"]
        QA["5. Table QA & Figure Gate Agent<br/>tables.py audit + footnote.py + chart filter"]
    end

    subgraph Tier4["Tier 4: Bounded LLM/VLM Exception Agents (Budget-Capped)"]
        TblFix["6a. Table Repair Agent<br/>tables.py --with-lm (~660 pages)"]
        ScanVLM["6b. Raster Scan Agent<br/>scans.py (537 pages)"]
        FigVLM["6c. Quantitative Figure Agent<br/>figures.py 3-turn loop (~1,072 charts)"]
    end

    subgraph Tier5["Tier 5: Post-Stitch Dedup & Indexing ($0 CPU)"]
        Idx["7. D3 Dedup & Indexer Agent<br/>bm25.py::deduplicate_chunks + SQL/Vector Sinks"]
    end

    Sup --> Dedup --> Router
    Router -->|"79.5%"| Prov --> Idx
    Router -->|"3.6%"| Prose --> Idx
    Router -->|"ignore"| Ignore
    Router -->|"14.7%"| Docling --> QA
    Router -->|"2.1% cand."| QA
    Router -->|"0.12%"| ScanVLM --> Idx

    QA -->|"~99% pass ($0)"| Idx
    QA -->|"~1% table QA fail"| TblFix --> QA
    QA -->|"~1,072 confirmed charts"| FigVLM --> Idx
    Sup -.->|"Budget / Quarantine / Retry"| Tier2
    Sup -.->|"UNITED_BUDGET_USD Gate"| Tier4
```

---

## 3. Agent Roster, Responsibilities & Contracts

### Agent 1: Supervisor / Orchestrator Agent (Control Plane)
- **Backing Infrastructure:** Local Temporal server (`temporal-server/start.sh`, gRPC `:7243`, UI `:8243`), extending `temporal/step1_united_workflow.py` and `temporal/gpu_workflow.py`, plus the dashboard API (`temporal/api.py` on `:8780`).
- **Core Responsibilities:**
  - Maintains the canonical page state machine in `rsi/data/corpus.db`:  
    `PENDING → DEDUPED → ROUTED → EXTRACTING → QA_CHECK → [ESCALATED_VLM] → VERIFIED → INDEXED | QUARANTINED`.
  - Dispatches work across isolated Temporal task queues so slow GPU or rate-limited VLM jobs never block fast PyMuPDF CPU workers:
    - `united-step1`: Dedup & geometry scan (`PARALLEL = 8`).
    - `united-cpu`: PyMuPDF prose, provider directory, QA, table merging, and D3 indexing.
    - `united-docling-gpu`: Ephemeral RunPod L4/A10G `docling-serve` batch jobs (`RunPodJobWorkflow` with hard `max_usd`, `max_hours`, and `stall_minutes` auto-termination).
    - `united-vlm-tail`: Rate-limited, budget-capped LLM/VLM exception workers.
  - **Quarantine & Timeout Management:** Integrates `src/quarantine.py` (`quarantine.json`, `pdf-timeouts.json`). Any PDF that exceeds its timeout or triggers OOM/crash is automatically moved to page-range chunking or `quarantine.split_pdf()` (`quarantine/<stem>/page-NNNN.pdf`) instead of stalling a batch.
  - **Global Spend Governance:** Enforces `UNITED_BUDGET_USD` (`united/llm.py`) and pauses the `united-vlm-tail` queue via Temporal workflow signal (`pause` / `resume`) on `BudgetExceeded`, requiring explicit operator approval to raise the cap.

### Agent 2: Ingest & Dedup Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `src/dedup/page_dedup.py`, `temporal/step1_united_activities.py::step1_ensure_page_dedup` & `step1_sync_dedup`.
- **Responsibilities:**
  - Incrementally hashes all `.pdf`/`.PDF` files under `pdfs/`.
  - **D1 (Whole-Document Dedup):** Collapses identical ordered `body_hash` sequences (`102` duplicate crawl-path PDFs skipped; `dup_cluster_id` preserves provenance).
  - **D2 (Page-Level Dedup):** Computes `exact_hash` and `body_hash` (stripping top/bottom `8%` margins so boilerplate pages with different page numbers/footers still dedup). Image-only pages are hashed via a 36-DPI grayscale raster (`img:<blake2b>`) so distinct scans never collide.
  - Respects manual `Disapproved` overrides in `dedup/exact_page_reviews.json`.
  - **Output:** Stream of `452,317` unique canonical pages (`is_canonical_page = 1`) with `page_occurrences` mapping every `(doc_id, page_num) → dedup_key`.

### Agent 3: Geometry Triage & Routing Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `united/pipelines/route_page.py`, `src/dedup/router.py`, `united/data.py::load_page_features`.
- **Responsibilities:**
  - Extracts rotation-corrected PyMuPDF geometry features (`word_count`, `num_count`, `widget_count`, `img_count`, `img_ratio`, `geha_img_count`, `cdrawings`, `n_rect`, `n_hlines`, `n_curve`, `n_fills`, `draw_frac`, `aligned_table_rows`, `col_peaks`, `form_cue`, `caption_cue`).
  - Applies deterministic safety guards:
    - Flags `446` vector-bomb pages (`cdrawings > 1500`) so Docling/vector parsers don't hang.
    - Applies `page.rotation_matrix` to `168` rotated pages.
    - Routes `747` blank/fillable forms (`is_blank_form`) and low-text decorative covers to `ignore`.
  - Emits one of 6 mutually exclusive `RouteCategory` lanes (`provider_directory`, `native_tables`, `prose`, `kff_ey_figures`, `raster_scans`, `ignore`) plus multi-label flags (`has_kff_ey_figure`, `is_blank_form`).

### Agent 4a: Provider Directory Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `united/pipelines/providers.py`.
- **Scope:** `359,490`–`360,954` unique pages across `300`–`310` directory PDFs (`~79.5%–79.8%` of the entire unique corpus).
- **Responsibilities:**
  - Detects 3-column (UHC standard `[0.362, 0.660]`), 2-column (`[0.50]`), or 1-column vertical gutters, trims full-width footer legends, and parses provider records (`provider_name`, `npi`, `specialty`, `phone`, `address`, `city`, `state`, `zip_code`, `accepting_new`, `languages`) directly into a structured SQLite/Postgres `providers` table.
  - **Special Handling for Mega-PDFs:** Processes the 8 quarantined multi-thousand-page directories (`CO-PRIME`, `CO-RAE`, `TX-CHIP`, `NY-Medicaid`, etc. in `quarantine.json`) in streaming 100-page PyMuPDF windows so memory stays flat and Docling is **never** invoked on them.

### Agent 4b: Prose Extraction Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `united/pipelines/prose.py`.
- **Scope:** `~15,629` unique non-form prose pages (`16,376` `prose_or_skip` minus `747` blank forms).
- **Responsibilities:**
  - Performs margin trimming (`8%` top/bottom), 1- vs 2-column gutter detection, and reading-order paragraph reconstruction.
  - Emits `ChunkRecord`s (`max_words = 260`) with reflow-safe 96-bit BLAKE2b `p:<hash>` identifiers ready for D3 deduplication.

### Agent 4c: Docling Table Extraction & Stitching Agent (`$0` LLM Calls; Local Cache + Ephemeral GPU)
- **Existing Code:** `united/data.py::load_precomputed_docling_tables`, `src/table/extract.py`, `src/table/merge.py`, `src/dedup/footnote.py`, `temporal/gpu_workflow.py`.
- **Scope:** `66,462` unique `native_tables` pages across `3,114` canonical PDFs.
- **Responsibilities:**
  1. **Cache-First Reuse (`$0` compute):** Checks `table-extraction/docling/` and `corpus.db.docling_runs` first. Reuses all `13,869` already-extracted table pages (validating provenance via `extractor_info` code/config SHA).
  2. **Targeted GPU Batching:** Extracts only the remaining `~52,593` unparsed `native_tables` unique pages. Instead of sending whole PDFs (which wastes GPU time on prose/cover/duplicate pages), slices only the required canonical table pages into compact page-bundles and dispatches them to `docling-serve` running on ephemeral RunPod L4 GPUs managed by `RunPodJobWorkflow`.
  3. **Footnote Extension & Cross-Page Stitching:**
     - Attaches below-bbox footnotes (`_capture_below_bbox_footnotes` + `src/dedup/footnote.py`) in accordance with `tabledetect.md` Rule 2 (one box per table including footnote, excluding QR codes/logos).
     - Runs `src/table/merge.py` across consecutive pages of each canonical PDF to stitch multi-page tables (`BOTTOM=0.80`, `TOP=0.20`, `TOL=0.06`, matching column counts) and drop repeated multi-row headers (`repeated_header_rows`).

### Agent 5: Deterministic QA & Gatekeeper Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `united/pipelines/tables.py` (`strip_table_wrappers`, `_audit_single_table`), `tabledetect.md` defect taxonomy, `configs/families/` & `configs/templates/`.
- **Responsibilities:**
  - **Table Normalization (`$0`):**
    - Strips `<div class="table-context">` wrappers.
    - Reclassifies false-positive 1-column or boxed-prose tables (`max_cols < 2` or `median_cell_len > 200`) into `prose` `ChunkRecord`s without calling any LLM.
  - **Table QA Audit (`$0`):** Checks every extracted table for:
    1. `empty_table_html` / `docling_zero_tables`
    2. `garbled_glyph_encoding` (`\ufffd` or `GLYPH<...>`)
    3. `low_bbox_num_recall` (inside-bbox unique numeric token recall `< 0.95` vs PyMuPDF words)
    4. `cross_row_bleed` (`_ORPHAN_BLEED_RE` detecting wrapped dollar/limit fragments bleeding into the next row)
    5. `orphan_split_row` (blank/parenthesized first cell with dollar amounts in trailing cells)
  - **Template-Level Failure Clustering (Key LLM-Minimization Lever):**
    - Before dispatching QA failures to the Table Repair VLM Agent, groups failures by `(doc_family, defect_type)` (using `configs/families/` and `configs/templates/`).
    - If `≥ 10` pages from the same document family share a systematic deterministic defect (e.g., same-size footnotes in SafeTrip pre-sale PDFs noted in `tabledetect.md`), flags a **Rule/Template Patch Alert** for human review rather than spending VLM calls repairing the same bug across dozens of PDFs.
  - **Figure Candidate Gate (`$0`):**
    - Narrows the `9,452` `kff_ey_figures` candidate pages down to the `~1,072` high-confidence quantitative charts (`~154` PDFs) using deterministic geometry thresholds (non-decorative vector curve clusters + numeric axis/percentage labels + caption cues + deduplicating identical chart images across PDFs via perceptual/raster hash).

### Agent 6a: Table Repair Agent (Bounded VLM Escalation)
- **Existing Code:** `united/pipelines/tables.py::extract_tables(..., lm=...)`, `united/llm.py`.
- **Trigger:** Strictly invoked on `native_tables` pages that fail Agent 5's deterministic QA gate (`~1%` tail, estimated `~500–700` pages).
- **Execution Protocol:**
  - Sends 1-shot multimodal prompt (`REPAIR_SYSTEM_PROMPT` + page/table crop PNG + top 900 positioned PyMuPDF `(x0, y0) word` coordinates).
  - **Tiered Model Escalation:**
    - *Attempt 1 (Default):* `qwen/qwen2.5-vl-72b-instruct` (`$0.40/$0.40` per 1M tokens) or `google/gemini-2.5-flash` (`$0.30/$2.50`).
    - *Re-Verification:* Output is fed back into Agent 5's `$0` `_audit_single_table` numeric recall & row-bleed check.
    - *Attempt 2 (Escalation only if Attempt 1 fails QA or raises `OutputTruncated`):* Retry with `google/gemini-2.5-pro` (`teacher`) or split tall tables horizontally into two crops with increased `max_tokens`. Hard cap: **max 2 VLM calls per failed table**, then route to human review queue.

### Agent 6b: Raster Scan Transcription Agent (Bounded 1-Shot VLM)
- **Existing Code:** `united/pipelines/scans.py::extract_scan`.
- **Trigger:** Strictly invoked on the `537` unique `raster_scans` pages (`0.12%` of corpus).
- **Execution Protocol:**
  - Renders page PNG at 150–180 DPI (sufficient for crisp OCR while minimizing vision tile tokens).
  - 1-shot VLM call (`SCAN_SYSTEM_PROMPT`) using `qwen/qwen2.5-vl-72b-instruct` (or `google/gemini-2.5-flash`).
  - If `OutputTruncated` occurs (dense multi-column scan), retries once with `max_tokens = 8192`.
  - Runs a `$0` sanity check (non-empty HTML, valid tags, no repetitive hallucination loops) before indexing.

### Agent 6c: Quantitative Figure Agent (Bounded 3-Turn Verification Loop)
- **Existing Code:** `united/pipelines/figures.py::extract_figure`, `united/data.py::crop_page_region`.
- **Trigger:** Strictly invoked on the gated `~1,072` confirmed quantitative charts (pie charts, histograms, bar/line charts).
- **Execution Protocol:**
  - Crops the exact chart bounding box at 180 DPI via `crop_page_region()` — **never sends the full page PNG** — cutting vision input tokens by `60–80%` and extracting ground-truth `expected_tokens` (printed numbers, `%`, `$`) directly from PyMuPDF words inside the crop.
  - Deduplicates identical chart crops across the corpus by crop PNG hash before calling the VLM.
  - Runs `figures.py`'s bounded verification loop (`ATTEMPT_BUDGET = 3`):
    - Generates self-contained HTML `<table>`.
    - Deterministically verifies: valid `<table>`/`<tr>`, 100% presence of `expected_tokens` (exact `%` and `$` preservation), and non-empty `render_png` check.
    - Feeds only exact missing tokens back into the next turn. If Turn 2 fails, escalates Turn 3 to `teacher` (`google/gemini-2.5-pro`); if Turn 3 fails, logs to human review queue rather than looping further.

### Agent 7: Post-Stitch Deduplication, Provenance & Indexing Agent (`$0`, 0 LLM Calls)
- **Existing Code:** `united/pipelines/bm25.py::deduplicate_chunks` & `BM25Index`.
- **Responsibilities:**
  - **D3 Post-Stitch Deduplication:** Collapses reflowed duplicate prose chunks (`p:<hash>`) and tables (`t:<hash>`) across page/document boundaries, merging all source `doc_ids[]` so Lucene IDF is undistorted and Top-K retrieval never returns boilerplate clones.
  - **Multi-Sink Materialization:**
    1. **Relational SQL Store (`providers` table):** Structured directory rows from Agent 4a (queryable by NPI, specialty, ZIP, language, accepting_new — no RAG needed).
    2. **Structured Table Store (`table-extraction/` + SQLite/Parquet):** Merged multi-page HTML/CSV/Markdown tables with headings and footnotes preserved.
    3. **Hybrid RAG Index (`BM25Index` + Vector DB):** Deduplicated prose, table, figure, and scan `ChunkRecord`s with full `(doc_id, page_num, dedup_key)` provenance.

---

## 4. LLM Call Minimization Playbook (9 Concrete Levers)

| # | Lever | Where Enforced | Impact on LLM Calls / Cost |
| :--- | :--- | :--- | :--- |
| **1** | **D1 + D2 Dedup Before Parsing** | Agent 2 (`page_dedup.py`) | Eliminates `102` duplicate PDFs + `92,273` duplicate/blank pages (`-16.94%`) |
| **2** | **Provider Directory SQL Fast-Path** | Agent 3 + Agent 4a (`providers.py`) | Eliminates `360,954` pages (`-79.8%` of unique pages) from both Docling & LLMs |
| **3** | **Ignore-Lane Filtering** | Agent 3 (`route_page.py`) | Eliminates `747` blank forms, `446` vector bombs, and decorative covers |
| **4** | **PyMuPDF Prose Fast-Path** | Agent 4b (`prose.py`) | Eliminates `~15,629` prose pages from Docling & LLMs |
| **5** | **Precomputed Docling Reuse + GPU Primary** | Agent 4c (`extract.py`) | Reuses `13,869` cached table pages; processes `~52,593` via `$0`-API GPU Docling |
| **6** | **Deterministic Table QA Gate** | Agent 5 (`tables.py`) | Passes `~99%` of Docling tables at `$0`; escalates only `~1%` failing tail |
| **7** | **Template-Cluster Circuit Breaker** | Agent 5 (`configs/families/`) | Prevents burning VLM calls on systemic family-wide bugs; fixes deterministic rule once |
| **8** | **Chart Gate + Tight BBox Cropping + Crop Hash Dedup** | Agent 5 + Agent 6c (`crop_page_region`) | Cuts `9,452` figure candidates → `~1,072` charts; cuts vision tokens `60–80%` per chart |
| **9** | **Content-Addressed Disk Cache + Model Tiering + Hard Cap** | `united/llm.py` (`.lm_cache/`, `UNITED_BUDGET_USD`) | Re-runs cost `$0`; cheap VLM first (`qwen2.5-vl-72b` / `gemini-2.5-flash`), `gemini-2.5-pro` only on retry; hard USD stop |

---

## 5. Estimated Volume & Cost Budget (Full 4,429-PDF Corpus)

Using current pricing in `united/llm.py` (`qwen2.5-vl-72b-instruct` at `$0.40/$0.40` per 1M tokens; `gemini-2.5-flash` at `$0.30/$2.50`; `gemini-2.5-pro` at `$1.25/$10.00`):

| Workload | Pages / Items | Expected API Calls | Primary Engine / Model | Estimated Cost |
| :--- | ---: | ---: | :--- | ---: |
| Dedup + Routing + Providers + Prose + QA + D3 Index | 452,317 pages | **0** | Local CPU (PyMuPDF + SQLite) | **\$0.00** |
| Docling Tables (13,869 cached + ~52,593 new) | 66,462 pages | **0** | RunPod L4 `docling-serve` (~12–20 GPU-hrs @ `~$0.40–$0.60/hr`) | **\$6–\$12** *(GPU)* |
| Raster Scans (`scans.py`) | 537 pages | ~550 *(1-shot + ~2% truncation retry)* | `qwen2.5-vl-72b-instruct` / `gemini-2.5-flash` | **\$2–\$4** |
| Table QA-Failed Tail (`tables.py --with-lm`) | ~660 pages (`~1%`) | ~750 *(1-shot + ~15% tier-2 escalation)* | `qwen2.5-vl-72b-instruct` → `gemini-2.5-pro` | **\$3–\$8** |
| Quantitative Figures (`figures.py`) | ~1,072 crops | ~1,500 *(avg ~1.4 turns/chart, cap 3)* | `qwen2.5-vl-72b-instruct` → `gemini-2.5-pro` | **\$5–\$12** |
| **Total End-to-End** | **544,590 raw pages** | **~2,800 calls (`0.51%` of raw pages)** | **Hybrid PyMuPDF + Docling + Tiered VLM** | **~\$16–\$36 total** |

---

## 6. Reliability, Failure Modes & Guardrails

1. **Idempotency & Resumability:**
   - Every Temporal activity is idempotent and keyed on `(dedup_key, pipeline_version, code_sha)`.
   - Every LLM reply is atomically cached in `.lm_cache/replies/<sha[:2]>/<sha>.json`; interrupted runs resume with `$0` replay cost.
2. **Truncation Safety (`OutputTruncated`):**
   - `united/llm.py` logs cost to `.lm_cache/ledger.jsonl` on `finish_reason == "length"` and refuses to cache truncated output.
   - Agents 6a/6b/6c catch `OutputTruncated`, increase `max_tokens` (or split tall tables into 2 crops), and cap retries at 1–2 attempts.
3. **PDF Poison-Pill Isolation:**
   - Vector bombs (`cdrawings > 1500`) are bypassed at triage.
   - Hanging PDFs hit `pdf-timeouts.json` limits, are logged to `quarantine.json`, and split into single-page PDFs via `src/quarantine.py split` so 1 corrupt page cannot fail a 500-page document.
4. **GPU Spend Guardrails:**
   - `RunPodJobWorkflow` enforces `max_usd`, `max_hours`, `start_timeout_minutes`, and `stall_minutes`, with an `asyncio.shield` `finally` block guaranteeing `runpod_terminate` even on workflow cancellation.
5. **Zero-Cost Testing & Regression Gate:**
   - All agent orchestration and QA logic is validated first with `ScriptedLM` (`tests/test_pipelines.py`) at `$0`.
   - Any change to table/footnote detection must pass the human-confirmed gold box gate in `tabledetect.md` (strictly improving or holding score with zero regressions).

---

## 7. Phased Rollout Plan

| Phase | Objective | Agents Active | Exit Gate / Verification |
| :--- | :--- | :--- | :--- |
| **Phase 1 (Complete)** | Corpus dedup & 5-category geometry routing | Agents 1, 2, 3 | `452,317` unique pages routed in `rsi/data/corpus.db` (`0` unscanned) |
| **Phase 2 (`$0` CPU Batch)** | Extract all Provider Directories (`~361K` pages) to SQL and all clean Prose (`~15.6K` pages) to chunks | Agents 1, 4a, 4b, 7 | SQL row counts & NPI/phone validity checks; `0` LLM calls; `8` quarantined mega-directories streamed cleanly |
| **Phase 3 (`$0`-API Docling + QA)** | Run `docling-serve` on remaining `~52.6K` unique `native_tables` pages via `RunPodJobWorkflow`; run `merge.py` + Agent 5 QA gate | Agents 1, 4c, 5 | All `66,462` table pages audited; exact QA-failure manifest + family-level defect clusters generated |
| **Phase 4 (Rule Patching)** | Inspect top recurring family defects from Phase 3 (e.g., same-size footnotes) and patch deterministic rules/templates | Human + Agent 5 | Re-run Agent 5 QA at `$0`; confirm QA-failure tail shrinks to `~1%` before unlocking any paid VLM budget |
| **Phase 5 (Gated VLM Tail)** | Set explicit `UNITED_BUDGET_USD`; run Agent 6b (`537` scans), Agent 6a (`~1%` failed tables), and Agent 6c (`~1,072` gated figure crops) | Agents 1, 5, 6a, 6b, 6c | `bin/py -m united.llm` confirms spend within budget; QA pass rate verified; unresolved items routed to human review UI (`:8780`) |
| **Phase 6 (D3 Index & Eval)** | Run `deduplicate_chunks()` across all prose, table, figure, and scan outputs; build `BM25Index` + vector store | Agent 7 | Zero duplicate boilerplate clones in Top-K retrieval; full `(doc_id, page_num)` provenance verified |

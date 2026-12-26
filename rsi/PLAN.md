# United Health Group Corpus — Stateless `united/pipelines/` Plan

Pure, stateless extraction pipelines in `/Users/dc/united/united/pipelines/` modeled directly on `/Users/dc/assignment1-harness/cs329z_hw1/pipelines/` (**without** Bronze/Silver/Gold promotion criteria), paired with United's repeatable local Temporal server (`/Users/dc/united/temporal-server/`).

```bash
# 1. Inspect any real corpus PDF page at $0 (0 LM calls unless --with-lm or scan)
bin/py -m united.show route ID-IMPlus-Provider-Directory-EN.pdf 25
bin/py -m united.show providers ID-IMPlus-Provider-Directory-EN.pdf 25
bin/py -m united.show prose Dietary_Guidelines_for_Americans_2020-2025.pdf 15
bin/py -m united.show tables badgercare-plus-covered-benefits-chart 3

# 2. Run deterministic $0 unit test suite (ScriptedLM, zero network calls)
bin/py -m unittest tests/test_pipelines.py -v

# 3. Check cumulative LM spend ledger (.lm_cache/ledger.jsonl)
bin/py -m united.llm

# 4. Repeatable Stage 1 dedup + geometry scan workflow (Temporal)
./temporal-server/start.sh                                       # Temporal gRPC 127.0.0.1:7243, Web UI :8243
bin/py temporal/step1_united_worker.py                           # Worker on task queue united-step1
bin/py temporal/step1_united_worker.py start --wait              # Run repeatable step1_united workflow
bin/py -m uvicorn api:app --app-dir temporal --port 8780         # Dedup & Workflow UI at http://127.0.0.1:8780
```

---

## 1. Package Layout (`united/` — Pure Pipelines + Cached LM Boundary)

`united/pipelines/*.py` contain **zero** SQLite, PyMuPDF, Temporal, or HTTP imports. All disk/DB I/O lives in `united/data.py`, and all LM/VLM calls pass through an injected `LMCallable` (`LM` in production, `ScriptedLM` in unit tests):

| Module | Role |
| :--- | :--- |
| `united/llm.py` | Disk-cached (`.lm_cache/replies/`), cost-ledgered (`.lm_cache/ledger.jsonl`), budget-capped (`UNITED_BUDGET_USD` → `BudgetExceeded`) `LM` + `OutputTruncated` + `image_message()` + `ScriptedLM` |
| `united/types.py` | Typed dicts crossing the boundary (`PageFeatures`, `RouteResult`, `PageData`, `ProviderRow`, `ChunkRecord`, `TableResult`, `FigureResult`) |
| `united/tokenizer.py` | Shared tokenizer, numeric token extractor, and 96-bit BLAKE2b reflow-safe `content_hash()` |
| `united/adapters.py` | Single typed boundary called identically by `tests/test_pipelines.py`, `united/show.py`, and Temporal activities |
| `united/data.py` | Read-only SQLite (`rsi/data/corpus.db`), rotation-aware PyMuPDF word-box/PNG loader, and `table-extraction/docling/` loader |
| `united/show.py` | CLI inspector printing pipeline outputs plus `[N LM calls (M cached); $cost; elapsed]` |
| `united/pipelines/route_page.py` | Pure 5-category + `ignore` classifier (`provider_directory`, `prose`, `native_tables`, `raster_scans`, `kff_ey_figures`, `ignore`) |
| `united/pipelines/providers.py` | 1/2/3-column gutter-aware Provider Directory parser + footer legend trimmer emitting structured `ProviderRow` SQL dicts (`$0`) |
| `united/pipelines/prose.py` | Column-aware prose chunker emitting reflow-safe `p:<hash>` `ChunkRecord`s (`$0`) |
| `united/pipelines/tables.py` | `$0` Docling wrapper strip + below-bbox footnote capture + boxed-prose reclassification + **Row-Bleed & Digit-Recall QA** (escalates to injected `lm` only on QA failure) |
| `united/pipelines/scans.py` | 1-shot VLM → clean HTML transcription for raster scans (`OutputTruncated`-safe) |
| `united/pipelines/figures.py` | Bounded 3-attempt (`ATTEMPT_BUDGET = 3`) HTML ↔ Rendered-PNG & missing-annotation verification loop for KFF/EY charts |
| `united/pipelines/bm25.py` | Post-stitch `deduplicate_chunks()` (merges `doc_ids[]` by `chunk_hash`) + `BM25Index` (Lucene IDF + precomputed `doc_norm`) |

---

## 2. Verified Corpus Baseline (`page_dedup.db` → `step1_united` → `rsi/data/corpus.db`)

- **Total PDFs on disk (`.pdf` + `.PDF`):** `4,429` PDFs (`544,590` raw pages).
- **Whole-document exact duplicates (`body_hash` sequence):** `102` duplicate crawl-path PDFs → **`4,327` canonical PDFs**.
- **Unique non-duplicate page stream (`is_canonical_page = 1`):** **`452,317` unique pages** (`91,167` duplicate `body_hash` pages + `1,106` blank pages skipped = **`16.94%` page reduction**).
- **Verified 5-Category Breakdown (`route_category` in `rsi/data/corpus.db`):**

| Category (`route_category`) | Unique Pages | Corpus % | Canonical PDFs | Precomputed Docling | Pipeline (`united/pipelines/`) | Cost |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: |
| **`provider_directory`** | **359,490** *(360,954 w/ dental & pharmacy)* | **79.48%** *(79.80%)* | 300 *(310)* | 157 | `providers.py` → SQL `providers` table *(leaves **20.2% / 91,363 pages** across 4,017 PDFs for doc extraction)* | **\$0** |
| **`native_tables`** | **66,462** | **14.69%** | 3,114 | 13,869 | `tables.py` (Docling HTML + footnote capture + Row-Bleed QA; VLM fallback only on QA fail) | **\$0** *(~1% tail)* |
| **`prose_or_skip`** *(incl. `747` blank forms)* | **16,376** | **3.62%** | 1,820 | 4,475 | `prose.py` (`is_blank_form` & decorative vector bombs skipped at page level as `ignore`) | **\$0** |
| **`kff_ey_figures`** *(candidate pool)* | **9,452** *(~1,072 high-conf charts)* | **2.09%** | 2,890 *(154)* | 5,603 | `figures.py` (bbox crop PNG → 3-attempt HTML ↔ Rendered-PNG & annotated-token error loop) | Gated |
| **`raster_scans`** | **537** | **0.12%** | 195 | 188 | `scans.py` (1-shot VLM → HTML) | **~\$4 total** |

---

## 3. Three-Stage Deduplication Pipeline (Extraction + RAG Indexing)

| Stage | Granularity & Store | What It Eliminates | Provenance Preserved |
| :--- | :--- | :--- | :--- |
| **D1. Whole-Doc Exact Dedup** | Ordered `body_hash` sequence (`dedup/page_dedup.db` → `corpus.db.documents`) | `102` duplicate crawl-path PDFs (`is_canonical_doc = 0`) | `dup_cluster_id` links duplicate paths to canonical PDF |
| **D2. Unique Page Stream (`step1_united`)** | `body_hash` + manual `Disapproved` overrides (`dedup/exact_page_reviews.json` → `corpus.db.canonical_pages`) | `91,167` redundant boilerplate pages + `1,106` blank pages (`16.94%` skipped) | `page_occurrences` maps every `(doc_id, page_num) → dedup_key` |
| **D3. Post-Stitch Chunk & Table Dedup** | `united/pipelines/bm25.py::deduplicate_chunks` (`p:<hash>` / `t:<hash>`) before Vector DB & `BM25Index` | Reflowed duplicate chunks/tables across page boundaries without IDF distortion or Top-K clone pollution | `1` canonical entry indexed with merged `doc_ids: [...]` |

---

## 4. Verification Gates Inside `united/pipelines/`

1. **`tables.py` Structural Table QA Gate (`$0` first, VLM fallback only on failure):**
   - **\$0 normalizations:** strips `<div class="table-context">` wrappers (`3,564` existing files), captures below-bbox `Note:` / `*` / `†` / numbered footnotes (`551` pages), and reclassifies `cols < 2` or `median_cell_len > 200` boxed-prose outputs back to `prose` (`325` pages).
   - **Failure triggers:** empty table HTML, `U+FFFD` / `GLYPH<...>` font mojibake, inside-bbox unique-set numeric recall `< 0.95`, cross-row dollar bleed (`_ORPHAN_BLEED_RE`, e.g., `badgercare-plus-covered-benefits-chart` p.3), and orphan wrapped-row splits (e.g., `badgercare` p.2).
2. **`figures.py` Chart Verification Loop (`ATTEMPT_BUDGET = 3`):**
   - Converts cropped pie charts, histograms, and bar/line charts into HTML `<table>`s and checks valid `<table>/<tr>` structure, 100% presence of annotated chart values/labels (`expected_tokens`, preserving `%` and `$`), and non-empty `render_png` output, feeding exact missing annotations back into the next turn on failure.

---

## 5. Execution Phases & Status

**Standing rule:** No paid LLM/VLM API call runs without explicit user approval (`UNITED_BUDGET_USD` enforces a hard spend cap; cached `.lm_cache/` hits cost \$0).

| Phase | Status | Deliverable | API Cost |
| :--- | :---: | :--- | ---: |
| **1. `step1_united` Scan & 5-Category Router** | **DONE** | Local Temporal server + `step1_united` workflow + `rsi/data/corpus.db` (`452,317` unique non-dup pages routed across 5 categories, live UI table on `:8780/#/workflows`) | **\$0** |
| **2. Stateless `united/pipelines/` Refactor** | **DONE** | Pure `united/pipelines/{route_page,providers,prose,tables,scans,figures,bm25}.py` + `united/{llm,adapters,data,show}.py` + `tests/test_pipelines.py` (`10/10` `ScriptedLM` tests passing) | **\$0** |
| **3. Batch \$0 Extraction (SQL Providers + Prose + Docling Tables)** | **NEXT** | Populate SQL `providers` table across `310` directory PDFs (`360,954` pages); run `prose.py` (`15,629` non-form pages) and `docling-serve` + `tables.py` QA across remaining `51,175` non-directory table pages | **\$0** |
| **4. `kff_ey_figures` BBox + HTML↔PNG Batch** | Pending | BBox crop (manual/Neon + human review) → `figures.py` 3-attempt verification loop on the verified `~1,072` chart cohort | Gated |
| **5. 1-Shot VLM Tail (`raster_scans` + QA-Failed Tables)** | Pending | `scans.py` on `537` scanned pages + `tables.py --with-lm` on the `~1%` QA-failed table tail | **~\$5–\$20** |

# United Health Group Corpus Example 

Removal of Duplicate Pages & 5-Category Router

Routing & data pipeline in `/Users/dc/united/rsi/` (zero Python imports from `../src`) 
Workflows in Temporal server (`/Users/dc/united/temporal-server/`).

The routing logic encapsulates the decision of what type of processing to do. Text, table or figure. The eaisest decision is text or text+table or figure. 

1 workflow: temporal/step1_united_worker.py

```bash
./temporal-server/start.sh                                       # Temporal gRPC 127.0.0.1:7243, Web UI :8243
bin/py temporal/step1_united_worker.py                           # Worker on task queue united-step1
bin/py temporal/step1_united_worker.py start --wait              # Run repeatable step1_united workflow
bin/py -m uvicorn api:app --app-dir temporal --port 8780         # Dedup & Workflow UI at http://127.0.0.1:8780
```

---

## 1. Verified Corpus Baseline (`page_dedup.db` → `step1_united` → `rsi/data/corpus.db`)

- **Total PDFs on disk (`.pdf` + `.PDF`):** `4,429` PDFs (`544,590` raw pages).
- **Whole-document exact duplicates (`body_hash` sequence):** `102` removable PDFs → **`4,327` canonical PDFs**.
- **Unique non-duplicate page stream (`is_canonical_page = 1`):** **`452,317` unique pages** (`91,167` duplicate `body_hash` pages + `1,106` blank/intentionally-blank pages skipped = **`16.94%` page reduction**).
- **Precomputed Docling coverage already on disk:** `3,098` unique runs (`24,292` unique pages scanned, `7,887` unique pages / `10,202` raw doc-pages containing `11,935` tables).
- **Vector bombs guarded (`cdrawings > 1,500`):** `446` unique pages (fast C-level guard, `<1ms/page`).

---

## 2. The 5-Category Page Router (`Where is_canonical_page = 1`)

Every unique non-duplicate page is routed into one of **5 clean categories** (with `has_kff_ey_figure` tracked as an independent multi-label flag so KFF/EY charts are never swallowed by `native_tables`):

| # | Category | Approx. Unique Pages | Detection Signal (`$0` PyMuPDF) | Extractor / Workflow | Cost |
| :--- | :--- | ---: | :--- | :--- | ---: |
| **1** | **`provider_directory`** | **359,490** (`79.5%`) | `300` Provider Directory PDFs (2–3 col doctor listings w/ running header/footer rules & phone/NPI/ZIP digits) | Column-aware PyMuPDF card/text reader | **\$0** |
| **2** | **`prose_or_skip`** | **~20k–35k** (`~5–8%`) | Clean 1/2-col prose, **`clear_blank_form`** (unfilled AcroForm widgets or flat blank forms, page-level skip), **`clear_decor`** (covers / vector bombs) | PyMuPDF text *(or skip blank forms & decor completely)* | **\$0** |
| **3** | **`native_tables`** | **~50k+** (`~11–13%`) | Body-interior ruled/borderless grids (running header/footer rules excluded) | **Docling** (\$0 local) + `$0` wrapper strip + `$0` below-bbox footnote capture + **Structural Row/Cell QA** *(1-shot VLM fallback only on QA-fail tail)* | **\$0** *(~1% tail)* |
| **4** | **`raster_scans`** | **524** (`0.12%`) | `word_count < 15` with raster image (`186` PDFs) | 1-shot VLM OCR/table call *(no RSI needed)* | **~\$4 total** |
| **5** | **`kff_ey_figures`** | **~1,072** high-conf *(154 PDFs)*; up to **~2,942** KFF-style | Pie charts, histograms, bar/line charts with annotated text (`caption_cue=1` + `n_curve ≥ 20` or `geha_img_count ≥ 1`) | **BBox (manual or Neon + human verify) → Crop PNG → HTML conversion → Render HTML to PNG → Visual/Token Error Loop** *(same pattern as `/Users/dc/geha/document_ingestion_workflow/run_kff_review.py`)* | Gated per batch |

---

## 3. Three-Stage Deduplication Pipeline (Extraction + RAG Indexing)

| Stage | Granularity & Store | What It Eliminates | Provenance Preserved |
| :--- | :--- | :--- | :--- |
| **D1. Whole-Doc Exact Dedup** | Ordered `body_hash` sequence (`dedup/page_dedup.db` → `corpus.db.documents`) | `102` duplicate crawl-path PDFs (`is_canonical_doc = 0`) | `dup_cluster_id` links duplicate paths to canonical PDF |
| **D2. Unique Page Stream (`step1_united`)** | `body_hash` + manual `Disapproved` overrides (`dedup/exact_page_reviews.json` → `corpus.db.canonical_pages`) | `91,167` redundant boilerplate pages + `1,106` blank pages (`16.94%` skipped) | `page_occurrences` maps every `(doc_id, page_num) → dedup_key` |
| **D3. Post-Stitch Chunk & Table Dedup** | `chunk_hash` & `table_hash` after cross-page stitching (before Vector DB & BM25) | Reflowed duplicate chunks/tables across page boundaries (`p.8 → p.9`) | `1` canonical entry indexed with `doc_ids: [...]` metadata |

---

## 4. Structural Table QA Gate (`native_tables` Only)

Bag-of-digits recall (`num_coverage >= 0.95` alone) missed severe Docling errors (cross-row dollar bleed like `wisconsin-chart-09`, wrapped row splits like `wisconsin-chart-08`, and cross-person row scrambling like `g48-dir-tbl-129`). Stage 3 QA therefore runs:
1. **`$0` deterministic normalizations first:**
   - Strip `<div class="table-context">` wrapper tags (`3,564` existing files).
   - Capture below-bbox `Note:` / `*` / `†` / numbered footnotes directly from PyMuPDF body text (`551` pages fixed at \$0).
   - Reclassify `cols < 2` or `median_cell_len > 200` boxed-prose outputs back to prose (`325` pages fixed at \$0).
2. **Escalation triggers (1-shot VLM fallback only on failures):**
   - Empty `.html` (`0` rows) or `U+FFFD` / `GLYPH<...>` font mojibake.
   - Inside-bbox unique-set digit recall `< 0.95` (excluding PDF superscript/faux-bold dup-layer artifacts).
   - Row-boundary alignment mismatch between PyMuPDF y-bands/rules and Docling `<tr>` rows.
   - `>= 3` table-like aligned numeric lines outside all detected Docling bboxes.

---

## 5. Execution Phases

**Standing rule:** No paid LLM API call runs without explicit user approval.

| Phase | Status | Deliverable | API Cost |
| :--- | :---: | :--- | ---: |
| **Step 1 (`step1_united`)** | **DONE** | Local Temporal server + `step1_united` workflow + `rsi/router.py` + `rsi/data/corpus.db` (`452,317` unique non-dup pages scanned, `0` failures, `12.1s` idempotent rerun) | **\$0** |
| **Step 2 (5-Category Router Calibration)** | **NEXT** | Add `clear_blank_form` page-level skip, separate `provider_directory` from `native_tables`, and add multi-label `has_kff_ey_figure` flag in `rsi/router.py` / `corpus.db`; spot-verify with a small stratified gold set in UI | **\$0** |
| **Step 3 (`$0` Extraction + Structural Table QA)** | Pending | Column-aware PyMuPDF on `provider_directory` + `prose_or_skip`; `docling-serve` + `$0` normalizations + Structural Row QA on `native_tables`; post-stitch `chunk_hash`/`table_hash` dedup | **\$0** |
| **Step 4 (`kff_ey_figures` HTML↔PNG Loop)** | Pending | Adapt `/Users/dc/geha/document_ingestion_workflow` bbox (manual/Neon + human verify) → crop PNG → HTML → rendered-PNG error loop on the verified `kff_ey_figures` cohort | Gated |
| **Step 5 (1-Shot VLM Tail Fallback)** | Pending | Direct 1-shot VLM on `524` `raster_scans` (~\$4) + QA-failed `native_tables` tail (spot-checked on a small QA sample) | **~\$5–\$20** |

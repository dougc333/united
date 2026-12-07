# Budget: $2.29

> Not including monthly fees to OpenAI, Claude, or Google.

- Google models are much better for vision processing and data processing. The latest release can do everything Claude can for vision—leapfrogged.
- Neon can handle the ...

# Harness and spec file for group processing
Instead of running pymupdf for each 500k page extraction we create a base template with spec file to guide the extraction. This forms a repeatable template. 

# RSI on table layout. 
For pdfs with distinguishable features, we already cluster around spectral layout features like css templates, but there are tables used to perform Recursive self improvement. Use a training and dev set to improve extraction. 




## Processing 544,590 Insurance PDF Pages for < $300 (Actual Spend So Far: $2.29)

Running a vision LLM on all 4,429 PDFs (544,590 pages) costs ~$2,178 at $0.004/page, while running heavy local ML (Docling) across every page takes days. In `/Users/dc/united`, we stayed well under $300 (currently **$2.29** spent, projected **$25–$45** full-corpus) by combining four layers: structural clustering, deterministic harnesses + family specs, multi-stage quality gates, and uncertainty-routed Vision Teacher repair.

### 1. Structural Clustering ($0, Power-Law Exploitation)

- **Layout & template fingerprinting:** We scanned all 4,429 PDFs (`similar_harness_features.json`, `pdf-layouts.json`) by `DocType + Producer + PageSize` and base layout (two-column text 69.0%, single-column text 22.6%, graphic-heavy 5.1%, scanned 1.9%, table-heavy 1.2%, fillable form 0.1%), grouping them into 60 homogeneous clusters.
- **Power-law leverage:** Across 238 template families, 3 families cover 80% of all pages, 8 cover 90%, 15 cover 95%, and 50 cover 99%. Fixing one template fixes tens of thousands of pages at $0 marginal cost.
- **Duplicate-cluster collapsing:** Using exact 5-word `shingle_hash` and `table_hash` (`duplicate-groups.csv`: 270 clusters) plus 5-word shingle Jaccard/containment scoring (`src/dedup/near_dup_tables.py`), we index only the longest PDF per duplicate cluster (4,429 → 3,723 canonical docs, collapsing 706 shorter duplicates) while preserving browseable cluster provenance and searchable aliases.

### 2. Per-Group Harnesses & Declarative Spec Files ($0 Student)

- **Fast local Student:** Instead of calling LLMs per page, each group runs deterministic Python harnesses (`group-*/src/harness_text.py`, `src/table/extract.py`, `src/table/merge.py`) built on PyMuPDF 2.2 + `pymupdf-layout`, orchestrated via resumable Temporal workflows (`TableExtractionWorkflow`, `ChunkGateWorkflow`, `Tier1EvalWorkflow`).
- **Declarative family specs:** Template-specific rules live in versioned spec/config files (e.g., `configs/families/eoc-702x810.json` covering 373 Enrollment Kit PDFs / 19,092 pages, plus `similar_harness_spec.md`), handling TOC dot-leader filtering, blank-checklist rejection, footnote-marker attachment, and cross-page table merging locally at $0.

### 3. Multi-Stage Gating (No Unverified Changes, No Index Noise)

Every stage is gated quantitatively before scaling:

- **Gate 1 — RSI Accept/Rollback Gate (`src/rsi_eval.py`):** A 135-page, 6-template stratified gold benchmark split into dev and unseen holdout. Every Student iteration is accepted only if dev improves without regressing holdout:
  - `v0` baseline: 0.458 F1 / 85.9% exact
  - `v1` global hlines+text: 0.451 F1 → auto-rolled back (56 FPs)
  - `v5` (PyMuPDF 2.2 + TOC/checklist filters): **0.719 F1 / 89.6% exact** (0.696 holdout) at $0 (two-column text: 96.9% exact, 0 FP)
  - Hybrid `v5` + Vision Teacher (`--only-failures`, $0.056): **0.836 F1 / 93.3% recall / 94.1% exact** (0.800 holdout)
- **Gate 2 — Uncertainty Router + Dollar Circuit Breaker (`page_uncertainty()`, `src/teacher_repair.py`):** Confident pages (~83%+) are accepted at $0. Only genuinely ambiguous pages escalate to Fireworks AI DeepSeek V4.1 Flash Vision ($0.30/1M input, $1.20/1M output ≈ $0.0005/page), protected by a persistent cache (`dedup/teacher-cache.json`), fail-fast error stops, and a hard `--max-usd` cap (`dedup/rsi-budget.json`).
- **Gate 3 — Chunk Quality Gate (`src/chunk_gate.py`, `src/resolve_chunks.py`):** Audits 100% of extracted logical tables before RAG indexing—collapsing exact duplicate tables (~47% reduction), quarantining empty / 1-row / low-density / unanchored grids, repeating `[Document | Section | Column Headers]` + footnotes on splits, and tagging optional `(program, state, plan_id, year, scope)` routing metadata.
- **Gate 4 — Tier-1 Document Router Eval (`src/tier1_eval.py`):** 80-query duplicate-aware eval over all 4,429 PDFs proving that longest-PDF cluster dedup + cluster aliases + metadata routing beats naive indexing (**83.8% Cluster@1, 91.2% Cluster@5, 0.862 MRR, 0.00% Dup@5 pollution, 0 wrong plan IDs**).

### 4. Budget Summary

- **Spent to date:** **$2.2905** (500 Gemini Flash calls = $2.00 + 581 Fireworks DeepSeek V4.1 Flash calls = $0.2905).
- **Projected full 544,590-page corpus:** **~$25–$45 total** (including ~$5.25 for Vision OCR on the 130 scanned PDFs / 10,501 pages)—roughly 6–10× below the $300 budget.

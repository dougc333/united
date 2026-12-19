# First 30 Corpus Clusters (`group-01` through `group-30`)

An attribute-by-attribute audit of the first 30 ranked PDF groups in `/Users/dc/united` (**2,828 documents, 246,612 pages** — 64% of the 4,429-PDF corpus), showing every group's measured features and **why each cluster was formed**.

Data sources:
- Clustering & scoring code: `../src/make_60_groups/scan.py` and `../src/make_60_groups/groups.py`
- Per-PDF scanned features: `../similar_harness_features.json`
- Full-document table scan across groups 1–30: `../table-stats.json`

---

## How the Clusters Were Formed

Every PDF under `/Users/dc/united/pdfs/` (4,429 valid PDFs) was assigned deterministically (no LLM) to a cluster key **`(document_type, layout_class)`**:

1. **3-page sampling (`scan.py`):** Each PDF is fingerprinted using up to **3 pages**: `[first, middle, last]` (`sorted({0, n // 2, n - 1})`). Page count is intentionally excluded from the complexity score.
2. **Document type (`groups.py`, `TYPES`):** First matching regex on the lowercased relative file path (with `_`, whitespace, `%` normalized to `-`). Order matters — earlier patterns win. Unmatched paths fall back to `other (uhc.com)` or `other (<host>)`.
3. **Layout class (`groups.py`, `layout()`):** Tested in strict priority order on the 3 sampled pages (`n = len(sampled)`):
   1. `scanned / image-only` — `<= n/2` sampled pages have `has_text` (`words >= 20`).
   2. `fillable form` — any sampled page has interactive widgets (`widgets > 0`).
   3. `table-heavy` — `>= max(1, n/2)` sampled pages have PyMuPDF `find_tables()` tables (`drawings >= 8` and `tables > 0`) or `table_like > 0.25` (fraction of lines with `>= 3` segments separated by `> 14 pt`).
   4. `graphic-heavy` — `>= max(1, n/2)` sampled pages have `img_ratio > 0.25` or `drawings > 150`.
   5. `two-column text` — any sampled page satisfies `detect_two_columns()` (`>= 6` left lines, `>= 6` right lines, `<= 25%` cross-gutter lines).
   6. `single-column text` — default fallback.
4. **Complexity score (`scan.py`, `page_score()`):** Mean over the 3 sampled pages. A page without text scores `6 + min(img_ratio * 2, 2)`. A page with text starts at `1.0` and adds: `+1.0` (`two_col`), `+min(drawings/150, 2.0)`, `+1.5 + min(tables, 3)*0.5` (if `tables` or `table_like > 0.25`), `+2.0` (if `widgets`), `+min(img_ratio*4, 3.0) + (0.5 if images > 3)`, `+min(size_variety/8, 1.0)`.
5. **Filtering & ranking (`groups.py`, `assign()`):** Any `(document_type, layout_class)` cell with `< 5` PDFs is moved to the long tail (Groups 59–60). The remaining 58 groups are sorted by `(median_score, layout_rank, group_key)` — simplest sampled pages first. Groups 1–30 are therefore the **30 lowest-complexity clusters** (median score `1.42` to `3.44`), composed exclusively of `single-column text` (14 groups), `two-column text` (13 groups), and `graphic-heavy` (3 groups).
6. **Consistency:** Share of PDFs in the group sharing the single most common `(producer, page_size)` pair.

### Important Clustering Quirks & Misclassifications in Groups 1–30

- **3-page sampling hides interior tables:** Sampling `[first, middle, last]` frequently lands on covers, tables of contents, or back pages. Consequently, **153,557 of the 246,612 pages (62.3%)** in Groups 1–30 are actually table-like pages (`table-stats.json`) — overwhelmingly in Groups **18** (31,623p), **26** (28,335p), **27** (21,706p), **28** (3,650p), and **29** (64,545p) — even though none of Groups 1–30 is labeled `table-heavy`.
- **Group 29 (`notices`) is mostly California Provider Directories:** 79 of 83 PDFs (`78,420` total pages, `64,545` table-like pages) live under `.../Legal/required-state-notices/ca-pd/EICA00*.pdf`. The `notice` regex matched the parent folder `required-state-notices`, while `directory` did not appear in the path.
- **Group 27 (`provider-directory-graphic-heavy`) is a cover-image artifact:** All 17 Texas STAR/STAR+PLUS directories (`23,152` pages, 94% table-like) triggered `img_ratio > 0.25` on their sampled front/back cover pages.
- **`producer = "scanner"` on native-text formularies (Groups 3, 18 & 28):** `scan.py`'s `family()` maps `"xerox"` to `"scanner"`, mislabeling **CrawfordTech PDF/UA Driver / Xerox Print Application** native-text enterprise PDFs as scanned (verified from raw PDF metadata).
- **Group 2 (`forms`) substring misclassification:** **181 of 305 PDFs (59.3%)** matched `forms` **only** because `"form"` is a substring of the URL folder `memberinformation`.
- **Over-split template families:** Several identical templates were split across two groups solely because 1 of 3 sampled pages tripped `two_col` or `graphic-heavy`: Groups **5 + 10** (EOC `702×810pt`), **20 + 24** (Newsletters `585×774pt`), **14 + 22** (Member Handbooks), **11 + 15** (Summary of Benefits), **18 + 28** (Drug Lists), and **26 + 27** (Provider Directories).

---

## Verification, Consistency, Footnotes & RSI Quarantine Audit (All 246,612 Pages)

Full per-page audit across **all 2,828 documents and 246,612 pages** of Groups 1–30 (re-evaluating every page against the exact `groups.py` layout rules using `all_feat` in `similar_harness_features.json`, plus direct PyMuPDF footnote and table-page figure inspection across all 1,872 table-bearing documents). Per-document machine-readable counts for all 2,828 PDFs are saved in `data/groups_1_30_audit.json`.

### Error-check findings on `cluster.md`
- **Corrected producer attribution (Groups 3, 18, 28):** Raw PDF metadata confirmed `producer="scanner"` comes from `CrawfordTech PDF/UA Driver` / `Xerox Print Application` (matched `"xerox"`), not HP Exstream.
- **Corrected Group 1 no-text count:** All-page scan found **38 pages with `< 20` words across 14 PDFs** (29 image-only + 9 sparse cover/divider pages), vs. the legacy Group 1 README figure of 29 pages across 5 PDFs.
- **Verified exact:** All 30 doc counts (`2,828`), page totals (`246,612`), `files.txt` parity, `table-stats.json` table-like totals (`153,557` = 62.3%), Group 27 (`17/17` TX directories), and Group 29 (`79/83` under `required-state-notices/ca-pd/`).

### Headline audit totals (Groups 1–30)
- **Page-level rule consistency:** Only **122,097 / 246,612 pages (49.5%)** match their assigned cluster's layout rule.
- **Document-level reclassification (3-page vs. all-page):** **962 / 2,828 documents (34.0%)** move to a different layout class when evaluated on all pages — notably **Group 5** (`0.0%` consistent, 329/329 → `two-column`), **Group 27** (`0.0%` doc / `0.1%` page consistent, 17/17 → `two-column`), **Group 4** (`4.3%`), **Group 20** (`5.0%`), **Group 26** (`8.7%`), **Group 28** (`19.3%`, 138/171 → `table-heavy`), and **Group 18** (`21.5%`, 110/149 → `table-heavy`).
- **Ruled tables:** **69,973 PyMuPDF ruled tables** across **59,453 pages** in **1,857 documents** (note: borderless tables in Group 11 and unruled directory grids in Groups 26/27/29 are additional).
- **Footnotes per table:** Scanned **6,488 tables** across all table-bearing docs (up to 6 table pages per doc): **1,034 / 6,488 (15.9%)** carry marker/small-font footnotes directly below the table, led by **G28** (49.8%, `Key: PA=…`), **G10** (29.0%), **G09** (28.4%), **G19** (23.4%), and **G05** (17.7%). *(Note: Group 18 drug lists often print full-size bottom abbreviation legends inside/adjacent to the rule frame, so marker-only detection logs 5.3% even though 100% of Group 18 PDL pages carry bottom legends.)*
- **RSI quarantine candidates (**8,341 pages** across **2,019 docs**):**
  - **3,380 non-table figure/graphic pages** (`tables == 0`, `img_ratio > 0.15` or `drawings > 150`) — led by G24 (1,494p), G05 (890p), G20 (134p), G10 (126p), G02 (95p), G22 (92p), G09 (59p), G19 (57p).
  - **317 mixed table + raster-image pages** (`tables > 0` AND `img_ratio > 0.15`, highest RSI confusion risk) — led by G24 (208p), G19 (41p), G09 (25p), G23 (10p), G20 (7p).
  - **4,635 no-text / scanned pages** (`words < 20`, breaks `text_layer="words"`) — led by G05 (2,486p), G29 (628p), G22 (362p), G10 (285p), G27 (160p), G26 (154p), G18 (122p).
  - **9 hidden interactive widget pages** (`7` in 4 G02 docs, `2` in 1 G19 doc) — must be routed to Tier 3 fillable-form handling.

### Recommended pre-RSI page quarantine filter (before sampling Tier 2)
Quarantine any page before feeding it to the table RSI loop if **any** hold:
1. `not has_text` (`words < 20`) → route to Tier 3 OCR/scanned or skip blank/cover dividers (**4,635p**).
2. `widgets > 0` → route to Tier 3 fillable forms (**9p**).
3. `tables == 0 and table_like <= 0.25 and (img_ratio > 0.15 or drawings > 150)` → non-table figure/graphic; route to Tier 4 figures (**3,380p**).
4. `tables > 0 and img_ratio > 0.15` → mixed table + figure page; mask/crop the figure box before table RSI (**317p**).

### Per-Group Consistency, Table, Footnote & Quarantine Audit (Groups 1–30)

| # | Layout | Page match % | Doc match % (all-pg) | Ruled tables (docs) | Tables w/ fn (mean / max) | Non-table figs (r / v) | Mixed tbl+img | No-text pgs | Widgets |
|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| 1 | single-col | 90.9% | 100.0% | 79 (49d) | 0/73 (0.00 / 0) | 2p (2/0) | 0p | 38p | 0 |
| 2 | single-col | 75.9% | 88.2% | 465 (72d) | 17/192 (0.09 / 2) | 95p (92/3) | 2p | 73p | **7** |
| 3 | single-col | 84.6% | 79.5% | 110 (38d) | 3/32 (0.09 / 1) | 21p (15/6) | 1p | 30p | 0 |
| 4 | single-col | 76.6% | **4.3%** | 1,599 (42d) | 11/265 (0.04 / 1) | 5p (5/0) | 2p | 11p | 0 |
| 5 | single-col | 40.4% | **0.0%** | 7,729 (329d) | 527/2,977 (0.18 / 2) | **890p** (890/0) | 0p | **2,486p** | 0 |
| 6 | single-col | 80.3% | 92.3% | 53 (10d) | 1/24 (0.04 / 1) | 30p (30/0) | 2p | 4p | 0 |
| 7 | single-col | 84.1% | 88.2% | 12 (8d) | 0/18 (0.00 / 0) | 3p (2/1) | 0p | 1p | 0 |
| 8 | single-col | 72.9% | 90.9% | 9 (4d) | 2/5 (0.60 / 2) | 18p (18/0) | 1p | 3p | 0 |
| 9 | single-col | 55.5% | 73.3% | 384 (18d) | 19/67 (0.37 / 4) | 59p (51/9) | **25p** | 21p | 0 |
| 10 | two-col | 9.0% | 90.5% | 1,131 (42d) | 81/279 (0.30 / 2) | 126p (126/0) | 0p | 285p | 0 |
| 11 | single-col | 74.9% | 90.0% | 66 (15d) | 3/60 (0.05 / 1) | 12p (12/1) | 0p | 10p | 0 |
| 12 | single-col | 72.8% | 40.0% | 29 (3d) | 1/11 (0.36 / 4) | 26p (26/0) | 0p | 9p | 0 |
| 13 | two-col | 21.9% | 100.0% | 8 (2d) | 2/6 (0.33 / 1) | 3p (1/2) | 0p | 0p | 0 |
| 14 | two-col | 19.3% | 95.7% | 364 (43d) | 6/102 (0.25 / 9) | 51p (20/32) | 2p | 69p | 0 |
| 15 | two-col | 20.8% | 100.0% | 65 (9d) | 1/19 (0.05 / 1) | 14p (14/0) | 3p | 4p | 0 |
| 16 | two-col | 73.2% | 95.5% | 196 (58d) | 15/116 (0.27 / 4) | 28p (17/11) | 3p | 21p | 0 |
| 17 | two-col | 46.0% | 96.0% | 19 (11d) | 2/3 (1.00 / 2) | 15p (7/8) | 1p | 7p | 0 |
| 18 | single-col | **11.3%** | **21.5%** | **45,683** (143d) | 24/456* (0.27 / 20) | 26p (23/3) | 1p | 122p | 0 |
| 19 | two-col | 45.6% | 86.0% | 332 (18d) | 18/77 (0.32 / 6) | 57p (48/10) | **41p** | 16p | **2** |
| 20 | single-col | 44.0% | **5.0%** | 59 (42d) | 1/11 (0.45 / 5) | 134p (132/11) | 7p | 0p | 0 |
| 21 | two-col | 54.7% | 84.1% | 25 (9d) | 0/10 (0.00 / 0) | 15p (11/4) | 2p | 2p | 0 |
| 22 | single-col | 80.5% | 37.1% | 1,236 (80d) | 2/212 (0.01 / 1) | 92p (71/36) | 3p | 362p | 0 |
| 23 | two-col | 48.7% | 87.9% | 245 (27d) | 7/68 (0.13 / 2) | 37p (31/6) | 10p | 26p | 0 |
| 24 | two-col | 24.4% | 95.5% | 953 (533d) | 9/316 (0.07 / 4) | **1,494p** (1,383/157) | **208p** | 38p | 0 |
| 25 | graphic | 35.1% | 66.7% | 6 (2d) | 1/11 (0.09 / 1) | 14p (10/4) | 0p | 2p | 0 |
| 26 | single-col | 32.9% | **8.7%** | 243 (17d) | 1/102 (0.01 / 1) | 19p (16/8) | 0p | 154p | 0 |
| 27 | graphic | **0.1%** | **0.0%** | 16 (8d) | 0/0 (0.00 / 0) | 26p (17/26) | 0p | 160p | 0 |
| 28 | two-col | **10.0%** | **19.3%** | **8,181** (154d) | **280/562** (0.50 / 1) | 33p (33/0) | 3p | 53p | 0 |
| 29 | two-col | 95.9% | 98.8% | 675 (70d) | 0/414 (0.00 / 0) | 1p (0/1) | 0p | 628p | 0 |
| 30 | graphic | 65.3% | 96.2% | 1 (1d) | 0/0 (0.00 / 0) | 34p (29/8) | 0p | 0p | 0 |

*\*Group 18 bottom legends often sit in body-size text without `*` markers; frozen Tier 1 audit confirms 100% of Group 18 drug-list pages carry bottom abbreviation legends.*

---

## Summary Table (Groups 1–30)

| # | Group folder | Layout | Docs | Pages | Med (range) | Score (p25–p75) | Consistency | Table-like pages |
|---:|---|---|---:|---:|---|---:|---:|---:|
| 1 | `group-01-pre-sale-material` | single-col | 52 | 1,303 | 23 (16–50) | 1.42 (1.35–2.13) | 92% | 0 |
| 2 | `group-02-forms-single-column-text` | single-col | 305 | 1,923 | 3 (1–135) | 1.53 (1.33–2.12) | 44% | 52 |
| 3 | `group-03-other-uhc-single-column-text` | single-col | 127 | 969 | 4 (1–95) | 1.59 (1.50–2.11) | 35% | 28 |
| 4 | `group-04-sample-medical-policy-single-column-text` | single-col | 47 | 6,722 | 142 (84–197) | 1.60 (1.38–1.77) | 64% | 323 |
| 5 | `group-05-evidence-of-coverage-single-column-text` | single-col | 329 | 16,420 | 52 (20–68) | 1.80 (1.74–1.89) | 93% | 1,760 |
| 6 | `group-06-guides-how-to-single-column-text` | single-col | 65 | 482 | 2 (1–212) | 1.90 (1.79–2.04) | 51% | 6 |
| 7 | `group-07-notices-letters-addenda-single-column-text` | single-col | 17 | 107 | 8 (1–10) | 1.91 (1.46–2.51) | 47% | 6 |
| 8 | `group-08-flyer-brochure-one-pager-single-column-text` | single-col | 33 | 96 | 2 (1–12) | 2.09 (1.89–2.63) | 85% | 1 |
| 9 | `group-09-studies-reports-articles-single-column-text` | single-col | 45 | 647 | 5 (1–118) | 2.18 (1.89–2.65) | 69% | 59 |
| 10 | `group-10-evidence-of-coverage-eg-h-two-column-text` | two-col | 42 | 2,568 | 60 (52–84) | 2.18 (2.18–2.72) | 90% | 297 |
| 11 | `group-11-summary-benefits-plan-documents-single-column-text` | single-col | 30 | 231 | 5 (1–28) | 2.20 (1.60–2.79) | 80% | 5 |
| 12 | `group-12-other-medicare-single-column-text` | single-col | 5 | 257 | 48 (1–128) | 2.23 (2.11–2.26) | 80% | 7 |
| 13 | `group-13-other-cdc-two-column-text` | two-col | 6 | 73 | 13 (8–16) | 2.25 (2.19–2.39) | 67% | 15 |
| 14 | `group-14-member-handbook-getting-started-two-column-text` | two-col | 47 | 1,443 | 16 (8–152) | 2.30 (2.14–3.40) | 89% | 62 |
| 15 | `group-15-summary-benefits-plan-documents-two-column-text` | two-col | 18 | 144 | 4 (1–41) | 2.63 (2.34–2.67) | 56% | 57 |
| 16 | `group-16-other-uhc-two-column-text` | two-col | 89 | 3,246 | 6 (1–1,500) | 2.75 (2.48–3.42) | 30% | 297 |
| 17 | `group-17-guides-how-to-two-column-text` | two-col | 25 | 126 | 4 (2–16) | 2.85 (2.42–3.41) | 60% | 2 |
| 18 | `group-18-drug-list-formulary-single-column-text` | single-col | 149 | 48,253 | 326 (2–762) | 2.90 (2.32–4.14) | 75% | 31,623 |
| 19 | `group-19-studies-reports-articles-two-column-text` | two-col | 57 | 574 | 4 (1–148) | 2.96 (2.75–3.28) | 77% | 196 |
| 20 | `group-20-newsletter-single-column-text` | single-col | 60 | 423 | 7 (1–11) | 3.00 (2.56–3.31) | 85% | 1 |
| 21 | `group-21-flyer-brochure-one-pager-two-column-text` | two-col | 44 | 117 | 2 (1–8) | 3.00 (2.64–3.41) | 82% | 1 |
| 22 | `group-22-member-handbook-getting-started-single-column-text` | single-col | 124 | 8,828 | 78 (1–224) | 3.02 (1.71–3.82) | 92% | 357 |
| 23 | `group-23-forms-two-column-text` | two-col | 58 | 581 | 6 (1–74) | 3.02 (2.62–3.51) | 50% | 112 |
| 24 | `group-24-newsletter-two-column-text` | two-col | 728 | 6,140 | 8 (4–16) | 3.05 (2.56–3.59) | 95% | 52 |
| 25 | `group-25-guides-how-to-graphic-heavy` | graphic | 6 | 37 | 2 (2–16) | 3.05 (2.78–4.99) | 67% | 0 |
| 26 | `group-26-provider-directory-single-column-text` | single-col | 23 | 35,342 | 988 (2–6,264) | 3.19 (2.37–3.96) | 74% | 28,335 |
| 27 | `group-27-provider-directory-graphic-heavy` | graphic | 17 | 23,152 | 1,048 (200–4,264) | 3.24 (2.90–5.11) | 100% | 21,706 |
| 28 | `group-28-drug-list-formulary-two-column-text` | two-col | 171 | 7,939 | 53 (3–327) | 3.34 (3.19–4.67) | 43% | 3,650 |
| 29 | `group-29-notices-letters-addenda-two-column-text` | two-col | 83 | 78,420 | 810 (10–3,635) | 3.35 (3.23–3.39) | 95% | 64,545 |
| 30 | `group-30-flyer-brochure-one-pager-graphic-heavy` | graphic | 26 | 49 | 2 (1–9) | 3.44 (3.04–3.90) | 81% | 2 |

---

## Detailed Group Breakdown (Groups 1–30)

### 1. `group-01-pre-sale-material`
- **Classification:** `pre-sale material` × `single-column text` (Rank 1, simplest group in the corpus)
- **Scale:** 52 PDFs, 1,303 pages (median 23, range 16–50), 66.5 MB
- **Complexity & consistency:** Median score `1.42` (p25–p75: `1.35–2.13`); **92% consistency** (`adobe @ 612×792pt`)
- **Producers / page sizes / hosts:** `adobe` (48), `word` (4) | `612×792` (52) | `www.uhc.com` (52, all under `content/dam/uhcdotcom/en/safetrip/policy-documents/`)
- **Sampled-page averages:** 395 words, 1.6 images (`img_ratio` 0.015), 3.8 drawings, 0.06 tables, `two_col` 0%, missing text layer 4.5% (38 no-text pages across 14 PDFs: 29 image-only + 9 sparse cover/divider pages), 0.1 links, 2.8 font sizes
- **Full-doc table stats:** 0 table-like pages (0 docs)
- **Examples:** `9003_Pre-Sale.pdf` (28p), `9006_Pre-Sale.pdf` (21p), `9403_Pre-Sale.pdf` (26p)
- **Why this cluster was formed:** Matched the `pre-sale|presale` filename regex (SafeTrip policy documents) and fell through all complex layout tests to `single-column text` with near-zero drawings, images, and tables, giving it the lowest complexity score (`1.42`) in the entire corpus.

### 2. `group-02-forms-single-column-text`
- **Classification:** `forms` × `single-column text` (Rank 2)
- **Scale:** 305 PDFs, 1,923 pages (median 3, range 1–135), 108.6 MB
- **Complexity & consistency:** Median score `1.53` (p25–p75: `1.33–2.12`); **44% consistency** (`word @ 612×792pt` — heterogeneous grab-bag)
- **Producers / page sizes / hosts:** `word` (156), `indesign` (93), `other` (25) | `612×792` (269), `396×612` (14), `792×612` (11) | `www.uhc.com` (300, mostly `communityplan/assets/plandocuments`), 5 external
- **Sampled-page averages:** 250 words, 1.0 images (`img_ratio` 0.024), 275.6 drawings (skewed by a subset of high-vector docs), 0.10 tables, `two_col` 0%, missing text 4.3%, 0.5 links, 2.9 font sizes
- **Full-doc table stats:** 52 table-like pages across 20 docs (7 multi-page runs, median 17 rows/page)
- **Examples:** `NY-EP-Waiver-Insert-1-2-EN.pdf` (3p), `NY-Specialty-Referral-FAQ.pdf` (5p), `TN-Tenncare-Transitions-Book5-AR.pdf` (16p)
- **Why this cluster was formed:** Matched `form(?!ula)|reimbursement|claim|authorization|enrol` (**181 of 305 PDFs = 59.3% matched solely because `form` is a substring of `memberinformation`!**) without interactive PDF widgets on sampled pages (`fillable form` went to Group 53, though 4 docs with 7 widget pages slipped through), ruled tables (Group 42), graphics (Group 33), or two columns (Group 23).

### 3. `group-03-other-uhc-single-column-text`
- **Classification:** `other (uhc.com)` × `single-column text` (Rank 3)
- **Scale:** 127 PDFs, 969 pages (median 4, range 1–95), 68.2 MB
- **Complexity & consistency:** Median score `1.59` (p25–p75: `1.50–2.11`); **35% consistency** (`indesign @ 612×792pt` — low-consistency catch-all)
- **Producers / page sizes / hosts:** `indesign` (48), `word` (36), `scanner` (23) | `612×792` (120), `792×612` (2) | `www.uhc.com` (127: 81 `content/dam/uhcdotcom`, 38 `communityplan/assets/plandocuments`)
- **Sampled-page averages:** 237 words, 0.3 images (`img_ratio` 0.026), 32.6 drawings, 0.04 tables, `two_col` 0%, missing text 4.7%, 0.7 links, 3.3 font sizes
- **Full-doc table stats:** 28 table-like pages across 22 docs (2 multi-page runs, median 26 rows/page)
- **Examples:** `NC-NEMT-Policy.pdf` (1p), `TX-HHSC-Policy-Flexibility.pdf` (2p), `NM-PPACA-Pharmacy-Contraceptive-List.pdf` (12p)
- **Why this cluster was formed:** Residual bucket for `www.uhc.com` single-column text PDFs whose filenames did not match any of the 14 `TYPES` regexes (policies, contraceptive lists, misc inserts).

### 4. `group-04-sample-medical-policy-single-column-text`
- **Classification:** `sample medical policy` × `single-column text` (Rank 4)
- **Scale:** 47 PDFs, 6,722 pages (median 142, range 84–197), 98.4 MB
- **Complexity & consistency:** Median score `1.60` (p25–p75: `1.38–1.77`); **64% consistency** (`word @ 630×810pt`)
- **Producers / page sizes / hosts:** `word` (33), `indesign` (9), `other` (4) | `630×810` (30), `612×792` (17) | `www.uhc.com` (47, all under `content/dam/uhcdotcom/en/iex-marketplace/sample-medical-policy/`)
- **Sampled-page averages:** 335 words, 0.6 images (`img_ratio` 0.008), 16.8 drawings, 0.04 tables, `two_col` 0%, missing text 1.4%, 0.0 links, 3.2 font sizes
- **Full-doc table stats:** 323 table-like pages across 46 of 47 docs (74 multi-page runs, 2 strict chains, median 18 rows/page)
- **Examples:** `Sample-Medical-Policy-MD-IEX-2026.pdf` (159p), `Sample-Medical-Policy-AZ-IEX-2026.pdf` (148p), `Sample-Medical-Policy-FL-IEX-2026.pdf` (144p)
- **Why this cluster was formed:** Matched `medical-policy|sample-medical` for UHC's long state-by-state Individual Exchange (IEX) policy booklets. Ranked 4th because page count (142p median) is ignored in the complexity score and sampled pages are clean single-column legal prose (though 46/47 docs have interior benefit tables).

### 5. `group-05-evidence-of-coverage-single-column-text`
- **Classification:** `evidence-of-coverage (EG-H####)` × `single-column text` (Rank 5)
- **Scale:** 329 PDFs, 16,420 pages (median 52, range 20–68), 1,119.9 MB (1.12 GB)
- **Complexity & consistency:** Median score `1.80` (p25–p75: `1.74–1.89` — ultra-tight band); **93% consistency** (`other @ 702×810pt`)
- **Producers / page sizes / hosts:** `other` (329) | `702×810` (306), `612×792` (23) | `www.uhc.com` (329, all under `communityplan/assets/plandocuments/2026/enrollmentkit/`)
- **Sampled-page averages:** 143 words, 0.5 images (`img_ratio` 0.068), 22.2 drawings, 0.06 tables, `two_col` 0%, missing text 0.3%, 0.0 links, 3.9 font sizes
- **Full-doc table stats:** **1,760 table-like pages across all 329/329 docs** (417 multi-page runs, 5 strict chains, median 17 rows/page)
- **Examples:** `2026-AZ-EG-H0321-002-000-EN.pdf` (52p), `2026-AZ-EG-H0321-004-000-EN.pdf` (52p), `2026-CO-EG-H0624-001-000-EN.pdf` (52p)
- **Why this cluster was formed:** Matched `-eg-h\d|\beg-h\d` (2026 Medicare/Community Plan enrollment-kit Evidence of Coverage books). One of the cleanest single-template clusters in the corpus (93% identical producer + custom `702×810pt` trim size); split from Group 10 only when a sampled page tripped `two_col`.

### 6. `group-06-guides-how-to-single-column-text`
- **Classification:** `guides / how-to` × `single-column text` (Rank 6)
- **Scale:** 65 PDFs, 482 pages (median 2, range 1–212), 41.2 MB
- **Complexity & consistency:** Median score `1.90` (p25–p75: `1.79–2.04`); **51% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (34), `other` (18), `word` (11) | `612×792` (62), `792×612` (2) | `www.uhc.com` (59), 6 external (Stanford, APA, etc.)
- **Sampled-page averages:** 348 words, 0.3 images (`img_ratio` 0.020), 25.6 drawings, 0.04 tables, `two_col` 0%, missing text 2.2%, 2.5 links, 5.0 font sizes
- **Full-doc table stats:** 6 table-like pages across 4 docs (1 multi-page run, median 17 rows/page)
- **Examples:** `Health-Tip-Healthier-Ways-for-the-Holidays.pdf` (2p), `Health-Tip-Opioid-addiction-and-drug-misuse-Spanish.pdf` (2p), `Health-Tip-Recognizing-Burnout.pdf` (2p)
- **Why this cluster was formed:** Matched `guide|how-to|faq|tip|manual` (mostly 2-page UHC Health Tips sheets) with single-column text and high font-size variety (5.0 sizes for callout headings/tips) pushing score to `1.90`.

### 7. `group-07-notices-letters-addenda-single-column-text`
- **Classification:** `notices / letters / addenda` × `single-column text` (Rank 7)
- **Scale:** 17 PDFs, 107 pages (median 8, range 1–10), 7.3 MB
- **Complexity & consistency:** Median score `1.91` (p25–p75: `1.46–2.51`); **47% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (9), `word` (6), `adobe` (2) | `612×792` (15), `792×1224` (1), `1152×648` (1) | `www.uhc.com` (15), `www.optum.com` (1), `www.uhcprovider.com` (1)
- **Sampled-page averages:** 300 words, 0.6 images (`img_ratio` 0.037), 21.8 drawings, 0.11 tables, `two_col` 0%, missing text 2.3%, 1.2 links, 3.2 font sizes
- **Full-doc table stats:** 6 table-like pages across 4 docs (1 multi-page run, median 19 rows/page)
- **Examples:** `CO-RMHP-CHP-Member-Welcome-Letter-ES.pdf` (10p), `IN-Welcome-Letter-ES.pdf` (9p), `Engesser-Notice-of-Class-Action-Settlement-EN.pdf` (8p)
- **Why this cluster was formed:** Matched `notice|letter|addendum|update|bulletin|alert` on short single-column welcome letters and legal notices (unlike Group 29, none triggered `two_col`).

### 8. `group-08-flyer-brochure-one-pager-single-column-text`
- **Classification:** `flyer / brochure / one-pager` × `single-column text` (Rank 8)
- **Scale:** 33 PDFs, 96 pages (median 2, range 1–12), 21.8 MB
- **Complexity & consistency:** Median score `2.09` (p25–p75: `1.89–2.63`); **85% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (29), `other` (3), `word` (1) | `612×792` (32), `630×810` (1) | `www.uhc.com` (32), `www.aging.senate.gov` (1)
- **Sampled-page averages:** 278 words, 0.8 images (`img_ratio` 0.115), 29.5 drawings, 0.04 tables, `two_col` 0%, missing text 1.4%, 0.6 links, 4.3 font sizes
- **Full-doc table stats:** 1 table-like page across 1 doc
- **Examples:** `FL-Maternity-FTS-Breastfeeding-Flyer-HAI.pdf` (3p), `FL-Maternity-FTS-Breastfeeding-Flyer-EN.pdf` (3p), `FL-Maternity-FTS-Breastfeeding-Flyer-ES.pdf` (3p)
- **Why this cluster was formed:** Matched `flyer|flier|brochure|one-pager|onepager|poster|postcard` where images stayed below the `0.25` `graphic-heavy` threshold (avg `img_ratio` 0.115) and layout remained single-column (heavier flyers went to Groups 21 and 30).

### 9. `group-09-studies-reports-articles-single-column-text`
- **Classification:** `studies / reports / articles` × `single-column text` (Rank 9)
- **Scale:** 45 PDFs, 647 pages (median 5, range 1–118), 54.9 MB
- **Complexity & consistency:** Median score `2.18` (p25–p75: `1.89–2.65`); **69% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (32), `word` (7), `other` (4) | `612×792` (39), `720×405` (2), `595×842` (1) | `www.uhc.com` (35), `www.unitedhealthgroup.com` (2), `bhw.hrsa.gov` (1), plus 7 other research hosts
- **Sampled-page averages:** 365 words, 0.7 images (`img_ratio` 0.057), 995.1 drawings (vector charts/decorations on a minority of pages), 0.17 tables, `two_col` 0%, missing text 3.9%, 2.9 links, 5.2 font sizes
- **Full-doc table stats:** 59 table-like pages across 7 docs (10 multi-page runs, 2 strict chains up to 3p, median 19 rows/page)
- **Examples:** `costmgmt-white-paper.pdf` (6p), `whole-person-health-rx-integration-article.pdf` (4p), `tr3-innovation-in-health-care-white-paper.pdf` (6p)
- **Why this cluster was formed:** Matched `study|report|article|survey|research|white-?paper|ey-|minutes|analysis` on single-column white papers and articles whose sampled pages stayed under the `table-heavy` and `graphic-heavy` majority thresholds (despite high mean drawings from a few chart-heavy outliers).

### 10. `group-10-evidence-of-coverage-eg-h-two-column-text`
- **Classification:** `evidence-of-coverage (EG-H####)` × `two-column text` (Rank 10 — first `two-column text` group)
- **Scale:** 42 PDFs, 2,568 pages (median 60, range 52–84), 186.0 MB
- **Complexity & consistency:** Median score `2.18` (p25–p75: `2.18–2.72`); **90% consistency** (`other @ 702×810pt`)
- **Producers / page sizes / hosts:** `other` (42) | `702×810` (38), `612×792` (4) | `www.uhc.com` (42, all under `communityplan/assets/plandocuments/2026/enrollmentkit/`)
- **Sampled-page averages:** 130 words, 0.3 images (`img_ratio` 0.034), 26.2 drawings, 0.14 tables, `two_col` 33% (typically 1 of 3 sampled pages), missing text 1.6%, 0.0 links, 4.0 font sizes
- **Full-doc table stats:** **297 table-like pages across all 42/42 docs** (68 multi-page runs, 2 strict chains, median 17 rows/page)
- **Examples:** `2026-GA-EG-H3256-004-002-EN.pdf` (68p), `2026-GA-EG-H3256-005-001-EN.pdf` (68p), `2026-GA-EG-H3256-005-002-EN.pdf` (68p)
- **Why this cluster was formed:** Same exact `EG-H####` enrollment-kit template family as Group 5 (`other @ 702×810pt`), separated solely because `two_col` fired on 1 of the 3 sampled pages (`two_col` = 33%, adding `+0.33` to the doc's mean score: `1.80 → 2.18`).

### 11. `group-11-summary-benefits-plan-documents-single-column-text` *(sampled in RSI Tier 1)*
- **Classification:** `summary / benefits / plan documents` × `single-column text` (Rank 11)
- **Scale:** 30 PDFs, 231 pages (median 5, range 1–28), 9.7 MB
- **Complexity & consistency:** Median score `2.20` (p25–p75: `1.60–2.79`); **80% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (24), `word` (4), `adobe` (1) | `612×792` (29), `595×842` (1) | `www.uhc.com` (20), `www.ey.com` (5), `go.vivvi.com` (1), plus 4 external
- **Sampled-page averages:** 222 words, 0.7 images (`img_ratio` 0.048), 16.4 drawings, 0.31 tables, `two_col` 0%, missing text 8.8%, 0.5 links, 3.1 font sizes
- **Full-doc table stats:** 5 table-like pages across 5 docs (note: `table-stats.py` missed borderless grey-band benefit tables like RIte Care and Wisconsin charts, which have no vertical/horizontal rules!)
- **Examples:** `RI_RIte_Care_Benefit_Summary_English_072013.pdf` (6p), `RI_RIte_Care_Benefit_Summary_Spanish_072013.pdf` (6p), `RI_Rhody_Health_Partners_Benefit_Summary_English_072013.pdf` (5p)
- **Why this cluster was formed:** Matched `summary|benefit|plan-doc|options-ppo|sbc|coverage` on single-column benefit summaries (RIte Care, Rhody, Wisconsin charts) plus 5 EY benefits docs whose paths matched `benefit`. Borderless grey-band tables did not trigger `table-heavy` on a majority of sampled pages.

### 12. `group-12-other-medicare-single-column-text`
- **Classification:** `other (www.medicare.gov)` × `single-column text` (Rank 12)
- **Scale:** 5 PDFs, 257 pages (median 48, range 1–128), 6.8 MB
- **Complexity & consistency:** Median score `2.23` (p25–p75: `2.11–2.26`); **80% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (5) | `612×792` (4), `603×783` (1) | `www.medicare.gov` (5)
- **Sampled-page averages:** 205 words, 0.8 images (`img_ratio` 0.137), 24.7 drawings, 0.00 tables, `two_col` 0%, missing text 0%, 3.6 links, 4.0 font sizes
- **Full-doc table stats:** 7 table-like pages across 2 docs (1 multi-page run, median 16 rows/page)
- **Examples:** `11525-medicare-appeals.pdf` (48p), `12026-Understanding-Medicare-Advantage-Plans.pdf` (32p), `02110-choosing-a-medigap-policy.pdf` (48p)
- **Why this cluster was formed:** Fallback host grouping for `www.medicare.gov` publications whose titles (`medicare-appeals`, `Medicare-and-You`, `medigap-policy`) did not match any `TYPES` regex; just cleared the `>= 5` PDF threshold to avoid the long tail.

### 13. `group-13-other-cdc-two-column-text`
- **Classification:** `other (www.cdc.gov)` × `two-column text` (Rank 13)
- **Scale:** 6 PDFs, 73 pages (median 13, range 8–16), 2.3 MB
- **Complexity & consistency:** Median score `2.25` (p25–p75: `2.19–2.39`); **67% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (4), `adobe` (1), `ghostscript` (1) | `612×792` (5), `611×790` (1) | `www.cdc.gov` (6, mostly `nchs/data/nhsr/`)
- **Sampled-page averages:** 374 words, 1.2 images (`img_ratio` 0.002), 83.6 drawings, 0.00 tables, `two_col` 33%, missing text 0%, 4.2 links, 4.6 font sizes
- **Full-doc table stats:** 15 table-like pages across all 6/6 docs (3 multi-page runs, 2 strict chains, median 24 rows/page)
- **Examples:** `nhsr183.pdf` (14p), `nhsr213.pdf` (14p), `nhsr079.pdf` (16p)
- **Why this cluster was formed:** Fallback host grouping for `www.cdc.gov` National Health Statistics Reports (`nhsr*.pdf` filenames lacked `report`/`study`), classified `two-column text` because NCHS journal articles use a two-column layout.

### 14. `group-14-member-handbook-getting-started-two-column-text`
- **Classification:** `member handbook / getting started` × `two-column text` (Rank 14)
- **Scale:** 47 PDFs, 1,443 pages (median 16, range 8–152), 146.1 MB
- **Complexity & consistency:** Median score `2.30` (p25–p75: `2.14–3.40`); **89% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (45), `word` (1), `adobe` (1) | `612×792` (44), `396×612` (2), `630×810` (1) | `www.uhc.com` (45, `communityplan/assets/plandocuments`), `www.healthfirstcolorado.com` (2)
- **Sampled-page averages:** 153 words, 0.4 images (`img_ratio` 0.046), 45.5 drawings, 0.12 tables, `two_col` 36%, missing text 7.8%, 2.8 links, 3.4 font sizes
- **Full-doc table stats:** 62 table-like pages across 28 docs (9 multi-page runs, median 16.5 rows/page)
- **Examples:** `MO-Getting-Started-Guide-EN.pdf` (10p), `MO-Getting-Started-Guide-ES.pdf` (12p), `IN-Medicaid-Getting-Started-ES.pdf` (8p)
- **Why this cluster was formed:** Matched `handbook|getting-started|member-guide|member-handbook` (primarily short Getting Started booklets) where at least one sampled page triggered `two_col`; longer single-column handbooks went to Group 22.

### 15. `group-15-summary-benefits-plan-documents-two-column-text`
- **Classification:** `summary / benefits / plan documents` × `two-column text` (Rank 15)
- **Scale:** 18 PDFs, 144 pages (median 4, range 1–41), 10.3 MB
- **Complexity & consistency:** Median score `2.63` (p25–p75: `2.34–2.67`); **56% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (11), `word` (7) | `612×792` (17), `792×612` (1) | `www.uhc.com` (12), `www.ey.com` (4), `www.dietaryguidelines.gov` (1), 1 other
- **Sampled-page averages:** 387 words, 0.6 images (`img_ratio` 0.038), 22.8 drawings, 0.31 tables, `two_col` 43%, missing text 2.4%, 0.1 links, 3.6 font sizes
- **Full-doc table stats:** 57 table-like pages across 8 docs (10 multi-page runs, 2 strict chains, **median 53 rows/page**)
- **Examples:** `1P892-Options-PPO-20-Passive-Contrib-FS02-100-17980.pdf` (11p), `1P938-Options-PPO-20-Passive-Contrib-FS02-100-17977.pdf` (11p), `1P951-Options-PPO-20-Passive-Contrib-FS02-100-17981.pdf` (11p)
- **Why this cluster was formed:** Two-column sibling of Group 11 (`summary|benefit|plan-doc|options-ppo|sbc|coverage`), anchored by UHC Options PPO benefit schedules whose two-column/multi-row schedules tripped `two_col` without hitting the majority `table-heavy` rule.

### 16. `group-16-other-uhc-two-column-text`
- **Classification:** `other (uhc.com)` × `two-column text` (Rank 16)
- **Scale:** 89 PDFs, 3,246 pages (median 6, range 1–1,500), 73.1 MB
- **Complexity & consistency:** Median score `2.75` (p25–p75: `2.48–3.42`); **30% consistency** (`indesign @ 612×792pt` — lowest consistency in Groups 1–30)
- **Producers / page sizes / hosts:** `indesign` (27), `other` (27), `scanner` (22) | `612×792` (86), `1224×792` (2), `1008×612` (1) | `www.uhc.com` (89)
- **Sampled-page averages:** 314 words, 1.3 images (`img_ratio` 0.033), 64.1 drawings, 0.31 tables, `two_col` 45%, missing text 1.7%, 0.4 links, 3.8 font sizes
- **Full-doc table stats:** 297 table-like pages across 45 docs (40 multi-page runs, 6 strict chains up to 7p, median 14 rows/page)
- **Examples:** `Planilla-para-revisar-planes.pdf` (1p), `WF22400121-L-Surest-Member-Summaries-JAN27-Adv-3-Tier.pdf` (8p), `WF22400121-N_Surest-Member-Summaries-JAN27-Adv-4-Tier.pdf` (9p)
- **Why this cluster was formed:** Residual catch-all for `www.uhc.com` two-column documents not matching any `TYPES` regex (e.g., Spanish `Planilla`, `Surest-Member-Summaries` — note `Summaries` plural missed `summary`!).

### 17. `group-17-guides-how-to-two-column-text`
- **Classification:** `guides / how-to` × `two-column text` (Rank 17)
- **Scale:** 25 PDFs, 126 pages (median 4, range 2–16), 59.6 MB
- **Complexity & consistency:** Median score `2.85` (p25–p75: `2.42–3.41`); **60% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (16), `other` (5), `adobe` (3) | `612×792` (22), `1100×1424` (2), `594×783` (1) | `www.uhc.com` (21), `www.aapd.org` (1), `www.aoa.org` (1), 2 other
- **Sampled-page averages:** 313 words, 0.4 images (`img_ratio` 0.079), 30.5 drawings, 0.17 tables, `two_col` 50%, missing text 6.2%, 1.6 links, 5.0 font sizes
- **Full-doc table stats:** 2 table-like pages across 2 docs
- **Examples:** `United-Healthcare-a-beginners-guide-to-myopia-in-children.pdf` (4p), `Health-Tip-Natural-Disasters-Prepardeness-Resources.pdf` (4p), `Health-Tip-Mens-Health.pdf` (2p)
- **Why this cluster was formed:** Two-column counterpart of Group 6 (`guide|how-to|faq|tip|manual`), where half of sampled pages used a two-column health-tip or clinical-guide layout.

### 18. `group-18-drug-list-formulary-single-column-text` *(sampled in RSI Tier 1)*
- **Classification:** `drug list / formulary` × `single-column text` (Rank 18)
- **Scale:** 149 PDFs, **48,253 pages** (median 326, range 2–762), 766.3 MB
- **Complexity & consistency:** Median score `2.90` (p25–p75: `2.32–4.14`); **75% consistency** (`scanner` [CrawfordTech PDF/UA / Xerox Print App] `@ 612×792pt`)
- **Producers / page sizes / hosts:** `scanner` (112 — actually CrawfordTech/Xerox Print App!), `indesign` (17), `other` (16) | `612×792` (136), `612×816` (7), `630×810` (6) | `www.uhc.com` (149)
- **Sampled-page averages:** 214 words, 0.1 images (`img_ratio` 0.026), 69.6 drawings, 0.34 tables, `two_col` 0%, missing text 13.9% (blank/cover pages), 0.3 links, 3.0 font sizes
- **Full-doc table stats:** **31,623 table-like pages across 122 docs** (2,347 multi-page runs, 697 strict chains up to 9p, median 36 rows/page, up to 149 rows/page!)
- **Examples:** `pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf` (335p), `pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf` (335p), `pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf` (288p)
- **Why this cluster was formed:** Matched `pdl|drug-list|druglist|formulary|prescription-drug|updates-to-your-prescription`. Even though **65.5%** of all pages are dense multi-column drug tables, 2 of the 3 sampled pages (`first` = cover/intro, `last` = back cover/index) usually had no PyMuPDF ruled tables, so it fell through `table-heavy` to `single-column text`.

### 19. `group-19-studies-reports-articles-two-column-text`
- **Classification:** `studies / reports / articles` × `two-column text` (Rank 19)
- **Scale:** 57 PDFs, 574 pages (median 4, range 1–148), 96.2 MB
- **Complexity & consistency:** Median score `2.96` (p25–p75: `2.75–3.28`); **77% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (48), `adobe` (3), `other` (3) | `612×792` (48), `720×540` (2), `1224×792` (2) | `www.uhc.com` (51), `www.ebri.org` (2), `hcup-us.ahrq.gov` (1), 3 external
- **Sampled-page averages:** 408 words, 0.6 images (`img_ratio` 0.050), **2,567.0 drawings** (skewed by vector charts on a minority of sampled pages), 0.13 tables, `two_col` 52%, missing text 3.4%, 2.8 links, 5.9 font sizes
- **Full-doc table stats:** 196 table-like pages across 8 docs (32 multi-page runs, 13 strict chains up to 4p, median 18 rows/page)
- **Examples:** `Child-Well-Visit-Article-Questions-to-Ask.pdf` (1p), `financial-analysis-snapshot.pdf` (2p), `financial-analysis.pdf` (2p)
- **Why this cluster was formed:** Two-column counterpart of Group 9 (`study|report|article|survey|research|white-?paper|ey-|minutes|analysis`), mostly UHC InDesign brief articles and financial snapshots with 5.9 font sizes and two-column copy.

### 20. `group-20-newsletter-single-column-text`
- **Classification:** `newsletter` × `single-column text` (Rank 20)
- **Scale:** 60 PDFs, 423 pages (median 7, range 1–11), 86.2 MB
- **Complexity & consistency:** Median score `3.00` (p25–p75: `2.56–3.31`); **85% consistency** (`indesign @ 585×774pt`)
- **Producers / page sizes / hosts:** `indesign` (53), `other` (6), `word` (1) | `585×774` (57), `612×792` (3) | `www.uhc.com` (60, all under `communityplan/assets/plandocuments`)
- **Sampled-page averages:** 258 words, 1.3 images (`img_ratio` 0.188), **1,562.2 drawings**, 0.12 tables, `two_col` 0%, missing text 0%, 1.6 links, 5.0 font sizes
- **Full-doc table stats:** 1 table-like page across 1 doc
- **Examples:** `MS-CHIP-Newsletter-Winter-2022-ES.pdf` (7p), `RI-Medicaid-Newsletter-Spring-2024-ES.pdf` (8p), `KS-CHIP-Newsletter-Fall-2017-ES.pdf` (4p)
- **Why this cluster was formed:** Matched `newsletter` (highest-priority regex in `TYPES`) on the exact same `585×774pt` InDesign newsletter template as Group 24, landing in `single-column text` only when none of the 3 sampled pages satisfied `two_col` and fewer than 2 tripped `graphic-heavy`.

### 21. `group-21-flyer-brochure-one-pager-two-column-text`
- **Classification:** `flyer / brochure / one-pager` × `two-column text` (Rank 21)
- **Scale:** 44 PDFs, 117 pages (median 2, range 1–8), 40.0 MB
- **Complexity & consistency:** Median score `3.00` (p25–p75: `2.64–3.41`); **82% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (38), `other` (4), `word` (2) | `612×792` (42), `630×810` (1), `648×864` (1) | `www.uhc.com` (44)
- **Sampled-page averages:** 328 words, 0.4 images (`img_ratio` 0.084), 36.2 drawings, 0.15 tables, `two_col` 65%, missing text 2.1%, 3.0 links, 5.6 font sizes
- **Full-doc table stats:** 1 table-like page across 1 doc
- **Examples:** `Wellness-Program-Communications-Tips_Flier.pdf` (1p), `Eating-Mediterranean-Health-Tip-Flier-Spanish.pdf` (1p), `MI-Flyer-Annual-Care-Checklist-Male-EN.pdf` (3p)
- **Why this cluster was formed:** Two-column sibling of Group 8 (`flyer|flier|brochure|one-pager|...`) — mostly 1–3 page InDesign wellness fliers with 65% two-column sampled pages and 5.6 font sizes, below `graphic-heavy` image/drawing thresholds.

### 22. `group-22-member-handbook-getting-started-single-column-text`
- **Classification:** `member handbook / getting started` × `single-column text` (Rank 22)
- **Scale:** 124 PDFs, 8,828 pages (median 78, range 1–224), 112.6 MB
- **Complexity & consistency:** Median score `3.02` (p25–p75: `1.71–3.82`); **92% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (116), `word` (6), `pdfium` (1) | `612×792` (121) | `www.uhc.com` (122, `communityplan/assets/plandocuments`), `www.in.gov` (1), `www.medicare.gov` (1)
- **Sampled-page averages:** 156 words, 0.3 images (`img_ratio` 0.096), 37.2 drawings, 0.05 tables, `two_col` 0%, **missing text 22.0%** (image-only covers/blank backs!), 0.6 links, 2.8 font sizes
- **Full-doc table stats:** 357 table-like pages across 65 docs (59 multi-page runs, 49 strict chains up to 7p, median 17 rows/page)
- **Examples:** `VA-CCCPlus-Handbook-EN.pdf` (100p), `IN-Pathways-Handbook-ES.pdf` (100p), `MI-Certificate-of-Coverage-Medicaid.pdf` (48p)
- **Why this cluster was formed:** Matched `handbook|getting-started|member-guide|member-handbook` (full 80–200p state Medicaid Member Handbooks) with single-column layout. Ranked much lower than Group 14 (`3.02` vs `2.30`) because 22% of sampled pages (cover/back pages) had `< 20` words and incurred the `+6` no-text penalty!

### 23. `group-23-forms-two-column-text`
- **Classification:** `forms` × `two-column text` (Rank 23)
- **Scale:** 58 PDFs, 581 pages (median 6, range 1–74), 58.6 MB
- **Complexity & consistency:** Median score `3.02` (p25–p75: `2.62–3.51`); **50% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (39), `word` (12), `other` (4) | `612×792` (41), `1728×360` (5 — wide foldouts), `585×774` (2) | `www.uhc.com` (56), `downloads.aap.org` (1), `www.cms.gov` (1)
- **Sampled-page averages:** 301 words, 0.8 images (`img_ratio` 0.060), 48.2 drawings, 0.25 tables, `two_col` 52%, missing text 7.5%, 1.2 links, 4.0 font sizes
- **Full-doc table stats:** 112 table-like pages across 15 docs (25 multi-page runs, 4 strict chains up to 6p, median 15 rows/page)
- **Examples:** `KS-Gas-Mileage-Reimbursement-Driver-Form-EN.pdf` (5p), `CA-FI-TOC-COC-Form-Spanish-WEB.pdf` (7p), `KS-Gas-Mileage-Reimbursement-Driver-Form-ES.pdf` (5p)
- **Why this cluster was formed:** Two-column sibling of Group 2 (`form(?!ula)|reimbursement|claim|authorization|enrol`) for non-fillable static forms and bilingual member-info sheets with side-by-side columns (`two_col` = 52%).

### 24. `group-24-newsletter-two-column-text`
- **Classification:** `newsletter` × `two-column text` (Rank 24 — largest group by document count in the entire corpus!)
- **Scale:** **728 PDFs**, 6,140 pages (median 8, range 4–16), **1,706.0 MB (1.71 GB)**
- **Complexity & consistency:** Median score `3.05` (p25–p75: `2.56–3.59`); **95% consistency** (`indesign @ 585×774pt`)
- **Producers / page sizes / hosts:** `indesign` (697), `other` (31) | `585×774` (723), `627×816` (5) | `www.uhc.com` (728, all under `communityplan/assets/plandocuments`)
- **Sampled-page averages:** 247 words, 1.0 images (`img_ratio` 0.146), 358.0 drawings, 0.13 tables, `two_col` 51%, missing text 0%, 1.4 links, 4.4 font sizes
- **Full-doc table stats:** 52 table-like pages across 43 docs (9 multi-page runs, 1 strict chain, median 24 rows/page)
- **Examples:** `MO-Medicaid-Newsletter-Fall-2025-EN.pdf` (9p), `MO-Medicaid-Newsletter-Fall-2025-ES.pdf` (9p), `WA-Medicaid-Newsletter-Summer-2022-VT.pdf` (7p)
- **Why this cluster was formed:** Matched `newsletter` on UHC Community Plan's massive multi-state/multi-language seasonal member newsletter archive (all `585×774pt` InDesign), landing in `two-column text` (51% two-column sampled pages) rather than Group 20 (single-column) or Group 36 (graphic-heavy).

### 25. `group-25-guides-how-to-graphic-heavy`
- **Classification:** `guides / how-to` × `graphic-heavy` (Rank 25 — first `graphic-heavy` group)
- **Scale:** 6 PDFs, 37 pages (median 2, range 2–16), 9.5 MB
- **Complexity & consistency:** Median score `3.05` (p25–p75: `2.78–4.99`); **67% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (4), `adobe` (1), `other` (1) | `612×792` (6) | `www.uhc.com` (4), `www.ama-assn.org` (1), `www.optum.com` (1)
- **Sampled-page averages:** 288 words, 0.9 images (`img_ratio` 0.197), **923.1 drawings**, 0.07 tables, `two_col` 33%, missing text 6.7%, 2.9 links, 4.6 font sizes
- **Full-doc table stats:** 0 table-like pages
- **Examples:** `Health-Tip-Back-for-Health.pdf` (2p), `iesnp-care-advantage-guide.pdf` (12p), `Health-Tip-Healthy-Pregnancy-SP.pdf` (2p)
- **Why this cluster was formed:** Matched `guide|how-to|faq|tip|manual` where `>= half` of sampled pages exceeded `drawings > 150` (mean 923 vector drawings) or `img_ratio > 0.25`, routing these illustrated guides ahead of `two-column text` into `graphic-heavy`.

### 26. `group-26-provider-directory-single-column-text`
- **Classification:** `provider directory` × `single-column text` (Rank 26)
- **Scale:** 23 PDFs, **35,342 pages** (median 988, range 2–6,264), 184.9 MB
- **Complexity & consistency:** Median score `3.19` (p25–p75: `2.37–3.96`); **74% consistency** (`other @ 612×792pt`)
- **Producers / page sizes / hosts:** `other` (17), `scanner` (3), `word` (2) | `612×792` (23) | `www.uhc.com` (23, all under `communityplan/assets/plandocuments/providerdirectory/`)
- **Sampled-page averages:** 158 words, 0.3 images (`img_ratio` 0.120), 44.9 drawings, 0.00 tables, `two_col` 0%, **missing text 23.9%** (cover/divider pages), 0.3 links, 3.2 font sizes
- **Full-doc table stats:** **28,335 table-like pages across 22/23 docs** (1,266 multi-page runs, **8,902 strict chains up to 56 pages**, median 41 rows/page, max 136)
- **Examples:** `VA-Provider-Directory-Tidewater.pdf` (2,100p), `NY-Wellness4Me-Provider-Directory-Bronx.pdf` (1,996p), `NY-Wellness4Me-Provider-Directory-Upstate-East.pdf` (1,788p)
- **Why this cluster was formed:** Matched `directory`, but because provider directory listings have no ruled lines (`tables = 0.0`) and sampled `[first, middle, last]` pages hit unruled/single-column listing or blank/cover pages (23.9% missing text → pushed score up to `3.19`), it fell through `table-heavy` and `two-column text` to `single-column text`.

### 27. `group-27-provider-directory-graphic-heavy`
- **Classification:** `provider directory` × `graphic-heavy` (Rank 27)
- **Scale:** 17 PDFs, **23,152 pages** (median 1,048, range 200–4,264), 106.5 MB
- **Complexity & consistency:** Median score `3.24` (p25–p75: `2.90–5.11`); **100% consistency** (`other @ 612×792pt` — completely uniform Texas template!)
- **Producers / page sizes / hosts:** `other` (17) | `612×792` (17) | `www.uhc.com` (17, all Texas STAR/STAR+PLUS/STAR Kids under `communityplan/assets/plandocuments/providerdirectory/`)
- **Sampled-page averages:** 142 words, 0.4 images (**`img_ratio` 0.274**), 105.7 drawings, 0.00 tables, `two_col` 16%, missing text 15.7%, 0.5 links, 3.0 font sizes
- **Full-doc table stats:** **21,706 table-like pages across all 17/17 docs (93.8% of all pages!)** (387 multi-page runs, **9,109 strict chains up to 30 pages**, median 42 rows/page)
- **Examples:** `TX-Star-Plus-Provider-Directory-FtWorth.pdf` (1,504p), `TX-Star-Plus-Provider-Directory-Dallas.pdf` (2,076p), `TX-STAR-Provider-Directory-Corpus-Christi.pdf` (312p)
- **Why this cluster was formed:** Matched `directory` on Texas regional provider directories. Classified as `graphic-heavy` **purely as a 3-page sampling artifact**: the front/back covers carried large cover artwork (`img_ratio > 0.25` on `>= 2` of 3 sampled pages), even though >93% of interior pages are structured provider directory tables.

### 28. `group-28-drug-list-formulary-two-column-text`
- **Classification:** `drug list / formulary` × `two-column text` (Rank 28)
- **Scale:** 171 PDFs, 7,939 pages (median 53, range 3–327), 400.2 MB
- **Complexity & consistency:** Median score `3.34` (p25–p75: `3.19–4.67`); **43% consistency** (`scanner` [CrawfordTech PDF/UA / Xerox Print App] `@ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (89), `scanner` (74 — CrawfordTech/Xerox Print App), `word` (5) | `612×792` (85), `630×810` (67), `612×816` (19) | `www.uhc.com` (171)
- **Sampled-page averages:** 202 words, 0.6 images (`img_ratio` 0.022), 111.6 drawings, 0.59 tables, `two_col` 35%, missing text 10.3%, 0.2 links, 3.2 font sizes
- **Full-doc table stats:** **3,650 table-like pages across 153/171 docs** (430 multi-page runs, 400 strict chains up to 7p, median 34 rows/page, max 109)
- **Examples:** `pharmacy-pdl-access-3t-sept-2026.pdf` (63p), `pharmacy-pdl-access-4t-sept-2026.pdf` (63p), `pharmacy-pdl-essential-4t-may-2026.pdf` (68p)
- **Why this cluster was formed:** Two-column sibling of Group 18 (`pdl|drug-list|...`), comprising shorter 50–70p commercial PDLs whose two-column index or introductory pages triggered `two_col` (35% of sampled pages) while ruled tables appeared on `< half` of sampled pages (avg 0.59).

### 29. `group-29-notices-letters-addenda-two-column-text`
- **Classification:** `notices / letters / addenda` × `two-column text` (Rank 29 — largest group by total pages in Groups 1–30!)
- **Scale:** 83 PDFs, **78,420 pages** (median 810, range 10–3,635), 563.2 MB
- **Complexity & consistency:** Median score `3.35` (p25–p75: `3.23–3.39` — razor-tight); **95% consistency** (`none @ 630×810pt`)
- **Producers / page sizes / hosts:** `none` (79), `indesign` (2), `adobe` (2) | `630×810` (79), `612×792` (2), `792×1224` (2) | `www.uhc.com` (83: 79 under `content/dam/uhcdotcom/en/Legal/required-state-notices/ca-pd/`)
- **Sampled-page averages:** 381 words, 0.1 images (`img_ratio` 0.001), 18.3 drawings, 0.01 tables, `two_col` 34%, **missing text 26.1%** (cover/blank pages), 0.1 links, 3.8 font sizes
- **Full-doc table stats:** **64,545 table-like pages across 82/83 docs (82.3% of all pages!)** (3,378 multi-page runs, **29,703 strict chains up to 8 pages**, **median 58 rows/page**, max 132)
- **Examples:** `EICA00NA0271114.pdf` (82p), `EICA00NA0271117.pdf` (307p), `EICA00NA0271123.pdf` (447p)
- **Why this cluster was formed:** **Path-regex misclassification**: 79 of 83 PDFs are massive California two-column provider directories (`EICA00*.pdf`, 630×810pt, stripped producer metadata) hosted under `.../required-state-notices/ca-pd/`. Because `required-state-notices` matched `notice` (and `directory` was abbreviated `pd`), they clustered under `notices / letters / addenda` × `two-column text` instead of `provider directory` (Group 39).

### 30. `group-30-flyer-brochure-one-pager-graphic-heavy`
- **Classification:** `flyer / brochure / one-pager` × `graphic-heavy` (Rank 30)
- **Scale:** 26 PDFs, 49 pages (median 2, range 1–9), 23.4 MB
- **Complexity & consistency:** Median score `3.44` (p25–p75: `3.04–3.90`); **81% consistency** (`indesign @ 612×792pt`)
- **Producers / page sizes / hosts:** `indesign` (25), `other` (1) | `612×792` (22), `792×612` (2), `630×810` (1) | `www.uhc.com` (26)
- **Sampled-page averages:** 257 words, 1.2 images (**`img_ratio` 0.281**), **791.7 drawings**, 0.00 tables, `two_col` 14%, missing text 0%, 0.7 links, 5.1 font sizes
- **Full-doc table stats:** 2 table-like pages across 2 docs (median 14 rows/page)
- **Examples:** `FL-Maternity-BC-Before-Pregnancy-Flyer-ES.pdf` (2p), `FL-Maternity-BC-Before-Pregnancy-Flyer-HAI.pdf` (2p), `FL-Maternity-BC-Before-Pregnancy-Flyer-EN.pdf` (2p)
- **Why this cluster was formed:** Graphic-rich sibling of Groups 8 and 21 (`flyer|flier|brochure|one-pager|...`): short InDesign promotional/maternity flyers where full-bleed photos (`img_ratio` 0.281) and vector illustrations (792 drawings/page) tripped `graphic-heavy` on `>= half` of sampled pages.


---

## Groups 31–60 Verification, Table, Footnote & Quarantine Audit (297,978 Pages)

Full per-page audit across all **1,601 documents and 297,978 pages** in Groups 31–60 (100% have full `all_feat` in `similar_harness_features.json`; per-document counts saved in `data/groups_31_60_audit.json`). Combined with Groups 1–30, this completes the **4,429-PDF / 544,590-page** corpus audit.

### Headline totals (Groups 31–60 & Full Corpus)
- **Groups 31–60 consistency:** **1,257 / 1,601 docs (78.5%)** and **237,818 / 297,978 pages (79.8%)** match their assigned cluster layout (much cleaner than Groups 1–30's 66.0% doc / 49.5% page match).
- **Full corpus (Groups 1–60, 4,429 docs / 544,590 pages):** **3,123 / 4,429 docs (70.5%)** and **359,915 / 544,590 pages (66.1%)** match their cluster layout; **86,271 PyMuPDF ruled tables** across **70,618 pages** (**3,142 docs**); **1,479 / 10,225 inspected tables (14.5%)** have direct below-table footnotes; **13,861 quarantine pages** total (`5,504` non-table figures, `870` mixed table+image, `6,940` no-text/scanned, `547` widget pages).

### Key discoveries in Groups 31–60
- **Cleanest Tier 2 `table-heavy` clusters (≥93% doc consistent, minimal figure noise):** **G48** (100% doc / 99.1% page, 587 tables), **G52** (100% / 91.3%, 88 tables), **G42** (99.0% / 86.9%, 1,264 tables, 14.1% footnotes), **G50** (100% / 84.1%, 267 tables, 16.1% footnotes), **G32** (100% / 83.4%, 1,573 tables), **G51** (93.5% / 80.8%, 723 tables — quarantine 47 mixed table+image pages), **G38** (100% / 75.9%, 131 tables), and **G41** (97.7% / 73.1%, 979 tables, 21.8% footnotes).
- **Quarantine `G44` (`newsletter-table-heavy`):** Only 40.2% doc consistent — **115 non-table figure pages + 100 mixed table+image pages** out of 622 total pages.
- **Misclassified `scanned` groups (`G49` & `G56`):**
  - **G49 (`member-handbook-scanned-image-only`, 44 docs, 4,507p):** Only **4.5% (2/44 docs)** and **7.6% of pages (344p)** are actually scanned! 42 of 44 docs are native-text handbooks (with **1,476 ruled tables**) whose sampled front/back covers lacked text.
  - **G56 (`guides-scanned-image-only`, 6 docs, 958p):** Only **16.7% (1/6 docs)** and **5.6% of pages (54p)** are scanned; the rest are native-text guides with 275 tables and 162 figure pages.
  - **True scanned groups for Tier 3:** **G57** (84.9% no-text pages, 89.7% docs), **G55** (48.7% pages, 93.9% docs), and **G58** (47.0% pages, 80.0% docs).
- **Hidden table group in `G37` (`drug-list-graphic-heavy`):** Only **7.8% page / 20.0% doc** graphic-heavy — actually contains **895 ruled tables** (38/40 docs) with **34.4% footnotes per table** (24/40 docs reclassify to `table-heavy`).
- **`G39` (`provider-directory-two-column-text`, 173 docs, 274,043p):** Half of the entire corpus's pages; highly consistent (**97.1% doc / 83.7% page**), with 3,074 ruled tables and 1,185 no-text cover/divider pages.
- **All 3 `fillable-form` groups (`G47`, `G53`, `G54`) are 100.0% doc consistent** (`412` widget pages total, plus `114` in `G60` long tail, `5` in `G46`, `5` in `G55`, `2` in `G42`).

### Per-Group Consistency, Table, Footnote & Quarantine Audit (Groups 31–60)

| # | Group folder | Layout | Docs | Pages | Page match % | Doc match % | Ruled tables (docs) | Tables w/ fn (mean) | Non-table figs | Mixed tbl+img | No-text pgs | Widgets |
|---:|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 31 | `group-31-member-handbook-getting-started-graphic-heavy` | graphic | 8 | 74 | **14.9%** | **12.5%** | 12 (5d) | 0/9 (0.00) | 11p | 0p | 4p | 0 |
| 32 | `group-32-other-uhc-table-heavy` | table-heavy | 165 | 1,532 | 83.4% | 100.0% | **1,573** (165d) | 24/473 (0.06) | 3p | 20p | 48p | 0 |
| 33 | `group-33-forms-graphic-heavy` | graphic | 84 | 478 | 30.8% | 85.7% | 521 (8d) | 1/22 (0.09) | **174p** | 18p | 13p | 0 |
| 34 | `group-34-notices-letters-addenda-table-heavy` | table-heavy | 7 | 61 | 54.1% | 71.4% | 35 (7d) | 0/47 (0.00) | 0p | 4p | 1p | 0 |
| 35 | `group-35-summary-benefits-plan-documents-graphic-heavy` | graphic | 18 | 122 | 34.4% | 77.8% | 136 (3d) | 3/3 (1.00) | 45p | 9p | 8p | 0 |
| 36 | `group-36-newsletter-graphic-heavy` | graphic | 201 | 1,539 | 33.1% | **39.3%** | 292 (145d) | 1/68 (0.01) | **647p** | **99p** | 30p | 0 |
| 37 | `group-37-drug-list-formulary-graphic-heavy` | graphic | 40 | 924 | **7.8%** | **20.0%** | **895** (38d) | **65/189** (0.34) | 89p | 24p | 11p | 0 |
| 38 | `group-38-guides-how-to-table-heavy` | table-heavy | 41 | 112 | 75.9% | 100.0% | 131 (41d) | 6/60 (0.12) | 1p | 14p | 1p | 0 |
| 39 | `group-39-provider-directory-two-column-text` | two-col | 173 | **274,043** | 83.7% | 97.1% | **3,074** (166d) | 54/901 (0.06) | 150p | 0p | **1,185p** | 0 |
| 40 | `group-40-individual-family-plan-ifp-docs-graphic-heavy` | graphic | 5 | 25 | 72.0% | 100.0% | 2 (2d) | 0/0 (0.00) | 18p | 0p | 0p | 0 |
| 41 | `group-41-drug-list-formulary-table-heavy` | table-heavy | 44 | 684 | 73.1% | 97.7% | **979** (44d) | **42/193** (0.22) | 2p | 0p | 2p | 0 |
| 42 | `group-42-forms-table-heavy` | table-heavy | 195 | 1,065 | 86.9% | 99.0% | **1,264** (195d) | **75/533** (0.21) | 14p | 28p | 3p | **2** |
| 43 | `group-43-flyer-brochure-one-pager-table-heavy` | table-heavy | 46 | 150 | 61.3% | 97.8% | 106 (46d) | 2/32 (0.09) | 8p | 23p | 0p | 0 |
| 44 | `group-44-newsletter-table-heavy` | table-heavy | 82 | 622 | 42.1% | **40.2%** | 274 (82d) | 4/56 (0.32) | **115p** | **100p** | 0p | 0 |
| 45 | `group-45-other-uhc-graphic-heavy` | graphic | 31 | 194 | 23.2% | 58.1% | 133 (13d) | 0/113 (0.00) | 48p | 2p | 41p | 0 |
| 46 | `group-46-studies-reports-articles-graphic-heavy` | graphic | 18 | 565 | 31.2% | 55.6% | 470 (13d) | **10/36** (0.36) | **192p** | 13p | 10p | **5** |
| 47 | `group-47-other-uhc-fillable-form` | fillable | 14 | 65 | 87.7% | 100.0% | 20 (8d) | 1/12 (0.08) | 7p | 2p | 1p | **58** |
| 48 | `group-48-provider-directory-table-heavy` | table-heavy | 12 | 588 | **99.1%** | 100.0% | 587 (12d) | 1/53 (0.02) | 0p | 1p | 2p | 0 |
| 49 | `group-49-member-handbook-getting-started-scanned-image-only` | scanned | 44 | 4,507 | **7.6%** | **4.5%** | **1,476** (41d) | 1/100 (0.05) | 9p | 6p | 344p | 0 |
| 50 | `group-50-summary-benefits-plan-documents-table-heavy` | table-heavy | 33 | 252 | 84.1% | 100.0% | 267 (33d) | **22/137** (0.23) | 2p | 7p | 4p | 0 |
| 51 | `group-51-studies-reports-articles-table-heavy` | table-heavy | 46 | 473 | 80.8% | 93.5% | **723** (46d) | 21/175 (0.15) | 8p | **47p** | 10p | 0 |
| 52 | `group-52-member-handbook-getting-started-table-heavy` | table-heavy | 9 | 206 | 91.3% | 100.0% | 88 (9d) | 0/11 (0.00) | 0p | 0p | 12p | 0 |
| 53 | `group-53-forms-fillable-form` | fillable | 69 | 236 | 76.7% | 100.0% | 207 (56d) | 14/88 (0.17) | 12p | 22p | 1p | **181** |
| 54 | `group-54-studies-reports-articles-fillable-form` | fillable | 5 | 192 | 90.1% | 100.0% | 212 (5d) | 3/26 (0.19) | 52p | 14p | 4p | **173** |
| 55 | `group-55-forms-scanned-image-only` | scanned | 33 | 152 | 48.7% | 93.9% | 8 (5d) | 0/2 (0.00) | 13p | 0p | **74p** | **5** |
| 56 | `group-56-guides-how-to-scanned-image-only` | scanned | 6 | 958 | **5.6%** | **16.7%** | 275 (5d) | 2/14 (0.29) | **162p** | 9p | 54p | 0 |
| 57 | `group-57-other-uhc-scanned-image-only` | scanned | 29 | 219 | 84.9% | 89.7% | 11 (7d) | 0/7 (0.00) | 11p | 1p | **186p** | 0 |
| 58 | `group-58-summary-benefits-plan-documents-scanned-image-only` | scanned | 5 | 230 | 47.0% | 80.0% | 2 (2d) | 0/1 (0.00) | 78p | 0p | **108p** | 0 |
| 59 | `group-59-long-tail-text-layouts` | text tail | 59 | 1,533 | 71.2% | 94.9% | 584 (20d) | 12/79 (0.20) | 57p | 6p | 68p | 0 |
| 60 | `group-60-long-tail-other-layouts` | other tail | 79 | 6,177 | 22.0% | 82.3% | **1,941** (63d) | **81/297** (0.42) | **196p** | **84p** | 80p | **114** |

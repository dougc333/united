# 500k pages Demo

The pdfs come from a crawl of www.uhc.com. There are 4400 pdf files and 544k pages. 

How to build a RAG system for 1M pages with a limited budget. 

| **Pipeline**                                  | **Pricing Basis**                                                                                   | **Est. Cost (1 Pass)** | **Cost to Re-Run After a Fix** |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------- | ---------------------- | ------------------------------ |
| Pure VLM — Gemini 2.5 Flash                   | $0.30/$2.50 per 1M tokens standard; 50% off Batch (LiteLLM Pricing)                                 | $560 (batch) – $1,120  | $560 – $1,120                  |
| Pure VLM — Gemini 3.8 Flash                   | $0.75/$3.75 per 1M tokens through Dec 2026; doubles Jan 2027 (Google AI Studio, Gemini API Pricing) | $920 (batch) – $1,840  | $920 – $1,840                  |
| Mistral OCR 3 / 4.1                           | $2/1k pages (OCR 3) or $4/1k pages (OCR 4.1); 50% off Batch (Mistral Docs, Mistral OCR Pricing)     | $1,089 – $2,178        | $1,089 – $2,178                |
| LlamaParse (Layout / Tables)                  | $1.25/1k (Fast) to $5/1k (Layout/tables) (LlamaParse Pricing)                                       | $681 – $2,723          | $681 – $2,723                  |
| AWS Textract (Tables)                         | $15/1k pages for Tables (LlamaParse Pricing)                                                        | $8,169                 | $8,169                         |
| Self-Hosted Docling (Cloud GPU)               | 1× L4/A10G GPU (\~$0.70–$1.00/hr, \~2–5 pages/sec)                                                  | $25 – $75              | $25 – $75                      |
| Hybrid (PyMuPDF + Docling + VLM on hard 3–5%) | Free PyMuPDF + GPU Docling + Batch VLM on \~15k–25k hard pages                                      | $40 – $130             | $0 – $30 (only changed pages)  |

From the cost table we can see the only way to maintain a <500$> budget for 1 pass is a pymupdf docling pipeline. 

plan.md
There are separate phases to the pipeline, accurate bounding box determination of tables and figures then accurate extraction of tables to md or csv and for figures conversion of histogram with annotated text details to tables. This is public data and a demo only so we aren’t going to spend more than 100$ and the goal is to process sections or groups of documents so we can extrapolate 500k page and 1M -10M page performance. This is an architecture demo  of RSI, student teacher where student LLM does the PNG/HTML correction loop and the teacher does the bounding box determination for difficult cases and to get teh RSI loop to converge



1) Categorize and group the 4400 pdfs. 
The 4,429 PDFs total 544,590 pages. I summed the page counts from similar_harness_features.json, which has a count for every PDF.

Median: 8 pages per PDF.
Longest: 7,420 pages. The next four are 7,184, 6,264, 4,972 and 4,592, all provider directories (NC, KS, TX and IN).
Skew: 164 PDFs are over 1,000 pages, and together they hold 356,098 pages, about 65% of the total. The other 4,265 PDFs hold 188,492 pages.

1) similar_harness_scan.py reads every PDF and writes similar_harness_features.json. It's slow (a pool of 9 processes over 4,429 PDFs). You only need it again if the PDFs change.
2) similar_harness_report.py writes similar_harness_spec.md, the ranked group table. It's optional for making folders, because the next steps don't read it. similar_harness_groups.py only checks it against what it recomputes.
3) similar_harness_groups.py is a read-only check. It prints the groups, confirms the ranking is repeatable and compares the result to the built folders.
4) make_group_dirs.py --tail --write creates the missing group-NN-* folders. It needs the features file from step 1, because it recomputes the groups from it. Run it without --write first to see what it would create.











There is a streamlit app here but I removed the docs. README.md files written by AI are incomprenhensble.

## Docling throughput: measured

Same workload on each machine unless noted: whole PDFs converted through `docling-serve` (`do_ocr=false`, `do_table_structure=true`, no page range), 3 PDFs in parallel, server warm, 99 PDFs from groups 01–03 (`colab/pdfs100.zip`). Benchmark script: `colab/bench_whole.py`; the T4 numbers come from the original run in `colab/docling_md_l4.ipynb`.

| Machine | Pages | Wall | s / PDF | s / page | Pages / s | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| Colab T4 (High-RAM) | 545 | 207 s | 2.09 | 0.38 | 2.6 | 1 (504 gateway timeout) |
| Colab L4 | 582 | 193 s | 1.93 | 0.33 | 3.0 | 0 |
| Mac, local `docling-serve` (groups 04–30 scoring run, different PDFs) | | | | ~1.03 | ~1.0 | 1 of 1,329 |

- The L4 is about 13% faster per page than the T4 (0.33 vs 0.38 s). Docling's models are small, so most of the time is PDF parsing and HTTP, not GPU inference; a bigger GPU would mainly help through extra CPU cores and more parallel workers.
- The L4 run converted 37 more pages than the T4 run: the one PDF that timed out on the T4 completed here, and the T4 count excludes it.
- The Mac row is a different PDF set (groups 04–30) and was measured through the Temporal workflow, so treat it as an order of magnitude, not a controlled comparison.
- A100 was not measured: Colab had no capacity for it when we tried, and the L4 was judged good enough.
- At 0.33 s/page, the 70,450 table pages would take about 6.5 h and all 544,590 pages about 50 h on one L4. The cost table above assumed 2–5 pages/s on an L4; 3.0 pages/s measured sits inside that range.
- Page-by-page conversion (one single-page PDF per request, which is how the table-page packages are built) has not been timed yet; I will add it once the page job has run.

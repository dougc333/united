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
### Table-page job (page.md for 70,450 pages), Colab L4

Single pages of the same PDFs, `colab/run_pages.py`, local `docling-serve` on 127.0.0.1 inside the Colab VM (offline models; only the GCS bucket is reached over the network). VM: 12 cores, 52 GB RAM, L4 24 GB. Rates are pages written to disk per second, counted from the output files, not from the job's own counter.

| Setup | Pages / s | GPU util | Note |
| --- | --- | --- | --- |
| 1 server, 3 threads, 1 page per request | 1.4 | low | first attempt; est. 14 h for all pages |
| 1 server, 8 workers, 8 threads, 16 pages per request, batch 16/64 | 0.6 | 16% | one Python process at ~127% CPU: extra workers did not help |
| 4 servers (ports 5002-5005), 12 threads, 8 pages per request | 6.4 | 99%, 12.4 of 22.5 GB | 385 pages in 60 s, 0 errors; RAM 14 of 53 GB, CPU load ~6 of 12 |
| **6 servers (ports 5002-5007), 18 threads, 8 pages per request** | **8.1** | **100%, 18.7 of 22.5 GB** | 485 pages in 60 s, 0 errors, CPU load ~9.5 of 12; est. ~2.3 h for all 70,450 pages |

**Progress of the full run (6 servers), counted from written files:**

| Time (UTC, 2026-12-09) | Files written | Rate | Content at the time |
| --- | --- | --- | --- |
| 17:44-17:46 | 3,582 | 8.1 pages/s (485 in 60 s) | plan documents, text-light tables |
| 17:46-18:01 | 10,823 | 7.9 pages/s | plan documents |
| 18:01-18:17 | 12,871 | 2.2 pages/s | provider directories (`findaprovider`), dense tables |
| 18:17-18:18 | 12,871+53 | 1.8 pages/s (53 in 30 s) | `WI-NWProvDir`, pages 564-573 |
| 19:03-19:22 | 16,034 to 17,741 (bucket count, lags the VM by up to 5 min) | 1.5 pages/s | provider directories / formularies; 2 errors (504 timeouts, retry at end) |
| 19:22-19:42 | 17,741 to 19,448 | 1.4 pages/s (1.2-1.7 between checks) | pharmacy formularies; 4 errors total, all 504 gateway timeouts on single pages (retry at end) |
| 19:42-20:02 | 19,448 to 21,557 | 1.8 pages/s (1.6-2.2 between checks) | pharmacy formularies; 5 errors total, all 504 gateway timeouts on single pages (retry at end); all 6 servers healthy |
| 20:02-20:22 | 21,557 to 24,197 | 2.2 pages/s | 5 errors total (unchanged), all 504 gateway timeouts on single pages (retry at end) |
| 20:22-20:42 | 24,197 to 28,207 | 3.3 pages/s (2.8-4.0 between checks) | 5 errors total (unchanged), all 504 gateway timeouts on single pages (retry at end) |
| 20:42-21:02 | 28,207 to 30,845 | 2.2 pages/s | 5 errors total (unchanged), all 504 gateway timeouts on single pages (retry at end) |
| 21:02-21:22 | 30,845 to 33,669 | 2.4 pages/s | 5 errors total (unchanged), all 504 gateway timeouts on single pages (retry at end) |
| 21:22-21:42 | 33,669 to 36,383 | 2.3 pages/s | 5 errors total (unchanged), all 504 gateway timeouts on single pages (retry at end) |
| 21:42-21:57 | 36,383 to 38,940 (38,118 in the bucket; 38,940 counted on the VM at 21:56:51) | 2.3-2.9 pages/s | 5 errors total (unchanged). Browser disconnected from Colab around 21:51; the VM stayed up and the job kept running. Bucket syncs now take 13-19 min, so the bucket count lags the VM. |
| 21:57-22:04 | 39,060 to 39,977 (bucket; synced up to 22:04:12) | 2.3 pages/s (job log: 909 pages in 400 s) | 5 errors total (unchanged) |
| 22:04-22:22 | 39,977 to 42,017 (bucket; synced up to 22:17:42) | 2.9 pages/s (job log: 2,056 pages in 809 s = 2.5; bucket count 3.2 over the last 10.7 min) | 5 errors total (unchanged); VM had 42,435 files at 22:20:32, i.e. ~420 not yet synced |
| 22:22-22:42 | 42,017 to 45,225 (bucket; synced up to 22:38:09) | 2.5 pages/s | 5 errors total (unchanged) |
| 22:42-23:02 | 45,225 to 48,389 (bucket; synced up to 22:58:57) | 2.6 pages/s | 5 errors total (unchanged) |
| 23:16 | 51,333 files | restarted with the HTML patch | new pages now also write page-NNN.html; 0 errors after restart |
| 23:02-23:22 | 48,389 to 50,583 (bucket; last sync 23:13, before the restart) | about 1.8 pages/s by bucket count (lags the VM, which had 51,529 at 23:19) | 5 errors in bucket file (stale; restart cleared the VM's) |
| 23:22-23:42 | 50,583 to 55,256 (bucket; synced 23:38; 4,233 now also have .html) | about 3.9 pages/s by bucket count (includes sync catch-up from the 23:13 lag) | 0 errors on the VM since the restart (bucket still holds the 5 old ones) |
| 23:42-00:02 | 55,256 to 56,995 (bucket; synced 23:53; 6,710 have .html) | 1.45 pages/s by bucket count (sync lag); 2.7 pages/s since the 23:18 restart by the job's own count | 0 errors on the VM (bucket file still holds the 5 old ones) |
| 00:02-00:22 | 56,995 to 59,316 (bucket; synced 00:16; 10,276 have .html) | 1.9 pages/s by bucket count; 1.7 pages/s by the job's own count since the last sync (slower content) | 1 error (IFP1432766-MO-PDL.pdf p18, 504 timeout; rerun at end) |
| 00:22-00:42 | 59,316 to 63,076 (bucket; synced 00:39; 15,750 have .html) | 3.1 pages/s by bucket count (some sync catch-up); 2.65 pages/s by the job's own count | 1 error (unchanged: IFP1432766-MO-PDL.pdf p18) |
| 00:42-01:02 | 63,076 to 67,360 (bucket; synced 00:56; 21,932 have .html) | 3.6 pages/s by bucket count; 4.3 pages/s by the job's own count (faster content) | 1 error (unchanged: IFP1432766-MO-PDL.pdf p18) |
| 01:02-01:22 | 67,360 to 70,449 (bucket; **job finished 01:15:33**; 26,941 have .html) | 3.1 pages/s by bucket count over the 20 min (job ended at 01:15) | 1 error, never resolved: IFP1432766-MO-PDL.pdf p18 (504); 70,449 of 70,450 pages written |
| 01:22-01:40 | **70,450 of 70,450 `.md`** (page 18 rerun at 01:35, 0 errors); 28,516 have .html | page job complete; HTML pass (HTML_ONLY=1) started about 01:35 | 0 (the bucket's old _errors.jsonl line is stale) |
| 01:40-02:02 (HTML pass) | `.md` 70,450 (complete); `.html` 31,605 in bucket (was 28,516) | HTML: 3,089 files in 22 min by bucket count (2.3 pages/s, Colab + Mac backfill, bucket lags); job's own count 2.5 pages/s (01:46 to 01:55) | 0 errors |
| 02:02-02:17 (HTML pass) | `.html` 33,685 in bucket (was 31,605) | 2.2 files/s by bucket count: Colab about 1.7/s (job's own count, 02:02-02:13) plus Mac backfill about 0.5/s | 0 errors |
| 02:17-02:25 (HTML pass) | `.html` 34,473 in bucket (was 33,685) | 1.7 files/s by bucket count (Colab about 1.2/s by the job's own count 02:13-02:22, Mac about 0.5/s); slower content | 0 errors |
| 02:25-02:42 (HTML pass) | `.html` 35,421 in bucket (was 34,473) | 0.9 files/s by bucket count (bucket lags); job's own count 1.4 pages/s (02:22-02:30); Mac about 0.3/s | 0 errors |
| 02:42-03:02 (HTML pass) | `.html` 37,433 in bucket (was 35,421) | 1.6 files/s by bucket count (Colab about 1.2/s by the job's own count, Mac about 0.4/s); the 6 docling-serve processes are CPU-bound at about 140% each | 0 errors |
| 03:02-03:36 (HTML pass) | `.html` 39,547 in bucket (was 37,433) | Colab paused 03:19-03:33 for a final sync (a G4 switch was planned, then not possible) and restarted on the same L4 at about 03:33; Mac backfill about 0.5/s meanwhile | 0 errors |
| 03:36-04:00 (HTML pass) | `.html` 41,862 in bucket (was 39,547) | 2.2 files/s by bucket count (17.5 min): Colab about 1.8/s, Mac about 0.4/s; Colab restarted on the L4 about 03:36 | 0 errors |
| 04:00-04:22 (HTML pass) | `.html` 46,429 in bucket (was 41,862) | 3.4 files/s by bucket count (22.5 min): Colab about 2.8/s, Mac about 0.6/s | 0 errors |
| 04:22-04:42 (HTML pass) | `.html` 49,090 in bucket (was 46,429) | 2.2 files/s by bucket count (20 min): Colab about 1.7/s, Mac about 0.5/s | 0 errors |
| 04:42-05:02 (HTML pass) | `.html` 51,856 in bucket (was 49,090) | 2.3 files/s by bucket count (20 min): Colab about 1.7/s, Mac about 0.6/s; browser disconnected 04:48-04:54 but the VM kept running | 0 errors |
| 05:02-05:10 (HTML pass) | `.html` 53,552 in bucket (was 51,856) | 3.4 files/s by bucket count (8 min): Colab about 2.9/s, Mac about 0.5/s | 0 errors |
| 05:10-05:22 (HTML pass) | `.html` 55,107 in bucket (was 53,552) | 2.2 files/s by bucket count (11.7 min): Colab about 1.7/s, Mac about 0.5/s | 0 errors |
| 05:22-05:33 (HTML pass) | `.html` 56,335 in bucket (was 55,107) | 1.8 files/s by bucket count (11 min): Colab about 1.2/s, Mac about 0.7/s | 0 errors |
| 05:33-05:42 (HTML pass) | `.html` 57,505 in bucket (was 56,335) | 2.2 files/s by bucket count (9 min): Colab about 1.4/s, Mac about 0.8/s | 0 errors |
| 05:42-06:22 (HTML pass) | `.html` 64,230 in bucket (was 57,505 at 05:42) | 2.8 files/s by bucket count over 40 min (3.7/s 05:42-05:57, 2.7/s 06:02-06:22); Mac about 1.0/s, Colab about 1.7-2.7/s | 0 errors; browser disconnected about 05:50-06:20, VM kept running |
| 06:22-06:42 (HTML pass) | `.html` 66,876 in bucket (was 64,230) | 2.2 files/s by bucket count (20 min): Colab about 1.7/s, Mac about 0.5/s | 0 errors |
| 06:42-07:02 (HTML pass) | `.html` 69,283 in bucket (was 66,876) | 2.0 files/s by bucket count (20 min): Colab about 1.7/s, Mac about 0.3/s | 0 errors |
| 07:02-07:20 (HTML pass) | **70,450 of 70,450 `.html` (and `.md`)**; Colab job finished 07:07:13 | HTML pass complete; Mac backfill stopped (it had written about 21,500 of the files) | 0 errors on Colab; the Mac workflow had 5 chunk-level 504 timeouts, all on pages Colab also converted |

- 0 errors so far; all six servers healthy. The rate depends on the content, not on the setup: dense directory and formulary tables are about 4x slower per page than plan documents.
- Six very large directory PDFs hold 4,433 of the 70,450 pages (the biggest has 2,872); the pharmacy formulary PDFs (~750 table pages each) come later. Estimate for the remainder: 2 to 4 hours; the final figure will replace this when the run finishes.

- One docling-serve process is CPU-bound in Python, so running several servers side by side, each with a share of the cores, is what fills the GPU. Each server holds about 3 GB of GPU memory. Going from 4 to 6 servers added 27% (6.4 to 8.1 pages/s); "GPU util 99%" only means a kernel was running, not that the GPU was saturated. A 7th server would not fit comfortably in 22.5 GB, and CPU load is already ~9.5 of 12 cores.
- Docling defaults are `page_batch_size=4`, `elements_batch_size=16`, one document at a time; raising them on a single server did not help.
- Do not trust the job's own `done` counter for rate: it counts pages skipped on resume. Count `*.md` files instead.
- PDFium is not thread-safe: all pypdfium2 calls in the job run under one lock.
- Single-page requests are slower per page than whole-PDF requests (0.33 s/page on the same L4, 3.0 pages/s), so 6.4 pages/s from four servers is about 2x the single-server whole-PDF rate.

### Total time for the 70,450 table pages on the Colab L4 (UTC, 2026-12-09 to 2026-12-10)

| Pass | Started | Finished | Elapsed | Average |
| --- | --- | --- | --- | --- |
| Markdown (`page-NNN.md`), 6 servers | 17:44 | 01:15 (page 18 of one PDF rerun at 01:35) | **about 7.5 h** | about 2.5 pages/s |
| HTML (`page-NNN.html`), `HTML_ONLY=1`, plus the Mac backfill | about 01:35 | 07:07 | **about 5.5 h** | 2.0 pages/s combined (Colab 1.4) |
| Both | 17:44 | 07:07 | about 13.4 h wall, including restarts and a 14 min final sync | |

- The 7.5 h is the markdown pass only. The HTML pass was a separate run afterwards, because the first 51,300 pages were converted before HTML export was added.
- Page PNGs were not produced by this job, so there is no PNG timing. PNG/HTML for the figure pages is still to do.

### HTML conversion (page-NNN.html for the 70,450 table pages): measured

Docling HTML is `DoclingDocument.export_to_html(page_no=k)` on the same JSON the markdown pass already received, so it adds no extra conversion. Pages finished before the patch (about 51,300) had markdown only and were backfilled in a second pass: `HTML_ONLY=1` on Colab, plus a Temporal workflow (`united-html-backfill`) on the Mac. Colab and the Mac write to the same bucket paths; the Colab pass skips any page that already has HTML.

| Where | Setup | Pages/s | Notes |
| --- | --- | --- | --- |
| Colab L4, `HTML_ONLY=1` | 6 docling-serve (2 workers each), 18 threads, chunk 8 | **1.4 average** (1.2 to 2.9 by content) | CPU-bound: each server at 136-145% CPU (about 8.5 of 12 cores), the job process at 9.6%, so the HTML export is not the bottleneck |
| Mac backfill (workflow) | 1 docling-serve on CPU, 3 PDFs at a time, chunk 8 | **0.6 average** (0.3 early on small PDFs, 0.5 to 0.8 later) | about 90% CPU busy; more parallelism does not help |
| Both together | | **2.0 average, 2.2 typical** | 28,516 to 57,505 `.html` files in 4 h 02 min (01:40 to 05:42 UTC), including a 14 min pause for a final sync |

- **Compared with markdown:** the markdown pass averaged 2.5 pages/s on the same 6 servers (up to 4.3 on light content). The HTML pass on Colab averaged 1.4. I did not isolate why: the HTML export itself is cheap (the job process is at 9.6% CPU), so the likely cause is that the pages left for this pass are heavier on average, but that is an inference, not a measurement.
- **Content decides the rate**, as in the markdown pass: dense directory and formulary pages run at 1.2 pages/s on Colab, light plan documents at 2.9 pages/s.
- **Mac vs Colab:** the Mac is about 8 times slower than Colab at the same job (0.3 to 0.75 against 2.5 pages/s), because it has no GPU and one server.
- **Do not trust the job's `done` counter** during the HTML pass either: it counts skipped pages. Count `*.html` files in the bucket; the bucket lags the VM by 5 to 15 minutes.
- **Fast restart:** a restart on the same L4 cost 14 minutes (final sync, then a bucket-to-VM sync of about 110,000 files before conversion resumes). A fresh VM restores from the `cache/` tarballs (see below) with no model download and no PyPI traffic.
- **Verification:** `POST /api/verify` (correction server, :8791) scores any of these HTML files against its source page without a model. On 60 random pages the median word recall was 0.977 and 75% reached 0.95; a few pages were empty or lost a whole table, which is what the check is for.

## Fast restart of the Colab job on a new VM

`colab/prep_cache.sh` (run once on the live VM) saves two tarballs to `gs://<bucket>/cache/`: the Docling model cache (`models_cache.tgz`, about 0.5 GB) and a wheelhouse of docling-serve and its dependencies (`wheels.tar`, about 0.8 GB, without torch/nvidia/triton, so the new image keeps its own GPU libraries). `colab/bootstrap_pages.sh` on a fresh VM then restores both with no Hugging Face or PyPI traffic, and falls back to them only if the tarballs are missing:

```bash
NSERVERS=30 THREADS=60 HTML_ONLY=1 bash bootstrap_pages.sh      # defaults: 6 servers, 18 threads, markdown pass
```

Sizing: each docling-serve uses about 1.4 CPU cores, 3 GB of GPU memory and 4.7 GB of RAM on the L4 VM; the CPU is the limit, so `NSERVERS` is about 0.6 x cores. Run `nproc` first.

## Table extraction with a corrective LLM loop

`src/correct/` is a FastAPI server (port 8791) that takes a **PNG/JPEG or a single-page PDF** containing a table, sends the page image to a vision LLM, and repeats up to `max_loop` rounds until the result is verified or stops improving. It returns the final HTML plus every table as a grid, markdown and CSV.

```bash
bin/py -m uvicorn server:app --app-dir src/correct --port 8791        # needs NOUS_API_KEY (or CORRECT_BASE_URL / CORRECT_API_KEY_ENV / CORRECT_MODEL)
curl -s localhost:8791/api/extract -F file=@table.png -F mode=text   -F max_loop=3
curl -s localhost:8791/api/extract -F file=@page.pdf  -F mode=visual -F max_loop=4 -F include_render=true
```

| mode | what you get | how each round is checked |
| --- | --- | --- |
| `text` | text equivalent: clean HTML (headings, lists, tables with colspan/rowspan) | word overlap against the PDF text layer, or Tesseract OCR for images and scans; the loop rejects candidates that lose words or invent text, and a draft with no table always gets at least one model round |
| `visual` | visual equivalent: HTML with a safe subset of inline CSS (borders, shading, alignment, bold, widths) | each candidate is rendered back to an image (PyMuPDF) and compared with the source by layout similarity; the model also sees its own rendering next to the source |

Other form fields: `target` (stop early), `page` (for a multi-page PDF), `draft` (starting point), `save` (writes HTML and one CSV per table under `table-extraction/corrections/uploads/`). The older `POST /api/correct` still works on PDFs already under `pdfs/`. Tests use fake models, no network: `bin/py -m unittest tests.test_extract_tables tests.test_correct_loop`.

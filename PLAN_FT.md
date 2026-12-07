# Fine-Tuning a Document Layout Understanding (DLU) Model on `/Users/dc/united`

End-to-end plan and step-by-step instructions to fine-tune a domain-specific **Document Layout Understanding (DLU)** model using the human-verified gold boxes, Teacher VLM pseudo-labels, and quality-gated silver extractions already on disk in `/Users/dc/united`.

**Goal:** Replace brittle global heuristics and cut paid Vision Teacher escalations (`~$0.0005`/page) from ~17% down to `< 3%` by running a fast, locally fine-tuned DLU model (`$0` marginal cost) that detects tables, footnotes, figures, and form grids across all 6 UHC layout classes—then feeds tight `clip=` bounding boxes directly into PyMuPDF (`src/table/extract.py`).

---

## 1. Choose the Right DLU Track (or Combine Both)

| Track | Model Family | Best For | Inference Speed & Cost | Recommended Starting Checkpoint |
|---|---|---|---|---|
| **Track A (Primary): Fast Object Detector** | **DocLayout-YOLO** or **RT-DETR** (exported to ONNX / CoreML) | Bounding-box detection (`table`, `table_with_footnote`, `figure`, `form_grid`) on all 544k pages before PyMuPDF `find_tables(clip=...)` | ~15–40 ms/page on Apple Silicon / CPU (`$0`) | `juliozhao/DocLayout-YOLO-DocStructBench` or `PekingU/rtdetr_r50vd_coco_o365` |
| **Track B (Secondary): Compact VLM LoRA** | **Qwen2.5-VL-3B / 7B** (LoRA via `mlx-vlm` / Unsloth) or **Fireworks SFT** | Hard/borderless pages, scanned OCR pages (`groups 49, 55–58`), and graphic-heavy figure-to-table conversion | ~250–600 ms/page local GPU/MLX (`$0`) or low-cost serverless | `Qwen/Qwen2.5-VL-3B-Instruct` or `Qwen/Qwen2.5-VL-7B-Instruct` |

**Recommended order:** Fine-tune **Track A first** (smallest data requirement, fastest inference, plugs directly into `src/table/extract.py` as a `clip=` box proposer), then optionally fine-tune **Track B** on the remaining uncertain tail + figures.

---

## 2. Training Data Inventory Already in `/Users/dc/united`

Combine the repo's existing artifacts into a **4-tier curriculum** weighted by label reliability:

| Tier | Source Files on Disk | Volume | Exact Fields Available | Use in Fine-Tuning |
|---|---|---|---|---|
| **Tier 1: Human Gold** | `dedup/gold-boxes.json` + `dedup/seed-set.json` | **135 pages** (`95 dev` / `40 holdout`) across all 6 base templates | `pdf`, `page`, `boxes[].bbox` (PDF pts), `status` (`confirmed`/`edited`/`no_table`), `note` (`figure`), `layout`, `split` | **`dev` (95p):** high-weight fine-tune / final polish.<br>**`holdout` (40p): STRICTLY FROZEN for evaluation only.** |
| **Tier 2: Teacher VLM Pseudo-Labels** | `dedup/teacher-cache.json` + `dedup/rsi-repair-10-11-12.json` | **1,081 pages** (`500` Gemini 2.5 Flash + `581` Fireworks DeepSeek V4.1 Flash) | `boxes[].bbox` (PDF pts), `raw` JSON with `box_2d` (`[y0, x0, y1, x1]` 0–1000), `has_footnote`, `reason` | Primary supervised set for hard/ambiguous tables + hard negatives (`tables: []` on prose/form pages). |
| **Tier 3: Gated Silver Self-Training** | `table-extraction/pymupdf/*/*/layout.json`, `tables.json`, `dedup/chunks-ready.jsonl` | **2,200+ PDFs** (groups `01–26`, growing to all 60 groups) | `bbox`, `table_bottom`, `footnote_bbox`, `page_w`, `page_h`, `uncertain_pages`, `empty_ratio` | High-confidence auto-labels: include ONLY pages with `uncertain_pages == []`, `empty_ratio <= 0.25`, and tables accepted by `src/chunk_gate.py` (not in `dedup/chunk-gate-quarantine.jsonl`). |
| **Tier 4: Figures & Page Furniture** | `figure-spec-test/specs/page-NNN.json`, `group-*/specs/<stem>.json`, `pdf-layouts.json` | 23 verified EY figure pages + per-page `furniture`/`watermark`/`needs_ocr` | `box_pt`, `kind` (bar/pie/wheel), `needs_ocr`, `column_regions` | Adds the `figure` class for graphic-heavy groups (`25, 27, 30, 31, 33, 35–37, 40, 45–46`). |

### Data Hygiene Fixes Required Before Exporting
1. **Audit the 7 `table-heavy` pages in `dedup/gold-boxes.json` first:** In `dedup/rsi-eval-v5-iter2.json`, 9 of `v5`'s 11 false positives are real tables (`Body fat %`, `BMI`, `SCN | Counties`, `DATE | TIME | CITY`) currently marked `status: "no_table"` (`gold_boxes: 0`). Fix those in `#/gold` so neither training nor the holdout metric penalizes true tables.
2. **Recover nested `box_2d` entries in `dedup/teacher-cache.json`:** A subset of Gemini responses emitted `"box_2d": [[y0, x0, y1, x1]]` (list-of-lists), which caused `boxes` to save as `[]`. During export, always fall back to parsing `raw` when `boxes` is empty and `raw` contains `"box_2d"`.
3. **Deduplicate by cluster & family:** Use `duplicate-groups.csv` to keep **only the longest canonical PDF per duplicate cluster** (4,429 → 3,723 PDFs) and cap Tier 3 silver pages at **50–100 pages per `(family, layout)`** so the 373 Enrollment Kits don't drown out `graphic-heavy`, `table-heavy`, and `fillable-form` layouts.

---

## 3. Unified Label Taxonomy

Start with **4–5 high-value classes** that map directly to downstream pipeline routing:

| Class ID | Label | Source Mapping | Downstream Action in `/Users/dc/united` |
|---:|---|---|---|
| `0` | `table` | Gold/Teacher/Silver table boxes (`has_footnote: false`) | Pass `clip=bbox` to `page.find_tables()` |
| `1` | `table_with_footnote` | Gold/Teacher/Silver boxes where `footnote_bbox` or `has_footnote: true` | Pass `clip=bbox` + run `boxes.footnote()` / preserve footnote text |
| `2` | `figure` | `figure-spec-test/specs/*.json` + `gold-boxes.json` (`note: "figure"`) + Teacher figure annotations | Mask before `find_tables()`, then route to vector/VLM chart-to-table |
| `3` | `form_grid` | Teacher `reason` containing `"form grid"` / `"fillable form"` / `"signature"` + `fillable-form` groups | Route to `page.widgets()` AcroForm extractor instead of table RAG chunks |

*(Optional: collapse `0` + `1` into a single `table` class for a faster first baseline, then split `table_with_footnote` once baseline mAP@50 > 0.90.)*

---

## 4. Step-by-Step Dataset Export Pipeline

### Anti-Leakage Split Rules (Mandatory)
- **Never split randomly by page.** Insurance PDFs repeat identical templates across pages and across duplicate states/years.
- Partition by **`(duplicate_cluster_id, pdf_path)`**:
  - **`test` (frozen):** The exact 40 `holdout` pages from `dedup/seed-set.json` / `dedup/gold-boxes.json`. Remove every page from those same PDFs and duplicate clusters from `train` and `val`.
  - **`val`:** ~15% of remaining Tier 1 `dev` + Tier 2 Teacher PDFs, stratified across all 6 layouts.
  - **`train`:** Remaining Tier 1 `dev` (upsampled 3×) + Tier 2 Teacher (upsampled 2×) + capped Tier 3 Silver + ~20% hard-negative pages (`no_table`: TOCs, blank checklists, prose, form pages).

### Coordinate Conversion Reference
All PDF boxes in `/Users/dc/united` are stored as `[x0, y0, x1, y1]` in top-left PDF points (`page.rect.width = W`, `page.rect.height = H`). Render each page at **150 DPI** (`scale = 150 / 72`, image size `img_w, img_h`):

- **YOLO format (`labels/<split>/<id>.txt`):**
  ```text
  <class_id> <cx> <cy> <w> <h>
  # cx = ((x0 + x1) / 2) / W,  cy = ((y0 + y1) / 2) / H
  # w  = (x1 - x0) / W,        h  = (y1 - y0) / H
  ```
- **COCO format (`annotations/<split>_coco.json`):**
  ```text
  bbox = [x0 * scale, y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale]
  ```
- **VLM LoRA JSONL format (`vlm/<split>.jsonl`, 0–1000 normalized `[y0, x0, y1, x1]`):**
  ```json
  {
    "messages": [
      {"role": "system", "content": "Detect all tables, figures, and form grids on this insurance PDF page. Return JSON with 0-1000 [y0, x0, y1, x1] box_2d coordinates."},
      {"role": "user", "content": [{"type": "image", "image": "datasets/dlu_v1/images/2026-CT-EG_p0005.png"}, {"type": "text", "text": "Extract layout boxes."}]},
      {"role": "assistant", "content": "{\"boxes\": [{\"label\": \"table_with_footnote\", \"box_2d\": [97, 141, 717, 859]}]}"}
    ]
  }
  ```

### Export Directory Layout
Build a single reproducible script `src/export_dlu_dataset.py` that writes:

```text
datasets/dlu_v1/
├── manifest.json                 # exact counts by split, tier, layout, and class
├── data.yaml                     # Ultralytics / DocLayout-YOLO dataset config
├── images/{train,val,test}/      # 150 DPI PNGs rendered via PyMuPDF
├── labels/{train,val,test}/      # YOLO normalized .txt files
├── annotations/{train,val,test}_coco.json
└── vlm/{train,val,test}.jsonl    # Track B VLM LoRA chat records
```

---

## 5. Training Recipes

### Track A1: DocLayout-YOLO (Fastest Local Detector, Recommended First)
1. **Install dependencies** (in a separate training venv or GPU box so `.venv-united` stays clean):
   ```bash
   uv venv .venv-dlu && source .venv-dlu/bin/activate
   uv pip install doclayout-yolo ultralytics pymupdf onnxruntime
   ```
2. **Create `datasets/dlu_v1/data.yaml`:**
   ```yaml
   path: /Users/dc/united/datasets/dlu_v1
   train: images/train
   val: images/val
   test: images/test
   names:
     0: table
     1: table_with_footnote
     2: figure
     3: form_grid
   ```
3. **Fine-tune (document-safe augmentations only):**
   ```bash
   # Keep mosaic=0.0 and fliplr=0.0/flipud=0.0 (flipping breaks reading order, headers, and footnotes)
   python3 -c '
   from doclayout_yolo import YOLOv10
   model = YOLOv10("doclayout_yolo_docstructbench_imgsz1024.pt")
   model.train(
       data="datasets/dlu_v1/data.yaml",
       epochs=40,
       imgsz=1024,
       batch=8,
       lr0=5e-4,
       lrf=0.05,
       warmup_epochs=3,
       freeze=10,          # Stage 1: freeze backbone for initial domain adaptation
       mosaic=0.0,
       mixup=0.0,
       fliplr=0.0,
       flipud=0.0,
       degrees=0.0,
       scale=0.15,
       hsv_v=0.1,
       device="mps",       # "0" on CUDA GPU, "mps" on Apple Silicon
       project="runs/dlu",
       name="uhc_doclayout_v1"
   )
   '
   ```
4. **Stage 2 (full unfreeze polish on Tier 1 `dev` + Tier 2 Teacher):** Resume from `runs/dlu/uhc_doclayout_v1/weights/best.pt` with `freeze=0`, `lr0=1e-4`, `epochs=15`.
5. **Export to ONNX for `$0` CPU inference inside `src/table/extract.py`:**
   ```bash
   python3 -c '
   from doclayout_yolo import YOLOv10
   YOLOv10("runs/dlu/uhc_doclayout_v1/weights/best.pt").export(format="onnx", imgsz=1024, simplify=True)
   '
   ```

### Track A2: RT-DETR (Hugging Face `transformers`, Zero-NMS Alternative)
If you prefer pure PyTorch / Hugging Face (`AutoModelForObjectDetection`) over YOLO:
- Base checkpoint: `PekingU/rtdetr_r50vd_coco_o365` (or `IBM/docling-layout-heron` / RT-DETR-v2).
- Load `datasets/dlu_v1/annotations/{train,val}_coco.json`, resize longest edge to `1024`, train with `AdamW` (`lr=1e-4` head, `1e-5` backbone), `epochs=30`, `weight_decay=1e-4`, cosine schedule.
- Advantage: No NMS threshold tuning; cleaner handling of closely stacked tables on Enrollment Kit pages.

### Track B: Compact VLM LoRA (`Qwen2.5-VL-3B` / `7B` via `mlx-vlm` or Unsloth)
Best when you want one model that handles **both** layout boxes and direct figure/table extraction on scanned/graphic-heavy pages:
- **Apple Silicon (local `mlx-vlm`):**
  ```bash
  uv pip install mlx-vlm
  python3 -m mlx_vlm.lora \
    --model mlx-community/Qwen2.5-VL-3B-Instruct-4bit \
    --dataset datasets/dlu_v1/vlm \
    --lora-rank 16 \
    --lora-alpha 32 \
    --batch-size 2 \
    --epochs 3 \
    --learning-rate 1e-4 \
    --output-path runs/dlu/qwen25vl_uhc_lora
  ```
- **Cloud GPU (Unsloth / L4 or A100, ~$2–$5 per run):** Fine-tune `Qwen2.5-VL-7B-Instruct` with QLoRA (`r=16, alpha=32`, vision projector + attention layers unfrozen) on `datasets/dlu_v1/vlm/train.jsonl`, then deploy or export GGUF/vLLM.

---

## 6. Evaluation Gate (Apples-to-Apples Against Existing Baselines)

Never judge a DLU model by training loss alone. Wire the exported model into `src/rsi_eval.py` (e.g., `--dlu-model runs/dlu/uhc_doclayout_v1/weights/best.onnx`) and run the exact same **IoU >= 0.70 dev/holdout gate**:

```bash
bin/py src/rsi_eval.py \
  --baseline dedup/rsi-eval-v5-iter2.json \
  --out dedup/rsi-eval-dlu-v1.json
```

### Target Benchmarks (Frozen 40-Page `holdout` + Full 135-Page Gold Set)

| Pipeline | Marginal Cost / Page | Gold All F1 | Holdout F1 | Exact Page Rate | Vision Teacher Escalation |
|---|---:|---:|---:|---:|---:|
| `v0` Baseline PyMuPDF | `$0` | `0.458` | — | `85.9%` | 100% needed |
| `v5` PyMuPDF 2.2 + RSI filters | `$0` | `0.719` | `0.696` | `89.6%` | ~17% |
| `v5` + Vision Teacher (`--only-failures`) | `~$0.0005` on uncertain | `0.836` | `0.800` | `94.1%` | ~17% |
| **Target: Fine-Tuned DLU + PyMuPDF `clip=`** | **`$0` local** | **`>= 0.86`** | **`>= 0.83`** | **`>= 94%`** | **`< 3%`** |

### Additional Post-Extraction Checks
- **Chunk Gate (`src/chunk_gate.py`):** Quarantine rate must stay `<=` current `v5` rate (`452 / 7,427` raw tables on groups `01–17`) with higher accepted table recall on `single-column text` and `graphic-heavy` groups.
- **Per-layout regression check:** Verify zero regression on `two-column text` (already `96.9%` exact, `0 FP`) and `fillable form` (`100%` exact).

---

## 7. Production Wiring & Active-Learning Loop

Once the fine-tuned DLU model passes the holdout gate:

1. **Wire into `src/table/extract.py`:**
   - Run the ONNX DLU detector once per page (or on `graphic-heavy` / `table-heavy` / uncertain pages).
   - For each predicted `table` / `table_with_footnote` box (`conf >= 0.55`): pass `clip=dlu_bbox` to `page.find_tables(horizontal_strategy="lines", vertical_strategy="text")` (with fallback to `strategy="lines"`), eliminating borderless misses and sidebar bleed.
   - For each predicted `figure` box (`conf >= 0.50`): mask it out before table detection, then route to vector geometry measurement or Vision chart-to-table conversion.
   - For each predicted `form_grid` box: skip RAG table chunking and route to `page.widgets()`.
2. **Close the Active-Learning Loop:**
   - Pages where DLU confidence falls in the uncertain band (`0.30 <= conf < 0.55`) or where PyMuPDF extracts `< 2` rows inside a high-confidence `table` box get queued to `dedup/teacher-queue.json`.
   - Batch-label those 200–500 hard pages with Fireworks DeepSeek V4.1 Flash (`~$0.10–$0.25`), append to `datasets/dlu_v1/` → `dlu_v2`, and re-run fine-tuning + `src/rsi_eval.py`.

---

## 8. Compute & Cost Estimate

- **Dataset export (`src/export_dlu_dataset.py`):** ~2–4 minutes on Mac CPU (`$0`).
- **Track A (DocLayout-YOLO ONNX on Apple Silicon MPS or 1× L4 GPU):** ~15–45 minutes (`$0` local / `< $1` cloud).
- **Track B (Qwen2.5-VL-3B LoRA on Apple Silicon MLX or 1× A100):** ~30–60 minutes (`$0` local / `~$2–$4` cloud).
- **Active-learning round 2 (500 hard pages via Fireworks Vision):** `~$0.25`.
- **Total fine-tuning budget:** **`$0–$5`**, well inside the remaining `$97.71` demo budget.

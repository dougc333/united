# Table HTML text-fidelity oracle

A deterministic, no-LLM gate that verifies extracted table HTML against the PDF
text layer, and the review worklist it produces.

- Code: [`src/table/verify_text.py`](src/table/verify_text.py)
- Queue: [`table-review/text-oracle-queue.csv`](table-review/text-oracle-queue.csv)

## Why this exists

Every PDF page with a table must end up as an HTML table. That breaks into three
problems:

1. **Detection** — is there a table on the page, and does it cross page boundaries?
2. **Creation** — produce the HTML.
3. **Verification** — is the HTML a faithful representation of the PDF content?

The pipeline already had (1) (`find_tables` + custom detectors + `merge.py` for
cross-page chains) and (2) (`extract.py` `to_html`). What it lacked was (3): there
was no automated content verifier, so **humans were the verifier**. That does not
scale past ~10k pages, and constant review was the bottleneck.

This oracle is problem (3): a deterministic check that auto-clears the passing
majority and hands reviewers only the genuine misses, ranked worst-first.

### Design principle

The verifier of record is **deterministic**, not an LLM and not a formal prover
(Lean etc. cannot help — there is no formal semantics of a PDF renderer to prove
against). An LLM's role, if any, is to *generate* and *repair*, never to be the
pass/fail gate. Exactness here is decided by execution (compare tokens), not
deduction. For a healthcare corpus (benefits, formularies, dollar amounts) a
deterministic text-layer comparison is also the safety net against a future LLM
generator transcribing a plausible-but-wrong number.

## How it scores

For each `pNNNN-tM.html` the oracle reads the table's region from the sibling
`layout.json` (`bbox` is already in PyMuPDF top-left points; `page` is 1-based →
`doc[page-1]` — both verified empirically across engines) and reuses
`harness_text.py`'s tokenizer (`clean`, `LEADER`) so tokens match the existing
page-level fidelity check.

Three numbers, each guarding a distinct failure (deliberately **not** conflated):

| metric | guards | low means |
|---|---|---|
| `recall@bbox` | missing content | PDF words in the table box dropped from the HTML |
| `prec@page` | **fabrication** | an HTML word that occurs nowhere on the page — the hallucinated-number guard |
| `prec@bbox` | scope (diagnostic only) | HTML pulled in out-of-region text (footnote/legend bleed); **not** an error when `prec@page` is fine |

The split is necessary because a footnote sits *inside* the table bbox for
pymupdf's `<tfoot>` but *outside* it for docling — so no single scope works, and
"fabrication" must be measured against the whole page, not the box.

### Statuses

| status | meaning | disposition |
|---|---|---|
| `PASS` | recall and prec@page both clear threshold | auto-clear |
| `OUT_OF_REGION` | both pass, prec@bbox low (footnote/neighbor bleed) | auto-clear (benign) |
| `BLANK` | no PDF text in box and no HTML text | auto-clear |
| `LOW_RECALL` | recall@bbox below threshold | **review** (content missing) |
| `FABRICATION` | prec@page below threshold | **review** (word not on page) |
| `NO_TEXT_LAYER` | box has no text layer but HTML has content | **review** (route to OCR + image diff) |
| `MISSING_HTML` | layout lists the table, no HTML file | **review** |
| `ERROR` | could not be scored | **review** |

## Validation journey (whole corpus: 81,967 tables, 7,119 docs)

The headline number only became trustworthy after chasing down two suspicious
signals. ~75% of the original "defects" turned out to be the oracle misjudging
*correct* HTML — each removed by a reference fix, verified against a control (a
table with a genuinely dropped numeric column) to confirm real content loss still
flags.

| run | needs-eye | what changed |
|---|---|---|
| raw | 4,235 (5.2%) | first pass |
| union fix | 2,496 (3.0%) | removed ~3,000 false `FABRICATION` |
| + cluster fix | **1,021 (1.2%)** | removed ~1,500 false `LOW_RECALL` |

### Fix 1 — words∪text page reference (FABRICATION 3,032 → 14)

PyMuPDF `words` mode drops glyphs that `text` mode keeps (e.g. "Branded Drug" /
"Generic Drug" column tags in drug formularies — present 14×/6× via text mode,
0× via words mode). Using only `words` as the page reference made those read as
fabricated. The fabrication reference is now the **multiset union of words-mode
and text-mode** tokens: a word counts as on-the-page if either mode saw it. A real
hallucination (a word in *neither* mode) is still caught.

### Fix 2 — words-mode recall reference + char-level fallback (cleared the CA PDL cluster)

The single biggest cluster — ~945 flags (~38% of all recall misses) from five CA
pharmacy-PDL formularies — was **not** an extraction defect. Those PDFs fragment
glyphs in their own text layer (`"mg"` → `"m g"`, `"Drug"` → `"dru g"`). The
extractor correctly reassembles them, so the HTML was *more faithful than the raw
PDF word list*, and the oracle was penalizing it for being right. Fix: score
recall against **words mode** (not the union, which added the phantom fragments),
with a **character-level fallback** that forgives intra-word spacing when the
character multisets match. The control (AZ-Contractor, a real dropped year-column,
recall 0.58) stayed flagged.

## Final results

**98.8% auto-clear → 1,021 tables (1.2%) need a human eye.**

| status | count | % |
|---|---|---|
| PASS | 75,357 | 91.9% |
| OUT_OF_REGION | 5,513 | 6.7% |
| BLANK | 76 | 0.1% |
| LOW_RECALL | 996 | 1.2% |
| FABRICATION | 14 | 0.0% |
| NO_TEXT_LAYER | 11 | 0.0% |

By engine:

| engine | tables | auto-clear | needs-eye |
|---|---|---|---|
| pymupdf | 70,028 | 99.4% | 409 (0.6%) |
| docling | 11,936 | 94.9% | 612 (5.1%) |
| mineru | 3 | 100% | 0 |

LOW_RECALL severity (996): 144 trivial (≥0.95), 530 minor (0.80–0.95),
170 serious (0.50–0.80), 152 severe (<0.50) → **322 serious (<0.80)** form the
priority queue.

## The queue

[`table-review/text-oracle-queue.csv`](table-review/text-oracle-queue.csv) — 1,021
rows, worst-first (14 FABRICATION → 11 NO_TEXT_LAYER → 996 LOW_RECALL). Columns:
`status, engine, doc, table_id, page, rows, cols, recall_bbox, prec_page,
prec_bbox, order, metric, n_pdf_bbox, n_html, error, html`.

## Usage

```bash
# score a whole extraction tree (parallel), writing results + queue
python src/table/verify_text.py table-extraction --workers 10 \
  --jsonl results.jsonl --csv results.csv

# a single doc dir or one layout.json
python src/table/verify_text.py path/to/doc-dir
python src/table/verify_text.py path/to/layout.json

# print only the flagged tables
python src/table/verify_text.py table-extraction --fail-only
```

Thresholds are CLI flags: `--recall` / `--prec-page` / `--prec-bbox` / `--order`
(defaults 0.98 / 0.98 / 0.90 / 0.0; order is advisory for tables and off by
default). `OUT_OF_REGION` is treated as auto-clearable.

## Limitations & next steps

- **Content, not structure.** The oracle verifies words are present and nothing is
  invented; it will *not* catch a wrong merged-cell span if all the words are there.
  Structural checking (colspan/rowspan, header rows) needs a separate check or a
  small sampled audit.
- **Scanned tables.** `NO_TEXT_LAYER` tables have no text layer to compare against;
  they need OCR + image diff, not this oracle.
- **As the LLM loop's gate.** The intended use beyond triage: wrap an LLM
  generate/repair loop and stop when `recall@bbox ≥ 0.98` **and** `prec@page ≥ 0.98`.
  A person then only ever sees LOW_RECALL / FABRICATION / NO_TEXT_LAYER.
- **Remaining clusters.** After the CA PDLs, the load concentrates in docling
  output and a few chart/infographic-heavy docs (`retirement-survey`,
  `allstatesummaries`, `RHRC`); those are the next candidates for a systematic fix.

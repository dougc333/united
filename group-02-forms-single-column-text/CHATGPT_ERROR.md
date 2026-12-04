# ChatGPT review: group 02 forms, single-column text

Review date: 2026-11-30

## Scope

This review covers the generated artifacts and QC metadata for 305 documents / 1,923 PDF pages in this directory. It combines the existing automated fidelity checks with spot checks of representative source-page images and generated HTML. It is not a claim that every page has been visually approved.

## Executive finding

The output is not ready for corpus-wide approval. Only 10 of 1,913 approvable pages have a valid human approval, 304 of 305 documents remain pending, and all 305 specs are still marked `draft-unreviewed`. Twelve documents fail the automated text-fidelity thresholds. The single fully approved document still has an unresolved page-1 flag for a missing logo.

## Priority errors

### 1. Severe content loss and image fragmentation

`Disenrollment_Form_PDP__f2c87e` fails on all six pages. Minimum word recall is 0.2857 and minimum word order is 0.3556. Its HTML contains 223 extracted images and many short or empty image-only paragraphs. Page 5, for example, retains checkbox glyphs while most surrounding sentences are raster fragments. This can look approximately correct while losing searchable, selectable, accessible text.

Recommended action: reject the current output and rerun this document with a text-first extraction path. Do not accept per-line or per-glyph raster fragments as a semantic HTML substitute.

### 2. Catastrophic reading-order failure

`MS-Member-Rights-Responsibilities-ES` reports word-order scores of 0.0437, 0.161, and 0.111 on pages 1-3 even though recall and precision are 1.0. The source is visually single-column. This points to ordering logic rather than missing source text.

Recommended action: inspect the block sort keys and ensure reading order uses top-to-bottom line grouping before x-position tie-breaking.

### 3. Text fidelity failures in 12 documents

| Document | Failing pages / dominant issue | Minimum metrics |
|---|---|---|
| `Disenrollment_Form_PDP__f2c87e` | Pages 1-6; recall and order failures | recall 0.2857, precision 0.9600, order 0.3556 |
| `HI-Drug-Reimbursement-Form` | Page 5; order | order 0.8866 |
| `IN-Pathways-Respite-Support-Order-Form-BUR` | Pages 1, 2, 4; precision/order | precision 0.8973, order 0.9441 |
| `KY-BH-Scorecard-User-Guide` | Page 7; order | order 0.9395 |
| `LA-Minutes_MAC_3rd_Quarter_Sept_10_2019-EN` | Page 9; recall/order | recall 0.8333, order 0.9091 |
| `LA_Minutes_MAC_1st_Quarter_2020_EN` | Page 8; recall/order | recall 0.8065, order 0.8929 |
| `MO-Rights-and-Responsibilities-EN` | Page 1; precision | precision 0.9580 |
| `MS-Member-Rights-Responsibilities-ES` | Pages 1-3; severe order failure | order 0.0437 |
| `TN-Tenncare-Transitions-Book1` | Page 1; precision | precision 0.9286 |
| `TN-Tenncare-Transitions-Book3-ES` | Page 75; order | order 0.9179 |
| `TN-Tenncare-Transitions-Book3` | Page 68; order | order 0.9254 |
| `WA-RightsResponsibilities` | Page 2; precision | precision 0.9718 |

### 4. Pages with no approvable HTML

Ten pages across nine documents are marked as requiring OCR and do not count as approvable HTML:

- `CO-CHP-Authorization-Release-Information-EN`: pages 5-6
- `AZ-Drug-Reimbursement-Form-EN`: page 3
- `MD-Drug-Reimbursement-Form`: page 3
- `MI-Prescription-Reimbursement-Request-Form`: page 3
- `NC-Drug-Reimbursement-Form`: page 3
- `NY-Medicaid-Drug-Reimbursement-Form__3d1c8f`: page 3
- `NY-Medicaid-Drug-Reimbursement-Form__6447ea`: page 3
- `VA-Drug-Reimbursement-Form`: page 3
- `WA-Drug-Reimbursement-Form`: page 3

Recommended action: route these pages through OCR, then rerun the same recall/precision/order checks before allowing approval.

### 5. Semantic and accessibility loss

- The 305 HTML files contain 2,194 images with empty `alt` text across 180 documents.
- None of the 305 generated HTML files contains an `input`, `textarea`, or `select` control. Form fields and checkboxes are therefore not preserved as usable HTML controls.
- All 305 files hardcode `<html lang="en">`, including Arabic, Chinese, Spanish, Nuer, Russian, Burmese, Korean, Ukrainian, and Vietnamese documents.
- Several forms represent checkboxes as a private-font square glyph (``) instead of semantic controls.

Recommended action: define whether this output is intended to be purely visual or semantic. If semantic HTML is required, image-only text, empty alt attributes, missing form controls, and incorrect language tags are release blockers.

### 6. Group classification does not match the actual corpus

The group is labeled “single-column text,” but automated analysis identifies two-column pages in 66 documents, RTL pages in 32 documents, and character-metric fallback pages in 34 documents. A single extraction strategy is unlikely to generalize safely across this set.

Recommended action: split or dynamically route pages by layout/language characteristics before extraction.

### 7. Blank-page handling requires confirmation

Nine pages in five documents are classified as blank:

- `MO-HealthNet-Appeals-Grievance`: pages 15-16
- `MS-Member-Rights-Responsibilities-EN`: pages 4-5
- `MS-Member-Rights-Responsibilities-ES`: pages 4-5
- `NM-Pharmacy-Direct-Reimbursement-Form`: pages 5-6
- `WA-DSNP-Home-Health-Material`: page 8

These may be intentional source blanks, but they should be visually confirmed rather than silently omitted.

### 8. Approval state is internally inconsistent

`1040-obesity-and-musculoskeletal-care` has all 10 pages approved, yet page 1 has an unresolved error flag with note `missing logo`. An approved page with an open flag should not produce a document-level `approved` state.

Recommended action: change the final approval rule so any unresolved flag invalidates page and document approval.

## Release recommendation

Do not mark the group complete. First:

1. Fix or explicitly quarantine the 12 automated failures.
2. OCR the 10 non-approvable pages.
3. Resolve the approved-page/open-flag conflict.
4. Decide whether form semantics and accessibility are required; if yes, repair the systemic issues above.
5. Run visual comparison on all 1,923 pages, prioritizing the 12 failures, OCR pages, RTL pages, two-column pages, and image-heavy documents.
6. Require valid page approvals after the HTML hash is stable.

## Evidence used

- `qc-result.json`
- `README.md`
- `flags/1040-obesity-and-musculoskeletal-care.flags.json`
- `out/html/Disenrollment_Form_PDP__f2c87e.html`
- Representative page images under `out/pages/`


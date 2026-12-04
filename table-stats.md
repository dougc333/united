# Table-like structure statistics

Generated: `2026-12-01T20:57:00-08:00` by `src/table_stats.py`.

> **Important:** the current harness emits no first-class table blocks and no HTML table elements. These are deterministic, unreviewed candidates. Row counts are compact paragraph-block candidates, not exact semantic rows.

## Overall

- **30 groups, 2,828 documents, 246,612 pages scanned.**
- **153,557 table-like pages** in 1,102 documents.
- **13,604 table-like page runs**; 8,576 span more than one page; longest run: 2,485 pages.
- Candidate run spans: **1 pages:** 5,028, **2 pages:** 2,199, **3-5 pages:** 2,318, **6-10 pages:** 1,620, **11-25 pages:** 1,309, **26-50 pages:** 597, **51+ pages:** 533.
- **58,457 strict cross-page boundaries** forming 48,899 chains; longest strict chain: 56 pages.
- Strict-chain spans: **1 pages:** 0, **2 pages:** 45,784, **3-5 pages:** 2,339, **6-10 pages:** 629, **11-25 pages:** 133, **26-50 pages:** 12, **51+ pages:** 2.
- **7,199,199 row candidates** (4,529,483 contain numeric/code structure).
- Row candidates per table-like page: mean **46.9**, median **47**, p95 **78.0**, max **149**.

## By group

| Group | Docs | Pages | Table-like pages | Docs with candidates | Runs | Multi-page runs | Strict chains | Strict boundaries | Max strict span | Row candidates | Rows/page median | p95 | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| group-01-pre-sale-material | 52 | 1,303 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 |
| group-02-forms-single-column-text | 305 | 1,923 | 52 | 20 | 37 | 7 | 0 | 0 | 0 | 929 | 17.0 | 30.0 | 38 |
| group-03-other-uhc-single-column-text | 127 | 969 | 28 | 22 | 26 | 2 | 0 | 0 | 0 | 701 | 26.0 | 29.0 | 43 |
| group-04-sample-medical-policy-single-column-text | 47 | 6,722 | 323 | 46 | 229 | 74 | 2 | 2 | 2 | 5,982 | 18 | 28.0 | 34 |
| group-05-evidence-of-coverage-single-column-text | 329 | 16,420 | 1,760 | 329 | 1,253 | 417 | 5 | 5 | 2 | 31,602 | 17.0 | 31.0 | 32 |
| group-06-guides-how-to-single-column-text | 65 | 482 | 6 | 4 | 5 | 1 | 0 | 0 | 0 | 100 | 17.0 | 24.5 | 26 |
| group-07-notices-letters-addenda-single-column-text | 17 | 107 | 6 | 4 | 5 | 1 | 0 | 0 | 0 | 127 | 19.0 | 37.8 | 43 |
| group-08-flyer-brochure-one-pager-single-column-text | 33 | 96 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 17 | 17 | 17.0 | 17 |
| group-09-studies-reports-articles-single-column-text | 45 | 647 | 59 | 7 | 44 | 10 | 2 | 3 | 3 | 1,205 | 19 | 36.0 | 42 |
| group-10-evidence-of-coverage-eg-h-two-column-text | 42 | 2,568 | 297 | 42 | 187 | 68 | 2 | 2 | 2 | 5,478 | 17 | 31.0 | 31 |
| group-11-summary-benefits-plan-documents-single-column-text | 30 | 231 | 5 | 5 | 5 | 0 | 0 | 0 | 0 | 121 | 16 | 47.2 | 51 |
| group-12-other-medicare-single-column-text | 5 | 257 | 7 | 2 | 4 | 1 | 0 | 0 | 0 | 116 | 16 | 23.7 | 27 |
| group-13-other-cdc-two-column-text | 6 | 73 | 15 | 6 | 11 | 3 | 2 | 2 | 2 | 375 | 24 | 44.1 | 49 |
| group-14-member-handbook-getting-started-two-column-text | 47 | 1,443 | 62 | 28 | 41 | 9 | 0 | 0 | 0 | 1,122 | 16.5 | 33.8 | 37 |
| group-15-summary-benefits-plan-documents-two-column-text | 18 | 144 | 57 | 8 | 16 | 10 | 2 | 2 | 2 | 2,832 | 53 | 90.0 | 92 |
| group-16-other-uhc-two-column-text | 89 | 3,246 | 297 | 45 | 103 | 40 | 6 | 19 | 7 | 10,622 | 14 | 110.0 | 110 |
| group-17-guides-how-to-two-column-text | 25 | 126 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 28 | 14.0 | 15.8 | 16 |
| group-18-drug-list-formulary-single-column-text | 149 | 48,253 | 31,623 | 122 | 3,886 | 2,347 | 697 | 953 | 9 | 1,259,744 | 36 | 86.0 | 149 |
| group-19-studies-reports-articles-two-column-text | 57 | 574 | 196 | 8 | 50 | 32 | 13 | 20 | 4 | 3,674 | 18.0 | 32.2 | 44 |
| group-20-newsletter-single-column-text | 60 | 423 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 8 | 8 | 8.0 | 8 |
| group-21-flyer-brochure-one-pager-two-column-text | 44 | 117 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 73 | 73 | 73.0 | 73 |
| group-22-member-handbook-getting-started-single-column-text | 124 | 8,828 | 357 | 65 | 202 | 59 | 49 | 80 | 7 | 6,419 | 17 | 28.0 | 37 |
| group-23-forms-two-column-text | 58 | 581 | 112 | 15 | 48 | 25 | 4 | 8 | 6 | 1,858 | 15.0 | 27.0 | 50 |
| group-24-newsletter-two-column-text | 728 | 6,140 | 52 | 43 | 43 | 9 | 1 | 1 | 2 | 1,210 | 24.0 | 42.9 | 48 |
| group-25-guides-how-to-graphic-heavy | 6 | 37 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 |
| group-26-provider-directory-single-column-text | 23 | 35,342 | 28,335 | 22 | 2,068 | 1,266 | 8,902 | 15,225 | 56 | 1,068,942 | 41 | 59.0 | 136 |
| group-27-provider-directory-graphic-heavy | 17 | 23,152 | 21,706 | 17 | 539 | 387 | 9,109 | 11,204 | 30 | 890,539 | 42.0 | 52.0 | 76 |
| group-28-drug-list-formulary-two-column-text | 171 | 7,939 | 3,650 | 153 | 602 | 430 | 400 | 601 | 7 | 136,156 | 34.0 | 69.0 | 109 |
| group-29-notices-letters-addenda-two-column-text | 83 | 78,420 | 64,545 | 82 | 4,193 | 3,378 | 29,703 | 30,330 | 8 | 3,769,191 | 58 | 81.0 | 132 |
| group-30-flyer-brochure-one-pager-graphic-heavy | 26 | 49 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 28 | 14.0 | 14.0 | 14 |

## Longest strict cross-page chains

| Group | Document | Pages | Span | Source |
|---|---|---:|---:|---|
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1598–1653 | 56 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1598>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 4158–4213 | 56 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=4158>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1798–1835 | 38 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1798>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1414–1450 | 37 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1414>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1248–1283 | 36 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1248>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1352–1385 | 34 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1352>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1956–1989 | 34 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1956>) |
| group-26-provider-directory-single-column-text | `CO-PRIME-Provider-Directory-EN` | 339–370 | 32 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-PRIME-Provider-Directory-EN.pdf#page=339>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1668–1699 | 32 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1668>) |
| group-27-provider-directory-graphic-heavy | `TX-Star-Plus-Provider-Directory-Central` | 716–745 | 30 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-Star-Plus-Provider-Directory-Central.pdf#page=716>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1386–1413 | 28 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1386>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1762–1789 | 28 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1762>) |
| group-27-provider-directory-graphic-heavy | `TX-Star-Plus-Provider-Directory-Dallas` | 1845–1872 | 28 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-Star-Plus-Provider-Directory-Dallas.pdf#page=1845>) |
| group-27-provider-directory-graphic-heavy | `TX-Star-Plus-Provider-Directory-Houston` | 3329–3354 | 26 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-Star-Plus-Provider-Directory-Houston.pdf#page=3329>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 4434–4458 | 25 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=4434>) |
| group-27-provider-directory-graphic-heavy | `TX-Star-Plus-Provider-Directory-Austin` | 1182–1206 | 25 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-Star-Plus-Provider-Directory-Austin.pdf#page=1182>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 537–560 | 24 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=537>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1128–1151 | 24 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1128>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1926–1949 | 24 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1926>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1990–2013 | 24 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1990>) |
| group-26-provider-directory-single-column-text | `AZ-LTC-Provider-Directory-North` | 655–677 | 23 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/AZ-LTC-Provider-Directory-North.pdf#page=655>) |
| group-26-provider-directory-single-column-text | `CO-CHP-Provider-Directory-EN` | 1885–1906 | 22 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-CHP-Provider-Directory-EN.pdf#page=1885>) |
| group-26-provider-directory-single-column-text | `CO-RAE-Provider-Directory-EN` | 2667–2688 | 22 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-RAE-Provider-Directory-EN.pdf#page=2667>) |
| group-27-provider-directory-graphic-heavy | `TX-STAR-Kids-Provider-Directory-Houston` | 1385–1406 | 22 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-STAR-Kids-Provider-Directory-Houston.pdf#page=1385>) |
| group-26-provider-directory-single-column-text | `CO-PRIME-Provider-Directory-EN` | 1106–1126 | 21 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-PRIME-Provider-Directory-EN.pdf#page=1106>) |
| group-26-provider-directory-single-column-text | `CO-CHP-Provider-Directory-EN` | 1909–1928 | 20 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-CHP-Provider-Directory-EN.pdf#page=1909>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1064–1083 | 20 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1064>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1194–1213 | 20 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1194>) |
| group-26-provider-directory-single-column-text | `TX-CHIP-Provider-Directory-Houston` | 1502–1521 | 20 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-CHIP-Provider-Directory-Houston.pdf#page=1502>) |
| group-27-provider-directory-graphic-heavy | `TX-Star-Plus-Provider-Directory-SanAntonio` | 1389–1408 | 20 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TX-Star-Plus-Provider-Directory-SanAntonio.pdf#page=1389>) |

## Densest candidate pages

| Group | Document | Page | Row candidates | Structured | Source |
|---|---|---:|---:|---:|---|
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-3t-jan-2026-nm` | 199 | 149 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf#page=199>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-4t-jan-2026-nm` | 199 | 149 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf#page=199>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-3t-jan-2026-nm` | 168 | 149 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf#page=168>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-essential-lg-4t-jan-2026-nm` | 163 | 149 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-essential-lg-4t-jan-2026-nm.pdf#page=163>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-3t-jan-2026-nm` | 198 | 148 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf#page=198>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-4t-jan-2026-nm` | 198 | 148 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf#page=198>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-3t-jan-2026-nm` | 167 | 148 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf#page=167>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-3t-jan-2026-nm` | 197 | 147 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf#page=197>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-3t-jan-2026-nm` | 201 | 147 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf#page=201>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-4t-jan-2026-nm` | 197 | 147 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf#page=197>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-4t-jan-2026-nm` | 201 | 147 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf#page=201>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-4t-jan-2026-nm` | 168 | 147 | 43 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-4t-jan-2026-nm.pdf#page=168>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-essential-lg-4t-jan-2026-nm` | 162 | 145 | 44 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-essential-lg-4t-jan-2026-nm.pdf#page=162>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-4t-jan-2026-nm` | 169 | 140 | 42 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-4t-jan-2026-nm.pdf#page=169>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-4t-jan-2026-nm` | 167 | 139 | 41 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-4t-jan-2026-nm.pdf#page=167>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-essential-lg-4t-jan-2026-nm` | 165 | 138 | 41 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-essential-lg-4t-jan-2026-nm.pdf#page=165>) |
| group-26-provider-directory-single-column-text | `AZ-LTC-Provider-Directory-Central` | 432 | 136 | 59 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/AZ-LTC-Provider-Directory-Central.pdf#page=432>) |
| group-26-provider-directory-single-column-text | `AZ-LTC-Provider-Directory-North` | 712 | 136 | 59 | [open](<pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/AZ-LTC-Provider-Directory-North.pdf#page=712>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-3t-jan-2026-nm` | 167 | 134 | 39 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-3t-jan-2026-nm.pdf#page=167>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-access-lg-4t-jan-2026-nm` | 167 | 134 | 39 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-access-lg-4t-jan-2026-nm.pdf#page=167>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-4t-jan-2026-nm` | 146 | 133 | 38 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-4t-jan-2026-nm.pdf#page=146>) |
| group-29-notices-letters-addenda-two-column-text | `EICA00PO0271349` | 498 | 132 | 106 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Legal/required-state-notices/ca-pd/EICA00PO0271349.pdf#page=498>) |
| group-18-drug-list-formulary-single-column-text | `nm-2025-ifp-pdl-booklet-es` | 131 | 131 | 50 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/general/nm-2025-ifp-pdl-booklet-es.pdf#page=131>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-3t-jan-2026-nm` | 145 | 128 | 36 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf#page=145>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-3t-jan-2026-nm` | 227 | 127 | 54 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf#page=227>) |
| group-18-drug-list-formulary-single-column-text | `nm-2025-ifp-pdl-booklet` | 131 | 126 | 51 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/general/nm-2025-ifp-pdl-booklet.pdf#page=131>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-essential-lg-4t-jan-2026-nm` | 219 | 125 | 54 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-essential-lg-4t-jan-2026-nm.pdf#page=219>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-3t-jan-2026-nm` | 146 | 123 | 35 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-3t-jan-2026-nm.pdf#page=146>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-essential-lg-4t-jan-2026-nm` | 138 | 123 | 35 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-essential-lg-4t-jan-2026-nm.pdf#page=138>) |
| group-18-drug-list-formulary-single-column-text | `pharmacy-pdl-advantage-lg-4t-jan-2026-nm` | 147 | 122 | 31 | [open](<pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-advantage-lg-4t-jan-2026-nm.pdf#page=147>) |

## Interpretation

- A **table-like page** has dense compact paragraphs with numeric/code structure.
- A **run** is any consecutive sequence of table-like pages and may represent a directory, formulary, or repeated structured list rather than one table.
- A **strict chain** requires table-like structure on both sides of each boundary and integer evidence in the continuation page's first three headings.
- Exact table count, exact row count, and table-column count require a new PDF geometry/table-detection pass; the current extraction artifacts cannot support those claims.

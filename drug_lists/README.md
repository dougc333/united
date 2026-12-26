# UHC drug lists (formularies) read with free code

One row for each drug printed in each plan's list, so an agent can answer
"is my drug covered, on which tier, with which limits?". No model calls.
Rows are never merged across plans.

## Result (Dec 26, 2026)

- 1,077,734 rows from 221 English documents, 47,622 pages. None is a Medicare
  plan; they are employer, individual and Medicaid plans.
- Each row has: document, list, page, category, drug as printed, name, generic
  name, strength, form, route, brand or generic, status (preferred or not),
  tier, limits (codes and the printed text), layout. `out/legends.json` holds
  what each code means in that document's own words.
- Medical drug lists (CA, CO, CT, HI, NM) print a procedure code and a price band
  instead of a tier. Those are saved in `procedure code` and `price band`.
- TennCare rules for a whole class ("PA ≥ 21 years old") are in
  `rule for the whole class`.
- 19 rows have no tier that code could read. The ones looked at are blank or
  misprinted in the PDF ("Tier 43", "Tier 3 2", "#REF!").

| Layout | Rows |
|---|---:|
| Class, name, generic, tier, marks | 477,756 |
| Name, tier, limits, two tables a page | 200,713 |
| Name, generic, tier, marks | 159,498 |
| Name, tier, limits | 148,364 |
| Medicaid, preferred and not preferred | 72,260 |
| Two columns, no tiers | 5,509 |
| Medical products, price band, marks | 4,800 |
| Name, generic, tier, notes | 4,001 |
| Medical drugs, no tiers | 2,886 |
| Brand-generic table | 1,947 |

## Error rate on kept-aside pages

2% of pages are kept aside by a rule (`kept_aside()` in `extract.py`). After the
first score some faults were fixed, so a second, different 2% was drawn, without
any page looked at before. Claude compared page images with rows. No person did.

| | First score, before the fixes | Second score, fresh pages |
|---|---:|---:|
| Pages, rows | 26, 851 | 31, 1,003 |
| Missing drugs | 0 | 0 |
| False rows | 4 | 0 |
| Wrong name, strength or tier | 0 | 0 |
| Wrong limit | 1 | 0 |
| Wrong or incomplete category | 41 | 171 (17%) |

- The wrong limit of the first score was found only later: TennCare p. 53,
  Nexium packs, "PA > 6 years old" saved where "PA ≥ 6 years old" is printed.
- The fixes after the first score removed 10 headings saved as drugs and
  corrected the category of about 4,200 rows.
- The 171 category errors of the second score are on 4 pages of 4 lists: 122 New Mexico
  medical drugs carried the last class of the list before them, 37 CoverKids rows
  had "Medication tips" as their class, 12 Louisiana rows had part of their class.
  All three kinds were corrected after the score, 8,368 rows in 5 documents, only
  in the category. The category has not been scored again since.
- Small layouts are over-represented in both samples, so these are not rates
  over all rows.

**Second reader (pypdfium2), 906 fresh pages, 20,862 rows:** 1 page differs, by
line-end hyphens in 1 name. 3 of 19,503 names have different spaces.

Limits of this score:

- No error in 1,003 rows does not prove zero. If rows failed independently, up to
  about 0.3% could still be wrong; rows on a page fail together, so it could be more.
- A class heading printed on an earlier page was not looked up.
- The second reader ignores the signs <, > and ≥, so it cannot catch a wrong
  sign. Only the comparison with the page image can.
- The printed-index and public-list checks ran over all pages, kept-aside ones
  included, and some faults they showed were fixed. The kept-aside pages are
  therefore not fully unseen.
- Both readers use the text stored in the PDF. A fault in that text shows only
  in the comparison with the page image.

## Other checks

- **Printed index, 155 documents:** 507,110 entries found on their page and
  4,428 on the page next to it. Another 11,174 were found after separating
  index entries that run together. Of the 2,778 left, 2,535 are elsewhere in the list
  and 243 nowhere; those looked at are run-together or differently worded entries.
- **Public lists** (FDA drug directory, RxNorm prescribable):

| Layout | Rows with every word known | Strength found, where comparable |
|---|---:|---:|
| Class, name, generic, tier, marks | 75% | 98% |
| Name, tier, limits, two tables | 92% | 94% |
| Name, generic, tier, marks | 75% | 98% |
| Name, tier, limits | 92% | 96% |
| Medicaid | 89% | 91% |
| Two columns, no tiers | 96% | 94% |
| Name, generic, tier, notes | 76% | 99% |
| Medical drugs | 95% | 18 of 18 |
| Medical products | 95% | 145 of 185 |
| Brand-generic | 90% | 88% |
| All | 82% | 97% |

  The mismatches exposed about 60 misread rows, since corrected. After that, 48
  random mismatches were compared with the PDF: 0 reading mistakes, 0 misprints,
  48 differences in wording or coverage (shortened names such as "PHENOBARB",
  supplies, nutrition products, strengths the public list lacks).
  The public lists only point at rows to look at. They change nothing, and they
  cannot confirm tiers, prior authorization, step therapy or quantity limits.
- **Misprints in the PDFs, kept as printed:** "cometinib" for cobimetinib
  (COTELLIC, IFP-M58646 Illinois p. 27), "Tier 43" (IDVYNSO, Connecticut advantage
  4-tier Sept 2026 p. 599), "Tier 3 2" (LENVIMA 8 MG, New York large group
  advantage 3-tier Jan 2026 p. 452), "#REF!" (TRAZODONE 100MG, New Mexico
  advantage large group 3-tier Jan 2026 p. 266).

## Not read (`out/not_read.csv` names each one)

- 114 notices of changes to a list
- 110 leaflets and other designs with no table the reader knows
- 104 documents that mention doses but are mostly reports and policies
- 39 not English, 16 claim forms
- 19 single pages or parts of pages inside documents that were read

Some codes have no meaning printed where the reader looks, mainly HCR and $0
(about 17,000 rows each).

## Run it again

    P=../.venv-united/bin/python
    $P extract.py --procs 6      # PDFs to out/rows, one line a page
    $P clean.py                  # out/drugs, one line a drug; always over all files
    $P check.py --pages 3000     # second reader, tuning pages
    $P index_check.py            # printed index
    $P compare_public.py         # needs the two public files below
    $P legends.py; $P unread.py

`check.py --kept` scores the kept-aside pages. Use it for a final score only.

Public files, not in the repo, unpacked under `public_lists/`: FDA
`ndctext.zip` (11 MB) in `fda_ndc/`, NLM `RxNorm_full_prescribe_12072026.zip`
(75 MB) in `rxnorm/`.

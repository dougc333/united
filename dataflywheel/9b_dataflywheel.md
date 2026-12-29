# Training Qwen3.5-9B on your table pages: results, data preparation and approved tables

Run on 25 December 2026 on Colab, finished at 6:12 PM Pacific.

**Result:** training on 802 pages cut the pages with a wrong table by 66% on dev and by 73% on test. This was measured on pages that we damaged ourselves. The error rate on real hard pages is still unknown.

1. [Results](#1-results)
2. [Data preparation](#2-data-preparation)
3. [Training and measuring](#3-training-and-measuring)
4. [Limits](#4-limits)
5. [Approved tables](#5-approved-tables)

## 1. Results

A page counts as wrong when any table row differs from the known answer, or when the reply can't be read.

| Training pages | Dev, wrong of 373 | 95% range | Test, wrong of 372 | 95% range | Real hard pages that pass the code checks, of 100 |
|---|---|---|---|---|---|
| 0 (untrained) | 199 (53.4%) | 40% to 68% | 158 (42.5%) | 31% to 54% | 11 |
| 200 | 100 (26.8%) | 16% to 40% | not measured | | 13 |
| 400 | 94 (25.2%) | 15% to 38% | not measured | | 15 |
| 802 | 68 (18.2%) | 10% to 29% | 42 (11.3%) | 7% to 17% | 31 |

**Stop rule: passed.** The rule, fixed before any answer of the 9B was seen, asked for at least a third fewer wrong dev pages than the untrained 9B, beyond chance.

| Comparison | Pages fixed | Pages broken | Chance of this by luck |
|---|---|---|---|
| Dev, 802 pages against untrained | 132 | 1 | under 0.0001 |
| Test, 802 pages against untrained | 119 | 3 | under 0.0001 |
| Dev, 802 pages against 200 | 41 | 9 | under 0.0001 |
| Dev, 400 pages against 200 | 23 | 17 | 0.21, so it could be luck |

**Smaller groups of pages**

| Pages | Untrained 9B, wrong | Trained on 802, wrong |
|---|---|---|
| Dev, answer also confirmed by position (330) | 165 (50.0%) | 50 (15.2%) |
| Test, answer also confirmed by position (349) | 137 (39.3%) | 32 (9.2%) |
| Dev, English only (278) | 154 (55.4%) | 56 (20.1%) |
| Test, English only (266) | 105 (39.5%) | 34 (12.8%) |

**Against the 27B.** Qwen3.8-27B was not trained. It read the same pages alone, and with rules, spec files and code checks. This comparison was not planned before the run.

| Pages with a wrong table | 27B alone | 27B with rules, specs and checks | 9B trained on 802 pages |
|---|---|---|---|
| Dev, 373 pages | 92 (24.7%) | 70 (18.8%) | 68 (18.2%) |
| Test, 372 pages | 73 (19.6%) | 63 (16.9%) | 42 (11.3%) |
| Test, English only, 266 pages | 45 (16.9%) | 37 (13.9%) | 34 (12.8%) |
| Dev, confirmed by position, 330 pages | 60 (18.2%) | 36 (10.9%) | 50 (15.2%) |

On dev, the trained 9B and the 27B with rules are level. On test the 9B is ahead (chance 0.003), but on the English test pages alone the difference could be luck. On the confirmed dev pages the 27B with rules is ahead.

**The last column of the first table is not an error rate and not a comparison with Opus.** See [Limits](#4-limits).

## 2. Data preparation

No AI language model wrote or corrected any training, dev or test answer. Nothing from Claude was used for training.

### 2.1 Sources

- Public PDFs from uhc.com and the documents they link to, already on the Mac.
- **Batch 2:** 1,409 documents, read earlier by our code. Dev, test and 69 of the 802 training pages come from here.
- **The rest of the corpus:** 929 more documents with 50,162 pages on which Docling saw a table. The other 733 training pages come from here.

### 2.2 The known answer: two readers must agree

1. **Reader 1** is PyMuPDF 1.28.2 with our own code. It uses the words stored in the PDF and the lines drawn on the page.
2. **Reader 2** is Docling, run earlier on Colab with text recognition (OCR) off. It finds rows and columns with its own layout and table models. The exact version was not saved.
3. **Same text:** for every table on the page, at least 97% of the cells hold the same text in both readers, spaces and punctuation aside. The page must also pass all of our code checks.
4. **Same position (`position.py`), training pages only:** every text must also stand in the same row and column. A merged cell counts at every place it covers. Empty rows and columns don't count. Two cells match when at least 95% of their letters and digits are the same. A watermark such as SAMPLE counts as empty.

The answer that is kept is always reader 1's. Dev and test had been chosen before step 4 existed: 43 dev answers and 23 test answers are not confirmed by it. That is why section 1 also gives the confirmed pages alone.

### 2.3 Keeping dev and test apart

- **Document families.** Two documents are one family when their names are equal without numbers, dates, states and language codes. They are also one family when they share at least two pages, and at least a fifth of the shorter document, with the same words, numbers aside. Pages found in more than 30 documents, such as notices, don't join documents.
- **Whole families** go to one side. No family is both in training and in dev or test, and none is in both dev and test.
- For the last two runs, 88 whole families moved out of training into dev or test. No page of those families was trained on.
- A family tied to any held-out document through the rest of the corpus was closed too.
- A training page with the same words as a held-out page was dropped. So was one with more than half of its table rows, numbers aside, on a dev, test or real hard page.
- **Dev:** 373 pages, 63 families, 100 documents. **Test:** 372 pages, 70 families, 91 documents. At most 40 pages a family. Test was read only as totals.
- **Real hard pages:** 100 dev pages from 28 families that our code could not read. They have no known answer.

### 2.4 From 50,162 pages to 802

**Pages with a table outside batch 2**

| Step | Pages left out | Pages left |
|---|---|---|
| Docling saw a table | | 50,162 |
| Same words as another page, numbers aside | 14,776 | |
| Not English | 3,496 | |
| Family tied to a held-out document | 1,227 | |
| Same words as a held-out page | 8 | |
| Under 25 words | 5 | 30,650 |
| Not read: mostly rows that other pages already have, or no table rows | 22,282 | 8,368 |
| Our code could not read the page safely | 3,313 | 5,055 |
| The two readers don't have the same text in every table, or our code found no table | 3,712 | 1,343 |
| Has a figure, or is over 60,000 characters | 23 | 1,320 |
| A text at another position | 94 | 1,226 |

**Together with batch 2**

| Step | Pages left out | Pages left |
|---|---|---|
| Batch 2, same filters: 217 pages with the same text, 168 at the same position | 49 | 168 |
| Both together | | 1,394 |
| More than half of the rows are on a dev, test or real hard page | 77 | 1,317 |
| More than half of the rows are on pages already chosen | 155 | 1,162 |
| More than 25 pages of one layout | 360 | **802** |

At most 300 pages a family were allowed; no page was left out for that. A layout is one family with the same number of columns and the same first row.

### 2.5 The training sets

The order is random with a fixed seed (20261225). The set of 200 is the first part of the set of 400, and that is the first part of the 802. So only the number of pages changes, not the way they were chosen.

| | 200 pages | 400 pages | 802 pages |
|---|---|---|---|
| Drug lists | 175 | 340 | 627 |
| Other | 8 | 21 | 61 |
| Handbooks | 5 | 12 | 52 |
| Evidence of coverage | 8 | 15 | 30 |
| Provider directories | 4 | 9 | 22 |
| Certificates or policies | 0 | 3 | 10 |
| Document families | 55 | 81 | 105 |
| Table layouts | 62 | 104 | 163 |

### 2.6 How the pages were damaged

The model gets three things: a picture of the page (1,700 pixels on the long side), the words stored in the PDF, and a first draft of the page. The picture and the known answer stay untouched. Only the words and the draft are damaged (`damage.py`), and the same page is always damaged the same way.

| Kind of damage | What is done | Training, 802 | Dev, 373 | Test, 372 |
|---|---|---|---|---|
| Table | Mistakes in the draft's tables: two columns merged, a column split, a column shifted by a row, two rows merged, two cells swapped, or a table turned into plain text | 456 | 214 | 211 |
| Garbled | 30%, 60% or all of the words get wrong signs, as with a font that has no letter table | 126 | 45 | 53 |
| Table and words | Both kinds | 99 | 54 | 43 |
| Words | One to three groups of three to eight words are missing, and one word is doubled | 63 | 29 | 35 |
| Scan | No stored words and no draft, only the picture | 58 | 31 | 30 |

Training pages get one to five tries at a table mistake, dev and test pages three to five. A try that doesn't fit the table changes nothing. The mix of kinds follows the real hard pages of batch 2. Without any model, the damaged draft alone is wrong on 782 of the 802 training pages.

### 2.7 Checked by a person

Before the training, dc looked at 36 pages beside their PDF pages and marked all of them correct: 20 from the first training set, then 16 from drug lists, provider directories and handbooks. They are in section 5.

## 3. Training and measuring

| Setting | Value |
|---|---|
| Model | Qwen/Qwen3.5-9B |
| Method | LoRA on the text part, rank 16, alpha 32, no dropout. The picture part is unchanged |
| Learning rate | 1e-4, with 10 warm-up steps, then falling along a cosine to 5% |
| Optimizer | AdamW, no weight decay, gradients clipped at 1.0 |
| Passes and step size | 3 passes, 8 pages a step |
| Steps | 75, 150 and 300 for the three sets |
| Longest page | 12,000 tokens; no page was left out |
| Number format | bfloat16, with the trained part in 32 bits |
| What is learned | Only the answer, not the question |
| Start | Each set starts again from the untrained model |
| Time | About 10 seconds a step |
| Software | torch 2.14.0, transformers 5.27.1, peft 0.22.0 |

**Measuring:** vLLM 0.36.0, temperature 0, repeatable answers switched on, at most 6,000 tokens an answer, one try. The server forces correctly formed JSON and forbids empty lists. Spaces, line breaks, dashes, quotes and merge marks don't count as differences. Letters, digits, $, %, points and commas do.

**95% ranges** come from drawing whole document families again and again, because pages of one family are alike. **Chance** is a one-sided sign test on the pages fixed and broken.

**Fixed before the run:** the page sets, the settings, the single use of test and the stop rule (`curve/plan.md`). Nothing was tuned on dev. The whole project had used 5.5 of the 12 agreed Colab hours when this run ended.

**To repeat it**, in this order, from `/Users/dc/united/dataflywheel`:

1. `families.py`, `pick_exp1.py`, `pick_exp2.py`: families, dev and test
2. `corpus_list.py`, `corpus_keys.py`, `corpus_families.py`, `corpus_rows.py`: the pages that may be read
3. `corpus_read.py`, `next_pages.py`, then `corpus_read.py` again: reader 1 and the comparison with Docling
4. `make_sets.py`: the three training sets, saved in `curve/sets.json`
5. `pack3.py`: damage and packing
6. `colab3/start3.py` on Colab, with training switched on

The answers, scores and trained parts are in `curve/results/`.

## 4. Limits

- **Damaged pages, not real errors.** Dev and test were damaged by the same program as the training pages. The curve shows how well the 9B learns to repair this damage, not how often it is wrong on real hard pages.
- **Real hard pages have no known answer.** The 31 of 100 only means that the code checks found no fault. The untrained 27B passes 32, or 37 with rules and checks.
- **The code checks don't show the distance to Opus.** Opus itself passes them on only 42 of 108 other real hard pages (39%), because they also mark many good pages. So 31, 32 or 37 of 100 doesn't mean that a model is close to Opus.
- **No comparison with Opus** on these pages.
- **78% of the training pages are drug lists.** Dev and test are mostly policy, benefit and handbook tables.
- **Only easy pages can have a known answer,** because both readers must agree. Hard layouts are missing from training, dev and test.
- **English only in training.** 95 of the 373 dev pages and 106 of the 372 test pages are Spanish.
- **One training run for each size.** A second run with another random start could give somewhat different numbers.
- **Wide ranges.** Dev has 63 families and test 70, so a few large families weigh a lot.
- **36 checked pages are a sample.** They don't prove that all 802 answers are right.

## 5. Approved tables

dc marked these 36 pages correct on 25 December 2026. Pages 1 to 20 are the first sample. Pages 21 to 36 are the second one, from new kinds of documents. The answers come from PyMuPDF with our own code, and Docling agreed.

Not every approved page was used to train the 9B. The first 20 were drawn before the dev and test families were enlarged, and before the English and position filters existed.

*(joined with left)* and *(joined with above)* mark a merged cell: it belongs to the cell on its left or above it. An empty cell is empty in the answer. The first row is shown as the header only because Markdown needs one. Headings and text around the tables are left out.

| No. | Document | Page | Kind | Tables | Used to train the 9B |
|---|---|---|---|---|---|
| 1 | 2026-TX-EG-H4527-054-000-ES | 8 | other | 1 | no, Spanish |
| 2 | 2026-DC-EG-H2406-053-000-EN | 28 | other | 1 | yes |
| 3 | Prior_Auth_MCORE_2026 | 7 | other | 1 | no, its document family is held out for dev and test |
| 4 | 2026-IN-EG-H2385-003-000-EN | 18 | evidence of coverage | 1 | yes |
| 5 | Sample-Medical-Policy-GA-IEX-2026 | 43 | certificate or policy | 1 | no, left out by the later filters |
| 6 | 2026-IN-EG-H2385-003-000-EN | 17 | evidence of coverage | 1 | yes |
| 7 | NM-Medicaid-TurquoiseCare-Handbook-ES | 124 | other | 1 | no, its document family is held out for dev and test |
| 8 | 2025-star-ratings-technical-notes | 205 | other | 1 | no, its document family is held out for dev and test |
| 9 | FL-SMMC-Handbook-EN | 97 | handbook | 1 | no, its document family is held out for dev and test |
| 10 | Prior_Auth_MOHIO_2026 | 178 | other | 1 | no, its document family is held out for dev and test |
| 11 | MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026 | 1 | SBC | 1 | no, its document family is held out for dev and test |
| 12 | Prior_Auth_MOHIO_2026 | 160 | other | 1 | no, its document family is held out for dev and test |
| 13 | The-Pandemic-Effect_Survey-Brief_FINAL | 7 | other | 1 | no, its document family is held out for dev and test |
| 14 | 2026-AZ-EG-H0321-002-000-ES | 26 | other | 1 | no, Spanish |
| 15 | Prior_Auth_MOHIO_2026 | 130 | other | 1 | no, its document family is held out for dev and test |
| 16 | 2026-KY-EG-H1889-030-000-EN | 21 | evidence of coverage | 1 | no, left out by the later filters |
| 17 | Prior_Auth_MCORE_2026 | 144 | other | 1 | no, its document family is held out for dev and test |
| 18 | 2026-TX-EG-H4527-054-000-EN | 6 | evidence of coverage | 1 | no, it fails the position check |
| 19 | Physical_Activity_Guidelines_2nd_edition | 40 | other | 1 | no, its document family is held out for dev and test |
| 20 | 2026-OH-EG-H1285-001-000-ES | 26 | other | 1 | no, Spanish |
| 21 | static-pharmacy-pdl-ca-large-group-4t-access-comp-dmhc-sept | 264 | drug list | 1 | yes |
| 22 | pharmacy-pdl-ny-lg-advantage-3t-jan-2026 | 313 | drug list | 1 | yes |
| 23 | IFP-M58644-UHC-IFP-PY26-IL-PDL-Sept2026-Updates | 65 | drug list | 1 | no, left out by the later filters |
| 24 | pharmacy-pdl-oxford-connecticut-advantage-4t-jan-2026 | 163 | drug list | 1 | yes |
| 25 | static-pharmacy-pdl-ca-large-group-4t-access-comp-cdi-sept | 220 | drug list | 1 | yes |
| 26 | TN-CoverKids-PDL | 92 | drug list | 2 | yes |
| 27 | pharmacy-pdl-ny-lg-advantage-3t-may-2026 | 372 | drug list | 1 | yes |
| 28 | PA-Community-Plan-for-Families-Medicaid-PDL | 42 | drug list | 1 | yes |
| 29 | pharmacy-pdl-ny-lg-access-3t-jan-2026 | 189 | drug list | 1 | yes |
| 30 | pharmacy-pdl-illinois-essential-4t-small-group-sept-2026 | 283 | drug list | 1 | yes |
| 31 | CO-CHP-Provider-Directory-EN | 20 | provider directory | 1 | no, left out by the later filters |
| 32 | TN-CHOICESProviderDirectory-East | 21 | provider directory | 1 | yes |
| 33 | MI-Doula-Directory | 8 | provider directory | 1 | yes |
| 34 | WA-BHSO-Handbook-EN | 12 | handbook | 1 | yes |
| 35 | WA-IMC-AHE-Handbook-EN | 63 | handbook | 1 | no, left out by the later filters |
| 36 | NE_Heritage_Health_Member_Handbook_EN | 58 | handbook | 1 | yes |


### 1. 2026-TX-EG-H4527-054-000-ES, page 8

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, Spanish. PDF: [2026-TX-EG-H4527-054-000-ES.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-TX-EG-H4527-054-000-ES.pdf), page 8.

**Known slip:** in the PDF, "Transporte de rutina" spans the first two columns and the title row spans all three. The answer has an empty cell in both places. Every text is in its right row and column.

| Beneficios adicionales del plan | *(joined with left)* |  |
|---|---|---|
| Servicios para la vista | Examen de la vista de rutina | \$0 de copago, por un examen de la vista de rutina cada año para proteger la vista y la salud |
| *(joined with above)* | Artículos para la vista de rutina | Una asignación de \$350 cada año para 1 par de marcos o lentes de contacto · Lentes con receta estándar gratuitos, incluso los lentes monofocales, bifocales, trifocales y progresivos de Nivel I (estándar) — todos con un revestimiento resistente a rayaduras · Acceso a una de las redes nacionales más grandes de Medicare Advantage de proveedores de servicios para la vista y de proveedores de tiendas minoristas · Artículos para la vista disponibles a través de proveedores en Internet, incluso Warby Parker y GlassesUSA · Usted es responsable de todos los costos de los artículos para la vista de proveedores fuera de la red de UnitedHealthcare Vision |
| Programa de acondicionamiento físico | *(joined with left)* | \$0 de copago Su programa de acondicionamiento físico le ayuda a mantenerse activo y conectado en el gimnasio, desde su domicilio o en su comunidad. Está disponible para usted sin costo e incluye: · Membresía gratuita a gimnasios en los sitios principales · Acceso a una amplia red nacional de centros de acondicionamiento físico y gimnasios · Videos de ejercicios a pedido y clases de acondicionamiento físico en vivo por Internet · Actividades para ejercitar la memoria por Internet |
| Transporte de rutina |  | \$0 de copago por 48 viajes en una sola dirección, desde o hacia citas médicas aprobadas y farmacias |

### 2. 2026-DC-EG-H2406-053-000-EN, page 28

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [2026-DC-EG-H2406-053-000-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-DC-EG-H2406-053-000-EN.pdf), page 28.

| Health need or concern | Services you may need | Your costs for in-network providers | Limitations, exceptions, & benefit information (rules about benefits) |
|---|---|---|---|
| You need help living at home (continued on next page) | Elderly and Persons with Physical Disabilities (EPD) waiver program services The EPD waiver offers a combination of in-home or community-based support services, which include: Case management: assistance with obtaining or coordinating health care services Personal care aide services: assistance with activities of daily living, such as dressing, eating, toileting, etc. Adult day health programs: non-residential services and supports promoting community inclusion and community-based care Respite care: assistance with daily needs when a primary caregiver is absent or unavailable | \$0 | To be eligible for the EPD waiver, you must: • Be a resident of the District of Columbia • Be a U.S. citizen or hold legal immigration status • Be eligible to receive DC Medicaid, with an income of less than 300% SSI or be eligible for spend down • Have no more than \$4,000 in countable assets • Require assistance with activities of daily living • Meet the “level of care” established for the waiver Contact your care team for assistance applying for EPD waiver benefits. |

### 3. Prior_Auth_MCORE_2026, page 7

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Prior_Auth_MCORE_2026.pdf](https://www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MCORE_2026.pdf), page 7.

| PA Criteria | Criteria Details |
|---|---|
| Indications | All Medically-accepted Indications. |
| Off-Label Uses | N/A |
| Exclusion Criteria | N/A |
| Required Medical Information | Pulmonary arterial hypertension (PAH): Diagnosis of PAH AND PAH is symptomatic AND One of the following: A) Diagnosis of PAH was confirmed by right heart catheterization or B) Patient is currently on any therapy for the diagnosis of PAH. Chronic thromboembolic pulmonary hypertension (CTEPH): One of the following: A) Both of the following: 1) Diagnosis of inoperable or persistent/recurrent CTEPH and 2) CTEPH is symptomatic OR B) Patient is currently on any therapy for the diagnosis of CTEPH. |
| Age Restrictions | N/A |
| Prescriber Restrictions | PAH, CTEPH: Prescribed by or in consultation with a pulmonologist or cardiologist. |
| Coverage Duration | PAH, CTEPH: plan year |
| Other Criteria | N/A |
| Prerequisite Therapy Required | Criteria DOES require use of a prerequisite Part D drug. |

### 4. 2026-IN-EG-H2385-003-000-EN, page 18

Kind: evidence of coverage. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [2026-IN-EG-H2385-003-000-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-IN-EG-H2385-003-000-EN.pdf), page 18.

| Frequently asked questions | Answers |
|---|---|
| What’s prior authorization? | Prior authorization means an approval from UHC PathWays Dual Care IN-S1 (PPO D-SNP) to seek services outside of our network or to get services not routinely covered by our network before you get the services. UHC PathWays Dual Care IN-S1 (PPO D-SNP) may not cover the service, procedure, item, or drug if you don’t get prior authorization. If you need urgent or emergency care or out-of-area dialysis services, you don’t need to get prior authorization first. UHC PathWays Dual Care IN-S1 (PPO D-SNP) can provide you or your provider with a list of services or procedures that require you to get prior authorization from UHC PathWays Dual Care IN-S1 (PPO D-SNP) before the service is provided. Refer to Chapter 3, of the Evidence of Coverage to learn more about prior authorization. Refer to the Benefits Chart in Chapter 4 of the Evidence of Coverage to learn which services require a prior authorization. If you have questions about whether prior authorization is required for specific services, procedures, items, or drugs, call Customer Service at the numbers listed at the bottom of this page for help. |

### 5. Sample-Medical-Policy-GA-IEX-2026, page 43

Kind: certificate or policy. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, left out by the later filters. PDF: [Sample-Medical-Policy-GA-IEX-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/iex-marketplace/sample-medical-policy/Sample-Medical-Policy-GA-IEX-2026.pdf), page 43.

| Amounts which you are required to pay as shown below in the Schedule of Benefits are based on Allowed Dental Amounts. | *(joined with left)* |
|---|---|
| What Are the Benefit Description and Frequency Limitations? | Benefits The Amount You Pay Which May Include a Co-insurance or Co-Payment. |
| Re-cement or re-bond fixed retainer - mandibular. Repair of fixed retainer, includes reattachment - maxillary. Repair of fixed retainer, includes reattachment - mandibular. |  |

### 6. 2026-IN-EG-H2385-003-000-EN, page 17

Kind: evidence of coverage. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [2026-IN-EG-H2385-003-000-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-IN-EG-H2385-003-000-EN.pdf), page 17.

| Frequently asked questions | Answers |
|---|---|
| Where’s UHC PathWays Dual Care IN-S1 (PPO D-SNP) available? | The service area for this plan includes: Adams, Allen, Bartholomew, Benton, Blackford, Boone, Brown, Carroll, Cass, Clark, Clay, Clinton, Crawford, Daviess, Dearborn, Decatur, DeKalb, Delaware, Dubois, Elkhart, Fayette, Floyd, Fountain, Franklin, Fulton, Gibson, Grant, Greene, Hamilton, Hancock, Harrison, Hendricks, Henry, Howard, Huntington, Jackson, Jasper, Jay, Jefferson, Jennings, Johnson, Knox, Kosciusko, La Porte, Lagrange, Lake, Lawrence, Madison, Marion, Marshall, Martin, Miami, Monroe, Montgomery, Morgan, Newton, Noble, Ohio, Orange, Owen, Parke, Perry, Pike, Porter, Posey, Pulaski, Putnam, Randolph, Ripley, Rush, Scott, Shelby, Spencer, St. Joseph, Starke, Steuben, Sullivan, Switzerland, Tippecanoe, Tipton, Union, Vanderburgh, Vermillion, Vigo, Wabash, Warren, Warrick, Washington, Wayne, Wells, White, Whitley Counties, Indiana. You must live in one of these areas to join the plan. Call Customer Service at the numbers listed at the bottom of this page for more information about whether the plan is available where you live. |

### 7. NM-Medicaid-TurquoiseCare-Handbook-ES, page 124

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [NM-Medicaid-TurquoiseCare-Handbook-ES.pdf](https://www.uhc.com/communityplan/assets/plandocuments/handbook/es/NM-Medicaid-TurquoiseCare-Handbook-ES.pdf), page 124.

| Centros de Servicios de Salud para Indígenas en el área de Albuquerque (continuación) | *(joined with left)* | *(joined with left)* |
|---|---|---|
| Santa Clara Health Center | Route 5, Box 446 Espanola, NM 87532 | 505-753-9421 |
| Santa Fe Indian Center | 1700 Cerrillos Road Santa Fe, NM 87501 |  |
| Santo Domingo Behavioral Health | 10 Tesuque Street Santo Domingo Pueblo, NM 81052 | 505-465-2733 |
| Southern Ute Tribal Clinic | 69 Capote Dr Ignacio, CO 81137 | 970-563-4581 |
| Taos/Picuris Service Unit | 1090 Goat Springs Road Taos, NM 87571 | 575-758-6977 |
| Taos Pueblo Health and Community Services Division | Day School Road 716 Taos, NM 87571 | 575-758-7824 |
| To’hajiilee Behavioral Health | I-40, Exit 131, North 3 miles To’hajiilee, NM 87026 | 505-833-1571 |
| Ute Mountain Ute Health Center | Rousting Willow Complex D Towaoc, CO 81334 | 970-565-4441 |
| Ysleta Del Sur Pueblo Community Health Center | 9314 Juanchido Lane El Paso, TX 79907 | 915-858-1076 |
| Zia Health Clinic | 155 B Capital Square Drive Zia Pueblo, NM 87053 | 505-867-5258 |
| Zuni Indian Hospital | Route 301 North, B Street P.O. Box 467, Zuni, NM 87327 | 505-782-7405 |
| Zuni Pueblo Division of Health Services | 1203 B State Highway 53 Zuni, NM 87327 | 505-782-7233 |

### 8. 2025-star-ratings-technical-notes, page 205

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [2025-star-ratings-technical-notes.pdf](https://www.cms.gov/files/document/2025-star-ratings-technical-notes.pdf), page 205.

| HPMS Field Label | Field Description |
|---|---|
| Contract Number | The contract number associated with the data |
| Organization Marketing Name | The name the contract markets to members |
| Contract Name | The name the contract is known by in HPMS |
| Parent Organization | The parent organization of the contract |
| Disaster Flag 2023 | Indicates if the contract was affected by a 2023 disaster or not (valid values “Affected”, “Not Affected” or “Too New“) |
| Total Cnty in SA 2023 | The total number of counties in the contract’s 2023 service area (SA) |
| Num Cnty IA 2023 | The number of counties from the contract’s total SA designated as FEMA Individual Assistance (IA) counties in a 2023 disaster |
| IA Enrolled 2023 | The number of members residing in the contract SA designated FEMA IA counties in a 2023 disaster |
| Total Enrolled 2023 | The total number of members residing in the contract’s 2023 SA |
| IA % 2023 | The percent of members living in IA areas in a 2023 disaster (IA Enrolled)/(Total Enrolled) |
| IA % Rounded 2023 | The percent of members living in IA areas in a 2023 disaster rounded to an integer |
| >25% 2023 | Flag that indicates if the contract has met the 25% threshold for 2023 disasters (Yes: >= 25 %, No: &lt;25%) |
| >60% 2023 | Flag that indicates if the contract has met the 60% threshold for 2023 disasters (Yes: >= 60 %, No: &lt;60%) |
| Disaster Flag 2022 | Indicates if the contract was affected by a 2022 disaster or not (valid values “Affected”, “Not Affected” or “Too New“) |
| Total Cnty in SA 2022 | The total number of counties in the contract’s 2022 service area (SA) |
| Num Cnty IA 2022 | The number of counties from the contract’s total SA designated as FEMA Individual Assistance (IA) counties in a 2022 disaster |
| IA Enrolled 2022 | The number of members residing in the contract SA designated FEMA IA counties in a 2022 disaster |
| Total Enrolled 2022 | The total number of members residing in the contract’s 2022 SA |
| IA % 2022 | The percent of members living in IA areas in a 2022 disaster (IA Enrolled)/(Total Enrolled) |
| IA % Rounded 2022 | The percent of members living in IA areas in a 2022 disaster rounded to an integer |
| >=25% 2022 | Flag that indicates if the contract has met the 25% threshold for 2022 disasters (Yes: >= 25 %, No: &lt;25%) |

### 9. FL-SMMC-Handbook-EN, page 97

Kind: handbook. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [FL-SMMC-Handbook-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/handbook/en/FL-SMMC-Handbook-EN.pdf), page 97.

| Service | Description | Coverage/Limitations | Prior authorization |
|---|---|---|---|
| Home Visit by a Clinical Social Worker | Various. | One additional visit per day. For members ages 21 and older. | No |
| Expanded benefits – Pathways to prosperity | *(joined with left)* | *(joined with left)* | *(joined with left)* |
| Housing Assistance | Services that support a member in the preparation for and transition into housing. | Assistance to all enrollees seeking safe and stable housing. | No |
| Housing Assistance | Peer support promoting skills for coping with and managing symptoms while utilizing natural resources and the preservation and enhancement of community living skills with the assistance of a peer support specialist. | Peer support to promote skills to support coping and managing housing needs. | No |
| Housing Assistance | Incidentals such as cash assistance for rental deposit(s), rent, utilities, moving expenses, etc. | Covering one-time incidentals like shut-off notices,moving expenses, rental deposits, utilities, etc. | No |
| Food Assistance | Medical nutrition group meals per diem; not otherwise specified. | Enrollees diagnosed with SMI who are discharged from a hospital or facility, access to 14 home-delivered meals per year. | No |

### 10. Prior_Auth_MOHIO_2026, page 178

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Prior_Auth_MOHIO_2026.pdf](https://www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf), page 178.

| PA Criteria | Criteria Details |
|---|---|
| Indications | All Medically-accepted Indications. |
| Off-Label Uses | N/A |
| Exclusion Criteria | N/A |
| Required Medical Information | Heterozygous familial hypercholesterolemia (HeFH), hypercholesterolemia, or Prevention of Cardiovascular (CV) Events in patients at increased risk for major adverse cardiovascular events (Initial): One of the following diagnoses: A) Heterozygous familial hypercholesterolemia (HeFH), B) Hypercholesterolemia, C) At increased risk for a major adverse CV event (e.g., cardiovascular death, myocardial infarction, stroke, or coronary revascularization). One of the following: (1) used as adjunct to statin therapy, (2) patient has intolerance to a statin, OR (3) patient has a contraindication to all statins. One of the following LDL-C values within the last 120 days: (1) LDL-C greater than or equal to 55 mg/dL with ASCVD or (2) LDL-C greater than or equal to 70 mg/dL without ASCVD. |
| Age Restrictions | N/A |
| Prescriber Restrictions | N/A |
| Coverage Duration | Initial, Reauth: Plan year |
| Other Criteria | HeFH or hypercholesterolemia, or Prevention of Cardiovascular (CV) Events in patients at increased risk for major adverse cardiovascular events (Reauth): Patient demonstrates positive clinical response to therapy. Patient continues to receive other lipid-lowering treatment (e.g., statins, ezetimibe) or patient has an inability to take other lipid-lowering therapy (e.g., statins, ezetimibe). |
| Prerequisite Therapy Required | Criteria DOES require use of a prerequisite Part D drug. |

### 11. MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026, page 1

Kind: SBC. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/shop-marketplace/ny/MTRO-NG-50100100-EPO-ZD-26-SILVER-NS-INN-DEP-25-Calendar-Year-2026.pdf), page 1.

| Important Questions | Answers | Why This Matters: |
|---|---|---|
| What is the overall deductible? | \$0 | See the Common Medical Events chart below for your costs for services this plan covers. |
| Are there services covered before you meet your deductible? | No. | See the Common Medical Events chart below for your costs for services this plan covers. |
| Are there other deductibles for specific services? | Yes, Prescription drugs -- \$200 per person does not apply to Tier 1 drugs. There are no other deductibles. | You must pay all of the costs for these services up to the specific deductible amount before this plan begins to pay for these services. |
| What is the out-of-pocket limit for this plan? | Network: \$9,300 Individual / \$18,600 Family | The out-of-pocket limit is the most you could pay in a year for covered services. If you have other family members in this plan, they have to meet their own out-of-pocket limits until the overall family out-of-pocket limit has been met. |
| What is not included in the out-of-pocket limit? | Premiums, balance-billing charges, and health care this plan doesn’t cover. | Even though you pay these expenses, they don't count toward the out-of-pocket limit. |
| Will you pay less if you use a network provider? | Yes. See www.whyuhc.com/welcometouhc or call 1-800-444-6222 for a list of network providers. | This plan uses a provider network. You will pay less if you use a provider in the plan’s network. You will pay the most if you use an out-of-network provider, and you might receive a bill from a provider for the difference between the provider’s charge and what your plan pays (balance billing). Be aware, your network provider might use an out-of-network provider for some services (such as lab work). Check with your provider before you get services. |
| Do you need a referral to see a specialist? | No. | You can see the specialist you choose without a referral. |

### 12. Prior_Auth_MOHIO_2026, page 160

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Prior_Auth_MOHIO_2026.pdf](https://www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf), page 160.

| PA Criteria | Criteria Details |
|---|---|
| Indications | All Medically-accepted Indications. |
| Off-Label Uses | N/A |
| Exclusion Criteria | N/A |
| Required Medical Information | Initial: Diagnosis of moderate to severe vasomotor symptoms due to menopause. Prescriber attests that baseline serum alanine aminotransferase (ALT), serum aspartate aminotransferase (AST) and total bilirubin levels are less than 2 times the upper limit of normal (ULN) prior to initiating Lynkuet. |
| Age Restrictions | N/A |
| Prescriber Restrictions | N/A |
| Coverage Duration | Initial: 6 months. Reauth: Plan Year. |
| Other Criteria | Reauth: Patient demonstrates positive clinical response to therapy. Provider attests that patient's liver tests will be closely monitored for abnormalities throughout therapy. |
| Prerequisite Therapy Required | Criteria DOES NOT require use of a prerequisite Part D drug. |

### 13. The-Pandemic-Effect_Survey-Brief_FINAL, page 7

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [The-Pandemic-Effect_Survey-Brief_FINAL.pdf](https://iwpr.org/wp-content/uploads/2022/03/The-Pandemic-Effect_Survey-Brief_FINAL.pdf), page 7.

| Retirement Benefits | Overall | White | Black | Hispanic | All Other | HS/GED or Less | Some College or Associates | Bachelors | Graduate or Professional | Full-Time | Part-Time | Not currently employed | Straight | LGBTQ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Not important | 4.6 | 4.7 | 6.9 | 2.8 | 4.3 | 6.8 | 2.7 | 2.2 | 5.7 | 3.5 | 6.3 | 5.3 | 3.8 | 8.1 |
| Somewhat important | 10.8 | 8.4 | 13.7 | 17.5 | 6.6 | 16.0 | 9.0 | 3.1 | 9.7 | 11.5 | 14.0 | 8.4 | 8.9 | 19.6 |
| Important | 27.3 | 28.7 | 28.7 | 20.4 | 32.1 | 31.4 | 28.7 | 24.3 | 14.7 | 29.6 | 28.8 | 23.6 | 26.8 | 29.6 |
| Very important | 57.4 | 58.2 | 50.7 | 59.3 | 57.0 | 45.9 | 59.5 | 70.3 | 70.0 | 55.5 | 50.9 | 62.6 | 60.5 | 42.7 |
| Job Security | Overall | White | Black | Hispanic | All Other | HS/GED or Less | Some College or Associates | Bachelors | Graduate or Professional | Full-Time | Part-Time | Not currently employed | Straight | LGBTQ |
| Not important | 4.5 | 3.3 | 9.7 | 4.9 | 3.7 | 7.4 | 3.1 | 3.6 | 0.1 | 1.2 | 6.2 | 8.1 | 4.1 | 6.2 |
| Somewhat important | 14.8 | 13.5 | 18.8 | 17.6 | 11.7 | 17.9 | 13.0 | 8.8 | 18.8 | 12.4 | 31.7 | 11.0 | 15.0 | 13.9 |
| Important | 27.3 | 28.7 | 24.8 | 22.1 | 32.9 | 25.5 | 30.5 | 31.5 | 18.8 | 27.2 | 32.2 | 25.4 | 25.6 | 35.1 |
| Very important | 53.4 | 54.5 | 46.7 | 55.5 | 51.7 | 49.3 | 53.5 | 56.2 | 62.3 | 59.3 | 30.0 | 55.5 | 55.2 | 44.9 |
| Control Over Your Own Schedule | Overall | White | Black | Hispanic | All Other | HS/GED or Less | Some College or Associates | Bachelors | Graduate or Professional | Full-Time | Part-Time | Not currently employed | Straight | LGBTQ |
| Not important | 10.2 | 9.9 | 14.3 | 12.1 | 3.2 | 18.8 | 6.3 | 1.9 | 5.1 | 10.0 | 14.3 | 8.7 | 10.2 | 10.2 |
| Somewhat important | 28.4 | 29.8 | 24.4 | 27.1 | 28.2 | 27.0 | 26.1 | 33.2 | 32.1 | 32.0 | 35.9 | 20.4 | 28.5 | 27.9 |
| Important | 25.7 | 23.1 | 33.9 | 24.1 | 31.9 | 24.0 | 31.4 | 26.7 | 14.1 | 30.6 | 25.4 | 19.3 | 25.6 | 26.2 |
| Very important | 35.8 | 37.2 | 27.4 | 36.7 | 36.8 | 30.3 | 36.2 | 38.3 | 48.6 | 27.5 | 24.4 | 51.6 | 35.8 | 35.8 |

### 14. 2026-AZ-EG-H0321-002-000-ES, page 26

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, Spanish. PDF: [2026-AZ-EG-H0321-002-000-ES.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-AZ-EG-H0321-002-000-ES.pdf), page 26.

| Beneficios | Sistema de Contención de Costos del Cuidado de la Salud de Arizona (AHCCCS) | *(joined with left)* | UHC Dual Complete AZ-S001 (HMO-POS D-SNP) |
|---|---|---|---|
|  | QMB+ | SLMB+ or FBDE | En una sección anterior de esta guía se encuentran las tablas de beneficios con la cantidad que usted tiene que pagar. |
| Cuidado de los pies | Con cobertura | Con cobertura | Con cobertura |
| Cuidado de la salud a domicilio | Con cobertura | Con cobertura | Con cobertura |
| Cuidados paliativos | Con cobertura | Con cobertura | Con cobertura |
| Servicios hospitalarios para pacientes ambulatorios | Con cobertura | Con cobertura | Con cobertura |
| Diálisis renal | Con cobertura | Con cobertura | Con cobertura |
| Prótesis | Con cobertura | Con cobertura | Con cobertura |

### 15. Prior_Auth_MOHIO_2026, page 130

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Prior_Auth_MOHIO_2026.pdf](https://www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MOHIO_2026.pdf), page 130.

| PA Criteria | Criteria Details |
|---|---|
| Indications | All Medically-accepted Indications. |
| Off-Label Uses | N/A |
| Exclusion Criteria | N/A |
| Required Medical Information | Mantle Cell Lymphoma (MCL): Diagnosis of MCL. Disease is one of the following: a) relapsed, or b) refractory. Patient has received at least two prior systemic therapies [e.g., chemotherapy] for MCL, one of which is a Bruton Tyrosine Kinase (BTK) inhibitor therapy [e.g., Calquence (acalabrutinib), Imbruvica (ibrutinib)]. Chronic Lymphocytic Leukemia (CLL)/Small Lymphocytic Lymphoma (SLL): Diagnosis of one of the following: a) CLL, or b) SLL. Patient has previously been treated with a covalent BTK inhibitor [e.g., Calquence (acalabrutinib), Imbruvica (ibrutinib)]. |
| Age Restrictions | N/A |
| Prescriber Restrictions | N/A |
| Coverage Duration | Plan year |
| Other Criteria | Approve for continuation of prior therapy if within the past 120 days. |
| Prerequisite Therapy Required | Criteria DOES require use of a prerequisite Part D drug. |

### 16. 2026-KY-EG-H1889-030-000-EN, page 21

Kind: evidence of coverage. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, left out by the later filters. PDF: [2026-KY-EG-H1889-030-000-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-KY-EG-H1889-030-000-EN.pdf), page 21.

| Benefits | Medicaid | UHC Dual Complete KY-S3 (PPO D-SNP) |
|---|---|---|
| Outpatient Hospital Services | Covered | Covered |
| Renal Dialysis | Covered | Covered |
| Prosthetic Devices | Covered | Covered |

### 17. Prior_Auth_MCORE_2026, page 144

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Prior_Auth_MCORE_2026.pdf](https://www.uhc.com/communityplan/online_documents/ovation/pdf/mapd/en/2026/Prior_Auth_MCORE_2026.pdf), page 144.

| PA Criteria | Criteria Details |
|---|---|
| Indications | All Medically-accepted Indications. |
| Off-Label Uses | N/A |
| Exclusion Criteria | N/A |
| Required Medical Information | Breast Cancer: All of the following: A) Diagnosis of breast cancer, B) Disease is human epidermal growth factor receptor 2-positive (HER2+), AND C) One of the following: 1) All of the following: a) Disease is recurrent or stage IV breast cancer, b) Disease is hormone receptor positive (HR+), and c) Used in combination with an aromatase inhibitor [eg, Aromasin (exemestane), Femara (letrozole), Arimedex (anastrozole)], OR 2) Both of the following: a) One of the following: i) Disease is recurrent or stage IV breast cancer, or ii) Breast cancer is unresponsive to preoperative systemic therapy (e.g., chemotherapy), and b) Used in combination with trastuzumab or Xeloda (capecitabine). |
| Age Restrictions | N/A |
| Prescriber Restrictions | N/A |
| Coverage Duration | Plan year |
| Other Criteria | Approve for continuation of prior therapy if within the past 120 days. |
| Prerequisite Therapy Required | Criteria DOES require use of a prerequisite Part D drug. |

### 18. 2026-TX-EG-H4527-054-000-EN, page 6

Kind: evidence of coverage. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, it fails the position check. PDF: [2026-TX-EG-H4527-054-000-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/en/2026-TX-EG-H4527-054-000-EN.pdf), page 6.

The later position check does not confirm this page: Docling puts at least one cell elsewhere. dc marked the table correct.

| Additional plan benefits | *(joined with left)* | *(joined with left)* |
|---|---|---|
| Routine dental benefits Covered in and out-of-network. | Preventive and comprehensive services | \$3,000 allowance for all covered dental services\* \$0 copay for covered preventive and comprehensive services like cleanings, fillings, crowns, bridges and dentures · No annual deductible · Access to one of the largest national dental networks · Freedom to see any dentist |
| Vision services | Routine eye exam | \$0 copay for a routine eye exam each year to help protect your eyesight and health |
| *(joined with above)* | Routine eyewear | \$350 allowance every year for 1 pair of frames or contacts · Free standard prescription lenses including single vision, bifocals, trifocals and Tier I (standard) progressives — all with scratch-resistant coating · Access to one of Medicare Advantage’s largest national networks of vision providers and retail providers · Eyewear available from many online providers, including Warby Parker and GlassesUSA · You are responsible for all eyewear costs from providers outside of the UnitedHealthcare Vision network |
| Fitness program | *(joined with left)* | \$0 copay Your fitness program helps you stay active and connected at the gym, from home or in your community. It’s available to you at no cost and includes: · Free gym membership at core locations · Access to a large national network of gyms and fitness locations · On-demand workout videos and live streaming fitness classes · Online memory fitness activities |
| Routine transportation | *(joined with left)* | \$0 copay for 48 one-way trips to or from approved medically related appointments and pharmacies |

### 19. Physical_Activity_Guidelines_2nd_edition, page 40

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, its document family is held out for dev and test. PDF: [Physical_Activity_Guidelines_2nd_edition.pdf](https://odphp.health.gov/sites/default/files/2019-09/Physical_Activity_Guidelines_2nd_edition.pdf), page 40.

The later position check does not confirm this page: Docling puts at least one cell elsewhere. dc marked the table correct.

| Outcome | Population | Benefit | Acute | Habitual |
|---|---|---|---|---|
| Cognition | Children ages 6 to 13 years | Improved cognition (performance on academic achievement tests, executive function, processing speed, memory) | ▪ | ▪ |
| *(joined with above)* | Adults | Reduced risk of dementia (including Alzheimer’s disease) |  | ▪ |
| *(joined with above)* | Adults older than age 50 years | Improved cognition (executive function, attention, memory, crystallized intelligence,\* processing speed) |  | ▪ |
| Quality of life | Adults | Improved quality of life |  | ▪ |
| Depressed mood and depression | Children ages 6 to 17 years and adults | Reduced risk of depression Reduced depressed mood |  | ▪ |
| Anxiety | Adults | Reduced short-term feelings of anxiety (state anxiety) | ▪ |  |
| *(joined with above)* | Adults | Reduced long-term feelings and signs of anxiety (trait anxiety) for people with and without anxiety disorders |  | ▪ |
| Sleep | Adults | Improved sleep outcomes (increased sleep efficiency, sleep quality, deep sleep; reduced daytime sleepiness, frequency of use of medication to aid sleep) |  | ▪ |
| *(joined with above)* | Adults | Improved sleep outcomes that increase with duration of acute episode | ▪ |  |

### 20. 2026-OH-EG-H1285-001-000-ES, page 26

Kind: other. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, Spanish. PDF: [2026-OH-EG-H1285-001-000-ES.pdf](https://www.uhc.com/communityplan/assets/plandocuments/2026/enrollmentkit/es/2026-OH-EG-H1285-001-000-ES.pdf), page 26.

| Beneficios | Medicaid | UHC Dual Complete OH-S2 (HMO D-SNP) |
|---|---|---|
| Suministros y Servicios para la Diabetes | Con cobertura | Con cobertura |
| Equipo Médico Duradero | Con cobertura | Con cobertura |
| Cuidado de los Pies | Con cobertura | Con cobertura |
| Cuidado de Asistencia Médica a Domicilio | Con cobertura | Con cobertura |
| Cuidados para Enfermos Terminales | Con cobertura | Con cobertura |
| Servicios Hospitalarios para Pacientes Ambulatorios | Con cobertura | Con cobertura |
| Diálisis Renal | Con cobertura | Con cobertura |
| Prótesis | Con cobertura | Con cobertura |
| Servicios Dentales Adicionales | Con cobertura | Con cobertura |
| Cuidado de los Pies Adicional | Sin cobertura | Con cobertura |
| Planificación Familiar | Con cobertura | Con cobertura limitada |
| Servicios para la Vista Adicionales | Con cobertura | Con cobertura |
| Servicios a Domicilio y en Community Based (HCBS) | Con cobertura | Sin cobertura |
| Artículos de Venta Sin Receta | Con cobertura | Con cobertura |
| Examen Médico para una Oferta de Empleo | Con cobertura | Sin cobertura |
| Cuidado Antes y Después del Parto | Con cobertura | Sin cobertura |
| Healthchek | Con cobertura | Sin cobertura |
| Adicción a Drogas y Alcohol | Con cobertura | Con cobertura |
| Acupuntura | Con cobertura | Con cobertura limitada |

### 21. static-pharmacy-pdl-ca-large-group-4t-access-comp-dmhc-sept, page 264

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [static-pharmacy-pdl-ca-large-group-4t-access-comp-dmhc-sept.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/static-pharmacy-pdl-ca-large-group-4t-access-comp-dmhc-sept.pdf), page 264.

| Prescription drug name | Drug tier | Coverage requirements & limits |
|---|---|---|
| mimvey oral tablet 1-0.5 mg | 1 |  |
| minzoya oral tablet 0.1-20 mg-mcg(21) | 1 | H |
| mono-linyah oral tablet 0.25-35 mg-mcg | 1 | H |
| MYFEMBREE ORAL TABLET 40-1-0.5 MG (relugolix-estradiol-norethind) | 2 | PA; QL (1 tablet day.) |
| NATAZIA ORAL TABLET 3/2-2/2-3/1 MG (estradiol valerate-dienogest) | 1 | H |
| necon 0.5/35 (28) oral tablet 0.5-35 mg-mcg | 1 | H |
| NEXTSTELLIS ORAL TABLET 3-14.2 MG (drospirenone-estetrol) | 4 | H |
| nikki oral tablet 3-0.02 mg | 1 | H |
| norelgestromin-eth estradiol transdermal patch weekly 150-35 mcg/24hr | 1 | H |
| norethin ace-eth estrad-fe oral capsule 1-20 mg-mcg(24) | 1 | H |
| norethin ace-eth estrad-fe oral tablet chewable 1-20 mg-mcg(24) | 1 | H |
| norethindrone acet-ethinyl est oral tablet 1-20 mg-mcg | 1 | H |
| norethindrone-eth estradiol oral tablet 0.5-2.5 mg-mcg, 1-5 mg-mcg | 1 |  |
| norgestimate-eth estradiol oral tablet 0.25-35 mg-mcg | 1 | H |
| norgestimate-ethinyl estradiol triphasic oral tablet 0.18/0.215/0.25 mg-25 mcg, 0.18/0.215/0.25 mg-35 mcg | 1 | H |
| nortrel 0.5/35 (28) oral tablet 0.5-35 mg-mcg | 1 | H |
| nortrel 1/35 (21) oral tablet 1-35 mg-mcg | 1 | H |
| nortrel 1/35 (28) oral tablet 1-35 mg-mcg | 1 | H |
| nortrel 7/7/7 oral tablet 0.5/0.75/1-35 mg-mcg | 1 | H |
| nylia 1/35 oral tablet 1-35 mg-mcg | 1 | H |
| nylia 7/7/7 oral tablet 0.5/0.75/1-35 mg-mcg | 1 | H |
| ORIAHNN ORAL CAPSULE THERAPY PACK 300-1-0.5 & 300 MG (elagolix-estradiol-norethind) | 2 | PA; QL (2 capsules per day.) |
| philith oral tablet 0.4-35 mg-mcg | 1 | H |
| pimtrea oral tablet 0.15-0.02/0.01 mg (21/5) | 1 | H |
| portia-28 oral tablet 0.15-30 mg-mcg | 1 | H |

### 22. pharmacy-pdl-ny-lg-advantage-3t-jan-2026, page 313

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [pharmacy-pdl-ny-lg-advantage-3t-jan-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-ny-lg-advantage-3t-jan-2026.pdf), page 313.

| Therapeutic class | Medication name | Generic medication name | Drug tier | PA\*\* | QL\*\*\* | Step therapy | Specialty |
|---|---|---|---|---|---|---|---|
| Hemostasis Agents - Drugs to Stop Bleeding | HEMLIBRA INJ 300/2ML | EMICIZUMAB-KXWH SUBCUTANEOUS SOLN 300 MG/2ML (150 MG/ML) | Tier 2 | X |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMLIBRA INJ 30MG/ML | EMICIZUMAB-KXWH SUBCUTANEOUS SOLN 30 MG/ML | Tier 2 | X |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMLIBRA INJ 60/0.4 | EMICIZUMAB-KXWH SUBCUTANEOUS SOLN 60 MG/0.4ML (150 MG/ML) | Tier 2 | X |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMLIBRA SOL 12/0.4ML | EMICIZUMAB-KXWH SUBCUTANEOUS SOLN 12 MG/0.4ML (30 MG/ML) | Tier 2 | X |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMOFIL M INJ 1000UNIT | ANTIHEMOPHILIC FACTOR (HUMAN) FOR INJ 1000 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMOFIL M INJ 1700UNIT | ANTIHEMOPHILIC FACTOR (HUMAN) FOR INJ 1700 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMOFIL M INJ 250UNIT | ANTIHEMOPHILIC FACTOR (HUMAN) FOR INJ 250 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HEMOFIL M INJ 500UNIT | ANTIHEMOPHILIC FACTOR (HUMAN) FOR INJ 500 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HUMATE-P SOL 2400UNIT | ANTIHEMOPHILIC FACTOR/VWF (HUMAN) FOR INJ 1000-2400 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HUMATE-P SOL 250-600 | ANTIHEMOPHILIC FACTOR/VWF (HUMAN) FOR INJ 250-600 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HUMATE-P SOL 500-1200 | ANTIHEMOPHILIC FACTOR/VWF (HUMAN) FOR INJ 500-1200 UNIT | Tier 2 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | HYMPAVZI INJ 150MG/ML | MARSTACIMAB-HNCQ SUBCUTANEOUS SOLN AUTO-INJ 150 MG/ML | Tier 2 | X | X |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | IDELVION SOL 1000UNIT | COAGULATION FACTOR IX (RECOMB) (RIX-FP) FOR INJ 1000 UNIT | Tier 3 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | IDELVION SOL 2000UNIT | COAGULATION FACTOR IX (RECOMB) (RIX-FP) FOR INJ 2000 UNIT | Tier 3 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | IDELVION SOL 250UNIT | COAGULATION FACTOR IX (RECOMB) (RIX-FP) FOR INJ 250 UNIT | Tier 3 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | IDELVION SOL 3500UNIT | COAGULATION FACTOR IX (RECOMB) (RIX-FP) FOR INJ 3500 UNIT | Tier 3 |  |  |  | X |
| Hemostasis Agents - Drugs to Stop Bleeding | IDELVION SOL 500UNIT | COAGULATION FACTOR IX (RECOMB) (RIX-FP) FOR INJ 500 UNIT | Tier 3 |  |  |  | X |

### 23. IFP-M58644-UHC-IFP-PY26-IL-PDL-Sept2026-Updates, page 65

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, left out by the later filters. PDF: [IFP-M58644-UHC-IFP-PY26-IL-PDL-Sept2026-Updates.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/IFP-M58644-UHC-IFP-PY26-IL-PDL-Sept2026-Updates.pdf), page 65.

| Drug name | Tier | Notes |
|---|---|---|
| olmesa medox tab 40mg | 2 | QL; Maximum of 1 tablet per day. |
| olmesa medox tab 5mg | 2 | QL; Maximum of 2 tablets per day. |
| telmisartan tab 20mg | 3 | QL; Maximum of 1 tablet per day. |
| telmisartan tab 40mg | 3 | QL; Maximum of 1 tablet per day. |
| telmisartan tab 80mg | 3 | QL; Maximum of 1 tablet per day. |
| telmisartan-hydrochlorothiazide tab 40-12.5 mg | 3 | QL; Maximum of 1 tablet per day. |
| telmisartan-hydrochlorothiazide tab 80-12.5 mg | 3 | QL; Maximum of 2 tablets per day. |
| telmisartan-hydrochlorothiazide tab 80-25 mg | 3 | QL; Maximum of 1 tablet per day. |
| valsartan tab 160 mg | 2 | QL; Maximum of 2 tablets per day. |
| valsartan tab 320 mg | 2 | QL; Maximum of 1 tablet per day. |
| valsartan tab 40 mg | 2 | QL; Maximum of 2 tablets per day. |
| valsartan tab 80 mg | 2 | QL; Maximum of 2 tablets per day. |
| valsartan-hydrochlorothiazide tab 160-12.5 mg | 2 | QL; Maximum of 1 tablet per day. |
| valsartan-hydrochlorothiazide tab 160-25 mg | 2 | QL; Maximum of 1 tablet per day. |
| valsartan-hydrochlorothiazide tab 320-12.5 mg | 2 | QL; Maximum of 1 tablet per day. |
| valsartan-hydrochlorothiazide tab 320-25 mg | 2 | QL; Maximum of 1 tablet per day. |
| valsartan-hydrochlorothiazide tab 80-12.5 mg | 2 | QL; Maximum of 1 tablet per day. |
| Angiotensin-converting Enzyme (ACE) Inhibitors | *(joined with left)* | *(joined with left)* |
| amlod/benazp cap 10-20mg | 2 | QL; Maximum of 1 capsule per day. |
| amlod/benazp cap 10-40mg | 2 | QL; Maximum of 1 capsule per day. |
| amlod/benazp cap 2.5-10mg | 2 | QL; Maximum of 1 capsule per day. |
| amlod/benazp cap 5-10mg | 2 | QL; Maximum of 1 capsule per day. |
| amlod/benazp cap 5-20mg | 2 | QL; Maximum of 1 capsule per day. |
| amlod/benazp cap 5-40mg | 2 | QL; Maximum of 1 capsule per day. |
| benazep/hctz tab 10-12.5 | 3 | QL; Maximum of 1 tablet per day. |
| benazep/hctz tab 20-12.5 | 3 | QL; Maximum of 1 tablet per day. |
| benazep/hctz tab 20-25mg | 3 | QL; Maximum of 1 tablet per day. |
| benazep/hctz tab 5-6.25mg | 3 | QL; Maximum of 1 tablet per day. |
| benazepril tab 10mg | 2 | QL; Maximum of 2 tablets per day. |
| benazepril tab 20mg | 2 | QL; Maximum of 2 tablets per day. |
| benazepril tab 40mg | 2 | QL; Maximum of 2 tablets per day. |
| benazepril tab 5mg | 2 | QL; Maximum of 2 tablets per day. |
| captopr/hctz tab 25-15mg | 3 | QL; Maximum of 3 tablets per day. |
| captopr/hctz tab 25-25mg | 3 | QL; Maximum of 2 tablets per day. |
| captopr/hctz tab 50-15mg | 3 | QL; Maximum of 3 tablets per day. |
| captopr/hctz tab 50-25mg | 3 | QL; Maximum of 2 tablets per day. |
| captopril tab 100mg | 2 | QL; Maximum of 4 tablets per day. |
| captopril tab 12.5mg | 2 | QL; Maximum of 3 tablets per day. |
| captopril tab 25mg | 2 | QL; Maximum of 3 tablets per day. |
| captopril tab 50mg | 2 | QL; Maximum of 9 tablets per day. |
| enalapr/hctz tab 10-25mg | 2 | QL; Maximum of 2 tablets per day. |
| enalapr/hctz tab 5-12.5mg | 2 | QL; Maximum of 1 tablet per day. |
| enalapril tab 10mg | 2 | QL; Maximum of 2 tablets per day. |

### 24. pharmacy-pdl-oxford-connecticut-advantage-4t-jan-2026, page 163

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [pharmacy-pdl-oxford-connecticut-advantage-4t-jan-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-oxford-connecticut-advantage-4t-jan-2026.pdf), page 163.

| Therapeutic class | Medication name | Generic medication name | Drug tier\* | PA\*\* | Supply limit | Step therapy | Specialty |
|---|---|---|---|---|---|---|---|
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | QNAPRIL/HCTZ TAB 20-25MG | QUINAPRIL-HYDROCHLOROTHIAZIDE TAB 20-25 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | RANOLAZINE TAB 1000MG | RANOLAZINE TAB ER 12HR 1000 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | RANOLAZINE TAB 500MG ER | RANOLAZINE TAB ER 12HR 500 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | SACUB/VALSAR TAB 24-26MG | SACUBITRIL-VALSARTAN TAB 24-26 MG | Tier 1 | X | X |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | SACUB/VALSAR TAB 49-51MG | SACUBITRIL-VALSARTAN TAB 49-51 MG | Tier 1 | X | X |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | SACUB/VALSAR TAB 97-103MG | SACUBITRIL-VALSARTAN TAB 97-103 MG | Tier 1 | X | X |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | SPIRONO/HCTZ TAB 25/25 | SPIRONOLACTONE & HYDROCHLOROTHIAZIDE TAB 25-25 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TEKTURNA TAB 150MG | ALISKIREN FUMARATE TAB 150 MG (BASE EQUIVALENT) | Tier 3 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TEKTURNA TAB 300MG | ALISKIREN FUMARATE TAB 300 MG (BASE EQUIVALENT) | Tier 3 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TEKTURNA HCT TAB 300-12.5 | ALISKIREN-HYDROCHLOROTHIAZIDE TAB 300-12.5 MG | Tier 3 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TEKTURNA HCT TAB 300-25MG | ALISKIREN-HYDROCHLOROTHIAZIDE TAB 300-25 MG | Tier 3 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMIS/AMLOD TAB 40-10MG | TELMISARTAN-AMLODIPINE TAB 40-10 MG | Tier 1 |  |  | X |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMIS/AMLOD TAB 40-5MG | TELMISARTAN-AMLODIPINE TAB 40-5 MG | Tier 1 |  |  | X |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMIS/AMLOD TAB 80-10MG | TELMISARTAN-AMLODIPINE TAB 80-10 MG | Tier 1 |  |  | X |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMIS/AMLOD TAB 80-5MG | TELMISARTAN-AMLODIPINE TAB 80-5 MG | Tier 1 |  |  | X |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMISA/HCTZ TAB 40-12.5 | TELMISARTAN-HYDROCHLOROTHIAZIDE TAB 40-12.5 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMISA/HCTZ TAB 80-12.5 | TELMISARTAN-HYDROCHLOROTHIAZIDE TAB 80-12.5 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TELMISA/HCTZ TAB 80-25MG | TELMISARTAN-HYDROCHLOROTHIAZIDE TAB 80-25 MG | Tier 1 |  |  |  |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TENORETIC TAB 100 | ATENOLOL & CHLORTHALIDONE TAB 100-25 MG | Tier 4 |  |  | X |  |
| Cardiovascular Agents, Other - Miscellaneous Cardiac Drugs | TENORETIC TAB 50 | ATENOLOL & CHLORTHALIDONE TAB 50-25 MG | Tier 4 |  |  | X |  |

### 25. static-pharmacy-pdl-ca-large-group-4t-access-comp-cdi-sept, page 220

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [static-pharmacy-pdl-ca-large-group-4t-access-comp-cdi-sept.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/static-pharmacy-pdl-ca-large-group-4t-access-comp-cdi-sept.pdf), page 220.

| Prescription drug name | Drug tier | Coverage requirements & limits |
|---|---|---|
| GOLYTELY ORAL SOLUTION RECONSTITUTED 236 GM (peg 3350-kcl-nabcb-nacl-nasulf) | 1 | H |
| goodsense clearlax oral powder 17 gm/scoop | E | H |
| laxative osmotic oral powder 17 gm/scoop | E | H |
| magnesium citrate oral solution 1.745 gm/30ml | E | H |
| mm clearlax oral powder 17 gm/scoop | E | H |
| MOVIPREP ORAL SOLUTION RECONSTITUTED 100 GM (peg-kcl-nacl-nasulf-na asc-c) | 4 |  |
| na sulfate-k sulfate-mg sulf oral solution 17.5-3.13-1.6 gm/177ml | 1 |  |
| peg 3350 oral powder 17 gm/scoop | E | H |
| peg 3350-kcl-na bicarb-nacl oral solution reconstituted 420 gm | 1 | H |
| peg-3350/electrolytes oral solution reconstituted 236 gm | 1 | H |
| peg-3350/electrolytes/ascorbat oral solution reconstituted 100 gm | 1 |  |
| peg-kcl-nacl-nasulf-na asc-c oral solution reconstituted 100 gm | 1 |  |
| PEG-PREP ORAL KIT 5-210 MG-GM (bisacodyl-peg-kcl-nabicar-nacl) | 4 |  |
| PLENVU ORAL SOLUTION RECONSTITUTED 140 GM (peg-kcl-nacl-nasulf-na asc-c) | 2 |  |
| polyethylene glycol 3350 oral powder 17 gm/scoop | E | H |
| smooth lax oral powder 17 gm/scoop | E | H |
| SUFLAVE ORAL SOLUTION RECONSTITUTED 178.7 GM (peg 3350-kcl-nacl-nasulf-mgsul) | 3 |  |
| SUPREP BOWEL PREP KIT ORAL SOLUTION 17.5-3.13-1.6 GM/177ML (na sulfate-k sulfate-mg sulf) | 3 |  |
| SUTAB ORAL TABLET 1479-225-188 MG (sodium sulfate-mag sulfate-kcl) | 2 | H-N |
| CHOLELITHOLYTIC AGENTS - Drugs for the Stomach | *(joined with left)* | *(joined with left)* |
| BYLVAY (PELLETS) ORAL CAPSULE SPRINKLE 200 MCG (odevixibat) | 4 | PA; QL (2 capsules per day.); SP |
| BYLVAY (PELLETS) ORAL CAPSULE SPRINKLE 600 MCG (odevixibat) | 4 | PA; QL (1 capsule per day.); SP |

### 26. TN-CoverKids-PDL, page 92

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [TN-CoverKids-PDL.pdf](https://www.uhc.com/communityplan/assets/plandocuments/findadrug/tn-pdl/TN-CoverKids-PDL.pdf), page 92.

| Drug Name | Drug Tier | Notes |
|---|---|---|
| K-PHOS-NEUTRAL ORAL TABLET | 3 |  |
| k-prime oral tablet effervescent | 1 |  |
| K-TAB ORAL TABLET EXTENDED RELEASE | 3 | ST |
| k-tan plus oral capsule | 1 |  |
| lactated ringers irrigation solution | 1 |  |
| LEVOCARNITINE INJECTION SOLUTION | 3 |  |
| levocarnitine oral solution | 1 |  |
| levocarnitine oral tablet | 1 |  |
| levocarnitine sf oral solution | 1 |  |
| LIPO INTRAMUSCULAR SOLUTION | 3 |  |
| LIPO-B INTRAMUSCULAR SOLUTION | 3 |  |
| LIPO-C INTRAMUSCULAR SOLUTION | 3 |  |
| l-methylfolate calcium oral tablet | 1 | PA |
| l-methylfolate forte oral capsule 15-90.314 mg | 1 | PA |
| L-METHYLFOLATE FORTE ORAL CAPSULE 7.5-90.314 MG | 3 | PA |
| l-methylfolate oral tablet | 1 | PA |
| LOKELMA ORAL PACKET | 3 |  |
| LYSINE HCL INJECTION SOLUTION | 3 |  |
| lysiplex plus oral tablet | 1 |  |

| Drug Name | Drug Tier | Notes |
|---|---|---|
| M.V.I. ADULT INTRAVENOUS INJECTABLE | 3 |  |
| M.V.I. PEDIATRIC INTRAVENOUS SOLUTION RECONSTITUTED | 3 |  |
| MAGNEBIND 400 ORAL TABLET | 3 |  |
| magnesium chloride injection solution | 1 |  |
| magnesium sulfate in d5w intravenous solution | 1 |  |
| magnesium sulfate intravenous solution | 1 |  |
| MAGNESIUM SULFATE SOLUTION 50 % INJECTION | 3 |  |
| magnesium sulfate solution 50 % injection | 1 |  |
| MAGNESIUM SULFATE-NACL INTRAVENOUS SOLUTION | 3 |  |
| MANGANESE CHLORIDE INTRAVENOUS SOLUTION | 3 |  |
| MEPHYTON ORAL TABLET | 3 |  |
| METHYLCOBALAMIN INJECTION SOLUTION RECONSTITUTED | 3 |  |
| M-NATAL PLUS ORAL TABLET | 2 |  |
| monoject flush syringe intravenous solution | 1 |  |
| monoject sodium chloride flush intravenous solution | 1 |  |
| MULTIGEN FOLIC ORAL TABLET | 3 |  |

### 27. pharmacy-pdl-ny-lg-advantage-3t-may-2026, page 372

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [pharmacy-pdl-ny-lg-advantage-3t-may-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-ny-lg-advantage-3t-may-2026.pdf), page 372.

| Therapeutic class | Medication name | Generic medication name | Drug tier | PA\*\* | QL\*\*\* | Step therapy | Specialty |
|---|---|---|---|---|---|---|---|
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SIGNIFOR INJ 0.6MG/ML | PASIREOTIDE DIASPARTATE INJ 0.6 MG/ML (BASE EQUIV) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SIGNIFOR INJ 0.9MG/ML | PASIREOTIDE DIASPARTATE INJ 0.9 MG/ML (BASE EQUIV) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SOMAVERT INJ 10MG | PEGVISOMANT FOR INJ 10 MG (AS PROTEIN) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SOMAVERT INJ 15MG | PEGVISOMANT FOR INJ 15 MG (AS PROTEIN) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SOMAVERT INJ 20MG | PEGVISOMANT FOR INJ 20 MG (AS PROTEIN) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SOMAVERT INJ 25MG | PEGVISOMANT FOR INJ 25 MG (AS PROTEIN) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SOMAVERT INJ 30MG | PEGVISOMANT FOR INJ 30 MG (AS PROTEIN) | Tier 3 | X | X |  | X |
| Hormonal Agents, Suppressant (Pituitary) - Hormone Suppressants | SYNAREL SOL 2MG/ML | NAFARELIN ACETATE NASAL SOLN 2 MG/ML (200 MCG/ACT) (BASE EQ) | Tier 2 |  |  |  |  |
| Immune Suppressants | SKYRIZI INJ 150MG/ML | RISANKIZUMAB-RZAA SOLN PREFILLED SYRINGE 150 MG/ML | Tier 2 | X | X |  | X |
| Immune Suppressants | SKYRIZI PEN INJ 150MG/ML | RISANKIZUMAB-RZAA SOLN AUTO-INJECTOR 150 MG/ML | Tier 2 | X | X |  | X |
| Immune Suppressants - Immune System Drugs | ABRILADA INJ 20/0.4ML | ADALIMUMAB-AFZB PREFILLED SYRINGE KIT 20 MG/0.4ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ABRILADA INJ 40/0.8ML | ADALIMUMAB-AFZB PREFILLED SYRINGE KIT 40 MG/0.8ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ABRILADA 1PN INJ 40/0.8ML | ADALIMUMAB-AFZB AUTO-INJECTOR KIT 40 MG/0.8ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ABRILADA 2PN INJ 40/0.8ML | ADALIMUMAB-AFZB AUTO-INJECTOR KIT 40 MG/0.8ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ADALIMU-AACF INJ 40/0.8ML | ADALIMUMAB-AACF AUTO-INJECTOR KIT 40 MG/0.8ML | Tier 3 | X |  | X | X |
| Immune Suppressants - Immune System Drugs | ADALIMU-AACF KIT 40/0.8ML | ADALIMUMAB-AACF PREFILLED SYRINGE KIT 40 MG/0.8ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ADALIMU-AATY KIT 20/0.2ML | ADALIMUMAB-AATY PREFILLED SYRINGE KIT 20 MG/0.2ML | Tier 3 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ADALIMU-AATY KIT 40/0.4ML | ADALIMUMAB-AATY PREFILLED SYRINGE KIT 40 MG/0.4ML | Tier 2 | X | X | X | X |
| Immune Suppressants - Immune System Drugs | ADALIMU-AATY KIT 40/0.4ML | ADALIMUMAB-AATY AUTO-INJECTOR KIT 40 MG/0.4ML | Tier 3 | X | X | X | X |

### 28. PA-Community-Plan-for-Families-Medicaid-PDL, page 42

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [PA-Community-Plan-for-Families-Medicaid-PDL.pdf](https://www.uhc.com/communityplan/assets/plandocuments/findadrug/PA-PDL/PA-Community-Plan-for-Families-Medicaid-PDL.pdf), page 42.

| Drug Name | Reference | Brand-Generic | Requirements & Limits |
|---|---|---|---|
| Bipolar Agents - Drugs to Treat Mood Disorders |  |  |  |
| lithium |  | Generic |  |
| lithium carbonate er | Lithobid | Generic |  |
| lithium carbonate oral |  | Generic |  |
| Nonsteroidal Anti-Inflammatory Drugs - Pain/Anti-Inflammatory Drugs |  |  |  |
| Analgesics - Drugs to Treat Pain, Inflammation, and Muscle and Joint Conditions |  |  |  |
| ADVIL JUNIOR STRENGTH ORAL TABLET |  | Brand | QL |
| aspirin low dose | Bayer Aspirin EC Low Dose | Generic | QL |
| aspirin oral tablet 325 mg | Bayer Advanced Aspirin Reg St | Generic | QL |
| aspirin oral tablet chewable 81 mg | Bayer Low Dose | Generic | QL |
| aspirin oral tablet delayed release 325 mg | Bayer Aspirin | Generic |  |
| aspirin oral tablet delayed release 81 mg | Bayer Aspirin EC Low Dose | Generic | QL |
| aspirin rectal suppository 300 mg |  | Generic | QL |
| aspirin regimen | Bayer Aspirin EC Low Dose | Generic | QL |
| enteric aspirin | Bayer Aspirin | Generic | QL |
| enteric coated aspirin | Bayer Aspirin | Generic |  |
| salsalate oral |  | Generic | QL |
| Ophthalmic Agents, Other - Miscellaneous Eye Drugs |  |  |  |
| Ophthalmic Agents - Drugs to Treat Eye Conditions |  |  |  |
| artificial tears ophthalmic solution | GenTeal Tears | Generic |  |
| artificial tears pf | Bion Tears PF | Generic |  |
| atropine sulfate ophthalmic solution 1 % |  | Generic |  |

### 29. pharmacy-pdl-ny-lg-access-3t-jan-2026, page 189

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [pharmacy-pdl-ny-lg-access-3t-jan-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-ny-lg-access-3t-jan-2026.pdf), page 189.

| Therapeutic class | Medication name | Generic medication name | Drug tier | PA\*\* | QL\*\*\* | Step therapy | Specialty |
|---|---|---|---|---|---|---|---|
| Dermatological Agents - Drugs to Treat Skin Conditions | KAMDOY EMU | DERMATOLOGICAL PRODUCTS MISC - EMULSION | Tier 3 |  |  | X |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | KIVIK EMU | DERMATOLOGICAL PRODUCTS MISC - EMULSION | Tier 3 |  |  | X |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | KLARON LOT 10% | SULFACETAMIDE SODIUM LOTION 10% (ACNE) | Tier 3 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | LEVULAN KERA SOL 20% | AMINOLEVULINIC ACID HCL FOR SOLN 20% (STICK APPLICATOR) | Tier 3 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | LITFULO CAP 50MG | RITLECITINIB TOSYLATE CAP 50 MG (BASE EQUIV) | Tier 3 | X | X |  | X |
| Dermatological Agents - Drugs to Treat Skin Conditions | METHOXSALEN CAP 10MG | METHOXSALEN RAPID CAP 10 MG | Tier 1 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | METHYL SALIC LIQ | METHYL SALICYLATE LIQUID | Tier 1 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | MIRVASO GEL 0.33% | BRIMONIDINE TARTRATE GEL 0.33% (BASE EQUIVALENT) | Tier 2 | X |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEMLUVIO INJ 30MG | NEMOLIZUMAB-ILTO FOR SUBCUTANEOUS AUTO-INJECTOR 30 MG | Tier 2 | X | X |  | X |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEO-SYNALAR CRE | NEOMYCIN SULFATE-FLUOCINOLONE ACETONIDE CREAM 0.5-0.025% | Tier 3 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEOSALUS AER | DERMATOLOGICAL PRODUCTS, MISC. - AEROSOL FOAM | Tier 3 |  |  | X |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEOSALUS CRE | DERMATOLOGICAL PRODUCTS MISC - CREAM | Tier 3 |  |  |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEOSALUS LOT | DERMATOLOGICAL PRODUCTS MISC - LOTION | Tier 3 |  |  | X |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NEUAC GEL 1.2-5% | CLINDAMYCIN PHOSPH-BENZOYL PEROXIDE (REFRIG) GEL 1.2 (1)-5% | Tier 1 |  | X |  |  |
| Dermatological Agents - Drugs to Treat Skin Conditions | NUCARARXPAK KIT | CLINDAMYCIN 1% GEL-BENZOYL PEROX 2.5% GEL-MOISTURIZER KIT | Tier 3 |  |  | X |  |

### 30. pharmacy-pdl-illinois-essential-4t-small-group-sept-2026, page 283

Kind: drug list. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [pharmacy-pdl-illinois-essential-4t-small-group-sept-2026.pdf](https://www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-illinois-essential-4t-small-group-sept-2026.pdf), page 283.

| Prescription drug name | Drug tier | Coverage requirements & limits |
|---|---|---|
| ketoconazole external cream 2 % | 1 | QL (30 grams per prescription.) |
| ketoconazole external foam 2 % | 4 |  |
| ketoconazole external shampoo 2 % | 1 |  |
| ketodan external foam 2 % | 4 |  |
| LULICONAZOLE EXTERNAL CREAM 1 % | 4 |  |
| miconazole 3 vaginal suppository 200 mg | 1 |  |
| MICONAZOLE-ZINC OXIDE-PETROLAT EXTERNAL OINTMENT 0.25-15-81.35 % | 4 |  |
| ORAVIG BUCCAL TABLET 50 MG (miconazole) | 4 |  |
| oxiconazole nitrate external cream 1 % | 4 | QL (30 grams per prescription.) |
| SULCONAZOLE NITRATE EXTERNAL CREAM 1 % | 3 |  |
| SULCONAZOLE NITRATE EXTERNAL SOLUTION 1 % | 3 |  |
| terconazole vaginal cream 0.4 %, 0.8 % | 1 |  |
| terconazole vaginal suppository 80 mg | 1 |  |
| VUSION EXTERNAL OINTMENT 0.25-15-81.35 % (miconazole-zinc oxide-petrolat) | 4 |  |
| BASIC LOTIONS AND LINIMENTS - Drugs for the Skin | *(joined with left)* | *(joined with left)* |
| GORDOFILM EXTERNAL SOLUTION 16.7-16.7 % (salicylic acid-lactic acid) | 2 |  |
| methyl salicylate external liquid | 1 |  |
| PRONAL EXTERNAL GEL 40-10 % (urea-lactic acid) | 3 |  |
| SALVAX DUO PLUS EXTERNAL KIT 6 & 35 % (salicylic acid-urea in lactac) | 3 |  |
| turpentine external spirit | 1 |  |
| VITAMIN C BRIGHTENING SERUM EXTERNAL LIQUID | 3 |  |
| XIRUN EXTERNAL GEL 40-10 % | 3 |  |
| ZACARE EXTERNAL KIT 4 & 0.2 %, 8 & 0.2 % (benzoyl peroxide-hyaluronate) | 3 |  |
| BASIC OINTMENTS AND PROTECTANTS - Drugs for the Skin | *(joined with left)* | *(joined with left)* |
| ARTISS EXTERNAL KIT 10 ML, 2 ML, 4 ML (fibrin sealant component) | 3 |  |

### 31. CO-CHP-Provider-Directory-EN, page 20

Kind: provider directory. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, left out by the later filters. PDF: [CO-CHP-Provider-Directory-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/providerdirectory/CO-CHP-Provider-Directory-EN.pdf), page 20.

| Provider(s) | Phone Number | WebSite |
|---|---|---|
| DME - Ostomy Supplies | *(joined with left)* | *(joined with left)* |
| Liberator Medical Supply | 888-244-0789 | https://www.liberatormedical.com/ |
| DME - Oxygen | *(joined with left)* | *(joined with left)* |
| Inogen | 877-466-4364 | https://www.inogen.com |
| DME - Pnuematic Compression Devices | *(joined with left)* | *(joined with left)* |
| Tactile Systems Technology | 866-435-3948 | http://www.tactilemedical.com |
| DME - Respiratory high frequency chest compression oscillation system (vest) | *(joined with left)* | *(joined with left)* |
| Advanced Respiratory | 800-826-4224 | https://respiratorycare.hill-rom.com/ |
| Electromed | 800-462-1045 | http://www.smartvest.com |
| RespirTech | 800-793-1261 | http://www.respirtech.com |
| DME - Speech Generating Devices | *(joined with left)* | *(joined with left)* |
| AbleNet Inc | 651-414-6539 | https://www.quicktalkerfreestyle.com |
| Prentke Romich | 800-268-5224 | http://www.prentrom.com |
| Tobii Dynavox LLC | 866-396-2869 | http://www.tobiidynavox.com/ |
| DME - Standard DME (beds, walkers, wheelchairs) cpap, en eral, home PT/INR, negative pressure wound t care, oxygen, respiratory | *(joined with left)* | *(joined with left)* |
| Lincare - may be known locally by a different name; refer to website | See website | http://www.lincare.com |
| DME - Standard DME (beds, walkers, wheelchairs) cpap, en eral, negative pressure wound care, oxygen, t respiratory | *(joined with left)* | *(joined with left)* |
| Apria Healthcare | 800-277-4288 | https://www.apria.com |
| DME - Standard DME (beds, walkers, wheelchairs) cpap, en eral, oxygen, respiratory t | *(joined with left)* | *(joined with left)* |
| Rotech Healthcare - may be known locally by a different name; refer to website | See website | http://www.rotech.com |
| DME - Wearable Cardiac Defibrillator Vest | *(joined with left)* | *(joined with left)* |
| Kestra Medical Technology Services | 833-692-7787 | https://kestramedical.com |
| DME - Wound care supplies for residents of nursing homes | *(joined with left)* | *(joined with left)* |
| Gordian Medical Inc | 888-477-0090 | https://directory.nascentiahealth.org/home/provider_category/durable-medical-equipment/ |

### 32. TN-CHOICESProviderDirectory-East, page 21

Kind: provider directory. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [TN-CHOICESProviderDirectory-East.pdf](https://www.uhc.com/communityplan/assets/plandocuments/providerdirectory/TN-CHOICESProviderDirectory-East.pdf), page 21.

| Provider(s) | Phone Number | WebSite |
|---|---|---|
| Exact Sciences Laboratories | 1-844-870-8870 | www.cologuardtest.com |
| Laboratory - Laboratory - Genetic testing (immunoSeq) | *(joined with left)* | *(joined with left)* |
| Adaptive Biotechnologies | (855) 466-8667 | https://www.adaptivebiotech.com |
| Laboratory - Laboratory - Genetic testing (MammaPrint) | *(joined with left)* | *(joined with left)* |
| Agendia | 1-888-321-2732 | www.agendia.com |
| Laboratory - Laboratory - Genetic testing (Thyroseq) | *(joined with left)* | *(joined with left)* |
| CBLPath | 1-877-225-7284 | www.cblpath.com |
| Laboratory - Specialty genetic testing | *(joined with left)* | *(joined with left)* |
| Invitae Corporation\* | 1-800-436-3037 | www.invitae.com |
| Laboratory - Therapeutic medication monitoring, drug testing | *(joined with left)* | *(joined with left)* |
| Aegis Sciences | 1-800-533-7052 | www.aegislabs.com |
| Millennium Health\* | 1-877-451-3534 | www.milleniumlaboratories.com |
| Specialty Pharmacy | *(joined with left)* | *(joined with left)* |
| AllianceRx Walgreens Prime | 1-888-282-5166 | www.walgreenshealth.com |
| Optum Pharmacy | 1-866-218-7398 | https://specialty.optumrx.com/ |
| Orsini Pharmaceutical Services | 1-800-672-0869 | www.orsini.com |
| Specialty Pharmacy - Ambulatory Infusion Suites | *(joined with left)* | *(joined with left)* |
| IVX Health | 1-800-746-8147 | https://www.ivxhealth.com |
| Specialty Pharmacy - Behavioral Health | *(joined with left)* | *(joined with left)* |
| Genoa Healthcare | 1-800-519-1139 | www.genoahealthcare.com |
| Specialty Pharmacy - Limited Distribution Specialty Drugs | *(joined with left)* | *(joined with left)* |
| Biologics | 1-800-856-1984 | www.biologicsinc.com |
| Caremark | 800-238-7828 | www.cvsspecialty.com |
| Specialty Pharmacy - Specialty Pharmacy | *(joined with left)* | *(joined with left)* |
| Optum Frontier Therapies | 1-855-768-9727 | https://frontiertherapies.optum.com/ |
| Specialty Pharmacy and Home Infusion - Limited Distribution Drugs - Zolgensma, Luxturna | *(joined with left)* | *(joined with left)* |
| Accredo | 1-800-803-2523 | www.accredo.com |
| Specialty Pharmacy and Home Infusion - Specialty Pharmacy and Home Infusion | *(joined with left)* | *(joined with left)* |
| Amber Specialty Pharmacy | 888-370-1724 | www.amberpharmacy.com |

### 33. MI-Doula-Directory, page 8

Kind: provider directory. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [MI-Doula-Directory.pdf](https://www.uhc.com/communityplan/assets/plandocuments/providerdirectory/MI-Doula-Directory.pdf), page 8.

| Olney, Grace | 1-734-945-6639 | www.grayholisticbirth.com | Labor and Birth | Yes | Clinton, Genesee, Ingham, Jackson, Livingston, Oakland, Shiawassee, Washtenaw, Wayne Counties |
|---|---|---|---|---|---|
| Open Arms Doula, LLC | 1-231-758-7244 | www.openarmsdoulacourtneyh.com | Labor and Birth, Postpartum, Communiy-Based | Yes | Charlevoix, Cheboygan, Emmet |
| Osborne-Williams, Ruby | 1-586-248-2857 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Wayne |
| Paramount Perinatal Support | 1-248-653-2666 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Oakland |
| Parr, Jessica | 1-269-220-2067 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Kalamazoo |
| Penny, Lashae | 1-586-238-6923 | N/A | Labor and Birth | Yes | Macomb, Oakland, Wayne |
| Powers, Julia | 1-616-737-1083 | www.nurtureconnect1111.wixsite.com/my-site | Labor and Birth | Yes | Clinton, Eaton, Ingham |
| Rashad, Fatimah | 1-313-632-1607 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Oakland, Wayne |
| Rice, Rachel | 1-734-255-3041 | N/A | Labor and Birth, Postpartum, Community Based | Yes | Jackson, Oakland, Washtenaw, Wayne |
| Robertson, Karina | 1-260-418-7887 | www.koinoniabirthservices.com | Labor and Birth, Community-Based | Yes | Branch, Calhoun, Hillsdale, Jackson, Kalamazoo, St. Joseph |
| Royalty Birthing Services LLC | 1-313-775-0341 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Macomb, Washtenaw, Wayne |
| Sacred Blackstone Doula Service | 1-616-315-7101 | www.jonellmoore.wixsite.com/sacredblackstone doul | Labor and Birth, Postpartum | Yes | Berrien, Kent, Van Buren |
| SAGA Farms | 1-313-338-8133 | N/A | Labor and Birth | Yes | Genesee, Lapeer, Livingston, Macomb, Oakland, Saginaw, St. Clair, Washtenaw, Wayne |
| Sampson, Deirdre | 1-313-930-1129 | N/A | Labor and Birth, Postpartum, Community-Based | Yes | Macomb, Oakland, Wayne |
| Schell, Kristen | 1-724-884-5310 | www.kristenschellbirth.com | Labor and Birth | Yes | Allegan, Berrien, Cass, Kalamazoo, St. Joseph, Van Buren |
| Second Nature Doula | 1-248-419-0406 | www.secondnaturedoula.com | Labor and Birth, Postpartum, Community-Based | Yes | Macomb, Oakland, Wayne |

### 34. WA-BHSO-Handbook-EN, page 12

Kind: handbook. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [WA-BHSO-Handbook-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/handbook/en/WA-BHSO-Handbook-EN.pdf), page 12.

| Organization | Customer service hours | Customer service phone numbers | Website address |
|---|---|---|---|
| UnitedHealthcare Community Plan | Monday–Friday 8:00 a.m.–5:00 p.m. | 1-877-542-8997 TTY 711 | • myuhc.com/CommunityPlan • UHCCP.com/wa/bhso • UnitedHealthcare app |
| Health Care Authority (HCA) Apple Health Customer Service | Monday–Friday 7:00 a.m.–5:00 p.m. | 1-800-562-3022 TRS 711 | hca.wa.gov/apple-health |

### 35. WA-IMC-AHE-Handbook-EN, page 63

Kind: handbook. Checked by dc on 25 December 2026: correct. Used to train the 9B: no, left out by the later filters. PDF: [WA-IMC-AHE-Handbook-EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/handbook/en/WA-IMC-AHE-Handbook-EN.pdf), page 63.

| Service | Additional information |
|---|---|
| Services not allowed by federal or state law and its territories and possessions | U.S. Territories include: • Puerto Rico • Guam • U.S. Virgin Islands • Northern Mariana Islands • American Samoa |
| Services provided outside of the United States |  |
| Weight reduction and control services | Weight-loss drugs, products, gym memberships, or equipment for the purpose of weight reduction. |

### 36. NE_Heritage_Health_Member_Handbook_EN, page 58

Kind: handbook. Checked by dc on 25 December 2026: correct. Used to train the 9B: yes. PDF: [NE_Heritage_Health_Member_Handbook_EN.pdf](https://www.uhc.com/communityplan/assets/plandocuments/handbook/en/NE_Heritage_Health_Member_Handbook_EN.pdf), page 58.

| Benefit | Coverage |
|---|---|
| Children’s Care | *(joined with left)* |
| Baby Shots and Booster Shots | Covered |
| Early Periodic Screening, Diagnosis and Treatment (EPSDT) Services | Covered for all children and young adults up to age 21. Includes periodic screenings, multidisciplinary evaluation and treatment in children with significant developmental disabilities or delays. Childbirth classes are covered for member up to age 21. |
| Immunizations and Vaccines | Covered |
| Lead Screening | Covered Lead screenings can be done at the doctor’s office or local health department. |

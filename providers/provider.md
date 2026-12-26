# Provider directories

25 December 2026. Everything here ran free on the Mac: no language model and no paid service. Only the table finder of PyMuPDF uses a small layout network, which runs on the Mac.

## 1. Short answer

- **The number:** 359,490 of 452,317 unique pages, 79%, are provider directories, and they sit in just 300 documents.
- **Are they hard to read?** No. Three printed designs hold 99.8% of these pages, and plain code reads them. All 358,728 of those pages are now read.
- **How much is right?** 99.98% of the 4,274,197 printed entries pass every automatic check, with missed ones counted as wrong. Of these, 909 have a phone or NPI that is already printed wrong in the PDF (section 4).
- **How many providers are that?** About 520,000 with an NPI. `provider_records/providers.db` has one record for each (section 6).

## 2. Where the pages are

Unique pages in `rsi/data/corpus.db`, by the route each one was given:

| Route | Pages | Share |
|---|---|---|
| Provider directory (300 documents) | 359,490 | 79.5% |
| Native tables | 66,462 | 14.7% |
| Prose | 16,376 | 3.6% |
| Figures | 9,452 | 2.1% |
| Scans | 537 | 0.1% |
| **All (4,429 files)** | **452,317** | |

The 300 documents by layout:

| Layout | Documents | Pages |
|---|---|---|
| 3 columns, most states | 153 | 256,022 |
| 5 columns, California | 79 | 75,424 |
| 4 columns, North Carolina | 6 | 27,282 |
| Table with lines | 13 | 529 |
| No provider list in it (front matter, guides) | 46 | 184 |
| New Jersey dentists design | 1 | 25 |
| One-off lists, no reader written | 2 | 24 |

## 3. The Temporal workflow

`provider_directories` has these steps:

1. **Group** the documents by layout, from up to 12 pages of each.
2. **Read** 10 pages of each document with the code for its layout. The result is one row per provider and address.
3. **Check** each page against a second, unrelated PDF reader (pdfium): are all printed NPIs, ZIP codes and phone numbers in the rows? Each row must also have its name and address, a valid NPI check digit, and no leftover text.
4. **Merge** rows for the same provider at the same address. Every source document and page is kept.
5. In the mode `all`, **wait for approval** of the layouts, then read, check and merge all their pages.

Rows that fail a check are kept in the table `rows` with the reason, and stay out of the merged list. If a layout is bad, its code gets fixed first. A model would only be considered for what is still left.

Start the server and the worker, each in its own terminal:

```bash
./temporal-server/start.sh
```

```bash
bin/py providers/worker.py
```

Read the sample again:

```bash
bin/py providers/worker.py start --wait
```

Read everything. This does the sample first and prints the workflow id:

```bash
bin/py providers/worker.py start --mode all --run full --wait
```

```bash
bin/py providers/worker.py approve <workflow id> "3 columns" "4 columns" "5 columns"
```

Progress is at http://localhost:8243. Results go to `providers/out/<run>/`: `report.json` has the counts, and `providers.db` has the tables `rows`, `pages`, `providers` and `sources`. A full run writes to `providers/out/full-all/`.

All pages were read twice on 25 December: from 8:16 to 9:30 PM into `providers/out/full-all`, and from 10:11 to 11:20 PM, with the fixes listed in section 4, into `providers/out/v3-all`. **Use `v3-all`** (and `extra-v3` for the pages outside the 300 documents). `full-all` stays as it is, because the answers on the test pages belong to it.

After a fix in the code, this reads only the doubtful pages of a run again:

```bash
bin/py providers/worker.py start --mode repair --run full-all --wait
```

I left the server and one worker running.

## 4. How much is right

### Every page, by the automatic checks

| Layout | Documents | Pages | Providers printed | Read and pass | Missed | Read but fail a check |
|---|---|---|---|---|---|---|
| 3 columns | 153 | 256,022 | 1,741,106 | 1,740,475 (99.96%) | 227 | 404 |
| 5 columns | 79 | 75,424 | 2,440,266 | 2,440,093 (99.99%) | 25 | 148 |
| 4 columns | 6 | 27,282 | 92,825 | 92,769 (99.94%) | 7 | 49 |
| **All** | **238** | **358,728** | **4,274,197** | **4,273,337 (99.98%)** | **259** | **601** |

In the first full read it was 381 missed and 1,844 failing. **909 of the entries that pass have a value that is printed wrong in the PDF**: 537 phones such as "(888) -42-2-79" and 372 NPIs such as 9999999999. They are read as printed and marked in the column `printed_wrong`.

A provider that was printed but not read counts as wrong, and so does every provider on a page where nothing was read.

**Merging** turned the good rows into 1,409,433 records of one provider at one address. 686,101 of them appear in more than one document.

The extra pages outside the 300 documents (2,042 of them were read):

| Layout | Rows | Rows that pass | Missed |
|---|---|---|---|
| New Jersey dentists, 28 documents | 14,065 | 14,064 | 0 |
| Texas pharmacies, 1 document | 3,917 | 3,917 | 0 |
| Tables with lines, 22 documents | 3,146 | 2,916 | 552 phone numbers |
| Other lists, 2 documents | 210 | 210 | 0 |

### A stricter score on fixed pages

`providers/score.py` asks a second, unrelated PDF reader to confirm name, group, provider ID, NPI, address, city, state, ZIP and phone: whole, in order, and with nothing left over between them.

| Pages | First full read | Now |
|---|---|---|
| Practice: 2,150 pages | 28,183 of 28,197 (99.95%) | 28,188 of 28,194 (99.98%) |
| Test: 300 pages | 4,665 of 4,666 | 4,666 of 4,666 |

Both columns cover the same pages. The percentages are weighted by how many providers each layout prints. **On the test pages the two reads are practically equal:** the difference is one New Jersey dentist entry. What the second read improved, mostly county and specialty, is not part of this score.

- **Same pages only.** The scorer stops when a page of the set has no result, and `score.py compare` refuses two results with different pages.
- **Kept apart.** Documents that share many providers, such as one region under three plans, are always in the same set. The test pages were drawn once and are not looked at while fixing.
- **The score was tested too.** I damaged correct entries in 18 ways, such as one wrong digit, a word cut from a name, or the phone number of the next provider. The first version missed several kinds. This one noticed all of them.
- **New Jersey dentists** only have the simpler checks, because their PDFs store the lists in another order.

### What the second read fixed

None of these was noticed by the checks above, except the last two:

| Mistake | Entries changed | Cause |
|---|---|---|
| Wrong county | 82,615 | It was taken from the page head, which names one county, instead of the last black heading before the entry. |
| Specialty broken, cut or missing | 120,537 | Words broken over two lines ("Disea se"), headings cut by the end of a page ("Interna"), and headings on earlier pages that were skipped as duplicates. |
| "Accepting New Patients" lost | 6,595 | A second line, such as "Does Not Accept Male Patients", replaced the first. |
| Codes, web addresses and phones in no field | about 2,000 | Codes without a phone, web addresses without a label, misprinted phones. |
| Entries missed or two names joined | 122 | Pages with a single provider, and names stored with spaces that reach into the column before. |

A new check for the county: in California, North Carolina, New York, Arizona, Texas and Ohio, 31,374 entries had a county that isn't the usual one of their ZIP code. Now it's 3,194, and most of those ZIP codes lie on a county line.

`providers/lost_words.py` compares every printed word of a page with the entries, without any of the reader's own filters. On 800 pages, only page numbers, form numbers and note numbers attached to a name are left over. The lists at the end of the California directories, which only name providers by language or special skill, are not read.

### What is still wrong, by cause

| Cause | Entries |
|---|---|
| Missed | 259 |
| Web address looks odd | 250 |
| Name differs from other entries with the same NPI | 228 |
| Text left over | 82 |
| Other | 41 |

### Limits

- **The test pages.** Claude compared 60 of the 300 test pages with the PDF: no mistake in name, NPI, address, city, state, ZIP or phone in 1,038 entries. That was the first read. The same 60 pages showed the county and specialty mistakes above, so they no longer count as unseen for those fields.
- **Not in the score:** specialty, section, county, languages, hours, web address and codes.
- **Both readers use the text stored in the PDF.** If that differs from what is seen on the page, neither notices.
- **529 pages of tables with lines** in the 300 documents were only read as a sample.
- **There are no unit tests** for this code yet.

## 5. Review site

**Address:** http://127.0.0.1:8531/ (only this Mac can open it)

Start it if it isn't running:

```bash
bin/py provider_review/server.py
```

It shows a PDF page next to the rows the code read from it, so that a person can say whether they are right. You can review the pages most likely to be wrong, or a random sample of each layout, which gives an error rate. It picks up new results from `providers/out/` by itself.

Your answers are saved at once in `provider_review/reviews/reviews.jsonl`. Nothing is overwritten: the last line for a page counts. More is in `provider_review/README.md`, and `start_page/README.md` lists all the local sites.

## 6. One record per provider

`provider_records/build.py` joins the entries into one record per provider. The entries themselves stay as they are.

| | |
|---|---|
| Entries used | 4,294,444 of 4,295,276 |
| **Providers** | **642,386** |
| With an NPI | 519,860 |
| Without one, mostly in Texas and California | 122,526 |
| People, estimated from the name | 555,022 |
| Offices | 1,344,182 |
| Providers with more than one office | 209,092 |

- **Joining:** by NPI. Entries without one are joined by the plan's own provider ID, or when name, address and phone are all the same. Never by name alone: 71,385 people without an NPI may be the same as another record, and are only listed as such.
- **New patients:** 511,834 entries say yes, 380,657 say no, and 3,401,953 don't say. 66,977 have a limit, such as "Does Not Accept Male Patients".
- **Footnotes:** 13.6 million codes and note numbers now have their meaning. For 20,072 (0.15%) the directory prints none, and they are marked.
- **Checked:** 30 records, the largest ones included, against their entries and against the PDF pages with a second PDF reader. All 30 were right.

```bash
bin/py provider_records/build.py
```

```bash
bin/py provider_records/check.py 30
```

`provider_records/README.md` explains the tables and fields.

The scoring script and the lists of test pages (`providers/score.py`, `providers/score/`) are kept out of the repository, so that the test pages stay unseen.

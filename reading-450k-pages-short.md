# Reading half a million PDF pages: when to use an AI model, and when not to

*Status: 28 December 2026. Work in progress. The numbers come from the final directory read, the provider database and the search tests of 25 and 26 December. The count of pages checked by a person is from 28 December.*

## The problem and the result

Health plans publish provider directories, benefit tables and policies as PDFs. I took a public collection from UnitedHealthcare and set out to turn it into data that can be searched and checked: **4,429 files with 544,590 pages, or 452,317 unique pages** after removing repeats.

| Group | Unique pages | How it is read | Where it stands |
|---|---|---|---|
| Provider directories | 359,490 (79%) | Plain code | 99.98% of 4.27 million printed entries pass automatic checks. Loaded into a database of 642,386 providers |
| Drug lists | 35,637 (8%) | Plain code | 1.08 million rows from 221 documents. No wrong name, strength, tier or limit in the 1,003 rows Claude compared, but 171 wrong or incomplete categories, since corrected and not checked again. Not checked by a person |
| Benefits, policies, reports | 31,447 (7%) | Plain code, then Claude Opus for 718 hard pages | A person judged 40 of 40 random hard pages correct |
| Handbooks and other text | 9,061 (2%) | Code and several models | Most pages pass automatic checks |
| Not read | 16,682 (4%) | | Flyers, figures, forms, and the covers and indexes of drug lists |

**How it was built.** The code was written with Claude, an AI model. I set the goals, made the decisions below, reviewed pages against the PDFs, and decided what to stop.

## From directory pages to a provider database

No model was used in any of these steps. Everything ran on one Mac.

| Step | Result | Time |
|---|---|---|
| Read and check 358,728 pages in three layouts | 4,274,197 printed entries, of which 860 were missed or fail a check | 69 minutes, about 87 pages a second |
| Join the entries into one record per provider | 642,386 providers with 1,344,182 offices, from 4,294,444 entries | 13 minutes |
| Build the search index | 1,415,724 entries from 284 directories | under 3 minutes |

- **Also loaded:** 21,107 entries from smaller lists, such as New Jersey dentists and Texas pharmacies.
- **How entries are joined:** by NPI, the national provider number; 519,860 providers have one. Without it, by the plan's own ID, or when name, address and phone are all the same. Never by name alone: 71,385 people may be the same as another record, and are only listed as such.
- **What is kept:** every entry keeps its PDF and page. The 832 entries that failed a check were left out and counted by reason.
- **Checked:** 30 records, the largest included, were compared with their PDF pages through a second PDF reader. All 30 were right.

## The decisions that mattered

**1. No model for 79% of the pages.** Three layouts cover 99.8% of the directory pages, and plain code reads them at no model cost. At the measured price for hard pages, Opus would have cost an estimated $19,000 to $38,000.

**2. A reader, a judge and one correction for hard pages.** Opus reads the page. Code compares its words and numbers with the PDF. Sonnet, a different model, judges the result in a new conversation, and Opus gets one chance to correct it.

- In the 618 pages after the first sample, the judge found serious errors on 39 pages at first and on 3 at the end.
- It cost about $0.11 a page at normal API prices, judging and corrections included.
- The judge was tested too: with stricter instructions, it caught 60 of 60 table mistakes planted on purpose.

**3. Choose the model by measuring.** On the same 12 hard pages, an open 27B model had a serious error on 10, Opus on none. That is a small sample, and the judge comes from the same family as Opus. Better instructions and checks cut the 27B's wrong pages by 24%. The minimum agreed before the run was a third, so that work stopped.

**4. Test training before relying on it.** Training a 9B model on 802 pages cut its wrong test pages by 73% (158 to 42, of 372). But those pages had been damaged by our own program. On 100 real hard pages, only 31 passed the code checks, up from 11. Too few hard pages were left to make it worthwhile.

**5. Leave work undone on purpose.** Opus read the benefit and drug pages, where a wrong value matters most. 2,824 pages stay as marked drafts, including most hard report pages and pages not in English.

## What went wrong, and how it was found

| What happened | How it was found | What changed |
|---|---|---|
| **99.9% of directory rows passed, but the data was wrong.** In the first 26 documents, 154,987 of 181,584 web addresses had a stray space | A page review brought up one bad address, and a count followed | Missed providers count as wrong. A second PDF reader confirms the main fields, and that score had to notice 18 kinds of planted damage |
| **The first full read passed at 99.95% with wrong counties and specialties** | Claude compared 60 pages with the PDFs. Name, NPI, address and phone were right on all 60, another field was wrong on 21 | All pages were read again: 82,615 counties and 120,537 specialties changed. The pass rate only moved to 99.98% |
| **138 enrollment pages were emptied by our own filter** | Claude compared 40 random pages. The checker used the same filter as the reader, so it couldn't see the mistake | Repaired. A new check uses every word in the PDF |
| **The tuned search was worse than plain search.** With almost the same settings, it had found about 95% of the right providers on 273 practice questions. On new ones it found 26%, and plain keyword search 57% | 7,800 new questions, half of them from states kept apart for checking | Each change was tested alone. Only two stayed, and the score rose to about 80% |

The pattern is the same each time: **a check only measures what it looks at.**

## A search agent over the database

The agent finds a provider and names the PDF page that prints it.

- **With Claude Opus,** it got 169 of 179 practice questions right. On the 149 questions asked in both rounds, it went from 128 to 141. The changes were made after reading the misses, so new questions may do worse.
- **Test questions:** 150 are locked and have not been opened.
- **Still weak:** misspelled cities (10%) and everyday words such as "heart doctor" (39%), in the same test where search has 80% overall.
- **Not done yet:** the better search isn't switched on in the agent, and the demo page uses fixed rules in place of a model.

## What the numbers don't show

- **Passing the checks is not the same as being correct.** A person has checked 102 directory pages: 100 correct, 2 wrong. The 60 pages set aside as a test were all correct in name, NPI, address and phone, which still allows up to about 5% wrong pages (95% confidence). The other 42 were not a random sample.
- For the hard pages, 40 correct out of 40 still allows up to about 7% wrong.
- About 40,000 benefit pages were read by code. In a random sample of 40, compared by Claude, 2 were seriously wrong and 1 incomplete. Repairs followed, but no new sample was drawn.
- 909 directory entries pass although the PDF itself misprints a phone or NPI. They are marked.
- The PDF readers use the text stored in the file. If that differs from what is printed, they don't notice.

## What I would do again

Sort pages before choosing tools. Use code where layouts repeat. Pay for a strong model only where code fails. Plant errors to test every check. Test search on far more questions than you tune on. Set the rule for stopping before the experiment. Have a person check random pages, and publish the sample size.

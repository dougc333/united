# Ingesting ~500k PDF pages 

So poorly written. Mixing human written content w/LLM. 

## The problem: How to process 500k pages as a blueprint for 1M-5M 

What is the summary? 
1) 79.2% of content is provider directory; addresses and contact info for physicians and healthcare providers. Assume 80% of the queries are for providers.
2) dont process each page through a LLM, cost is ~10-20k @$.11 per page. Opus would have cost an estimated $19,000 to $38,000
4) Create deterministic python harness code with docling/pymupdf/xxx and spec files to generate parses of all the PDfs. Docling can be run as a temporal job in a colab GPU for monthly charge. Good enough on L4 for demo. 
GPUs are impossible to get. This situation has gotten worse in the last 6m. An A100 was originally available in colab now most of the time you are lucky to get a L4 or T4 after requesting a A100. Setup multiple GPU processes and extract .md or .html from full page pdfs. Use a docling server and scale out. AWS, Azuer, GCP all fail to get more than 2-3 T4 for dev. 
Complex Docs like figures: Submitting a dense/complex multipage pdf to a LLM is guaranteed to fail because of man in the middle context crowding. If error rates are too high convert multipage to single page pdfs, create png of pdf, send to LLM(cheap one works because content simple) and get back HTML. Use reACT loop to loop errors to 0 and extract from HTML. This is demonstrated in document_ingestion_workflow for image only pdfs. 
7) Ingestion produces md files. Chunkify to fixed size chunks w overlap. We did not add the overlap to show the errors on the chunk boundaries as a demo.
8) QC the chunks
9) For insurance policy PDFs use state machines and LEAN. Covered in other repos.
10) For Figures use LLM to produce equivalent HTML and convert to table. Covered in other repos.
   

## Step 1:
The 4k pdfs and 500k pages represent a crawl of public pdf at uhg.com.  Remove duplicates and 
**4,429 files with 544,590 pages, or 452,317 unique pages** 

Organize the data into similar groups. We look at 3 groups.
1) Health plan provider directories, lists of participating physicians
2) benefit tables and policies. Policies are represented by a state machine not chunks 
3) Drug lists

Determnistic code replaces LLM calls. Use pymupdf and docling to let the monthly plan LLM produce python code to recognize the pdf patterns. Start with the provider tables. 
A LLM call cant be reproduced. At some point in time the weights change or the model is obsolete. Outputs from LLMs arent consistent. For debugging turn on thinking tokens and use a colab gpu to get the output.


## Step 2: Data Sets 
Create a dev/test set. The good examples are created using human approval. Good examples for layout are created from blank forms using pymupdf and pyxxx(cant remember teh second name) where if the agree then that is a good example. A bad example can use the good example and introduce imprefections. This automated dataset creation is ok for a starting point. This dataset is so consistent for 79.2% of the corpus we don't have outliers. The weakness of the above data strategy is the more difficult cases wont have the 2 python text extraction engines agree. Have to do those manually. Those are categorized as the risky pages in the UI. I didn't spend time there because 79.5% of the data is a big provider tabler. Focused on errors there which include how to attach footnotes. Footnotes are in the approval step where we put a bounding box around them using pymupdf or docling and we do post processing after the first pass after the schema has values. For example a footnote of 3 in the schema means you have to go to the 3 on that page and replace the 3 with text from the footnote.  Docling is the most accurate extractor/parser. The APIs like unstrucctured are useless because they dont help create deterministic code.

## Step 3:


Harness Configuration: 
Prompt guardrails at input to LLM after reranker. 
A formal verification LEAN model is created to act as a guardrail to prevent hallucinations. If a user asks a question not supported by the documentation, the request is blocked. Sending ambiguous or conflicting evidence to a LLM produces hallucinations. Example in dealroom of FileNotFound

**Written by LLM**

| Group | Unique pages | How it is read | Where it stands |
|---|---|---|---|
| Provider directories | 359,490 (79%) | Plain code | 99.98% of 4.27 million printed entries pass automatic checks. Loaded into a database of 642,386 providers |
| Drug lists | 35,637 (8%) | Plain code | 1.08 million rows from 221 documents. No wrong name, strength, tier or limit in the 1,003 rows Claude compared, but 171 wrong or incomplete categories, since corrected and not checked again. |
| Benefits, policies, reports | 31,447 (7%) | Plain code, then Claude Opus for 718 hard pages | A person judged 40 of 40 random hard pages correct |
| Handbooks and other text | 9,061 (2%) | Code and several models | Most pages pass automatic checks |
| Not read | 16,682 (4%) | | Flyers, figures, forms, and the covers and indexes of drug lists |

There are 3 types of data exracted and chunked into BM25,  1) PDF text, 2) PDF text with tables, 3) PDF text with figures. Blank forms are not processed. 

PDF Text with figures are processed in document_ingestion_workflow where we cover how to parse the layout with a prompt, how to turn the prompt into python code, how to send the layout with schema to the LLM go generate both layout lines and python code. How to send the schema, layout and image to the LLM to get a high quality result, how to use LLM as a judge to score 100% accuracy on non handwritten form content. Handwriting recognition is expensive and around 70% accuracy for this test corpus. Did not spend more time on handwriting data because of the enormous cost. 

The LLM generated stats of the webpage detailing which pages were image only, the length of long pages which caused timeout exceptions. Timeout exceptions in an agent cause hallucinations. The exceptions were through harness code and spec files and is deterministic. NO LLM was involved. 

## From directory pages to a provider database

No model was used in any of these steps. A LLM call is $.11 to $.50. Elected to reduce the LLM calls to zero since this data is of zero value. 

| Step | Result | Time |
|---|---|---|
| Read and check 358,728 pages in three layouts | 4,274,197 printed entries, of which 860 were missed or fail a check | 69 minutes, about 87 pages a second |
| Join the entries into one record per provider | 642,386 providers with 1,344,182 offices, from 4,294,444 entries | 13 minutes |
| Build the search index | 1,415,724 entries from 284 directories | under 3 minutes |

- **Also loaded:** 21,107 entries from smaller lists, such as New Jersey dentists and Texas pharmacies.
- **How entries are joined:** by NPI, the national provider number; 519,860 providers have one. Without it, by the plan's own ID, or when name, address and phone are all the same. Never by name alone: 71,385 people may be the same as another record, and are only listed as such.
- **What is kept:** every entry keeps its PDF and page. The 832 entries that failed a check were left out and counted by reason.
- **Checked:** 30 records, the largest included, were compared with their PDF pages through a second PDF reader. All 30 were right.

**1. No model for 79% of the pages.** Three layouts cover 99.8% of the directory pages, and plain code reads them at no model cost. At the measured price for hard pages, Opus would have cost an estimated $19,000 to $38,000.

**2. A reader, a judge and one correction for hard pages.** Opus reads the page. Code compares its words and numbers with the PDF. Sonnet, a different model, judges the result in a new conversation, and Opus gets one chance to correct it.

- In the 618 pages after the first sample, the judge found serious errors on 39 pages at first and on 3 at the end.
- It cost about $0.11 a page at normal API prices, judging and corrections included.
- The judge was tested too: with stricter instructions, it caught 60 of 60 table mistakes planted on purpose.

**3. Test training with Data Flywheel.** Training a 9B model on 802 pages cut its wrong test pages by 73% (158 to 42, of 372). But those pages had been damaged by our own program. On 100 real hard pages, only 31 passed the code checks, up from 11. Too few hard pages were left to make it worthwhile. 

**5. Left Unprocessed.** Opus read the benefit and drug pages, where a wrong value matters most. 2,824 pages stay as marked drafts, including most hard report pages and pages not in English. Not worth LLM processing cost.  

## What was fixed:

| What happened | How it was found | What changed |
|---|---|---|
| **99.9% of directory rows passed, but the data was wrong.** In the first 26 documents, 154,987 of 181,584 web addresses had a stray space. This was fixed | A page review brought up one bad address, and a count followed | Missed providers count as wrong. A second PDF reader confirms the main fields, and that score had to notice 18 kinds of planted damage |
| **The first full read passed at 99.95% with wrong counties and specialties** | Claude compared 60 pages with the PDFs. Name, NPI, address and phone were right on all 60, another field was wrong on 21 | All pages were read again: 82,615 counties and 120,537 specialties changed. The pass rate only moved to 99.98% |
| **138 enrollment pages were emptied by our own filter** | Claude compared 40 random pages. The checker used the same filter as the reader, so it couldn't see the mistake | Repaired. A new check uses every word in the PDF |
| **The tuned search was worse than plain search.** With almost the same settings, it had found about 95% of the right providers on 273 practice questions. On new ones it found 26%, and plain keyword search 57% | 7,800 new questions, half of them from states kept apart for checking | Each change was tested alone. Only two stayed, and the score rose to about 80% |

## A search agent over the database
- **Comment from human**
The agent finds a provider and names the source PDF. The provider pdf is not chunked. We run post processing steps like duplicate NPI or name too long using SQL queries over database tables.

- **Below written by LLM** 
- **With Claude Opus,** it got 169 of 179 practice questions right. On the 149 questions asked in both rounds, it went from 128 to 141. The changes were made after reading the misses, so new questions may do worse.
- **Test questions:** 150 are locked and have not been opened.
- **Still weak:** misspelled cities (10%) and everyday words such as "heart doctor" (39%), in the same test where search has 80% overall.
- **Comment from human** Better search was quite expensive to verify public provider data >$100. Replacing model with deterministic code is probably the most common pattern in agentic programming. 
- **Not done yet:** the better search isn't switched on in the agent, and the demo page uses fixed rules in place of a model. 

## What the numbers don't show

- **Passing the checks is not the same as being correct. Post Processing Stats: ** If we focus on provider directory quality only then after post processing works. Sampled 102 directory pages have been reviewed: 100 correct, 2 wrong. The 60 pages set aside as a test were all correct in name, NPI, address and phone, which still allows up to about 5% wrong pages (95% confidence). The other 42 were not a random sample. The difficult or risky pages or pages with figures were not proccssed. Those have low value. 
- For the hard pages, 40 correct out of 40 still allows up to about 7% wrong.
- About 40,000 benefit pages were read by code. In a random sample of 40, compared by Claude, 2 were seriously wrong and 1 incomplete. Repairs followed, but no new sample was drawn.
- 909 directory entries pass although the PDF itself misprints a phone or NPI. They are marked.
- The PDF readers use the text stored in the file. If that differs from what is printed, they don't notice.

# Lesson: Can reduce LLM cost to <$300 which is 2x 100 Claude and Google Ultra subscriptions and $100 in api calls. Provides coverage for 79.2% of data. 

Not interested in spending 10k on Opus LLM calls. 






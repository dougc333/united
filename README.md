# united

Reads public UnitedHealthcare PDFs and turns them into data that can be checked.

**The whole story, with results and mistakes:** [Reading half a million PDF pages](reading-450k-pages-short.md)

![The start page scrolling through the project's 13 sites and tools](start_page/start-page.gif)

The full list, with addresses and start commands, is in [start_page/README.md](start_page/README.md).

## Get the PDFs

The 6,747 files from www.uhc.com (19 GB) are public: [united-pdfs, release v1](https://github.com/dougc333/united-pdfs/releases/tag/v1). They are one tar file cut into 10 parts. Download all of them and unpack in this folder, with about 40 GB free:

```bash
gh release download v1 --repo dougc333/united-pdfs --pattern 'pdfs.tar.part-*'
cat pdfs.tar.part-* | tar xf -
```

This creates `pdfs/www.uhc.com`. PDFs from other sites are not included. The documents belong to their publishers.

## Provider search agent

Ask for a provider and watch each step. Then the Evals and Hill climbing tabs. In the chat, fixed rules stand in for a model.

![Two questions in the chat, then the Evals tab and the Hill climbing tab](start_page/provider-search-agent.gif)

## Provider directories

The pages read from the directories, next to the PDF, and a search over all entries.

![The overview, one page next to its entries, then a search](start_page/provider-directories.gif)

In both recordings, phone numbers and street addresses are replaced with dots and the PDF page is blurred. The agent's steps are slowed down.

## Reading speed: provider directories

| Reader | Speed | 358,728 directory pages | Basis |
|---|---|---|---|
| Our own code, one Mac, 5 documents at a time | about 110 pages a second | **about 1 hour** | Measured on this run, 25 December 2026 |
| Docling, the same Mac, no strong GPU | about 1 page a second | **about 4 days** | Estimate. Speed measured on 1,329 other pages |
| Docling, one Colab L4 GPU | about 1.5 to 2.2 pages a second on directory and drug list pages | **about 2 to 3 days** | Estimate. Speed measured in the 70,450-page run |

The Docling run on the L4 took about 7.5 hours for 70,450 table pages (9 December 2026), or 2.6 pages a second on average. Simple pages reached 8.1 a second; dense directory and drug list pages were the slowest.

Docling would still need our rules afterwards to sort its text into providers. It stays useful as a backup for a few difficult tables.

## Provider search: which plan a directory belongs to

This works without a model, and it's simpler than it sounds:

1. The plan name comes from the cover text for the 79 California directories, and from the file name for the 198 state ones.
2. The name is saved once per directory, in a small file called `plans.json`.
3. Every listing already remembers which PDFs it came from. So when the agent gets a doctor back, it also gets all of that listing's plans.

| Directories | Where the name comes from | Result |
|---|---|---|
| 79 California | Text on the cover | 74 have a plan name. The other 5 covers print none, so the search says "plan name not found" |
| 198 state plans | File name | 155 have a program, such as STAR+PLUS. For 43 only the state is known |

- **Checked:** 20 random directories were compared with their cover text. No plan was wrong. One was too general and has been fixed. Some state covers don't print the program, so there the file name is the only source.
- **Several plans:** about 43% of entries (from a sample of 2,000) are printed in directories of more than one plan. The search shows all of them.
- **Not possible yet:** filtering by plan, seeing the plan in long lists, and telling apart the numbered networks on two HMO covers.

Being listed doesn't prove that a provider is in network today. Directories go out of date, so check with the plan or the office.

## Provider search: three question sets

These scores are for a simple agent that follows fixed rules. No model has been tested yet.

| Questions | Right | What they are like |
|---|---|---|
| Easy, made by code | 308 of 320 | Name a provider, or a specialty and a place, much as the directory prints it |
| Harder, made by code | 40 of 134 | Everyday words, two conditions at once, follow-ups, missing details, wrong assumptions |
| Everyday questions | 1 of 15 | What a person might really ask |

**Why the scores differ:** the rules were built for questions like the easy ones, which have one clear answer in the data. People leave out details, misspell places, name a disease instead of a specialty, or assume something that isn't true. A good answer then has to ask back, correct the assumption, or say what the directories don't show. The rules can't do that. They got none of the 32 follow-ups and none of the 24 questions with a missing detail.

The easy score was 307 until a spelling fix, which was made on the two questions it gained. Separate test questions haven't been scored yet, so these numbers may be a little too good.

**What the search still lacks:** distance, opening hours, hospitals and a language filter.

With Claude Opus as the agent, one pass each:

| Questions | First pass | After better index text and a language filter |
|---|---|---|
| Harder and everyday, together | 128 of 149 (86%) | 141 of 149 (95%) |
| Of these, everyday questions | 11 of 15 | 12 of 15 |
| Distances, companies and plans | not asked | 28 of 30 |

This is a before and after of the whole agent, not the gain of one change, and one pass can move by a few questions by chance. The changes were made after reading the misses of the first pass, so new questions may do worse. Mistakes of the grader, found by reading misses and answers graded right, were fixed for both passes.

## Provider search: how a change is judged

`search_evals/loop.py` changes one setting at a time and writes every run into a ledger that is only ever added to. A change is kept only if

- the practice score rises by more than chance (95% interval above zero),
- no type of question gets clearly worse, and
- no guardrail gets worse than its limit in `limits.json`: made-up facts, answers the data can't give, "it's not there" when it is, missing or never shown PDF pages, each question type, tokens and time.

The loop refuses to run if data, questions, grader or limits changed too, or if the code holds text or answers of a question. `gamed_check.py` proves it with agents that cheat: five of them raise the main score and are refused by the guardrails.

**Better index text.** BM25 stays the same, and only a search-only field of the index gets more words (the idea of AutoIndex). Practice score:

| Added words | Score |
|---|---|
| None | 86.2% |
| "Heart" for cardiology and others that UHC PDFs explain themselves | 88.5% |
| The same for more specialties, from general knowledge | 93.3% |
| "Cardiologist" for cardiology, by the endings of the names | 94.7% |

**Held-out set.** 150 more questions about other providers, cities and companies are locked by a hash and not in this repository. They are opened only for a final version, at most three times, and show only totals. The same author made both sets, so this checks whether we tuned too closely to the practice questions. It is no proof for real users.

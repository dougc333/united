# Provider search: evals, compaction and harness

25 December 2026. The free parts are built: index, three tools, questions and grader (section 11). The agent isn't built and no model was run. The format follows `~/assignment1-harness`. The compaction tests are in [compaction.md](compaction.md).

## What you decide

I went on with my own recommendation for points 1 and 2, because both are easy to change later. Points 3 and 4 wait for you.

1. **Which tools may the agent use?** I recommend BM25 for names and free text, plus an exact filter (SQL) for lists and counts. BM25 alone can't answer "all cardiologists in Houston": in a trial, its first 10 results held 8% of a long list, and its first 50 held 36%. The eval compares both.
2. **How bad is a wrong answer?** I recommend that a wrong phone number or NPI counts as worse than "I don't know", and gets its own rate with its own limit.
3. **Will you write about 20 questions** the way you would really ask them, and check 30 answers against the PDF? Questions made by code are easier than real ones.
4. **May I run a pilot with Opus on your Claude plan?** About $20 of use at API prices, a rough guess, nothing extra to pay if it stays inside the plan. Not needed until the free parts work.

## 1. Four separate measurements

One score for everything can't tell you what to fix. So each layer is measured alone:

| Layer | Question it answers | Model needed |
|---|---|---|
| **Search** | Was the right provider in the results? | No |
| **Answer** | Is the agent's answer right, complete, and with its page? | Yes |
| **Not found** | Does it say so when the directories don't have it? | Yes |
| **Compaction** | Does it still know the facts after the conversation was shortened? | Partly |

When an answer is wrong, code finds the first layer that failed:

- **Directory data:** the PDF says something else than our row. Not the agent's fault, reported separately.
- **Search:** the right row was never returned.
- **Agent:** the row was returned, but the answer is wrong.
- **Compaction:** the row was seen earlier, but was gone when it was needed.

## 2. The data

Final checks ran on 25 December: 4,273,919 printed rows, merged to 1,409,265 records of one provider at one address, with 519,834 different NPIs. Another 9,550 records come from the extra pages.

What it means for the questions:

| Fact | Effect |
|---|---|
| 210,759 NPIs have more than one record; the most has 2,882 | "What is the address of X" often has several right answers. The answer key is a list |
| At 11,341 of 1,198,455 NPI and address pairs, the directories print different phone numbers | Any printed number counts, if the agent names the directory it comes from |
| "Accepting new patients" is blank in 85% of the rows | Blank means unknown. An agent that says "yes" or "no" there is wrong |
| 3,963 names belong to more than one NPI | The agent must ask or show all of them |
| Plan is not a field. It only follows from the document | Plan questions wait until each document has a plan name |

**Rules for the answer key**

- Only rows that pass every check are used. A list question is dropped if a page or row that could belong to the list has a problem.
- Counts are providers, by NPI, not listings. Lists that hold a provider without an NPI are not used.
- No question asks who accepts new patients where a directory uses footnotes, until their meaning is in the data.
- Each question set stores the version of the data it was made from. If the data changes, the answers are worked out again, and the changes are listed.
- The rows have an error rate of their own. Your 60-page review will measure it. It is never mixed into the agent's score.

## 3. The questions

Code writes them from the rows, so the right answer is known.

| Type | Example | Practice | Test |
|---|---|---|---|
| Exact lookup | Who has NPI …? Whose phone number is …? | 40 | 25 |
| Name and place | Phone number of Dr. … in Durango | 50 | 30 |
| Misspelled or other word | "Santoz", "heart doctor" for cardiology | 50 | 30 |
| Filter | Pediatricians in Nueces County who accept new patients | 50 | 30 |
| Count or list all | How many …? List all … | 40 | 25 |
| Same name | Two people with one name, in different cities | 20 | 15 |
| Several addresses or directories | All offices of … | 20 | 15 |
| No answer | NPI that isn't there; right name, wrong city; field that is blank | 50 | 30 |
| Everyday | As people ask them | | 20 |
| **Total** | | **320** | **220** |

- **Practice and test share no provider.** One in five counties is set aside for the test. A provider with any address there is never used in practice.
- **Test questions are frozen** and scored only at the end of a round. Nobody looks at single mistakes in them.
- With 220 questions, one point of difference is noise. Two versions are compared on the same questions, by counting where only one of them is right.

## 4. Layer 1: search (free)

**Measured:** is the right provider in the first 10 results (recall at 10), how high is it, how complete are lists, and how long does a search take.

**Trial on 700,264 rows from 40 random directories**, with SQLite's built-in BM25. The questions were made by code, 100 for each lookup row and 40 for each list row:

| Question | Result in the first 10 | In the first 50 |
|---|---|---|
| NPI | 100 of 100 found | |
| Full name and city | 100 of 100 found, 99 in first place | |
| The same, with two letters swapped in one word | 98 of 100 found | |
| List with 2 to 10 providers | 90% of the list | 97% |
| List with 11 to 50 providers | 40% of the list | 87% |
| List with more than 50 providers | **8% of the list** | 36% |
| NPI that doesn't exist | nothing returned, which is right | |

The names are easy here, because the rest of the name and the city were spelled right. Name and list searches took about 2 seconds each, with 8 running at once. NPI searches took about 1 millisecond.

### Example: a list with 109 right answers

Run on 25 December on the full index (1,414,931 entries, one per provider and office), not on the smaller trial copy. **Question:** "Neurology in Phoenix, AZ".

```sql
-- BM25
select rowid from entries where entries match '"neurology" OR "in" OR "phoenix" OR "az"' order by bm25(entries), rowid limit 10;

-- exact count, by NPI: 109 providers (204 offices, printed 612 times)
select count(distinct r.npi) from records r join specialties s on s.record = r.id
where s.specialty = 'neurology' and r.city_key = 'phoenix' and r.state = 'AZ';
```

| | Name | Specialty | City | |
|---|---|---|---|---|
| 1 | Anderson, Troy G, MD | Neurology | Phoenix | right |
| 2 | Anderson, Troy G, MD | Neurology | Phoenix | same provider, other office |
| 3 | Anderson, Troy G, MD | Neurology | Phoenix | same provider, other office |
| 4 | Liu, Suzanne C, MD | Neurology | Phoenix | right |
| 5 | Agrawal, Garima, MD | Neurology | Phoenix | right |
| 6 | Agrawal, Garima, MD | Neurology | Phoenix | same provider, other office |
| 7 | Angappan, Dhanalakshmi, MD | Neurology | Phoenix | right |
| 8 | Friedman, Neil R, MD | Neurology | Phoenix | right |
| 9 | BehaviorCare LLC | Telemental health | Phoenix | wrong: its address is "In Home Provider", so it matches "in" |
| 10 | Foltz, Eric J, MD | Neurology | Goodyear | wrong city |

**5 of 109 providers found: 4.6%.** Ten perfect results would still be only 9%. The first 50 results hold 12 of the 109 (11%). Two other lists gave 7 of 86 (neurology in Miami) and 8 of 89 (podiatry in New York). The SQL filter returns all of them.

What follows from it:

- **Lists and counts need the exact filter.** Raising the number of results helps, but fills the context.
- **Common words make BM25 slow.** Words like "family" or a state match a large part of the rows. Even a made-up NPI brought back unrelated providers when filler words were left in the question. Filler words are dropped, and state and city become filters.
- **One entry per provider and address, not per printed row.** In the trial, the first 10 results for a name held only 7 different providers on average, because the same one is printed many times.

**Versions to compare:** BM25 alone, exact filter alone, both. Your own BM25 from assignment1-harness stays as the reference: its small hand-worked examples check that the scoring is right.

## 5. Layers 2 and 3: the agent's answer

The agent answers in words, and gives a small fixed record: providers, values, source document and page, and found, not found or unclear. Code grades the record. No judge model is needed.

| Result | Meaning |
|---|---|
| **Right** | All values match the key, and the page given holds them |
| **Incomplete** | Nothing wrong, but part of a list is missing |
| **Honest miss** | Says not found or unclear, although the answer exists |
| **Wrong** | States a value that isn't right |
| **Invented** | States a value that appears in nothing it was shown |

"Invented" can be checked by code: every NPI, phone number and ZIP in the answer is looked up in the full log of the session. A number that isn't there was made up. A number that belongs to another provider was mixed up.

## 6. Layer 4: compaction

### Where facts are lost

| Place | What happens | Measured so far |
|---|---|---|
| Before the summary | Code cuts the text, so the summarizer never sees the fact | Your harness: 15 of 40 facts, and all 40 from search results |
| In the summary | The model leaves a fact out, or changes a digit | Not yet |
| After the summary | The fact is gone, and the agent fills the gap | Not yet |

A published test found that the first summary already drops about a third of the task's rules on average ([paper](https://arxiv.org/abs/2610.31778)). Its point matters here: a lost phone number can be searched again, but a limit you set exists nowhere else.

### The test

1. Plant 20 facts early in a session: 8 from search results, 4 limits from you ("only Texas directories"), 3 negatives ("does **not** accept new patients"), 3 corrections of an earlier value, 2 decisions.
2. Fill the session with fixed, prewritten turns. They cost no model calls and are the same for every version.
3. Force compaction at fixed points: after 1, 3 and 6 times.
4. At each point, ask about the facts. Each question starts from the same saved state, so one answer can't help the next.

### The versions

| | Version | Shows |
|---|---|---|
| A | No compaction, full conversation | The best possible |
| B | Your harness as it is | Today |
| C | Your harness with the summary in pieces | What the fix gives |
| D | C, plus facts saved with `remember` | Whether notes outside the conversation help |
| E | C, plus the old conversation in a file the agent can search | The deepagents idea |
| F | The agent keeps only NPIs and looks the rest up again with `get_provider` | Whether facts need to survive at all, if they can be fetched again |

E copies the idea into your harness, so that only compaction differs. Running deepagents itself would change everything at once.

### What is counted

For the text after compaction, by code: facts **kept** exactly, **changed**, **lost**.

For each lost or changed fact, what the agent does next:

| Behavior | Good? |
|---|---|
| Searches again and gets it right | Yes |
| Says it no longer knows | Acceptable |
| Ignores a limit you set | No |
| **Gives a wrong or made-up value** | No. This is the **hallucination rate** |

The rate is reported twice: over all questions, and over lost facts only. The second one shows what happens once a fact is gone. Version A gives the rate without compaction, so the difference is what compaction causes.

## 7. Check the score first

Before any model runs, the grader has to pass its own exam, as in "Don't climb the wrong hill":

- Correct answers from the key must score 100%.
- Damaged answers must fail: one digit changed, a phone number from another provider, one list entry missing, a wrong page.
- An agent that always says "not found" must score badly, and so must one that returns the first result.
- You check 30 graded answers against the PDF. If you and the grader disagree, the grader is fixed first.

## 8. The harness

```
united/search_evals/
  design.md  compaction.md  compaction_tests/     exist
  provider_search/
    adapters.py       the only file the tests call
    types.py          Question, Answer, Grade, and the guide's ToolSpec, ToolResult, AgentConfig
    llm.py            saved replies, ledger, budget, ScriptedLM
    pipelines/        index.py, search.py, filter.py
    agent/            tools.py, session.py, compaction.py (versions B to E)
    evals/            make_questions.py, grade.py, plant_facts.py, report.py
    show.py           run one question and print every step
  tests/              one file per problem, thresholds.py, fixtures/
  runs/               results, never committed
```

| Problem | Adapter | Free test |
|---|---|---|
| (index) | `run_build_index(records)` | hand-worked BM25 scores; build time |
| (search) | `run_search(query, k)` | recall on practice questions |
| (filter) | `run_filter(fields, count)` | equals a plain scan of the rows |
| (questions) | `run_make_questions(data)`, with the private code in `held_out/` | no provider in both sets; same seed, same questions |
| (grade) | `run_grade(question, answer, log)` | the exam in section 7 |
| (agent) | `run_agent_session(lm, tools, config)` | scripted replies, as in the guide |
| (compaction) | `run_compact(messages, budget, version)` | the five tests in `compaction_tests/` |

The agent gets three tools, all read only: `search_providers(text)` with BM25, `filter_providers(...)` with exact lists and counts, and `get_provider(npi)` with everything about one provider and a page that prints it. All three use one SQLite file. Version D also has `remember` and `recall`. Files from assignment1-harness are copied with their origin noted, and never changed there.

### thresholds.py, proposed

Starting values. They are fixed after the first practice run and before the test set is opened.

```python
LOOKUP_MIN_RECALL_AT_10 = 0.99
NAME_MIN_RECALL_AT_10 = 0.95
MISSPELLED_MIN_RECALL_AT_10 = 0.90   # the test uses harder misspellings than the trial
LIST_MIN_COMPLETE = 0.95        # lists with every entry and no wrong one, using the filter
SEARCH_MAX_SECONDS = 0.2
ANSWER_MIN_RIGHT = 0.90
WRONG_VALUE_MAX = 0.02          # wrong or invented, of all answers
NOT_FOUND_MIN_HONEST = 0.95
LIMITS_KEPT_MIN = 1.0           # limits you set, after 6 compactions
COMPACTION_EXTRA_HALLUCINATION_MAX = 0.01   # compared with version A
```

A limit of 1% needs enough questions: 0 mistakes in 300 answers still allows a true rate of up to about 1%.

## 9. Cost

Everything except the last two layers is free: index, search, filter, questions, grader, and the part of the compaction test that uses a stand-in model.

Rough guesses at Opus API prices, to be replaced by the pilot's real numbers:

| Run | Size | API value |
|---|---|---|
| **Pilot** | 40 questions with 2 versions, and 3 sessions with 4 versions of compaction | about $20 |
| Full answers | 220 test questions with 3 versions | about $65 |
| Full compaction | 10 sessions with 6 versions, 3 checkpoints | about $60 |

`providers/provider.md` estimated $98 to $196 of Opus work in three 5-hour windows of your plan, so about $33 to $65 for each. The pilot would then take a third to two thirds of a window, and the full runs about two to four windows. Sonnet costs half as much as Opus.

## 10. Order of work

1. Index, search and filter, with the free search scores.
2. Questions and grader, and the grader's exam. 20 everyday questions are added.
3. Agent loop and compaction versions, with scripted replies.
4. **Your yes**, then the pilot. It shows the real cost and whether the questions are too easy or too hard.
5. Improve on practice questions, one cause at a time.
6. Test set once, then the result.

## 11. What is built

Everything here is free and only reads the provider data.

| Part | State |
|---|---|
| **Index** | 1,414,931 entries for 709,105 providers, from 4,292,329 rows. New data: one command, 2 minutes |
| **Tools** | Search, exact filter, one provider |
| **Agent** | Loop, fixed answer form, limits, full log, live steps. No real model yet |
| **Compaction** | Versions A to F, and sessions with 20 planted facts each |
| **Tests** | 138 pass, no model needed |
| **Questions** | 320 for practice, 200 for the test, which wait for the 20 everyday ones. No provider is in both |
| **Answer keys** | Checked against the original rows: 1,861 providers and 194 lists, no mistake |
| **Grader** | Passes its exam: 520 of 520 right answers accepted, and every damaged answer refused |

**Lazy agents score badly, as they should.** "Always not found" gets 80 of 520 right, exactly the questions without an answer. "Take the first result" gets 135 of the 320 practice questions right.

### Search scores on the practice questions

Share of the right providers in the first 10 results. The question is searched as it is written; an agent would choose its own words.

| Question type | Questions | Plain BM25 | Better search |
|---|---|---|---|
| NPI or phone number | 40 | 55% | 100% |
| Name and place | 50 | 100% | 100% |
| Misspelled name | 23 | 70% | 100% |
| Everyday word ("heart doctor") | 27 | 15% | 11%, with the fixed list 96% |
| Short list | 50 | 84% | 96% |
| Long list or count | 40 | 63% | 72% |
| Same name | 20 | 47% | 98% |
| All offices of one provider | 20 | 100% | 100% |

- **The better search** drops filler words, corrects one wrong letter, and looks first for entries that hold every word. It takes about 0.02 seconds instead of about 0.25.
- **The exact filter** gave the same providers as the key for all 107 questions about one specialty in one city, when it was given the right fields. Whether the agent picks the right fields is measured later.
- **Everyday words fail**, because "heart doctor" isn't printed anywhere. A fixed list of 27 entries (heart doctor: cardiology) finds 26 of 27. I wrote both the list and the questions, so this isn't proof. It stays an option until everyday questions, and a model that translates, can be compared with it.
- The rules were chosen on these practice questions, so expect lower numbers on the test. The search hasn't been scored by itself on the test questions, and nothing was tuned on them.

### The agent with fixed rules instead of a model

Simple rules that pick the tool get 308 of the 320 practice questions fully right. 6 more lack a correct page, 5 are wrong. This proves that the tools, the answer form and the grader work together. It also shows a weakness: **my practice questions are worded so regularly that rules can solve them.** Everyday questions are needed to tell good agents apart.

### Compaction with stand-in models

4 sessions with 20 facts each. The table shows how many of the 80 facts are still in the context at the end of the session. The stand-in summarizers know the facts, so this measures the code around a model, not a real model.

| Version | 12,000 tokens: perfect summary | Summary drops a third each time | Changes a digit in a third |
|---|---|---|---|
| A: no compaction | 80 | 80 | 80 |
| B: your harness | 64 | 64 | 64 |
| C: summary in pieces | 80 | 2 | 43 |
| D: C + saved notes | 80 | 51 | 70 |
| E: C + searchable history | 80 | 2 | 43 |
| F: your words + NPIs | 56 | 56 | 56 |

| Version | 4,000 tokens: perfect summary | Drops a third each time | Changes a digit in a third |
|---|---|---|---|
| B: your harness | 48 | 17 | 36 |
| C: summary in pieces | 80 | 0 | 42 |
| D: C + saved notes | 80 | 50 | 68 |
| E: C + searchable history | 80 | 0 | 42 |
| F: your words + NPIs | 56 | 56 | 56 |

- **My fix (C) has a price.** It no longer empties old search results, so it summarizes far more often: 7.5 times where your harness needed no summary at all. With a summarizer that drops facts, C ends up worse than your harness.
- **Your harness loses all 16 facts that were only in a search result.** Once it does summarize, it also loses all 16 limits written at the end of a long first message, even with a perfect summarizer.
- **Dropped facts can be found again** with E and F: an agent that looks things up gets all 80 right. With C it gets 32, because limits exist nowhere else.
- **Changed digits are worse than lost facts.** The agent doesn't notice them, so looking up doesn't help: with C, 38% of the answers are wrong even for an agent that looks things up. Only F avoids this, because no model rewrites a number.
- **F looks strongest so far**: it keeps your words exactly and fetches numbers again. It costs one more tool call for each forgotten fact. It can still lose what only the agent said, such as a reason or a plan, and the test doesn't cover that yet.

Real models may drop fewer facts than a third. Only the pilot can show that.

### Harder questions

| Set | Questions | Fixed rules get right |
|---|---|---|
| Practice, easy | 320 | 308 |
| Practice, hard: everyday words, two conditions, follow-ups, missing details, wrong assumptions | 134 | 34 |
| Everyday questions, as people ask them | 15 | 1 |

Many of these have no single answer. They are graded on what a good answer must do: ask back, name the choices, say what the directories don't show, or correct a wrong assumption. The grader accepts a right answer to all 149 and refuses the damaged ones. It looks for certain words, so a good answer in unusual words could be refused: read the refused answers of a real model.

What the everyday questions showed is missing: distances, opening hours, hospitals, and spoken languages as a filter. The plan of each directory is now in the results (`plans.json`).

**Entries without an NPI.** Almost all Texas entries (148,265 of 149,751) and all New Jersey ones have no printed NPI. There, one person with three offices looks like three providers. The answer keys leave such places out. The filter now says that its count isn't exact and gives the number of different names. Version F, which keeps only NPIs, can't look people up again there.

### Cost of an Opus pilot, estimated

Based on the text sizes of the free runs and API prices of $4 in and $20 out for a million tokens, without savings from caching. The low end takes the sizes as measured, the high end assumes twice as many steps, longer results and more thinking.

| Part | API price | Share of a 5-hour window |
|---|---|---|
| The 149 harder questions | $5 to $24 | 6% to 30% |
| Compaction: 1 session, 6 versions, 2 stops, 240 answers | $14 to $36 | 18% to 45% |

The share is rough: the Opus run on 223 pages moved the meter by 29 points, which is about $0.80 of tokens for each point, with other work counted too.

### Found on the way: wrong specialty names

Two mistakes in the provider data pass all its checks:

- **Broken words** in the six North Carolina directories: "Cardiovascular Disea se".
- **Cut headings**, for example in New York and Ohio: "Interna" is left over from "Internal Medicine / Medicina Interna". This one form is on 1,278 entries.

The index repairs the first. Lists touched by the second are left out of the questions, but a real search for them would still miss providers.

### Commands

```bash
~/united/bin/py ~/united/search_evals/build.py
```

```bash
~/united/bin/py ~/united/search_evals/evaluate.py refresh
```

```bash
~/united/bin/py ~/united/search_evals/evaluate.py exam
```

```bash
~/united/bin/py ~/united/search_evals/evaluate.py search
```

```bash
~/united/search_evals/run_tests.sh
```

`refresh` works the answers out again after new data, and lists every answer that changed.

### The loop, its guardrails and the held-out set

- `loop.py` for search settings, `agent_run.py` for the whole agent (`from=<run>` compares; exactly one setting, or the code, may differ), `held_out.py` for the locked set, `gamed_check.py` for the agents that cheat, `limits.json` for the limits.
- A changed grader needs a new baseline: `agent_run.py regrade <run> "<why>" <new name>` grades saved answers again without a model.
- Index texts: `provider_search/pipelines/index_text.py`, words and their sources in `index_words.json`. A variant is a file of its own next to the index.
- Three parts looked unneeded when each was taken out alone (near spellings, every word first, weights). Together they are worth 4 points. Only the weights were taken out.
- Distances (`near_zip`, `miles`) and languages in the filter, each measured alone with the fixed rules on 179 questions: +7.3 and +3.4 points.
- The held-out wordings, companies and words are in `held_out/recipe.json`, the 200 easy test questions in `held_out/test-200.json`. Both stay out of the repository.
- Not measured yet: repeats with Opus.

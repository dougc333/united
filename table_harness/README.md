# Table harness

One page of a PDF goes round until no serious error is left, or it is flagged for a person. Then the pages are joined.

    check (spec files, then a judge) -> read again -> check -> repair agent -> check -> passed or flagged

Code decides what comes next and when to stop. A model can never pass a page: the agent only submits it, and a judge that sees no notes looks at it anew.

| File | What it does |
|---|---|
| `run.py` | runs a list of pages, saves every reply, goes on where it stopped |
| `config.json` | prompts for reader and judge |
| `evaluate.py` | the judge's exam: does it find planted errors |
| `RESULTS.md` | results of the sample and of the exam |
| `specs/tables/` | what each known kind of table must look like |
| `table_harness/adapters.py` | the functions the tests call |
| `table_harness/pipelines/` | reading and judging, spec check, joining |
| `table_harness/agent/` | tools and loop of the repair agent |
| `tests/` | free tests: scripted replies, no PDF and no model |

    pip install pymupdf
    python tests/test_harness.py
    python tests/test_check_spec.py
    python run.py sample.csv my-run            # only saved replies, sends nothing
    python run.py sample.csv my-run --live     # uses the Claude plan, stops at 80% of a 5-hour window, never an API key

For `--live`, name the models in `models.json` (not in the repository): `{"reader": "...", "judge": "...", "agent": "..."}`. The PDFs, the pages to begin with and `runs/` are not in the repository either; `sample.csv` gives their paths from its root.

The agent has nine tools: `view`, `printed_words`, `show`, `reread`, `spec_rules`, `edit`, `dispute`, `submit`, `give_up`. It has no terminal, file or web access. Code refuses an edit that loses printed words or adds words and numbers that are not printed.

Known limits: a new table whose cells are all as short as its heading, with the same edges as the table before it, is joined to that table (no row is lost). Pages are not cut into bands. Languages other than English were not tried.

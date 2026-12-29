# Stats site

What the project's PDFs are made of, and the order of work up to the chatbot. Open http://127.0.0.1:8545, only on this Mac.

```bash
/Users/dc/united/bin/py /Users/dc/united/stats_site/server.py
```

- **Pareto:** share of provider directories, Pareto curves, repeated pages, and an estimate of the reading time. The buttons start the Temporal workflow `united_stats`. Its worker runs inside this program, so only the Temporal server has to run too (`temporal-server/start.sh`).
- **Tables and figures:** pages with and without tables, the types of tables with pictures, and links to the harness and the spec files.
- **Policies:** the policy documents, and whether each type follows one template.
- **Order of operations:** every step from the scan to hill climbing, with its gate and what comes next. Change `plan.json`; words in braces such as `{routes.provider.pct}` are filled in from the stats.

| File | What it does |
|---|---|
| `compute.py` | the numbers, one function for each part. `bin/py stats_site/compute.py` calculates all without Temporal |
| `page_kinds.py` | labels every page outside the directories: table, figure, picture or text. In random order, goes on where it stopped |
| `policy_docs.py` | finds the policy documents, their insurer, and how much wording each type shares |
| `table_types.py`, `table_pictures.py` | counts the types of tables, and makes their pictures and the GIF in `img/` |
| `flow.py` | the workflow: long jobs, then all parts at the same time, then one save |
| `server.py` | the site, its small API and the worker |
| `data/stats.json` | the last numbers. `data/history.jsonl` has one line for each run |

"Scan new PDFs" runs your `step1_united` first and needs its worker (`temporal/step1_united_worker.py`). The scan writes to `corpus.db`; everything else here only reads.

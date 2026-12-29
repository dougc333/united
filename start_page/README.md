# United sites

Every site of the project on this Mac: address, what it's for, start command. Written from `sites.json` by `python3 /Users/dc/united/start_page/server.py readme`; change `sites.json`, not this file.

## Start page

http://127.0.0.1:8540 shows which of these sites are running.

```bash
python3 /Users/dc/united/start_page/server.py
```

## Overview

### Stats and order of operations

- Address: http://127.0.0.1:8545
- Pareto: http://127.0.0.1:8545/#pareto
- Order of operations: http://127.0.0.1:8545/#plan
- What it's for: How many pages are in provider directories, Pareto curves, and every step from the PDF scan to the chatbot. Its buttons start Temporal workflows.
- Folder: stats_site

```bash
/Users/dc/united/bin/py /Users/dc/united/stats_site/server.py
```

## React sites

### Provider search agent

- Address: http://127.0.0.1:8541
- Evals: http://127.0.0.1:8541/#/evals
- Hill climbing: http://127.0.0.1:8541/#/climbing
- What it's for: Ask the provider directories, watch the agent's steps, and see its evals and hill climbing.
- Folder: agent_ui

```bash
/Users/dc/united/bin/py /Users/dc/united/agent_ui/server.py
```

### Provider directories

- Address: http://127.0.0.1:8531
- What it's for: Review the pages read from the provider directories.
- Folder: provider_review

```bash
/Users/dc/united/bin/py /Users/dc/united/provider_review/server.py
```

### United PDF Workbench

- Address: http://127.0.0.1:8780
- What it's for: Your original app: workflows and duplicate pages.
- Folder: ui and temporal/api.py

```bash
/Users/dc/united/bin/py -m uvicorn api:app --app-dir /Users/dc/united/temporal --host 127.0.0.1 --port 8780
```

## Plain web pages

### Opus review

- Address: http://127.0.0.1:8872/results
- Pages before Opus: http://127.0.0.1:8872/
- What it's for: Check what Opus made of the hard pages, the benefit pages included. This is the newest copy.
- Folder: opus_review

```bash
REVIEW_PORT=8872 /Users/dc/geha/.venv/bin/python /Users/dc/united/opus_review/server.py
```

### Opus review, older copy

- Address: http://127.0.0.1:8799/results
- Pages before Opus: http://127.0.0.1:8799/
- What it's for: Shows only the first 300 pages; use 8872 instead. Both copies save your answers in the same files.
- Folder: opus_review

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/opus_review/server.py
```

### Colab page review

- Address: http://localhost:8521
- What Opus fixed: http://localhost:8521/opus
- Side by side: http://localhost:8521/proof
- Boxes: http://localhost:8521/boxes
- What it's for: The Colab model and Opus on the test pages.
- Folder: colab_ui

```bash
python3 /Users/dc/united/colab_ui/server.py
```

### Data flywheel

- Address: http://127.0.0.1:8798
- What it's for: The last training round, with live error rates.
- Folder: dataflywheel

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/dataflywheel/live.py
```

### Table or figure?

- Address: http://127.0.0.1:8797
- What it's for: Label pages as table or figure.
- Folder: tables_vs_figures

```bash
python3 /Users/dc/united/tables_vs_figures/server.py
```

### Table review (blind)

- Address: http://127.0.0.1:8795
- What it's for: Label tables without first seeing what the program found.
- Folder: rsi/eval/review_ui

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/rsi/eval/review_ui/server.py
```

### Drug lists and other new pages to check

- Address: http://127.0.0.1:8912
- What it's for: 16 pages picked for checking by eye.
- Folder: dataflywheel/check16

```bash
python3 -m http.server 8912 --bind 127.0.0.1 --directory /Users/dc/united/dataflywheel/check16
```

## Tools

### Temporal

- Address: http://127.0.0.1:8243
- What it's for: Progress of the background workflows.
- Folder: temporal-server

```bash
/Users/dc/united/temporal-server/start.sh
```

### PDF profiler

- Address: http://127.0.0.1:8501
- What it's for: Counts of tables, pictures and text in the few PDFs profiled in November.
- Folder: crawl

```bash
/Users/dc/united/.venv/bin/python -m streamlit run /Users/dc/united/crawl/profile_app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true
```

## Stopping a site

Press Ctrl+C in its Terminal window, or run this with the site's port:

```bash
kill $(lsof -ti tcp:PORT -sTCP:LISTEN)
```

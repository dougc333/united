# Temporal for all categories + dashboard

2 queues

united-tables
/Users/dc/united/temporal/table_activities.py
/Users/dc/united/temporal/table_worker.py
/Users/dc/united/temporal/activities.py

united-scan, 
/Users/dc/united/temporal/scan_workflow.py
/Users/dc/united/temporal/scan_worker.py
/Users/dc/united/temporal/scan_activities.py




Uses the shared dev server (127.0.0.1:7243, UI 8243) started from `geha/temporal_crawler`. Use that project's venv:
`PY=/Users/dc/geha/temporal_crawler/src/.venv/bin/python` (temporalio, pymupdf, fastapi).

```bash
$PY temporal/worker.py                                          # task queue united-categories, 8 processes
$PY -m uvicorn api:app --app-dir temporal --port 8780           # API + dashboard at http://127.0.0.1:8780/
(cd temporal/ui && npm install && npm run build)               # React UI -> ui/dist (npm run dev for hot reload)
```

Categories are the `group-NN-*` folders that have `src/harness_text.py` and `files.txt`; a new group appears automatically.
`workflows.py` holds the schema (CategoryWorkflow per group, AllCategoriesWorkflow with child workflows); `GET /api/schema` describes it.

## MCP server (agent access to the batch runs)

`mcp_server.py` is a stdio MCP server over the same workflows (tools: `list_groups`, `start_group`, `start_all`, `check_group`,
`wait_group`, `pause_group`, `resume_group`, `start_qc`, `get_qc_summary`). Each returns a few lines, so batch progress does not
fill the agent's context. It needs the dev server (started from `/Users/dc/geha/temporal_crawler`, port 7243) and `worker.py` running.

```bash
claude mcp add united-batch --scope project -- /Users/dc/geha/temporal_crawler/src/.venv/bin/python /Users/dc/united/temporal/mcp_server.py
```

## Feature scan (PDF fingerprints for the groups)

`temporal/scan_workflow.py` runs `src/make_60_groups/similar_harness_scan.py` as a workflow on its own task queue `united-scan`
(worker: `bin/py temporal/scan_worker.py`, separate from the table worker). The PDFs are split into chunks of at most 40 PDFs / 80 MB
(biggest first), 8 chunks run at a time, results go to `scan-chunks/<all|sample>/` (not committed), PDFs that time out are rescanned
with a 20x timeout, and the merge writes `similar_harness_features.json` (temp file + rename). A killed worker is noticed after the
5-minute heartbeat timeout and its chunks run again; finished chunks are never rescanned unless `force`.

MCP tools (temporal/mcp_server.py): `start_scan(all_pages, limit, force, overwrite, out)`, `check_scan`, `pause_scan`, `resume_scan`.
`all_pages=False` is the 3-page sample (about a minute), `True` every page (about 40 minutes).

## Duplicate detection (same tables / same shingle hash inside each group)

`temporal/dedup_workflow.py` runs `src/dedup/dedup_pdfs.py` on its own task queue `united-dedup` (worker: `bin/py temporal/dedup_worker.py`).
Per PDF it hashes every table (PyMuPDF `find_tables`, pages with 8+ drawings) and the set of 5-word shingles of the text. PDFs of a group
that share a table hash or a shingle hash are duplicates; the connected groups, the signals that matched, and every PDF's fingerprint are
written to `dedup/<group-folder>.json`. Chunk results go to `dedup/chunks/` (not committed) so a crashed run resumes.
Exact matches only; a changed word breaks the shingle hash, and tables match only when a PDF's whole set of tables is identical.

MCP tools: `start_dedup(groups, limit, force, across_groups, out)`, `check_dedup`, `pause_dedup`, `resume_dedup`.
Standalone: `bin/py src/dedup/dedup_pdfs.py --groups 21,30`.

## GPU jobs off this machine (RunPod pods, Colab runtimes)

`temporal/gpu_workflow.py`, `gpu_activities.py`, `gpu_worker.py`, task queue `united-gpu` (worker: `bin/py temporal/gpu_worker.py`).
Both workflows watch a progress JSON the job keeps writing (`{"done","total","errors","finished"}` at a `gs://`, `http(s)://` or local path).

- `RunPodJobWorkflow`: creates a pod through the RunPod REST API (`RUNPOD_API_KEY` in the worker's environment), polls progress, and **always terminates the pod** when the job
  finishes, stalls (`stall_minutes`), never starts (`start_timeout_minutes`), exceeds `max_usd` / `max_hours`, is stopped (signal `stop`) or is cancelled. The pod is named after the workflow id so a create
  whose response was lost is still found and deleted. Start: `bin/py temporal/gpu_worker.py runpod <progress_uri> <image> [max_usd]`.
- `ColabJobWorkflow`: Colab has no API to start or stop a runtime, so this only watches one you start. `state.commands` holds the command to paste in the Colab terminal; the final state reminds you to disconnect.
  Start: `bin/py temporal/gpu_worker.py colab <progress_uri> gs://bucket`.

Tests: `bin/py -W ignore -m unittest tests.test_gpu_workflows` (local dev server via the `temporal` CLI, fake activities, no cloud account).
The RunPod request/response field names have not been run against a live account.

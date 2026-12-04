# Temporal for all categories + dashboard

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

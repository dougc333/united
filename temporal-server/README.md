# United Local Temporal Server

Self-contained Temporal dev server for `/Users/dc/united`:

- **gRPC Frontend:** `127.0.0.1:7243`
- **Temporal Web UI:** `http://127.0.0.1:8243`
- **SQLite State:** `temporal-server/temporal.db` (gitignored)
- **Binary:** `temporal-server/temporal` (copied from `/Users/dc/geha/temporal_crawler/src/bin/temporal`, gitignored)

## Start

```bash
./temporal-server/start.sh
```

## Workers

One command starts all `united` workers on this server:

```bash
./temporal-server/workers.sh start          # or: start scan providers
./temporal-server/workers.sh status
./temporal-server/workers.sh stop
```

| Name | Queue | Script |
|---|---|---|
| scan | `united-step1` | `temporal/step1_united_worker.py` |
| dedup | `united-dedup` | `temporal/dedup_worker.py` |
| html | `united-html` | `temporal/html_worker.py` |
| gpu | `united-gpu` | `temporal/gpu_worker.py` |
| providers | `united-providers` | `providers/worker.py` |
| search | `united-search-evals` | `search_evals/temporal_check.py` |

The stats site (port 8545) runs its own worker for `united-stats`. Output goes to `temporal-server/logs/`.

## GEHA has its own server

GEHA's jobs run on a separate server, `127.0.0.1:7253` with the web page http://127.0.0.1:8253, started with `/Users/dc/geha/temporal_crawler/start_temporal.sh`.

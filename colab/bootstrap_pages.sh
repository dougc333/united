#!/bin/bash
# Fresh Colab VM -> six local docling-serve processes -> resumable page job. Run in the Colab terminal after
# `from google.colab import auth; auth.authenticate_user()` has been run once in a notebook cell.
# Network use: pip + the first model download (one time), then only the GCS bucket.
B=gs://united-tablepages-1796831910
cd /content
pip -q install docling-serve "docling-slim[standard,service-client,models-remote,format-opendocument] @ git+https://github.com/dougc333/docling@main" 2>&1 | tail -2
gcloud storage cp $B/run_pages.py /content/ 2>&1 | tail -1
start() { DOCLING_DEVICE=cuda DOCLING_SERVE_ENG_LOC_NUM_WORKERS=2 $2 nohup docling-serve run --host 127.0.0.1 --port $1 > /content/serve$1.log 2>&1 & }
start 5002 ""                                   # first one may download the models
for i in $(seq 1 300); do curl -s -m 2 localhost:5002/health >/dev/null && break; sleep 2; done
for p in 5003 5004 5005 5006 5007; do start $p "env HF_HUB_OFFLINE=1"; done
for p in 5003 5004 5005 5006 5007; do for i in $(seq 1 150); do curl -s -m 2 localhost:$p/health >/dev/null && break; sleep 2; done; done
for p in 5002 5003 5004 5005 5006 5007; do echo $p $(curl -s -m 3 localhost:$p/health); done
BUCKET=$B DOCLING_URL=http://127.0.0.1:5002,http://127.0.0.1:5003,http://127.0.0.1:5004,http://127.0.0.1:5005,http://127.0.0.1:5006,http://127.0.0.1:5007 THREADS=18 CHUNK=8 nohup python -u /content/run_pages.py > /content/job.log 2>&1 &
sleep 5; echo job started; tail -n 2 /content/job.log

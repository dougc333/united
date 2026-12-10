#!/bin/bash
# Fresh Colab VM -> N local docling-serve processes -> resumable page job. Run in the Colab terminal after
# `from google.colab import auth; auth.authenticate_user()` has been run once in a notebook cell.
#   NSERVERS=30 THREADS=60 HTML_ONLY=1 bash bootstrap_pages.sh      (defaults: 6 servers, 18 threads, markdown pass)
# Network use: the GCS bucket only when the cache/ tarballs from prep_cache.sh exist; otherwise pip + one model download.
B=gs://united-tablepages-1796831910
NSERVERS=${NSERVERS:-6}; THREADS=${THREADS:-18}; CHUNK=${CHUNK:-8}
cd /content
echo "cores=$(nproc) ram=$(free -g | awk '/Mem/{print $2}')GB"; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
REQ=(docling-serve "docling-slim[standard,service-client,models-remote,format-opendocument] @ git+https://github.com/dougc333/docling@main")
if gcloud storage cp $B/cache/wheels.tar /content/wheels.tar >/dev/null 2>&1 && tar -C /content -xf /content/wheels.tar; then
  echo "installing from the bucket wheelhouse"
  pip -q install --no-index --find-links /content/wheels -r /content/wheels/wheel_reqs.txt 2>&1 | tail -2 \
    || true
fi
python -c "import docling_serve" 2>/dev/null || { echo "offline install incomplete: falling back to PyPI"; pip -q install "${REQ[@]}" 2>&1 | tail -2; }
if gcloud storage cp $B/cache/models_cache.tgz /content/models_cache.tgz >/dev/null 2>&1; then
  echo "restoring the model cache from the bucket"; tar -C ~ -xzf /content/models_cache.tgz; OFFLINE="env HF_HUB_OFFLINE=1"
fi
gcloud storage cp $B/run_pages.py /content/ 2>&1 | tail -1
start() { DOCLING_DEVICE=cuda DOCLING_SERVE_ENG_LOC_NUM_WORKERS=2 $2 nohup docling-serve run --host 127.0.0.1 --port $1 > /content/serve$1.log 2>&1 & }
PORTS=$(seq 5002 $((5001 + NSERVERS)))
if [ -n "$OFFLINE" ]; then for p in $PORTS; do start $p "$OFFLINE"; done           # cache restored: every server offline
else start 5002 ""; for i in $(seq 1 300); do curl -s -m 2 localhost:5002/health >/dev/null && break; sleep 2; done   # first one downloads
     for p in $(echo $PORTS | cut -d' ' -f2-); do start $p "env HF_HUB_OFFLINE=1"; done; fi
for p in $PORTS; do for i in $(seq 1 200); do curl -s -m 2 localhost:$p/health >/dev/null && break; sleep 2; done; done
URLS=$(for p in $PORTS; do printf "http://127.0.0.1:$p,"; done | sed 's/,$//')
for p in $PORTS; do echo $p $(curl -s -m 3 localhost:$p/health); done | awk '{print}' | head -40
BUCKET=$B DOCLING_URL=$URLS THREADS=$THREADS CHUNK=$CHUNK HTML_ONLY=${HTML_ONLY:-0} nohup python -u /content/run_pages.py > /content/job.log 2>&1 &
sleep 5; echo job started; tail -n 2 /content/job.log

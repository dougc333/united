#!/bin/bash
# Deploys the provider search agent to GKE, on plain Kubernetes and on Agent Substrate.  ./deploy.sh  shows the steps.
set -euo pipefail
cd "$(dirname "$0")"
HERE=$PWD; ROOT=$(cd .. && pwd); WORK=$HERE/.work
SUBSTRATE=v1.1.0
INSTALLER=2a24b33e8eaa59d2dbe42191c33c75a5cee81ad3      # ai-on-gke/substrate-gke, which installs exactly that release
WORKER_IMAGE=ghcr.io/agent-substrate/substrate/ateworker-gvisor:$SUBSTRATE
CLIENTS=spiffe://cluster.local/ns/united-bench/sa/probe,spiffe://cluster.local/ns/ate-system/sa/atenet-client
mkdir -p "$WORK/bin"
export KUBECONFIG=$WORK/kubeconfig                     # its own file: no other cluster can be hit by mistake
ATE=$WORK/bin/kubectl-ate

die() { echo "$*" >&2; exit 1; }
say() { echo; echo "== $*"; }
need() { command -v "$1" >/dev/null || die "Missing: $1. $2"; }
config() {
  [ -f config.env ] || die "First: cp config.env.example config.env, then fill in PROJECT_ID"
  . ./config.env
  [ -n "${PROJECT_ID:-}" ] || die "PROJECT_ID is empty in deploy/config.env"
  : "${ZONE:=us-central1-a}" "${CLUSTER:=united-agents}" "${MACHINE:=c3-standard-4}" "${WITH_PDFS:=0}"
  REGION=${ZONE%-*}; REPO=$REGION-docker.pkg.dev/$PROJECT_ID/united
}
connected() { config; [ -s "$KUBECONFIG" ] || die "Not connected yet. Run: ./deploy.sh cluster   (or ./deploy.sh connect, if the cluster exists)"; }
image() { [ -s "$WORK/image" ] || die "No image yet. Run: ./deploy.sh image"; cat "$WORK/image"; }
installer() {
  [ -d "$WORK/substrate-gke" ] || git clone -q https://github.com/ai-on-gke/substrate-gke.git "$WORK/substrate-gke"
  git -C "$WORK/substrate-gke" checkout -q "$INSTALLER"
}
template() { image | sed -E 's/.*@sha256:(.{10}).*/agent-\1/'; }

cmd_check() {     # what is missing on this Mac
  config
  need gcloud "https://cloud.google.com/sdk/docs/install"; need kubectl "gcloud components install kubectl"
  need gke-gcloud-auth-plugin "gcloud components install gke-gcloud-auth-plugin"
  need docker "Start Docker Desktop"; need go "brew install go (1.27 or newer)"; need git ""; need python3 ""
  docker buildx version >/dev/null 2>&1 || die "Docker has no buildx"
  docker info >/dev/null 2>&1 || die "Docker isn't running"
  gcloud auth print-access-token >/dev/null 2>&1 || die "Run: gcloud auth login"
  gcloud auth application-default print-access-token >/dev/null 2>&1 || die "Run: gcloud auth application-default login"
  [ "$(gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled)' 2>/dev/null)" = True ] || echo "Warning: couldn't confirm that billing is on for $PROJECT_ID"
  echo "Ready: project $PROJECT_ID, $CLUSTER in $ZONE"
}

cmd_cluster() {   # makes the GKE cluster. COSTS MONEY until ./deploy.sh destroy
  cmd_check; installer
  say "Cluster $CLUSTER (about 10 minutes)"
  # Substrate's own tool, so that both deployments get the same cluster and Substrate's requirements are met
  (cd "$WORK/substrate-gke/tools/setup-gcp"
   export PROJECT_ID GCE_REGION=$REGION
   go run . enable apis
   go run . create cluster --name "$CLUSTER" --location "$ZONE" --machine-type "$MACHINE" --release-channel rapid)
  say "Network monitoring"
  gcloud container clusters update "$CLUSTER" --project "$PROJECT_ID" --location "$ZONE" --enable-dataplane-v2-metrics --quiet
  gcloud container clusters update "$CLUSTER" --project "$PROJECT_ID" --location "$ZONE" --enable-dataplane-v2-flow-observability --quiet
  cmd_connect
}

cmd_connect() {   # connects this folder to a cluster that exists
  config
  gcloud container clusters get-credentials "$CLUSTER" --project "$PROJECT_ID" --location "$ZONE"
  kubectl get nodes
}

collect() {       # links what the build needs from the Mac: the index files that the current search settings use, and if wanted the PDFs
  local f; pdfs=$WORK/pdfs; runs=$WORK/index; index=
  rm -rf "$runs"; mkdir -p "$runs"
  while IFS= read -r f; do
    [ -f "$f" ] || die "Missing: $f. Build the index first: bin/py search_evals/build.py, and for another index text bin/py -m provider_search.pipelines.index_text"
    ln "$f" "$runs/"; index=${index:-$(basename "$f")}
  done < <(cd "$ROOT" && bin/py -B -c '
import sys; sys.path.insert(0, "search_evals")
from provider_search.data import index_path
from provider_search.pipelines import index_text, search
print(index_path())
text = search.current().index_text
if text != "printed": print(index_text.variant_path(text))')
  [ -n "$index" ] || die "The index files couldn't be found out. Try: bin/py deploy/agent/serve.py"
  mkdir -p "$ROOT/search_evals/results"      # not in the repository: without results the Evals page is empty, and the chat works
  rm -rf "$pdfs"; mkdir -p "$pdfs"
  if [ "$WITH_PDFS" = 1 ]; then
    say "Collecting the PDFs of the directories"
    (cd "$ROOT" && python3 -c 'import sqlite3, sys; [print(p) for p, in sqlite3.connect(f"file:search_evals/runs/{sys.argv[1]}?mode=ro", uri=True).execute("select path from documents")]' "$index") |
      while IFS= read -r p; do mkdir -p "$pdfs/$(dirname "$p")"; ln "$ROOT/$p" "$pdfs/$p"; done
  fi
}

cmd_local() {     # FREE: builds the image and tests it in Docker on this Mac, before anything costs money
  need docker "Start Docker Desktop"; docker info >/dev/null 2>&1 || die "Docker isn't running. Start Docker Desktop"
  [ -f config.env ] && . ./config.env; : "${WITH_PDFS:=0}"
  collect
  say "Building for this Mac with $index"
  docker buildx build --load --provenance=false --build-context "index=$runs" --build-context "pdfs=$pdfs" --build-arg "INDEX=$index" -f "$HERE/agent/Dockerfile" -t united-agent:local "$ROOT"
  docker rm -f united-agent-test >/dev/null 2>&1 || true
  # The same limits as in the cluster
  docker run -d --name united-agent-test --cpus 1 --memory 512m --read-only --tmpfs /tmp --cap-drop ALL -e PLATFORM=local -e ALLOWED_HOSTS=agent,localhost:8541,127.0.0.1:8541 \
    -p 127.0.0.1:8541:8080 -v "$HERE/bench/probe.py:/probe.py:ro" united-agent:local >/dev/null
  for _ in $(seq 120); do curl -fs http://localhost:8541/readyz >/dev/null 2>&1 && break; sleep 1; done
  curl -fs http://localhost:8541/readyz >/dev/null || { docker logs united-agent-test; die "The agent didn't start"; }
  say "Asking it three questions"
  echo '{"agent":"local","url":"http://127.0.0.1:8080","questions":["Only look in Texas.","Which cardiology providers are there in Houston, TX?","Which cardiology providers are there in Boise, ID?"]}' |
    docker exec -i united-agent-test python /probe.py | tee "$WORK/local.txt"
  [ "$(grep -c '"ok": true' "$WORK/local.txt")" = 3 ] || die "A question failed. Look at: docker logs united-agent-test"
  echo; echo "Works. Open http://localhost:8541   Stop it with: docker rm -f united-agent-test"
}

cmd_image() {     # builds the agent's image and pushes it to Artifact Registry
  config; need docker "Start Docker Desktop"
  local digest
  collect
  gcloud services enable artifactregistry.googleapis.com --project "$PROJECT_ID"
  gcloud artifacts repositories describe united --project "$PROJECT_ID" --location "$REGION" >/dev/null 2>&1 ||
    gcloud artifacts repositories create united --project "$PROJECT_ID" --location "$REGION" --repository-format docker --description "United provider agent"
  gcloud artifacts repositories add-iam-policy-binding united --project "$PROJECT_ID" --location "$REGION" --role roles/artifactregistry.reader \
    --member "serviceAccount:ate-gke-node@$PROJECT_ID.iam.gserviceaccount.com" --quiet >/dev/null || die "The nodes' account ate-gke-node doesn't exist yet. Run ./deploy.sh cluster first."
  gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
  say "Building with $index"
  docker buildx build --platform linux/amd64 --provenance=false --build-context "index=$runs" --build-context "pdfs=$pdfs" --build-arg "INDEX=$index" \
    -f "$HERE/agent/Dockerfile" -t "$REPO/agent:latest" --push --metadata-file "$WORK/build.json" "$ROOT"
  digest=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["containerimage.digest"])' "$WORK/build.json")
  echo "$REPO/agent@$digest" > "$WORK/image"
  echo "Image: $(image)"
}

cmd_model() {     # connects the agents to the model in Colab. Needs MODEL_URL and MODEL_KEY; run it again after each Colab start
  connected; local img; img=$(image)
  [ -n "${MODEL_URL:-}" ] && [ -n "${MODEL_KEY:-}" ] || die "First paste the two export lines that model/colab_cell.py printed"
  kubectl create namespace united-model --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl create secret generic model -n united-model --from-file=MODEL_URL=<(printf %s "$MODEL_URL") --from-file=MODEL_KEY=<(printf %s "$MODEL_KEY") --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl create configmap relay -n united-model --from-file=model/relay.py --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  sed "s|__IMAGE__|$img|" model/relay.yaml | kubectl apply -f -
  kubectl rollout restart deployment/relay -n united-model
  kubectl rollout status deployment/relay -n united-model --timeout 5m
  say "Asking the model from inside the cluster"
  kubectl exec -n united-model deployment/relay -- python -c 'import json, urllib.request as u; print(json.load(u.urlopen(u.Request("http://127.0.0.1:8000/v1/chat/completions", json.dumps({"model": "agent-model", "messages": [{"role": "user", "content": "Reply with one word: ready"}]}).encode()), timeout=100))["choices"][0]["message"]["content"])'
}

cmd_k8s() {       # [number of agents, 1 if not given]   deploys on plain Kubernetes
  connected; local img; img=$(image)
  sed -e "s|__IMAGE__|$img|" -e "s|__REPLICAS__|${1:-1}|" k8s/agent.yaml | kubectl apply -f -
  kubectl rollout status statefulset/united-agent -n united-k8s --timeout 15m
}

cmd_open_k8s() {  # [number of the agent, 0 if not given]   opens it on http://localhost:8541
  connected; echo "Open http://localhost:8541   (Ctrl+C stops it)"
  kubectl port-forward -n united-k8s "pod/united-agent-${1:-0}" 8541:8080
}

cmd_install_substrate() {  # starts Google's installer for Substrate on the same cluster. It asks a few questions
  connected; installer
  cat <<TXT

Google's installer starts now. Answer:
  Images            Pre-built images, $SUBSTRATE (the default)
  Project, cluster  $PROJECT_ID, the existing cluster $CLUSTER in $ZONE
  Ingress clients   keep what is filled in
  Filestore, autoscaling: skip.   Sandbox runtime: gVisor
At the end it prints a command for deleting everything. Keep it.

TXT
  read -r -p "Press Return to start " _
  (cd "$WORK/substrate-gke" && unset KUBECONFIG && ATE_INGRESS_ALLOWED_SPIFFE_IDS=$CLIENTS make run)
  cmd_ate
  kubectl get pods -n ate-system
}

cmd_ate() {       # builds the kubectl-ate tool in the version of the cluster
  [ -x "$ATE" ] && return
  [ -d "$WORK/substrate" ] || git clone -q --depth 1 --branch "$SUBSTRATE" https://github.com/agent-substrate/substrate.git "$WORK/substrate"
  (cd "$WORK/substrate" && GOBIN=$WORK/bin go install ./cmd/kubectl-ate)
}

cmd_substrate() { # [number of workers, 5 if not given]   deploys on Substrate
  connected; cmd_ate; local img name state; img=$(image); name=$(template)
  kubectl get crd workerpools.ate.dev >/dev/null 2>&1 || die "Substrate isn't installed. Run: ./deploy.sh install-substrate"
  sed -e "s|__WORKERS__|${1:-5}|" -e "s|__WORKER_IMAGE__|$WORKER_IMAGE|" substrate/workerpool.yaml | kubectl apply -f -
  for _ in $(seq 600); do
    [ "$(kubectl get pods -n united-substrate -o json | python3 -c 'import json, sys; print(sum(any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", [])) for p in json.load(sys.stdin)["items"]))')" -ge "${1:-5}" ] && break; sleep 1
  done
  "$ATE" get atespace united >/dev/null 2>&1 || "$ATE" create atespace united
  "$ATE" get actor-template "$name" -a united >/dev/null 2>&1 ||
    sed -e "s|__IMAGE__|$img|" -e "s|__TEMPLATE__|$name|" substrate/actor-template.yaml | "$ATE" create actor-template -f -
  echo "Waiting for the first snapshot of $name"
  for _ in $(seq 900); do
    state=$("$ATE" get actor-template "$name" -a united -o json | python3 -c '
import json, sys
found = json.load(sys.stdin)
def look(x, *names):
    if isinstance(x, list): return next((v for i in x if (v := look(i, *names))), None)
    if not isinstance(x, dict): return None
    return next((x[n] for n in names if x.get(n)), None) or next((v for i in x.values() if (v := look(i, *names))), None)
print("error " + str(look(found, "errorMessage", "error_message")) if look(found, "errorMessage", "error_message") else "ready" if look(found, "goldenTag", "golden_tag") else "wait")')
    case $state in ready) echo "Ready: $name"; return;; error*) die "The snapshot failed: ${state#error }";; esac
    sleep 1
  done
  die "No snapshot after 15 minutes. Look at: $ATE get actors -A"
}

cmd_open_substrate() {  # <name>   opens that agent on http://localhost:8541 and creates it if it's new
  connected; cmd_ate; local name=${1:-me}
  "$ATE" get actor "$name" -a united >/dev/null 2>&1 || "$ATE" create actor "$name" -a united --template "$(template)"
  "$ATE" get egress-policy "$name" -a united >/dev/null 2>&1 || "$ATE" create egress-policy "$name" -a united -f substrate/egress-policy.yaml
  echo "Open http://localhost:8541   (Ctrl+C stops it). Then let it sleep: ./deploy.sh ate suspend actor $name -a united"
  "$ATE" proxy actor "$name" 8541:80 -a united
}

cmd_run_ate() { connected; cmd_ate; "$ATE" "$@"; }

cmd_probe() {     # k8s | substrate   starts the test client (compare does this by itself)
  connected; local volume='emptyDir: {}'
  [ "$1" = substrate ] && volume='projected: {sources: [{podCertificate: {signerName: podidentity.podcert.ate.dev/identity, keyType: ECDSAP256, credentialBundlePath: credential-bundle.pem}}, {clusterTrustBundle: {signerName: servicedns.podcert.ate.dev/identity, labelSelector: {matchLabels: {podcert.ate.dev/canarying: live}}, path: router-ca.pem}}]}'
  kubectl create namespace united-bench --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl create configmap probe -n united-bench --from-file=bench/probe.py --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl delete pod "probe-$1" -n united-bench --ignore-not-found >/dev/null
  sed -e "s|__NAME__|probe-$1|" -e "s|__IMAGE__|$(image)|" -e "s|__CLIENT_VOLUME__|$volume|" bench/probe.yaml | kubectl apply -f - >/dev/null
  kubectl wait --for=condition=Ready "pod/probe-$1" -n united-bench --timeout 10m
}

cmd_compare() {   # k8s | substrate | show   [--agents 20] [--active 4] [--workers 5]   measures one of them, or shows both
  [ "${1:-}" = show ] || { connected; }
  export ATE; python3 -B bench/bench.py "$@"
}

cmd_monitor() {   # metrics, alerts, a dashboard and network logs
  connected; local m a id name
  kubectl apply -f monitoring/cluster.yaml
  for m in request-ms:united_request_ms denied:united_denied_connections; do
    if gcloud logging metrics describe "${m#*:}" --project "$PROJECT_ID" >/dev/null 2>&1; then a=update; else a=create; fi
    gcloud logging metrics "$a" "${m#*:}" --config-from-file "monitoring/metric-${m%%:*}.yaml" --project "$PROJECT_ID" --quiet
  done
  name="United agent: Kubernetes and Substrate"
  id=$(gcloud monitoring dashboards list --project "$PROJECT_ID" --filter "displayName=\"$name\"" --format 'value(name)' | head -1)
  [ -n "$id" ] || gcloud monitoring dashboards create --config-from-file monitoring/dashboard.json --project "$PROJECT_ID"
  for a in errors slow restarts; do
    name=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["displayName"])' "monitoring/alert-$a.json")
    id=$(gcloud monitoring policies list --project "$PROJECT_ID" --filter "displayName=\"$name\"" --format 'value(name)' | head -1)
    # An alert can only be made once its metric has data, so the first run may skip some
    [ -n "$id" ] || gcloud monitoring policies create --policy-from-file "monitoring/alert-$a.json" --project "$PROJECT_ID" || echo "Skipped: $name. Run monitor again after the first questions."
  done
  echo; echo "Dashboard: https://console.cloud.google.com/monitoring/dashboards?project=$PROJECT_ID"
}

cmd_network() {   # shows live connections of the agents. More words go to hubble, for example: --verdict DROPPED
  connected
  kubectl exec -n gke-managed-dpv2-observability deployment/hubble-relay -c hubble-cli -- hubble observe --follow \
    --namespace united-k8s --namespace united-substrate --namespace united-bench "$@"
}

cmd_logs() {      # errors of both deployments in the last hour
  connected
  gcloud logging read "resource.labels.cluster_name=\"$CLUSTER\" AND resource.labels.namespace_name=(\"united-k8s\" OR \"united-substrate\") AND severity>=ERROR" \
    --project "$PROJECT_ID" --freshness 1h --limit 50 --format 'table(timestamp, resource.labels.namespace_name, jsonPayload.route, jsonPayload.status, jsonPayload.message)'
}

cmd_remove() {    # k8s | substrate   removes one deployment and keeps the cluster
  connected
  case ${1:-} in
    k8s) kubectl delete namespace united-k8s --ignore-not-found;;
    substrate) cmd_ate
      "$ATE" get actors -a united -o json | python3 -c '
import json, sys
def names(x):
    if isinstance(x, list): return [n for i in x for n in names(i)]
    if not isinstance(x, dict): return []
    return [x["metadata"]["name"]] if isinstance(x.get("metadata"), dict) and x["metadata"].get("name") else [n for i in x.values() for n in names(i)]
print("\n".join(names(json.load(sys.stdin))))' | while IFS= read -r a; do [ -z "$a" ] || "$ATE" delete actor "$a" -a united </dev/null; done
      "$ATE" delete actor-template "$(template)" -a united || true
      kubectl delete namespace united-substrate --ignore-not-found;;
    *) die "Which one? k8s or substrate";;
  esac
}

cmd_destroy() {   # deletes the cluster, which ends the costs
  connected
  if kubectl get namespace ate-system >/dev/null 2>&1; then
    cat <<TXT
Substrate is installed, so use the command its installer printed at the end. It has this form:
  cd $WORK/substrate-gke
  ./tools/cleanup-gcp --project $PROJECT_ID --cluster $CLUSTER --location $ZONE --bucket <the bucket you named> --cluster-scoped
It deletes the cluster and the snapshots. Afterwards look for a disk that was left behind:
  gcloud compute disks list --project $PROJECT_ID --filter="description~data-postgres-0"
TXT
  else
    gcloud container clusters delete "$CLUSTER" --project "$PROJECT_ID" --location "$ZONE"
  fi
  echo "The image stays, for a small monthly storage cost. Delete it with: gcloud artifacts repositories delete united --project $PROJECT_ID --location $REGION"
}

step=${1:-}; [ $# -gt 0 ] && shift
case $step in
  check|local|cluster|connect|image|model|k8s|substrate|probe|compare|monitor|network|logs|remove|destroy) "cmd_$step" "$@";;
  open-k8s) cmd_open_k8s "$@";; open-substrate) cmd_open_substrate "$@";; install-substrate) cmd_install_substrate;; ate) cmd_run_ate "$@";;
  *) echo "./deploy.sh <step>"; grep -E '^cmd_[a-z0-9_]+\(\) \{ +#' "$0" | grep -v '^cmd_ate' | sed -E 's/^cmd_([a-z0-9_]+)\(\) \{ +# /\1|/' | while IFS='|' read -r n t; do printf '  %-18s %s\n' "$(echo "$n" | tr _ -)" "$t"; done;;
esac

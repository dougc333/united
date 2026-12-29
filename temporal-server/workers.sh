#!/usr/bin/env bash
# All workers of the united project, on united's own Temporal server (./temporal-server/start.sh, 127.0.0.1:7243).
#   ./temporal-server/workers.sh start  [name ...]    start the workers that aren't running (all, or only the named ones)
#   ./temporal-server/workers.sh stop   [name ...]    stop the workers that this script started
#   ./temporal-server/workers.sh status
# Output goes to temporal-server/logs/<name>.log. The stats site (port 8545) runs its own worker, so it isn't listed here.
set -uo pipefail
set -m   # each worker gets a process group of its own, so stop also ends its child processes

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$DIR")"
LOGS="$DIR/logs"
# name, queue, script
WORKERS="scan united-step1 temporal/step1_united_worker.py
dedup united-dedup temporal/dedup_worker.py
html united-html temporal/html_worker.py
gpu united-gpu temporal/gpu_worker.py
providers united-providers providers/worker.py
search united-search-evals search_evals/temporal_check.py"

cmd="${1:-status}"; [ $# -gt 0 ] && shift
wanted() { [ -z "$NAMES" ] || case " $NAMES " in *" $1 "*) true ;; *) false ;; esac; }
NAMES="$*"
for n in $NAMES; do echo "$WORKERS" | grep -q "^$n " || { echo "No worker is called $n." >&2; exit 2; }; done

mine() {  # the process id, if this script started the worker and it still runs
  local pid; pid="$(cat "$LOGS/$1.pid" 2>/dev/null)" || return 1
  [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -q "$2" && echo "$pid"
}
running() { mine "$1" "$2" || pgrep -f "$2\$" | head -1 | grep .; }  # also a worker started elsewhere, such as from the stats site
server_up() { (exec 3<>/dev/tcp/127.0.0.1/7243) 2>/dev/null; }

case "$cmd" in
  start)
    server_up || { echo "The Temporal server isn't running. Start it first: $DIR/start.sh" >&2; exit 1; }
    mkdir -p "$LOGS"; [ -f "$LOGS/.gitignore" ] || echo '*' > "$LOGS/.gitignore"
    while read -r name queue script; do
      wanted "$name" || continue
      if pid="$(running "$name" "$script")"; then echo "$name: already running ($pid)"; continue; fi
      nohup "$ROOT/bin/py" "$ROOT/$script" >> "$LOGS/$name.log" 2>&1 < /dev/null &
      echo $! > "$LOGS/$name.pid"
    done <<< "$WORKERS"
    sleep 5 ;;
  stop)
    while read -r name queue script; do
      wanted "$name" || continue
      if pid="$(mine "$name" "$script")"; then kill -TERM -- "-$pid" && echo "$name: stopped"
      elif pid="$(running "$name" "$script")"; then echo "$name: left running ($pid), because it was started somewhere else"; fi
    done <<< "$WORKERS"
    exit 0 ;;
  status) ;;
  *) sed -n '2,6p' "$0"; exit 2 ;;
esac

bad=0
server_up && echo "server: running, http://127.0.0.1:8243" || echo "server: not running"
while read -r name queue script; do
  wanted "$name" || continue
  if pid="$(running "$name" "$script")"; then echo "$name: running ($pid), queue $queue"
  else echo "$name: not running"; if [ "$cmd" = start ]; then bad=1; tail -3 "$LOGS/$name.log"; fi; fi
done <<< "$WORKERS"
exit $bad

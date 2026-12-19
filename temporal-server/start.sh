#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/temporal" server start-dev \
  --ip 127.0.0.1 \
  --port 7243 \
  --ui-port 8243 \
  --db-filename "$DIR/temporal.db" \
  "$@"

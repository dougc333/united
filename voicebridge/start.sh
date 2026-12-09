#!/usr/bin/env zsh

set -e
ROOT="${0:A:h}"
cd "$ROOT"

# Load the server-side Vocal Bridge key without copying it into this project.
source "$HOME/.zshrc"

# Enable unset-variable checking after interactive shell configuration loads.
set -u

PYTHON="${PYTHON:-/Users/dc/united/.venv-united/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  print -u2 "Python environment not found: $PYTHON"
  exit 1
fi

export CHATBOT_MOCK="${CHATBOT_MOCK:-0}"
API_PORT="${VOICEBRIDGE_API_PORT:-8781}"

"$PYTHON" -m uvicorn api:app \
  --host 127.0.0.1 \
  --port "$API_PORT" &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

"$PYTHON" -m streamlit run app.py \
  --server.address 127.0.0.1 \
  --server.port 8509

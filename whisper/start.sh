#!/usr/bin/env zsh

set -e

ROOT="${0:A:h}"
cd "$ROOT"

# Load NOUS_API_KEY without copying it into this repository.
source "$HOME/.zshrc"

# Enable unset-variable checking only after interactive shell configuration
# has initialized optional Oh My Zsh variables.
set -u

PYTHON="${PYTHON:-/Users/dc/united/.venv-united/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  print -u2 "Python environment not found: $PYTHON"
  exit 1
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  print "Created .env with zero-cost mock mode enabled."
fi

exec "$PYTHON" -m streamlit run app.py \
  --server.address 127.0.0.1 \
  --server.port 8508

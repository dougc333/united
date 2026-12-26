#!/bin/zsh
# All tests. Free: no model is called. Uses the Python of assignment1-harness because it has pytest; nothing is written there.
cd "$(dirname "$0")"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. $HOME/assignment1-harness/.venv/bin/python -m pytest -p no:cacheprovider -q tests "$@"

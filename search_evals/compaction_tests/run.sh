#!/bin/zsh
# Free. Writes nothing into assignment1-harness.
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
PY=$HOME/assignment1-harness/.venv/bin/python
$PY make_copies.py
$PY -m pytest -p no:cacheprovider --rootdir=. -q -s --tb=no test_fact_loss.py

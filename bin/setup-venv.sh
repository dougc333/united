#!/bin/sh
# Build united/.venv-united from requirements-united.txt (Python 3.12). Downloads packages: Docling pulls in PyTorch (several GB).
# MinerU is not in this venv: it has its own environment (Python 3.12):  uv tool install mineru   -> mineru-kit
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
uv venv --python 3.12 "$ROOT/.venv-united"
uv pip install --python "$ROOT/.venv-united/bin/python" -r "$ROOT/requirements-united.txt"
echo "done: $ROOT/.venv-united"

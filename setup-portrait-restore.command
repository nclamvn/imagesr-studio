#!/bin/sh
set -eu
cd "$(dirname "$0")"
./setup-swinir-edges.command
if ! .venv/bin/python -B -c 'import einops' >/dev/null 2>&1; then
    uv --no-cache pip install --python .venv/bin/python 'einops==0.8.1'
fi
exec .venv/bin/python -B scripts/download_portrait_restore.py

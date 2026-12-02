#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    uv venv --python 3.12
fi
if ! .venv/bin/python -B -c 'import numpy, PIL, torch' >/dev/null 2>&1; then
    UV_CACHE_DIR="$PWD/.uv-cache" uv pip install -r requirements.txt 'torch==2.15.0'
fi
exec .venv/bin/python -B scripts/download_swinir_edges.py

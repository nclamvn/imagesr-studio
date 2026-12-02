#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    uv venv --python 3.12
fi
UV_CACHE_DIR="$PWD/.uv-cache" uv pip install -r requirements.txt \
    'torch==2.15.0' 'diffusers==0.43.0' 'transformers==5.24.1' 'accelerate==1.16.0' \
    'kandinsky-image-sr @ git+https://github.com/kandinskylab/kandinsky-image-sr.git@968896e3842cfba27ec459ece48091fb9d698d5c'
exec .venv/bin/python -B scripts/download_model.py

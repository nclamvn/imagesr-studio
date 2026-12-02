#!/bin/sh
set -eu
cd "$(dirname "$0")"
offline=false
for argument do
    if [ "$argument" = "--offline" ]; then offline=true; fi
done
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -B -c 'import numpy, PIL' >/dev/null 2>&1; then
    if "$offline"; then
        echo 'Hãy chạy ./setup.command một lần để cài runtime cơ bản.' >&2
        exit 1
    fi
    ./setup.command
fi
if "$offline"; then
    export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
    exec /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound)' \
        .venv/bin/python -B serve.py "$@"
fi
exec .venv/bin/python -B serve.py "$@"

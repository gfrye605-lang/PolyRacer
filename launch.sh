#!/bin/sh
set -eu
# Resolve the application without changing how --custom and --capture paths work.
root=$(dirname "$0")
if [ ! -x "$root/.venv/bin/python" ]; then
    echo "Run ./setup.sh first." >&2
    exit 1
fi
exec "$root/.venv/bin/python" "$root/main.py" "$@"

#!/bin/sh
set -eu
cd "$(dirname "$0")"

if [ ! -e .venv ]; then
    # Prefer the active system interpreter, then look for a supported alternative.
    for candidate in "${PYTHON:-python3}" python3.13 python3.12 python3.11; do
        if command -v "$candidate" >/dev/null 2>&1 &&
           "$candidate" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))'; then
            "$candidate" -m venv .venv
            break
        fi
    done
fi

if [ ! -x .venv/bin/python ]; then
    echo "Install Python 3.11-3.13 with venv support, then run ./setup.sh again." >&2
    exit 1
fi
# A previous install can leave a partial venv if python3-venv was missing.
if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
    .venv/bin/python -m ensurepip
fi
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m pip check
echo "Ready. Run ./launch.sh to play or ./train.sh for headless training."

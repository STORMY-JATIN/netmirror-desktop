#!/usr/bin/env bash
# NetMirror Desktop (Linux) — run the app from source
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
    echo "No .venv found — run ./setup.sh first."
    exit 1
fi
# shellcheck disable=SC1091
source .venv/bin/activate

# pywebview needs the GTK-based backend on Linux; ensure it's active
exec python app/nmweb.py "$@"
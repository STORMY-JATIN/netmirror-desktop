#!/usr/bin/env bash
# NetMirror Desktop (Linux) — build a single-file binary with PyInstaller
#
# Notes:
# - Python + WebKitGTK come from the system/venv (setup.sh); the app
#   rides the system engine, exactly like WebView2 does on Windows.
# - mpv is NOT bundled on Linux — it is a system package. The app
#   resolves it via $PATH (/usr/bin/mpv).
# - The uBO host rules are embedded in app/ubo_hosts_data.py, so the
#   binary stays self-contained for blocking.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
    echo "No .venv found — run ./setup.sh first."
    exit 1
fi
# shellcheck disable=SC1091
source .venv/bin/activate

cd app
python -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name netmirror \
  --hidden-import webview \
  --hidden-import ubo_hosts_data \
  --collect-all nodriver \
  --collect-all curl_cffi \
  nmweb.py

echo
echo "Binary: app/dist/netmirror"
echo "Run:    ./dist/netmirror"
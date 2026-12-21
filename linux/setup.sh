#!/usr/bin/env bash
# NetMirror Desktop — Linux lane setup
# Installs system deps + Python packages, then optionally builds the binary.
set -euo pipefail

echo "== NetMirror Desktop (Linux) setup =="

# 1) system packages: mpv, Python dev, GTK/WebKitGTK for pywebview
sudo apt-get update
sudo apt-get install -y \
    python3 python3-pip python3-venv \
    python3-gi gir1.2-webkit2-4.1 \
    libgirepository1.0-dev \
    mpv \
    chromium chromium-driver || true

# 2) python venv (isolated)
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate

# 3) python deps
pip install --upgrade pip
pip install pywebview curl_cffi nodriver Pillow pyinstaller

echo
echo "== installed =="
echo "Run the app:        ./run.sh"
echo "Build a binary:     ./build.sh"
echo "Verify the lane:    python verify_lane.py"
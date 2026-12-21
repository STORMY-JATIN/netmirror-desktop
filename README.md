<div align="center">

# NetMirror Desktop

**A lightweight Windows desktop client for NetMirror — one executable, zero install.**

[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4?style=flat-square&logo=windows)](https://github.com/STORMY-JATIN/netmirror-desktop/releases)
[![Player](https://img.shields.io/badge/player-mpv%20embedded-691E6A?style=flat-square)](https://mpv.io/)
[![Engine](https://img.shields.io/badge/engine-WebView2-0078D4?style=flat-square)](https://developer.microsoft.com/en-us/microsoft-edge/webview2/)
[![Python](https://img.shields.io/badge/python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Latest Release](https://img.shields.io/github/v/release/STORMY-JATIN/netmirror-desktop?style=flat-square&color=E50914)](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest)

[Download Latest Release](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest) · [CLI Mode](#cli-mode) · [Build from Source](#build-from-source) · [Project Layout](#project-layout)

</div>

---

## Overview

NetMirror Desktop renders the real website inside a native window using the system **Edge WebView2** runtime (no bundled Chromium) and hands off video playback to an **embedded `mpv`** player through a local relay.

- **One-file launch** — download `NetMirror.exe`, double-click, sign in once, and play.
- **Native `mpv` playback** — hooks JWPlayer on the page, captures the live stream URL, and routes it to `mpv` via a local relay with Chrome TLS impersonation (`curl_cffi`).
- **Silent edge ad blocking** — 4,500+ host rules derived from uBlock Origin's filter lists are embedded directly in the binary. Blocked hosts return an empty `200`, ad frames/popups/redirect farms are dropped before attaching, and media/player hosts are allowlisted ahead of every rule.
- **Private by design** — no cookies, tokens, or session files are bundled or committed. Login persists locally in `webview-profile/` beside the executable.

---

## Quick Start

1. Download **`NetMirror.exe`** from the [Releases](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest) page.
2. Double-click `NetMirror.exe` (Windows 10/11 with Edge WebView2 — built into Windows 11).
3. Sign in once inside the app window.
4. Browse and press **Play** — `mpv` opens automatically to play the stream.

> No Python installation, no separate `mpv` setup, and no manual cookie files required.

---

## Architecture

```
WebView2 Window (nmweb.py)
  ├─ Silent Ad/Tracker Filter (4,500+ embedded uBO hosts + pattern rules)
  ├─ JWPlayer Hook ──► pywebview js_api bridge
  └─ Local Stream Relay (streamrelay.py @ 127.0.0.1:9876)
         │  re-fires requests with curl_cffi (chrome131 fingerprint)
         ▼
    Embedded mpv Player
```

- Media and player CDNs (`net11.cc`, `net89.cc`, `imgcdn.kim`, `freecdn4.top`, JWPlayer CDNs) are allowlisted ahead of every block rule so playback is never interrupted.
- The CDN rate-limits rapid stream-token mints; the client paces requests and caches verified variants locally in `stream_cache.json`.

---

## CLI Mode

The executable also supports terminal subcommands:

```powershell
NetMirror.exe search <query>
NetMirror.exe info <post_id>
NetMirror.exe episodes <post_id>
NetMirror.exe play <post_id> [quality]
```

---

## Build from Source

### Requirements

- Windows 10/11 with Edge WebView2 runtime
- Python 3.13 with:
  ```powershell
  pip install pywebview curl_cffi nodriver Pillow pyinstaller
  ```
- `mpv.exe` and `d3dcompiler_43.dll` placed under `mpv/`

### Build Command

```powershell
cd app
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name NetMirror `
  --icon netmirror.ico `
  --add-data "..\mpv\mpv.exe;mpv" `
  --add-data "..\mpv\d3dcompiler_43.dll;mpv" `
  --hidden-import webview `
  --hidden-import ubo_hosts_data `
  --collect-all nodriver --collect-all curl_cffi `
  nmweb.py
```

---

## Project Layout

```text
.
├── app/
│   ├── nmweb.py           # Hybrid WebView2 window, JS hooks, ad-blocker, bridge (entry)
│   ├── nmplayer.py        # CLI interface and mpv player launcher
│   ├── netmirror_api.py   # Detached backend API client (curl_cffi)
│   ├── streamrelay.py     # Local HTTP relay between mpv and CDN
│   ├── nmui.py            # Optional lightweight Tkinter OTT skin
│   ├── ubo_hosts_data.py  # Embedded uBO-derived host blocklist (generated)
│   └── netmirror.ico      # Application icon
├── build_ubo_module.py    # Regenerates app/ubo_hosts_data.py from a hosts JSON file
├── .gitignore             # Excludes cookies, profile data, caches, logs, and builds
└── README.md
```

---

## Privacy & Git Hygiene

All runtime and session artifacts are excluded via [`.gitignore`](.gitignore):

- `webview-profile/` — local WebView2 login session
- `cookies.txt` and `\# Netscape HTTP Cookie File.txt` — cookie jars
- `nm_cache.db`, `stream_cache.json`, `nmposters/` — local caches
- `netmirror.log`, `netmirror-light.log`, `config.json`, `*.har`, `NetMirror.exe`

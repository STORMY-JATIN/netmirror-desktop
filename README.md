<div align="center">

<img src="assets/banner.jpg" alt="NetMirror Desktop" width="100%" />

# NetMirror Desktop

**A lightweight Windows desktop client for NetMirror — one executable, zero install.**

[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest)
[![Player](https://img.shields.io/badge/player-mpv%20embedded-691E6A?style=for-the-badge)](https://mpv.io/)
[![Engine](https://img.shields.io/badge/engine-WebView2-0078D4?style=for-the-badge)](https://developer.microsoft.com/en-us/microsoft-edge/webview2/)
[![Python](https://img.shields.io/badge/python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Release](https://img.shields.io/github/v/release/STORMY-JATIN/netmirror-desktop?style=for-the-badge&color=E50914)](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest)

<br />

[**⬇ Download `NetMirror.exe` (v1.0.0)**](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest) · [Architecture](#how-it-works) · [CLI Mode](#cli-mode) · [Build from Source](#build-from-source)

</div>

---

## Why NetMirror Desktop?

| Feature | Details |
| :--- | :--- |
| **Zero Install** | Single standalone `NetMirror.exe` — no Python, no separate `mpv`, no manual cookie setup. |
| **Native WebView2** | Renders the real site using the built-in Windows Edge WebView2 runtime (no bundled Chromium). |
| **Embedded `mpv` Player** | Intercepts JWPlayer playback and streams directly in `mpv` for smooth, low-RAM decoding. |
| **Silent Edge Ad Blocking** | 4,500+ uBlock Origin-derived host rules + regex filters embedded in the binary. Ads receive an empty `200`; popups and redirect farms are dropped cleanly. |
| **Allowlisted Media Hosts** | `net11.cc`, `net89.cc`, `imgcdn.kim`, `freecdn4.top`, and JWPlayer CDNs bypass every block rule so playback stays intact. |
| **Private by Design** | No cookies, tokens, or session files are bundled or committed. Login persists locally in `webview-profile/`. |

---

## Quick Start

1. Download **`NetMirror.exe`** from the [**Latest Release**](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest).
2. Double-click `NetMirror.exe` *(Windows 10/11 — WebView2 is built into Windows 11)*.
3. Sign in once inside the window.
4. Browse and press **Play** — `mpv` opens automatically and plays the stream.

---

## How It Works

<div align="center">
  <img src="assets/architecture.jpg" alt="NetMirror Desktop Architecture" width="100%" />
</div>

1. **WebView2 Window (`app/nmweb.py`)** renders the site with silent edge ad-blocking and injects a lightweight hook for JWPlayer.
2. **Local Stream Relay (`app/streamrelay.py`)** binds to `127.0.0.1:9876` and re-fires CDN requests through `curl_cffi` with a Chrome TLS fingerprint (`chrome131`).
3. **Embedded `mpv` Player (`app/nmplayer.py`)** receives the rewritten HLS playlist from the local relay and handles video decoding natively.

> The CDN rate-limits rapid stream-token mints; the client paces requests and caches verified variants locally in `stream_cache.json`.

---

## CLI Mode

`NetMirror.exe` also ships with terminal subcommands:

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
- Python 3.13:
  ```powershell
  pip install pywebview curl_cffi nodriver Pillow pyinstaller
  ```
- `mpv.exe` and `d3dcompiler_43.dll` placed under `mpv/`

### Build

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
├── assets/
│   ├── banner.jpg         # Repository hero banner
│   └── architecture.jpg   # Visual data-flow diagram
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

---

<div align="center">
  <sub>Built by <a href="https://github.com/STORMY-JATIN">STORMY-JATIN</a></sub>
</div>

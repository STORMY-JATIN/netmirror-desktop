<div align="center">

<img src="assets/banner.jpg" alt="NetMirror Desktop — Windows & Linux" width="100%" />

# NetMirror Desktop

**A lightweight cross-platform desktop client for NetMirror — Windows & Linux.**

[![Windows](https://img.shields.io/badge/Windows%2010%2F11-.exe-0078D4?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest)
[![Linux](https://img.shields.io/badge/Linux-.deb%20%7C%20Source-FCC624?style=for-the-badge&logo=linux&logoColor=black)](#linux-installation)
[![Player](https://img.shields.io/badge/player-mpv-691E6A?style=for-the-badge)](https://mpv.io/)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Release](https://img.shields.io/github/v/release/STORMY-JATIN/netmirror-desktop?style=for-the-badge&color=E50914)](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest)

<br />

[**⬇ Windows `.exe`**](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest) · [**⬇ Linux `.deb`**](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest) · [Linux Install](#linux-installation) · [How It Works](#how-it-works) · [Build from Source](#build-from-source)

</div>

---

## Why NetMirror Desktop?

| Feature | Windows | Linux |
| :--- | :--- | :--- |
| **Window Engine** | Native Edge WebView2 | Native WebKitGTK (GTK backend) |
| **Media Player** | `mpv` embedded inside the `.exe` | System `mpv` package |
| **Install** | One standalone `NetMirror.exe` | Native `.deb` package or source script |
| **Ad Blocking** | 4,500+ uBO-derived host rules (silent empty `200`) | Same embedded host rules |
| **Allowlisted Media Hosts** | `net11.cc`, `net89.cc`, `imgcdn.kim`, `freecdn4.top`, JWPlayer CDNs | Identical |
| **Privacy** | No bundled cookies/tokens; session stays in `webview-profile/` | Identical |

---

## Windows Installation

1. Download **`NetMirror.exe`** from the [**Latest Release**](https://github.com/STORMY-JATIN/netmirror-desktop/releases/latest).
2. Double-click `NetMirror.exe` *(Windows 10/11 — WebView2 is built into Windows 11)*.
3. Sign in once inside the window.
4. Browse and press **Play** — `mpv` opens automatically and plays the stream.

> No Python installation, no separate `mpv` setup, and no manual cookie files required.

---

## Linux Installation

Two paths — both simple. Everything lives in [`linux/`](linux/).

### Path 1 — Native `.deb` Package *(Recommended for Debian / Ubuntu)*

```bash
# 1. Clone the repo (or download the .deb directly from Releases)
git clone https://github.com/STORMY-JATIN/netmirror-desktop.git
cd netmirror-desktop/linux/dist

# 2. Install — apt pulls mpv, WebKitGTK, and Python deps automatically
sudo apt install ./netmirror-desktop_1.0.0_amd64.deb
```

What happens during installation:
1. `apt` installs system dependencies (`python3`, `python3-venv`, `python3-gi`, `gir1.2-webkit2-4.1`, `mpv`, `libgirepository1.0-dev`).
2. The `postinst` hook creates `/opt/netmirror/.venv` and installs `pywebview`, `curl_cffi`, `nodriver`, and `Pillow`.
3. The app installs to `/opt/netmirror/` with its launcher at `/opt/netmirror/run.sh`.
4. **NetMirror** appears in your Applications menu with the red icon.

- **Run:** Launch **NetMirror** from your Applications menu or run `/opt/netmirror/run.sh`. Sign in once in the window, then press **Play** — `mpv` handles the stream.
- **Uninstall:**
  ```bash
  sudo apt remove netmirror-desktop
  ```

### Path 2 — Run from Source *(Any Distro — Fedora, Arch, etc.)*

```bash
cd linux
chmod +x setup.sh run.sh build.sh
./setup.sh    # installs mpv, python3, WebKitGTK (apt) + venv + pip deps
./run.sh      # launches the app from source
```

Want a single standalone Linux binary instead of running from source?

```bash
./build.sh    # produces app/dist/netmirror (ELF one-file binary)
```

> **Note:** The `.deb` is native to Debian/Ubuntu-based distros. On Fedora (`dnf`) or Arch (`pacman`), install `mpv`, `python3`, and WebKitGTK via your package manager and use the source path. See [`linux/README.md`](linux/README.md) for details.

---

## How It Works

<div align="center">
  <img src="assets/architecture.jpg" alt="NetMirror Desktop Architecture" width="100%" />
</div>

1. **WebView Window (`nmweb.py`)** renders the site with silent edge ad-blocking (4,500+ embedded uBlock Origin-derived host rules + pattern filters) and hooks JWPlayer.
2. **Local Stream Relay (`streamrelay.py`)** binds to `127.0.0.1:9876` and re-fires CDN requests through `curl_cffi` with a Chrome TLS fingerprint (`chrome131`).
3. **`mpv` Player (`nmplayer.py`)** receives the rewritten HLS playlist from the local relay and handles video decoding natively.

> The CDN rate-limits rapid stream-token mints; the client paces requests and caches verified variants locally in `stream_cache.json`.

---

## CLI Mode

```powershell
# Windows
NetMirror.exe search <query>
NetMirror.exe info <post_id>
NetMirror.exe episodes <post_id>
NetMirror.exe play <post_id> [quality]
```

```bash
# Linux (from source)
./run.sh search <query>
./run.sh play <post_id> [quality]
```

---

## Build from Source

### Windows

Requires Python 3.13 (`pip install pywebview curl_cffi nodriver Pillow pyinstaller`) and `mpv.exe` + `d3dcompiler_43.dll` under `mpv/`:

```powershell
cd windows/app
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

### Linux

```bash
cd linux
python3 build_deb.py   # builds dist/netmirror-desktop_1.0.0_amd64.deb
./build.sh             # builds single-file ELF at app/dist/netmirror
```

---

## Project Layout

```text
.
├── assets/
│   ├── banner.jpg                       # Cross-platform hero banner
│   └── architecture.jpg                 # Visual data-flow diagram
├── windows/                             # Windows lane (WebView2 + bundled mpv)
│   ├── NetMirror.exe                    # Release binary (hosted on GitHub Releases)
│   ├── build_ubo_module.py              # Regenerates app/ubo_hosts_data.py
│   └── app/                             # Portable app source + netmirror.ico
├── linux/                               # Linux lane (WebKitGTK + system mpv)
│   ├── dist/
│   │   └── netmirror-desktop_1.0.0_amd64.deb
│   ├── setup.sh                         # Installs system deps, venv, and pip packages
│   ├── run.sh                           # Launches app from source
│   ├── build.sh                         # Builds single-file ELF binary
│   ├── build_deb.py                     # Builds the .deb package
│   ├── verify_lane.py                   # Validates Linux source portability
│   ├── verify_deb.py                    # Validates .deb archive structure
│   ├── verify_deb_hooks.py              # Validates executable modes on hooks
│   ├── README.md                        # Linux-specific notes
│   └── app/                             # Portable app source + netmirror.ico
├── .gitignore                           # Excludes cookies, profiles, caches, logs, .exe
└── README.md
```

---

## Privacy & Git Hygiene

All runtime and session artifacts are excluded via [`.gitignore`](.gitignore):

- `webview-profile/` — local login session
- `cookies.txt` and `\# Netscape HTTP Cookie File.txt` — cookie jars
- `nm_cache.db`, `stream_cache.json`, `nmposters/` — local caches
- `netmirror.log`, `netmirror-light.log`, `config.json`, `*.har`, `NetMirror.exe`

---

<div align="center">
  <sub>Built by <a href="https://github.com/STORMY-JATIN">STORMY-JATIN</a></sub>
</div>

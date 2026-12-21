# NetMirror Desktop — Linux

Same app, native Linux support. One repository, two self-contained lanes:
[`../windows/`](../windows/) and [`linux/`](.). Each lane carries its own copy
of the shared source — nothing imports across lanes.

## Differences from Windows

| | Windows | Linux |
|---|---|---|
| Window engine | WebView2 (system Edge runtime) | WebKitGTK (system, via pywebview GTK backend) |
| Player | `mpv` bundled inside the exe | `mpv` installed as a system package |
| Install | One `NetMirror.exe` | Native `.deb` package or venv + source |
| Ad blocking | Embedded uBO host rules | Same embedded rules |
| API / relay | `curl_cffi` (`chrome131`) | Identical — pure Python |

## Path 1 — Native `.deb` package (Debian / Ubuntu)

```bash
git clone https://github.com/STORMY-JATIN/netmirror-desktop.git
cd netmirror-desktop/linux/dist

sudo apt install ./netmirror-desktop_1.0.0_amd64.deb
```

What happens during install:
1. `apt` installs declared system dependencies (`python3`, `python3-venv`, `python3-gi`, `gir1.2-webkit2-4.1`, `mpv`, `libgirepository1.0-dev`).
2. `postinst` creates `/opt/netmirror/.venv` and installs `pywebview`, `curl_cffi`, `nodriver`, and `Pillow`.
3. The app installs to `/opt/netmirror/` with its launcher at `/opt/netmirror/run.sh`.
4. **NetMirror** appears in your Applications menu with the red icon.

- **Run:** Launch **NetMirror** from your Applications menu, or run `/opt/netmirror/run.sh`.
- **First run:** Sign in once inside the window, then press **Play** — `mpv` opens the stream. Login persists locally in `webview-profile/`.
- **Uninstall:** `sudo apt remove netmirror-desktop`

## Path 2 — Run from source (any distro)

```bash
cd linux
chmod +x setup.sh run.sh build.sh
./setup.sh    # apt deps (mpv, python3, WebKitGTK) + venv + pip deps
./run.sh      # launches app/nmweb.py with the GTK backend
```

Want a single standalone ELF binary instead?

```bash
./build.sh    # PyInstaller onefile -> app/dist/netmirror
```

To rebuild the `.deb` package from source:

```bash
python3 build_deb.py
```

## Verify the lane & package

```bash
python3 verify_lane.py
python3 verify_deb.py
python3 verify_deb_hooks.py
```

## Notes

- The `.deb` is Debian/Ubuntu-native. On Fedora (`dnf`) or Arch (`pacman`), install `mpv`, `python3`, and WebKitGTK manually and run from source.
- The CDN can rate-limit rapid stream-token mints; the client paces and caches verified variants in `stream_cache.json`.
- No cookies, tokens, or session files are bundled or committed.

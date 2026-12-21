"""Native .deb packaging for NetMirror Desktop (Linux lane).

Builds a real, installable Debian package WITHOUT needing a Linux box:
a .deb is an `ar` archive holding debian-binary, control.tar.* and
data.tar.*. This assembles all three with Python's tarfile + a minimal
ar writer. Install on any Debian/Ubuntu system with:

    sudo apt install ./netmirror-desktop_1.0.0_amd64.deb

What the package does:
- installs the portable source to /opt/netmirror
- Declares system deps: python3, python3-gi, webkit2gtk, mpv
- postinst provisions a venv at /opt/netmirror/.venv with the pip deps
  (pywebview, curl_cffi, nodriver, Pillow) so `apt install` alone makes
  the app runnable — no manual step
- installs a desktop entry + menu icon, launches via the venv

Usage: python build_deb.py [--version 1.0.0]
"""
import argparse
import hashlib
import io
import os
import tarfile

VERSION = "1.0.0"
PKG = "netmirror-desktop"
ARCH = "amd64"
HERE = os.path.dirname(os.path.abspath(__file__))
APP_SRC = os.path.join(HERE, "app")
OUT = os.path.join(HERE, "dist")

DEPS = ("python3 (>= 3.10), python3-venv (>= 3.10), python3-gi (>= 3.40), "
        "gir1.2-webkit2-4.1 (>= 2.40), mpv (>= 0.33), "
        "libgirepository1.0-dev (>= 1.64)")
DESC = ("NetMirror Desktop — lightweight native client for NetMirror. "
        "Renders the site in WebKitGTK, plays via mpv, silent uBO-data "
        "edge ad blocking. Single lane of the two-platform repo.")

POSTINST = """#!/bin/sh
set -e
APP=/opt/netmirror
if [ ! -d "$APP/.venv" ]; then
    python3 -m venv "$APP/.venv"
fi
"$APP/.venv/bin/pip" install --upgrade pip >/dev/null 2>&1 || true
"$APP/.venv/bin/pip" install pywebview curl_cffi nodriver Pillow >/dev/null
chmod -R a+rX "$APP"
exit 0
"""

RUN_SH = """#!/bin/sh
# NetMirror Desktop launcher (installed by the .deb)
if [ ! -x /opt/netmirror/.venv/bin/python ]; then
    echo "netmirror: missing venv — run: sudo dpkg --configure netmirror-desktop"
    exit 1
fi
exec /opt/netmirror/.venv/bin/python /opt/netmirror/app/nmweb.py "$@"
"""


# ----------------------------------------------------------------------
def _tar_bytes(items):
    """Build a tar.gz payload section from (relpath, bytes|None, isdir,
    mode). mode overrides the default 0755/0644 — dpkg needs maintainer
    scripts + launchers executable (postinst, run.sh)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for item in items:
            rel, data, isdir = item[0], item[1], item[2]
            mode = item[3] if len(item) > 3 else None
            info = tarfile.TarInfo(rel)
            if mode is not None:
                info.mode = mode
            else:
                info.mode = 0o755 if isdir or data is None else 0o644
            info.type = tarfile.DIRTYPE if isdir else tarfile.REGTYPE
            if not isdir:
                info.size = len(data)
            tf.addfile(info, None if isdir else io.BytesIO(data))
    return buf.getvalue()


def _ar_write(path, members):
    with open(path, "wb") as f:
        for name, mtime, uid, gid, mode, data in members:
            if f.tell() == 0:
                f.write(b"!<arch>\n")
            hdr = (f"{name:<16}" + f"{mtime:>12}" + f"{uid:>6}" +
                   f"{gid:>6}" + f"{mode:>8}" + f"{len(data):>10}" + "`\n")
            f.write(hdr.encode())
            f.write(data)
            if len(data) % 2:
                f.write(b"\n")


def _collect_app():
    out = []
    for root, dirs, files in os.walk(APP_SRC):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for d in sorted(dirs):
            rel = os.path.relpath(os.path.join(root, d), APP_SRC).replace("\\", "/")
            out.append(("./opt/netmirror/app/" + rel, None, True))
        for fn in sorted(files):
            if fn.endswith((".pyc", ".pyo")):
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, APP_SRC).replace("\\", "/")
            with open(full, "rb") as fh:
                out.append(("./opt/netmirror/app/" + rel, fh.read(), False))
    return out


def _icon_png():
    for p in (os.path.join(APP_SRC, "netmirror.ico"),
              os.path.join(HERE, "..", "..", "tools", "netmirror.ico")):
        if os.path.exists(p):
            try:
                from PIL import Image
                out = os.path.join(HERE, "_icon.png")
                Image.open(p).resize((256, 256)).save(out, "PNG")
                data = open(out, "rb").read()
                os.remove(out)
                return data
            except Exception:
                pass
    return None


def build(version=VERSION):
    os.makedirs(OUT, exist_ok=True)

    control = (f"Package: {PKG}\nVersion: {version}\nArchitecture: {ARCH}\n"
               f"Maintainer: NetMirror <netmirror@localhost>\n"
               f"Section: video\nPriority: optional\n"
               f"Depends: {DEPS}\n"
               f"Homepage: https://github.com/STORMY-JATIN/netmirror-desktop\n"
               f"Description: {DESC}\n").encode()

    md5_lines = []
    for rel, data, isdir in _collect_app():
        if not isdir:
            md5_lines.append(f"{hashlib.md5(data).hexdigest()}  {rel}\n")
    md5s = "".join(md5_lines).encode()

    control_items = [("control", control, False, 0o644),
                     ("./md5sums", md5s, False, 0o644),
                     ("./postinst", POSTINST.encode() + b"\n", False, 0o755)]
    control_tar = _tar_bytes(control_items)

    desktop = ("[Desktop Entry]\nType=Application\nName=NetMirror\n"
               f"Comment={DESC}\n"
               "Exec=/opt/netmirror/run.sh\n"
               "Icon=netmirror\nTerminal=false\n"
               "Categories=AudioVideo;Video;Player;\n"
               "StartupNotify=true\n").encode()

    data_items = [("./", None, True),
                  ("./opt/", None, True),
                  ("./opt/netmirror/", None, True),
                  ("./opt/netmirror/app/", None, True)]
    data_items += _collect_app()
    data_items += [
        ("./opt/netmirror/run.sh", RUN_SH.encode(), False, 0o755),
        ("./usr/", None, True),
        ("./usr/share/", None, True),
        ("./usr/share/applications/", None, True),
        ("./usr/share/applications/netmirror.desktop", desktop, False),
        ("./usr/share/icons/", None, True),
        ("./usr/share/icons/hicolor/", None, True),
        ("./usr/share/icons/hicolor/256x256/", None, True),
        ("./usr/share/icons/hicolor/256x256/apps/", None, True),
    ]
    icon = _icon_png()
    if icon:
        data_items.append(
            ("./usr/share/icons/hicolor/256x256/apps/netmirror.png",
             icon, False))
    data_tar = _tar_bytes(data_items)

    now = int(os.path.getmtime(
        os.path.join(HERE, "build_deb.py"))) if os.path.exists(
            os.path.join(HERE, "build_deb.py")) else int(os.time() if False else 1600000000)

    deb = os.path.join(OUT, f"{PKG}_{version}_{ARCH}.deb")
    _ar_write(deb, [
        ("debian-binary", now, 0, 0, 0o644, b"2.0\n"),
        ("control.tar.gz", now, 0, 0, 0o644, control_tar),
        ("data.tar.gz", now, 0, 0, 0o644, data_tar),
    ])
    return deb


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=VERSION)
    args = ap.parse_args()
    path = build(args.version)
    print("built", path, os.path.getsize(path), "bytes")
    print("install with:  sudo apt install ./%s_%s_amd64.deb" % (PKG, args.version))
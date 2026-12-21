"""NetMirror Light -- mpv-based client, no browser engine.

Standalone frozen app: search, metadata, episodes, and playback through
mpv. Everything rides the detached API client and the local stream relay
(which re-fires media requests through the chrome fingerprint so mpv's
plain TLS never gets stripped).

    nmplayer.py search viking
    nmplayer.py info 81446288
    nmplayer.py episodes 81446288
    nmplayer.py play 81446288 [0|1|2]
    nmplayer.py ui          # default in the frozen app

Windows exe layout:
  NetMirror-Light.exe
  mpv/mpv.exe               (optional: bundled player next to the exe)
  # Netscape HTTP Cookie File.txt
  config.json
"""

import json
import os
import sqlite3
import subprocess
import sys
import time

IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    HERE = os.path.dirname(sys.executable)
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from netmirror_api import NetMirror  # noqa: E402
from streamrelay import StreamRelay  # noqa: E402

LOG = os.path.join(HERE, "netmirror-light.log")


def log(msg):
    if not IS_FROZEN:
        return
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


log("=== NetMirror Light boot ===")
log("frozen=" + str(IS_FROZEN) + " exe_dir=" + HERE)

CACHE_TTL = 3600  # seconds


def find_mpv():
    """Locate mpv: beside the exe first, then the standard install."""
    candidates = []
    if IS_FROZEN:
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(os.path.join(meipass, "mpv", "mpv.exe"))
        candidates.append(os.path.join(HERE, "mpv", "mpv.exe"))
    candidates += [
        r"C:\Program Files\MPV Player\mpv.exe",
        "/usr/bin/mpv",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return candidates[0] if candidates else "mpv"


MPV = find_mpv()
CACHE = os.path.join(HERE, "nm_cache.db")


class Cache:
    def __init__(self, path=CACHE):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, ts INTEGER)")

    def get(self, key):
        row = self.conn.execute(
            "SELECT v, ts FROM kv WHERE k=?", (key,)).fetchone()
        if not row:
            return None
        if time.time() - row[1] > CACHE_TTL:
            return None
        return json.loads(row[0])

    def put(self, key, value):
        self.conn.execute(
            "INSERT OR REPLACE INTO kv (k, v, ts) VALUES (?,?,?)",
            (key, json.dumps(value, default=str), int(time.time())))
        self.conn.commit()


class Player:
    def __init__(self):
        self.api = NetMirror()
        self.cache = Cache()

    def search(self, q, limit=12):
        key = f"search:{q.lower()}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        res = self.api.search(q, limit=limit)
        if isinstance(res, list):
            for item in res:
                meta = self.api.title(item["id"])
                if isinstance(meta, dict) and meta.get("title"):
                    item["title"] = meta["title"]
            self.cache.put(key, res)
        return res

    def details(self, post_id):
        key = f"meta:{post_id}"
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        meta = self.api.title(post_id)
        if isinstance(meta, dict) and meta.get("title"):
            self.cache.put(key, meta)
        return meta

    def episodes(self, post_id):
        """Episodes ride inside the title metadata -> epl list."""
        meta = self.details(post_id)
        if not isinstance(meta, dict):
            return []
        epl = meta.get("epl") or meta.get("episodes") or []
        return epl if isinstance(epl, list) else []

    def resolve(self, post_id, quality=0):
        return self.api.resolve_stream(post_id, quality=quality, attempts=4)

    def play(self, post_id, quality=0):
        """Resolve -> relay -> mpv. Blocks until mpv exits. Returns rc."""
        # persist sensible values in the relay so segment rewrites hold
        res = self.api.resolve_stream(post_id, quality=quality, attempts=4)
        url = (res or {}).get("url", "") or ""
        if not url or "unknown" in url:
            print("[!] no real stream:", str(res)[:160])
            log(f"resolve-fail url={url[:80]} detail={str(res)[:200]}")
            return 1

        relay = StreamRelay(self.api)
        base = relay.start(game={post_id: res})
        stream_url = f"{base}/play/{post_id}/stream.m3u8"
        print("[*] relay up", base)
        title = (res.get("title") or "NetMirror")[:80]
        log(f"mpv={MPV}")
        log(f"resolved={len(url)} chars title={title!r}")
        log(f"stream={stream_url}")
        args = [MPV, "--no-config", "--force-window",
                "--title=NetMirror", "--force-media-title", title,
                stream_url]
        print("[*] launching mpv:", stream_url)
        try:
            rc = subprocess.call(args)
        finally:
            relay.stop()
        return rc


# -- CLI -----------------------------------------------------------------

def cli(argv):
    p = Player()
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]

    if cmd == "search":
        if len(argv) < 3:
            print("usage: search <query>")
            return
        for it in p.search(argv[2]):
            print(f'{it["id"]}  {it.get("title", "") or ""}')

    elif cmd in ("info", "details"):
        if len(argv) < 3:
            print("usage: info <post_id>")
            return
        meta = p.details(argv[2])
        print(json.dumps(meta, indent=2, default=str)[:4000])

    elif cmd == "episodes":
        if len(argv) < 3:
            print("usage: episodes <post_id>")
            return
        for ep in p.episodes(argv[2]):
            print(f'{ep.get("id")}  S{ep.get("s","?")}E{ep.get("ep","?")}  '
                  f'{ep.get("t","")}  [{ep.get("time","")}]')

    elif cmd == "play":
        if len(argv) < 3:
            print("usage: play <post_id> [quality]")
            return
        q = int(argv[3]) if len(argv) > 3 else 0
        meta = p.details(argv[2])
        if isinstance(meta, dict) and meta.get("title"):
            print(f'{meta.get("title")} ({meta.get("year","?")}) '
                  f'{meta.get("hdsd","")}')
        sys.exit(p.play(argv[2], quality=q))

    else:
        print("unknown command. try: search | info | episodes | play | ui")


# -- UI ------------------------------------------------------------------

def ui():
    """OTT skin: dark site-inspired window with poster cards + episode shelf."""
    from nmui import run
    run(Player())


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ui":
        ui()
    elif IS_FROZEN and len(sys.argv) < 2:
        # double-clicked: open the UI, no console to print into
        ui()
    else:
        cli(sys.argv)
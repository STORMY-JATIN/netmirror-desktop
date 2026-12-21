"""NetMirror stream relay - bridges mpv (plain TLS) to the CDN (chrome-fp).

The CDN serves real media only to a chrome TLS fingerprint; mpv speaks
plain OpenSSL and gets the strip. This relay sits between them:
mpv talks to http://127.0.0.1:9876/, the relay re-fires every request
through curl_cffi's impersonated session, rewrites playlist URLs back
to the relay, and streams bytes both ways.

Usage:
    from streamrelay import StreamRelay
    relay = StreamRelay()
    url = relay.start(post_id)      # returns m3u8 URL for mpv on the relay
    # launch mpv against <url>, then relay.run() to serve until stop.

Requires CONTEXT (NetMirror instance) and REFERRERS to be consistent.
"""

import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urljoin, unquote

HOST = "127.0.0.1"
PORT = 9876


class StreamRelay:
    def __init__(self, context, port=PORT):
        self.ctx = context          # NetMirror instance (has .session)
        self.port = port
        self.server = None
        self.game = {}              # self -> variant mapping done by caller
        self.lock = threading.Lock()

    # -- public ---------------------------------------------------------

    def start(self, game=None):
        """Boot the relay server in a daemon thread. Returns base URL.
        game: dict pid -> resolved stream dict (with real variant 'url')."""
        if game:
            self.game.update(game)
        self.server = ThreadingHTTPServer((HOST, self.port), self._handler())
        t = threading.Thread(target=self.server.serve_forever, daemon=True)
        t.start()
        return f"http://{HOST}:{self.port}"

    def stop(self):
        if self.server:
            self.server.shutdown()

    # -- routing --------------------------------------------------------

    def _handler(self):
        relay = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                relay.handle_get(self)

        return Handler

    def handle_get(self, h):
        path = unquote(h.path)
        try:
            if path.startswith("/resolve/"):
                self._serve_resolve(h, path)
            elif path.startswith("/play/"):
                self._serve_upstream(h, path)
            else:
                h.send_response(404)
                h.end_headers()
        except Exception as e:
            try:
                h.send_response(502)
                h.end_headers()
                h.wfile.write(str(e)[:300].encode())
            except Exception:
                pass

    # -- endpoints ------------------------------------------------------

    def _serve_resolve(self, h, path):
        """/resolve/<post_id> -> JSON with the relayed m3u8 URL."""
        import json
        pid = path.split("/")[2]
        s = self.ctx.resolve_stream(pid, attempts=4)
        url = s.get("url", "")
        if not url or "unknown" in url:
            payload = json.dumps({"error": "no stream", "detail": s}).encode()
        else:
            relay_url = f"http://{HOST}:{self.port}/play/{pid}"
            payload = json.dumps({
                "url": relay_url,
                "upstream": url,
                "title": s.get("title", ""),
            }).encode()
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(payload)))
        h.end_headers()
        h.wfile.write(payload)

    def _serve_upstream(self, h, path):
        """/play/<post_id>/<relpath...> -> upstream fetch through session.

        Playlist M3U8 bodies get their segment URIs rewritten to this
        relay so mpv fetches segments through the chrome fingerprint.
        """
        rest = path[len("/play/"):]
        parts = rest.split("/", 1)
        pid = parts[0]
        rel = parts[1] if len(parts) > 1 else ""
        if not rel:
            # head request: return a redirect-ish index? serve resolver
            h.send_response(302)
            h.send_header("Location", f"/resolve/{pid}")
            h.end_headers()
            return

        game = self.game.get(pid) or {}
        variant = game.get("url") or ""
        if not variant:
            s = self.ctx.resolve_stream(pid, attempts=4)
            variant = s.get("url", "")
            if not variant or "unknown" in variant:
                h.send_response(503)
                h.end_headers()
                return
            self.game[pid] = s

        upstream = urljoin(variant, rel if rel != "stream.m3u8" else variant.rsplit("/", 1)[-1])
        if not upstream.startswith("http"):
            upstream = variant
        if "seg" in rel or rel.endswith((".ts", ".aac", ".m4s")):
            pass  # keep the real uri, query strings included
        if rel == "stream.m3u8":
            upstream = variant

        r = self.ctx.session.get(upstream, headers=self.ctx.fetch_headers,
                                 timeout=30)
        if r.status_code != 200:
            h.send_response(r.status_code)
            h.end_headers()
            return

        ctype = r.headers.get("content-type", "application/octet-stream")
        if "mpegurl" in ctype or rel.endswith(".m3u8") or "m3u8" in rel:
            body = r.content.decode("utf-8", "replace")
            body = self._rewrite_playlist(body, pid)
            data = body.encode("utf-8")
            ctype = "application/vnd.apple.mpegurl"
        else:
            data = r.content

        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)

    def _rewrite_playlist(self, body, pid):
        """Point every URI in an M3U8 at the relay."""
        out = []
        for ln in body.splitlines():
            s = ln.strip()
            if s.startswith("#"):
                # rewrite URI= inside EXT-X-MEDIA tags too
                m = re.search(r'URI="([^"]+)"', ln)
                if m:
                    new_u = self._relay_uri(pid, m.group(1))
                    ln = ln.replace(m.group(1), new_u)
                out.append(ln)
                continue
            if not s:
                out.append(ln)
                continue
            out.append(self._relay_uri(pid, s))
        return "\n".join(out)

    def _relay_uri(self, pid, uri):
        if uri.startswith("http"):
            path_part = urllib.parse.urlparse(uri).path.lstrip("/")
            return f"http://{HOST}:{self.port}/play/{pid}/{path_part}"
        return f"http://{HOST}:{self.port}/play/{pid}/{uri}"


def main():
    import sys
    sys.path.insert(0, ".")
    from netmirror_api import NetMirror

    pid = sys.argv[1] if len(sys.argv) > 1 else "82813021"
    ctx = NetMirror()
    relay = StreamRelay(ctx)
    base = relay.start()
    res = ctx.resolve_stream(pid, attempts=4)
    url = res.get("url", "")
    if not url or "unknown" in url:
        print("no real stream; waiting 15s then retry once")
        import time
        time.sleep(15)
        res = ctx.resolve_stream(pid, attempts=4)
        url = res.get("url", "")
    print("UPSTREAM:", url[:120])
    print("RELAY:", base)
    try:
        import subprocess
        import shutil
        mpv = shutil.which("mpv") or r"C:\Program Files\MPV Player\mpv.exe"
        args = [mpv, "--no-config", "--force-window",
                "--title=NetMirror", f"{base}/play/{pid}/stream.m3u8"]
        print("MPV:", " ".join(args))
        subprocess.call(args)
    finally:
        relay.stop()


if __name__ == "__main__":
    main()
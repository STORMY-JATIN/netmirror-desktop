"""NetMirror detached API client (curl_cffi impersonation).

Works without a browser window: catalog, search, metadata, episodes,
and the play handshake. Uses the same session jar as the WebView2 app.

    from netmirror_api import NetMirror
    nm = NetMirror()
    print(nm.search("viking"))
    meta = nm.title("82813021")
    handshake = nm.play_handshake("82813021")   # -> the `h` token for net89.cc

Fingerprint: curl_cffi impersonate="chrome131" through every call —
the player host 403s on UA drift.
"""

import json
import os
import re
import sys

from curl_cffi import requests

BASE = "https://net11.cc"
PLAYER = "https://net89.cc"
IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    HERE = os.path.dirname(sys.executable)
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_JAR = os.path.join(HERE, "# Netscape HTTP Cookie File.txt")
for _alt in (os.path.join(os.path.dirname(HERE), "# Netscape HTTP Cookie File.txt"),):
    if os.path.exists(_alt) and not os.path.exists(DEFAULT_JAR):
        DEFAULT_JAR = _alt

CACHE_FILE = os.path.join(HERE, "stream_cache.json")


class NetMirror:
    def __init__(self, jar=DEFAULT_JAR, impersonate="chrome131"):
        self.impersonate = impersonate
        self.jar_path = jar
        self.cookies = self._load_jar(jar)
        self.session = requests.Session(impersonate=impersonate)
        self.session.cookies.update(self.cookies)
        self.headers = {
            "Accept-Language": "hi,en;q=0.9",
            "Referer": BASE + "/home",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        self._body_attrs = self._fetch_body_attrs()

    # -- jar ---------------------------------------------------------

    @staticmethod
    def _load_jar(path):
        out = {}
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        if "[" in text:
            try:
                data = json.loads(text[text.index("["):])
                return {c["name"]: c["value"] for c in data if c["domain"].endswith("net11.cc")}
            except Exception:
                pass
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("["):
                continue
            p = line.split("\t")
            if len(p) >= 7:
                out[p[5]] = p[6]
        return out

    def _fetch_body_attrs(self):
        try:
            r = self.session.get(BASE + "/home", headers=self.headers, timeout=25)
            if r.status_code == 200:
                m = re.search(r'<body([^>]*)>', r.text)
                if m:
                    attrs = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
                    return attrs
        except Exception as e:
            print("[!] body attrs fetch:", e)
        # CF may starve curl on this IP - pull home through the stealth
        # browser with the captured session, parse stamps, keep going.
        try:
            return self._fetch_body_attrs_via_browser()
        except Exception as e:
            print("[!] browser body attrs:", e)
        return {}

    def _fetch_body_attrs_via_browser(self):
        """Fallback: nodriver drives the installed Chrome with the session
        cookies, fetches /home, returns the parsed body attrs. Loads only
        when curl gets CF-starved. Camoufox remains the last-resort spare."""
        import re as _re
        import json as _json

        cks = [{"name": k, "value": v, "domain": ".net11.cc", "path": "/"}
               for k, v in self.cookies.items()]

        # 1) nodriver over installed Chrome — tiny, frozen-friendly
        try:
            import nodriver as uc

            async def _run():
                browser = await uc.start(headless=True)
                try:
                    tab = await browser.get(BASE + "/")
                    await tab.sleep(2)
                    for c in cks:
                        try:
                            await tab.evaluate(
                                f'document.cookie = {_json.dumps(c["name"])}+"="+'
                                f'{_json.dumps(c["value"])}+"; domain="+'
                                f'{_json.dumps(c["domain"])}+"; path="+'
                                f'{_json.dumps(c["path"])};')
                        except Exception:
                            pass
                    await tab.get(BASE + "/home")
                    await tab.sleep(6)
                    html = await tab.get_content()
                finally:
                    browser.stop()
                m = _re.search(r"<body([^>]*)>", html or "")
                if m and "verify" not in (html or "")[:400]:
                    return dict(_re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1)))
                return {}

            import asyncio
            return uc.loop().run_until_complete(_run())
        except Exception as e:
            print("[!] nodriver corridor:", e)

        # 2) camoufox — heavier, last resort
        try:
            from camoufox.sync_api import Camoufox
            import time as _t

            with Camoufox(headless=True) as browser:
                ctx = browser.new_context()
                try:
                    ctx.add_cookies(cks)
                except Exception:
                    pass
                page = ctx.new_page()
                page.goto(BASE + "/home", wait_until="domcontentloaded",
                          timeout=90000)
                _t.sleep(3)
                if "verify" not in page.url:
                    html = page.content()
                    m = _re.search(r"<body([^>]*)>", html)
                    if m:
                        return dict(_re.findall(r'(\w[\w-]*)="([^"]*)"',
                                                m.group(1)))
            return {}
        except Exception as e:
            print("[!] camoufox corridor:", e)
        return {}

    @property
    def t(self):
        """Live render timestamp from the last home fetch."""
        return self._body_attrs.get("data-time", "")

    # -- endpoints ---------------------------------------------------

    def search(self, q, limit=12):
        try:
            r = self.session.get(BASE + "/search.php", params={"q": q},
                                 headers=self.headers, timeout=20)
            if r.status_code != 200:
                return {"error": r.status_code}
            data = r.json()
            return [{"id": x["id"], "title": x.get("t", "")}
                    for x in data.get("searchResult", [])[:limit]]
        except Exception as e:
            return {"error": str(e)}

    def title(self, post_id):
        try:
            r = self.session.get(BASE + "/post.php",
                                 params={"id": post_id, "t": self.t},
                                 headers=self.headers, timeout=20)
            if r.status_code != 200:
                return {"error": r.status_code}
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    def episodes(self, series_id, season="1", page="1"):
        try:
            r = self.session.get(BASE + "/episodes.php",
                                 params={"s": season, "series": series_id,
                                         "t": self.t, "page": page},
                                 headers=self.headers, timeout=20)
            if r.status_code != 200:
                return {"error": r.status_code}
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    def play_handshake(self, post_id):
        """POST /play.php -> {"h": "in=...&..."} opens net89.cc/play.php."""
        try:
            r = self.session.post(BASE + "/play.php", data={"id": post_id},
                                  headers=self.headers, timeout=20)
            if r.status_code != 200:
                return {"error": r.status_code}
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    def player_url(self, post_id):
        """Full net89.cc player URL for the post (if playback is granted)."""
        h = self.play_handshake(post_id)
        token = h.get("h") if isinstance(h, dict) else None
        if not token:
            return {"error": "no handshake token", "resp": h}
        return f"{PLAYER}/play.php?id={post_id}&{token}"

    def recentplay(self, payload):
        try:
            return self.session.post(BASE + "/recentplay.php",
                                     data={"recentplay": payload},
                                     headers=self.headers, timeout=15).status_code
        except Exception as e:
            return {"error": str(e)}

    def refresh_hash(self):
        """Session keepalive: POST /p.php with the body data-hash."""
        hsh = self._body_attrs.get("data-hash", "")
        try:
            r = self.session.post(BASE + "/p.php", data={"hash": hsh},
                                  headers=self.headers, timeout=15)
            return r.status_code, r.text[:120]
        except Exception as e:
            return {"error": str(e)}

    def home_html(self):
        r = self.session.get(BASE + "/home", headers=self.headers, timeout=25)
        return r.status_code, r.text

    # -- full stream resolution (play.php -> player page -> playlist -> master -> variant)

    @property
    def fetch_headers(self):
        ua = self.headers.get("User-Agent")
        return {
            "Accept": "*/*",
            "Accept-Language": "hi,en;q=0.9",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "cross-site",
            "Origin": "https://net89.cc",
            "Referer": "https://net89.cc/",
            "User-Agent": ua,
        }

    def _resolve_once(self, post_id, quality=0):
        """Single-shot chain: handshake -> player page -> playlist -> master."""
        r = self.session.post(BASE + "/play.php", data={"id": post_id},
                              headers={"Referer": BASE + "/", "User-Agent": self.headers["User-Agent"]},
                              timeout=25)
        tok = json.loads(r.text)["h"]

        r = self.session.get(f"{PLAYER}/play.php?id={post_id}&{tok}",
                             headers={**self.fetch_headers, "Referer": BASE + "/", "Sec-Fetch-Site": "same-origin"},
                             timeout=25)
        m = re.search(r'<body([^>]*)>', r.text)
        attrs = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(1))) if m else {}
        dh, dt = attrs.get("data-h", ""), attrs.get("data-time", "")
        title = attrs.get("data-title", "")

        r = self.session.get(
            f"{PLAYER}/playlist.php?id={post_id}&t={requests.utils.quote(title or 'x')}&tm={dt}&h={dh}",
            headers=self.fetch_headers, timeout=25)
        srcs = json.loads(r.text)[0]["sources"]
        master_url = srcs[quality]["file"]
        if master_url.startswith("/"):
            master_url = PLAYER + master_url

        r = self.session.get(master_url, headers=self.fetch_headers, timeout=25)
        lines = r.text.splitlines()
        variants = []
        for i, ln in enumerate(lines):
            if ln.startswith("#EXT-X-STREAM-INF"):
                nxt = lines[i + 1].strip().strip('"')
                if nxt.startswith("http"):
                    variants.append(nxt)

        variant = variants[0] if variants else master_url
        return {
            "url": variant,
            "master": master_url,
            "headers": self.fetch_headers,
            "title": title,
            "variants": variants,
            "token": tok,
        }

    @staticmethod
    def _probe_ok(body):
        """True: playlist shells out as a sane media playlist (has EXTINF)."""
        return len(body) >= 500 and "#EXTM3U" in body and "EXTINF" in body

    @staticmethod
    def _segment_real(head_bytes):
        """Sniff first bytes of a segment for actual media magic.

        ADTS audio (0xFF F1/F9), fMP4 ('ftyp'), MPEG-TS (0x47), FLV,
        or a H264 NAL start code.
        """
        if not head_bytes:
            return False
        b = head_bytes
        if b[0:2] in (b"\xff\xf1", b"\xff\xf9") or (b[0] == 0xFF and (b[1] & 0xF6) == 0xF0):
            return True
        if b"ftyp" in b[:16]:
            return True
        if b[0] == 0x47:
            return True
        if b"FLV" in b[:8]:
            return True
        if b[0:4] == b"\x00\x00\x00\x01":
            return True
        return False

    def resolve_stream(self, post_id, quality=0, attempts=5):
        """Like play_handshake -> variant, but probes fresh tokens until
        the CDN mints a real segment playlist. Back-to-back mints get
        throttled into jpg decoys; pacing between attempts is mandatory.

        Cached-good variants are tried first: the CDN throttle burns on
        *mints*, so a verified live variant from a previous play is
        reused until its segments stop sniffing real.
        """
        import time as _t

        cached = self._cache_get(post_id, quality)
        if cached:
            check = self._probe_cached(cached)
            if check:
                return {**cached, "cached": True}

        for i in range(attempts):
            if i:
                _t.sleep(4)
            try:
                s = self._resolve_once(post_id, quality=quality)
            except Exception as e:
                s = {"error": str(e), "variants": []}
                continue
            best = None
            for v in s.get("variants", []) + [s.get("url")]:
                try:
                    r = self.session.get(v, headers=self.fetch_headers, timeout=20)
                except Exception:
                    continue
                if not self._probe_ok(r.text):
                    continue
                # fetch the first segment and sniff real media magic
                seg = self._first_segment(r.text, v)
                if seg and self._segment_real(seg):
                    best = v
                    break
            if best:
                s["url"] = best
                self._cache_put(post_id, quality, s)
                return s
        return s

    # -- cached-good variants ----------------------------------------

    def _probe_cached(self, cached):
        """True if a cached variant still serves a real segment playlist."""
        url = cached.get("url", "")
        if not url or "unknown" in url:
            return False
        try:
            r = self.session.get(url, headers=self.fetch_headers, timeout=20)
            if not self._probe_ok(r.text):
                return False
            seg = self._first_segment(r.text, url)
            return bool(seg and self._segment_real(seg))
        except Exception:
            return False

    def _cache_put(self, post_id, quality, s):
        try:
            data = {}
            if os.path.exists(CACHE_FILE):
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            data[f"{post_id}:{quality}"] = s
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, default=str)
        except Exception:
            pass

    def _cache_get(self, post_id, quality):
        try:
            if not os.path.exists(CACHE_FILE):
                return None
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            s = data.get(f"{post_id}:{quality}")
            return s if isinstance(s, dict) else None
        except Exception:
            return None

    def _first_segment(self, playlist, variant_url):
        """Return the raw bytes of the playlist's first segment, if fetchable."""
        import re as _re
        for ln in playlist.splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "m3u8" in ln:
                continue
            if not _re.search(r"\.(?:ts|m4s|aac|m4a|mp4|woff2|jpg)\b", ln):
                continue
            seg_url = ln
            if seg_url.startswith("/"):
                from urllib.parse import urljoin
                seg_url = urljoin(variant_url, seg_url)
            elif not seg_url.startswith("http"):
                base = variant_url.rsplit("/", 1)[0]
                seg_url = base + "/" + seg_url
            try:
                r = self.session.get(seg_url, headers=self.fetch_headers, timeout=20)
                if r.status_code == 200:
                    return r.content
            except Exception:
                continue
        return None

if __name__ == "__main__":
    import sys
    nm = NetMirror()
    pid = sys.argv[1] if len(sys.argv) > 1 else "82813021"
    print("t:", nm.t)
    print("title 82813021:", nm.title(pid).get("title"))
    s = nm.resolve_stream(pid)
    print("variant:", s["url"][:160])
    print("headers:", s["headers"])
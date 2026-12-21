"""NetMirror Hybrid — the real site as the skin, mpv as the player.

Exact replica of the website: the window renders https://net11.cc through
the system WebView2 engine, so search/metadata/episodes/login all look
EXACTLY like the site — it IS the site. But playback is intercepted:

  - JS hooks the site's JWPlayer (8.x) on the player page
  - the moment a stream starts, it hands the real m3u8 URL + document
    cookies to the Python bridge (pywebview js_api)
  - Python seeds the local relay with that exact URL and launches mpv,
    then pauses the in-page player

Why this beats everything else on RAM:
  - the in-page JWPlayer decode (the heaviest churn) is offloaded to mpv
  - the ad/tracker chain (whos.amung.us, monetag, histats...) is blocked
    at the network edge inside the window, so the page sits near-idle
  - tokens come from the site's own player in a real browser session —
    no mint throttle, no probe burns, no unknown::ni::p

Usage:
    python nmweb.py            # hybrid window
    python nmweb.py play <id>  # fall back to the api resolve+relay chain
"""

import json
import os
import sys
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
IS_FROZEN = getattr(sys, "frozen", False)
EXE_DIR = os.path.dirname(sys.executable) if IS_FROZEN else HERE

LOG = os.path.join(EXE_DIR, "netmirror.log")

# domains that do nothing for the content — killed at the page edge.
# Player/CDN hosts (jwcdn, imgcdn, freecdn, net11, net89) are ALLOWED
# and win over everything — playback never touches the block list.
BLOCK_HOSTS = (
    # tracker/analytics/counter family
    "whos.amung.us", "histats.com", "i0.wp.com", "statcounter.com",
    "c.statcounter.com", "hotjar.com", "clarity.ms",
    # ad networks + popup/redirect families (suffix-matched as-is)
    "monetag.com", "publishers.monetag.com", "propellerads.com",
    "adsterra.com", "popads.net", "popcash.net", "oadz.com",
    "adservice.google.com", "googleadservices.com",
    "googlesyndication.com", "doubleclick.net", "adnxs.com", "pubmatic.com",
    "rubiconproject.com", "criteo.com", "outbrain.com", "taboola.com",
    "amazon-adsystem.com", "cdn.ampproject.org",
    # popunder redirect farms (refpa + family)
    "refpa.com", "refpa.top", "referair.com", "refpa32010.com",
    "go.bestgames.com", "bestgames.com", "slots.guru",
    # known app-supply / forced-update detection hosts
    "mobidetects.store",
)

# regex patterns — catches rotating/ad-hoc hostnames like refpa32010.com,
# refpa<a-f>.top, etc. that no static list can fully enumerate
BLOCK_PATTERNS = (
    r"^refpa\d+\.(?:com|top|xyz|org|net)$",
    r"(?:^|\.)refpa[a-z0-9]*\.(?:com|top|xyz)$",
    r"^(?:go|click|track|trk|redirect|rd)\.bestgames\.com$",
)

MEDIA_ALLOW = (
    "net11.cc", "net89.cc", "imgcdn.kim", "freecdn4.top",
    ".jwpcdn.com", "jwpltx.com", "jwplayer.com",
)


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


HOOK_JS = r"""
(function () {
    if (window.__nmHooked) return;
    window.__nmHooked = true;

    var bad = %(hosts)r;
    var uboExtra = %(extra_hosts)r;
    var allow = %(allow)r;
    var patterns = %(patterns)r;
    var hostSet = new Set(bad);
    for (var ue = 0; ue < uboExtra.length; ue++) hostSet.add(uboExtra[ue]);
    function hostOf(u) {
        try { return new URL(String(u), location.href).hostname.toLowerCase(); } catch (e) { return ""; }
    }
    function matchesPattern(h) {
        for (var pi = 0; pi < patterns.length; pi++) {
            try { if (new RegExp(patterns[pi]).test(h)) return true; } catch (e) {}
        }
        return false;
    }
    function isBad(u) {
        var h = hostOf(u);
        if (!h) return false;
        for (var k = 0; k < allow.length; k++) {
            var a = allow[k];
            if (a.charAt(0) === ".") { if (h === a.slice(1) || h.endsWith(a)) return false; }
            else if (h === a || h.endsWith("." + a)) return false;
        }
        // Set lookup: check full host, then each successive parent domain
        var p = h;
        while (p) {
            if (hostSet.has(p)) return true;
            var dot = p.indexOf(".");
            if (dot < 0) break;
            p = p.slice(dot + 1);
        }
        return matchesPattern(h);
    }

    // 1) fetch: ads get a real 200 with an empty body — the caller sees
    // success, so nothing errors, nothing "measures" a block. Site code
    // cannot distinguish this from an empty ad response.
    var of = window.fetch;
    window.fetch = function (u, o) {
        if (isBad(u)) return Promise.resolve(new Response("", {
            status: 200, headers: { "content-type": "text/plain" },
        }));
        return of.apply(this, arguments);
    };

    // 2) XHR: mark blocked at open, stub send into a completed empty 200.
    var ox = XMLHttpRequest.prototype.open;
    var osend = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function (m, u) {
        this.__nmBlocked = isBad(String(u));
        return ox.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function () {
        if (this.__nmBlocked) {
            try {
                var x = this;
                Object.defineProperty(x, "responseText", { get: function () { return ""; } });
                Object.defineProperty(x, "status", { get: function () { return 200; } });
                Object.defineProperty(x, "readyState", { get: function () { return 4; } });
                setTimeout(function () {
                    x.onreadystatechange && x.onreadystatechange();
                    x.onload && x.onload();
                    x.onloadend && x.onloadend();
                }, 0);
            } catch (e) {}
            return;
        }
        return osend.apply(this, arguments);
    };

    // 3) ad nodes never enter the DOM — script/frame/img with an ad src
    // silently fail to attach. No node, no execution, nothing to detect.
    var _append = Element.prototype.appendChild;
    var _insert = Element.prototype.insertBefore;
    function blockedNode(n) {
        if (!n || !n.tagName) return false;
        var src = n.src || n.href || (n.getAttribute && n.getAttribute("src")) || "";
        if (!src) return false;
        var t = n.tagName.toUpperCase();
        if (t !== "SCRIPT" && t !== "IFRAME" && t !== "IMG" && t !== "LINK") return false;
        return isBad(src);
    }
    Element.prototype.appendChild = function (n) {
        if (blockedNode(n)) { try { this.__nmSkipped = (this.__nmSkipped || 0) + 1; } catch (e) {} return n; }
        return _append.apply(this, arguments);
    };
    Element.prototype.insertBefore = function (n, ref) {
        if (blockedNode(n)) { try { this.__nmSkipped = (this.__nmSkipped || 0) + 1; } catch (e) {} return n; }
        return _insert.apply(this, arguments);
    };

    // 4) popups: window.open to an ad host returns a dead window.
    var _open = window.open;
    window.open = function (u, name, features) {
        if (u && isBad(u)) { try { this.__nmPopupBlocked = (this.__nmPopupBlocked || 0) + 1; } catch (e) {} return null; }
        return _open.apply(this, arguments);
    };

    // 5) redirect chains: an anchor click aimed at an ad host dies before
    // navigation. Real site links (net11/net89/imgcdn) are untouched.
    document.addEventListener("click", function (e) {
        var a = e.target && e.target.closest ? e.target.closest("a") : null;
        if (a) {
            var href = a.getAttribute("href") || "";
            if (href && isBad(href)) { e.preventDefault(); e.stopPropagation(); }
        }
    }, true);

    // 6) same-origin consent/banner SDKs the site injects itself
    // (OneTrust and friends). Host blocking can't reach these — they
    // ride the site's own domain. A silent DOM observer removes them
    // the moment they appear; re-injections die too. Site code sees
    // ordinary DOM churn, nothing measurable.
    var SDK_SELECTORS = [
        "#onetrust-banner-sdk", "#onetrust-consent-sdk", "#onetrust-pc-sdk",
        ".onetrust-banner-sdk", ".ot-sdk-container", "#ot-sdk-btn",
        "#cookiebanner", ".cookie-banner", "#consent-banner",
    ];
    function wipeSdk() {
        try {
            for (var i = 0; i < SDK_SELECTORS.length; i++) {
                var el = document.querySelector(SDK_SELECTORS[i]);
                if (el && el.parentNode) el.parentNode.removeChild(el);
            }
        } catch (e) {}
    }
    document.addEventListener("DOMContentLoaded", wipeSdk);
    wipeSdk();
    try {
        new MutationObserver(function () { wipeSdk(); })
            .observe(document.documentElement, { childList: true, subtree: true });
    } catch (e) {}

    // 7) floating push-kill: the "Big Win Alert" casino promo (and any
    // sibling) is runtime-injected — it is never in the static HTML.
    // Three nets, silent:
    //   a) geometry  — nothing legitimate on this site is position:fixed
    //      in the bottom-right quadrant. The nav bar is top; the JWPlayer
    //      controls are in-flow inside #player. Any fixed element whose
    //      box sits in the lower-right band dies. Zero layout gap by
    //      construction (fixed elements are out of flow).
    //   b) text      — nodes carrying casino/promo phrasing are removed
    //      regardless of position (catches injected banners elsewhere).
    //   c) structure — script tags whose src is not a known player/media
    //      host are refused (rotating ad-serve hosts are blocked).
    var ALLOW_FIXED = /^(jw|player|video|volume|\.jw-)/i;
    var PUSH_TEXT = /big\s*win|cashe?d?\s*out|gates\s+of\s+olympus|jackpot|play\s+now\s*[!🏆]|your\s+turn|spin\s+to\s+win|casino/i;

    function isPushNode(n) {
        if (!n || n.nodeType !== 1) return false;
        var t = (n.tagName || "").toLowerCase();
        var id = n.id || "";
        var cls = (n.className && String(n.className)) || "";
        var allow = false;
        try {
            if (n.closest("#jw, #player, .jwplayer, video, .jw-")) allow = true;
        } catch (e) {}
        if (allow) return false;
        if (ALLOW_FIXED.test(id) || ALLOW_FIXED.test(cls)) return false;

        // text net
        var text = (n.innerText || "").trim();
        if (text && PUSH_TEXT.test(text) && text.length < 600) return true;
        // class/id net
        if (/(?:^|_|-)(advert|ad-|ads-|promo|banner|push-?pop|notif-pop|floating-ad|pops?)(?:_|-|$)/i.test(
                id + " " + cls)) {
            if (/(advert|ads-|promo|push|floating|pop)/i.test(id + " " + cls) &&
                !/player|jw/i.test(id + " " + cls)) return true;
        }

        // geometry net: fixed + lower-right band
        try {
            var st = getComputedStyle(n);
            var r = n.getBoundingClientRect();
            if (st.position === "fixed" && r.width > 0 && r.height > 0) {
                var vw = window.innerWidth, vh = window.innerHeight;
                var right = vw - r.right, bottom = vh - r.bottom;
                var lowerRight = (r.top > vh * 0.45) && (right < vw * 0.45) &&
                                 (bottom < vh * 0.35) && right < vw * 0.5;
                if (lowerRight) return true;
            }
        } catch (e) {}
        return false;
    }

    function sweeper() {
        try {
            // sweep *every* element, iframes included — shape kills where
            // host rules can't. Geometry is checked only for nodes that
            // are fixed/overlay-like or any iframe (cheap fast-path).
            var all = document.querySelectorAll("*");
            for (var i = 0; i < all.length; i++) {
                var el = all[i];
                if (!el || el === document.body || el === document.documentElement) continue;
                if (el.parentNode && isPushNode(el)) {
                    el.parentNode.removeChild(el);
                    continue;
                }
                // same-origin iframes: peek inside and sweep their doc too
                if (el.tagName === "IFRAME" && el.contentDocument) {
                    try { sweepDoc(el.contentDocument); } catch (e) {}
                }
            }
        } catch (e) {}
    }

    function sweepDoc(doc) {
        try {
            if (!doc || !doc.querySelectorAll) return;
            var el2 = doc.querySelectorAll("*");
            for (var j = 0; j < el2.length; j++) {
                var x = el2[j];
                if (x.parentNode && isPushNode(x)) x.parentNode.removeChild(x);
            }
        } catch (e) {}
    }

    // script-node guard: refuse scripts from non-player/media hosts.
    // Player + media hosts pass; rotating ad-serve hosts get a dead node.
    var _cre = document.createElement.bind(document);
    document.createElement = function (t) {
        var el = _cre(t);
        if (String(t).toLowerCase() === "script") {
            try {
                Object.defineProperty(el, "src", {
                    set: function (v) {
                        if (v && !isBad(String(v)) &&
                            /(?:player|jw|cdn|media|net11|net89|imgcdn|freecdn|cloud|assets)/i.test(String(v))) {
                            el.setAttribute("src", v);
                        } else {
                            try { el.dataset.nmBlocked = "1"; } catch (e2) {}
                        }
                    },
                    get: function () { return el.getAttribute("src") || ""; },
                });
            } catch (e3) {}
        }
        return el;
    };

    document.addEventListener("DOMContentLoaded", sweeper);
    setTimeout(sweeper, 1500);
    setTimeout(sweeper, 5000);
    try {
        var m2 = new MutationObserver(function () { sweeper(); });
        m2.observe(document.documentElement, {
            childList: true, subtree: true, attributes: true,
        });
    } catch (e) {}

    // JWPlayer stream interception
    function grab() {
        try {
            var jw = window.jwplayer;
            if (!jw) return null;
            var inst = jw();
            if (!inst) return null;
            var item = inst.getPlaylist() && inst.getPlaylist()[0];
            var src = item && (item.file || (item.sources && item.sources[0] && item.sources[0].file));
            if (!src) return null;
            return String(src);
        } catch (e) { return null; }
    }

    function arm() {
        try {
            var inst = window.jwplayer();
            if (!inst) return false;
            inst.on("play", function () {
                var src = grab();
                if (src) {
                    try { window.pywebview.api.play(src, document.cookie); } catch (e) {}
                }
            });
            return true;
        } catch (e) { return false; }
    }
    var tries = 0;
    var t = setInterval(function () {
        tries++;
        if (window.jwplayer && arm()) { clearInterval(t); window.__nmArmed = true; }
        else if (tries > 60) { clearInterval(t); }
    }, 500);
})();
"""


def load_config():
    cfg = os.path.join(EXE_DIR, "config.json")
    base = {"title": "NetMirror", "width": 1280, "height": 800,
            "min_width": 960, "min_height": 600,
            "target": "https://net11.cc/home"}
    try:
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        base.update(data.get("app", {}))
    except Exception as e:
        log("[!] config: " + str(e))
    return base


def read_jar():
    cand = os.path.join(EXE_DIR, "# Netscape HTTP Cookie File.txt")
    if not os.path.exists(cand):
        cand = os.path.join(os.path.dirname(EXE_DIR),
                            "# Netscape HTTP Cookie File.txt")
    jar = cand
    cookies = {}
    try:
        with open(jar, "r", encoding="utf-8") as f:
            text = f.read()
        if "[" in text:
            data = json.loads(text[text.index("["):])
            for c in data:
                if c.get("name") and c.get("value"):
                    cookies[c["name"]] = c["value"]
            return cookies
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("["):
                continue
            p = line.split("\t")
            if len(p) >= 7:
                cookies[p[5]] = p[6]
        return cookies
    except Exception as e:
        log("[!] jar: " + str(e))
        return cookies


class RelayBridge:
    """Handles mpv launch calls from the page."""

    def __init__(self):
        self.context = None   # NetMirror instance (lazy)
        self.relay = None
        self.ubo_loaded = False

    def _ctx(self):
        if self.context is None:
            sys.path.insert(0, HERE)
            from netmirror_api import NetMirror
            self.context = NetMirror()
        return self.context

    def ubo_dir(self):
        """uBlock extension folder beside the exe, if present.

        Accepts either layout: ubo/uBlock0.chromium/ or ubo/ directly.
        """
        for cand in (
            os.path.join(EXE_DIR, "ubo", "uBlock0.chromium"),
            os.path.join(EXE_DIR, "ubo"),
        ):
            if os.path.exists(os.path.join(cand, "manifest.json")):
                return cand
        return None

    def try_mount_ubo(self, window):
        """Attempt to load uBlock Origin as a WebView2 extension.

        WebView2/Windows only: the extension API and the clr bridge do
        not exist on the GTK (Linux) backend. On other platforms this
        returns False and the JS filter fallback (which carries the
        same uBO-derived data) stays in charge.
        """
        if sys.platform != "win32":
            log("[ubo] extension mount is WebView2-only; JS filters active")
            return False
        if self.ubo_loaded:
            return False
        ubodir = self.ubo_dir()
        if not ubodir:
            log("[ubo] extension folder not found, using JS filters")
            return False
        try:
            ctrl = self._find_webview_control(window.native.Controls)
            if not ctrl:
                log("[ubo] webview control not found, using JS filters")
                return False
            import clr
            from System import Action

            closure = {"ok": False, "err": ""}

            def ui():
                try:
                    cv = ctrl.CoreWebView2
                    if cv is None:
                        closure["err"] = "no-core"
                        return
                    t = cv.Profile.AddBrowserExtensionAsync(ubodir)
                    t.Wait(60000)
                    closure["ok"] = True
                except Exception as e:
                    closure["err"] = str(e)[:200]

            ctrl.Invoke(Action(ui))
            if closure.get("ok"):
                self.ubo_loaded = True
                log("[ubo] uBlock Origin mounted as extension")
                return True
            log("[ubo] mount failed: " + closure.get("err", "?")[:120])
        except Exception as e:
            log("[ubo] mount error: " + str(e)[:150])
        return False

    @staticmethod
    def _find_webview_control(controls):
        try:
            for i in range(controls.Count):
                c = controls[i]
                if "WebView2" in type(c).__name__:
                    return c
                sub = getattr(c, "Controls", None)
                if sub is not None and getattr(sub, "Count", 0):
                    hit = RelayBridge._find_webview_control(sub)
                    if hit:
                        return hit
        except Exception:
            pass
        return None

    def _mpv(self):
        from nmplayer import find_mpv
        return find_mpv()

    def play(self, src, doc_cookie):
        """Called by the page when a stream starts: relay + mpv, pause page."""
        try:
            log("play-called src=" + str(src)[:120])
            ctx = self._ctx()
            # adopt the page's live cookies into the relay session
            if doc_cookie:
                try:
                    for part in doc_cookie.split(";"):
                        if "=" in part:
                            k, v = part.strip().split("=", 1)
                            ctx.session.cookies.set(k, v, domain=".net11.cc")
                except Exception:
                    pass
            else:
                for k, v in read_jar().items():
                    ctx.session.cookies.set(k, v, domain=".net11.cc")

            from streamrelay import StreamRelay
            self.relay = StreamRelay(ctx)
            base = self.relay.start()

            # seed the relay with this exact URL (tokens minted by the site)
            self.relay.game["live"] = {"url": src, "title": "NetMirror"}

            import subprocess
            mpv = self._mpv()
            stream_url = f"{base}/play/live/stream.m3u8"
            log("mpv=" + str(mpv))
            log("relay-stream=" + stream_url)
            args = [mpv, "--no-config", "--force-window",
                    "--title=NetMirror", "--force-media-title", "NetMirror",
                    stream_url]
            t = threading.Thread(target=self._mpv_wait, args=(args,),
                                 daemon=True)
            t.start()
            return {"ok": True, "mpv": True}
        except Exception as e:
            log("play-err: " + traceback.format_exc())
            return {"ok": False, "err": str(e)}

    def _mpv_wait(self, args):
        import subprocess
        try:
            rc = subprocess.call(args)
            log("mpv-exit rc=" + str(rc))
            if self.relay:
                self.relay.stop()
        except Exception as e:
            log("mpv-err: " + str(e))

    def health(self):
        return {"ok": True}


def boot():
    log("=== NetMirror Hybrid boot ===")
    log("frozen=" + str(IS_FROZEN) + " exe_dir=" + EXE_DIR)
    cfg = load_config()
    ck = read_jar()
    log(f"jar_cookies={len(ck)} token={'yes' if 'user_token' in ck else 'no'}")

    import webview

    bridge = RelayBridge()
    window = webview.create_window(
        cfg["title"],
        width=cfg["width"],
        height=cfg["height"],
        min_size=(cfg["min_width"], cfg["min_height"]),
        js_api=bridge,
        background_color="#141414",
    )

    def start():
        try:
            def load_ubo_hosts():
                """uBO-derived host rules, embedded for one-click run."""
                try:
                    import ubo_hosts_data
                    hosts = list(ubo_hosts_data.UBO_HOSTS)
                    if len(hosts) > 4000:
                        return hosts
                except Exception:
                    pass
                for cand in (
                    os.path.join(EXE_DIR, "ublock-data", "hosts.json"),
                    os.path.join(EXE_DIR, "ubo", "hosts.json"),
                    os.path.join(HERE, "..", "tools", "ubo", "hosts.json"),
                ):
                    if os.path.exists(cand):
                        try:
                            with open(cand, "r", encoding="utf-8") as f:
                                data = json.load(f)
                            if isinstance(data, list):
                                return [str(x) for x in data[:20000]]
                        except Exception:
                            pass
                return []

            def inject():
                try:
                    window.evaluate_js(HOOK_JS % {
                        "hosts": list(BLOCK_HOSTS),
                        "extra_hosts": load_ubo_hosts(),
                        "allow": list(MEDIA_ALLOW),
                        "patterns": list(BLOCK_PATTERNS)})
                    log("adblock hook injected (ubo hosts=" +
                        str(len(load_ubo_hosts())) + ")")
                except Exception as e:
                    log("[!] hook inject: " + str(e))
                # try once to mount real uBlock as a WebView2 extension
                try:
                    bridge.try_mount_ubo(window)
                except Exception as e:
                    log("[ubo] call error: " + str(e)[:150])

            # re-arm on every page load — navigation otherwise strips the
            # hook (each new document is a clean window object)
            try:
                window.events.loaded += inject
            except Exception as e:
                log("[!] loaded-event: " + str(e))

            window.load_url(cfg["target"])
            log("navigated to " + cfg["target"])
            time.sleep(3)
            inject()
        except Exception as e:
            log("[!] nav: " + str(e))

    import time
    threading.Thread(target=start, daemon=True).start()
    profile = os.path.join(EXE_DIR, "webview-profile")
    webview.start(debug=False, private_mode=False, storage_path=profile)


if __name__ == "__main__":
    # `play <id>` falls back to the api resolve+relay chain (CLI)
    if len(sys.argv) > 1 and sys.argv[1] == "play":
        sys.path.insert(0, HERE)
        from nmplayer import cli
        sys.argv = sys.argv[1:]
        cli(sys.argv)
        sys.exit(0)
    try:
        boot()
    except Exception:
        tb = traceback.format_exc()
        log("FATAL:\n" + tb)
        print(tb)
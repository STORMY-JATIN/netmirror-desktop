"""NetMirror Light -- OTT skin (site-inspired dark UI).

A tkinter shell that *looks* like the website: dark ground (#141414),
the red accent, poster cards fetched through the session jar, a hero
detail pane and an episode shelf. All network work runs off the UI
thread; callbacks marshal back with root.after.

Usage:
    from nmui import run
    run(player)          # blocks until window closes
"""

import os
import threading
import tkinter as tk
from tkinter import ttk

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except Exception:
    HAS_PIL = False

# -- theme -------------------------------------------------------------

BG = "#141414"
CARD = "#1f1f1f"
CARD_HOVER = "#2c2c2c"
TEXT = "#e8e8e8"
MUTED = "#8a8a8a"
ACCENT = "#e50914"
BORDER = "#2a2a2a"
POSTER_W, POSTER_H = 150, 225

IMAGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nmposters")


class PosterCache:
    """Fetch + cache poster bytes to disk; return tk images per size."""

    def __init__(self, session, headers):
        self.session = session
        self.headers = headers
        os.makedirs(IMAGE_DIR, exist_ok=True)

    def file(self, post_id):
        return os.path.join(IMAGE_DIR, f"{post_id}.jpg")

    def fetch(self, post_id):
        """Return poster bytes for a post id, from disk or imgcdn."""
        path = self.file(post_id)
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            with open(path, "rb") as f:
                return f.read()
        url = f"https://imgcdn.kim/poster/341/{post_id}.jpg"
        try:
            r = self.session.get(
                url,
                headers={**self.headers, "Referer": "https://net11.cc/"},
                timeout=25)
            if r.status_code == 200 and len(r.content) > 1000:
                with open(path, "wb") as f:
                    f.write(r.content)
                return r.content
        except Exception:
            pass
        return None

    def thumb(self, post_id, w=POSTER_W, h=POSTER_H):
        data = self.fetch(post_id)
        if not data or not HAS_PIL:
            return None
        try:
            img = Image.open(__import__("io").BytesIO(data))
            img = img.resize((w, h), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None


class OTTApp:
    """The site-skin window."""

    def __init__(self, player):
        self.p = player
        self.posters = PosterCache(player.api.session, player.api.fetch_headers)

        self.root = tk.Tk()
        self.root.title("NetMirror")
        self.root.geometry("1280x800")
        self.root.configure(bg=BG)
        self.root.minsize(960, 620)

        self._pending = []       # keep tk image refs alive
        self._cards = []         # (frame, post_id, title)
        self.state = {}

        self._build_header()
        self._build_body()
        self._build_status()

        self.box.focus_set()

    # -- chrome ------------------------------------------------------

    def _build_header(self):
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=24, pady=(18, 10))

        logo = tk.Label(bar, text="NetMirror", bg=BG, fg=ACCENT,
                        font=("Segoe UI", 22, "bold"))
        logo.pack(side="left")

        self.box = tk.Entry(bar, bg=CARD, fg=TEXT, insertbackground=TEXT,
                            relief="flat", font=("Segoe UI", 12),
                            highlightthickness=1, highlightbackground=BORDER,
                            highlightcolor=ACCENT)
        self.box.pack(side="left", fill="x", expand=True, padx=16, ipady=6)
        self.box.insert(0, "search…")
        self.box.bind("<Return>", lambda e: self.do_search())
        self.box.bind("<FocusIn>", lambda e: self.box.select_range(0, "end"))

        btn = tk.Button(bar, text="Search", bg=ACCENT, fg="white",
                        relief="flat", font=("Segoe UI", 11, "bold"),
                        padx=18, pady=6, cursor="hand2",
                        activebackground="#b00610", activeforeground="white",
                        command=self.do_search)
        btn.pack(side="left")

    def _build_body(self):
        self.grid_canvas = tk.Canvas(self.root, bg=BG, highlightthickness=0)
        self.grid_canvas.pack(fill="both", expand=True, padx=24)

        self.detail = tk.Frame(self.root, bg=BG)
        self.detail_visible = False

    def _build_status(self):
        self.status = tk.Label(self.root, text="ready", bg=BG, fg=MUTED,
                               anchor="w", font=("Segoe UI", 10))
        self.status.pack(fill="x", padx=24, pady=(0, 14))

    # -- search & grid -------------------------------------------------

    def set_status(self, text):
        self.status.config(text=text)

    def do_search(self):
        q = self.box.get().strip()
        if not q or q == "search…":
            return
        self.set_status(f"searching {q}…")
        threading.Thread(target=self._search_work, args=(q,),
                         daemon=True).start()

    def _search_work(self, q):
        res = self.p.search(q)
        shows = res if isinstance(res, list) else []
        self.root.after(0, lambda: self._paint_grid(shows, q))

    def _paint_grid(self, shows, q):
        for f, _, _ in self._cards:
            f.destroy()
        self._cards = []
        self.grid_canvas.delete("all")

        self.set_status(f"{len(shows)} results — double-click a card")

        if not shows:
            return

        # title banner
        self.grid_canvas.create_text(
            4, 8, anchor="nw", text=f'Results for "{q}"',
            fill=TEXT, font=("Segoe UI", 16, "bold"))

        y = 52
        x, maxh = 4, 0
        for it in shows:
            pid, title = str(it.get("id", "")), it.get("title", "") or ""
            card = tk.Frame(self.grid_canvas, bg=CARD, bd=0)
            self._cards.append((card, pid, title))

            img = self.posters.thumb(pid)
            if img:
                self._pending.append(img)

            if img:
                lab = tk.Label(card, image=img, bg=CARD, cursor="hand2")
            else:
                lab = tk.Label(card, text=pid, bg=CARD, fg=MUTED,
                               width=18, height=10, cursor="hand2")
            lab.pack(padx=6, pady=(6, 2))
            tlab = tk.Label(card, text=title[:34], bg=CARD, fg=TEXT,
                            font=("Segoe UI", 9), width=20, anchor="w")
            tlab.pack(pady=(0, 6))
            for w in (lab, tlab):
                w.bind("<Button-1>", lambda e, i=pid: self._pick(i))
                w.bind("<Enter>", lambda e, c=card: c.config(bg=CARD_HOVER))
                w.bind("<Leave>", lambda e, c=card: c.config(bg=CARD))

            self.grid_canvas.create_window(x, y, anchor="nw", window=card)
            x += POSTER_W + 16
            if x + POSTER_W > self.grid_canvas.winfo_width() or not _after_row(shows, x):
                pass
            vh = POSTER_H + 34
            if x + POSTER_W + 16 > 1280:
                self.grid_canvas.configure(scrollregion=(0, 0, x, y + vh))
                y += vh + 24
                x = 4
            elif not _after_row(shows, x):
                self.grid_canvas.configure(scrollregion=(0, 0, x, y + vh))

    # -- detail -------------------------------------------------------

    def _pick(self, post_id):
        self.set_status(f"loading {post_id}…")
        threading.Thread(target=self._detail_work, args=(post_id,),
                         daemon=True).start()

    def _detail_work(self, post_id):
        meta = self.p.details(post_id)
        self.root.after(0, lambda: self._paint_detail(meta, post_id))

    def _paint_detail(self, meta, post_id):
        self.grid_canvas.pack_forget()
        for f, _, _ in self._cards:
            f.destroy()
        self._cards = []
        self.grid_canvas.delete("all")

        detail = self.detail
        for w in detail.winfo_children():
            w.destroy()
        detail.pack(fill="both", expand=True, padx=32, pady=12)

        if not isinstance(meta, dict) or not meta.get("title"):
            tk.Label(detail, text=f"no metadata ({post_id})", bg=BG,
                     fg=MUTED).pack(anchor="w")
            return

        upper = tk.Frame(detail, bg=BG)
        upper.pack(fill="x")

        img = self.posters.thumb(post_id, 220, 330)
        if img:
            self._pending.append(img)
            tk.Label(upper, image=img, bg=BG).pack(side="left")
        side = tk.Frame(upper, bg=BG)
        side.pack(side="left", fill="x", expand=True, padx=(24, 0))

        tk.Label(side, text=meta.get("title", ""), bg=BG, fg=TEXT,
                 font=("Segoe UI", 26, "bold"), anchor="w",
                 wraplength=760).pack(fill="x")

        chip = "  •  ".join(str(x) for x in
                            (meta.get("year"), meta.get("hdsd"),
                             meta.get("time"))
                            if x)
        if chip:
            tk.Label(side, text=chip, bg=BG, fg=ACCENT,
                     font=("Segoe UI", 12, "bold"), anchor="w").pack(
                fill="x", pady=(6, 12))

        desc = meta.get("description") or meta.get("desc") or ""
        if desc:
            tk.Label(side, text=desc, bg=BG, fg=MUTED, justify="left",
                     wraplength=760, anchor="w",
                     font=("Segoe UI", 11)).pack(fill="x")

        btns = tk.Frame(side, bg=BG)
        btns.pack(fill="x", pady=(16, 0))
        play = tk.Button(btns, text="▶ Play", bg=ACCENT, fg="white",
                         relief="flat", font=("Segoe UI", 12, "bold"),
                         padx=28, pady=8, cursor="hand2",
                         activebackground="#b00610", activeforeground="white",
                         command=lambda: self.play_target(post_id))
        play.pack(side="left")

        # episode shelf
        epl = meta.get("epl") or []
        if epl:
            tk.Label(detail, text="Episodes", bg=BG, fg=TEXT, anchor="w",
                     font=("Segoe UI", 15, "bold")).pack(fill="x", pady=(22, 8))
            shelf = tk.Frame(detail, bg=BG)
            shelf.pack(fill="x")
            for ep in epl:
                eid = ep.get("id")
                et = ep.get("t", "")
                sc = f'S{ep.get("s","?")} E{ep.get("ep","?")}'
                rt = ep.get("time", "")
                c = tk.Frame(shelf, bg=CARD, cursor="hand2", padx=12, pady=10)
                c.pack(side="left", fill="y", padx=(0, 12))
                tk.Label(c, text=f"{sc}  •  {rt}".strip(" •"),
                         bg=CARD, fg=ACCENT,
                         font=("Segoe UI", 9, "bold")).pack(anchor="w")
                tk.Label(c, text=et[:40], bg=CARD, fg=TEXT, width=22,
                         anchor="w", font=("Segoe UI", 10)).pack(anchor="w")
                for w in c.winfo_children():
                    w.bind("<Button-1>", lambda e, i=eid: self.play_target(i))
                c.bind("<Enter>", lambda e, cc=c: cc.config(bg=CARD_HOVER))
                c.bind("<Leave>", lambda e, cc=c: cc.config(bg=CARD))

        back = tk.Button(detail, text="← back", bg=CARD, fg=TEXT, relief="flat",
                         font=("Segoe UI", 10), cursor="hand2",
                         command=self._back_to_search)
        back.pack(anchor="w", pady=(18, 4))
        self.set_status(f'{meta.get("title")} — {len(epl)} episodes')

    def _back_to_search(self):
        self.detail.pack_forget()
        self.grid_canvas.pack(fill="both", expand=True, padx=24)
        q = self.box.get().strip()
        if q and q != "search…":
            self.do_search()

    # -- play ----------------------------------------------------------

    def play_target(self, post_id):
        self.set_status(f"resolving {post_id}… (CDN paces, give it a bit)")
        threading.Thread(target=self._play_work, args=(str(post_id),),
                         daemon=True).start()

    def _play_work(self, post_id):
        rc = self.p.play(post_id)
        self.root.after(0, lambda: self.set_status(
            "mpv exited" if rc == 0 else f"mpv exit {rc}"))

    def run(self):
        self.root.mainloop()


def _after_row(shows, x):
    return x + POSTER_W + 16 <= 1280


def run(player):
    OTTApp(player).run()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from nmplayer import Player
    run(Player())
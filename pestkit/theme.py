"""The look of every window: a palette per art style, plus a few hand-drawn widgets Tk doesn't have
(rounded buttons, toggle switches, tabs, rounded bars). Stdlib Tkinter only."""

import os
import tkinter as tk

from .core import IS_WIN, pets_dir

THEMES = {
    # cozy cream for pixel art
    "pixel": dict(name="Cozy", bg="#f7f1e6", card="#fffdf8", card2="#f1e8d8", line="#e6dac5", ink="#2b2430",
                  muted="#8b8091", accent="#e2763f", accent_ink="#ffffff", accent2="#4f9a6a", soft="#fbe3d3",
                  food="#e8a33c", water="#4f9be0", energy="#69c26b", heart="#d9506e", track="#ece2d0",
                  danger="#c94a4a", shadow="#e9dfcd"),
    # soft sage and clay for painted
    "painted": dict(name="Warm", bg="#f1efe7", card="#fdfcf8", card2="#e9e6da", line="#dcd8c8", ink="#2c2a26",
                    muted="#878274", accent="#b8643d", accent_ink="#ffffff", accent2="#6d8f5b", soft="#f2dfd3",
                    food="#d99a45", water="#5b93c9", energy="#79a85f", heart="#c4546a", track="#e3dfd2",
                    danger="#b84a3e", shadow="#e0dccd"),
    # night city for cyberpunk
    "cyber": dict(name="Neon", bg="#100f1a", card="#1a1828", card2="#232036", line="#2f2b48", ink="#ece9ff",
                  muted="#8e89b5", accent="#ff3ea5", accent_ink="#12101c", accent2="#2de2e6", soft="#3a1a35",
                  food="#ffb347", water="#2de2e6", energy="#7cff6b", heart="#ff3ea5", track="#2a2740",
                  danger="#ff5370", shadow="#0a0912"),
}


for _k, _t in THEMES.items():
    _t["dark"] = _k == "cyber"

# The same three looks after dark (Pest Den, dialogs, menus, speech bubbles). Neon is always dark.
DARK_THEMES = {
    "pixel": dict(name="Cozy", dark=True, bg="#1c1a20", card="#25222a", card2="#302c36", line="#3a3541",
                  ink="#f4ede3", muted="#a59cab", accent="#ef8a55", accent_ink="#1c1a20", accent2="#6fbf8a",
                  soft="#4a3127", food="#f0b04d", water="#62acee", energy="#7bd27c", heart="#ec6784",
                  track="#38333f", danger="#ee6b6b", shadow="#121015"),
    "painted": dict(name="Warm", dark=True, bg="#1a1b18", card="#232420", card2="#2d2e29", line="#393a33",
                    ink="#eeebe1", muted="#a19d8f", accent="#d9845a", accent_ink="#1a1b18", accent2="#93b57f",
                    soft="#45302a", food="#e6aa58", water="#73a7da", energy="#8fbe75", heart="#e0718a",
                    track="#34352f", danger="#e06a5c", shadow="#111210"),
}

# "auto" follows Windows' own light/dark app setting; "light" or "dark" pins it. Set by apply_appearance().
APPEARANCE = {"mode": "auto", "dark": False}


def system_dark():
    """Is Windows set to dark mode for apps? (Settings > Personalisation > Colours.)"""
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def apply_appearance(mode):
    """Returns True if light/dark actually changed."""
    dark = system_dark() if mode == "auto" else mode == "dark"
    changed = dark != APPEARANCE["dark"]
    APPEARANCE.update(mode=mode, dark=dark)
    return changed


def theme_for(style):
    if APPEARANCE["dark"] and style in DARK_THEMES:
        return DARK_THEMES[style]
    return THEMES.get(style, THEMES["pixel"])


def shade(hexcol, amt):
    """Lighten (amt > 0) or darken (amt < 0) a #rrggbb colour."""
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    if amt >= 0:
        r, g, b = (int(c + (255 - c) * amt) for c in (r, g, b))
    else:
        r, g, b = (int(c * (1 + amt)) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def font(size=10, weight="normal"):
    fam = ("Segoe UI Variable Text" if IS_WIN else "TkDefaultFont")
    if weight == "bold":
        return (fam, size, "bold")
    return (fam, size)


def title_font(size=16):
    return ("Segoe UI Variable Display" if IS_WIN else "TkDefaultFont", size, "bold")


def round_rect(cv, x0, y0, x1, y1, r, **kw):
    """A rounded rectangle on a Canvas (a smoothed polygon)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=12, **kw)


def bar(cv, x, y, w, h, frac, colour, track):
    """A rounded progress bar."""
    round_rect(cv, x, y, x + w, y + h, h / 2, fill=track, outline="")
    frac = max(0.0, min(1.0, frac))
    if frac > 0.02:
        round_rect(cv, x, y, x + max(h, w * frac), y + h, h / 2, fill=colour, outline="")


class Pill(tk.Canvas):
    """A rounded button. kind: "primary" (accent), "soft" or "ghost"."""

    def __init__(self, parent, T, text, command=None, kind="soft", width=None, small=False, bg=None, big=False):
        self.T, self.text, self.command, self.kind = T, text, command, kind
        self.f = font(9 if small else (12 if big else 10), "bold")
        probe = tk.Label(parent, text=text, font=self.f)
        tw = probe.winfo_reqwidth() - 4
        probe.destroy()
        self.bw = width or tw + (22 if small else 30)
        self.bh = 26 if small else (42 if big else 32)
        super().__init__(parent, width=self.bw, height=self.bh, bg=bg or T["card"], highlightthickness=0, bd=0,
                         cursor="hand2")
        self.hover = False
        self.enabled = True
        self.draw()
        self.bind("<Enter>", lambda e: self.set_hover(True))
        self.bind("<Leave>", lambda e: self.set_hover(False))
        self.bind("<ButtonRelease-1>", self.click)

    def colours(self):
        T = self.T
        if not self.enabled:
            return T["card2"], T["muted"], ""
        if self.kind == "primary":
            if self.hover:                      # a touch darker (light themes) or lighter (dark themes) on hover
                return T.get("accent_hover") or shade(T["accent"], 0.18 if T.get("dark") else -0.16), \
                    T["accent_ink"], ""
            return T["accent"], T["accent_ink"], ""
        if self.kind == "ghost":
            return (T["card2"] if self.hover else self.cget("bg")), T["ink"], T["line"]
        return (T["line"] if self.hover else T["card2"]), T["ink"], ""

    def draw(self):
        self.delete("all")
        fill, ink, outline = self.colours()
        round_rect(self, 1, 1, self.bw - 1, self.bh - 1, self.bh / 2, fill=fill, outline=outline or fill)
        self.create_text(self.bw / 2, self.bh / 2, text=self.text, fill=ink, font=self.f)

    def set_hover(self, on):
        self.hover = on
        self.draw()

    def set_text(self, text):
        self.text = text
        self.draw()

    def set_enabled(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "arrow")
        self.draw()

    def click(self, e):
        if self.enabled and self.command and 0 <= e.x <= self.bw and 0 <= e.y <= self.bh:
            self.command()


class Toggle(tk.Frame):
    """A switch with a label; drives a BooleanVar and calls on_change(value)."""

    def __init__(self, parent, T, text, var, on_change=None, sub=None, bg=None):
        bg = bg or T["card"]
        super().__init__(parent, bg=bg)
        self.T, self.var, self.on_change = T, var, on_change
        self.sw = tk.Canvas(self, width=38, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        self.sw.pack(side="left", anchor="n", pady=2)
        txt = tk.Frame(self, bg=bg)
        txt.pack(side="left", fill="x", expand=True, padx=(10, 0))
        lab = tk.Label(txt, text=text, bg=bg, fg=T["ink"], font=font(10), anchor="w", justify="left",
                       wraplength=330, cursor="hand2")
        lab.pack(fill="x")
        if sub:
            tk.Label(txt, text=sub, bg=bg, fg=T["muted"], font=font(8), anchor="w", justify="left",
                     wraplength=330).pack(fill="x")
        for w in (self.sw, lab):
            w.bind("<ButtonRelease-1>", self.flip)
        self.draw()

    def draw(self):
        T, cv = self.T, self.sw
        cv.delete("all")
        on = bool(self.var.get())
        round_rect(cv, 1, 2, 37, 20, 9, fill=T["accent"] if on else T["track"], outline="")
        x = 28 if on else 10
        cv.create_oval(x - 7, 4, x + 7, 18, fill="#ffffff" if T["name"] != "Neon" or not on else T["accent_ink"],
                       outline="")

    def flip(self, e=None):
        self.var.set(not bool(self.var.get()))
        self.draw()
        if self.on_change:
            self.on_change(bool(self.var.get()))


class Tabs(tk.Frame):
    """A row of text tabs with an accent underline."""

    def __init__(self, parent, T, names, on_select, bg=None):
        bg = bg or T["bg"]
        super().__init__(parent, bg=bg)
        self.T, self.on_select, self.items = T, on_select, {}
        self.current = None
        for key, label in names:
            f = tk.Frame(self, bg=bg, cursor="hand2")
            f.pack(side="left", padx=(0, 18))
            lab = tk.Label(f, text=label, bg=bg, fg=T["muted"], font=font(11, "bold"), cursor="hand2")
            lab.pack()
            line = tk.Frame(f, bg=bg, height=3)
            line.pack(fill="x", pady=(3, 0))
            for w in (f, lab):
                w.bind("<ButtonRelease-1>", lambda e, k=key: self.select(k))
            self.items[key] = (lab, line)

    def select(self, key, notify=True):
        self.current = key
        for k, (lab, line) in self.items.items():
            on = k == key
            lab.configure(fg=self.T["ink"] if on else self.T["muted"])
            line.configure(bg=self.T["accent"] if on else self.cget("bg"))
        if notify:
            self.on_select(key)


def card(parent, T, padx=14, pady=12, bg=None):
    """A flat card with a hairline border."""
    return tk.Frame(parent, bg=bg or T["card"], padx=padx, pady=pady, highlightthickness=1,
                    highlightbackground=T["line"], highlightcolor=T["line"])


def label(parent, T, text, size=10, weight="normal", muted=False, bg=None, **kw):
    return tk.Label(parent, text=text, bg=bg or parent.cget("bg"), fg=T["muted"] if muted else T["ink"],
                    font=font(size, weight), **kw)


def style_window(w, T, title):
    w.title(title)
    w.configure(bg=T["bg"])
    try:
        ico = os.path.join(pets_dir(), "_trashcan", "app.ico")
        if IS_WIN and os.path.exists(ico):
            w.iconbitmap(ico)
    except tk.TclError:
        pass
    dark_titlebar(w, T.get("dark", False))


def dark_titlebar(w, on):
    """Windows 10/11: match the title bar to a dark theme."""
    if not IS_WIN:
        return
    try:
        import ctypes
        w.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
        val = ctypes.c_int(1 if on else 0)
        for attr in (20, 19):                 # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:
        pass


class SlimScroll(tk.Canvas):
    """A thin rounded scrollbar in the theme's colours (Tk's own is a grey Windows 95 bar)."""

    W = 10

    def __init__(self, parent, T, yview, bg):
        super().__init__(parent, width=self.W, bg=bg, highlightthickness=0, bd=0)
        self.T, self.yview, self.lo, self.hi = T, yview, 0.0, 1.0
        self.hover = False
        self.grab = None
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "grab", None))

    def set(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self.draw()

    def _hover(self, on):
        self.hover = on
        self.draw()

    def draw(self):
        self.delete("all")
        h = self.winfo_height()
        if h < 4 or self.hi - self.lo >= 1.0:
            return
        y0, y1 = 2 + self.lo * (h - 4), 2 + self.hi * (h - 4)
        y1 = max(y1, y0 + 24)
        w = self.W - 2 if self.hover or self.grab else self.W - 4
        x0 = (self.W - w) / 2
        col = self.T["muted"] if self.hover or self.grab else self.T["line"]
        round_rect(self, x0, y0, x0 + w, y1, w / 2, fill=col, outline="")

    def _press(self, e):
        h = max(1, self.winfo_height() - 4)
        f = (e.y - 2) / h
        if self.lo <= f <= self.hi:
            self.grab = (e.y, self.lo)
        else:                                       # click the track: jump there
            self.yview("moveto", max(0.0, f - (self.hi - self.lo) / 2))
        self.draw()

    def _drag(self, e):
        if self.grab:
            h = max(1, self.winfo_height() - 4)
            self.yview("moveto", max(0.0, self.grab[1] + (e.y - self.grab[0]) / h))


class ScrollArea(tk.Frame):
    """A vertically scrolling area; put content in .inner. The mouse wheel works while the pointer is over it."""

    def __init__(self, parent, T, bg=None):
        bg = bg or T["bg"]
        super().__init__(parent, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = SlimScroll(self, T, self.cv.yview, bg=bg)
        self.inner = tk.Frame(self.cv, bg=bg)
        self.win = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._resized)
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self.win, width=e.width))
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        self.bind("<Enter>", lambda e: self._wheel(True))
        self.bind("<Leave>", lambda e: self._wheel(False))

    def _resized(self, e=None):
        self.cv.configure(scrollregion=self.cv.bbox("all"))
        need = self.inner.winfo_reqheight() > self.cv.winfo_height() > 1
        if need and not self.sb.winfo_ismapped():
            self.sb.pack(side="right", fill="y")
        elif not need and self.sb.winfo_ismapped():
            self.sb.pack_forget()

    def _wheel(self, on):
        if on:
            self.bind_all("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / 120), "units"))
            self.bind_all("<Button-4>", lambda e: self.cv.yview_scroll(-2, "units"))
            self.bind_all("<Button-5>", lambda e: self.cv.yview_scroll(2, "units"))
        else:
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.unbind_all(ev)


class Segmented(tk.Frame):
    """A row of mutually exclusive pills (like radio buttons)."""

    def __init__(self, parent, T, options, var, on_change=None, bg=None):
        bg = bg or T["card"]
        super().__init__(parent, bg=bg)
        self.T, self.var, self.on_change, self.pills = T, var, on_change, {}
        for val, lab in options:
            p = Pill(self, T, lab, command=lambda v=val: self.pick(v), small=True, bg=bg)
            p.pack(side="left", padx=(0, 6))
            self.pills[val] = p
        self.draw()

    def draw(self):
        for val, p in self.pills.items():
            p.kind = "primary" if self.var.get() == val else "ghost"
            p.draw()

    def pick(self, val):
        self.var.set(val)
        self.draw()
        if self.on_change:
            self.on_change(val)


def dialog(app, title):
    """A small themed window that stays on top (About, first run, weather location)."""
    T = theme_for(app.settings["style"])
    w = tk.Toplevel(app.root)
    style_window(w, T, title)
    w.configure(padx=22, pady=18)
    w.resizable(False, False)
    try:
        w.attributes("-topmost", True)
    except tk.TclError:
        pass
    w.T = T
    return w


def center(win):
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = max(20, (win.winfo_screenheight() - h) // 3)
    win.geometry(f"+{x}+{y}")


def entry(parent, T, width=30, bg=None):
    """A flat text box on a soft rounded-looking field. Returns (frame, Entry)."""
    box = tk.Frame(parent, bg=T["card2"], padx=10, pady=6)
    e = tk.Entry(box, width=width, font=font(10), relief="flat", bg=T["card2"], fg=T["ink"],
                 insertbackground=T["ink"], highlightthickness=0, bd=0)
    e.pack(fill="x")
    return box, e


# Speech bubbles and the timer badge sit on the desktop, so they follow the art style too (read live).
BUBBLE_STYLES = {
    "pixel": {"fill": "#fffdf6", "edge": "#231f26", "text": "#231f26"},
    "painted": {"fill": "#fdf9f1", "edge": "#3a332d", "text": "#2c2a26"},
    "cyber": {"fill": "#15131f", "edge": "#ff3ea5", "text": "#ece9ff"},
}
DARK_BUBBLES = {
    "pixel": {"fill": "#25222a", "edge": "#f4ede3", "text": "#f4ede3"},
    "painted": {"fill": "#262722", "edge": "#d9d4c4", "text": "#eeebe1"},
}
BUBBLE = dict(BUBBLE_STYLES["pixel"])


def apply_bubble_style(style):
    src = DARK_BUBBLES if APPEARANCE["dark"] and style in DARK_BUBBLES else BUBBLE_STYLES
    BUBBLE.update(src.get(style, BUBBLE_STYLES["pixel"]))


class Slider(tk.Frame):
    """A rounded slider with a label and a live value. Calls on_change(value) when you let go."""

    def __init__(self, parent, T, text, lo, hi, value, fmt=lambda v: f"{v:.0f}", on_change=None, step=None,
                 width=260, bg=None, ends=None):
        bg = bg or T["card"]
        super().__init__(parent, bg=bg)
        self.T, self.lo, self.hi, self.fmt, self.on_change, self.step = T, lo, hi, fmt, on_change, step
        self.value = value
        self.enabled = True
        top = tk.Frame(self, bg=bg)
        top.pack(fill="x")
        tk.Label(top, text=text, bg=bg, fg=T["ink"], font=font(10)).pack(side="left")
        self.val = tk.Label(top, text=fmt(value), bg=bg, fg=T["muted"], font=font(9, "bold"))
        self.val.pack(side="right")
        self.W, self.H = width, 22
        self.cv = tk.Canvas(self, width=width, height=self.H, bg=bg, highlightthickness=0, cursor="hand2")
        self.cv.pack(fill="x", pady=(2, 0))
        if ends:
            row = tk.Frame(self, bg=bg)
            row.pack(fill="x")
            tk.Label(row, text=ends[0], bg=bg, fg=T["muted"], font=font(8)).pack(side="left")
            tk.Label(row, text=ends[1], bg=bg, fg=T["muted"], font=font(8)).pack(side="right")
        self.cv.bind("<Configure>", lambda e: self.draw())
        self.cv.bind("<ButtonPress-1>", self.drag)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.draw()

    def frac(self):
        return (self.value - self.lo) / (self.hi - self.lo)

    def draw(self):
        T, cv = self.T, self.cv
        cv.delete("all")
        w = max(cv.winfo_width(), 40)
        x0, x1, y = 9, w - 9, self.H / 2
        round_rect(cv, x0, y - 3, x1, y + 3, 3, fill=T["track"], outline="")
        kx = x0 + (x1 - x0) * self.frac()
        if self.enabled:
            round_rect(cv, x0, y - 3, max(x0 + 6, kx), y + 3, 3, fill=T["accent"], outline="")
        cv.create_oval(kx - 8, y - 8, kx + 8, y + 8, fill=T["card"], outline=T["accent"] if self.enabled else
                       T["muted"], width=2)

    def set_enabled(self, on):
        self.enabled = on
        self.draw()

    def drag(self, e):
        if not self.enabled:
            return
        w = max(self.cv.winfo_width(), 40)
        f = max(0.0, min(1.0, (e.x - 9) / (w - 18)))
        v = self.lo + f * (self.hi - self.lo)
        if self.step:
            v = round(v / self.step) * self.step
        self.value = v
        self.val.configure(text=self.fmt(v))
        self.draw()

    def release(self, e):
        if self.enabled:
            self.drag(e)
            if self.on_change:
                self.on_change(self.value)

"""A themed popup menu that looks like the rest of the app (Tk's own menus are grey Win32 menus).

It takes the same calls as tk.Menu -- add_command, add_checkbutton, add_radiobutton, add_cascade, add_separator,
insert_command, insert_separator, tk_popup, grab_release, destroy -- plus add_header and add_label for little
titles. Keyboard: arrows, Enter, Esc. It closes when you click anywhere else."""

import tkinter as tk

from .core import IS_WIN
from .theme import font, round_rect, theme_for

if IS_WIN:
    import ctypes
    _user32 = ctypes.windll.user32
    _dwm = ctypes.windll.dwmapi


ROW, SEP, LABEL, HEAD = 30, 9, 24, 44
PADX, GUTTER, RIGHT = 6, 30, 30
MIN_W, MAX_W = 190, 420


class Menu:
    def __init__(self, master, tearoff=0, app=None, **kw):
        self.parent = master if isinstance(master, Menu) else None
        self.root = self.parent.root if self.parent else master.winfo_toplevel()
        self.app = app or (self.parent.app if self.parent else None)
        self.items = []
        self.win = None
        self.cv = None
        self.active = -1
        self.sub = None              # the open submenu (a Menu), if any
        self.hover_job = None
        self.watch_job = None
        self.had_focus = False
        self.rows = []               # (y0, y1, index)

    # ---- building (tk.Menu-compatible)
    def _add(self, kind, idx=None, **kw):
        it = dict(kind=kind, label=kw.get("label", ""), command=kw.get("command"), variable=kw.get("variable"),
                  value=kw.get("value", True), menu=kw.get("menu"), state=kw.get("state", "normal"),
                  sub=kw.get("sub"))
        if idx is None:
            self.items.append(it)
        else:
            self.items.insert(idx, it)

    def add_command(self, **kw):
        self._add("command", **kw)

    def add_checkbutton(self, **kw):
        self._add("check", **kw)

    def add_radiobutton(self, **kw):
        self._add("radio", **kw)

    def add_cascade(self, **kw):
        self._add("cascade", **kw)

    def add_separator(self):
        if self.items and self.items[-1]["kind"] != "sep":
            self._add("sep")

    def add_header(self, label, sub=None):
        """A bold title row (a pest's name, say) with an optional muted line under it."""
        self._add("head", label=label, sub=sub)

    def add_label(self, label):
        """A small muted section title inside a menu."""
        self._add("label", label=label)

    def insert_command(self, idx, **kw):
        self._add("command", idx, **kw)

    def insert_separator(self, idx):
        self._add("sep", idx)

    def entry_labels(self):
        return [it["label"] for it in self.items if it["kind"] not in ("sep",)]

    # ---- showing
    def theme(self):
        style = self.app.settings["style"] if self.app else "pixel"
        return theme_for(style)

    def tk_popup(self, x, y, beside=None):
        """Show at (x, y) on screen. beside=(x0, y0, x1, y1): a parent row to open next to (submenus)."""
        self.close()
        while self.items and self.items[-1]["kind"] == "sep":
            self.items.pop()
        T = self.T = self.theme()
        self.f = font(10)
        self.fb = font(10, "bold")
        self.fs = font(8, "bold")
        w = self.win = tk.Toplevel(self.root)
        w.title("Desktop Pests menu")
        w.overrideredirect(True)
        w.configure(bg=T["line"])
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        width, height = self.measure()
        cv = self.cv = tk.Canvas(w, width=width, height=height, bg=T["card"], highlightthickness=0, bd=0)
        cv.pack(padx=1, pady=1)
        self.W, self.H = width, height
        self.draw()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        try:                                      # the monitor the pointer is on, if the app knows its areas
            from .core import work_area_at
            a = work_area_at(self.root, x, y)
        except Exception:
            a = (0, 0, sw, sh)
        fw, fh = width + 2, height + 2
        if beside:
            bx0, by0, bx1, by1 = beside
            x = bx1 - 2 if bx1 + fw <= a[2] else bx0 - fw + 2
            y = by0 - 5
        else:
            if x + fw > a[2]:
                x = x - fw
            if y + fh > a[3]:
                y = max(a[1], y - fh) if y - fh >= a[1] else a[3] - fh
        x = max(a[0], min(x, a[2] - fw))
        y = max(a[1], min(y, a[3] - fh))
        w.geometry(f"{fw}x{fh}+{int(x)}+{int(y)}")
        cv.bind("<Motion>", self._motion)
        cv.bind("<Leave>", self._leave)
        cv.bind("<ButtonRelease-1>", self._click)
        cv.bind("<ButtonRelease-3>", self._click)
        for key, fn in (("<Up>", lambda e: self.top().key(-1)), ("<Down>", lambda e: self.top().key(1)),
                        ("<Return>", lambda e: self.top().key_enter()), ("<space>", lambda e: self.top().key_enter()),
                        ("<Right>", lambda e: self.top().key_right()), ("<Left>", lambda e: self.top().key_left()),
                        ("<Escape>", lambda e: self.top().key_left(esc=True))):
            w.bind(key, fn)
        w.update_idletasks()
        if IS_WIN:
            try:
                hwnd = int(w.wm_frame(), 16)
                pref = ctypes.c_int(2)                # DWMWCP_ROUND: Windows 11 rounds the corners (and shadows)
                _dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
            except Exception:
                pass
        if self.parent is None:
            self.grab_focus()
            self.watch_job = self.root.after(150, self.watch)

    def grab_focus(self):
        try:
            if IS_WIN:
                _user32.SetForegroundWindow(int(self.win.wm_frame(), 16))
            self.win.focus_force()
        except (tk.TclError, OSError, ValueError):
            pass

    def top(self):
        """The deepest open submenu: where the keyboard goes."""
        m = self
        while m.sub is not None and m.sub.win is not None:
            m = m.sub
        return m

    def chain(self):
        out, m = [], self
        while m is not None and m.win is not None:
            out.append(m)
            m = m.sub
        return out

    def watch(self):
        """Close when the user goes elsewhere: our menu lost the focus, or a mouse button went down outside it."""
        self.watch_job = None
        if self.win is None:
            return
        mine = [m.win for m in self.chain()]
        focused = False
        try:
            f = self.root.focus_get()
            focused = f is not None and f.winfo_toplevel() in mine
        except (tk.TclError, KeyError):
            pass
        if IS_WIN:
            try:
                fg = _user32.GetForegroundWindow()
                focused = any(int(m.wm_frame(), 16) == fg for m in mine)
            except (OSError, ValueError, tk.TclError):
                pass
        self.had_focus = self.had_focus or focused
        outside_click = False
        if IS_WIN:                                # a mouse button held down while the pointer isn't over the menu
            try:
                down = any(_user32.GetAsyncKeyState(b) & 0x8000 for b in (0x01, 0x02, 0x04))
                if down:
                    px, py = self.root.winfo_pointerxy()
                    outside_click = not any(
                        m.winfo_rootx() <= px < m.winfo_rootx() + m.winfo_width()
                        and m.winfo_rooty() <= py < m.winfo_rooty() + m.winfo_height() for m in mine)
            except (OSError, tk.TclError):
                pass
        if outside_click or (self.had_focus and not focused):
            self.close()
            return
        self.watch_job = self.root.after(100, self.watch)

    def measure(self):
        probe = tk.Label(self.root)
        width = MIN_W
        height = 6
        for it in self.items:
            k = it["kind"]
            if k == "sep":
                height += SEP
                continue
            fnt = self.fb if k == "head" else (self.fs if k == "label" else self.f)
            probe.configure(text=it["label"], font=fnt)
            tw = probe.winfo_reqwidth()
            width = max(width, min(MAX_W, tw + GUTTER + RIGHT + PADX * 2))
            if k == "head" and it.get("sub"):
                probe.configure(text=it["sub"], font=font(9))
                width = max(width, min(MAX_W, probe.winfo_reqwidth() + GUTTER + RIGHT))
            height += HEAD if k == "head" and it.get("sub") else (LABEL if k == "label" else ROW)
        probe.destroy()
        return width, height + 6

    def draw(self):
        T, cv = self.T, self.cv
        cv.delete("all")
        y = 6
        self.rows = []
        for i, it in enumerate(self.items):
            k = it["kind"]
            if k == "sep":
                cv.create_line(PADX + 8, y + SEP // 2, self.W - PADX - 8, y + SEP // 2, fill=T["line"])
                y += SEP
                continue
            h = HEAD if k == "head" and it.get("sub") else (LABEL if k == "label" else ROW)
            self.rows.append((y, y + h, i))
            enabled = it["state"] != "disabled" and k not in ("head", "label")
            if i == self.active and enabled:
                round_rect(cv, PADX, y + 1, self.W - PADX, y + h - 1, 7, fill=T["soft"] if not T.get("dark")
                           else T["card2"], outline="")
            ink = T["ink"] if enabled or k == "head" else T["muted"]
            if k == "head":
                cv.create_text(PADX + 12, y + (13 if it.get("sub") else h / 2), text=it["label"], anchor="w",
                               font=font(11, "bold"), fill=T["ink"])
                if it.get("sub"):
                    cv.create_text(PADX + 12, y + 31, text=it["sub"], anchor="w", font=font(9), fill=T["muted"])
            elif k == "label":
                cv.create_text(PADX + 12, y + h / 2 + 2, text=it["label"].upper(), anchor="w", font=self.fs,
                               fill=T["muted"])
            else:
                cv.create_text(PADX + GUTTER, y + h / 2, text=it["label"], anchor="w", font=self.f, fill=ink)
                on = self.is_on(it)
                cx, cy = PADX + 15, y + h / 2
                if k == "check" and on:
                    cv.create_line(cx - 5, cy, cx - 1, cy + 4, cx + 6, cy - 4, fill=T["accent"], width=2,
                                   capstyle="round", joinstyle="round")
                elif k == "radio" and on:
                    cv.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=T["accent"], outline="")
                elif k == "radio":
                    cv.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, outline=T["line"], width=1.5)
                if k == "cascade":
                    ax = self.W - PADX - 14
                    cv.create_line(ax - 3, cy - 4, ax + 1, cy, ax - 3, cy + 4, fill=ink, width=1.6,
                                   capstyle="round", joinstyle="round")
            y += h

    def is_on(self, it):
        v = it["variable"]
        if v is None:
            return False
        try:
            if it["kind"] == "check":
                return bool(v.get())
            return v.get() == it["value"]
        except tk.TclError:
            return False

    def row_at(self, y):
        for y0, y1, i in self.rows:
            if y0 <= y < y1:
                return i
        return -1

    def selectable(self, i):
        it = self.items[i]
        return it["kind"] not in ("sep", "head", "label") and it["state"] != "disabled"

    # ---- mouse
    def _motion(self, e):
        i = self.row_at(e.y)
        if i != self.active:
            self.set_active(i if i >= 0 and self.selectable(i) else -1)
            if self.hover_job:
                self.root.after_cancel(self.hover_job)
            self.hover_job = self.root.after(160, self.hover_open)

    def _leave(self, e):
        if self.sub is None or self.sub.win is None:
            self.set_active(-1)

    def hover_open(self):
        self.hover_job = None
        if self.win is None:
            return
        i = self.active
        if i >= 0 and self.items[i]["kind"] == "cascade":
            if self.sub is not self.items[i]["menu"] or self.sub.win is None:
                self.open_sub(i)
        elif self.sub is not None:
            self.sub.close()
            self.sub = None

    def _click(self, e):
        i = self.row_at(e.y)
        if i >= 0 and self.selectable(i):
            self.activate(i)

    def set_active(self, i):
        if i != self.active:
            self.active = i
            self.draw()

    def open_sub(self, i, keyboard=False):
        if self.sub is not None:
            self.sub.close()
        m = self.items[i]["menu"]
        m.parent, m.root, m.app = self, self.root, self.app
        y0, y1, _ = next(r for r in self.rows if r[2] == i)
        bx, by = self.win.winfo_rootx(), self.win.winfo_rooty()
        self.sub = m
        m.tk_popup(bx, by + y0, beside=(bx, by + y0, bx + self.W, by + y1))
        if keyboard:
            m.key(1)

    def activate(self, i):
        it = self.items[i]
        k = it["kind"]
        if k == "cascade":
            self.open_sub(i)
            return
        v = it["variable"]
        if v is not None:
            try:
                if k == "check":
                    v.set(not bool(v.get()))
                elif k == "radio":
                    v.set(it["value"])
            except tk.TclError:
                pass
        cmd = it["command"]
        self.root_menu().close()
        if cmd:
            self.root.after_idle(cmd)

    def root_menu(self):
        m = self
        while m.parent is not None:
            m = m.parent
        return m

    # ---- keyboard
    def key(self, step):
        n = len(self.items)
        i = self.active
        for _ in range(n):
            i = (i + step) % n if i >= 0 else (0 if step > 0 else n - 1)
            if self.selectable(i):
                self.set_active(i)
                return

    def key_enter(self):
        if self.active >= 0:
            self.activate(self.active)
            if self.items[self.active]["kind"] == "cascade" and self.sub is not None:
                self.sub.key(1)

    def key_right(self):
        if self.active >= 0 and self.items[self.active]["kind"] == "cascade":
            self.open_sub(self.active, keyboard=True)

    def key_left(self, esc=False):
        if self.parent is not None:
            p = self.parent
            self.close()
            p.sub = None
        elif esc:
            self.close()

    # ---- closing
    def close(self):
        if self.sub is not None:
            self.sub.close()
            self.sub = None
        for job in (self.hover_job, self.watch_job):
            if job:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        self.hover_job = self.watch_job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None
        self.active = -1
        self.had_focus = False

    unpost = close

    def destroy(self):
        self.close()

    def grab_release(self):
        pass

    def is_open(self):
        return self.win is not None

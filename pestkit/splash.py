"""The splash screen: the logo, "Release the Pests" and "Cancel". Nothing else appears until you choose."""

import os
import tkinter as tk

from .core import APP_NAME, IS_WIN, VERSION, pets_dir, save_settings
from .theme import Pill, Toggle, font, theme_for

if IS_WIN:
    import ctypes
    _user32 = ctypes.windll.user32


class Splash:
    W = 560

    def __init__(self, app, on_release, on_cancel):
        self.app, self.on_release, self.on_cancel = app, on_release, on_cancel
        self.done = False
        s = app.settings
        style = s["style"]
        T = self.T = theme_for(style)
        mode = "dark" if T.get("dark") else "light"
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.title(APP_NAME)
        w.overrideredirect(True)
        w.configure(bg=T["line"])
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        body = tk.Frame(w, bg=T["card"], padx=24, pady=24)
        body.pack(padx=1, pady=1)
        self.img = None
        for name in (f"splash_{style}_{mode}.png", f"splash_{style}_light.png", "splash_pixel_light.png"):
            path = os.path.join(pets_dir(), "_brand", name)
            if os.path.exists(path):
                try:
                    self.img = tk.PhotoImage(file=path)
                    break
                except tk.TclError:
                    pass
        if self.img is not None:
            art = tk.Label(body, image=self.img, bg=T["card"], bd=0)
        else:                                     # no art (shouldn't happen): just the name
            art = tk.Label(body, text=APP_NAME, font=font(26, "bold"), bg=T["card"], fg=T["ink"])
        art.pack()
        tk.Label(body, text="Little critters that live on your taskbar. Cute, and a tiny bit useful.",
                 font=font(10), bg=T["card"], fg=T["muted"]).pack(pady=(4, 18))
        row = tk.Frame(body, bg=T["card"])
        row.pack()
        self.go = Pill(row, T, "Release the Pests", self.release, kind="primary", width=230, big=True)
        self.go.pack(side="left", padx=(0, 10))
        Pill(row, T, "Cancel", self.cancel, kind="ghost", width=120, big=True).pack(side="left")
        foot = tk.Frame(body, bg=T["card"])
        foot.pack(fill="x", pady=(20, 0))
        self.show_next = tk.BooleanVar(value=bool(s.get("splash", True)))
        Toggle(foot, T, "Show this when Desktop Pests starts", self.show_next).pack(side="left")
        tk.Label(foot, text=f"v{VERSION}  ·  FUZZLAB Interactive", font=font(8), bg=T["card"],
                 fg=T["muted"]).pack(side="right")
        for wid in (w, body, art):                # drag the card anywhere
            wid.bind("<ButtonPress-1>", self._press)
            wid.bind("<B1-Motion>", self._drag)
        w.bind("<Return>", lambda e: self.release())
        w.bind("<Escape>", lambda e: self.cancel())
        w.update_idletasks()
        sw, sh = w.winfo_reqwidth(), w.winfo_reqheight()
        a = app.primary
        x = a[0] + (a[2] - a[0] - sw) // 2
        y = a[1] + max(20, (a[3] - a[1] - sh) * 2 // 5)
        w.geometry(f"{sw}x{sh}+{x}+{y}")
        self._alpha(0.0)
        w.deiconify()
        self.taskbar_button()
        self.round_corners()
        self.fade(0.0, 1.0, then=self.focus)

    # ---- window niceties
    def taskbar_button(self):
        """A borderless window has no taskbar button; give it one so the splash can't get lost."""
        if not IS_WIN:
            return
        try:
            h = int(self.win.wm_frame(), 16)
            GWL_EXSTYLE, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = -20, 0x00040000, 0x00000080
            st = _user32.GetWindowLongW(h, GWL_EXSTYLE)
            _user32.SetWindowLongW(h, GWL_EXSTYLE, (st | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW)
            self.win.withdraw()
            self.win.deiconify()
        except (OSError, ValueError, tk.TclError):
            pass

    def round_corners(self):
        if not IS_WIN:
            return
        try:
            h = int(self.win.wm_frame(), 16)
            pref = ctypes.c_int(2)                # DWMWCP_ROUND (Windows 11)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except (OSError, ValueError, AttributeError):
            pass

    def focus(self):
        try:
            if IS_WIN:
                _user32.SetForegroundWindow(int(self.win.wm_frame(), 16))
            self.win.focus_force()
        except (tk.TclError, OSError, ValueError):
            pass

    def _alpha(self, a):
        try:
            self.win.attributes("-alpha", a)
        except tk.TclError:
            pass

    def fade(self, a, b, then=None, steps=8):
        def step(i):
            if not self.win.winfo_exists():
                return
            self._alpha(a + (b - a) * i / steps)
            if i < steps:
                self.win.after(18, lambda: step(i + 1))
            elif then:
                then()
        step(0)

    def _press(self, e):
        self.grab = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _drag(self, e):
        gx, gy = getattr(self, "grab", (0, 0))
        self.win.geometry(f"+{e.x_root - gx}+{e.y_root - gy}")

    def lift(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.focus()
        except tk.TclError:
            pass

    # ---- the two choices
    def _finish(self, fn):
        if self.done:
            return
        self.done = True
        s = self.app.settings
        if bool(self.show_next.get()) != bool(s.get("splash", True)):
            s["splash"] = bool(self.show_next.get())
            save_settings(s)

        def gone():
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            fn()
        self.fade(1.0, 0.0, then=gone, steps=6)

    def release(self):
        self._finish(self.on_release)

    def cancel(self):
        self._finish(self.on_cancel)


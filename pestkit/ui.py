"""Settings, tray icon, About and first-run windows."""

import os
import tkinter as tk

from .core import (APP_NAME, AUTHOR, BG, CREDITS, DEFAULTS, INK, IS_WIN, ITCH_URL, MUTED, VERSION, center,
    dialog, log_error, pets_dir, save_settings, settings_path, ui_font)
from .weather import (WEATHER_MODES)
if IS_WIN:
    import ctypes
    from ctypes import wintypes
    from .core import (_user32)


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.win = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        s = self.app.settings
        w = self.win = tk.Toplevel(self.app.root)
        w.title("Desktop Pests -- settings")
        w.resizable(False, False)
        w.configure(bg="#fffdf6", padx=14, pady=10)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.v = {}
        bg = "#fffdf6"

        cols = tk.Frame(w, bg=bg)
        cols.pack(fill="both")
        left = tk.Frame(cols, bg=bg)
        right = tk.Frame(cols, bg=bg)
        left.pack(side="left", fill="y", anchor="n", padx=(0, 8))
        right.pack(side="left", fill="y", anchor="n")
        holder = [left]

        def section(title):
            f = tk.LabelFrame(holder[0], text=title, bg=bg, padx=8, pady=4,
                              font=("Segoe UI", 10, "bold") if IS_WIN else None)
            f.pack(fill="x", pady=4)
            return f

        def check(parent, key, label):
            self.v[key] = tk.BooleanVar(value=bool(s[key]))
            tk.Checkbutton(parent, text=label, variable=self.v[key], bg=bg, activebackground=bg,
                           anchor="w").pack(fill="x")

        def number(parent, key, before, after, lo=1, hi=480):
            row = tk.Frame(parent, bg=bg)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=before, bg=bg).pack(side="left")
            self.v[key] = tk.StringVar(value=str(s[key]))
            tk.Spinbox(row, from_=lo, to=hi, width=5, textvariable=self.v[key]).pack(side="left", padx=4)
            tk.Label(row, text=after, bg=bg).pack(side="left")

        f = section("Pomodoro timer")
        check(f, "pomodoro_enabled", "Enabled")
        number(f, "pomo_work", "Focus for", "minutes")
        number(f, "pomo_short", "Short break", "minutes")
        number(f, "pomo_long", "Long break", "minutes")
        number(f, "pomo_long_every", "Long break after every", "pomodoros", 1, 12)
        check(f, "pomo_auto_breaks", "Start breaks automatically")
        check(f, "pomo_auto_focus", "Start the next focus automatically after a break")
        check(f, "pomo_quiet", "Pests stay quiet while you focus")
        check(f, "pomo_badge", "Show the timer badge")

        f = section("To-do list")
        check(f, "todo_enabled", "Enabled")
        number(f, "todo_nag_minutes", "Nudge me about open tasks every", "min (0 = never)", 0, 480)

        holder[0] = right
        f = section("Hydration reminder")
        check(f, "hydration_enabled", "Enabled")
        number(f, "hydration_minutes", "Every", "minutes")
        check(f, "hydration_on_clock", "Line up with the clock (60 = top of every hour)")

        f = section("Movement reminder")
        check(f, "movement_enabled", "Enabled")
        number(f, "movement_minutes", "Every", "minutes")
        check(f, "movement_on_clock", "Line up with the clock (30 = on the hour and half hour)")

        f = section("General")
        check(f, "calm", "Calm mode (pests move less, only talk when you poke them)")
        check(f, "chatty", "Speech bubbles")
        check(f, "needs", "Needs (pests get hungry, thirsty and tired; feed them from the Pest Den)")
        check(f, "real_trash", "Recycle Bin jokes (reads file names only)")
        check(f, "ground", "Mossy taskbar (moss, grass and mushrooms along the taskbar)")
        check(f, "topmost", "Always on top (in front of every window). Off: they live on the desktop, behind your windows")
        check(f, "decor_behind_icons", "When behind: trash can, moss and weather go behind the desktop icons too")

        f = section("Weather")
        self.wx_choices = [("off", "Off"), ("local", "My location")] + WEATHER_MODES
        labels = [lab for _, lab in self.wx_choices]
        self.wx_label = tk.StringVar(value=dict(self.wx_choices).get(s["weather"], "Off"))
        row = tk.Frame(f, bg=bg)
        row.pack(fill="x")
        tk.Label(row, text="Weather:", bg=bg).pack(side="left")
        tk.OptionMenu(row, self.wx_label, *labels).pack(side="left", padx=4)
        tk.Button(row, text="Set my location...", command=self.app.place_win.open).pack(side="left", padx=4)
        place = s["weather_place"] or "not set"
        tk.Label(f, text=f"My location: {place}", bg=bg, fg="#8a8590").pack(anchor="w")
        check(f, "weather_sky", "Show weather effects across the screen (rain, snow, sunshine, fog...)")
        check(f, "weather_front", "Weather over my windows (with Always on top), not just on the desktop")
        check(f, "weather_windows", "Weather lands on windows: rain drips, snow settles, leaves gather")
        check(f, "weather_battery", "Lighter weather on battery or Energy Saver")
        self.v["style"] = tk.StringVar(value=s["style"])
        row = tk.Frame(f, bg=bg)
        row.pack(fill="x")
        tk.Label(row, text="Art style:", bg=bg).pack(side="left")
        for sid, label in self.app.styles:
            tk.Radiobutton(row, text=label, value=sid, variable=self.v["style"], bg=bg,
                           activebackground=bg).pack(side="left")

        f = section("Monitors")
        self.v["monitors"] = tk.StringVar(value=s["monitors"])
        for val, label in (("primary", "Stay on my main monitor"), ("all", "Roam across all my monitors")):
            tk.Radiobutton(f, text=label, value=val, variable=self.v["monitors"], bg=bg, activebackground=bg,
                           anchor="w").pack(fill="x")
        n = len(self.app.monitors)
        tk.Label(f, text=f"({n} monitor{'s' if n != 1 else ''} detected)", bg=bg, fg="#8a8590").pack(anchor="w")

        btns = tk.Frame(w, bg=bg)
        btns.pack(fill="x", pady=(8, 0))
        tk.Button(btns, text="Save", width=10, command=self.save).pack(side="right")
        tk.Button(btns, text="Cancel", width=10, command=w.destroy).pack(side="right", padx=6)

    def save(self):
        s = self.app.settings
        for key, var in self.v.items():
            val = var.get()
            if isinstance(DEFAULTS.get(key), int) and not isinstance(DEFAULTS.get(key), bool):
                try:
                    val = max(0, min(480, int(float(val))))
                except ValueError:
                    val = s[key]
            s[key] = val
        if hasattr(self, "wx_label"):
            want = {lab: k for k, lab in self.wx_choices}.get(self.wx_label.get(), "off")
            if want == "local" and s["weather_lat"] is None:
                self.app.root.after(100, self.app.place_win.open)
            else:
                if want != s["weather"]:
                    self.app.weather.refresh_now()
                s["weather"] = want
        self.app.settings_changed()
        self.win.destroy()


# ---------------------------------------------------------------- system tray icon (Windows, no extra packages)

if IS_WIN:
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                    ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                    ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]

    _kernel32 = ctypes.windll.kernel32
    _shell32 = ctypes.windll.shell32
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    _user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.DefWindowProcW.restype = LRESULT
    _user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    _user32.RegisterClassW.restype = wintypes.ATOM
    _user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                        wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
                                   ctypes.c_int, wintypes.UINT]
    _user32.LoadImageW.restype = wintypes.HANDLE
    _user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    _user32.RegisterWindowMessageW.restype = wintypes.UINT
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    _shell32.Shell_NotifyIconW.restype = wintypes.BOOL


class Tray:
    """Notification-area icon: click it for the full menu (handy when every pest is hidden or snoozed).
    Tk's event loop already dispatches Windows messages for this thread, so a plain hidden window works."""
    CALLBACK = 0x8000 + 1       # WM_APP + 1

    def __init__(self, app):
        self.app = app
        self.ok = False
        if not IS_WIN:
            return
        try:
            self._proc = WNDPROC(self._wndproc)          # keep a reference or it gets garbage-collected
            hinst = _kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._proc
            wc.hInstance = hinst
            wc.lpszClassName = "DesktopPestsTray"
            _user32.RegisterClassW(ctypes.byref(wc))     # fails harmlessly if already registered
            self.hwnd = _user32.CreateWindowExW(0, "DesktopPestsTray", APP_NAME, 0, 0, 0, 0, 0,
                                                None, None, hinst, None)
            ico = os.path.join(pets_dir(), "_trashcan", "app.ico")
            size = _user32.GetSystemMetrics(49)          # SM_CXSMICON
            self.hicon = _user32.LoadImageW(None, ico, 1, size, size, 0x10)   # IMAGE_ICON, LR_LOADFROMFILE
            self.taskbar_created = _user32.RegisterWindowMessageW("TaskbarCreated")
            self.ok = bool(self.hwnd) and self._notify(0)  # NIM_ADD
        except Exception as e:
            log_error(f"tray: {e}")

    def _data(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = 0x1 | 0x2 | 0x4                     # NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = self.CALLBACK
        nid.hIcon = self.hicon
        nid.szTip = f"{APP_NAME} -- click for the menu"
        return nid

    def _notify(self, action):
        return bool(_shell32.Shell_NotifyIconW(action, ctypes.byref(self._data())))

    def balloon(self, title, text):
        """A quiet Windows notification from the tray icon (used when no pest is around to say it)."""
        if not self.ok:
            return False
        try:
            nid = self._data()
            nid.uFlags |= 0x10                              # NIF_INFO
            nid.szInfo = text[:255]
            nid.szInfoTitle = title[:63]
            nid.dwInfoFlags = 0x1 | 0x10                   # NIIF_INFO | NIIF_NOSOUND
            return bool(_shell32.Shell_NotifyIconW(1, ctypes.byref(nid)))   # NIM_MODIFY
        except Exception as e:
            log_error(f"tray balloon: {e}")
            return False

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self.CALLBACK:
                if (lparam & 0xFFFF) in (0x0202, 0x0205):    # WM_LBUTTONUP, WM_RBUTTONUP
                    self.app.root.after(0, self.app.open_tray_menu)
                return 0
            if self.ok and msg == self.taskbar_created:      # Explorer restarted: put the icon back
                self._notify(0)
                return 0
        except Exception as e:
            log_error(f"tray msg: {e}")
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def remove(self):
        if self.ok:
            try:
                self._notify(2)                              # NIM_DELETE
                _user32.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.ok = False


class AboutWindow:
    def __init__(self, app):
        self.app = app
        self.win = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        w = self.win = dialog(self.app, f"About {APP_NAME}")
        try:
            self.art = tk.PhotoImage(file=os.path.join(pets_dir(), "jimothy", "frames", "idle_0_r.png")).zoom(3)
            tk.Label(w, image=self.art, bg=BG).pack()
        except tk.TclError:
            pass
        tk.Label(w, text=APP_NAME, font=ui_font(16, True), bg=BG, fg=INK).pack()
        byline = f"version {VERSION}" + (f"  \u00b7  by {AUTHOR}" if AUTHOR else "")
        tk.Label(w, text=byline, font=ui_font(9), bg=BG, fg=MUTED).pack(pady=(0, 8))
        body = (
            "Little pixel critters that live on your taskbar, dig through your trash, "
            "and remind you to drink water.\n\n"
            "Jimothy is an unofficial fan tribute to the real short-spined raccoon of Ballard, Seattle. "
            "This app isn't affiliated with him, his fans' pages, or any licensed merchandise. "
            "If you ever see him (or any wildlife): admire from afar, and don't feed him.\n\n"
            f"{CREDITS}\n\n"
            "Privacy: Desktop Pests collects nothing. It only goes online if you turn on weather for your "
            "location: then it asks open-meteo.com for the weather at that town about every 30 minutes. "
            "For weather to land on your windows it looks at where windows are on the screen -- never "
            "their titles or contents. Settings and to-dos are stored only on this computer.\n\n"
            "Weather data by Open-Meteo.com (CC BY 4.0)."
        )
        tk.Label(w, text=body, font=ui_font(10), bg=BG, fg=INK, justify="left", wraplength=380).pack(anchor="w")
        tk.Label(w, text="Uninstalling", font=ui_font(10, True), bg=BG, fg=INK).pack(anchor="w", pady=(10, 0))
        tk.Label(w, text="1. Untick \"Start with Windows\" in the menu (if you turned it on).\n"
                         "2. Quit, then delete the Desktop Pests folder.\n"
                         "3. Delete your settings folder (button below).",
                 font=ui_font(10), bg=BG, fg=INK, justify="left").pack(anchor="w")
        btns = tk.Frame(w, bg=BG)
        btns.pack(fill="x", pady=(12, 0))
        tk.Button(btns, text="Close", width=10, command=w.destroy).pack(side="right")
        tk.Button(btns, text="Open settings folder", command=self.open_folder).pack(side="right", padx=6)
        if ITCH_URL:
            tk.Button(btns, text="itch.io page", command=self.open_page).pack(side="right")
        center(w)

    def open_folder(self):
        folder = os.path.dirname(settings_path())
        try:
            if IS_WIN:
                os.startfile(folder)
            else:
                import webbrowser
                webbrowser.open("file://" + folder)
        except Exception as e:
            log_error(f"open folder: {e}")

    def open_page(self):
        import webbrowser
        webbrowser.open(ITCH_URL)


class SetupWindow:
    """First-run welcome: pick pests, helpers, and opt in (or not) to the Recycle Bin jokes."""

    def __init__(self, app, done):
        self.app = app
        self.done = done
        s = app.settings
        w = self.win = dialog(app, f"Welcome to {APP_NAME}")
        w.protocol("WM_DELETE_WINDOW", self.finish)
        tk.Label(w, text="Welcome to Desktop Pests!", font=ui_font(15, True), bg=BG, fg=INK).pack(anchor="w")
        tk.Label(w, text="A few quick choices. You can change all of these later by right-clicking a pest.",
                 font=ui_font(10), bg=BG, fg=MUTED, wraplength=420, justify="left").pack(anchor="w", pady=(0, 8))

        def section(title):
            f = tk.LabelFrame(w, text=title, bg=BG, padx=8, pady=4, font=ui_font(10, True))
            f.pack(fill="x", pady=4)
            return f

        def check(parent, var, label, state="normal"):
            tk.Checkbutton(parent, text=label, variable=var, bg=BG, activebackground=BG, anchor="w",
                           justify="left", wraplength=400, state=state).pack(fill="x")

        f = section("Who's moving in?")
        self.pests = {}
        for pid in app.available:
            self.pests[pid] = tk.BooleanVar(value=pid in s["pests"])
            check(f, self.pests[pid], app.names[pid])

        f = section("Helpers")
        self.v = {k: tk.BooleanVar(value=bool(s[k])) for k in
                  ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "calm")}
        check(f, self.v["todo_enabled"], "To-do list (pests nudge you about open tasks)")
        check(f, self.v["pomodoro_enabled"], "Pomodoro focus timer")
        check(f, self.v["hydration_enabled"], "Hydration reminder (top of every hour)")
        check(f, self.v["movement_enabled"], "Movement reminder (every 30 minutes)")
        check(f, self.v["calm"], "Calm mode (pests move less and stay quiet unless you talk to them)")

        f = section("Trash jokes (optional)")
        self.v["real_trash"] = tk.BooleanVar(value=False)
        check(f, self.v["real_trash"],
              "Let pests read the names of files in my Recycle Bin and joke about them. "
              "Names only: nothing is opened, changed or sent anywhere. "
              "(Maybe leave this off on a work computer or when you share your screen.)",
              state="normal" if IS_WIN else "disabled")
        self.start = tk.BooleanVar(value=False)
        if IS_WIN:
            check(f, self.start, "Start Desktop Pests when I log in to Windows")

        tk.Label(w, text="Tip: right-click any pest (or the tray icon) for everything else. "
                         "Click a speech bubble to dismiss it.",
                 font=ui_font(9), bg=BG, fg=MUTED, wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))
        tk.Button(w, text="Let them loose!", font=ui_font(11, True), command=self.finish,
                  padx=12, pady=3).pack(anchor="e", pady=(10, 0))
        center(w)
        w.lift()
        w.focus_force()

    def finish(self):
        s = self.app.settings
        chosen = [p for p, v in self.pests.items() if v.get()] or self.app.available[:1]
        s["pests"] = chosen
        for k, v in self.v.items():
            s[k] = v.get()
        s["setup_done"] = True
        if IS_WIN and self.start.get():
            self.app.vars["start"].set(True)
            self.app.toggle_startup()
        save_settings(s)
        self.win.destroy()
        self.done()

"""Settings, tray icon, About and first-run windows."""

import os
import tkinter as tk

from .core import (APP_NAME, AUTHOR, CREDITS, IS_WIN, ITCH_URL, VERSION, log_error, pets_dir, save_settings,
    settings_path)
from .theme import (Pill, Toggle, card, center, dialog, label, title_font)
if IS_WIN:
    import ctypes
    from ctypes import wintypes
    from .core import (_user32)


class SettingsWindow:
    """Settings live on the Pest Den's Settings tab now; this keeps the old entry points working."""

    def __init__(self, app):
        self.app = app

    def open(self):
        self.app.den.open("settings")

    @property
    def win(self):
        return self.app.den.win

    @property
    def v(self):
        return self.app.den.settings_page.v

    def save(self):
        self.app.den.settings_page.save()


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
    WAKE = 0x8000 + 2           # WM_APP + 2: sent by a second copy of the app being started (see already_running)

    def __init__(self, app):
        self.app = app
        self.ok = False
        self.tip = None
        self.balloon_action = None
        self.pending = []           # clicks waiting for the app's main loop (see _wndproc)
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
        nid.szTip = (self.tip or f"{APP_NAME} -- click for the menu")[:127]
        return nid

    def set_tip(self, text=None):
        """The hover text (None: the usual)."""
        self.tip = text
        if self.ok:
            try:
                self._notify(1)                              # NIM_MODIFY
            except Exception as e:
                log_error(f"tray tip: {e}")

    def _notify(self, action):
        return bool(_shell32.Shell_NotifyIconW(action, ctypes.byref(self._data())))

    def balloon(self, title, text, action=None):
        """A quiet Windows notification from the tray icon (used when no pest is around to say it).
        action: "wake" or "back" -- what clicking the notification does."""
        if not self.ok:
            return False
        self.balloon_action = action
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
        # Runs inside Tk's own wait for Windows messages. Calling Tk from here crashes Python (Tk is mid-call),
        # so this only notes what happened; the app's main loop picks it up within a tick (see drain()).
        try:
            if msg == self.CALLBACK:
                event = lparam & 0xFFFF
                if event == 0x0202:                           # WM_LBUTTONUP
                    self.pending.append("left")
                elif event == 0x0205:                         # WM_RBUTTONUP
                    self.pending.append("menu")
                elif event == 0x0405:                         # NIN_BALLOONUSERCLICK
                    act, self.balloon_action = self.balloon_action, None
                    if act:
                        self.pending.append(act)
                return 0
            if msg == 0x00FF:                                 # WM_INPUT: raw mouse input (see InputWatcher)
                self.app.watcher.mouse_event()
                return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)
            if msg == self.WAKE:                              # Desktop Pests was started again
                self.pending.append("outside")
                return 0
            if self.ok and msg == self.taskbar_created:      # Explorer restarted: put the icon back
                self._notify(0)
                return 0
        except Exception as e:
            log_error(f"tray msg: {e}")
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def drain(self):
        """Called from the app's main loop: act on tray clicks and notification clicks."""
        while self.pending:
            act = self.pending.pop(0)
            app = self.app
            try:
                if act == "left":
                    app.unsnooze() if app.snoozed() else app.open_tray_menu()
                elif act == "menu":
                    app.open_tray_menu()
                elif act == "wake" and app.snoozed():
                    app.unsnooze()
                elif act == "back":
                    app.bring_all_back()
                elif act == "outside":
                    app.wake_from_outside()
            except Exception as e:
                log_error(f"tray action {act}: {e!r}")

    def remove(self):
        if self.ok:
            try:
                self._notify(2)                              # NIM_DELETE
                _user32.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.ok = False


def already_running():
    """Windows: if Desktop Pests is already running, ask it to wake up (end a snooze, bring everyone back, open
    the Pest Den) and return True, so this copy can just exit instead of starting a second set of pests."""
    if not IS_WIN:
        return False
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        already_running.mutex = k32.CreateMutexW(None, False, "Local\\DesktopPests.SingleInstance")
        if ctypes.get_last_error() != 183:                  # ERROR_ALREADY_EXISTS
            return False
        hwnd = _user32.FindWindowW("DesktopPestsTray", None)
        if hwnd:
            _user32.PostMessageW(hwnd, Tray.WAKE, 0, 0)
            return True
    except Exception as e:
        log_error(f"single instance: {e}")
    return False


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
        T = w.T
        head = tk.Frame(w, bg=T["bg"])
        head.pack(fill="x")
        try:
            self.art = tk.PhotoImage(file=os.path.join(pets_dir(), "jimothy", "frames", "idle_0_r.png")).zoom(3)
            tk.Label(head, image=self.art, bg=T["bg"]).pack(side="left", padx=(0, 14))
        except tk.TclError:
            pass
        names = tk.Frame(head, bg=T["bg"])
        names.pack(side="left")
        tk.Label(names, text=APP_NAME, font=title_font(18), bg=T["bg"], fg=T["ink"]).pack(anchor="w")
        byline = f"version {VERSION}" + (f"  \u00b7  by {AUTHOR}" if AUTHOR else "")
        label(names, T, byline, 9, muted=True).pack(anchor="w")
        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x", pady=(14, 0))
        body = (
            "Little critters that live on your taskbar, dig through your trash, type along with you, "
            "and remind you to drink water.\n\n"
            "Jimothy is an unofficial fan tribute to the real short-spined raccoon of Ballard, Seattle. "
            "This app isn't affiliated with him, his fans' pages, or any licensed merchandise. "
            "If you ever see him (or any wildlife): admire from afar, and don't feed him.\n\n"
            f"{CREDITS}"
        )
        label(c, T, body, 10, justify="left", wraplength=420).pack(anchor="w")
        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x", pady=(10, 0))
        label(c, T, "Privacy", 11, "bold").pack(anchor="w")
        label(c, T, "Desktop Pests collects nothing and sends nothing, with one exception: if you turn on weather for "
                    "your location, it asks open-meteo.com for that town's weather about every 30 minutes. "
                    "It notices that you're typing or clicking (to type along and count active time) but never "
                    "which keys. For weather on your windows it looks at where windows are -- never their titles or "
                    "contents. Settings, notes, to-dos and stats stay on this computer.\n\n"
                    "Weather data by Open-Meteo.com (CC BY 4.0).", 9, muted=True, justify="left",
              wraplength=420).pack(anchor="w", pady=(2, 0))
        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x", pady=(10, 0))
        label(c, T, "Uninstalling", 11, "bold").pack(anchor="w")
        label(c, T, "1. Turn off \"Start with Windows\" (Settings) if you turned it on.\n"
                    "2. Quit, then delete the Desktop Pests folder.\n"
                    "3. Delete your settings folder (button below).", 9, muted=True,
              justify="left").pack(anchor="w", pady=(2, 0))
        btns = tk.Frame(w, bg=T["bg"])
        btns.pack(fill="x", pady=(14, 0))
        Pill(btns, T, "Close", command=w.destroy, kind="primary", bg=T["bg"]).pack(side="right")
        Pill(btns, T, "Open settings folder", command=self.open_folder, kind="ghost", bg=T["bg"]).pack(
            side="right", padx=8)
        if ITCH_URL:
            Pill(btns, T, "itch.io page", command=self.open_page, kind="ghost", bg=T["bg"]).pack(side="right")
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
        T = w.T
        w.protocol("WM_DELETE_WINDOW", self.finish)
        tk.Label(w, text="Welcome to Desktop Pests!", font=title_font(18), bg=T["bg"], fg=T["ink"]).pack(anchor="w")
        label(w, T, "A few quick choices. Everything can be changed later in the Pest Den (right-click any pest).",
              9, muted=True, wraplength=520, justify="left").pack(anchor="w", pady=(0, 10))

        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x")
        label(c, T, "Who's moving in?", 11, "bold").pack(anchor="w", pady=(0, 6))
        grid = tk.Frame(c, bg=T["card"])
        grid.pack(fill="x")
        self.pests = {}
        for i, pid in enumerate(app.available):
            self.pests[pid] = tk.BooleanVar(value=pid in s["pests"])
            Toggle(grid, T, app.names[pid], self.pests[pid]).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 30),
                                                                   pady=3)

        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x", pady=(10, 0))
        label(c, T, "Helpers", 11, "bold").pack(anchor="w", pady=(0, 6))
        self.v = {k: tk.BooleanVar(value=bool(s[k])) for k in
                  ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "calm", "react_input")}
        for key, text, sub in (("todo_enabled", "To-do list", "Pests nudge you about open tasks."),
                               ("pomodoro_enabled", "Pomodoro focus timer", None),
                               ("hydration_enabled", "Hydration reminder", "At the top of every hour."),
                               ("movement_enabled", "Movement reminder", "Every 30 minutes."),
                               ("react_input", "Type along with me", "They notice that you type, never what."),
                               ("calm", "Calm mode", "They move less and stay quiet unless you talk to them.")):
            Toggle(c, T, text, self.v[key], sub=sub).pack(fill="x", pady=3)

        c = card(w, T, padx=16, pady=12)
        c.pack(fill="x", pady=(10, 0))
        label(c, T, "Optional", 11, "bold").pack(anchor="w", pady=(0, 6))
        self.v["real_trash"] = tk.BooleanVar(value=False)
        if IS_WIN:
            Toggle(c, T, "Recycle Bin jokes", self.v["real_trash"],
                   sub="Pests read the names of files in your Recycle Bin and joke about them. Names only: nothing "
                       "is opened, changed or sent. Maybe leave it off on a work computer.").pack(fill="x", pady=3)
        self.start = tk.BooleanVar(value=False)
        if IS_WIN:
            Toggle(c, T, "Start Desktop Pests when I log in", self.start).pack(fill="x", pady=3)

        foot = tk.Frame(w, bg=T["bg"])
        foot.pack(fill="x", pady=(14, 0))
        label(foot, T, "Tip: click a speech bubble to dismiss it.", 9, muted=True).pack(side="left")
        Pill(foot, T, "Let them loose!", command=self.finish, kind="primary", bg=T["bg"]).pack(side="right")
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

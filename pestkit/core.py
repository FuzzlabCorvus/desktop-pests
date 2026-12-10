"""Paths, settings, screen geometry and the Win32 window plumbing every overlay uses."""

import json
import os
import random
import sys
import threading
import time
import tkinter as tk


IS_WIN = sys.platform.startswith("win")
KEY = "#ff00ff"            # colour that becomes see-through (never used in sprites)
TICK_MS = 30
APP_NAME = "Desktop Pests"
VERSION = "1.0.0-rc16"
ITCH_URL = ""              # set to your itch.io page once it exists; adds a button to the About box
AUTHOR = "FUZZLAB Interactive"   # shown in the About box
CREDITS = ("Code, pixel art and dialogue were created with AI assistance (Claude, by Anthropic). "
           "Built with Python and Tkinter.")
FEET_ROW = 29              # sprite row critters stand on

if IS_WIN:
    import ctypes
    from ctypes import wintypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # crisp pixels on scaled displays
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def resource_dir():
    """The folder holding pets/ (and desktop_pests.pyw): the PyInstaller bundle, or the repo root."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def pets_dir():
    return os.path.join(resource_dir(), "pets")


def user_pets_dir():
    """Pets you made yourself (from a picture) live next to your settings, so updates never touch them."""
    d = os.path.join(os.path.dirname(settings_path()), "pets")
    os.makedirs(d, exist_ok=True)
    return d


def pest_dir(folder):
    """A pest's folder: one of yours if there is one by that name, otherwise the built-in one."""
    mine = os.path.join(user_pets_dir(), folder)
    if os.path.exists(os.path.join(mine, "pet.json")):
        return mine
    return os.path.join(pets_dir(), folder)


def available_styles():
    """[(id, label)] -- "pixel" plus any style folder found under pets/*/styles/ ("_all" is a picture pet's
    one-size-fits-every-style frames, not a style)."""
    found = {}
    for d in os.listdir(pets_dir()):
        sd = os.path.join(pets_dir(), d, "styles")
        if os.path.isdir(sd):
            for st in os.listdir(sd):
                if st.startswith("_"):
                    continue
                meta = os.path.join(sd, st, "style.json")
                if os.path.exists(meta) and st not in found:
                    try:
                        with open(meta, encoding="utf-8") as f:
                            found[st] = json.load(f).get("name", st.title())
                    except Exception:
                        found[st] = st.title()
    return [("pixel", "Pixel art")] + sorted(found.items())


def available_pests():
    """The built-in pests, then yours."""
    out = []
    for d in sorted(os.listdir(pets_dir())):
        if not d.startswith("_") and os.path.exists(os.path.join(pets_dir(), d, "pet.json")):
            out.append(d)
    order = ["jimothy", "raccoon", "possum", "rat", "cat", "crow", "magpie", "seagull"]
    out = sorted(out, key=lambda d: (order.index(d) if d in order else 99, d))
    try:
        mine = sorted(d for d in os.listdir(user_pets_dir())
                      if not d.startswith(("_", ".")) and d not in out and
                      os.path.exists(os.path.join(user_pets_dir(), d, "pet.json")))
    except OSError:
        mine = []
    return out + mine


def settings_path():
    base = os.environ.get("APPDATA") if IS_WIN else os.path.join(os.path.expanduser("~"), ".config")
    d = os.path.join(base or os.path.expanduser("~"), "DesktopPests")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")


DEFAULTS = {
    "pests": ["jimothy"], "size": "medium", "show_can": True, "real_trash": False, "chatty": True,
    "calm": False, "setup_done": False, "style": "pixel", "container": "can", "ground": False,
    # weather: "off", "local" (Open-Meteo, for the place below) or a fixed mood: clear rain storm snow fog windy hot
    "weather": "off", "weather_place": "", "weather_lat": None, "weather_lon": None, "weather_sky": True,
    "weather_front": True,
    "weather_windows": True,
    # needs and snacks (the Pest Den)
    # weather look (the Pest Den's Weather tab)
    "weather_amount": 1.0, "weather_speed": 1.0, "weather_wind_mode": "auto", "weather_wind": 0.3,
    "weather_depth": "normal", "weather_clouds": True, "weather_splashes": True, "weather_glass": True,
    "weather_pile": True, "weather_rays": False, "weather_rainbow": False, "weather_night": False,
    "mix_fog": False, "mix_wind": False, "mix_leaves": False, "mix_petals": False,
    "react_input": True, "stats": {}, "notes": "",
    "needs": True, "pest_state": {}, "inventory": None, "needs_saved_at": 0.0, "snack_trickle_at": 0.0,    # rain lands on windows, snow settles on them, leaves gather on their ledges
    "weather_battery": True,    # lighter weather on battery / Energy Saver      # weather effects over other windows (with Always on top), or only on the desktop
    "can_x": None, "topmost": False, "hide_fullscreen": True,
    "decor_behind_icons": True,   # behind-windows mode: the can, moss and weather go behind the desktop icons
    "monitors": "all",                       # "all" = roam across every monitor, "primary" = stay on the main one
    # productivity
    "todo_enabled": True, "todo_nag_minutes": 45,
    "pomodoro_enabled": True, "pomo_work": 25, "pomo_short": 5, "pomo_long": 15, "pomo_long_every": 4,
    "pomo_auto_breaks": True, "pomo_auto_focus": False, "pomo_quiet": True, "pomo_badge": True,
    "badge_x": None, "badge_y": None,
    "hydration_enabled": True, "hydration_minutes": 60, "hydration_on_clock": True,
    "movement_enabled": True, "movement_minutes": 30, "movement_on_clock": False,
}
SIZES = {"small": 2, "medium": 3, "large": 4}
PREFS = {"topmost": False}   # live copy of the always-on-top setting, read by every overlay window


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(settings_path(), encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def save_settings(s):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2)
    except Exception:
        pass


def log_error(msg):
    try:
        with open(os.path.join(os.path.dirname(settings_path()), "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- screen geometry (Windows)

if IS_WIN:
    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    _user32 = ctypes.windll.user32
    _user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    _user32.MonitorFromPoint.restype = wintypes.HANDLE
    _user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = wintypes.HANDLE
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.IsZoomed.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]

    MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                         ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    _user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM]

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def all_work_areas(root):
    """([work area of every monitor], primary monitor's work area)."""
    if IS_WIN:
        try:
            found = []

            def cb(hmon, hdc, rect, data):
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcWork
                    found.append(((r.left, r.top, r.right, r.bottom), bool(mi.dwFlags & 1)))
                return True
            _user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
            if found:
                areas = [a for a, _ in found]
                return areas, next((a for a, prim in found if prim), areas[0])
        except Exception as e:
            log_error(f"monitors: {e}")
    a = (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
    return [a], a


def work_area_at(root, x, y):
    """(left, top, right, bottom) of the usable desktop (excludes the taskbar) on the monitor at x, y."""
    if IS_WIN:
        try:
            hmon = _user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcWork
                return (r.left, r.top, r.right, r.bottom)
        except Exception as e:
            log_error(f"work_area_at: {e}")
    return (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())


if IS_WIN:
    _user32.IsIconic.argtypes = [wintypes.HWND]
    try:
        _dwmapi = ctypes.windll.dwmapi
        _dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    except OSError:
        _dwmapi = None

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def app_window_rects():
    """Visible app windows, top of the stack first, as (hwnd, left, top, right, bottom) in screen pixels -- what
    rain lands on and snow settles on. Reads only where windows are, never their titles or contents."""
    if not IS_WIN:
        return []
    out = []
    me = os.getpid()
    buf = ctypes.create_unicode_buffer(64)

    def cb(hwnd, lp):
        try:
            if not _user32.IsWindowVisible(hwnd) or _user32.IsIconic(hwnd):
                return True
            if _user32.GetWindowLongW(hwnd, -20) & 0x80:          # WS_EX_TOOLWINDOW (our overlays, palettes...)
                return True
            if _dwmapi is not None:
                cloaked = wintypes.DWORD(0)
                _dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)    # DWMWA_CLOAKED
                if cloaked.value:
                    return True
            _user32.GetClassNameW(hwnd, buf, 64)
            if buf.value in SHELL_CLASSES or buf.value in ("Shell_SecondaryTrayWnd", "WorkerW", "Progman"):
                return True
            r = wintypes.RECT()
            # the visible frame, without the invisible resize borders
            if _dwmapi is None or _dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
                _user32.GetWindowRect(hwnd, ctypes.byref(r))
            if r.right - r.left >= 80 and r.bottom - r.top >= 40:
                out.append((int(hwnd), r.left, r.top, r.right, r.bottom))
        except OSError:
            pass
        return True
    try:
        _user32.EnumWindows(WNDENUMPROC(cb), 0)
    except OSError:
        return []
    return out


def on_battery():
    """True when running on battery or with Energy/Battery Saver on (so the weather goes lighter)."""
    if not IS_WIN:
        return False
    try:
        st = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return st.ACLineStatus == 0 or st.SystemStatusFlag == 1
    except OSError:
        pass
    return False


def fullscreen_monitor():
    """If the foreground window is a fullscreen app (game, video, slideshow, F11 browser),
    return its monitor's rectangle (left, top, right, bottom); otherwise None."""
    if not IS_WIN:
        return None
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd or not _user32.IsWindowVisible(hwnd):
            return None
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in SHELL_CLASSES:          # the desktop itself / the taskbar
            return None
        r = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not _user32.GetMonitorInfoW(_user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):
            return None
        m = mi.rcMonitor
        mon = (m.left, m.top, m.right, m.bottom)
        if (r.left, r.top, r.right, r.bottom) == mon:
            return mon
        covers = r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
        if covers and not _user32.IsZoomed(hwnd):   # a merely maximized window doesn't count
            return mon
    except Exception as e:
        log_error(f"fullscreen check: {e}")
    return None


# ---------------------------------------------------------------- Recycle Bin snooping

def read_recycle_bin(roots=None, limit=2000):
    """Original file names of items in the current user's Recycle Bin.

    Reads the small "$I" index files Windows keeps in X:\\$Recycle.Bin\\<user SID>\\ -- only the names.
    Nothing is opened, restored or deleted, and folders belonging to other users are skipped
    (Windows doesn't let us list them anyway)."""
    if roots is None:
        roots = []
        if IS_WIN:
            try:
                mask = ctypes.windll.kernel32.GetLogicalDrives()
                for i in range(26):
                    if mask & (1 << i):
                        drive = f"{chr(65 + i)}:\\"
                        if ctypes.windll.kernel32.GetDriveTypeW(drive) == 3:       # fixed disks only
                            roots.append(os.path.join(drive, "$Recycle.Bin"))
            except Exception as e:
                log_error(f"drives: {e}")
    names = []
    for root in roots:
        try:
            sids = os.listdir(root)
        except OSError:
            continue
        for sid in sids:
            folder = os.path.join(root, sid)
            try:
                entries = os.listdir(folder)
            except OSError:            # another user's bin, or not a folder
                continue
            for entry in entries:
                if not entry.startswith("$I"):
                    continue
                try:
                    with open(os.path.join(folder, entry), "rb") as f:
                        data = f.read(4096)
                    version = int.from_bytes(data[0:8], "little")
                    if version == 2:                      # Windows 10/11
                        n = int.from_bytes(data[24:28], "little")
                        path = data[28:28 + n * 2].decode("utf-16-le", errors="replace")
                    else:                                 # Vista/7/8
                        path = data[24:24 + 520].decode("utf-16-le", errors="replace")
                    path = path.split("\x00")[0].rstrip("\\/")
                    name = path.replace("/", "\\").split("\\")[-1]
                    if name:
                        names.append(name)
                except (OSError, ValueError):
                    continue
                if len(names) >= limit:
                    return names
    return names


class TrashIntel:
    """Keeps a list of Recycle Bin item names, refreshed in the background. Read-only."""

    def __init__(self):
        self.names = []
        self.last = 0.0
        self.busy = False

    def refresh(self, force=False):
        if not IS_WIN or self.busy or (not force and time.time() - self.last < 120):
            return
        self.busy = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            self.names = read_recycle_bin()
        except Exception as e:
            log_error(f"recycle bin: {e}")
        finally:
            self.last = time.time()
            self.busy = False

    def pick(self):
        return random.choice(self.names) if self.names else None


SW_HIDE, SW_SHOWNA = 0, 8
SWP_QUIET = 0x0001 | 0x0002 | 0x0010            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
HWND_TOPMOST, HWND_BOTTOM = -1, 1


def overlay_hwnd(win):
    """The Win32 handle of an overlay's top-level (wrapper) window, or None."""
    try:
        h = int(win.wm_frame(), 16)
        return h if h and h != win.winfo_id() and _user32.IsWindow(h) else None
    except (tk.TclError, ValueError, OSError):
        return None


def overlay_show(win, beside=None):
    """Show an overlay without stealing focus. With "Always on top" on it goes above everything; with it off it
    is NOT raised over your other windows -- it reappears where it was in the stacking order, or (for a speech
    bubble) right next to the pest it belongs to. Tk's deiconify/lift would raise it (and on Windows activate it)."""
    if IS_WIN:
        h = overlay_hwnd(win)
        if h:
            try:
                if PREFS["topmost"]:
                    _user32.SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_QUIET)
                else:
                    b = overlay_hwnd(beside) if beside is not None else None
                    if b:
                        _user32.SetWindowPos(h, b, 0, 0, 0, 0, SWP_QUIET)   # just under the pest's own window
                _user32.ShowWindow(h, SW_SHOWNA)
                return
            except OSError:
                pass
    win.deiconify()
    try:
        win.attributes("-topmost", PREFS["topmost"])
    except tk.TclError:
        pass
    if PREFS["topmost"]:
        win.lift()


def overlay_hide(win):
    if IS_WIN:
        h = overlay_hwnd(win)
        if h:
            try:
                _user32.ShowWindow(h, SW_HIDE)
                return
            except OSError:
                pass
    win.withdraw()


def click_through(win):
    """Let mouse clicks pass straight through an overlay (Windows), and never give it the focus."""
    h = overlay_hwnd(win) if IS_WIN else None
    if h:
        try:
            ex = _user32.GetWindowLongW(h, -20)                          # GWL_EXSTYLE
            _user32.SetWindowLongW(h, -20, ex | 0x20 | 0x80000 | 0x08000000)  # TRANSPARENT | LAYERED | NOACTIVATE
        except OSError:
            pass


# ---------------------------------------------------------------- layering: on top, or down on the desktop

if IS_WIN:
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowW.restype = wintypes.HWND
    _user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowExW.restype = wintypes.HWND
    _user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                            wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    _user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    _user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
    _user32.SetParent.restype = wintypes.HWND
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    _user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]

_EMBED = {}          # our hwnd -> (host hwnd, x offset, y offset): windows tucked behind the desktop icons


def _signed(v):
    return ctypes.c_long(v & 0xFFFFFFFF).value


def no_activate(win):
    """Clicking an overlay shouldn't activate it (activating would bring it to the front)."""
    h = overlay_hwnd(win) if IS_WIN else None
    if h:
        try:
            ex = _user32.GetWindowLongW(h, -20) & 0xFFFFFFFF
            if not ex & 0x08000000:
                _user32.SetWindowLongW(h, -20, _signed(ex | 0x08000000))
        except OSError:
            pass


def desktop_icons_window():
    """The top-level window that holds the desktop icons: Progman, or a WorkerW on some setups."""
    if not IS_WIN:
        return None
    try:
        progman = _user32.FindWindowW("Progman", None)
        if progman and _user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None):
            return progman
        found = []

        def cb(hwnd, lp):
            if _user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                found.append(hwnd)
                return False
            return True
        _user32.EnumWindows(WNDENUMPROC(cb), 0)
        return found[0] if found else progman or None
    except OSError:
        return None


def wallpaper_layer():
    """Where to put things that should sit behind the desktop icons (above the wallpaper):
    -> (host window, icons window to stay below or None), or (None, None).

    Classic Windows 10/11: asking Progman for message 0x052C splits the desktop into a WorkerW holding the icons
    and another WorkerW behind it; we become children of that one.
    Windows 11 24H2 and later: not possible for windows like ours (checked on a real 24H2 desktop: anything
    parented into Progman is never drawn), so this returns (None, None) there."""
    if not IS_WIN:
        return None, None
    try:
        progman = _user32.FindWindowW("Progman", None)
        if not progman:
            return None, None
        res = ctypes.c_size_t()
        _user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0002, 1000, ctypes.byref(res))  # SMTO_ABORTIFHUNG
        found = []

        def cb(hwnd, lp):
            if _user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                found.append(hwnd)
                return False
            return True
        _user32.EnumWindows(WNDENUMPROC(cb), 0)
        icons_parent = found[0] if found else progman
        if icons_parent != progman:                                   # the classic split
            w = _user32.FindWindowExW(None, icons_parent, "WorkerW", None)
            if w and _user32.IsWindowVisible(w):
                return w, None
        # Windows 11 24H2 and later keep the icons inside Progman, which only shows child windows that draw with
        # DirectComposition. Ours draw with GDI, so they'd simply vanish there: don't embed (the weather keeps its
        # clouds and fog away from the icons instead -- see desktop_icon_zone()).
        return None, None
    except OSError as e:
        log_error(f"wallpaper layer: {e}")
        return None, None


def embed_behind_icons(win):
    """Move an overlay behind the desktop icons (above the wallpaper). It can't be clicked there.
    Returns True if it worked; otherwise the window is left as it was."""
    h = overlay_hwnd(win) if IS_WIN else None
    if not h:
        return False
    if h in _EMBED:
        return True
    host, below = wallpaper_layer()
    if not host:
        return False
    try:
        style = _user32.GetWindowLongW(h, -16) & 0xFFFFFFFF
        _user32.SetWindowLongW(h, -16, _signed((style & ~0x80000000) | 0x40000000))      # WS_POPUP -> WS_CHILD
        if not _user32.SetParent(h, host):
            _user32.SetWindowLongW(h, -16, _signed(style))
            return False
        _user32.SetLayeredWindowAttributes(h, 0x00FF00FF, 0, 1)        # magenta stays see-through (LWA_COLORKEY)
        if below:
            _user32.SetWindowPos(h, below, 0, 0, 0, 0, SWP_QUIET)       # just under the icons
        pt = wintypes.POINT(0, 0)
        _user32.ClientToScreen(host, ctypes.byref(pt))
        _EMBED[h] = (host, pt.x, pt.y, below)
        return True
    except OSError as e:
        log_error(f"behind icons: {e}")
        return False


def desktop_icon_zone():
    """Roughly where the desktop icons are, as a screen rectangle (l, t, r, b), or None.

    Asks the icon view only for its number of icons, the icon grid spacing and its style -- plain window messages
    that need no access to Explorer's memory -- and works out how many columns (or rows) the icons fill from the
    top-left corner, which is where Windows arranges them unless you've dragged them about."""
    if not IS_WIN:
        return None
    try:
        progman = _user32.FindWindowW("Progman", None)
        found = []

        def cb(hwnd, lp):
            dv = _user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
            if dv:
                found.append(dv)
                return False
            return True
        _user32.EnumWindows(WNDENUMPROC(cb), 0)
        defview = found[0] if found else (_user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
                                          if progman else None)
        lv = _user32.FindWindowExW(defview, None, "SysListView32", None) if defview else None
        if not lv or not _user32.IsWindowVisible(lv):
            return None                                      # icons hidden (View > Show desktop icons off)
        res = ctypes.c_size_t()
        _user32.SendMessageTimeoutW(lv, 0x1004, 0, 0, 0x0002, 500, ctypes.byref(res))       # LVM_GETITEMCOUNT
        count = int(res.value)
        if count <= 0:
            return None
        _user32.SendMessageTimeoutW(lv, 0x1033, 0, 0, 0x0002, 500, ctypes.byref(res))       # LVM_GETITEMSPACING
        sx, sy = res.value & 0xFFFF, (res.value >> 16) & 0xFFFF
        if not (16 <= sx <= 400 and 16 <= sy <= 400):
            return None
        r = wintypes.RECT()
        _user32.GetWindowRect(lv, ctypes.byref(r))
        wa = wintypes.RECT()                                 # the primary monitor's work area (icons live there)
        _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0)       # SPI_GETWORKAREA
        area = (wa.left, wa.top, wa.right, wa.bottom)
        top, left = max(r.top, area[1]), max(r.left, area[0])
        style = _user32.GetWindowLongW(lv, -16) & 0xFFFFFFFF
        if style & 0x0800:                                   # LVS_ALIGNLEFT: columns down the left side
            per = max(1, int((area[3] - top) // sy))
            cols = -(-count // per)
            return (left, top, left + cols * sx + 8, top + min(count, per) * sy)
        per = max(1, int((area[2] - left) // sx))                # rows along the top
        rows = -(-count // per)
        return (left, top, left + min(count, per) * sx, top + rows * sy + 8)
    except (OSError, ValueError) as e:
        log_error(f"icon zone: {e}")
        return None


def keep_behind_icons():
    """Windows 11 24H2+: Explorer can reshuffle Progman's children; put our embedded windows back under the
    icons. Cheap, called every second or two."""
    if not IS_WIN or not _EMBED:
        return
    for h, (host, ox, oy, below) in list(_EMBED.items()):
        try:
            if not _user32.IsWindow(h):
                _EMBED.pop(h, None)
                continue
            if below and _user32.IsWindow(below) and _user32.GetWindow(below, 2) != h:   # GW_HWNDNEXT
                _user32.SetWindowPos(h, below, 0, 0, 0, 0, SWP_QUIET)
        except OSError:
            pass


def unembed(win):
    h = overlay_hwnd(win) if IS_WIN else None
    if not h or h not in _EMBED:
        return
    try:
        _user32.SetParent(h, None)
        style = _user32.GetWindowLongW(h, -16) & 0xFFFFFFFF
        _user32.SetWindowLongW(h, -16, _signed((style & ~0x40000000) | 0x80000000))
    except OSError:
        pass
    _EMBED.pop(h, None)


def embed_offset(win):
    """Where the embedded window's parent starts on screen (child windows are positioned relative to it)."""
    if not _EMBED:
        return 0, 0
    h = overlay_hwnd(win)
    e = _EMBED.get(h) if h else None
    return (e[1], e[2]) if e else (0, 0)


def is_embedded(win):
    h = overlay_hwnd(win) if IS_WIN and _EMBED else None
    return bool(h and h in _EMBED)


def stack_on_desktop(wins):
    """Behind-windows mode: put these overlays just above the desktop (icons), below every app window, in this
    order from top to bottom. Uses 'insert just above X' moves so nothing is ever activated or raised."""
    if not IS_WIN:
        for w in wins:
            try:
                w.lower()
            except tk.TclError:
                pass
        return
    anchor = desktop_icons_window()
    hs = [h for h in (overlay_hwnd(w) for w in wins) if h and h not in _EMBED]
    try:
        if not anchor:
            for h in hs:
                _user32.SetWindowPos(h, HWND_BOTTOM, 0, 0, 0, 0, SWP_QUIET)
            return
        below = anchor
        for h in reversed(hs):                         # bottom-most first, each just above the previous one
            above = _user32.GetWindow(below, 3)         # GW_HWNDPREV: the window currently just above `below`
            if above != h:
                _user32.SetWindowPos(h, above or 0, 0, 0, 0, 0, SWP_QUIET)
            below = h
    except OSError:
        pass


def make_overlay(root, hidden=False):
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.configure(bg=KEY)
    try:
        win.attributes("-topmost", PREFS["topmost"])
        if IS_WIN:
            win.attributes("-transparentcolor", KEY)
            win.attributes("-toolwindow", True)
    except tk.TclError:
        pass
    if IS_WIN:
        win.after_idle(lambda: no_activate(win))
    if hidden:
        if IS_WIN:
            # Map it once, off screen, so it has a real window handle, then hide it ourselves: from here on it is
            # shown and hidden with overlay_show / overlay_hide, never Tk's deiconify (which raises it).
            win.geometry("1x1+-32000+-32000")
            win.update_idletasks()
            if overlay_hwnd(win):
                overlay_hide(win)
                return win
        win.withdraw()
    return win


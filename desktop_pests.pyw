"""
Desktop Pests -- Jimothy the short-spined raccoon, a regular raccoon, a possum, a rat, a stray cat,
a crow, a magpie and a seagull living on your taskbar.

  raccoons  wander, nap, dig through the trash can, hide in it or off the edge of the screen
  possum    the same, but plays dead when startled (and faints if you drop it)
  rat       small, fast, nocturnal; hides when startled
  stray cat naps, grooms, and stalks the birds and the rat (then pounces)
  birds     crow, magpie, seagull: strut, peck, fly around, raid the can from the lid, fly off when startled

On Windows, whatever they dig out of the trash is named after real items in your Recycle Bin
(names only; nothing is opened, restored or deleted -- switch it off in the menu).

Run:     pythonw desktop_pests.pyw
Needs:   Python 3.8+ with tkinter (the standard python.org installer has it). Nothing else.

Controls
  left-click        pet (or wake / poke a "dead" possum)
  drag              pick up (crows glide back down; others fall -- fling them if you like)
  drop on the can   raccoons and possums dive in
  fast mouse swipe  startles whoever is nearby
  right-click       menu: orders, which pests are out, settings, quit
  drag the can      move the shared trash can
"""
import json
import math
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request

IS_WIN = sys.platform.startswith("win")
KEY = "#ff00ff"            # colour that becomes see-through (never used in sprites)
TICK_MS = 30
APP_NAME = "Desktop Pests"
VERSION = "1.0.0-rc15"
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
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def pets_dir():
    return os.path.join(resource_dir(), "pets")


def available_styles():
    """[(id, label)] -- "pixel" plus any style folder found under pets/*/styles/."""
    found = {}
    for d in os.listdir(pets_dir()):
        sd = os.path.join(pets_dir(), d, "styles")
        if os.path.isdir(sd):
            for st in os.listdir(sd):
                meta = os.path.join(sd, st, "style.json")
                if os.path.exists(meta) and st not in found:
                    try:
                        with open(meta, encoding="utf-8") as f:
                            found[st] = json.load(f).get("name", st.title())
                    except Exception:
                        found[st] = st.title()
    return [("pixel", "Pixel art")] + sorted(found.items())


def available_pests():
    out = []
    for d in sorted(os.listdir(pets_dir())):
        if not d.startswith("_") and os.path.exists(os.path.join(pets_dir(), d, "pet.json")):
            out.append(d)
    order = ["jimothy", "raccoon", "possum", "rat", "cat", "crow", "magpie", "seagull"]
    return sorted(out, key=lambda d: (order.index(d) if d in order else 99, d))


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


# ---------------------------------------------------------------- sprites

class Sprites:
    """Frames for one pest (or the trash can) in the chosen art style.

    Pixel art is one small PNG per frame, scaled up with crisp nearest-neighbour zoom.
    Other styles (pets/<pest>/styles/<style>/) are pre-rendered at several sizes; the nearest size
    is used as-is. Any frame a style doesn't have falls back to the pixel-art frame."""

    def __init__(self, folder, scale, style="pixel"):
        self.dir = os.path.join(pets_dir(), folder)
        with open(os.path.join(self.dir, "pet.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        self.anims = self.meta["animations"]
        self.style = style
        self.load(scale)

    def load(self, scale, style=None):
        if style is not None:
            self.style = style
        self.sdir, scales = None, None
        if self.style != "pixel":
            sd = os.path.join(self.dir, "styles", self.style)
            try:
                with open(os.path.join(sd, "style.json"), encoding="utf-8") as f:
                    scales = json.load(f).get("scales") or None
                self.sdir = sd if scales else None
            except (OSError, ValueError):
                self.sdir = None
        zoom = 1
        if self.sdir:
            divisors = [v for v in scales if scale % v == 0 and scale // v <= 3]
            if scale not in scales and divisors:
                src = max(divisors)                     # e.g. scale 6 = the scale-3 frames zoomed 2x
                zoom, scale = scale // src, scale
            else:
                src = min(scales, key=lambda v: (abs(v - scale), -v))
                scale = src
        self.scale = scale
        fw, fh = self.meta["frame_size"]
        self.w, self.h = fw * scale, fh * scale
        self.images = {}
        for anim in self.anims.values():
            for name in anim["frames"]:
                for d in "rl":
                    if (name, d) in self.images:
                        continue
                    styled = os.path.join(self.sdir, "frames", str(scale // zoom), f"{name}_{d}.png") \
                        if self.sdir else None
                    if styled and os.path.exists(styled):
                        img = tk.PhotoImage(file=styled)
                        self.images[(name, d)] = img.zoom(zoom) if zoom > 1 else img
                    elif styled and d == "l" and (name, "r") in self.images and \
                            os.path.exists(styled[:-6] + "_r.png"):
                        self.images[(name, d)] = self.images[(name, "r")]    # one-way frames (containers)
                    else:
                        base = tk.PhotoImage(file=os.path.join(self.dir, "frames", f"{name}_{d}.png"))
                        self.images[(name, d)] = base.zoom(scale) if scale > 1 else base

    def get(self, name, facing):
        return self.images[(name, facing)]

    @staticmethod
    def species_name(pid):
        try:
            with open(os.path.join(pets_dir(), pid, "pet.json"), encoding="utf-8") as f:
                return json.load(f).get("name", pid.title())
        except (OSError, ValueError):
            return pid.title()


class Anim:
    def __init__(self, sprites):
        self.s = sprites
        self.name = None
        self.i = 0
        self.t = 0.0

    def play(self, name, restart=False):
        if name != self.name or restart:
            self.name, self.i, self.t = name, 0, 0.0

    def step(self, dt):
        a = self.s.anims[self.name]
        self.t += dt
        per = 1.0 / a["fps"]
        while self.t >= per:
            self.t -= per
            self.i = (self.i + 1) % len(a["frames"])

    def image(self, facing):
        a = self.s.anims[self.name]
        return self.s.get(a["frames"][self.i % len(a["frames"])], facing)


# ---------------------------------------------------------------- windows

if IS_WIN:
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, wintypes.UINT]
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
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
    """The window that sits behind the desktop icons -- the one animated-wallpaper apps draw into -- or None.
    Asking Progman for message 0x052C makes Windows create it if it isn't there yet."""
    if not IS_WIN:
        return None
    try:
        progman = _user32.FindWindowW("Progman", None)
        if not progman:
            return None
        res = ctypes.c_size_t()
        _user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0002, 1000, ctypes.byref(res))  # SMTO_ABORTIFHUNG
        found = []

        def cb(hwnd, lp):
            if _user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                w = _user32.FindWindowExW(None, hwnd, "WorkerW", None)     # the WorkerW just behind the icons
                if w:
                    found.append(w)
                return False
            return True
        _user32.EnumWindows(WNDENUMPROC(cb), 0)
        if found:
            return found[0]
        return _user32.FindWindowExW(progman, None, "WorkerW", None) or None    # Windows 11 24H2 and later
    except OSError as e:
        log_error(f"wallpaper layer: {e}")
        return None


def embed_behind_icons(win):
    """Move an overlay behind the desktop icons (above the wallpaper). It can't be clicked there.
    Returns True if it worked; otherwise the window is left as it was."""
    h = overlay_hwnd(win) if IS_WIN else None
    if not h:
        return False
    if h in _EMBED:
        return True
    host = wallpaper_layer()
    if not host:
        return False
    try:
        style = _user32.GetWindowLongW(h, -16) & 0xFFFFFFFF
        _user32.SetWindowLongW(h, -16, _signed((style & ~0x80000000) | 0x40000000))      # WS_POPUP -> WS_CHILD
        if not _user32.SetParent(h, host):
            _user32.SetWindowLongW(h, -16, _signed(style))
            return False
        _user32.SetLayeredWindowAttributes(h, 0x00FF00FF, 0, 1)        # magenta stays see-through (LWA_COLORKEY)
        pt = wintypes.POINT(0, 0)
        _user32.ClientToScreen(host, ctypes.byref(pt))
        _EMBED[h] = (host, pt.x, pt.y)
        return True
    except OSError as e:
        log_error(f"behind icons: {e}")
        return False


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


class SpriteWindow:
    def __init__(self, root, w, h):
        self.win = make_overlay(root)
        self.label = tk.Label(self.win, bg=KEY, bd=0, padx=0, pady=0, highlightthickness=0)
        self.label.pack()
        self.w, self.h = w, h
        self.img = None
        self.geo = None
        self.ticks = 0
        self.visible = True
        self.offset = (0, 0)          # set when tucked behind the desktop icons (child windows use parent coords)

    def resize(self, w, h):
        self.w, self.h = w, h
        self.geo = None
        self.img = None

    def show(self, img):
        if img is not self.img:
            self.label.configure(image=img)
            self.img = img

    def move(self, x, y):
        geo = f"{self.w}x{self.h}+{int(round(x - self.offset[0]))}+{int(round(y - self.offset[1]))}"
        self.ticks += 1
        if geo != self.geo or self.ticks % 20 == 0:   # re-assert now and then; some WMs drop the first one
            self.win.geometry(geo)
            self.geo = geo

    def hide(self):
        if self.visible:
            overlay_hide(self.win)
            self.visible = False

    def unhide(self):
        if not self.visible:
            overlay_show(self.win)
            self.visible = True

    def destroy(self):
        self.win.destroy()


class Bubble:
    """Pixel-style speech bubble that floats above whoever is talking."""

    def __init__(self, root, owner=None):
        self.win = make_overlay(root, hidden=True)
        self.owner = owner              # the pest's SpriteWindow: with always-on-top off, the bubble sits beside it
        self.c = tk.Canvas(self.win, bg=KEY, bd=0, highlightthickness=0)
        self.c.pack()
        self.shown = False
        self.until = 0.0
        self.size = (0, 0)
        self.font = ("Segoe UI", 10, "bold") if IS_WIN else ("TkDefaultFont", 10, "bold")
        self.on_dismiss = None
        self.c.bind("<Button-1>", lambda e: self.dismiss())

    def dismiss(self):
        self.hush()
        cb, self.on_dismiss = self.on_dismiss, None
        if cb:
            cb()

    def say(self, text, seconds=3.0):
        c = self.c
        c.delete("all")
        tid = c.create_text(0, 0, text=text, font=self.font, anchor="nw", width=240, fill="#231f26")
        x1, y1, x2, y2 = c.bbox(tid)
        pad, k, tail = 9, 4, 8
        w, h = (x2 - x1) + 2 * pad, (y2 - y1) + 2 * pad
        pts = [k, 0, w - k, 0, w - k, 2, w - 2, 2, w - 2, k, w, k, w, h - k, w - 2, h - k, w - 2, h - 2,
               w - k, h - 2, w - k, h, k, h, k, h - 2, 2, h - 2, 2, h - k, 0, h - k, 0, k, 2, k, 2, 2, k, 2]
        c.create_polygon(pts, fill="#231f26", outline="")
        c.create_rectangle(2, 2, w - 3, h - 3, fill="#fffdf6", outline="")
        mx = w // 2
        c.create_polygon(mx - 7, h - 3, mx + 7, h - 3, mx, h + tail - 1, fill="#231f26", outline="")
        c.create_polygon(mx - 4, h - 3, mx + 4, h - 3, mx, h + tail - 5, fill="#fffdf6", outline="")
        c.coords(tid, pad, pad)
        c.tag_raise(tid)
        self.size = (w + 1, h + tail + 1)
        c.configure(width=self.size[0], height=self.size[1])
        self.until = time.monotonic() + seconds
        if not self.shown or PREFS["topmost"]:
            overlay_show(self.win, beside=self.owner.win if self.owner else None)
            self.shown = True

    def follow(self, cx, top, area):
        if not self.until:
            return
        if time.monotonic() > self.until:
            self.hush()
            return
        w, h = self.size
        x = min(max(cx - w // 2, area[0] + 2), area[2] - w - 2)
        y = max(top - h, area[1])
        self.win.geometry(f"{w}x{h}+{int(x)}+{int(y)}")

    def hush(self):
        self.until = 0.0
        if self.shown:
            overlay_hide(self.win)
            self.shown = False

    def destroy(self):
        self.win.destroy()


# ---------------------------------------------------------------- the trash can

class TrashCan:
    def __init__(self, app):
        self.app = app
        self.s = Sprites("_trashcan", app.scale, app.settings["style"])
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)      # resized per container in fit_window()
        self.anim = Anim(self.s)
        self.kind = app.settings.get("container", "can")
        if self.kind not in self.containers():
            self.kind = "can"
        self.anim.play(f"{self.kind}_idle")
        self.fit_window()
        self.occ_anim = None
        self.fire_until = 0.0       # dumpster fire
        self.smoke_until = 0.0
        self.x = 0.0
        self.y = 0.0
        self.occupant = None        # critter inside the can
        self.mode = None            # None | "dig" | "hide"
        self.percher = None         # bird standing on the lid
        self.rattle_until = 0.0
        self.drag = None
        self.area = app.area
        self.bind_events()

    def bind_events(self):
        app = self.app
        lbl = self.win.label
        lbl.bind("<ButtonPress-1>", self.on_press)
        lbl.bind("<B1-Motion>", self.on_motion)
        lbl.bind("<ButtonRelease-1>", self.on_release)
        lbl.bind("<Button-3>", lambda e: app.open_menu(e, self.occupant or self.percher or app.any_critter()))

    def rebuild_window(self):
        """A fresh window (e.g. after Explorer restarted and took the behind-the-icons one with it)."""
        old = self.win
        try:
            old.win.destroy()
        except tk.TclError:
            pass
        self.win = SpriteWindow(self.app.root, self.s.w, self.s.h)
        self.fit_window()
        self.bind_events()
        self.win.img = None

    def rescale(self):
        cx = self.cx()
        self.s.load(self.app.scale, self.app.settings["style"])
        self.fit_window()
        self.x = cx - self.win.w / 2
        if self.occ_anim:
            self.win.img = None
        self.ground()

    def fit_window(self):
        """The dumpster is bigger than the other containers, so the window is sized per container."""
        fw, fh = self.containers().get(self.kind, {}).get("frame_size") or self.s.meta["frame_size"]
        self.win.resize(fw * self.s.scale, fh * self.s.scale)

    def cx(self):
        return self.x + self.win.w / 2

    def spot_for(self, critter):
        """Window x that centres a critter on the container."""
        return self.cx() - critter.w / 2

    def place_default(self, saved_x):
        a = self.app.area
        x = saved_x if saved_x is not None else a[2] - self.win.w - 160
        self.x = min(max(x, a[0]), a[2] - self.win.w)
        self.ground()

    def ground(self):
        self.area = work_area_at(self.app.root, self.x + self.win.w / 2, self.y + self.win.h / 2)
        self.y = self.area[3] - self.win.h + self.s.scale
        self.x = min(max(self.x, self.area[0]), self.area[2] - self.win.w)

    def containers(self):
        """{"can": {...}, "dumpster": {...}, "bin": {...}} from pets/_trashcan/pet.json."""
        return self.s.meta.get("containers") or {"can": {"name": "Trash can", "perch_row": 7}}

    def perch_y(self, critter_scale):
        """Window y for a bird whose feet should stand on the lid (or its handle)."""
        row = self.containers().get(self.kind, {}).get("perch_row", self.s.meta.get("perch_row", 7))
        return self.y + row * self.s.scale - FEET_ROW * critter_scale

    # ---- which container, and setting it on fire
    def can_burn(self):
        return bool(self.containers().get(self.kind, {}).get("fire"))

    def burning(self):
        return time.monotonic() < self.fire_until

    def smoking(self):
        return time.monotonic() < self.smoke_until

    def set_kind(self, kind):
        if kind not in self.containers() or kind == self.kind:
            return
        self.fire_until = self.smoke_until = 0.0
        if self.occupant:
            self.occupant.evict()
        if self.percher:
            self.percher.evict()
        cx = self.cx()
        self.kind = kind
        self.fit_window()
        self.x = cx - self.win.w / 2
        self.ground()
        self.win.img = None
        self.rattle(0.4)

    def start_fire(self, seconds=22):
        if not self.can_burn() or not self.visible:
            return
        if self.occupant:
            self.occupant.emerge(self.occupant.line("fire", "FIRE!!"))
        if self.percher:
            self.percher.leave_perch()
        self.fire_until = time.monotonic() + seconds
        self.smoke_until = self.fire_until + 6
        self.app.fire_alarm()

    def put_out(self, quiet=False):
        if self.burning():
            self.fire_until = time.monotonic()
            self.smoke_until = self.fire_until + (0 if quiet else 5)

    @property
    def visible(self):
        return self.app.settings["show_can"]

    def free(self):
        return self.visible and self.occupant is None and self.percher is None and not self.burning()

    def occupy(self, critter, mode):
        self.occupant, self.mode = critter, mode
        self.occ_anim = Anim(critter.s)
        name = f"{self.kind}_{'dig' if mode == 'dig' else 'peek'}"
        if name not in critter.s.anims:        # a pest drawn before this container existed
            name = "can_dig" if mode == "dig" else "can_peek"
        self.occ_anim.play(name)

    def vacate(self):
        self.occupant, self.mode, self.occ_anim = None, None, None

    def rattle(self, seconds=0.5):
        self.rattle_until = time.monotonic() + seconds

    def update(self, dt):
        if not self.visible or self.app.covered(self.x + self.win.w / 2, self.y + self.win.h / 2):
            self.win.hide()
            return
        self.win.unhide()
        k = self.kind
        if self.burning() and self.can_burn() and "dumpster_fire" in self.s.anims:
            self.anim.play("dumpster_fire")
            self.anim.step(dt)
            img = self.anim.image("r")
        elif self.smoking() and self.can_burn() and "dumpster_smoke" in self.s.anims and not self.occupant:
            self.anim.play("dumpster_smoke")
            self.anim.step(dt)
            img = self.anim.image("r")
        elif self.occupant and self.occ_anim:
            self.occ_anim.step(dt)
            img = self.occ_anim.image("r")
        else:
            self.anim.play(f"{k}_rattle" if time.monotonic() < self.rattle_until else f"{k}_idle")
            self.anim.step(dt)
            img = self.anim.image("r")
        self.win.show(img)
        self.win.move(self.x, self.y)

    # dragging the can around
    def on_press(self, e):
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def on_motion(self, e):
        if not self.drag:
            return
        sx, sy, ox, oy, moved = self.drag
        if moved or abs(e.x_root - sx) + abs(e.y_root - sy) > 5:
            self.drag = (sx, sy, ox, oy, True)
            self.x = ox + e.x_root - sx
            self.y = oy + e.y_root - sy

    def on_release(self, e):
        if not self.drag:
            return
        moved = self.drag[4]
        self.drag = None
        if moved:
            self.ground()
            self.app.settings["can_x"] = int(self.x)
            save_settings(self.app.settings)
        else:
            self.rattle()
        if self.occupant:
            self.occupant.evict()
        if self.percher:
            self.percher.evict()


# ---------------------------------------------------------------- critters

# ---------------------------------------------------------------- weather (optional; Open-Meteo.com, no API key)

WEATHER_MODES = [("clear", "Always sunny"), ("cloudy", "Always cloudy"), ("drizzle", "Always drizzly"),
                 ("rain", "Always rainy"), ("storm", "Always stormy (no flashes)"), ("hail", "Always hailing"),
                 ("snow", "Always snowy"), ("blizzard", "Always a blizzard"), ("fog", "Always foggy"),
                 ("windy", "Always windy"), ("hot", "Always a heatwave"), ("petals", "Always cherry blossom season"),
                 ("starry", "Always a starry night")]
# WMO weather interpretation codes -> (kind, intensity 0..1, short description)
WMO = {0: ("clear", 0, "Clear"), 1: ("clear", 0, "Mainly clear"), 2: ("cloudy", 0, "Partly cloudy"),
       3: ("cloudy", 0, "Overcast"), 45: ("fog", 0.8, "Fog"), 48: ("fog", 0.9, "Freezing fog"),
       51: ("rain", 0.3, "Light drizzle"), 53: ("rain", 0.4, "Drizzle"), 55: ("rain", 0.5, "Heavy drizzle"),
       56: ("rain", 0.4, "Freezing drizzle"), 57: ("rain", 0.5, "Freezing drizzle"),
       61: ("rain", 0.45, "Light rain"), 63: ("rain", 0.7, "Rain"), 65: ("rain", 1.0, "Heavy rain"),
       66: ("rain", 0.5, "Freezing rain"), 67: ("rain", 0.9, "Freezing rain"),
       71: ("snow", 0.35, "Light snow"), 73: ("snow", 0.6, "Snow"), 75: ("snow", 1.0, "Heavy snow"),
       77: ("snow", 0.3, "Snow grains"), 80: ("rain", 0.5, "Rain showers"), 81: ("rain", 0.75, "Rain showers"),
       82: ("rain", 1.0, "Violent rain showers"), 85: ("snow", 0.5, "Snow showers"), 86: ("snow", 0.9, "Snow showers"),
       95: ("storm", 0.9, "Thunderstorm"), 96: ("storm", 1.0, "Thunderstorm with hail"),
       97: ("storm", 1.0, "Heavy thunderstorm"), 99: ("storm", 1.0, "Thunderstorm with hail")}
WEATHER_LINES = {
    "rain": ["ugh. wet.", "*shakes off*", "the trash is getting soggy", "rain! hide the snacks", "drip. drip. drip."],
    "storm": ["*rumble* nope. nope.", "big storm. staying in the bin.", "the sky is yelling again",
              "this is a lid-down kind of day"],
    "snow": ["snow!! *pounces on a flake*", "cold paws. cold paws.", "winter trash wonderland",
             "*catches a snowflake*"],
    "fog": ["who's there? ...oh. me.", "can't see the trash. can smell it though", "spooky out", "*squints*"],
    "windy": ["*fur goes sideways*", "hold onto your snacks!", "the wind took my napkin", "WHOOSH"],
    "hot": ["too hot. melting.", "*sprawls flat*", "is the trash can shady? asking for me", "need a cold puddle"],
    "cold": ["brr.", "*fluffs up*", "cold. need a warm bin.", "my nose is an ice cube"],
    "night": ["night shift begins", "*yawns*", "the mushrooms are glowing", "dark out. good trash weather."],
    "clear": ["nice day for trash.", "sunshine on my rump", "*basks*", "good day to be a pest"],
    "cloudy": ["grey day. cosy day.", "clouds are just sky trash", "*looks up* hm."],
    "hail": ["OW. ow. sky rocks!", "*hides under the lid*", "ice pebbles?! from the SKY?", "hail no."],
    "petals": ["*achoo*", "pretty sky confetti", "*wears a petal hat*", "spring trash is the best trash"],
    "rainbow": ["ooh. a rainbow.", "is there trash at the end of it?", "*stares at the rainbow*"],
}
SPECIES_WEATHER = {
    "cat": {"rain": ["absolutely not going out in that.", "*glares at the rain*"],
            "snow": ["cold floor. disgusting.", "*shakes each paw*"]},
    "crow": {"rain": ["wet feathers. rude.", "caw. (soggy)"], "windy": ["wheee- *tumbles*"]},
    "magpie": {"rain": ["my shiny things will rust!"]},
    "seagull": {"windy": ["MINE! (the wind)", "*hovers in place, smug*"], "rain": ["just like home"]},
    "possum": {"cold": ["*plays dead to save energy*"], "storm": ["*faints dramatically*"]},
    "jimothy": {"rain": ["Jimothy does not do wet.", "*round and damp*"], "snow": ["*makes a jimothy-shaped snow angel*"]},
    "rat": {"rain": ["*squeak* soggy whiskers"], "cold": ["*squeak* brrr"]},
}


class WeatherNow:
    def __init__(self, kind="clear", intensity=0.0, windy=False, hot=False, cold=False, night=False,
                 temp=None, text="", hail=False, petals=False):
        self.kind, self.intensity = kind, intensity
        self.windy, self.hot, self.cold, self.night = windy, hot, cold, night
        self.temp, self.text = temp, text
        self.hail, self.petals = hail, petals

    def wet(self):
        return self.kind in ("rain", "storm")

    def key(self):
        """The one thing worth remarking on, most dramatic first."""
        for k, on in (("hail", self.hail), ("storm", self.kind == "storm"), ("snow", self.kind == "snow"),
                      ("rain", self.kind == "rain"), ("fog", self.kind == "fog"), ("petals", self.petals),
                      ("windy", self.windy), ("hot", self.hot), ("cold", self.cold), ("night", self.night)):
            if on:
                return k
        return self.kind

    def speed(self):
        return 0.75 if self.kind == "snow" else 0.8 if self.hot else 1.0

    def effects(self):
        return True                         # every kind of weather has something to show now


class Weather:
    """Where the weather comes from: off, the user's town (Open-Meteo, fetched in the background about every
    30 minutes), or a fixed mood picked from the menu."""
    API = "https://api.open-meteo.com/v1/forecast"
    GEO = "https://geocoding-api.open-meteo.com/v1/search"
    EVERY = 30 * 60

    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.data = None
        self.fetched_at = 0.0
        self.next_fetch = 0.0
        self.busy = False
        self.error = None
        self.last_key = None

    @staticmethod
    def get_json(url, timeout=10):
        req = urllib.request.Request(url, headers={"User-Agent": f"DesktopPests/{VERSION}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    @classmethod
    def search_url(cls, name):
        return cls.GEO + "?" + urllib.parse.urlencode({"name": name, "count": 8, "language": "en", "format": "json"})

    def mode(self):
        return self.app.settings["weather"]

    def now(self):
        """The weather the pests should react to right now, or None (weather off / not known yet)."""
        m = self.mode()
        if m == "off":
            return None
        if m == "local":
            if self.data is not None and time.time() - self.fetched_at < 3 * 3600:
                return self.data
            return None
        hour = time.localtime().tm_hour
        night = hour >= 20 or hour < 6
        return {"clear": WeatherNow("clear", night=night), "cloudy": WeatherNow("cloudy", 0.7, night=night),
                "drizzle": WeatherNow("rain", 0.3, night=night), "rain": WeatherNow("rain", 0.7, night=night),
                "storm": WeatherNow("storm", 1.0, windy=True, night=night),
                "hail": WeatherNow("storm", 0.9, night=night, hail=True),
                "snow": WeatherNow("snow", 0.7, cold=True, night=night),
                "blizzard": WeatherNow("snow", 1.0, windy=True, cold=True, night=night),
                "fog": WeatherNow("fog", 0.85, night=night), "windy": WeatherNow("clear", windy=True, night=night),
                "hot": WeatherNow("clear", hot=True, night=night),
                "petals": WeatherNow("clear", night=night, petals=True),
                "starry": WeatherNow("clear", night=True)}.get(m)

    def parse(self, j):
        c = j["current"]
        code = int(c.get("weather_code") or 0)
        kind, inten, text = WMO.get(code, ("cloudy", 0, "Cloudy"))
        temp = c.get("temperature_2m")
        wind = c.get("wind_speed_10m") or 0
        if kind == "cloudy":
            inten = max(0.3, min(1.0, (c.get("cloud_cover") or 60) / 100))
        return WeatherNow(kind, inten, windy=wind >= 30 or (kind == "storm" and code != 96 and code != 99),
                          hot=temp is not None and temp >= 30, cold=temp is not None and temp <= -2,
                          night=not c.get("is_day", 1), temp=temp, text=text, hail=code in (96, 99))

    def refresh_now(self):
        self.next_fetch = 0.0
        self.data = None
        self.error = None

    def fetch(self):
        s = self.app.settings
        self.busy = True
        url = self.API + "?" + urllib.parse.urlencode({
            "latitude": f"{float(s['weather_lat']):.2f}", "longitude": f"{float(s['weather_lon']):.2f}",
            "current": "temperature_2m,is_day,precipitation,weather_code,cloud_cover,wind_speed_10m",
            "timezone": "auto"})

        def work():
            try:
                self.q.put(("ok", Weather.get_json(url)))
            except Exception as e:                 # offline, timeout, bad reply: try again later
                self.q.put(("err", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def tick(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.busy = False
                if kind == "ok":
                    try:
                        self.data = self.parse(payload)
                        self.fetched_at = time.time()
                        self.error = None
                        self.next_fetch = time.time() + self.EVERY
                    except (KeyError, TypeError, ValueError) as e:
                        self.error = f"unexpected reply ({e})"
                        self.next_fetch = time.time() + 10 * 60
                else:
                    self.error = payload
                    self.next_fetch = time.time() + 10 * 60
                    log_error(f"weather: {payload}")
        except queue.Empty:
            pass
        s = self.app.settings
        if self.mode() == "local" and s["weather_lat"] is not None and not self.busy and time.time() >= self.next_fetch:
            self.fetch()
        wx = self.now()
        key = wx.key() if wx else None
        if key != self.last_key:
            if key and self.last_key is not None:
                self.app.weather_changed(wx)
                # the rain has stopped and it's daytime: rainbow!
                if self.last_key in ("rain", "storm", "hail") and not wx.wet() and not wx.night \
                        and wx.kind in ("clear", "cloudy"):
                    self.app.sky.rainbow()
            self.last_key = key

    def status(self):
        """One line for the menu."""
        m = self.mode()
        if m != "local":
            return None
        if self.data is not None:
            t = self.data.temp
            temp = f", {t:.0f}°C / {t * 9 / 5 + 32:.0f}°F" if t is not None else ""
            return f"Now: {self.data.text}{temp}"
        if self.error:
            return "Couldn't reach the weather service (will retry)"
        return "Looking up the weather..."


class WeatherPlaceWindow:
    """Type a town, pick it from the matches. Only its rough coordinates are kept."""

    def __init__(self, app):
        self.app = app
        self.win = None
        self.q = queue.Queue()
        self.results = []

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        bg = "#fffdf6"
        w = self.win = tk.Toplevel(self.app.root)
        w.title("Weather location")
        w.configure(bg=bg, padx=14, pady=12)
        w.resizable(False, False)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(w, text="Your town or city (add a country or state if there are several, e.g. \"Portland, Oregon\"):",
                 bg=bg, wraplength=360, justify="left").pack(anchor="w")
        row = tk.Frame(w, bg=bg)
        row.pack(fill="x", pady=6)
        self.entry = tk.Entry(row, width=32)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.insert(0, self.app.settings["weather_place"].split(",")[0])
        self.entry.bind("<Return>", lambda e: self.search())
        tk.Button(row, text="Search", command=self.search).pack(side="left", padx=(6, 0))
        self.lst = tk.Listbox(w, height=6, width=50, activestyle="none")
        self.lst.pack(fill="x")
        self.lst.bind("<<ListboxSelect>>", lambda e: self.use_btn.configure(state="normal"))
        self.lst.bind("<Double-Button-1>", lambda e: self.use())
        self.status = tk.Label(w, text="", bg=bg, fg="#8a5a2b")
        self.status.pack(anchor="w", pady=(4, 0))
        tk.Label(w, text="Desktop Pests will check the weather for this place at open-meteo.com about every "
                         "30 minutes. Only the town's rough coordinates are sent. "
                         "Weather data by Open-Meteo.com (CC BY 4.0).",
                 bg=bg, fg="#6f6a74", wraplength=360, justify="left", font=ui_font(8)).pack(anchor="w", pady=(6, 8))
        btns = tk.Frame(w, bg=bg)
        btns.pack(fill="x")
        self.use_btn = tk.Button(btns, text="Use this place", state="disabled", command=self.use)
        self.use_btn.pack(side="right")
        tk.Button(btns, text="Cancel", command=w.destroy).pack(side="right", padx=6)
        self.entry.focus_set()

    def search(self):
        name = self.entry.get().strip()
        if not name:
            return
        self.status.configure(text="Searching...")
        url = Weather.search_url(name)

        def work():
            try:
                self.q.put(("ok", Weather.get_json(url).get("results") or []))
            except Exception as e:
                self.q.put(("err", str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.win.after(100, self.poll)

    def poll(self):
        try:
            kind, payload = self.q.get_nowait()
        except queue.Empty:
            if self.win is not None and self.win.winfo_exists():
                self.win.after(100, self.poll)
            return
        if self.win is None or not self.win.winfo_exists():
            return
        self.lst.delete(0, "end")
        if kind != "ok":
            self.status.configure(text="Couldn't reach the weather service. Check your connection and try again.")
            return
        self.results = payload
        for r in payload:
            self.lst.insert("end", self.label(r))
        self.status.configure(text="" if payload else "No matches -- try adding the country.")
        self.use_btn.configure(state="disabled")

    @staticmethod
    def label(r):
        return ", ".join(x for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)

    def use(self):
        sel = self.lst.curselection()
        if not sel:
            return
        r = self.results[sel[0]]
        s = self.app.settings
        s["weather_lat"], s["weather_lon"] = round(float(r["latitude"]), 2), round(float(r["longitude"]), 2)
        s["weather_place"] = self.label(r)
        s["weather"] = "local"
        save_settings(s)
        self.app.weather.refresh_now()
        self.win.destroy()


# ---------------------------------------------------------------- taskbar bands: mossy ground, weather effects

class Band:
    """Click-through overlay windows along the bottom of each monitor the pests use, kept beneath the pests.
    Subclasses say when they're wanted and build one window per monitor."""

    def __init__(self, app):
        self.app = app
        self.strips = []           # {"area", "win", "shown", ...}
        self.sig = None

    def areas(self):
        a = self.app
        return list(a.monitors) if a.multi_monitor() else [a.primary]

    def wanted(self):
        return not self.app.snoozed() and not self.app.quitting

    def signature(self):
        return (tuple(map(tuple, self.areas())), self.app.scale, self.app.settings["style"], self.embed_wanted())

    def sync(self):
        """Build, rebuild or remove the windows to match the settings, monitors, size and art style."""
        if not self.wanted():
            self.clear()
            return
        sig = self.signature()
        if sig == self.sig:
            return
        self.clear()
        self.sig = sig
        for area in self.areas():
            st = self.build(area)
            st["win"].update_idletasks()
            click_through(st["win"])
            if self.embed_wanted() and embed_behind_icons(st["win"]):
                ox, oy = embed_offset(st["win"])
                g = st["win"].winfo_geometry()            # "WxH+X+Y" as built, in screen coordinates
                size, x, y = g.split("+")[0], st["gx"], st["gy"]
                st["win"].geometry(f"{size}+{int(x - ox)}+{int(y - oy)}")
            st.update(area=area, shown=True)
            self.strips.append(st)
        self.restack()

    def embed_wanted(self):
        return IS_WIN and not PREFS["topmost"] and self.app.settings["decor_behind_icons"]

    def build(self, area):
        raise NotImplementedError

    def restack(self):
        """Always-on-top: the top band, with the app re-lifting the pests over them.
        Otherwise: the very bottom, so they sit on the desktop like part of the wallpaper."""
        top = self.on_top()
        for st in self.strips:
            win = st["win"]
            if is_embedded(win):
                continue
            try:
                win.attributes("-topmost", top)
            except tk.TclError:
                pass
            h = overlay_hwnd(win) if IS_WIN else None
            if h:
                try:
                    _user32.SetWindowPos(h, HWND_TOPMOST if top else HWND_BOTTOM, 0, 0, 0, 0, SWP_QUIET)
                except OSError:
                    pass
                click_through(win)
            elif not top:
                win.lower()
        self.app.last_lift = 0.0            # pests and the can go back on top right away

    def update(self):
        """Duck out on a monitor showing a fullscreen app, like the pests do."""
        for st in self.strips:
            a = st["area"]
            show = not self.app.covered((a[0] + a[2]) / 2, a[3] - 2)
            if show != st["shown"]:
                st["shown"] = show
                if show:
                    overlay_show(st["win"])
                    self.restack()
                else:
                    overlay_hide(st["win"])

    def on_top(self):
        return PREFS["topmost"]

    def lift(self):
        if not self.on_top():
            return
        for st in self.strips:
            if st["shown"]:
                st["win"].lift()

    def clear(self):
        for st in self.strips:
            try:
                st["win"].destroy()
            except tk.TclError:
                pass
        self.strips = []
        self.sig = None


class Ground(Band):
    """Optional mossy strip (moss, grass, toadstools, glowing mushrooms) along the top edge of the taskbar.
    With weather on it turns wet, snowy, leafy or night-glowy to match."""

    def wanted(self):
        return self.app.settings["ground"] and super().wanted()

    def variant(self):
        wx = self.app.weather.now()
        if not wx:
            return "moss"
        if wx.kind == "snow":
            return "snow"
        if wx.wet():
            return "wet"
        if wx.windy:
            return "leaves"
        return "night" if wx.night else "moss"

    def signature(self):
        return super().signature() + (self.variant(),)

    def build(self, area):
        sp = Sprites("_ground", self.app.scale, self.app.settings["style"])
        v = self.variant()
        name = "moss" if v == "moss" else f"moss_{v}"
        tile = sp.get(name, "r") if (name, "r") in sp.images else sp.get("moss", "r")
        w, h = int(area[2] - area[0]), sp.h
        img = tk.PhotoImage(width=w, height=h)
        img.tk.call(img, "copy", tile, "-to", 0, 0, w, h)          # tiles the 128-px design across
        win = make_overlay(self.app.root)
        tk.Label(win, image=img, bg=KEY, bd=0, padx=0, pady=0, highlightthickness=0).pack()
        # bottom row sits on the taskbar's top edge, exactly like the pests' and the can's
        gx, gy = int(area[0]), int(area[3] - h + sp.scale)
        win.geometry(f"{w}x{h}+{gx}+{gy}")
        return {"win": win, "img": img, "gx": gx, "gy": gy}


class WeatherArt:
    """The weather's sprites (pets/_weather) in the current art style: crisp pixel art zoomed up like the pests,
    or painted sprites at the nearest painted scale. Big see-through ones (clouds, fog, sun shafts, rainbow) only
    come at painted scales 2 and 3 and are zoomed for larger sizes."""

    def __init__(self):
        self.key = None
        self.cache = {}
        self.style = "pixel"
        self.slants = [0.0, 0.15, 0.3, 0.45, 0.6]

    def load(self, style, scale):
        if (style, scale) == self.key:
            return
        self.key, self.cache = (style, scale), {}
        base = os.path.join(pets_dir(), "_weather")
        try:
            with open(os.path.join(base, "pet.json"), encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            meta = {}
        self.slants = meta.get("slants", self.slants)
        self.big = set(meta.get("big", []))
        self.scale = scale
        # the chosen style's weather if there is one, else the painted weather for any non-pixel style
        self.style = "pixel"
        if style != "pixel":
            for cand in (style, "painted"):
                if os.path.isdir(os.path.join(base, "styles", cand)):
                    self.style = cand
                    break
        pdir = os.path.join(base, "styles", self.style)
        self.base = base
        if self.style != "pixel":
            try:
                with open(os.path.join(pdir, "style.json"), encoding="utf-8") as f:
                    sj = json.load(f)
            except (OSError, ValueError):
                sj = {}
            self.small_scales = sj.get("scales", [2, 3, 4, 6])
            self.big_scales = sj.get("big_scales", [2, 3])

    def pick(self, scales):
        """(painted scale, zoom) closest to the wanted size, preferring no zoom."""
        best = min(((ps, z) for ps in scales for z in (1, 2, 3)),
                   key=lambda pz: (abs(pz[0] * pz[1] - self.scale), pz[1]))
        return best

    def get(self, name):
        if name in self.cache:
            return self.cache[name]
        img = None
        try:
            if self.style == "pixel":
                path, zoom = os.path.join(self.base, "frames", f"{name}.png"), self.scale
            else:
                ps, zoom = self.pick(self.big_scales if name in self.big else self.small_scales)
                path = os.path.join(self.base, "styles", self.style, "frames", str(ps), f"{name}.png")
            if os.path.exists(path):
                img = tk.PhotoImage(file=path)
                if zoom > 1:
                    img = img.zoom(zoom)
        except tk.TclError as e:
            log_error(f"weather sprite {name}: {e}")
        self.cache[name] = img
        return img


class Sky(Band):
    """Weather effects over the whole screen (each monitor's work area), behind the pests and click-through:
    rain with splashes, ripples and drops running down the glass; hail that bounces; snow in three depths that
    piles up along the taskbar; blizzards and gusts; drifting fog banks and clouds; sun shafts and glints; blowing
    leaves and litter; cherry blossom petals; fireflies and shooting stars at night; a rainbow after the rain.
    Never any lightning flashes. Calm mode halves everything. With "weather over my windows" off it stays on the
    desktop, behind your windows."""
    FPS = 25
    RAINBOW_SECS = 90

    def __init__(self, app):
        super().__init__(app)
        self.acc = 0.0
        self.rainbow_until = 0.0
        self.lite = False          # set automatically if the PC can't keep up: half the particles, fewer frames
        self.lag = 0.0
        self.battery = False       # on battery / Energy Saver: lighter too
        self.next_power = 0.0
        # window-aware weather (reads window positions only)
        self.window_source = app_window_rects
        self.art = WeatherArt()
        self.wins = []             # [(hwnd, l, t, r, b)], top of the stack first
        self.rects = {}            # hwnd -> (l, t, r, b)
        self.exposed = {}          # hwnd -> [(x0, x1)]: stretches of its top edge no other window covers
        self.piles = {}            # hwnd -> snow depth per 8 px along its top edge
        self.wet = {}              # hwnd -> how wet its top edge is (beads and drips)
        self.next_poll = 0.0
        self.next_draw = 0.0
        self.next_decay = 0.0

    def rainbow(self):
        self.rainbow_until = time.monotonic() + self.RAINBOW_SECS
        c = random.choice(self.app.available_critters() or [None])
        if c is not None and not c.hidden:
            c.say(random.choice(WEATHER_LINES["rainbow"]), 3.0)

    def rainbow_on(self):
        return time.monotonic() < self.rainbow_until

    def wanted(self):
        wx = self.app.weather.now()
        return bool(wx and self.app.settings["weather_sky"]) and super().wanted()

    def on_top(self):
        return PREFS["topmost"] and self.app.settings["weather_front"]

    def embed_wanted(self):
        # behind-windows mode, or "weather over my windows" switched off: the weather goes behind the icons too
        return IS_WIN and self.app.settings["decor_behind_icons"] and not self.on_top()

    def signature(self):
        wx = self.app.weather.now()
        w = (wx.kind, wx.windy, round(wx.intensity, 1), wx.night, wx.hot, wx.hail, wx.petals) if wx else None
        return super().signature() + (w, self.app.settings["calm"], self.rainbow_on(), self.lite or self.battery)

    # ------------------------------------------------------------ building

    def build(self, area):
        x0, y0 = int(area[0]), int(area[1])
        w, h = int(area[2] - area[0]), int(area[3] - area[1])
        win = make_overlay(self.app.root)
        c = tk.Canvas(win, width=w, height=h, bg=KEY, bd=0, highlightthickness=0)
        c.pack()
        win.geometry(f"{w}x{h}+{x0}+{y0}")
        st = {"win": win, "canvas": c, "w": w, "h": h, "parts": [], "pools": {}, "t": 0.0, "gx": x0, "gy": y0,
              "R": random.Random(x0 * 7 + y0 + 11), "next_star": 4.0, "pile": None}
        wx = self.app.weather.now()
        sc = self.app.scale
        # how much of everything: by screen area, weather intensity, calm mode
        st["k"] = (w * h) / (1920 * 1032) * (0.5 if self.app.settings["calm"] else 1.0) * \
            (0.5 if (self.lite or self.battery) else 1.0)
        st.update(cols={}, pile_ids=[], bead_ids=[], settled=[], extra=[])
        self.art.load(self.app.settings["style"], sc)
        if wx.wet() and self.img("drip") is not None:
            self.pool(st, "drip", 16, lambda: c.create_image(0, 0, image=self.img("drip"), state="hidden"))
        st["wind"] = (0.5 if wx.kind == "snow" else 0.35) if wx.windy else 0.08
        st["gust"] = 0.6 if wx.windy else 0.15
        if self.rainbow_on():
            self.add_rainbow(st)
        if wx.kind in ("cloudy", "rain", "storm", "snow") or wx.hail:
            self.add_clouds(st, wx)
        if wx.kind == "fog":
            self.add_fog(st, wx)
        if wx.kind == "clear" and not wx.night:
            self.add_sun(st, wx)
        if wx.night and wx.kind in ("clear", "cloudy"):
            self.add_night(st, wx)
        if wx.wet():
            self.add_rain(st, wx)
        if wx.hail:
            self.add_hail(st, wx)
        if wx.kind == "snow":
            self.add_snow(st, wx)
        if wx.windy and wx.kind in ("clear", "cloudy"):
            self.add_litter(st, wx)
        if wx.petals:
            self.add_petals(st, wx)
        self.index_strip(st)
        return st

    def n(self, st, base, intensity=1.0):
        return max(2, int(base * st["k"] * max(0.3, intensity)))

    def pool(self, st, name, size, make):
        st["pools"][name] = [{"id": make(), "until": 0.0} for _ in range(size)]

    def img(self, name):
        return self.art.get(name)

    def slant_bin(self, wind, current=None):
        slants = self.art.slants
        k = min(range(len(slants)), key=lambda i: abs(slants[i] - wind))
        if current is not None and k != current and abs(slants[current] - wind) < 0.1:
            return current                      # a little hysteresis, so gusts don't flicker the sprites
        return k

    def add_rain(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        storm = wx.kind == "storm"
        drizzle = wx.intensity < 0.4
        n = self.n(st, 620 if storm else 450, wx.intensity)
        st["rain_bin"] = self.slant_bin(st["wind"])
        shares = ((0.5, 0.7), (0.4, 0.9), (0.1, 1.15)) if drizzle else ((0.35, 0.7), (0.4, 0.9), (0.25, 1.15))
        for layer, (share, spd) in enumerate(shares):
            im = self.img(f"rain_{layer}_{st['rain_bin']}")
            if im is None:
                continue
            for _ in range(max(1, int(n * share))):
                vy = h * R.uniform(0.95, 1.25) * spd * (1.25 if storm else 0.8 if drizzle else 1.0)
                p = {"t": "rain", "layer": layer, "x": R.uniform(-w * 0.2, w), "y": R.uniform(-h, h), "vy": vy}
                p["id"] = c.create_image(p["x"], p["y"], image=im, anchor="se")
                st["parts"].append(p)
        sp = self.img("splash_0")
        if sp is not None:
            self.pool(st, "splash", 24, lambda: c.create_image(0, 0, image=sp, anchor="s", state="hidden"))
        pixel = self.art.style == "pixel"
        self.pool(st, "ripple", 14, lambda: c.create_oval(0, 0, 0, 0, outline="#9fb6dc" if pixel else "#b4c8e6",
                                                           width=max(1, sc // 3) if pixel else 1, state="hidden"))
        # drops on the glass: sit for a moment, then run down
        for _ in range(self.n(st, 14, wx.intensity)):
            im = self.img(R.choice(("glass_s", "glass_m")))
            if im is None:
                break
            p = {"t": "glass", "x": R.uniform(0, w), "y": R.uniform(0, h * 0.85), "vy": 0.0,
                 "wait": R.uniform(0.5, 5.0), "run": R.uniform(60, 260) * sc / 3, "ran": 0.0}
            p["id"] = c.create_image(p["x"], p["y"], image=im)
            st["parts"].append(p)

    def add_hail(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 120, wx.intensity)):
            im = self.img(R.choice(("hail_s", "hail_m", "hail_m")))
            if im is None:
                return
            p = {"t": "hail", "x": R.uniform(0, w), "y": R.uniform(-h, h), "vy": h * R.uniform(1.1, 1.5),
                 "r": im.height() / 2, "vx": 0.0, "bounced": False}
            p["id"] = c.create_image(p["x"], p["y"], image=im)
            st["parts"].append(p)

    def add_snow(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        n = self.n(st, 520 if wx.windy else 360, wx.intensity)
        for layer, (share, spd) in enumerate(((0.4, 0.55), (0.4, 0.8), (0.2, 1.1))):
            for _ in range(max(1, int(n * share))):
                name = f"snow_{layer}" if layer < 2 else ("snow_3" if R.random() < 0.35 else "snow_2")
                im = self.img(name)
                if im is None:
                    continue
                p = {"t": "snow", "layer": layer, "x": R.uniform(0, w), "y": R.uniform(-h, h),
                     "vy": h * R.uniform(0.06, 0.11) * spd * (1.8 if wx.windy else 1.0), "r": im.width() / 2,
                     "ph": R.uniform(0, 6.3), "f": R.uniform(0.5, 1.4), "amp": R.uniform(10, 30) * sc / 3 * spd}
                p["id"] = c.create_image(p["x"], p["y"], image=im)
                st["parts"].append(p)
        # snow building up along the taskbar
        cols = max(8, w // 6)
        seeds = [(R.uniform(0.004, 0.02), R.uniform(0, 6.3)) for _ in range(3)]
        bumps = [sum(math.sin(i * 6 * f + ph) for f, ph in seeds) / 3 for i in range(cols + 1)]
        st["pile"] = {"id": c.create_polygon(0, 0, 0, 0, 0, 0, **self.snow_style()),
                      "bumps": bumps, "max": 9 * sc / 3 * (0.6 + wx.intensity), "grow": 150.0, "next": 0.0}

    def snow_style(self):
        """How settled snow is drawn: stepped and outlined in the pixel style, smooth in the painted one."""
        sc = self.app.scale
        if self.art.style == "pixel":
            return {"fill": "#f2f5fc", "outline": "#8fa3c8", "width": max(1, sc // 2), "smooth": False}
        return {"fill": "#f4f7fd", "outline": "#c3d0ea", "width": 1, "smooth": True}

    def snap(self, v):
        """Pixel style: settled snow lines up with the art's pixel grid."""
        if self.art.style != "pixel":
            return v
        sc = self.app.scale
        return round(v / sc) * sc

    def add_fog(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 16, wx.intensity)):
            im = self.img(f"fog_{R.randrange(3)}")
            if im is None:
                return
            pw, ph = im.width(), im.height()
            y = h * (0.12 + 0.88 * R.random() ** 0.6) - ph * 0.5          # thicker towards the bottom
            p = {"t": "drift", "x": R.uniform(-pw, w), "y": y, "pw": pw, "vx": R.uniform(8, 26) * R.choice((-1, 1))}
            p["id"] = c.create_image(p["x"], p["y"], image=im, anchor="nw")
            st["parts"].append(p)

    def add_clouds(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        shade = "dark" if (wx.wet() or wx.hail) else "light"
        for _ in range(self.n(st, 7 if wx.kind == "cloudy" else 6, max(0.5, wx.intensity))):
            im = self.img(f"cloud_{shade}_{R.randrange(3)}")
            if im is None:
                return
            pw = im.width()
            p = {"t": "drift", "x": R.uniform(-pw, w), "y": R.uniform(-0.04, 0.2) * h, "pw": pw,
                 "vx": R.uniform(6, 18) * (2.5 if wx.windy else 1.0)}
            p["id"] = c.create_image(p["x"], p["y"], image=im, anchor="nw")
            st["parts"].append(p)

    def add_sun(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        side = R.choice("lr")
        im = self.img(f"rays{'_hot' if wx.hot else ''}_{side}")
        if im is not None:
            c.create_image(0 if side == "l" else w, 0, image=im, anchor="nw" if side == "l" else "ne")
        for _ in range(self.n(st, 40 if wx.hot else 28)):
            p = {"t": "glint", "x": R.uniform(0, w), "y": R.uniform(0, h), "ph": R.uniform(0, 6.3),
                 "f": R.uniform(1.2, 3.0), "vx": R.uniform(-6, 6), "vy": R.uniform(-10, -3), "fr": -1}
            p["id"] = c.create_image(p["x"], p["y"], image=self.img("glint_0"), state="hidden")
            st["parts"].append(p)

    def add_night(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 46)):
            p = {"t": "firefly", "x": R.uniform(0, w), "y": R.uniform(0.55, 0.98) * h, "ph": R.uniform(0, 6.3),
                 "f": R.uniform(0.4, 1.1), "dx": R.uniform(-1, 1), "dy": R.uniform(-1, 1), "on": None}
            p["id"] = c.create_image(p["x"], p["y"], image=self.img("firefly_off"))
            st["parts"].append(p)
        st["star_every"] = (5, 12) if self.app.settings["weather"] == "starry" else (15, 45)
        self.pool(st, "star", 2, lambda: c.create_image(0, 0, image=self.img("star_r"), state="hidden"))

    def add_litter(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 80)):
            base = f"leaf_{R.randrange(4)}_" if R.random() < 0.75 else f"paper_{R.randrange(2)}_"
            p = {"t": "leaf", "base_name": base, "fr": 0, "fall": R.random() < 0.35, "vy": h * R.uniform(0.04, 0.08),
                 "x": R.uniform(-w * 0.3, w), "base": R.uniform(0.1, 0.95) * h,
                 "vx": R.uniform(180, 420) * sc / 3, "ph": R.uniform(0, 6.3), "f": R.uniform(1.0, 2.6),
                 "amp": R.uniform(10, 50) * sc / 3, "spin": R.uniform(0, 6.3), "spins": R.uniform(3, 8)}
            p["id"] = c.create_image(p["x"], p["base"], image=self.img(base + "0"))
            st["parts"].append(p)

    def add_petals(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 170)):
            base = f"petal_{R.randrange(2)}_"
            p = {"t": "petal", "base_name": base, "fr": 0, "x": R.uniform(-w * 0.2, w), "y": R.uniform(-h, h),
                 "vy": h * R.uniform(0.05, 0.1), "vx": R.uniform(25, 70) * sc / 3, "ph": R.uniform(0, 6.3),
                 "f": R.uniform(0.8, 2.0), "amp": R.uniform(10, 30) * sc / 3, "spin": R.uniform(0, 6.3),
                 "spins": R.uniform(1.5, 4)}
            p["id"] = c.create_image(p["x"], p["y"], image=self.img(base + "0"))
            st["parts"].append(p)

    def add_rainbow(self, st):
        c, w, h = st["canvas"], st["w"], st["h"]
        im = self.img("rainbow")
        if im is not None:
            i = c.create_image(w * 0.62, h, image=im, anchor="s")
            c.tag_lower(i)
            st["rainbow"] = [i]

    # ------------------------------------------------------------ windows: what the weather lands on

    COLW = 24

    def poll_windows(self):
        wins = self.window_source() if self.app.settings["weather_windows"] else []
        prev = self.rects
        self.wins = wins
        self.rects = {w[0]: w[1:] for w in wins}
        self.exposed = {}
        for i, (hw, l, t, r, b) in enumerate(wins):
            segs = [(l, r)]
            for (_, l2, t2, r2, b2) in wins[:i]:          # windows above it that cover its top edge
                if t2 <= t < b2:
                    cut = []
                    for x0, x1 in segs:
                        if r2 <= x0 or l2 >= x1:
                            cut.append((x0, x1))
                        else:
                            if l2 > x0:
                                cut.append((x0, l2))
                            if r2 < x1:
                                cut.append((r2, x1))
                    segs = cut
            self.exposed[hw] = [sg for sg in segs if sg[1] - sg[0] >= 12]
        moved = {}
        for hw, (l, t, r, b) in self.rects.items():
            if hw in prev:
                pl, pt, pr, pb = prev[hw]
                if (l, t) != (pl, pt):
                    moved[hw] = (l - pl, t - pt)
                if (r - l) != (pr - pl) and hw in self.piles:          # resized: keep the snow that still fits
                    n = (r - l) // 8 + 1
                    old = self.piles[hw]
                    self.piles[hw] = (old + [0.0] * n)[:n]
        for d in (self.piles, self.wet):
            for hw in [hw for hw in d if hw not in self.rects]:
                del d[hw]
        for st in self.strips:
            self.index_strip(st)
            for it in list(st["settled"]):
                if it["hw"] is None:
                    continue
                if it["hw"] not in self.rects:
                    st["canvas"].delete(it["id"])
                    st["settled"].remove(it)
                elif it["hw"] in moved:
                    st["canvas"].move(it["id"], *moved[it["hw"]])
        for hw, (dx, dy) in moved.items():                 # a big shove knocks some snow off
            if abs(dx) + abs(dy) > 120 and hw in self.piles and max(self.piles[hw]) > 1:
                self.shake_off(hw)
        if moved:
            self.next_draw = 0.0

    def index_strip(self, st):
        """Per 24-px column of this monitor: the windows there, top edge first, in canvas coordinates."""
        cols = {}
        ox, oy, w, h = st["gx"], st["gy"], st["w"], st["h"]
        for hw, l, t, r, b in self.wins:
            l, t, r, b = l - ox, t - oy, r - ox, b - oy
            if r < 0 or l > w or b < 0 or t > h:
                continue
            for col in range(max(0, int(l)) // self.COLW, min(w, int(r)) // self.COLW + 1):
                cols.setdefault(col, []).append((t, b, l, r, hw))
        for v in cols.values():
            v.sort()
        st["cols"] = cols

    def hit(self, st, x, y0, y1):
        """Did something falling from y0 to y1 at x land on a window top, or is it inside a window?"""
        lst = st["cols"].get(int(x) // self.COLW)
        if lst:
            for t, b, l, r, hw in lst:
                if l <= x <= r:
                    if y0 < t <= y1:
                        return ("land", t, hw)
                    if t < y1 < b:
                        return ("in", t, hw)
        return None

    def add_snow_to(self, hw, x_screen, amount):
        rect = self.rects.get(hw)
        if not rect:
            return
        l, t, r, b = rect
        n = (r - l) // 8 + 1
        pile = self.piles.setdefault(hw, [0.0] * n)
        i = int((x_screen - l) // 8)
        cap = 18 * self.app.scale / 3
        for j, f in ((i, 1.0), (i - 1, 0.5), (i + 1, 0.5)):
            if 0 <= j < len(pile):
                pile[j] = min(cap, pile[j] + amount * f)

    def shake_off(self, hw):
        pile = self.piles[hw]
        l, t, r, b = self.rects[hw]
        for st in self.strips:
            c, sc = st["canvas"], self.app.scale
            for _ in range(min(14, int(sum(pile) / 6) + 3)):
                x = st["R"].uniform(l, r) - st["gx"]
                if not 0 <= x <= st["w"]:
                    continue
                rr = st["R"].uniform(1.5, 2.6) * sc / 3 * 1.4
                e = {"t": "clump", "x": x, "y": t - st["gy"] - rr, "vy": 0.0, "r": rr}
                e["id"] = c.create_image(x, e["y"], image=self.img("snow_2"))
                st["extra"].append(e)
        self.piles[hw] = [v * 0.35 for v in pile]

    def settle(self, st, kind, p, x, y, hw):
        """A leaf or petal comes to rest on a window ledge (it moves with the window) or on the taskbar."""
        c = st["canvas"]
        sid = c.create_image(x, y + self.app.scale, image=self.img(p["base_name"] + "0"), anchor="s")
        st["settled"].append({"id": sid, "hw": hw, "until": st["t"] + st["R"].uniform(30, 90)})
        mine = [it for it in st["settled"] if it["hw"] == hw]
        if len(mine) > (60 if hw is None else 28):
            old = mine[0]
            c.delete(old["id"])
            st["settled"].remove(old)

    def draw_windows(self, st):
        """Snow drifts and rain beads along the exposed tops of windows."""
        c, sc = st["canvas"], self.app.scale
        for i in st["pile_ids"] + st["bead_ids"]:
            c.delete(i)
        st["pile_ids"], st["bead_ids"] = [], []
        ox, oy = st["gx"], st["gy"]
        for hw, pile in self.piles.items():
            if hw not in self.rects or max(pile) < 0.8:
                continue
            l, t, r, b = self.rects[hw]
            for x0, x1 in self.exposed.get(hw, []):
                i0, i1 = int((x0 - l) // 8), int((x1 - l) // 8)
                pts = [x0 - ox, t - oy]
                for i in range(i0, min(i1, len(pile) - 1) + 1):
                    pts += [min(max(l + i * 8, x0), x1) - ox, self.snap(t - oy - pile[i])]
                pts += [x1 - ox, t - oy]
                if len(pts) >= 8:
                    st["pile_ids"].append(c.create_polygon(*pts, **self.snow_style()))
        bead = self.img("bead")
        for hw, wet in self.wet.items():
            if wet < 2 or hw not in self.rects:
                continue
            l, t, r, b = self.rects[hw]
            rng = random.Random(hw)
            for x0, x1 in self.exposed.get(hw, []):
                x = x0 + rng.uniform(6, 30)
                while x < x1 - 6 and len(st["bead_ids"]) < 90:
                    if rng.random() < min(0.85, wet / 30) and bead is not None:
                        st["bead_ids"].append(c.create_image(x - ox, t - oy + sc // 2, image=bead, anchor="s"))
                    x += rng.uniform(18, 60)

    def drips(self, st, dt, wet_weather):
        """Water runs off the corners of wet windows, down their sides, and drops off the bottom."""
        if "drip" not in st["pools"]:
            return
        R = st["R"]
        for hw, wet in self.wet.items():
            if wet < 3 or hw not in self.rects:
                continue
            l, t, r, b = self.rects[hw]
            ex = self.exposed.get(hw, [])
            for side, x, ok in (("l", l - 2, any(x0 <= l + 1 for x0, _ in ex)),
                                ("r", r + 1, any(x1 >= r - 1 for _, x1 in ex))):
                if ok and R.random() < min(1.0, wet / 25) * 0.7 * dt * (1 if wet_weather else 0.3):
                    it = self.free(st, "drip")
                    if it:
                        it.update(x=x - st["gx"], y=t - st["gy"] + 6, vy=0.0, bottom=b - st["gy"], phase="slide",
                                  until=1e9)
                        st["canvas"].itemconfigure(it["id"], state="normal")
                        self.wet[hw] = wet - 1

    # ------------------------------------------------------------ animating

    def step(self, dt):
        if self.strips:
            # if the app's own ticks keep arriving late, the effects are too heavy for this PC: go lighter
            self.lag = self.lag * 0.97 + max(0.0, dt - TICK_MS / 1000 * 1.8) * 0.03
            if not self.lite and self.lag > 0.02:
                self.lite = True
                log_error("weather effects: switched to the lighter mode (the PC was falling behind)")
        self.acc += dt
        if self.acc < 1.0 / (self.FPS * (0.6 if (self.lite or self.battery) else 1.0)):
            return
        dt, self.acc = min(self.acc, 0.2), 0.0
        now = time.monotonic()
        if now > self.next_power:
            self.next_power = now + 20
            self.battery = bool(self.app.settings["weather_battery"] and on_battery())
        if not self.strips:
            return
        if now > self.next_poll:
            self.next_poll = now + 0.15
            self.poll_windows()
        wx = self.app.weather.now()
        if now > self.next_decay:                    # snow melts and windows dry when the weather moves on
            self.next_decay = now + 1.0
            snowing = bool(wx and wx.kind == "snow")
            for hw in list(self.piles):
                if not snowing:
                    self.piles[hw] = [v * 0.97 for v in self.piles[hw]]
                if max(self.piles[hw]) < 0.3:
                    del self.piles[hw]
                self.next_draw = 0.0
            for hw in list(self.wet):
                self.wet[hw] *= 0.985 if (wx and wx.wet()) else 0.9
                if self.wet[hw] < 0.5:
                    del self.wet[hw]
        redraw = now > self.next_draw
        if redraw:
            self.next_draw = now + 0.3
        for st in self.strips:
            if st["shown"]:
                self.step_strip(st, dt)
                if redraw:
                    self.draw_windows(st)
                self.drips(st, dt, bool(wx and wx.wet()))

    def free(self, st, name):
        for it in st["pools"].get(name, []):
            if not it["until"]:
                return it
        return None

    def step_strip(self, st, dt):
        c, w, h, R = st["canvas"], st["w"], st["h"], st["R"]
        sc = self.app.scale
        st["t"] += dt
        t = st["t"]
        gust = 1.0 + st["gust"] * (0.5 + 0.5 * math.sin(t * 0.35)) * math.sin(t * 0.9 + 1.3)
        wind = st["wind"] * gust
        ground = h - sc
        if "rain_bin" in st:                      # gusts change the angle of the rain
            k = self.slant_bin(wind, st["rain_bin"])
            if k != st["rain_bin"]:
                st["rain_bin"] = k
                ims = [self.img(f"rain_{layer}_{k}") for layer in range(3)]
                for p in st["parts"]:
                    if p["t"] == "rain" and ims[p["layer"]] is not None:
                        c.itemconfigure(p["id"], image=ims[p["layer"]])
        ptr = None
        if self.app.ptr:
            ptr = (self.app.ptr[0] - st["gx"], self.app.ptr[1] - st["gy"])
            if not (-50 < ptr[0] < w + 50 and -50 < ptr[1] < h + 50):
                ptr = None
        swirl = 70 * sc / 3
        swirl2 = swirl * swirl
        for p in st["parts"]:
            kind = p["t"]
            if kind == "rain":
                y0 = p["y"]
                p["y"] += p["vy"] * dt
                vx = p["vy"] * wind
                p["x"] += vx * dt
                hit = self.hit(st, p["x"], y0, p["y"]) if st["cols"] else None
                if hit:
                    if hit[0] == "land":
                        if p["layer"] == 2:
                            self.splash(st, p["x"], hit[1], t)
                        hw = hit[2]
                        self.wet[hw] = min(60.0, self.wet.get(hw, 0.0) + 0.5)
                    p["y"] = R.uniform(-h * 0.3, 0)
                    p["x"] = R.uniform(-w * 0.3, w)
                elif p["y"] > ground:
                    if p["layer"] == 2:
                        self.splash(st, p["x"], ground, t, ripple=R.random() < 0.35)
                    p["y"] = R.uniform(-h * 0.3, 0)
                    p["x"] = R.uniform(-w * 0.3, w)
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "snow":
                y0 = p["y"]
                p["y"] += p["vy"] * dt
                p["x"] += p["vy"] * wind * 6 * dt
                x = (p["x"] + math.sin(t * p["f"] + p["ph"]) * p["amp"]) % (w + 40) - 20
                if ptr:                                   # flakes swirl away from the mouse pointer
                    ddx, ddy = x - ptr[0], p["y"] - ptr[1]
                    d2 = ddx * ddx + ddy * ddy
                    if d2 < swirl2 and d2 > 1:
                        d = math.sqrt(d2)
                        push = (1 - d / swirl) * 320 * dt
                        p["x"] += ddx / d * push
                        p["y"] += ddy / d * push * 0.6
                hit = self.hit(st, x, y0, p["y"]) if st["cols"] else None
                if hit:
                    if hit[0] == "land":
                        self.add_snow_to(hit[2], x + st["gx"], p["r"] * 0.45)
                    p["y"] = R.uniform(-h * 0.2, 0)
                    p["x"] = R.uniform(0, w)
                elif p["y"] > ground - p["r"]:
                    p["y"] = R.uniform(-h * 0.2, 0)
                    p["x"] = R.uniform(0, w)
                c.coords(p["id"], x, p["y"])
            elif kind == "hail":
                p["vy"] += h * 1.4 * dt if p["bounced"] else 0.0
                y0 = p["y"] + p["r"]
                p["y"] += p["vy"] * dt
                p["x"] += p["vx"] * dt
                hit = self.hit(st, p["x"], y0, p["y"] + p["r"]) if st["cols"] and p["vy"] > 0 else None
                floor = hit[1] if hit and hit[0] == "land" else ground
                if hit and hit[0] == "in":
                    p.update(bounced=False, vy=h * R.uniform(1.1, 1.5), vx=0.0, y=R.uniform(-h * 0.3, 0),
                             x=R.uniform(0, w))
                elif p["y"] + p["r"] > floor:
                    if not p["bounced"]:
                        p["bounced"], p["vy"] = True, -abs(p["vy"]) * R.uniform(0.18, 0.3)
                        p["vx"] = R.uniform(-80, 80) * sc / 3
                        p["y"] = floor - p["r"]
                    else:
                        p.update(bounced=False, vy=h * R.uniform(1.1, 1.5), vx=0.0, y=R.uniform(-h * 0.3, 0),
                                 x=R.uniform(0, w))
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "glass":
                if p["wait"] > 0:
                    p["wait"] -= dt
                else:
                    p["vy"] = min(p["vy"] + 160 * dt, 220)
                    p["y"] += p["vy"] * dt
                    p["ran"] += p["vy"] * dt
                    if p["ran"] > p["run"] or p["y"] > ground:
                        p.update(x=R.uniform(0, w), y=R.uniform(0, h * 0.85), vy=0.0, ran=0.0,
                                 wait=R.uniform(1.0, 6.0), run=R.uniform(60, 260) * sc / 3)
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "drift":
                p["x"] += p["vx"] * dt * (gust if st["gust"] > 0.3 else 1.0)
                if p["x"] > w + 20:
                    p["x"] = -p["pw"] - 20
                elif p["x"] < -p["pw"] - 40:
                    p["x"] = w + 10
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "ray":
                a = p["a"] + math.sin(t * 0.15 + p["ph"]) * math.radians(1.5)
                sp = p["spread"] * (0.85 + 0.15 * math.sin(t * 0.4 + p["ph"]))
                ln = p["len"]
                c.coords(p["id"], p["sx"], p["sy"], p["sx"] + math.cos(a - sp) * ln, p["sy"] + math.sin(a - sp) * ln,
                         p["sx"] + math.cos(a + sp) * ln, p["sy"] + math.sin(a + sp) * ln)
            elif kind == "glint":
                p["x"] = (p["x"] + p["vx"] * dt) % w
                p["y"] += p["vy"] * dt
                if p["y"] < -10:
                    p["y"] = h
                s_ = max(0.0, math.sin(t * p["f"] + p["ph"]))
                fr = -1 if s_ < 0.15 else min(3, int(s_ * 4))
                if fr != p["fr"]:
                    p["fr"] = fr
                    if fr < 0:
                        c.itemconfigure(p["id"], state="hidden")
                    else:
                        c.itemconfigure(p["id"], image=self.img(f"glint_{fr}"), state="normal")
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "firefly":
                p["dx"] += R.uniform(-1, 1) * dt * 2
                p["dy"] += R.uniform(-1, 1) * dt * 2
                p["dx"], p["dy"] = max(-1, min(1, p["dx"])), max(-1, min(1, p["dy"]))
                p["x"] = (p["x"] + p["dx"] * 22 * dt) % w
                p["y"] = min(max(p["y"] + p["dy"] * 14 * dt, h * 0.45), ground - 4)
                glow = math.sin(t * p["f"] + p["ph"]) > 0.1
                if glow != p["on"]:
                    p["on"] = glow
                    c.itemconfigure(p["id"], image=self.img("firefly_on" if glow else "firefly_off"))
                c.coords(p["id"], p["x"], p["y"])
            elif kind in ("leaf", "petal"):
                if kind == "leaf" and not p["fall"]:
                    p["x"] += p["vx"] * gust * dt
                    y = p["base"] + math.sin(t * p["f"] + p["ph"]) * p["amp"]
                    if p["x"] > w + 30:
                        p["x"], p["base"] = -30 - R.uniform(0, w * 0.3), R.uniform(0.1, 0.95) * h
                else:
                    if kind == "leaf" and "y" not in p:
                        p["y"] = R.uniform(-h, h * 0.6)
                    y0 = p["y"]
                    p["y"] += p["vy"] * dt
                    p["x"] += p["vx"] * gust * dt * (0.35 if kind == "leaf" else 1.0)
                    y = p["y"]
                    xx = p["x"] + (math.sin(t * p["f"] + p["ph"]) * p["amp"] if kind == "petal" else 0)
                    if kind == "petal" and ptr:
                        ddx, ddy = xx - ptr[0], y - ptr[1]
                        if ddx * ddx + ddy * ddy < swirl2:
                            p["x"] += (1 if ddx > 0 else -1) * 200 * dt
                    hit = self.hit(st, xx, y0, y) if st["cols"] else None
                    landed = None
                    if hit and hit[0] == "land":
                        landed = (hit[1], hit[2])
                    elif not hit and y > ground:
                        landed = (ground, None)
                    if landed and R.random() < (0.8 if kind == "leaf" else 0.55):
                        self.settle(st, kind, p, xx, landed[0], landed[1])
                    if hit or landed or p["x"] > w + 30:
                        p["y"], p["x"] = R.uniform(-h * 0.2, 0), R.uniform(-w * 0.3, w)
                        y = p["y"]
                x = p["x"] + (math.sin(t * p["f"] + p["ph"]) * p["amp"] if kind == "petal" else 0)
                fr = int((t * p["spins"] + p["spin"]) / (math.pi / 4)) % 4
                if fr != p["fr"]:
                    p["fr"] = fr
                    c.itemconfigure(p["id"], image=self.img(p["base_name"] + str(fr)))
                c.coords(p["id"], x, y)
        # snow knocked off a window, falling
        for e in list(st["extra"]):
            y0 = e["y"] + e["r"]
            e["vy"] += 700 * dt
            e["y"] += e["vy"] * dt
            hit = self.hit(st, e["x"], y0, e["y"] + e["r"]) if st["cols"] else None
            if (hit and hit[0] == "land") or e["y"] + e["r"] > ground:
                if hit:
                    self.add_snow_to(hit[2], e["x"] + st["gx"], e["r"] * 1.2)
                c.delete(e["id"])
                st["extra"].remove(e)
            else:
                c.coords(e["id"], e["x"], e["y"])
        # drips running down window sides, then dropping
        for it in st["pools"].get("drip", []):
            if not it["until"]:
                continue
            if it["phase"] == "slide":
                it["vy"] = min(it["vy"] + 110 * dt, 170)
                it["y"] += it["vy"] * dt
                if it["y"] >= it["bottom"]:
                    it["phase"] = "fall"
            else:
                y0 = it["y"]
                it["vy"] += 900 * dt
                it["y"] += it["vy"] * dt
                hit = self.hit(st, it["x"], y0, it["y"]) if st["cols"] else None
                if (hit and hit[0] == "land") or it["y"] > ground:
                    self.splash(st, it["x"], hit[1] if hit else ground, t)
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                    continue
            c.coords(it["id"], it["x"], it["y"])
        # settled leaves and petals: they fade away in time, and a strong gust can lift them off
        for it in list(st["settled"]):
            if t > it["until"] or (gust > 1.45 and R.random() < 0.6 * dt):
                c.delete(it["id"])
                st["settled"].remove(it)
        # pools: splashes, ripples, shooting stars
        for it in st["pools"].get("splash", []):
            if it["until"]:
                if t > it["until"]:
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                else:
                    fr = min(2, int((t - it["start"]) / 0.06))
                    if fr != it["fr"]:
                        it["fr"] = fr
                        c.itemconfigure(it["id"], image=self.img(f"splash_{fr}"))
        for it in st["pools"].get("ripple", []):
            if it["until"]:
                if t > it["until"]:
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                else:
                    age = 1 - (it["until"] - t) / 0.6
                    rx = (1.5 + age * 7) * sc
                    c.coords(it["id"], it["x"] - rx, it["y"] - rx * 0.28, it["x"] + rx, it["y"] + rx * 0.28)
        if "star" in st["pools"]:
            for it in st["pools"]["star"]:
                if it["until"]:
                    if t > it["until"]:
                        c.itemconfigure(it["id"], state="hidden")
                        it["until"] = 0.0
                    else:
                        age = 1 - (it["until"] - t) / 0.9
                        c.coords(it["id"], it["x"] + it["vx"] * age, it["y"] + it["vy"] * age)
            if t > st["next_star"]:
                st["next_star"] = t + R.uniform(*st["star_every"])
                it = self.free(st, "star")
                if it:
                    it.update(x=R.uniform(0.1, 0.8) * w, y=R.uniform(0.02, 0.3) * h, until=t + 0.9,
                              vx=R.uniform(0.18, 0.32) * w * R.choice((-1, 1)), vy=R.uniform(0.08, 0.16) * h)
                    c.itemconfigure(it["id"], state="normal",
                                    image=self.img("star_r" if it["vx"] > 0 else "star_l"))
        pile = st["pile"]
        if pile and t > pile["next"]:                  # snow building up, re-shaped about once a second
            pile["next"] = t + 1.0
            hgt = pile["max"] * min(1.0, t / pile["grow"])
            bumps = pile["bumps"]
            n = len(bumps) - 1
            pts = [0, h]
            for i, b in enumerate(bumps):
                pts += [w * i / n, self.snap(ground - hgt * (0.75 + 0.25 * b) + sc)]
            pts += [w, h]
            c.coords(pile["id"], *pts)

    def splash(self, st, x, y, t, ripple=False):
        sc = self.app.scale
        it = self.free(st, "splash")
        if it:
            st["canvas"].coords(it["id"], x, y)
            st["canvas"].itemconfigure(it["id"], state="normal", image=self.img("splash_0"))
            it["until"] = t + 0.18
            it["start"] = t
            it["fr"] = 0
        if ripple:
            it = self.free(st, "ripple")
            if it:
                it.update(x=x, y=y + sc * 0.3, until=t + 0.6)
                st["canvas"].itemconfigure(it["id"], state="normal")


# ---------------------------------------------------------------- needs, snacks and the Pest Den

PERSONALITIES = {
    "easygoing": ("Easygoing", "content with whatever comes along"),
    "greedy": ("Greedy", "gets hungry sooner and runs for snacks"),
    "sleepy": ("Sleepy", "tires quickly and naps a lot"),
    "chatty": ("Chatty", "has a lot to say"),
    "quiet": ("Quiet", "keeps to themself"),
    "adventurous": ("Adventurous", "wanders, explores, sleeps less"),
}
PERS_MULT = {"greedy": {"hunger": 1.4}, "sleepy": {"energy": 1.5, "sleep": 1.6},
             "chatty": {"talk": 1.8}, "quiet": {"talk": 0.4},
             "adventurous": {"wander": 1.5, "travel": 1.6, "sleep": 0.7}}
DEFAULT_PERSONALITY = {"jimothy": "greedy", "raccoon": "adventurous", "possum": "sleepy", "rat": "chatty",
                       "cat": "quiet", "crow": "chatty", "magpie": "adventurous", "seagull": "greedy"}
DISLIKES = {"cat": {"apple", "berries", "bread", "juice"}}
STARTER_SNACKS = {"pizza": 2, "cookie": 2, "fish": 1, "peanut": 3, "water": 2, "apple": 1, "cheese": 1,
                  "fries": 1, "bread": 2, "berries": 1, "juice": 1}
SNACK_CAP = 20
# how fast needs build up, per second (hunger and thirst go up; energy goes down while awake)
HUNGER_RATE, THIRST_RATE, TIRE_RATE, REST_RATE = 1 / 14400, 1 / 10800, 1 / 10800, 1 / 1500
NEED_LINES = {
    "hungry": ["I'm peckish...", "*stomach rumbles*", "is it snack time? it feels like snack time.",
               "the trash is looking tasty", "I could eat. I can always eat."],
    "starving": ["I'm STARVING.", "food. please. anything.", "*stares at you meaningfully*", "feed meeee"],
    "thirsty": ["so thirsty...", "is there a puddle anywhere?", "*licks lips*"],
    "tired": ["*yawns*", "so sleepy...", "nap. need nap."],
    "food": ["FOOD!", "snack!!", "ooh, is that for me?", "mine!", "*sniff sniff* ...!"],
    "nom": ["nom nom", "*munch munch*", "nom", "*crunch*", "*slurp*"],
    "fav": ["MY FAVOURITE!", "you remembered!!", "best. day. ever.", "*happy wiggle*"],
    "full": ["*satisfied burp*", "that hit the spot", "thank you!", "*content sigh*"],
    "refuse": ["*sniffs* ...no.", "absolutely not.", "I don't eat that.", "*turns up nose*"],
    "found": ["found a {item} in the trash! stashing it in the Den.", "ooh, a {item}! saving it for later."],
}


class Snack:
    """A snack dropped on the desktop: falls to the taskbar, waits to be eaten (three bites), then is gone."""

    def __init__(self, app, item, x_root, y_root):
        self.app, self.item = app, item
        self.s = app.item_sprites
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)
        self.area = work_area_at(app.root, x_root, y_root)
        self.w, self.h = self.s.w, self.s.h
        self.x = min(max(x_root - self.w / 2, self.area[0]), self.area[2] - self.w)
        self.y = min(y_root - self.h / 2, self.ground())
        self.vy = 0.0
        self.bites = 0
        self.claimed = None
        self.claimed_at = 0.0
        self.born = time.monotonic()
        self.gone = False
        self.win.show(self.s.get(f"{item}_0", "r"))
        self.win.move(self.x, self.y)
        click_through(self.win.win)

    def ground(self):
        return self.area[3] - self.h + self.s.scale

    def landed(self):
        return self.y >= self.ground() - 0.5

    def cx(self):
        return self.x + self.w / 2

    def update(self, dt):
        if self.gone:
            return
        if not self.landed():
            self.vy += 2600 * dt
            self.y = min(self.y + self.vy * dt, self.ground())
        if self.claimed is not None:
            c = self.claimed
            if c.departing or c.hidden or c not in self.app.critters.values() or \
                    (c.state not in ("walk", "fly", "eat") and time.monotonic() - self.claimed_at > 2):
                self.claimed = None
        if time.monotonic() - self.born > 30 * 60 and self.claimed is None:
            self.remove()                         # nobody wanted it; it quietly goes off
            return
        self.win.move(self.x, self.y)

    def bite(self):
        self.bites += 1
        if self.bites >= 3:
            self.remove()
            return True
        self.win.show(self.s.get(f"{self.item}_{self.bites}", "r"))
        return False

    def remove(self):
        self.gone = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self in self.app.snacks:
            self.app.snacks.remove(self)

    def rescale(self):
        self.s = self.app.item_sprites
        self.w, self.h = self.s.w, self.s.h
        self.win.resize(self.w, self.h)
        self.win.show(self.s.get(f"{self.item}_{min(self.bites, 2)}", "r"))
        self.y = self.ground()


class PestDen:
    """The Pest Den: every pest's needs, name and personality, plus the snack stash. Drag a snack out of the
    window onto your desktop and someone hungry will run for it."""

    def __init__(self, app):
        self.app = app
        self.win = None
        self.rows = {}
        self.tiles = {}
        self.imgs = []
        self.ghost = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        app = self.app
        bg, card = "#fffaf0", "#f4ead8"
        w = self.win = tk.Toplevel(app.root)
        w.title("Pest Den")
        w.configure(bg=bg, padx=12, pady=10)
        w.resizable(False, False)
        try:
            if IS_WIN:
                w.iconbitmap(os.path.join(pets_dir(), "_trashcan", "app.ico"))
        except tk.TclError:
            pass
        self.imgs, self.rows, self.tiles = [], {}, {}
        tk.Label(w, text="Pest Den", font=ui_font(14, True), bg=bg).pack(anchor="w")
        sub = "Keep your pests fed, watered and rested." if app.settings["needs"] else \
            "Needs are switched off (Settings), but they still love a snack."
        tk.Label(w, text=sub, font=ui_font(9), bg=bg, fg="#7a6f66").pack(anchor="w", pady=(0, 6))
        body = tk.Frame(w, bg=bg)
        body.pack(fill="both")
        left = tk.Frame(body, bg=bg)
        left.pack(side="left", fill="y", anchor="n")
        for i, pid in enumerate(app.available):        # two columns of pests, so it fits on a laptop screen
            self.make_row(left, pid, card, i)
        right = tk.Frame(body, bg=card, padx=10, pady=8)
        right.pack(side="left", fill="y", anchor="n", padx=(12, 0))
        tk.Label(right, text="Snacks", font=ui_font(11, True), bg=card).pack(anchor="w")
        tk.Label(right, text="Drag one onto your desktop.", font=ui_font(8), bg=card, fg="#7a6f66").pack(anchor="w")
        grid = tk.Frame(right, bg=card)
        grid.pack(anchor="w", pady=6)
        for i, item in enumerate(app.item_meta):
            self.make_tile(grid, item, i, card)
        tk.Label(right, text="Earn more by finishing to-dos and\nPomodoros, and drinking water when\n"
                             "reminded. Pests find some in the trash.",
                 font=ui_font(8), bg=card, fg="#7a6f66", justify="left").pack(anchor="w", pady=(6, 0))
        self.refresh()

    def portrait(self, pid):
        style = self.app.settings["style"]
        sd = os.path.join(pets_dir(), pid, "styles", style, "frames", "2", "idle_0_r.png")
        try:
            if style != "pixel" and os.path.exists(sd):
                img = tk.PhotoImage(file=sd)
            else:
                img = tk.PhotoImage(file=os.path.join(pets_dir(), pid, "frames", "idle_0_r.png")).zoom(2)
        except tk.TclError:
            return None
        self.imgs.append(img)
        return img

    def make_row(self, parent, pid, card, i=0):
        app = self.app
        stt = app.pest_state(pid)
        row = tk.Frame(parent, bg=card, padx=8, pady=5)
        row.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
        img = self.portrait(pid)
        tk.Label(row, image=img, bg=card).grid(row=0, column=0, rowspan=3, padx=(0, 8))
        species = Sprites.species_name(pid)
        name = tk.StringVar(value=stt.get("nick") or species)
        ent = tk.Entry(row, textvariable=name, width=14, font=ui_font(10, True), relief="flat", bg=card)
        ent.grid(row=0, column=1, sticky="w")
        ent.bind("<Return>", lambda e: self.rename(pid, name))
        ent.bind("<FocusOut>", lambda e: self.rename(pid, name))
        pers = tk.StringVar(value=PERSONALITIES[stt["pers"]][0])
        om = tk.OptionMenu(row, pers, *[v[0] for v in PERSONALITIES.values()],
                           command=lambda lab, p=pid: self.set_pers(p, lab))
        om.configure(font=ui_font(8), bg=card, relief="flat", highlightthickness=0, width=10, anchor="w")
        om.grid(row=0, column=2, sticky="e", padx=4)
        bars = tk.Canvas(row, width=210, height=44, bg=card, highlightthickness=0)
        bars.grid(row=1, column=1, columnspan=2, sticky="w")
        status = tk.Label(row, text="", font=ui_font(8), bg=card, fg="#7a6f66")
        status.grid(row=2, column=1, sticky="w")
        btns = tk.Frame(row, bg=card)
        btns.grid(row=0, column=3, rowspan=3, padx=(8, 0))
        out = tk.Button(btns, text="", width=9, font=ui_font(8), command=lambda p=pid: self.toggle_out(p))
        out.pack(pady=1)
        tk.Button(btns, text="Pet", width=9, font=ui_font(8), command=lambda p=pid: self.pet(p)).pack(pady=1)
        self.rows[pid] = {"bars": bars, "status": status, "out": out}

    def make_tile(self, parent, item, i, card):
        app = self.app
        try:
            img = app.item_sprites.get(f"{item}_0", "r")
        except KeyError:
            return
        if app.item_sprites.scale > 3:
            img = img.subsample(2)
        f = tk.Frame(parent, bg="#fffaf0", padx=4, pady=3, cursor="hand2")
        f.grid(row=i // 3, column=i % 3, padx=3, pady=3)
        lab = tk.Label(f, image=img, bg="#fffaf0")
        lab.pack()
        cnt = tk.Label(f, text="0", font=ui_font(8, True), bg="#fffaf0")
        cnt.pack()
        name = app.item_meta[item]["label"]
        for wdg in (f, lab, cnt):
            wdg.bind("<ButtonPress-1>", lambda e, it=item: self.drag_start(e, it))
            wdg.bind("<B1-Motion>", self.drag_move)
            wdg.bind("<ButtonRelease-1>", self.drag_end)
            wdg.bind("<Enter>", lambda e, n=name, c=cnt, it=item: c.configure(text=n))
            wdg.bind("<Leave>", lambda e, c=cnt, it=item: c.configure(text=str(app.inventory().get(it, 0))))
        self.tiles[item] = cnt

    # ---- dragging a snack out onto the desktop
    def drag_start(self, e, item):
        if self.app.inventory().get(item, 0) <= 0:
            return
        self.drag_item = item
        g = self.ghost = make_overlay(self.app.root)
        try:
            g.attributes("-topmost", True)
        except tk.TclError:
            pass
        img = self.app.item_sprites.get(f"{item}_0", "r")
        tk.Label(g, image=img, bg=KEY, bd=0).pack()
        self.ghost_size = (img.width(), img.height())
        self.drag_move(e)

    def drag_move(self, e):
        if self.ghost is not None:
            w, h = self.ghost_size
            self.ghost.geometry(f"{w}x{h}+{e.x_root - w // 2}+{e.y_root - h // 2}")
            self.ghost.lift()

    def drag_end(self, e):
        if self.ghost is None:
            return
        try:
            self.ghost.destroy()
        except tk.TclError:
            pass
        self.ghost = None
        w = self.win
        inside = w.winfo_rootx() <= e.x_root <= w.winfo_rootx() + w.winfo_width() and \
            w.winfo_rooty() <= e.y_root <= w.winfo_rooty() + w.winfo_height()
        if not inside:
            self.app.drop_snack(self.drag_item, e.x_root, e.y_root)
            self.refresh()

    # ---- row actions
    def rename(self, pid, var):
        nick = var.get().strip()[:24]
        species = Sprites.species_name(pid)
        stt = self.app.pest_state(pid)
        stt["nick"] = "" if nick in ("", species) else nick
        c = self.app.critters.get(pid)
        if c is not None:
            c.name = stt["nick"] or species
        save_settings(self.app.settings)

    def set_pers(self, pid, label):
        for k, (lab, _) in PERSONALITIES.items():
            if lab == label:
                self.app.pest_state(pid)["pers"] = k
        save_settings(self.app.settings)

    def toggle_out(self, pid):
        c = self.app.critters.get(pid)
        on = c is None or c.departing is not None
        self.app.vars["pest_" + pid].set(on)
        self.app.toggle_pest(pid, on)
        self.refresh()

    def pet(self, pid):
        c = self.app.critters.get(pid)
        if c is not None and not c.departing:
            c.petted()

    def refresh(self):
        if self.win is None or not self.win.winfo_exists():
            return
        app = self.app
        for pid, r in self.rows.items():
            stt = app.pest_state(pid)
            c = app.critters.get(pid)
            out = c is not None and not c.departing
            r["out"].configure(text="Send home" if out else "Bring out")
            cv = r["bars"]
            cv.delete("all")
            vals = [("Food", 1 - stt["hunger"], "#e8a33c"), ("Water", 1 - stt["thirst"], "#4f9be0"),
                    ("Energy", stt["energy"], "#69c26b")] if app.settings["needs"] else []
            for i, (lab, v, col) in enumerate(vals):
                x = i * 70
                cv.create_text(x, 2, text=lab, anchor="nw", font=ui_font(7), fill="#7a6f66")
                cv.create_rectangle(x, 16, x + 62, 24, outline="#d8ccb8", fill="#ece2d0")
                cv.create_rectangle(x, 16, x + 62 * max(0.0, min(1.0, v)), 24, outline="", fill=col)
            hearts = int(round(stt["fond"] * 5))
            cv.create_text(0, 44, text="\u2665" * hearts + "\u2661" * (5 - hearts), anchor="sw",
                           font=ui_font(9), fill="#d0506a")
            r["status"].configure(text=app.pest_mood(pid, c))
        inv = app.inventory()
        for item, lab in self.tiles.items():
            if lab.cget("text").isdigit() or lab.cget("text") == "0":
                lab.configure(text=str(inv.get(item, 0)))
        self.win.after(1000, self.refresh)


class Critter:
    def __init__(self, app, pid, sprites=None, temp=False):
        self.app = app
        self.id = pid
        self.s = sprites or Sprites(pid, app.scale, app.settings["style"])
        self.temp = temp            # a visiting flock member (Commit Murder); leaves on its own
        self.leave_at = None
        self.expired = False
        self.departing = None       # set while walking/flying off for good (sent home, or quitting)
        m = self.s.meta
        self.name = m.get("name", pid.title())
        if not temp:
            self.name = app.pest_state(pid).get("nick") or self.name
        self.kind = m.get("kind", "ground")
        self.spook_style = m.get("spook", "hide")
        self.can_style = m.get("can", "dig")
        self.nocturnal = m.get("nocturnal", True)
        self.grab = m.get("grab", [0.5, 0.15])
        self.hunts = m.get("hunts", [])
        self.prey = None
        self.lines = m.get("lines", {})
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)
        self.bubble = Bubble(app.root, owner=self.win)
        self.anim = Anim(self.s)
        self.facing = random.choice("rl")
        self.area = app.spawn_area()
        self.exiting = False
        self.x = random.uniform(self.area[0] + 50, self.area[2] - self.s.w - 50)
        self.y = self.ground_y()
        self.yoff = 0.0
        self.vx = self.vy = 0.0
        self.state = "idle"
        self.t = 0.0
        self.dur = 2.0
        self.target = None
        self.then = None
        self.speed = 0
        self.flight = None
        self.hidden = False
        self.edge = None
        self.press = None
        self.dragging = False
        self.motion = []
        self.spook_cooldown = time.monotonic() + 5
        self.next_zzz = 0.0
        self.shy_since = None
        lbl = self.win.label
        lbl.bind("<ButtonPress-1>", self.on_press)
        lbl.bind("<B1-Motion>", self.on_motion)
        lbl.bind("<ButtonRelease-1>", self.on_release)
        lbl.bind("<Button-3>", lambda e: app.open_menu(e, self))
        self.anim.play("idle")
        self.go("idle", random.uniform(1.5, 3))

    # ---- helpers
    @property
    def w(self):
        return self.s.w

    @property
    def h(self):
        return self.s.h

    @property
    def sc(self):
        return self.s.scale

    def ground_y(self):
        return self.area[3] - self.s.h + self.s.scale

    def center(self):
        return self.x + self.w / 2, self.y + self.h / 2

    def refresh_area(self):
        cx, cy = self.center()
        self.area = work_area_at(self.app.root, cx, cy)

    def line(self, key, default=""):
        opts = self.lines.get(key)
        return random.choice(opts) if opts else default

    def say(self, text, seconds=3.0, force=False, reply=False):
        """force: always show (reminders). reply: an answer to something you did -- shown even in
        calm mode / focus, as long as speech bubbles are on."""
        if not text:
            return
        if not force:
            if not self.app.settings["chatty"] or self.state == "announce":
                return
            if self.app.quiet() and not reply:
                return
        self.bubble.say(text, seconds)

    # ---- reminders (hydration, movement, pomodoro, to-do) are delivered by a critter
    def announce(self, text, seconds=25):
        self.recall()
        self.anim.play("alert")
        self.go("announce", seconds)
        self.say(text, seconds, force=True)
        self.bubble.on_dismiss = self.end_announce

    def end_announce(self):
        self.bubble.on_dismiss = None
        if self.state == "announce":
            self.anim.play("happy")
            self.go("happy", 1.0)

    def cheer(self, text):
        if self.state not in ("idle", "walk", "look", "hold", "sleep", "happy"):
            self.recall()
        self.anim.play("happy")
        self.go("happy", 1.5)
        self.say(text, 3.5, force=True)

    # ---- hunting (the stray cat stalks birds and the rat, then pounces)
    def find_prey(self):
        ok = ("idle", "walk", "look", "hold")
        prey = [c for c in list(self.app.critters.values()) + list(self.app.flock)
                if c is not self and (c.kind in self.hunts or c.id in self.hunts)
                and not c.hidden and not c.dragging and not c.departing and c.area == self.area and c.state in ok
                and c.shy_since is None]
        if not prey:
            return None
        cx = self.center()[0]
        return min(prey, key=lambda c: abs(c.center()[0] - cx))

    def hunt(self):
        self.prey = self.find_prey()
        if not self.prey:
            self.land()
            return
        self.say(self.line("hunt", "*crouches*"), 1.5)
        self.speed = self.s.meta["speeds"]["walk"] * 0.45 * self.sc / 3
        self.anim.play("walk")
        self.go("stalk", 14)

    def do_stalk(self, dt):
        p = self.prey
        if p is None or p.hidden or p.dragging or p.area != self.area or p.id not in self.app.critters \
                or p.state in ("fly", "perch", "perch_loot", "in_can", "offscreen") or self.t > self.dur:
            self.prey = None
            self.land()
            return
        dx = p.x - self.x
        self.facing = "r" if dx > 0 else "l"
        if abs(dx) < self.w * 1.3:      # close enough: pounce
            self.walk_to(p.x - math.copysign(self.w * 0.35, dx), run=True, then=self.pounce)
            return
        self.x += math.copysign(self.speed * dt, dx)

    def pounce(self):
        p, self.prey = self.prey, None
        self.say(self.line("pounce", "*POUNCE*"), 1.5)
        if p is not None and p.id in self.app.critters and abs(p.x - self.x) < self.w * 0.9:
            p.spook(forced=True)
        self.anim.play("happy")
        self.go("happy", 1.2)

    # ---- moving between monitors
    def travel(self, dest, then=None):
        if dest == self.area:
            if then:
                then()
            else:
                self.land()
            return
        if self.kind == "bird":
            self.fly_to(random.uniform(dest[0] + 40, max(dest[0] + 41, dest[2] - self.w - 40)),
                        dest[3] - self.h + self.sc, then=then)
            return
        going_right = (dest[0] + dest[2]) / 2 >= (self.area[0] + self.area[2]) / 2
        tx = self.area[2] + 2 if going_right else self.area[0] - self.w - 2
        self.exiting = True
        self.walk_to(tx, then=lambda: self.arrive(dest, going_right, then), clamp=False)

    def arrive(self, dest, from_left, then):
        self.exiting = False
        self.area = dest
        self.x = dest[0] - self.w / 2 if from_left else dest[2] - self.w / 2
        self.y = self.ground_y()
        self.facing = "r" if from_left else "l"
        self.win.unhide()
        inside = dest[0] + random.uniform(60, 300) if from_left else dest[2] - self.w - random.uniform(60, 300)
        self.walk_to(inside, then=then)

    def go(self, state, dur=None):
        self.state = state
        self.t = 0.0
        self.dur = dur if dur is not None else 3.0
        self.yoff = 0.0

    def walk_to(self, x, run=False, then=None, clamp=True):
        if clamp:
            x = min(max(x, self.area[0]), self.area[2] - self.w)
        self.target = x
        self.then = then
        self.speed = self.s.meta["speeds"]["run" if run else "walk"] * self.sc / 3
        wx = self.app.weather.now()
        if wx and not run:
            self.speed *= wx.speed()
        self.anim.play("run" if run else "walk")
        self.go("walk")

    def fly_to(self, x, y, then=None, fast=False):
        """Birds only: flap along an arc to (x, y)."""
        dist = math.hypot(x - self.x, y - self.y)
        speed = self.s.meta["speeds"].get("fly", 300) * self.sc / 3 * (1.4 if fast else 1.0)
        arc = min(140 * self.sc / 3, dist * 0.3)
        self.flight = (self.x, self.y, x, y, max(0.35, dist / speed), arc)
        self.then = then
        self.facing = "r" if x >= self.x else "l"
        self.anim.play("fly")
        self.go("fly")

    def can_here(self):
        can = self.app.can
        return can.free() and can.area == self.area

    def free_sides(self):
        mid = self.y + self.h / 2
        sides = []
        if work_area_at(self.app.root, self.area[0] - 20, mid) == self.area:
            sides.append("l")
        if work_area_at(self.app.root, self.area[2] + 20, mid) == self.area:
            sides.append("r")
        return sides

    # ---- decision making
    def think(self):
        can = self.app.can
        if can.burning() and can.area == self.area:
            self.flee_fire()
            return
        hour = time.localtime().tm_hour
        if self.nocturnal:
            active, sleepy = (hour >= 20 or hour < 6), (9 <= hour < 17)
        else:
            active, sleepy = (7 <= hour < 18), (hour >= 22 or hour < 5)
        can_ok = self.can_here()
        calm = self.app.settings["calm"]
        if calm:            # mostly sitting around; the odd stroll or snack
            options = [("wander", 12), ("look", 22), ("idle", 34), ("dig", 6 if can_ok else 0),
                       ("sleep", 18 if sleepy else 10)]
            if self.kind == "bird":
                options += [("flit", 4), ("peck", 10)]
        else:
            options = [("wander", 40), ("look", 12), ("idle", 14),
                       ("dig", (28 if active else 16) if can_ok else 0),
                       ("sleep", 12 if sleepy else 5), ("hide", 5)]
            if self.kind == "bird":
                options += [("flit", 22), ("peck", 18)]
            if self.spook_style == "play_dead":
                options.append(("dead", 3))     # possums do this for no reason sometimes
            if self.app.multi_monitor():
                options.append(("travel", 7))
            if self.hunts and self.find_prey():
                options.append(("hunt", 14))
        options = self.weather_options(options, can_ok)
        options = self.needs_options(options, can_ok)
        total = sum(w for _, w in options)
        r = random.uniform(0, total)
        for choice, w in options:
            r -= w
            if r <= 0:
                break
        if choice == "wander":
            span = (self.area[2] - self.area[0]) * random.uniform(0.1, 0.45)
            self.walk_to(self.x + random.choice((-1, 1)) * span * (0.4 if self.kind == "bird" else 1))
        elif choice == "flit":
            self.fly_to(random.uniform(self.area[0], self.area[2] - self.w), self.ground_y())
        elif choice == "peck":
            self.anim.play("peck")
            self.go("look", random.uniform(2.5, 5))
        elif choice == "look":
            self.anim.play("stand")
            self.go("look", random.uniform(3, 6))
        elif choice == "dig":
            self.go_dig()
        elif choice == "sleep":
            self.nap()
        elif choice == "hide":
            self.hide()
        elif choice == "dead":
            self.play_dead()
        elif choice == "hunt":
            self.hunt()
        elif choice == "travel":
            others = [m for m in self.app.monitors if m != self.area]
            self.travel(random.choice(others)) if others else self.land()
        elif choice == "snack":
            snack = self.wanted_snack()
            if snack is not None:
                self.go_eat(snack)
            else:
                self.anim.play("idle")
                self.go("idle", 1)
        elif choice == "need_talk":
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", random.uniform(2.5, 4))
            self.say(self.need_line(), 3.0)
        elif choice == "shelter":                    # rain: duck into the trash until it eases off
            self.say(self.weather_line(), 2.5)
            self.hide()
        elif choice == "weather_talk":
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", random.uniform(2.5, 4))
            self.say(self.weather_line(), 3.0)
        else:
            self.anim.play("idle")
            self.go("idle", random.uniform(2, 5))

    def weather_options(self, options, can_ok):
        """Weather nudges what a pest feels like doing next."""
        wx = self.app.weather.now()
        if not wx:
            return options
        o = dict(options)
        bird = self.kind == "bird"

        def mul(k, f):
            if k in o:
                o[k] *= f

        def add(k, v):
            o[k] = o.get(k, 0) + v
        if wx.wet():
            if bird:
                mul("flit", 0.25)
                add("look", 14)
                add("idle", 10)
            else:
                mul("wander", 0.45)
                add("sleep", 6)
                if can_ok and self.spook_style != "fly_away":
                    add("shelter", 30 * (0.6 + wx.intensity))
        if wx.kind == "snow":
            mul("wander", 0.6)
            mul("flit", 0.5)
            add("sleep", 10)
        if wx.kind == "fog":
            add("look", 14)
        if wx.windy:
            mul("flit", 0.3)
            add("idle" if bird else "look", 8)
        if wx.hot:
            mul("wander", 0.5)
            add("sleep", 22)
        if wx.night and not self.nocturnal:
            add("sleep", 10)
        if self.app.settings["chatty"]:
            add("weather_talk", 3)
        return list(o.items())

    # ---- needs: hunger, thirst, energy, fondness (kept in the app's pest_state)
    @property
    def st(self):
        return self.app.pest_state(self.id)

    def pmult(self, key):
        return PERS_MULT.get(self.st.get("pers"), {}).get(key, 1.0)

    def needs_options(self, options, can_ok):
        if self.temp:
            return options
        o = dict(options)
        st = self.st
        for k in ("wander", "travel", "sleep"):
            if k in o:
                o[k] *= self.pmult(k)
        if self.app.settings["needs"]:
            if st["energy"] < 0.3:
                o["sleep"] = o.get("sleep", 0) + 30 * (0.3 - st["energy"]) / 0.3 + (40 if st["energy"] < 0.1 else 0)
            if st["hunger"] > 0.55 and "dig" in o:
                o["dig"] *= 1.7                      # rummaging for scraps
            talk = (2 if self.app.settings["chatty"] else 0) * self.pmult("talk")
            if talk and (st["hunger"] > 0.6 or st["thirst"] > 0.6 or st["energy"] < 0.2):
                o["need_talk"] = o.get("need_talk", 0) + talk
        if self.wanted_snack() is not None:
            o["snack"] = 60
        return list(o.items())

    def likes(self, item):
        return item not in DISLIKES.get(self.id, ())

    def wants(self, item):
        if not self.likes(item):
            return False
        meta = self.app.item_meta.get(item, {})
        if self.id in meta.get("favourite_of", []):
            return True
        fixes = meta.get("fixes", {})
        st = self.st
        if not self.app.settings["needs"]:
            return True
        return ("hunger" in fixes and st["hunger"] > 0.22) or ("thirst" in fixes and st["thirst"] > 0.22)

    def wanted_snack(self):
        best, bd = None, 1e9
        for sn in self.app.snacks:
            if sn.gone or not sn.landed() or sn.area != self.area or (sn.claimed and sn.claimed is not self):
                continue
            if not self.wants(sn.item):
                continue
            d = abs(sn.cx() - (self.x + self.w / 2))
            if d < bd:
                best, bd = sn, d
        return best

    def go_eat(self, snack, shout=False):
        snack.claimed, snack.claimed_at = self, time.monotonic()
        self.eating = snack
        side = -1 if (self.x + self.w / 2) < snack.cx() else 1
        x = snack.cx() - self.w / 2 + side * self.w * 0.32
        if shout:
            self.say(random.choice(NEED_LINES["food"]), 1.8)
        fav = self.id in self.app.item_meta.get(snack.item, {}).get("favourite_of", [])
        if self.kind == "bird":
            self.fly_to(x, self.ground_y(), then=self.start_eat, fast=fav)
        else:
            self.walk_to(x, run=fav or self.st["hunger"] > 0.6, then=self.start_eat)

    def start_eat(self):
        sn = getattr(self, "eating", None)
        if sn is None or sn.gone or (sn.claimed and sn.claimed is not self):
            self.anim.play("idle")
            self.go("idle", 1)
            return
        sn.claimed_at = time.monotonic()
        self.facing = "r" if sn.cx() > self.x + self.w / 2 else "l"
        if not self.likes(sn.item):
            sn.claimed = None
            self.say(random.choice(NEED_LINES["refuse"]), 2.2, reply=True)
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", 2)
            return
        fav = self.id in self.app.item_meta.get(sn.item, {}).get("favourite_of", [])
        self.say(random.choice(NEED_LINES["fav" if fav else "nom"]), 2.0, reply=True)
        self.anim.play("peck" if self.kind == "bird" else "hold")
        self.go("eat", 1.1)

    def do_eat(self, dt):
        sn = getattr(self, "eating", None)
        if sn is None or sn.gone:
            self.think()
            return
        sn.claimed_at = time.monotonic()
        if self.t > self.dur:
            if sn.bite():
                self.finish_eat(sn)
            else:
                if random.random() < 0.4:
                    self.say(random.choice(NEED_LINES["nom"]), 1.2)
                self.go("eat", 1.1)

    def finish_eat(self, sn):
        self.eating = None
        meta = self.app.item_meta.get(sn.item, {})
        fixes = meta.get("fixes", {})
        fav = self.id in meta.get("favourite_of", [])
        st = self.st
        k = 1.5 if fav else 1.0
        st["hunger"] = max(0.0, st["hunger"] - fixes.get("hunger", 0) * k)
        st["thirst"] = max(0.0, st["thirst"] - fixes.get("thirst", 0) * k)
        st["fond"] = min(1.0, st["fond"] + fixes.get("fond", 0) + (0.08 if fav else 0.04))
        self.anim.play("happy")
        self.go("happy", 1.6)
        self.say(random.choice(NEED_LINES["full"]), 2.2, reply=True)

    def need_line(self):
        st = self.st
        if st["hunger"] > 0.85:
            return random.choice(NEED_LINES["starving"])
        if st["hunger"] > 0.6:
            return random.choice(NEED_LINES["hungry"])
        if st["thirst"] > 0.6:
            return random.choice(NEED_LINES["thirsty"])
        return random.choice(NEED_LINES["tired"])

    def weather_line(self):
        wx = self.app.weather.now()
        if not wx:
            return ""
        key = wx.key()
        lines = SPECIES_WEATHER.get(self.id, {}).get(key, []) * 2 + WEATHER_LINES.get(key, [])
        return random.choice(lines) if lines else ""

    def go_dig(self):
        can = self.app.can
        if can.free() and can.area != self.area:
            if self.app.multi_monitor():
                self.travel(can.area, then=self.go_dig)
            else:
                self.say("the trash can is on another screen")
                self.land()
            return
        if not can.free():
            self.say("someone's already in the trash" if can.visible else "no trash can :(")
            self.anim.play("idle")
            self.go("idle", 2)
            return
        if self.can_style == "perch":
            self.fly_to(can.spot_for(self), can.perch_y(self.sc), then=self.perch)
        else:
            self.walk_to(can.spot_for(self), then=lambda: self.enter_can("dig"), clamp=False)

    def nap(self):
        self.anim.play("sleep")
        self.go("sleep", random.uniform(15, 35))
        self.next_zzz = 0.0

    def hide(self):
        if self.spook_style == "fly_away":
            self.fly_away()
            return
        if self.can_style == "dig" and self.can_here() and random.random() < 0.6:
            self.walk_to(self.app.can.spot_for(self), run=True, then=lambda: self.enter_can("hide"), clamp=False)
            return
        if self.spook_style == "play_dead":
            self.play_dead()
            return
        sides = self.free_sides()
        if not sides:
            self.walk_to(self.x + random.choice((-1, 1)) * 400, run=True)
            return
        cx = self.center()[0]
        self.edge = min(sides, key=lambda s: (cx - self.area[0]) if s == "l" else (self.area[2] - cx))
        tx = self.area[0] - self.w if self.edge == "l" else self.area[2]
        self.walk_to(tx, run=True, then=self.offscreen, clamp=False)

    def fly_away(self):
        sides = self.free_sides() or ["l", "r"]
        cx = self.center()[0]
        self.edge = min(sides, key=lambda s: (cx - self.area[0]) if s == "l" else (self.area[2] - cx))
        tx = self.area[0] - self.w - 20 if self.edge == "l" else self.area[2] + 20
        ty = self.area[1] + (self.area[3] - self.area[1]) * random.uniform(0.05, 0.35)
        self.fly_to(tx, ty, then=self.offscreen, fast=True)

    def play_dead(self):
        self.anim.play("dead")
        self.go("dead", random.uniform(6, 12))
        self.say(self.line("dead", "*plays dead*"), 2.5)

    def enter_can(self, mode):
        can = self.app.can
        if not can.free():
            self.anim.play("idle")
            self.go("idle", 1)
            return
        self.hidden = True
        self.win.hide()
        self.bubble.hush()
        can.occupy(self, mode)
        if mode == "dig":
            self.app.trash.refresh()
        self.go("in_can", random.uniform(4.5, 8) if mode == "dig" else random.uniform(5, 11))

    def emerge(self, line=None):
        can = self.app.can
        mode = can.mode
        can.vacate()
        can.rattle(0.4)
        self.hidden = False
        self.area = can.area
        side = random.choice((-1, 1))
        reach = can.win.w / 2 + self.w * 0.2           # step out beside the container, whatever its size
        x = can.spot_for(self) + side * reach
        if x < self.area[0] or x > self.area[2] - self.w:
            side, x = -side, can.spot_for(self) - side * reach
        self.x, self.y = x, self.ground_y()
        self.facing = "r" if side > 0 else "l"
        self.win.unhide()
        if line:
            self.anim.play("alert")
            self.go("idle", 1.5)
            self.say(line, 2.5)
        elif mode == "dig":
            self.anim.play("hold")
            self.go("hold", random.uniform(3.5, 5))
            if not self.temp:
                self.st["hunger"] = max(0.0, self.st["hunger"] - 0.06)     # nibbled some scraps
            if not self.temp and random.random() < 0.12:
                item = self.app.earn_snack(reason="found")
                if item:
                    self.say(random.choice(NEED_LINES["found"]).format(
                        item=self.app.item_meta[item]["label"].lower()), 4.0)
                    return
            self.say(self.loot_line(), 5.0)
        else:
            self.anim.play("idle")
            self.go("idle", 1.5)

    def perch(self):
        can = self.app.can
        if not can.free():           # someone beat us to the lid: flutter down beside the can instead
            side = random.choice((-1, 1))
            x = can.spot_for(self) + side * (can.win.w / 2 + random.uniform(0.1, 0.8) * self.w)
            x = min(max(x, self.area[0]), self.area[2] - self.w)
            self.fly_to(x, self.ground_y())
            return
        can.percher = self
        self.facing = random.choice("rl")
        self.anim.play("peck")
        self.go("perch", random.uniform(4, 7))
        self.app.trash.refresh()

    def leave_perch(self, line=None):
        can = self.app.can
        if can.percher is self:
            can.percher = None
        self.area = can.area
        tx = random.uniform(self.area[0], self.area[2] - self.w)
        self.fly_to(tx, self.ground_y(), fast=bool(line))
        if line:
            self.say(line, 2)

    def evict(self):
        if self.state == "in_can":
            self.emerge(self.line("evicted", "HEY"))
        elif self.state in ("perch", "perch_loot"):
            self.leave_perch(self.line("evicted", "HEY"))

    def loot_line(self):
        name = self.app.trash.pick() if (IS_WIN and self.app.settings["real_trash"]) else None
        if name:
            short = name if len(name) <= 30 else name[:27] + "..."
            return self.line("loot_real", '"{f}"').format(f=short)
        return self.line("loot_junk", "found some trash")

    def offscreen(self):
        self.hidden = True
        self.win.hide()
        if self.temp:                 # a visiting flock crow has gone home
            self.expired = True
            self.go("offscreen", 999)
            return
        self.go("offscreen", random.uniform(2, 5) if self.kind != "bird" else random.uniform(5, 12))

    def come_back(self):
        if self.kind == "bird":
            self.hidden = False
            self.win.unhide()
            self.fly_to(random.uniform(self.area[0] + 50, self.area[2] - self.w - 50), self.ground_y())
            self.say(self.line("back"), 2)
            return
        self.hidden = False
        tucked = self.s.meta.get("peek_cols", 20) * self.sc    # columns kept off-screen; the head shows
        if self.edge == "l":
            self.facing, self.x = "r", self.area[0] - tucked
        else:
            self.facing, self.x = "l", self.area[2] - (self.w - tucked)
        self.y = self.ground_y()
        self.win.unhide()
        self.anim.play("idle")
        self.go("peek", random.uniform(2.5, 5))

    def land(self):
        self.anim.play("idle")
        self.go("idle", random.uniform(1.5, 3))

    # ---- leaving for good: sent home, or the app is quitting
    def depart(self, on_gone, fast=False):
        """Walk (or fly) off the nearest edge of the screen, then call on_gone()."""
        if self.departing:
            return
        self.recall()
        self.departing = on_gone
        self.prey = None
        self.bubble.on_dismiss = None
        a = self.area
        cx = self.center()[0]
        side = "l" if cx - a[0] < a[2] - cx else "r"
        limit = 3.5 if fast else 6.0          # seconds, so a wide screen isn't a marathon
        if self.kind == "bird":
            tx = a[0] - self.w - 30 if side == "l" else a[2] + 30
            ty = a[1] + (a[3] - a[1]) * random.uniform(0.05, 0.3)
            self.fly_to(tx, ty, then=self._gone, fast=True)
            x0, y0, x1, y1, T, arc = self.flight
            self.flight = (x0, y0, x1, y1, min(T, limit), arc)
        else:
            tx = a[0] - self.w - 2 if side == "l" else a[2] + 2
            dist = abs(tx - self.x)
            walk = self.s.meta["speeds"]["walk"] * self.sc / 3
            self.exiting = True                # hide on crossing the edge (no floating on a neighbour monitor)
            self.walk_to(tx, run=dist / limit > walk * 1.8, then=self._gone, clamp=False)
            self.speed = max(self.speed, dist / limit)

    def _gone(self):
        self.exiting = False
        self.hidden = True
        self.win.hide()
        self.bubble.hush()
        self.go("offscreen", 999)
        cb = self.departing
        if callable(cb):
            cb()

    def cancel_depart(self):
        """Changed your mind before it got off screen: it turns around and stays."""
        if not self.departing:
            return
        self.departing = None
        self.recall()
        self.land()
        self.say(random.choice(["...actually, I'll stay.", "oh! ok!", "*turns around*"]), 2, reply=True)

    # ---- dumpster fire: run to the far side of the screen and cower until it's out
    FIRE_LINES = ["FIRE!!", "nope nope nope", "this is fine.", "*runs*", "AAAA!"]
    PHEW_LINES = ["phew.", "is it out?", "*cautiously returns*", "that was a lot."]

    def flee_fire(self):
        can = self.app.can
        if self.departing or self.dragging or (self.hidden and self.state != "in_can") or can.area != self.area:
            return
        if self.state == "in_can":
            self.emerge()
        if self.state in ("perch", "perch_loot") and can.percher is self:
            can.percher = None
        self.prey = None
        self.bubble.on_dismiss = None
        a = self.area
        right = can.cx() < (a[0] + a[2]) / 2
        margin = random.uniform(0, self.w * 3.0)
        tx = a[2] - self.w - margin if right else a[0] + margin
        self.say(self.line("fire") or random.choice(self.FIRE_LINES), 2.0, reply=True)
        if self.kind == "bird":
            self.fly_to(tx, self.ground_y(), then=self.cower, fast=True)
        else:
            if self.state in ("fall", "dangle", "dead", "sleep"):
                self.y = self.ground_y()
            self.walk_to(tx, run=True, then=self.cower)

    def cower(self):
        can = self.app.can
        self.facing = "r" if can.cx() > self.x + self.w / 2 else "l"     # keep an eye on it
        self.anim.play("alert")
        self.go("cower", 999)

    def do_cower(self, dt):
        can = self.app.can
        if not can.burning():
            self.say(random.choice(self.PHEW_LINES), 2.0)
            self.land()
            return
        if random.random() < dt * 0.12:
            self.say(self.line("fire") or random.choice(self.FIRE_LINES), 1.5)

    def spook(self, forced=False):
        if self.departing or self.state == "cower":
            return
        if self.state in ("sleep", "dead", "fly", "perch", "perch_loot", "announce", "in_can", "offscreen"):
            return
        if self.dragging or self.hidden:
            return
        self.spook_cooldown = time.monotonic() + 20
        self.anim.play("alert")
        self.say(self.line("spook", "!"), 1.2)
        self.go("alert", 0.45)

    # ---- per-frame update
    GROUNDED = ("idle", "walk", "look", "hold", "happy", "sleep", "alert", "stalk", "dead", "peek", "cower", "eat")

    def update(self, dt):
        self.t += dt
        # safety net: nothing should stand or walk on thin air
        if self.state in self.GROUNDED and not self.dragging and not self.hidden \
                and self.y < self.ground_y() - 2 * self.sc:
            if self.kind == "bird":
                self.fly_to(self.x, self.ground_y())
            else:
                self.vx = self.vy = 0.0
                self.go("fall")
        if self.temp and self.leave_at and time.monotonic() > self.leave_at \
                and self.state in ("idle", "walk", "look", "hold", "sleep", "happy"):
            self.leave_at = None
            if random.random() < 0.35:
                self.say(random.choice(["caw.", "*flaps off*", "CAW"]), 1.2)
            self.fly_away()
        getattr(self, "do_" + self.state)(dt)
        if self.hidden:
            return
        self.anim.step(dt)
        self.win.show(self.anim.image(self.facing))
        self.win.move(self.x, self.y + self.yoff)

    def bubble_anchor(self):
        can = self.app.can
        if self.state == "in_can":
            return can.cx(), can.y + 4 * can.s.scale, can.area
        top = self.s.meta.get("top_row", 4) * self.sc
        return self.x + self.w / 2, self.y + self.yoff + top, self.area

    def do_idle(self, dt):
        if self.t > self.dur:
            self.think()

    def do_look(self, dt):
        if self.t > self.dur:
            self.think()

    def do_hold(self, dt):
        if self.t > self.dur:
            if random.random() < 0.5:
                self.walk_to(self.x + (1 if self.facing == "r" else -1) * random.uniform(150, 400))
            else:
                self.think()

    def do_alert(self, dt):
        if self.t > self.dur:
            if self.spook_style == "play_dead":
                self.play_dead()
            else:
                self.hide()

    def do_walk(self, dt):
        if self.exiting:
            cx = self.x + self.w / 2
            if cx < self.area[0] or cx > self.area[2]:
                self.win.hide()          # don't show up floating on the neighbouring monitor
                self.x = self.target
        dx = self.target - self.x
        if dx:
            self.facing = "r" if dx > 0 else "l"
        step = self.speed * dt
        if abs(dx) <= step:
            self.x = self.target
            then, self.then = self.then, None
            if then:
                then()
            else:
                self.land()
        else:
            self.x += math.copysign(step, dx)

    def do_fly(self, dt):
        x0, y0, x1, y1, T, arc = self.flight
        p = min(1.0, self.t / T)
        e = p * p * (3 - 2 * p)                 # ease in/out
        self.x = x0 + (x1 - x0) * e
        self.y = y0 + (y1 - y0) * e - math.sin(math.pi * p) * arc
        if p >= 1.0:
            then, self.then = self.then, None
            self.refresh_area()
            if then:
                then()
            else:
                self.land()

    def do_perch(self, dt):
        can = self.app.can
        self.x, self.y = can.spot_for(self), can.perch_y(self.sc)     # ride along if the can moves
        if self.app.settings["chatty"] and random.random() < dt * 0.3:
            self.say(self.line("dig"), 1.5)
        if random.random() < dt * 0.8:
            can.rattle(0.25)
        if self.t > self.dur:
            self.anim.play("hold")
            self.go("perch_loot", random.uniform(3.5, 5))
            self.say(self.loot_line(), 5)

    def do_perch_loot(self, dt):
        can = self.app.can
        self.x, self.y = can.spot_for(self), can.perch_y(self.sc)
        if self.t > self.dur:
            self.leave_perch()

    def do_sleep(self, dt):
        if self.t > self.next_zzz:
            self.say("z z Z", 2.2)
            self.next_zzz = self.t + 4.5
        if self.t > self.dur:
            self.say("*big yawn*", 2)
            self.anim.play("stand")
            self.go("look", 2.5)

    def do_dead(self, dt):
        if self.t > self.dur:
            self.say(self.line("revive", "...is it gone?"), 2)
            self.anim.play("stand")
            self.go("look", 2.5)

    def do_happy(self, dt):
        self.yoff = -abs(math.sin(self.t * 9)) * 4 * self.sc
        if self.t > self.dur:
            self.land()

    def do_in_can(self, dt):
        can = self.app.can
        if not can.visible:
            self.emerge()
            return
        if can.mode == "dig" and self.app.settings["chatty"] and random.random() < dt * 0.35:
            self.say(self.line("dig", "*rummage*"), 1.6)
        if self.t > self.dur:
            self.emerge()

    def do_offscreen(self, dt):
        if self.t > self.dur:
            self.come_back()

    def do_peek(self, dt):
        if self.t > self.dur:
            target = self.area[0] + random.uniform(100, 400) if self.edge == "l" \
                else self.area[2] - self.w - random.uniform(100, 400)
            self.walk_to(target)

    def do_dangle(self, dt):
        pass   # position is driven by the mouse

    def do_announce(self, dt):
        if self.anim.name == "alert" and self.t > 0.7:
            self.anim.play("stand")
        if self.t > self.dur:
            self.bubble.on_dismiss = None
            self.land()

    def do_fall(self, dt):
        self.vy += 2600 * self.sc / 3 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= (1 - 1.5 * dt)
        if self.y < self.area[1]:
            self.y = self.area[1]
            self.vy = abs(self.vy) * 0.3
        self.refresh_area()
        self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
        if self.y >= self.ground_y():
            self.y = self.ground_y()
            hard = self.vy > 1500 * self.sc / 3
            self.vx = self.vy = 0
            can = self.app.can
            if self.can_style == "dig" and self.can_here() and \
                    abs(self.center()[0] - can.cx()) < can.win.w * 0.3:
                self.x = can.spot_for(self)
                self.enter_can("hide")
                return
            if hard and self.spook_style == "play_dead":
                self.anim.play("dead")
                self.go("dead", random.uniform(5, 9))
                self.say(self.line("land", "*faints*"), 2)
                return
            self.anim.play("alert")
            self.go("idle", 1.2)
            if hard:
                self.say(self.line("land", "oof"), 1.5)

    # ---- mouse
    def watch_pointer(self, px, py, speed):
        if self.departing:
            return
        if self.app.settings["calm"]:
            return
        if self.hidden or self.dragging or self.state not in ("idle", "walk", "look", "hold"):
            return
        if time.monotonic() < self.spook_cooldown:
            return
        cx, cy = self.center()
        if math.hypot(px - cx, py - cy) < self.w * 0.9 and speed > 1800 * self.app.dpi:
            self.spook()

    def on_press(self, e):
        if self.departing:
            return
        self.press = (e.x_root, e.y_root)
        self.motion = [(time.monotonic(), e.x_root, e.y_root)]

    def on_motion(self, e):
        if not self.press:
            return
        sx, sy = self.press
        if not self.dragging and abs(e.x_root - sx) + abs(e.y_root - sy) > 6:
            if self.state in ("perch", "perch_loot"):
                can = self.app.can
                if can.percher is self:
                    can.percher = None
            self.dragging = True
            self.anim.play("dangle")
            self.go("dangle")
            self.bubble.hush()
            if random.random() < 0.4:
                self.say(self.line("grabbed", "hey!!"), 1.5)
        if self.dragging:
            self.x = e.x_root - self.w * self.grab[0]
            self.y = e.y_root - self.h * self.grab[1]
            now = time.monotonic()
            self.motion.append((now, e.x_root, e.y_root))
            self.motion = [m for m in self.motion if now - m[0] < 0.12]

    def on_release(self, e):
        was_drag = self.dragging
        self.dragging = False
        self.press = None
        if not was_drag:
            self.petted()
            return
        self.refresh_area()
        if self.kind == "bird":            # birds just glide back down
            self.fly_to(min(max(self.x, self.area[0]), self.area[2] - self.w), self.ground_y())
            return
        if len(self.motion) >= 2:
            (t0, x0, y0), (t1, x1, y1) = self.motion[0], self.motion[-1]
            dt = max(t1 - t0, 1e-3)
            self.vx = max(-2500, min(2500, (x1 - x0) / dt))
            self.vy = max(-1500, min(1500, (y1 - y0) / dt))
        else:
            self.vx = self.vy = 0
        self.go("fall")

    def petted(self):
        if self.departing:
            return
        if self.hidden or self.state in ("fly", "perch", "perch_loot"):
            return
        if self.state == "announce":
            self.bubble.dismiss()
            return
        if self.state == "sleep":
            self.say(self.line("wake", "mrrf"), 2, reply=True)
            self.anim.play("stand")
            self.go("look", 2)
            return
        if self.state == "dead":
            self.say(self.line("still_dead", "(still dead)"), 1.8, reply=True)
            self.dur = max(self.dur, self.t + 3)
            return
        if not self.temp:
            self.st["fond"] = min(1.0, self.st["fond"] + 0.03)
        self.anim.play("happy")
        self.go("happy", 1.3)
        self.say(self.line("pet", "♥"), 1.5, reply=True)

    def come_here(self):
        if self.hidden:
            return
        px, py = self.app.root.winfo_pointerxy()
        if self.kind == "bird":
            self.fly_to(px - self.w / 2, self.ground_y())
        else:
            self.walk_to(px - self.w / 2, run=True)

    def recall(self):
        """Pull the critter out of wherever it is so it can take an order."""
        if self.exiting:
            self.exiting = False
            self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
            self.win.unhide()
        if self.state == "in_can":
            self.emerge()
        elif self.state in ("perch", "perch_loot"):
            can = self.app.can
            if can.percher is self:
                can.percher = None
        if self.hidden:
            self.hidden = False
            self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
            self.y = self.ground_y()
            self.win.unhide()
        if self.state in ("fly", "dangle", "fall", "perch", "perch_loot"):
            self.y = self.ground_y()

    def rescale(self):
        old = self.sc
        self.s.load(self.app.scale, self.app.settings["style"])
        self.win.resize(self.s.w, self.s.h)
        if self.state in ("fly", "perch", "perch_loot"):
            self.recall()
            self.land()
        self.y = self.ground_y()
        self.speed *= self.sc / old

    def destroy(self):
        can = self.app.can
        if can.occupant is self:
            can.vacate()
        if can.percher is self:
            can.percher = None
        self.win.destroy()
        self.bubble.destroy()


# ---------------------------------------------------------------- productivity: lines

WATER_LINES = ["hydration check! drink some water", "sip sip. water time.", "glug glug. your turn.",
               "water break! (raccoons wash their food in it. you can just drink it)"]
MOVE_LINES = ["stretch break! stand up for a minute", "time to move! walk around a little",
              "get up and do a little waddle", "roll your shoulders. look at something far away."]
FOCUS_LINES = ["focus time! {n} minutes. I'll guard the trash.", "ok, {n} minutes of focus. go go go",
               "focus mode: on. we'll be quiet. mostly."]
BREAK_LINES = ["pomodoro done! take a {n} minute break", "break time! {n} minutes. go touch grass",
               "nice work. {n} minute break -- stretch, drink water"]
LONG_BREAK_LINES = ["{c} pomodoros! you earned a {n} minute break", "big break time: {n} minutes. go wander"]
BREAK_OVER_LINES = ["break's over. ready for another? (click the timer)", "back to it? click the timer to start"]
NAG_LINES = ['psst. still need to: "{task}"', 'have you done "{task}" yet?', 'reminder: "{task}"',
             '"{task}" is waiting for you']
DONE_LINES = ['nice! "{task}" done \u2665', 'yesss "{task}" -- crossed off!', '"{task}": DONE. proud of you']


# ---------------------------------------------------------------- productivity: scheduler

class Reminders:
    """Hydration, movement and to-do nudges. Delivered by whichever pest is closest to your mouse."""

    def __init__(self, app):
        self.app = app
        self.pending = []          # (created, key, lines, fmt)
        self.reschedule()

    @staticmethod
    def next_time(minutes, on_clock, now):
        step = max(1, int(minutes)) * 60
        if on_clock:               # e.g. 60 -> top of every hour, 30 -> :00 and :30
            lt = time.localtime(now)
            midnight = now - (lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec)
            return midnight + (math.floor((now - midnight) / step) + 1) * step
        return now + step

    def reschedule(self):
        s, now = self.app.settings, time.time()
        self.water_at = self.next_time(s["hydration_minutes"], s["hydration_on_clock"], now)
        self.move_at = self.next_time(s["movement_minutes"], s["movement_on_clock"], now)
        self.nag_at = now + max(5, int(s["todo_nag_minutes"] or 45)) * 60

    def queue(self, key, lines, **fmt):
        self.pending = [p for p in self.pending if p[1] != key]    # never stack the same reminder
        self.pending.append((time.time(), key, lines, fmt))

    def tick(self, now):
        s = self.app.settings
        if s["hydration_enabled"] and now >= self.water_at:
            self.water_at = self.next_time(s["hydration_minutes"], s["hydration_on_clock"], now + 1)
            self.queue("water", WATER_LINES)
        if s["movement_enabled"] and now >= self.move_at:
            self.move_at = self.next_time(s["movement_minutes"], s["movement_on_clock"], now + 1)
            self.queue("move", MOVE_LINES)
        if s["todo_enabled"] and int(s["todo_nag_minutes"] or 0) > 0 and now >= self.nag_at:
            self.nag_at = now + int(s["todo_nag_minutes"]) * 60
            open_tasks = [t["text"] for t in self.app.todo.items if not t["done"]]
            if open_tasks and not self.app.pomo.focusing():
                task = random.choice(open_tasks)
                self.queue("todo_nag", NAG_LINES, task=task if len(task) <= 40 else task[:37] + "...")
        for item in list(self.pending):
            created, key, lines, fmt = item
            if now - created > 20 * 60:          # stale (e.g. a long fullscreen game) -- drop it
                self.pending.remove(item)
            elif self.app.announce(key, lines, **fmt):
                self.pending.remove(item)


# ---------------------------------------------------------------- productivity: pomodoro

class Badge:
    """Small draggable timer badge. Click: start / pause. Right-click: menu."""

    def __init__(self, app):
        self.app = app
        self.win = make_overlay(app.root, hidden=True)
        self.c = tk.Canvas(self.win, bg=KEY, bd=0, highlightthickness=0)
        self.c.pack()
        self.visible = False
        self.last = None
        self.size = (10, 10)
        self.font = ("Segoe UI", 11, "bold") if IS_WIN else ("TkDefaultFont", 11, "bold")
        self.drag = None
        s = app.settings
        p = app.primary
        self.x = s["badge_x"] if s["badge_x"] is not None else p[2] - 210
        self.y = s["badge_y"] if s["badge_y"] is not None else p[1] + 14
        self.c.bind("<ButtonPress-1>", self.on_press)
        self.c.bind("<B1-Motion>", self.on_motion)
        self.c.bind("<ButtonRelease-1>", self.on_release)
        self.c.bind("<Button-3>", lambda e: app.open_menu(e, None))

    def render(self, text, dot):
        if (text, dot) == self.last:
            return
        self.last = (text, dot)
        c = self.c
        c.delete("all")
        tid = c.create_text(0, 0, text=text, font=self.font, anchor="nw", fill="#231f26")
        x1, y1, x2, y2 = c.bbox(tid)
        w, h = (x2 - x1) + 40, (y2 - y1) + 14
        c.create_rectangle(0, 0, w - 1, h - 1, fill="#231f26", outline="")
        c.create_rectangle(2, 2, w - 3, h - 3, fill="#fffdf6", outline="")
        c.create_rectangle(10, h // 2 - 5, 20, h // 2 + 5, fill=dot, outline="#231f26")
        c.coords(tid, 28, 7)
        c.tag_raise(tid)
        self.size = (w, h)
        c.configure(width=w, height=h)
        self.place()

    def place(self):
        self.win.geometry(f"{self.size[0]}x{self.size[1]}+{int(self.x)}+{int(self.y)}")

    def show(self, on):
        if on and not self.visible:
            self.place()
            overlay_show(self.win)
        elif not on and self.visible:
            overlay_hide(self.win)
        self.visible = on

    def on_press(self, e):
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def on_motion(self, e):
        if not self.drag:
            return
        sx, sy, ox, oy, moved = self.drag
        if moved or abs(e.x_root - sx) + abs(e.y_root - sy) > 4:
            self.drag = (sx, sy, ox, oy, True)
            self.x, self.y = ox + e.x_root - sx, oy + e.y_root - sy
            self.place()

    def on_release(self, e):
        if not self.drag:
            return
        moved = self.drag[4]
        self.drag = None
        if moved:
            self.app.settings["badge_x"], self.app.settings["badge_y"] = int(self.x), int(self.y)
            save_settings(self.app.settings)
        else:
            self.app.pomo.toggle()


class Pomodoro:
    LABELS = {"focus": "FOCUS", "short": "BREAK", "long": "LONG BREAK"}
    DOTS = {"focus": "#d9483b", "short": "#5aa04a", "long": "#3f8fd0", "idle": "#8a8590", "paused": "#e0a030"}

    def __init__(self, app):
        self.app = app
        self.phase = "idle"
        self.paused = False
        self.ends = 0.0
        self.left = 0.0
        self.count = 0
        self.badge = Badge(app)

    def minutes(self, phase):
        s = self.app.settings
        return max(1, int({"focus": s["pomo_work"], "short": s["pomo_short"], "long": s["pomo_long"]}[phase]))

    def focusing(self):
        return self.phase == "focus" and not self.paused

    def start(self, phase, announce=True):
        self.phase, self.paused = phase, False
        self.ends = time.time() + self.minutes(phase) * 60
        if announce:
            n = self.minutes(phase)
            if phase == "focus":
                self.app.announce("focus_start", FOCUS_LINES, seconds=6, n=n)
            elif phase == "long":
                self.app.announce("break_start", LONG_BREAK_LINES, n=n, c=self.count)
            else:
                self.app.announce("break_start", BREAK_LINES, n=n)

    def toggle(self):
        if self.phase == "idle":
            self.start("focus")
        elif self.paused:
            self.ends = time.time() + self.left
            self.paused = False
        else:
            self.left = max(0.0, self.ends - time.time())
            self.paused = True

    def skip(self):
        self.finish(skipped=True)

    def stop(self):
        self.phase, self.paused = "idle", False

    def remaining(self):
        if self.phase == "idle":
            return self.minutes("focus") * 60
        return self.left if self.paused else max(0.0, self.ends - time.time())

    def finish(self, skipped=False):
        s = self.app.settings
        if self.phase == "focus":
            if not skipped:
                self.count += 1
                self.app.earn_snack(reason="focus", n=2)
            nxt = "long" if self.count and self.count % max(1, int(s["pomo_long_every"])) == 0 and not skipped \
                else "short"
            if s["pomo_auto_breaks"]:
                self.start(nxt)
            else:
                self.phase = "idle"
                self.app.announce("break_start", ["pomodoro done! take a break, then click the timer"])
        else:
            if s["pomo_auto_focus"]:
                self.start("focus")
            else:
                self.phase = "idle"
                if not skipped:
                    self.app.announce("break_over", BREAK_OVER_LINES)

    def tick(self, now):
        s = self.app.settings
        if not s["pomodoro_enabled"] or self.app.quitting:
            self.badge.show(False)
            return
        if self.phase != "idle" and not self.paused and now >= self.ends:
            self.finish()
        show = s["pomo_badge"] and not self.app.covered(self.badge.x + 5, self.badge.y + 5)
        self.badge.show(show)
        if show:
            secs = int(math.ceil(self.remaining()))
            clock = f"{secs // 60:02d}:{secs % 60:02d}"
            if self.phase == "idle":
                self.badge.render(f"\u25b6 focus {clock}", self.DOTS["idle"])
            elif self.paused:
                self.badge.render(f"{self.LABELS[self.phase]} {clock}  (paused)", self.DOTS["paused"])
            else:
                self.badge.render(f"{self.LABELS[self.phase]} {clock}", self.DOTS[self.phase])


# ---------------------------------------------------------------- productivity: to-do list

class Todo:
    def __init__(self, app):
        self.app = app
        self.path = os.path.join(os.path.dirname(settings_path()), "todo.json")
        self.items = []
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = [i for i in json.load(f) if isinstance(i, dict) and "text" in i]
        except Exception:
            pass
        self.win = None

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.items, f, indent=2, ensure_ascii=False)
        except Exception as e:
            log_error(f"todo save: {e}")

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.entry.focus_set()
            return
        w = self.win = tk.Toplevel(self.app.root)
        w.title("Pest To-Do")
        w.geometry("340x420")
        w.minsize(260, 220)
        w.configure(bg="#fffdf6")
        try:
            w.attributes("-topmost", True)
            ico = os.path.join(pets_dir(), "_trashcan", "app.ico")
            if IS_WIN and os.path.exists(ico):
                w.iconbitmap(ico)
        except tk.TclError:
            pass
        top = tk.Frame(w, bg="#fffdf6")
        top.pack(fill="x", padx=10, pady=(10, 6))
        self.entry = tk.Entry(top, font=("Segoe UI", 11) if IS_WIN else None, relief="solid", bd=1)
        self.entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.entry.bind("<Return>", lambda e: self.add())
        tk.Button(top, text="Add", command=self.add, relief="solid", bd=1, bg="#ece6d8",
                  activebackground="#e0d8c6").pack(side="left", padx=(6, 0))
        mid = tk.Frame(w, bg="#fffdf6")
        mid.pack(fill="both", expand=True, padx=10)
        self.canvas = tk.Canvas(mid, bg="#fffdf6", highlightthickness=0)
        sb = tk.Scrollbar(mid, orient="vertical", command=self.canvas.yview)
        self.list = tk.Frame(self.canvas, bg="#fffdf6")
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.lw = self.canvas.create_window((0, 0), window=self.list, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.lw, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        bottom = tk.Frame(w, bg="#fffdf6")
        bottom.pack(fill="x", padx=10, pady=8)
        self.count_lbl = tk.Label(bottom, bg="#fffdf6", fg="#6a6470")
        self.count_lbl.pack(side="left")
        tk.Button(bottom, text="Clear done", command=self.clear_done, relief="solid", bd=1, bg="#ece6d8",
                  activebackground="#e0d8c6").pack(side="right")
        self.refresh()
        self.entry.focus_set()

    def refresh(self):
        if self.win is None or not self.win.winfo_exists():
            return
        for child in self.list.winfo_children():
            child.destroy()
        base = ("Segoe UI", 11) if IS_WIN else ("TkDefaultFont", 11)
        for idx, item in enumerate(self.items):
            row = tk.Frame(self.list, bg="#fffdf6")
            row.pack(fill="x", pady=1)
            var = tk.BooleanVar(value=item["done"])
            font = base + (("overstrike",) if item["done"] else ())
            cb = tk.Checkbutton(row, text=item["text"], variable=var, anchor="w", justify="left",
                                font=font, bg="#fffdf6", activebackground="#fffdf6",
                                fg="#9a94a0" if item["done"] else "#231f26", wraplength=250,
                                command=lambda i=idx, v=var: self.set_done(i, v.get()))
            cb.pack(side="left", fill="x", expand=True)
            tk.Button(row, text="\u2715", command=lambda i=idx: self.delete(i), relief="flat", bd=0,
                      bg="#fffdf6", fg="#9a94a0", activebackground="#f3ece0").pack(side="right")
        left = sum(1 for i in self.items if not i["done"])
        self.count_lbl.configure(text=f"{left} to do" if self.items else "nothing yet -- add something above")

    def add(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.items.append({"text": text, "done": False, "created": time.strftime("%Y-%m-%d %H:%M")})
        self.entry.delete(0, "end")
        self.save()
        self.refresh()

    def set_done(self, idx, done):
        if 0 <= idx < len(self.items):
            self.items[idx]["done"] = done
            self.save()
            self.refresh()
            if done:
                self.app.earn_snack(reason="todo")
                task = self.items[idx]["text"]
                self.app.cheer(random.choice(DONE_LINES).format(task=task if len(task) <= 40 else task[:37] + "..."))

    def delete(self, idx):
        if 0 <= idx < len(self.items):
            self.items.pop(idx)
            self.save()
            self.refresh()

    def clear_done(self):
        self.items = [i for i in self.items if not i["done"]]
        self.save()
        self.refresh()


# ---------------------------------------------------------------- settings window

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


# ---------------------------------------------------------------- About + first-run windows

BG = "#fffdf6"
INK = "#231f26"
MUTED = "#6a6470"


def ui_font(size=10, bold=False):
    fam = "Segoe UI" if IS_WIN else "TkDefaultFont"
    return (fam, size, "bold") if bold else (fam, size)


def dialog(app, title):
    w = tk.Toplevel(app.root)
    w.title(title)
    w.configure(bg=BG, padx=18, pady=14)
    w.resizable(False, False)
    try:
        w.attributes("-topmost", True)
        ico = os.path.join(pets_dir(), "_trashcan", "app.ico")
        if IS_WIN and os.path.exists(ico):
            w.iconbitmap(ico)
    except tk.TclError:
        pass
    return w


def center(win):
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = max(20, (win.winfo_screenheight() - h) // 3)
    win.geometry(f"+{x}+{y}")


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


# ---------------------------------------------------------------- app

class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.settings = load_settings()
        PREFS["topmost"] = self.settings["topmost"]
        self.dpi = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.scale = self.scale_for(self.settings["size"])
        self.monitors, self.primary = all_work_areas(self.root)
        self.area = self.primary
        self.ptr = None
        self.fs_mon = None
        self.todo = Todo(self)
        self.pomo = Pomodoro(self)
        self.reminders = Reminders(self)
        self.settings_win = SettingsWindow(self)
        self.trash = TrashIntel()
        self.weather = Weather(self)
        self.place_win = WeatherPlaceWindow(self)
        self.sky = Sky(self)
        self.ground = Ground(self)
        self.can = TrashCan(self)
        self.can.place_default(self.settings.get("can_x"))
        self.available = available_pests()
        self.styles = available_styles()
        if self.settings["style"] not in [sid for sid, _ in self.styles]:
            self.settings["style"] = "pixel"
        self.loaded_style = self.settings["style"]
        self.names = {}
        for pid in self.available:
            try:
                with open(os.path.join(pets_dir(), pid, "pet.json"), encoding="utf-8") as f:
                    self.names[pid] = json.load(f).get("name", pid.title())
            except Exception:
                self.names[pid] = pid.title()
        self.load_items()
        self.snacks = []
        self.den = PestDen(self)
        self.catch_up_needs()
        self.critters = {}
        self.flock = []             # temporary crows from Commit Murder
        self.quitting = False
        self.murder_id = 0
        self.vars = {}
        self.make_vars()
        self.menu = None
        self.snooze_until = 0.0
        self.snoozing = False
        self.about = AboutWindow(self)
        self.menu_anchor = None
        if IS_WIN:          # an invisible window the tray menu can belong to, so it closes properly
            try:
                self.menu_anchor = make_overlay(self.root)
                self.menu_anchor.geometry("1x1+-60+-60")
                self.menu_anchor.attributes("-alpha", 0.0)
            except tk.TclError:
                self.menu_anchor = None
        self.tray = Tray(self)
        self.last_layer = 0.0
        self.told_empty = False
        self.can_bubble = None
        self.last = time.monotonic()
        self.last_lift = 0.0
        self.fs_checked = 0.0
        self.slow_checked = 0.0
        self.mon_checked = time.monotonic()
        if self.settings["setup_done"]:
            self.spawn_initial()
        else:
            self.setup = SetupWindow(self, self.spawn_initial)
        self.root.after(TICK_MS, self.tick)

    def spawn_initial(self):
        self.root.after(800, self.apply_layer)
        wanted = [p for p in self.settings["pests"] if p in self.available]
        if not wanted and self.settings["pests"]:          # saved names that no longer exist: bring one back
            wanted = self.available[:1]
        if not wanted and not self.can_run_empty():         # no tray icon and no can: there'd be no way back
            wanted = self.available[:1]
        for pid in wanted:
            self.add_critter(pid, greet=True)
        if not wanted:
            self.root.after(1500, self.all_gone_notice)
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        self.reminders.reschedule()
        self.apply_monitor_mode()

    def scale_for(self, size):
        return max(1, int(round(SIZES.get(size, 3) * self.dpi)))

    def any_critter(self):
        return next(iter(self.critters.values()), None)

    # ---- monitors
    def multi_monitor(self):
        return self.settings["monitors"] == "all" and len(self.monitors) > 1

    def spawn_area(self):
        return random.choice(self.monitors) if self.multi_monitor() else self.primary

    def apply_monitor_mode(self):
        """In single-monitor mode, bring everyone (and the can) home to the main monitor."""
        if self.settings["monitors"] != "primary":
            return
        p = self.primary
        for c in self.critters.values():
            if c.area != p and not c.dragging:
                c.recall()
                c.area = p
                c.x = random.uniform(p[0] + 40, max(p[0] + 41, p[2] - c.w - 40))
                c.y = c.ground_y()
                c.win.unhide()
                c.land()
        if self.can.area != p and self.can.occupant is None and self.can.percher is None:
            self.can.x = p[2] - self.can.win.w - 160
            self.can.y = p[3] - self.can.win.h
            self.can.ground()

    # ---- productivity hooks
    def quiet(self):
        return self.settings["calm"] or (
            self.settings["pomodoro_enabled"] and self.settings["pomo_quiet"] and self.pomo.focusing())

    # ---- snooze: everyone disappears for a while (reminders pause too)
    def snoozed(self):
        return time.time() < self.snooze_until

    def snooze(self, minutes=60):
        self.disperse_murder(instant=True)
        self.snooze_until = time.time() + minutes * 60
        for c in self.critters.values():
            c.recall()
            c.land()
            c.win.hide()
            c.bubble.hush()
        self.can.win.hide()
        self.ground.clear()
        self.sky.clear()

    def unsnooze(self):
        self.snooze_until = 0.0
        self.snoozing = False
        for c in self.critters.values():
            if not c.hidden:
                c.win.unhide()
        self.reminders.reschedule()
        c = self.any_critter()
        if c:
            c.say(random.choice(["we're back!", "did you miss us?", "*yawn* ok we're up"]), 2.5, reply=True)

    def open_tray_menu(self):
        try:
            if IS_WIN and self.menu_anchor is not None:
                _user32.SetForegroundWindow(int(self.menu_anchor.wm_frame(), 16))
        except Exception:
            pass
        px, py = self.root.winfo_pointerxy()
        self.open_menu(type("E", (), {"x_root": px, "y_root": py})(), None)

    def available_critters(self):
        return [c for c in self.critters.values() if c.shy_since is None and not c.dragging and not c.departing]

    def nearest_to_pointer(self, cands):
        px, py = self.ptr or (0, 0)
        return min(cands, key=lambda c: math.hypot(c.center()[0] - px, c.center()[1] - py))

    def announce(self, key, lines, seconds=25, **fmt):
        cands = [c for c in self.available_critters() if c.state != "announce"]
        if not cands:
            # nobody out at all (every pest sent home): the reminder comes from the tray icon instead
            if not any(not c.departing for c in self.critters.values()) and not self.snoozed():
                try:
                    text = random.choice(lines).format(**fmt)
                except (KeyError, IndexError, ValueError):
                    text = random.choice(lines)
                return self.tray.balloon(APP_NAME, text)
            return False
        c = self.nearest_to_pointer(cands)
        try:
            text = random.choice(c.lines.get(key) or lines).format(**fmt)
        except (KeyError, IndexError, ValueError):
            text = random.choice(lines).format(**fmt)
        c.announce(text, seconds)
        if key == "water":              # clicking the reminder ("I drank it") earns a bottle of water
            done = c.bubble.on_dismiss

            def drank():
                self.earn_snack(item="water", reason="water")
                done()
            c.bubble.on_dismiss = drank
        return True

    def cheer(self, text):
        cands = self.available_critters()
        if cands:
            self.nearest_to_pointer(cands).cheer(text)

    # ---- needs and snacks
    def load_items(self):
        self.item_sprites = Sprites("_items", self.scale, self.settings["style"])
        self.item_meta = self.item_sprites.meta.get("items", {})

    def pest_state(self, pid):
        all_st = self.settings.setdefault("pest_state", {})
        st = all_st.get(pid)
        if not isinstance(st, dict):
            st = all_st[pid] = {}
        st.setdefault("hunger", 0.25)
        st.setdefault("thirst", 0.2)
        st.setdefault("energy", 0.85)
        st.setdefault("fond", 0.2)
        st.setdefault("nick", "")
        if st.get("pers") not in PERSONALITIES:
            st["pers"] = DEFAULT_PERSONALITY.get(pid, "easygoing")
        return st

    def inventory(self):
        inv = self.settings.get("inventory")
        if not isinstance(inv, dict):
            inv = self.settings["inventory"] = {k: v for k, v in STARTER_SNACKS.items() if k in self.item_meta}
        return inv

    def earn_snack(self, item=None, reason="", n=1):
        """A reward: adds snacks to the Den (capped). Returns the item, or None if it's switched off/full."""
        inv = self.inventory()
        got = None
        for _ in range(n):
            if sum(inv.values()) >= SNACK_CAP * len(self.item_meta) // 4:
                break
            it = item or random.choices(list(self.item_meta),
                                        weights=[3 if k in ("pizza", "cookie", "fries", "bread") else 2
                                                 for k in self.item_meta])[0]
            if inv.get(it, 0) >= SNACK_CAP:
                continue
            inv[it] = inv.get(it, 0) + 1
            got = it
        if got:
            save_settings(self.settings)
        return got

    def drop_snack(self, item, x_root, y_root):
        inv = self.inventory()
        if inv.get(item, 0) <= 0:
            return None
        inv[item] -= 1
        save_settings(self.settings)
        sn = Snack(self, item, x_root, y_root)
        self.snacks.append(sn)
        self.last_layer = 0.0
        self.root.after(900, lambda: self.call_to_snack(sn))
        return sn

    def call_to_snack(self, sn):
        """Whoever wants it most (favourite first, then hungriest, then nearest) comes running."""
        if sn.gone or sn.claimed is not None:
            return
        best, score = None, -1e9
        for c in self.critters.values():
            if c.departing or c.hidden or c.dragging or c.area != sn.area:
                continue
            if c.state in ("announce", "dead", "dangle", "fall", "fly", "eat", "offscreen") or not c.wants(sn.item):
                continue
            st = c.st
            fav = c.id in self.item_meta.get(sn.item, {}).get("favourite_of", [])
            sc = (3 if fav else 0) + st["hunger"] * 2 + st["thirst"] - abs(sn.cx() - c.x) / 2000
            if sc > score:
                best, score = c, sc
        if best is not None:
            if best.state == "sleep":
                best.say("*sniff* ...!", 1.2)
            best.recall()
            best.go_eat(sn, shout=True)
        elif not sn.gone:
            self.root.after(8000, lambda: self.call_to_snack(sn))

    def pest_mood(self, pid, c=None):
        st = self.pest_state(pid)
        if c is None or c.departing:
            return "at home"
        if c.state == "eat":
            return "eating"
        if c.state == "sleep":
            return "asleep"
        if not self.settings["needs"]:
            return "happy" if st["fond"] > 0.5 else "content"
        if st["hunger"] > 0.85:
            return "starving!"
        if st["hunger"] > 0.6:
            return "hungry"
        if st["thirst"] > 0.6:
            return "thirsty"
        if st["energy"] < 0.2:
            return "exhausted"
        if st["energy"] < 0.35:
            return "sleepy"
        return "happy" if st["fond"] > 0.5 else "content"

    def needs_tick(self, wall):
        last = getattr(self, "needs_at", None)
        self.needs_at = wall
        if last is None:
            return
        dt = max(0.0, min(wall - last, 60.0))
        if dt <= 0:
            return
        if self.settings["needs"]:
            wx = self.weather.now()
            for pid, c in self.critters.items():
                if c.departing:
                    continue
                self.decay(pid, dt, asleep=c.state == "sleep" or (c.state == "in_can" and self.can.mode == "hide"),
                           wet=bool(wx and wx.wet() and not c.hidden), hot=bool(wx and wx.hot))
            for pid in self.available:           # pests at home rest up and get fed (slowly)
                if pid not in self.critters:
                    st = self.pest_state(pid)
                    st["energy"] = min(1.0, st["energy"] + REST_RATE * dt * 0.5)
                    st["hunger"] = max(0.15, st["hunger"] - HUNGER_RATE * dt)
                    st["thirst"] = max(0.15, st["thirst"] - THIRST_RATE * dt)
        # a snack turns up every half hour or so, for just having them around
        t = self.settings.get("snack_trickle_at") or 0.0
        if not t:
            self.settings["snack_trickle_at"] = wall
        elif wall - t > 1800:
            self.settings["snack_trickle_at"] = wall
            if any(not c.departing for c in self.critters.values()):
                self.earn_snack(reason="trickle")
        if wall - (self.settings.get("needs_saved_at") or 0) > 120:
            self.settings["needs_saved_at"] = wall
            save_settings(self.settings)

    def decay(self, pid, dt, asleep=False, wet=False, hot=False):
        st = self.pest_state(pid)
        m = PERS_MULT.get(st["pers"], {})
        st["hunger"] = min(1.0, st["hunger"] + HUNGER_RATE * dt * m.get("hunger", 1.0) * (0.5 if asleep else 1.0))
        thirst = THIRST_RATE * dt * (1.6 if hot else 1.0) * (0.5 if asleep else 1.0)
        st["thirst"] = max(0.0, min(1.0, st["thirst"] + thirst - (THIRST_RATE * 6 * dt if wet else 0)))
        if asleep:
            st["energy"] = min(1.0, st["energy"] + REST_RATE * dt)
        else:
            st["energy"] = max(0.0, st["energy"] - TIRE_RATE * dt * m.get("energy", 1.0))
        st["fond"] = max(0.1, st["fond"] - dt / (14 * 86400))     # fades only very slowly

    def catch_up_needs(self):
        """Time away: needs move on a little, but never into the red (it's a cozy app, not a guilt trip)."""
        saved = self.settings.get("needs_saved_at") or 0.0
        if not saved or not self.settings["needs"]:
            return
        away = min(max(0.0, time.time() - saved), 8 * 3600)
        for pid in self.available:
            st = self.pest_state(pid)
            st["hunger"] = min(max(st["hunger"], 0.0) + HUNGER_RATE * away * 0.5, max(st["hunger"], 0.65))
            st["thirst"] = min(st["thirst"] + THIRST_RATE * away * 0.5, max(st["thirst"], 0.6))
            st["energy"] = min(1.0, st["energy"] + REST_RATE * away)

    def settings_changed(self):
        save_settings(self.settings)
        if PREFS["topmost"] != bool(self.settings["topmost"]):
            self.vars["top"].set(bool(self.settings["topmost"]))
            self.toggle_topmost()
        self.vars["behind_icons"].set(bool(self.settings["decor_behind_icons"]))
        self.apply_layer()
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        self.reminders.reschedule()
        if not self.settings["pomodoro_enabled"]:
            self.pomo.stop()
        if self.settings["style"] != self.loaded_style:
            self.set_style(self.settings["style"])
        self.apply_monitor_mode()

    def covered(self, x, y):
        m = self.fs_mon
        return bool(m) and m[0] <= x < m[2] and m[1] <= y < m[3]

    def add_critter(self, pid, greet=True):
        if pid in self.critters:
            return
        c = Critter(self, pid)
        self.critters[pid] = c
        self.last_layer = 0.0          # new windows start on top: tuck them down on the next tick
        if greet:
            c.say(c.line("hello", "hi"), 3)

    # ---- Commit Murder: a flock of crows floods the screen, lands, wanders, and drifts away
    def commit_murder(self, crow):
        if crow.id not in self.critters:
            return
        if self.flock:               # a few stragglers left over: send them off first
            self.disperse_murder(instant=True)
        crow.recall()
        crow.anim.play("alert")
        crow.go("idle", 2.0)
        crow.say(crow.line("murder", "CAW CAW CAW!!"), 2.5, reply=True)
        a = crow.area
        n = max(10, min(26, int((a[2] - a[0]) / (crow.w * 0.9))))
        self.murder_id += 1
        mid = self.murder_id
        for i in range(n):
            self.root.after(int(i * random.uniform(70, 150)), lambda: self.spawn_flock_crow(crow, mid))

    def spawn_flock_crow(self, crow, mid):
        if crow.id not in self.critters or self.snoozed() or mid != self.murder_id:
            return
        c = Critter(self, crow.id, sprites=crow.s, temp=True)
        a = c.area = crow.area
        side = random.choice(("l", "r", "t", "t"))
        if side == "l":
            c.x, c.y = a[0] - c.w - random.uniform(0, 160), random.uniform(a[1], a[1] + (a[3] - a[1]) * 0.6)
        elif side == "r":
            c.x, c.y = a[2] + random.uniform(0, 160), random.uniform(a[1], a[1] + (a[3] - a[1]) * 0.6)
        else:
            c.x, c.y = random.uniform(a[0], a[2] - c.w), a[1] - c.h - random.uniform(0, 120)
        swirl = (random.uniform(a[0], a[2] - c.w), random.uniform(a[1] + 40, max(a[1] + 41, a[3] - c.h * 2.5)))
        land_x = random.uniform(a[0], a[2] - c.w)
        c.fly_to(*swirl, then=lambda: c.fly_to(land_x, c.ground_y()), fast=True)
        c.leave_at = time.monotonic() + random.uniform(15, 80)
        c.spook_cooldown = time.monotonic() + 3
        if random.random() < 0.3:
            c.say(random.choice(["CAW!", "caw caw", "CAW CAW", "*flap flap*"]), 1.5)
        self.flock.append(c)
        self.last_layer = 0.0

    def fire_alarm(self):
        for c in list(self.critters.values()) + list(self.flock):
            c.flee_fire()

    def set_container(self, kind=None):
        kind = kind or self.vars["container"].get()
        self.settings["container"] = kind
        self.can.set_kind(kind)
        save_settings(self.settings)

    def disperse_murder(self, instant=False):
        self.murder_id += 1          # crows still on their way in stay away
        for c in list(self.flock):
            if instant:
                self.flock.remove(c)
                c.destroy()
            elif c.state == "fly":
                c.leave_at = time.monotonic()        # leaves as soon as it lands
            elif c.state != "offscreen":
                c.recall()
                c.leave_at = None
                c.fly_away()

    def remove_critter(self, pid):
        c = self.critters.pop(pid, None)
        if c:
            c.destroy()

    def tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self.last)
        self.last = now
        try:
            if now - self.fs_checked > 0.5:
                self.fs_checked = now
                self.fs_mon = fullscreen_monitor() if self.settings["hide_fullscreen"] else None
            px, py = self.root.winfo_pointerxy()
            speed = 0.0 if self.ptr is None else math.hypot(px - self.ptr[0], py - self.ptr[1]) / max(dt, 1e-3)
            self.ptr = (px, py)
            if self.snoozed():
                self.snoozing = True
                if now - self.slow_checked > 0.25:
                    self.slow_checked = now
                    self.pomo.tick(time.time())
                self.root.after(TICK_MS, self.tick)
                return
            if self.snoozing:
                self.unsnooze()
            for c in [c for c in self.flock if c.expired]:
                self.flock.remove(c)
                c.destroy()
            for c in list(self.critters.values()) + list(self.flock):
                if c.dragging or not self.covered(*c.center()):
                    if c.shy_since is not None:          # the fullscreen app is gone: come back
                        away = now - c.shy_since
                        c.shy_since = None
                        if not c.hidden:
                            c.win.unhide()
                            if away > 5:
                                c.say(c.line("back"), 2.5)
                    c.watch_pointer(px, py, speed)
                    c.update(dt)
                    c.bubble.follow(*c.bubble_anchor())
                elif c.shy_since is None:                # duck out and freeze until it's gone
                    c.shy_since = now
                    c.win.hide()
                    c.bubble.hush()
            self.can.update(dt)
            for sn in list(self.snacks):
                sn.update(dt)
            self.layer_upkeep(now)
            if self.can_bubble is not None and self.can_bubble.until:
                self.can_bubble.follow(self.can.cx(), self.can.y + 4 * self.can.s.scale, self.can.area)
            self.sky.update()
            self.sky.step(dt)
            self.ground.update()
            if PREFS["topmost"] and now - self.last_lift > 4:   # stay above other always-on-top windows
                self.last_lift = now
                self.sky.lift()                                 # weather and moss first, so the pests stand in front
                self.ground.lift()
                wins = [self.can.win] + [c.win for c in self.critters.values()]
                for w in wins:
                    if w.visible:
                        w.win.lift()
                for sn in self.snacks:
                    sn.win.win.lift()
                for c in list(self.critters.values()) + list(self.flock):    # speech bubbles above everything
                    if c.bubble.shown:
                        c.bubble.win.lift()
                if self.pomo.badge.visible:
                    self.pomo.badge.win.lift()
            if now - self.slow_checked > 0.25:
                self.slow_checked = now
                wall = time.time()
                self.pomo.tick(wall)
                self.reminders.tick(wall)
                self.weather.tick()
                self.needs_tick(wall)
                self.sky.sync()                         # cheap unless something changed
                self.ground.sync()
            if now - self.mon_checked > 5:      # monitors plugged in / unplugged / taskbar moved
                self.mon_checked = now
                mons, prim = all_work_areas(self.root)
                if (mons, prim) != (self.monitors, self.primary):
                    self.monitors, self.primary = mons, prim
                    for c in self.critters.values():
                        if c.area not in mons and not c.hidden and not c.dragging:
                            c.refresh_area()
                            c.y = c.ground_y()
                    self.can.ground()
                    self.apply_monitor_mode()
            if self.settings["real_trash"]:
                self.trash.refresh()
        except Exception:
            import traceback
            log_error(traceback.format_exc())
        self.root.after(TICK_MS, self.tick)

    # ---- menu
    def make_vars(self):
        v = self.vars
        v["can"] = tk.BooleanVar(value=self.settings["show_can"])
        v["ground"] = tk.BooleanVar(value=self.settings["ground"])
        v["weather"] = tk.StringVar(value=self.settings["weather"])
        v["weather_sky"] = tk.BooleanVar(value=self.settings["weather_sky"])
        v["weather_front"] = tk.BooleanVar(value=self.settings["weather_front"])
        v["weather_windows"] = tk.BooleanVar(value=self.settings["weather_windows"])
        v["real"] = tk.BooleanVar(value=self.settings["real_trash"])
        v["chat"] = tk.BooleanVar(value=self.settings["chatty"])
        v["top"] = tk.BooleanVar(value=self.settings["topmost"])
        v["behind_icons"] = tk.BooleanVar(value=self.settings["decor_behind_icons"])
        v["fs"] = tk.BooleanVar(value=self.settings["hide_fullscreen"])
        v["size"] = tk.StringVar(value=self.settings["size"])
        v["start"] = tk.BooleanVar(value=self.startup_enabled())
        for pid in self.available:
            v["pest_" + pid] = tk.BooleanVar(value=pid in self.critters)
        for key in ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "pomo_badge"):
            v[key] = tk.BooleanVar(value=self.settings[key])
        v["monitors"] = tk.StringVar(value=self.settings["monitors"])
        v["calm"] = tk.BooleanVar(value=self.settings["calm"])
        v["style"] = tk.StringVar(value=self.settings["style"])
        v["container"] = tk.StringVar(value=self.settings.get("container", "can"))

    def open_menu(self, e, critter):
        if self.menu is not None:
            self.menu.destroy()
        m = self.menu = tk.Menu(self.root, tearoff=0)
        if critter is not None and critter.departing:
            critter = None
        if critter is not None and critter.temp:      # one of the visiting flock
            m.add_command(label="Pet this crow", command=critter.petted)
            m.add_command(label="Shoo", command=lambda: (critter.recall(), critter.fly_away()))
            m.add_command(label="Disperse the murder", command=self.disperse_murder)
            try:
                m.tk_popup(e.x_root, e.y_root)
            finally:
                m.grab_release()
            return
        if critter:
            n = critter.name
            bird = critter.kind == "bird"
            m.add_command(label=f"Pet {n}", command=critter.petted)
            m.add_command(label="Come here", command=lambda: self.order(critter, critter.come_here))
            m.add_command(label="Go raid the trash" if bird else "Go dig in the trash",
                          command=lambda: self.order(critter, critter.go_dig))
            hide_label = {"fly_away": "Fly away", "play_dead": "Play dead"}.get(critter.spook_style, "Go hide")
            hide_fn = critter.play_dead if critter.spook_style == "play_dead" else critter.hide
            m.add_command(label=hide_label, command=lambda: self.order(critter, hide_fn))
            m.add_command(label="Nap time", command=lambda: self.order(critter, critter.nap))
            m.add_command(label=f"Open the Pest Den...", command=self.den.open)
            if critter.s.meta.get("murder"):
                if self.flock:
                    m.add_command(label="Disperse the murder", command=self.disperse_murder)
                else:
                    m.add_command(label="Commit Murder", command=lambda: self.commit_murder(critter))
            m.add_separator()
        s, v = self.settings, self.vars
        for key in ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "pomo_badge"):
            v[key].set(s[key])
        v["real"].set(s["real_trash"])
        v["chat"].set(s["chatty"])
        v["can"].set(s["show_can"])
        v["ground"].set(s["ground"])
        v["monitors"].set(s["monitors"])
        if not critter:
            m.add_command(label="Pest Den (needs and snacks)...", command=self.den.open)
        if s["todo_enabled"]:
            left = sum(1 for i in self.todo.items if not i["done"])
            m.add_command(label=f"To-do list... ({left})" if left else "To-do list...", command=self.todo.open)
        if s["pomodoro_enabled"]:
            P = self.pomo
            pm = tk.Menu(m, tearoff=0)
            if P.phase == "idle":
                pm.add_command(label=f"Start focus ({P.minutes('focus')} min)", command=lambda: P.start("focus"))
                pm.add_command(label=f"Start short break ({P.minutes('short')} min)", command=lambda: P.start("short"))
                pm.add_command(label=f"Start long break ({P.minutes('long')} min)", command=lambda: P.start("long"))
            else:
                secs = int(P.remaining())
                pm.add_command(label=f"{P.LABELS[P.phase].title()}: {secs // 60}:{secs % 60:02d} left", state="disabled")
                pm.add_command(label="Resume" if P.paused else "Pause", command=P.toggle)
                pm.add_command(label="Skip to break" if P.phase == "focus" else "Skip break", command=P.skip)
                pm.add_command(label="Stop", command=P.stop)
            pm.add_separator()
            pm.add_checkbutton(label="Show timer badge", variable=v["pomo_badge"],
                               command=lambda: self.set_feature("pomo_badge"))
            m.add_cascade(label="Pomodoro timer", menu=pm)
        feats = tk.Menu(m, tearoff=0)
        for key, label in (("todo_enabled", "To-do list"), ("pomodoro_enabled", "Pomodoro timer"),
                           ("hydration_enabled", f"Hydration reminder (every {s['hydration_minutes']} min)"),
                           ("movement_enabled", f"Movement reminder (every {s['movement_minutes']} min)")):
            feats.add_checkbutton(label=label, variable=v[key], command=lambda k=key: self.set_feature(k))
        feats.add_separator()
        feats.add_command(label="Intervals & more settings...", command=self.settings_win.open)
        m.add_cascade(label="Features", menu=feats)
        m.add_separator()
        pests = tk.Menu(m, tearoff=0)
        for pid in self.available:
            self.vars["pest_" + pid].set(pid in self.critters)
            pests.add_checkbutton(label=self.names[pid], variable=self.vars["pest_" + pid],
                                  command=lambda p=pid: self.toggle_pest(p))
        m.add_cascade(label="Pests", menu=pests)
        v = self.vars
        m.add_checkbutton(label="Show the trash can", variable=v["can"], command=self.toggle_can)
        cont = tk.Menu(m, tearoff=0)
        v["container"].set(self.can.kind)
        for kind, info in self.can.containers().items():
            cont.add_radiobutton(label=info.get("name", kind.title()), value=kind, variable=v["container"],
                                 command=self.set_container)
        m.add_cascade(label="Trash container", menu=cont)
        if self.can.can_burn() and s["show_can"]:
            if self.can.burning():
                m.add_command(label="Put out the fire", command=self.can.put_out)
            else:
                m.add_command(label="Start a dumpster fire", command=self.can.start_fire)
        m.add_checkbutton(label="Mossy taskbar", variable=v["ground"], command=self.toggle_ground)
        wm = tk.Menu(m, tearoff=0)
        v["weather"].set(s["weather"])
        v["weather_sky"].set(s["weather_sky"])
        v["weather_front"].set(s["weather_front"])
        v["weather_windows"].set(s["weather_windows"])
        wm.add_radiobutton(label="Off", value="off", variable=v["weather"], command=self.set_weather)
        place = s["weather_place"]
        wm.add_radiobutton(label=f"My location: {place}" if place else "My location...", value="local",
                           variable=v["weather"], command=self.set_weather)
        wm.add_separator()
        for val, label in WEATHER_MODES:
            wm.add_radiobutton(label=label, value=val, variable=v["weather"], command=self.set_weather)
        wm.add_separator()
        wm.add_command(label="Set my location...", command=self.place_win.open)
        wm.add_checkbutton(label="Show weather effects", variable=v["weather_sky"], command=self.toggle_weather_sky)
        wm.add_checkbutton(label="Weather over my windows (needs Always on top)", variable=v["weather_front"],
                           command=self.toggle_weather_front)
        wm.add_checkbutton(label="Weather lands on my windows", variable=v["weather_windows"],
                           command=lambda: (self.settings.update(weather_windows=v["weather_windows"].get()),
                                            save_settings(self.settings)))
        status = self.weather.status()
        if status:
            wm.add_command(label=status, state="disabled")
        m.add_cascade(label="Weather", menu=wm)
        m.add_checkbutton(label="Let them rummage through my Recycle Bin (names only)", variable=v["real"],
                          command=self.toggle_real, state="normal" if IS_WIN else "disabled")
        m.add_checkbutton(label="Speech bubbles", variable=v["chat"], command=self.toggle_chat)
        lm = tk.Menu(m, tearoff=0)
        lm.add_radiobutton(label="Behind my windows, on the desktop", value=False, variable=v["top"],
                           command=self.toggle_topmost)
        lm.add_radiobutton(label="In front of everything (always on top)", value=True, variable=v["top"],
                           command=self.toggle_topmost)
        lm.add_separator()
        lm.add_checkbutton(label="Trash can, moss and weather behind the desktop icons", variable=v["behind_icons"],
                           command=self.toggle_behind_icons)
        m.add_cascade(label="Where pests live", menu=lm)
        m.add_checkbutton(label="Hide during fullscreen apps", variable=v["fs"], command=self.toggle_fullscreen,
                          state="normal" if IS_WIN else "disabled")
        size = tk.Menu(m, tearoff=0)
        for name in ("small", "medium", "large"):
            size.add_radiobutton(label=name.title(), value=name, variable=v["size"],
                                 command=lambda n=name: self.set_size(n))
        m.add_cascade(label="Size", menu=size)
        styles = tk.Menu(m, tearoff=0)
        v["style"].set(s["style"])
        for sid, label in self.styles:
            styles.add_radiobutton(label=label, value=sid, variable=v["style"], command=self.set_style)
        m.add_cascade(label="Art style", menu=styles)
        mons = tk.Menu(m, tearoff=0)
        n = len(self.monitors)
        mons.add_radiobutton(label="Stay on my main monitor", value="primary", variable=v["monitors"],
                             command=self.set_monitors)
        mons.add_radiobutton(label=f"Roam across all monitors ({n} found)", value="all", variable=v["monitors"],
                             command=self.set_monitors)
        m.add_cascade(label="Monitors", menu=mons)
        m.add_command(label="Settings...", command=self.settings_win.open)
        v["calm"].set(s["calm"])
        m.add_checkbutton(label="Calm mode (less moving, less talking)", variable=v["calm"],
                          command=lambda: self.set_feature("calm"))
        if IS_WIN:
            m.add_checkbutton(label="Start with Windows", variable=v["start"], command=self.toggle_startup)
        m.add_separator()
        if self.snoozed():
            left = int((self.snooze_until - time.time()) / 60) + 1
            m.add_command(label=f"Wake the pests up ({left} min of snooze left)", command=self.unsnooze)
        else:
            snz = tk.Menu(m, tearoff=0)
            for mins, label in ((15, "15 minutes"), (60, "1 hour"), (240, "4 hours")):
                snz.add_command(label=label, command=lambda mm=mins: self.snooze(mm))
            m.add_cascade(label="Snooze the pests", menu=snz)
        if critter and len(self.critters) > 1:
            m.add_command(label=f"Send {critter.name} home", command=lambda: self.toggle_pest(critter.id, False))
        m.add_command(label=f"About {APP_NAME}...", command=self.about.open)
        m.add_command(label="Quit Desktop Pests", command=self.quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def set_feature(self, key):
        self.settings[key] = self.vars[key].get()
        self.settings_changed()

    def set_monitors(self):
        self.settings["monitors"] = self.vars["monitors"].get()
        self.settings_changed()

    def order(self, critter, fn):
        critter.recall()
        fn()

    def toggle_pest(self, pid, on=None):
        if on is None:
            on = self.vars["pest_" + pid].get()
        if on:
            c = self.critters.get(pid)
            if c is not None and c.departing:      # still on its way out: call it back
                c.cancel_depart()
            else:
                self.add_critter(pid)
        else:
            staying_now = [p for p, c in self.critters.items() if not c.departing]
            if staying_now == [pid] and not self.can_run_empty():
                self.vars["pest_" + pid].set(True)
                self.critters[pid].say("I'm the last one (and there's no tray icon). use Quit to close.", 3,
                                       force=True)
                return
            c = self.critters.get(pid)
            if c and not c.departing:
                if any(f.id == pid for f in self.flock):
                    self.disperse_murder()
                c.depart(lambda p=pid: self.remove_critter(p))
                c.say(c.line("bye", "bye!"), 2.0, reply=True)
        staying = {p for p, c in self.critters.items() if not c.departing}
        self.settings["pests"] = [p for p in self.available if p in staying]
        save_settings(self.settings)
        if not staying:
            self.root.after(2500, self.all_gone_notice)

    def can_run_empty(self):
        """With no pests out, the tray icon (or the trash can's right-click menu) is the way back."""
        return self.tray.ok or (self.settings["show_can"] and not is_embedded(self.can.win.win))

    # ---- layering
    def apply_layer(self):
        """Put the trash can behind or in front of the desktop icons to match the settings; the moss and the
        weather follow on their own (their signature includes it)."""
        want = IS_WIN and not PREFS["topmost"] and self.settings["decor_behind_icons"]
        w = self.can.win
        try:
            if want and not is_embedded(w.win):
                w.win.update_idletasks()
                if embed_behind_icons(w.win):
                    w.offset = embed_offset(w.win)
                    w.geo = None
            elif not want and is_embedded(w.win):
                unembed(w.win)
                w.offset = (0, 0)
                w.geo = None
                w.win.attributes("-topmost", PREFS["topmost"])
                if PREFS["topmost"]:
                    w.win.lift()
        except tk.TclError:
            pass
        self.last_layer = 0.0

    def layer_upkeep(self, now):
        """Behind-windows mode: every so often, tuck every overlay back down just above the desktop (in case
        anything raised one), and notice if Explorer restarted and took the behind-the-icons windows with it."""
        if now - self.last_layer < 1.5:
            return
        self.last_layer = now
        if _EMBED:
            dead = [h for h in _EMBED if not _user32.IsWindow(h)]
            if dead:
                for h in dead:
                    _EMBED.pop(h, None)
                log_error("behind-icons windows were lost (Explorer restarted?); rebuilding them")
                try:
                    alive = bool(self.can.win.win.winfo_exists())
                except tk.TclError:
                    alive = False
                if not alive or overlay_hwnd(self.can.win.win) is None:
                    self.can.rebuild_window()
                self.can.win.offset = (0, 0)
                self.ground.clear()
                self.sky.clear()
                self.root.after(500, self.apply_layer)
        if PREFS["topmost"]:
            return
        wins = []
        for c in list(self.critters.values()) + list(self.flock):
            if c.bubble.shown:
                wins.append(c.bubble.win)
        if self.can_bubble is not None and self.can_bubble.shown:
            wins.append(self.can_bubble.win)
        if self.pomo.badge.visible:
            wins.append(self.pomo.badge.win)
        wins += [c.win.win for c in list(self.critters.values()) + list(self.flock) if c.win.visible]
        wins += [sn.win.win for sn in self.snacks if not sn.gone]
        if self.can.win.visible:
            wins.append(self.can.win.win)
        wins += [st["win"] for st in self.ground.strips + self.sky.strips if st["shown"]]
        stack_on_desktop(wins)

    def can_say(self, text, seconds=8.0):
        """The trash can itself says something (when no pest is around and there's no tray icon)."""
        if not self.settings["show_can"]:
            return
        if self.can_bubble is None:
            self.can_bubble = Bubble(self.root, owner=self.can.win)
        self.can_bubble.say(text, seconds)

    def all_gone_notice(self):
        """Once per session: say where the app went when every pest has been sent home."""
        if self.told_empty or self.quitting or any(not c.departing for c in self.critters.values()):
            return
        self.told_empty = True
        msg = ("All the pests have gone home, but Desktop Pests is still running. Click the tray icon to bring "
               "them back (or to quit).")
        if not self.tray.balloon(APP_NAME, msg) and self.settings["show_can"]:
            self.can_say("everyone went home. right-click me to call them back.")

    def weather_changed(self, wx):
        """Someone remarks on the new weather."""
        c = random.choice(self.available_critters() or [None])
        if c is not None and not c.hidden and c.state not in ("announce", "dead", "cower"):
            c.say(c.weather_line(), 3.0)

    def set_weather(self):
        val = self.vars["weather"].get()
        if val == "local" and self.settings["weather_lat"] is None:
            self.vars["weather"].set(self.settings["weather"])      # stays as it was until a place is chosen
            self.place_win.open()
            return
        self.settings["weather"] = val
        save_settings(self.settings)
        self.weather.refresh_now()

    def toggle_weather_sky(self):
        self.settings["weather_sky"] = self.vars["weather_sky"].get()
        save_settings(self.settings)

    def toggle_weather_front(self):
        self.settings["weather_front"] = self.vars["weather_front"].get()
        save_settings(self.settings)
        self.sky.restack()

    def toggle_ground(self):
        self.settings["ground"] = self.vars["ground"].get()
        save_settings(self.settings)
        self.ground.sync()

    def toggle_can(self):
        self.settings["show_can"] = self.vars["can"].get()
        if not self.settings["show_can"]:
            self.can.put_out(quiet=True)
            for c in self.critters.values():
                if c.state in ("perch", "perch_loot"):
                    c.leave_perch()
                elif c.state == "in_can":
                    c.emerge()
        save_settings(self.settings)

    def toggle_real(self):
        self.settings["real_trash"] = self.vars["real"].get()
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        save_settings(self.settings)

    def toggle_chat(self):
        self.settings["chatty"] = self.vars["chat"].get()
        if not self.settings["chatty"]:
            for c in self.critters.values():
                c.bubble.hush()
        save_settings(self.settings)

    def toggle_topmost(self):
        on = self.vars["top"].get()
        self.settings["topmost"] = PREFS["topmost"] = on
        wins = [self.can.win.win, self.pomo.badge.win] + \
            [w for c in list(self.critters.values()) + list(self.flock) for w in (c.win.win, c.bubble.win)]
        for w in wins:
            try:
                w.attributes("-topmost", on)
                if on:
                    w.lift()
            except tk.TclError:
                pass
        self.sky.restack()
        self.ground.restack()
        self.apply_layer()
        self.layer_upkeep(time.monotonic() + 10)           # straight back down if we just left on-top mode
        save_settings(self.settings)

    def toggle_behind_icons(self):
        self.settings["decor_behind_icons"] = self.vars["behind_icons"].get()
        save_settings(self.settings)
        self.apply_layer()

    def toggle_fullscreen(self):
        self.settings["hide_fullscreen"] = self.vars["fs"].get()
        if not self.settings["hide_fullscreen"]:
            self.fs_mon = None
        save_settings(self.settings)

    def set_size(self, name):
        self.settings["size"] = name
        save_settings(self.settings)
        self.scale = self.scale_for(name)
        self.disperse_murder(instant=True)
        self.can.rescale()
        for c in self.critters.values():
            c.rescale()
        self.load_items()
        for sn in self.snacks:
            sn.rescale()

    def set_style(self, name=None):
        self.settings["style"] = name or self.vars["style"].get()
        self.loaded_style = self.settings["style"]
        save_settings(self.settings)
        self.disperse_murder(instant=True)
        self.can.rescale()
        for c in self.critters.values():
            c.rescale()
        self.load_items()
        for sn in self.snacks:
            sn.rescale()

    # ---- start with Windows (HKCU\\...\\Run registry value; per-user, no admin rights needed)
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    RUN_NAME = "DesktopPests"

    def startup_command(self):
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        return f'"{pyw if os.path.exists(pyw) else sys.executable}" "{os.path.abspath(__file__)}"'

    def startup_enabled(self):
        if not IS_WIN:
            return False
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, self.RUN_NAME)
            return True
        except OSError:
            return False

    def toggle_startup(self):
        if not IS_WIN:
            return
        import winreg
        on = self.vars["start"].get()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, self.RUN_NAME, 0, winreg.REG_SZ, self.startup_command())
                else:
                    try:
                        winreg.DeleteValue(k, self.RUN_NAME)
                    except FileNotFoundError:
                        pass
        except OSError as e:
            log_error(f"startup: {e}")
        self.vars["start"].set(self.startup_enabled())

    def quit(self):
        """Everyone heads off screen, then the app closes. Quitting a second time closes immediately."""
        inv = self.inventory()
        for sn in list(self.snacks):          # anything still lying around goes back in the stash
            if sn.bites == 0:
                inv[sn.item] = inv.get(sn.item, 0) + 1
            sn.remove()
        self.settings["needs_saved_at"] = time.time()
        save_settings(self.settings)
        if self.quitting or self.snoozed():
            self.root.destroy()
            return
        self.quitting = True
        self.ground.clear()
        self.sky.clear()
        self.tray.remove()
        self.pomo.badge.show(False)
        self.disperse_murder()
        leaving = [c for c in self.critters.values()
                   if not (c.hidden and c.state == "offscreen") and c.shy_since is None]
        left = {"n": len(leaving)}

        def one_gone():
            left["n"] -= 1
            if left["n"] <= 0:
                self.root.after(300, self.root.destroy)
        for c in leaving:
            c.departing = None
            c.depart(one_gone, fast=True)
            c.say(c.line("bye", "bye!"), 2.5, force=True)
        if not leaving:
            self.root.after(200, self.root.destroy)
        self.root.after(6000, self.root.destroy)       # in case anyone dawdles

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()

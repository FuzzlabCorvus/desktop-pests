"""Notices *that* you're typing or clicking -- never what -- and keeps simple daily activity stats.

How it works (Windows): GetLastInputInfo says when the last keyboard-or-mouse input happened. If that time moves
while the pointer stays put and no mouse button changed, it was the keyboard. Mouse buttons are read with
GetAsyncKeyState for the three mouse buttons only. No hooks are installed and no key is ever identified, so it
can't log what you type (and doesn't look like a keylogger to antivirus software).
"""

import ctypes
import time

from .core import IS_WIN, log_error

if IS_WIN:
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    _user32_in = ctypes.windll.user32
    _user32_in.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    _user32_in.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32_in.GetAsyncKeyState.restype = ctypes.c_short

VK_MOUSE = (0x01, 0x02, 0x04)        # left, right, middle mouse buttons -- the only "keys" ever checked
KEEP_DAYS = 14


def win_input_source():
    """(last input tick, any mouse button down) from Windows."""
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    _user32_in.GetLastInputInfo(ctypes.byref(info))
    down = any(_user32_in.GetAsyncKeyState(vk) & 0x8000 for vk in VK_MOUSE)
    return info.dwTime, down


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", ctypes.c_ushort), ("usUsage", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("hwndTarget", ctypes.c_void_p)]


class InputWatcher:
    """Tells keyboard input from mouse input without ever seeing a key.

    Windows says *when* the last input happened. On top of that we listen to the mouse alone (raw mouse input,
    which also catches movements too small to move the pointer, and the scroll wheel). Any input the mouse didn't
    cause was the keyboard. Each input is classified a moment after it happens, once the mouse messages for it
    have had time to arrive."""
    TYPING_GAP = 1.2          # seconds without a keystroke that still counts as "still typing"
    MOUSE_SLACK = 0.08        # a mouse message this close to an input means the mouse caused it

    def __init__(self):
        self.source = win_input_source if IS_WIN else None    # tests plug in their own
        self.tick = None
        self.ptr = None
        self.down = False
        self.key_events = 0       # each key press and release counts (so about two per keystroke)
        self.key_times = []
        self.clicks = 0
        self.last_key = -1e9
        self.last_click = -1e9
        self.last_any = time.monotonic()
        self.typing_since = None
        self.click_times = []
        self.failed = False
        self.raw_mouse = False    # listening to the mouse directly (see attach)
        self.mouse_at = -1e9
        self.pending = None       # (time, pointer moved?, button changed?) of an input not yet classified

    def attach(self, hwnd):
        """Windows: ask for raw mouse input (mouse only) at hwnd; its window procedure must call mouse_event()
        for WM_INPUT. Without this, only inputs that move the pointer count as the mouse."""
        if not IS_WIN or not hwnd:
            return False
        try:
            dev = RAWINPUTDEVICE(0x01, 0x02, 0x00000100, hwnd)       # generic desktop / mouse, RIDEV_INPUTSINK
            self.raw_mouse = bool(ctypes.windll.user32.RegisterRawInputDevices(
                ctypes.byref(dev), 1, ctypes.sizeof(RAWINPUTDEVICE)))
        except Exception as e:
            log_error(f"raw mouse input: {e!r}")
            self.raw_mouse = False
        return self.raw_mouse

    def mouse_event(self):
        self.mouse_at = time.monotonic()

    def key_event(self, t):
        if t - self.last_key > self.TYPING_GAP:
            self.typing_since = t
        self.key_events += 1
        self.last_key = t
        self.key_times = [k for k in self.key_times if t - k < 2.0] + [t]

    def poll(self, now, ptr):
        moved = self.ptr is not None and ptr != self.ptr
        self.ptr = ptr
        if moved:
            self.last_any = now
        if self.source is None or self.failed:
            return
        try:
            tick, down = self.source()
        except Exception as e:                       # never let this take the app down
            self.failed = True
            log_error(f"input watcher stopped: {e!r}")
            return
        changed_button = down != self.down
        if down and not self.down:
            self.clicks += 1
            self.last_click = now
            self.click_times = [t for t in self.click_times if now - t < 2.0] + [now]
        self.down = down
        if self.pending and now - self.pending[0] >= 0.06:          # classify the input we saw last time
            t, was_moved, was_button = self.pending
            self.pending = None
            from_mouse = was_moved or was_button or self.down or (
                self.raw_mouse and self.mouse_at >= t - self.MOUSE_SLACK)
            if not from_mouse:
                self.key_event(t)
        if self.tick is not None and tick != self.tick:
            self.last_any = now
            if self.pending:                                          # merge with the one still waiting
                self.pending = (self.pending[0], self.pending[1] or moved, self.pending[2] or changed_button)
            else:
                self.pending = (now, moved, changed_button or down)
        self.tick = tick

    def typing(self, now):
        """Really typing: at least a few keystrokes in the last two seconds, for at least a second, and one
        just now."""
        recent = sum(1 for k in self.key_times if now - k < 2.0)
        return (now - self.last_key < self.TYPING_GAP and recent >= 4 and self.typing_since is not None
                and now - self.typing_since > 0.8)

    def click_burst(self, now):
        return len([t for t in self.click_times if now - t < 2.0]) >= 6

    def idle(self, now):
        return now - self.last_any


class ActivityStats:
    """Per-day totals kept in settings["stats"]: active minutes, typing minutes, about how many keystrokes,
    and clicks. Only counts -- nothing about what was typed or clicked."""

    def __init__(self, app):
        self.app = app
        self.seen_keys = 0
        self.seen_clicks = 0
        self.earn_left = None

    def data(self):
        st = self.app.settings.get("stats")
        if not isinstance(st, dict) or not isinstance(st.get("days"), dict):
            st = self.app.settings["stats"] = {"days": {}, "earn": 0.0}
        return st

    def today(self):
        day = time.strftime("%Y-%m-%d")
        days = self.data()["days"]
        if day not in days:
            days[day] = {"active": 0.0, "typing": 0.0, "keys": 0, "clicks": 0}
            for old in sorted(days)[:-KEEP_DAYS]:
                del days[old]
        return days[day]

    def tick(self, now, dt, watcher):
        """Called a few times a second. Returns True when another active half hour has earned a snack."""
        d = self.today()
        keys = watcher.key_events - self.seen_keys
        clicks = watcher.clicks - self.seen_clicks
        self.seen_keys, self.seen_clicks = watcher.key_events, watcher.clicks
        d["keys"] += keys / 2.0
        d["clicks"] += clicks
        earned = False
        if watcher.idle(now) < 60:
            d["active"] += dt
            st = self.data()
            st["earn"] = st.get("earn", 0.0) + dt
            if st["earn"] >= 1800:
                st["earn"] -= 1800
                earned = True
        if watcher.typing(now):
            d["typing"] += dt
        return earned

    def week(self):
        """The last seven days, oldest first: [(label, active minutes, typing minutes, keys, clicks)]."""
        days = self.data()["days"]
        out = []
        for back in range(6, -1, -1):
            t = time.localtime(time.time() - back * 86400)
            key = time.strftime("%Y-%m-%d", t)
            d = days.get(key, {})
            out.append((time.strftime("%a", t), d.get("active", 0) / 60, d.get("typing", 0) / 60,
                        int(d.get("keys", 0)), int(d.get("clicks", 0))))
        return out

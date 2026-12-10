"""Windows check, run by the desktop-probe workflow (GitHub's machines only): mouse jiggles and scrolling must not
count as typing; tapping a key must; and a pest typing along must stop soon after the keys do.
Uses SendInput with Shift only (types nothing). Prints one line: TYPING {...}."""
import ctypes
import json
import os
import sys
import tempfile
import time
from ctypes import wintypes

home = tempfile.mkdtemp()
os.environ["APPDATA"] = home
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pestkit  # noqa: E402

u = ctypes.windll.user32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class INPUT(ctypes.Structure):
    class U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", U)]


def send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    u.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def mouse_move(dx):
    i = INPUT(type=0)
    i.mi = MOUSEINPUT(dx, 0, 0, 0x0001, 0, None)          # MOUSEEVENTF_MOVE (relative)
    return i


def wheel(delta):
    i = INPUT(type=0)
    i.mi = MOUSEINPUT(0, 0, ctypes.c_ulong(delta & 0xFFFFFFFF).value, 0x0800, 0, None)   # MOUSEEVENTF_WHEEL
    return i


def shift(up):
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(0x10, 0, 0x0002 if up else 0, 0, None)  # VK_SHIFT
    return i


cfg = os.path.join(home, "DesktopPests")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"setup_done": True, "splash": False, "pests": ["jimothy"], "hydration_enabled": False, "movement_enabled": False,
               "pomodoro_enabled": False}, f)
app = pestkit.App()
R, W = app.root, app.watcher
info = {"raw_mouse": W.raw_mouse}
u.SetCursorPos(500, 400)
marks = {}


def every(ms, n, fn, then=None, i=0):
    if i < n:
        fn(i)
        R.after(ms, lambda: every(ms, n, fn, then, i + 1))
    elif then:
        then()


def jiggle(i):           # a hand resting on the mouse: +1 then -1 within one poll, so the pointer ends where it was
    send(mouse_move(1), mouse_move(-1))


def scroll(i):
    send(wheel(120 if i % 2 else -120))


def tap(i):
    send(shift(False))
    R.after(40, lambda: send(shift(True)))


def phase_jiggle():
    marks["k0"] = W.key_events
    every(50, 80, jiggle, phase_scroll)            # 4 s


def phase_scroll():
    info["keys_from_jiggling"] = W.key_events - marks["k0"]
    marks["k1"] = W.key_events
    every(100, 20, scroll, phase_type)             # 2 s


def phase_type():
    info["keys_from_scrolling"] = W.key_events - marks["k1"]
    info["typing_after_mouse_only"] = W.typing(time.monotonic())
    marks["k2"] = W.key_events
    c = app.critters["jimothy"]
    c.recall()
    c.go("idle", 99)
    every(160, 19, tap, stop_typing)               # about 3 s of tapping, ~6 keys a second
    R.after(1500, lambda: (info.update(typing_while_tapping=W.typing(time.monotonic())), c.start_typing(),
                           info.update(pest_state_while_tapping=c.state)))


def stop_typing():
    marks["stopped"] = time.monotonic()
    info["key_events_from_19_taps"] = W.key_events - marks["k2"]
    watch()


def watch():
    c = app.critters["jimothy"]
    if c.state != "typing" or time.monotonic() - marks["stopped"] > 10:
        info["pest_stopped_typing_after_s"] = round(time.monotonic() - marks["stopped"], 2)
        info["typing_after_stop"] = W.typing(time.monotonic())
        print("TYPING " + json.dumps(info), flush=True)
        app.quitting = True
        R.destroy()
        return
    R.after(50, watch)


R.after(4000, phase_jiggle)
R.mainloop()

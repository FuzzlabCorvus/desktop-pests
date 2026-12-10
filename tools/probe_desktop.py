"""Windows: which ways of tucking a window behind the desktop icons actually show on screen?
(Used by the desktop-probe workflow; prints one JSON line.) Needs Pillow for the screenshot."""
import ctypes
import json
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pestkit  # noqa: E402
from PIL import ImageGrab  # noqa: E402

u = ctypes.windll.user32
u.GetWindowLongW.restype = ctypes.c_long
PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
QUIET = 0x0001 | 0x0002 | 0x0010   # NOSIZE | NOMOVE | NOACTIVATE


def cls(h):
    buf = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(h, buf, 64)
    return buf.value


def minimise_others():
    keep = {"Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"}

    def cb(h, lp):
        if u.IsWindowVisible(h) and cls(h) not in keep and not cls(h).startswith("Tk"):
            u.ShowWindow(h, 6)
        return True
    u.EnumWindows(PROC(cb), 0)


def children(parent):
    out = []
    h = u.GetWindow(parent, 5)            # GW_CHILD: top of the child z-order
    while h:
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        out.append({"cls": cls(h), "vis": bool(u.IsWindowVisible(h)),
                    "ex": hex(u.GetWindowLongW(h, -20) & 0xFFFFFFFF), "rect": [r.left, r.top, r.right, r.bottom]})
        h = u.GetWindow(h, 2)             # GW_HWNDNEXT
    return out


minimise_others()
time.sleep(1.0)
root = tk.Tk()
root.withdraw()
progman = u.FindWindowW("Progman", None)
res = ctypes.c_size_t()
u.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0002, 1000, ctypes.byref(res))
time.sleep(0.5)
defview = u.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
worker_child = u.FindWindowExW(progman, None, "WorkerW", None)
top_workers = []


def cb(h, lp):
    if cls(h) == "WorkerW":
        top_workers.append(h)
    return True
u.EnumWindows(PROC(cb), 0)
info = {"windows": sys.getwindowsversion().build, "progman_children": children(progman),
        "progman_ex": hex(u.GetWindowLongW(progman, -20) & 0xFFFFFFFF),
        "top_level_workerw": [{"vis": bool(u.IsWindowVisible(h)), "kids": [c["cls"] for c in children(h)]}
                              for h in top_workers]}


def make(colour, x, y, layered=True):
    w = pestkit.make_overlay(root)
    tk.Frame(w, bg=colour, width=120, height=120).pack()
    w.geometry(f"120x120+{x}+{y}")
    root.update()
    h = pestkit.overlay_hwnd(w)
    if not layered:
        ex = u.GetWindowLongW(h, -20) & 0xFFFFFFFF
        u.SetWindowLongW(h, -20, ctypes.c_long(ex & ~0x00080000).value)
    return w, h


def child_of(h, parent, after, x, y, lwa=1):
    """lwa: 0 = not layered, 1 = colour key (magenta), 2 = alpha 255, 3 = both."""
    style = u.GetWindowLongW(h, -16) & 0xFFFFFFFF
    u.SetWindowLongW(h, -16, ctypes.c_long((style & ~0x80000000) | 0x40000000).value)
    ex = u.GetWindowLongW(h, -20) & 0xFFFFFFFF
    ex = (ex | 0x00080000) if lwa else (ex & ~0x00080000)
    u.SetWindowLongW(h, -20, ctypes.c_long(ex).value)
    u.SetParent(h, parent)
    if lwa:
        u.SetLayeredWindowAttributes(h, 0x00FF00FF, 255, lwa)
    pt = wintypes.POINT(0, 0)
    u.ClientToScreen(parent, ctypes.byref(pt))
    u.SetWindowPos(h, after, x - pt.x, y - pt.y, 120, 120, 0x0010 | 0x0040 | 0x0020)  # NOACTIVATE|SHOW|FRAMECHANGED
    u.RedrawWindow(h, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)   # INVALIDATE|ERASE|ALLCHILDREN|UPDATENOW
    return [pt.x, pt.y]


tests = {}
spots = {}
W = worker_child
cases = [
    ("pm_below_icons_alpha", "#ff2020", 220, 30, lambda h, x, y: child_of(h, progman, defview, x, y, 2)),
    ("pm_below_icons_both", "#ff8000", 360, 30, lambda h, x, y: child_of(h, progman, defview, x, y, 3)),
    ("pm_top_alpha", "#e0e000", 500, 30, lambda h, x, y: child_of(h, progman, 0, x, y, 2)),
    ("pm_top_key", "#00c0c0", 640, 30, lambda h, x, y: child_of(h, progman, 0, x, y, 1)),
    ("workerw_alpha", "#a000ff", 220, 200, lambda h, x, y: child_of(h, W, 0, x, y, 2) if W else None),
    ("workerw_both", "#00ff80", 360, 200, lambda h, x, y: child_of(h, W, 0, x, y, 3) if W else None),
    ("workerw_plain", "#ff60c0", 500, 200, lambda h, x, y: child_of(h, W, 0, x, y, 0) if W else None),
    ("pm_bottom_alpha", "#8080ff", 640, 200, lambda h, x, y: child_of(h, progman, 1, x, y, 2)),
]
keep = []
for name, colour, x, y, how in cases:
    w, h = make(colour, x, y)
    keep.append(w)
    try:
        tests[name] = {"offset": how(h, x, y)}
    except Exception as e:
        tests[name] = {"error": repr(e)}
    spots[name] = (x, y, colour)
for _ in range(25):
    root.update()
    time.sleep(0.1)
img = ImageGrab.grab().convert("RGB")
px = img.load()


def share(x0, y0, colour):
    want = tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))
    pts = [(x, y) for x in range(x0 + 6, x0 + 114, 6) for y in range(y0 + 6, y0 + 114, 6)]
    return round(sum(1 for p in pts if sum(abs(a - b) for a, b in zip(px[p], want)) < 60) / len(pts), 2)


for name, (x, y, colour) in spots.items():
    tests[name]["visible"] = share(x, y, colour)
info["tests"] = tests
info["progman_children_after"] = [c["cls"] for c in children(progman)]
grid = img.crop((0, 0, 900, 400)).resize((180, 80)).tobytes().hex()
print("PROBE " + json.dumps(info), flush=True)
for i in range(0, len(grid), 20000):
    print(f"GRID{i // 20000:02d} " + grid[i:i + 20000], flush=True)

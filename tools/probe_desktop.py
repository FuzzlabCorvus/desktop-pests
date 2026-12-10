"""Windows: does tucking a window behind the desktop icons work here, and where are the icons?
(Used by the desktop-probe workflow; prints PROBE {...} and a coarse screenshot as GRIDnn lines.) Needs Pillow."""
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
PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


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


def square(root, colour, x, y):
    w = pestkit.make_overlay(root)
    tk.Frame(w, bg=colour, width=140, height=140).pack()
    w.geometry(f"140x140+{x}+{y}")
    return w


minimise_others()
time.sleep(1.0)
root = tk.Tk()
root.withdraw()
info = {"windows": sys.getwindowsversion().build}
host, below = pestkit.wallpaper_layer()
info["host"] = cls(host) if host else None
red = square(root, "#ff2020", 0, 0)               # over the icons
red2 = square(root, "#ff2020", 320, 40)           # over bare wallpaper
root.update()
info["embedded"] = [pestkit.embed_behind_icons(red), pestkit.embed_behind_icons(red2)]
for w, (x, y) in ((red, (0, 0)), (red2, (320, 40))):
    ox, oy = pestkit.embed_offset(w)
    w.geometry(f"140x140+{x - ox}+{y - oy}")
    if not pestkit.is_embedded(w):
        pestkit.overlay_show(w)
        pestkit.stack_on_desktop([w])
info["icon_zone"] = pestkit.desktop_icon_zone()
for _ in range(25):
    root.update()
    time.sleep(0.1)
img = ImageGrab.grab().convert("RGB")
px = img.load()


def share(x0, y0):
    pts = [(x, y) for x in range(x0 + 5, x0 + 135, 5) for y in range(y0 + 5, y0 + 135, 5)]
    return round(sum(1 for p in pts if px[p][0] > 200 and px[p][1] < 80 and px[p][2] < 80) / len(pts), 2)


info["red_over_icons"] = share(0, 0)
info["red_on_wallpaper"] = share(320, 40)
grid = img.crop((0, 0, 640, 400)).resize((128, 80)).tobytes().hex()
print("PROBE " + json.dumps(info), flush=True)
for i in range(0, len(grid), 20000):
    print(f"GRID{i // 20000:02d} " + grid[i:i + 20000], flush=True)

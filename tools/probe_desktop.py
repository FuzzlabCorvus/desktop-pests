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
first_host = host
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
time.sleep(1.0)
later_host, _ = pestkit.wallpaper_layer()
info["host_changed"] = bool(first_host and later_host and first_host != later_host)
info["first_host_visible"] = bool(first_host and u.IsWindowVisible(first_host))
info["first_host_alive"] = bool(first_host and u.IsWindow(first_host))
# hand-made and app-made variants on the classic host, all red (the default wallpapers are blue)
variants = {}
if host:
    for i, (name, lwa) in enumerate((("manual_plain", 0), ("manual_key", 1), ("manual_alpha", 2), ("app", None))):
        x, y = 480 + 150 * (i % 2), 40 + 150 * (i // 2)
        w = square(root, "#ff2020", x, y)
        root.update()
        h = pestkit.overlay_hwnd(w)
        if lwa is None:
            pestkit.embed_behind_icons(w)
            w.geometry(f"140x140+{x}+{y}")
        else:
            style = u.GetWindowLongW(h, -16) & 0xFFFFFFFF
            u.SetWindowLongW(h, -16, ctypes.c_long((style & ~0x80000000) | 0x40000000).value)
            ex = u.GetWindowLongW(h, -20) & 0xFFFFFFFF
            ex = (ex | 0x00080000) if lwa else (ex & ~0x00080000)
            u.SetWindowLongW(h, -20, ctypes.c_long(ex).value)
            u.SetParent(h, host)
            if lwa:
                u.SetLayeredWindowAttributes(h, 0x00FF00FF, 255, lwa)
            u.SetWindowPos(h, 0, x, y, 140, 140, 0x0010 | 0x0040 | 0x0020)
            u.RedrawWindow(h, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)
        variants[name] = (x, y, w)
for _ in range(25):
    root.update()
    time.sleep(0.1)
img = ImageGrab.grab().convert("RGB")
px = img.load()


def share(x0, y0):
    pts = [(x, y) for x in range(x0 + 5, x0 + 135, 5) for y in range(y0 + 5, y0 + 135, 5)]
    return round(sum(1 for p in pts if px[p][0] > 200 and px[p][1] < 80 and px[p][2] < 80) / len(pts), 2)


for name, (x, y, w) in variants.items():
    pts = [(xx, yy) for xx in range(x + 5, x + 135, 5) for yy in range(y + 5, y + 135, 5)]
    info["variant_" + name] = round(sum(1 for p in pts if px[p][0] > 200 and px[p][1] < 80 and px[p][2] < 80)
                                    / len(pts), 2)
info["manifest_win10"] = sys.getwindowsversion().major >= 10
info["red_over_icons"] = share(0, 0)
info["red_on_wallpaper"] = share(320, 40)
grid = img.crop((0, 0, 800, 400)).resize((160, 80)).tobytes().hex()
print("PROBE " + json.dumps(info), flush=True)
for i in range(0, len(grid), 20000):
    print(f"GRID{i // 20000:02d} " + grid[i:i + 20000], flush=True)

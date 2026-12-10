"""Windows: is a window tucked behind the desktop icons actually visible? (Used by the desktop-probe workflow.)

Puts a red square behind the icons, a blue one stacked just above the desktop, takes a screenshot, and reports
which colour shows at each spot. Needs Pillow (for the screenshot only)."""
import json
import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pestkit  # noqa: E402
from PIL import ImageGrab  # noqa: E402


def square(root, colour, x, y):
    w = pestkit.make_overlay(root)
    tk.Frame(w, bg=colour, width=160, height=160).pack()
    w.geometry(f"160x160+{x}+{y}")
    return w


def minimise_others():
    """Get the runner's console (and anything else) out of the way, so we can see the desktop."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    keep = {"Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"}
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, buf, 64)
        if u.IsWindowVisible(h) and buf.value not in keep and not buf.value.startswith("Tk"):
            u.ShowWindow(h, 6)                            # SW_MINIMIZE
        return True
    u.EnumWindows(proc(cb), 0)


minimise_others()
time.sleep(1.0)
root = tk.Tk()
root.withdraw()
ctl = tk.Toplevel(root)                       # an ordinary window, to show the screenshot works at all
tk.Frame(ctl, bg="#20e020", width=160, height=160).pack()
ctl.geometry("160x160+600+520")
red = square(root, "#ff2020", 0, 0)           # over the column of desktop icons
blue = square(root, "#2040ff", 0, 200)
root.update()
host, below = pestkit.wallpaper_layer()
embedded = pestkit.embed_behind_icons(red)
if embedded:
    ox, oy = pestkit.embed_offset(red)
    red.geometry(f"160x160+{0 - ox}+{0 - oy}")
pestkit.overlay_show(blue)
pestkit.stack_on_desktop([blue])
for _ in range(20):
    root.update()
    time.sleep(0.1)
img = ImageGrab.grab()
report = {"embedded": embedded, "screen": img.size, "control_spot": img.getpixel((680, 600))[:3]}
px = img.convert("RGB").load()


def share(x0, y0, test):
    pts = [(x, y) for x in range(x0 + 4, x0 + 156, 4) for y in range(y0 + 4, y0 + 156, 4)]
    return round(sum(1 for p in pts if test(px[p])) / len(pts), 2)


report["red_share"] = share(0, 0, lambda c: c[0] > 200 and c[1] < 80 and c[2] < 80)       # red where no icon
report["blue_share"] = share(0, 200, lambda c: c[2] > 200 and c[0] < 80)
report["red_visible"] = report["red_share"] > 0.3
report["icons_over_red"] = report["red_visible"] and report["red_share"] < 0.97
small = img.convert("RGB").crop((0, 0, 320, 400)).resize((80, 100))
report["grid"] = small.tobytes().hex()
img.save("probe.png")
print(json.dumps(report))

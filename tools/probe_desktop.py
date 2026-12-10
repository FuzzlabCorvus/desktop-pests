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


root = tk.Tk()
root.withdraw()
ctl = tk.Toplevel(root)                       # an ordinary window, to show the screenshot works at all
tk.Frame(ctl, bg="#20e020", width=160, height=160).pack()
ctl.geometry("160x160+60+520")
red = square(root, "#ff2020", 300, 300)
blue = square(root, "#2040ff", 600, 300)
root.update()
host, below = pestkit.wallpaper_layer()
embedded = pestkit.embed_behind_icons(red)
if embedded:
    ox, oy = pestkit.embed_offset(red)
    red.geometry(f"160x160+{300 - ox}+{300 - oy}")
pestkit.overlay_show(blue)
pestkit.stack_on_desktop([blue])
for _ in range(20):
    root.update()
    time.sleep(0.1)
img = ImageGrab.grab()
report = {"embedded": embedded, "red_spot": img.getpixel((380, 380))[:3], "blue_spot": img.getpixel((680, 380))[:3],
          "screen": img.size}
report["red_visible"] = report["red_spot"][0] > 200 and report["red_spot"][1] < 80
report["control_spot"] = img.getpixel((140, 600))[:3]
small = img.convert("RGB").resize((64, 48))
report["grid"] = small.tobytes().hex()
img.save("probe.png")
print(json.dumps(report))

"""Windows end-to-end check, run by the desktop-probe workflow: start the app with "Always cloudy" and check that
clouds never cover the desktop icons (while still showing elsewhere along the top of the screen).

Prints one line: PROBE {...}. Needs Pillow (for the screenshots only)."""
import ctypes
import json
import os
import sys
import tempfile
import time
from ctypes import wintypes

home = tempfile.mkdtemp()
os.environ["APPDATA"] = home                       # a fresh settings folder
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pestkit  # noqa: E402
from PIL import ImageChops, ImageGrab  # noqa: E402

u = ctypes.windll.user32
PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def minimise_others():
    keep = {"Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"}

    def cb(h, lp):
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, buf, 64)
        if u.IsWindowVisible(h) and buf.value not in keep and not buf.value.startswith("Tk"):
            u.ShowWindow(h, 6)
        return True
    u.EnumWindows(PROC(cb), 0)


minimise_others()
time.sleep(1.0)
before = ImageGrab.grab().convert("RGB")
cfg = os.path.join(home, "DesktopPests")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"setup_done": True, "pests": ["crow"], "weather": "cloudy", "weather_amount": 2.0,
               "hydration_enabled": False, "movement_enabled": False, "pomodoro_enabled": False,
               "show_can": False, "ground": False}, f)
app = pestkit.App()
info = {"windows": sys.getwindowsversion().build}


def check():
    zone = app.icon_zone
    info["icon_zone"] = zone
    after = ImageGrab.grab().convert("RGB")
    diff = ImageChops.difference(before, after).convert("L").point(lambda v: 255 if v > 24 else 0)
    W, H = after.size
    if zone:
        l, t, r, b = zone
        inside = diff.crop((l, t, r, min(b, H // 2)))
        outside = diff.crop((r + 40, 0, W, H // 4))
        info["changed_over_icons"] = round(sum(inside.getdata()) / 255 / max(1, inside.size[0] * inside.size[1]), 3)
        info["changed_top_elsewhere"] = round(sum(outside.getdata()) / 255 / max(1, outside.size[0] * outside.size[1]), 3)
    info["clouds"] = sum(1 for st in app.sky.strips for p in st["parts"] if p["t"] == "drift")
    info["hidden_clouds"] = sum(1 for st in app.sky.strips for p in st["parts"] if p.get("hid"))
    print("PROBE " + json.dumps(info), flush=True)
    app.quitting = True
    app.root.destroy()


def push_cloud():
    """Put a cloud right over the icons, to prove it gets hidden there."""
    for st in app.sky.strips:
        for p in st["parts"]:
            if p["t"] == "drift" and app.icon_zone:
                p["x"] = app.icon_zone[0] - p["pw"] * 0.3
                p["vx"] = 0.0
                return


app.root.after(6000, push_cloud)
app.root.after(9000, check)
app.root.mainloop()

"""Windows end-to-end check, run by the desktop-probe workflow (on GitHub's machines, never yours).

Moves one desktop icon into the middle of the screen (like icons you've arranged yourself), starts the app with
heavy fog, and checks that the weather never draws over any icon while still showing elsewhere.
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
from pestkit import icons  # noqa: E402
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


def move_first_icon(x, y):
    """Test only: drag the first desktop icon to (x, y), via IFolderView::SelectAndPositionItems."""
    fv, _ = icons._folder_view()
    enum = ctypes.c_void_p()
    icons._call(fv, 8, [ctypes.c_uint, ctypes.POINTER(icons.GUID), ctypes.POINTER(ctypes.c_void_p)],
                2, ctypes.byref(icons._guid(icons.IID_IEnumIDList)), ctypes.byref(enum))
    pidl, got = ctypes.c_void_p(), ctypes.c_ulong()
    icons._call(enum, 3, [ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_ulong)],
                1, ctypes.byref(pidl), ctypes.byref(got))
    arr = (ctypes.c_void_p * 1)(pidl)
    pt = (wintypes.POINT * 1)(wintypes.POINT(x, y))
    icons._call(fv, 16, [ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint],
                1, arr, pt, 0x80)                               # SVSI_POSITIONITEM
    icons._release(enum)
    icons._release(fv)


minimise_others()
info = {"windows": sys.getwindowsversion().build}
W, H = ImageGrab.grab().size
try:
    move_first_icon(W // 2 - 40, H // 2 - 60)
    info["moved_icon"] = True
except OSError as e:
    info["moved_icon"] = repr(e)
time.sleep(1.5)
info["icons_found"] = icons.desktop_icon_rects()
before = ImageGrab.grab().convert("RGB")
cfg = os.path.join(home, "DesktopPests")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"setup_done": True, "splash": False, "pests": ["crow"], "weather": "fog", "weather_amount": 2.0,
               "hydration_enabled": False, "movement_enabled": False, "pomodoro_enabled": False,
               "show_can": False, "ground": False}, f)
app = pestkit.App()


def changed(diff, box):
    l, t, r, b = [int(v) for v in box]
    l, t, r, b = max(0, l + 6), max(0, t + 6), min(W, r - 6), min(H - 60, b - 6)
    if r <= l or b <= t:
        return None
    crop = diff.crop((l, t, r, b))
    return round(sum(crop.getdata()) / 255 / (crop.size[0] * crop.size[1]), 3)


def check():
    rects = app.icon_rects or []
    info["app_icons"] = len(rects)
    after = ImageGrab.grab().convert("RGB")
    diff = ImageChops.difference(before, after).convert("L").point(lambda v: 255 if v > 24 else 0)
    info["changed_over_each_icon"] = [changed(diff, r) for r in rects]
    info["changed_overall"] = changed(diff, (0, 0, W, H))
    info["holes"] = sum(len(st.get("holes", [])) for st in app.sky.strips)
    # now switch the setting off, as the toggle in the Pest Den does: the weather should cross the icons again
    app.settings["clear_of_icons"] = False
    app.settings_changed()
    app.root.after(6000, check_off)


def check_off():
    rects = app.icon_rects_seen
    after = ImageGrab.grab().convert("RGB")
    diff = ImageChops.difference(before, after).convert("L").point(lambda v: 255 if v > 24 else 0)
    info["toggle_off_holes"] = sum(len(st.get("holes", [])) for st in app.sky.strips)
    info["toggle_off_changed_over_icons"] = [changed(diff, r) for r in rects]
    print("PROBE " + json.dumps(info), flush=True)
    app.quitting = True
    app.root.destroy()


def remember():
    app.icon_rects_seen = list(app.icon_rects or [])


app.root.after(9500, remember)
app.root.after(10000, check)
app.root.mainloop()

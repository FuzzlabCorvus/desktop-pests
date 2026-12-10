"""Windows check for the Godot build, run by the godot-probe workflow on GitHub's machines (it moves the mouse).

For each graphics setup it:
  - puts a plain test window at a known place (a Tk window that records clicks),
  - starts Desktop Pests, waits, and takes a screenshot,
  - measures that the overlay is see-through (the desktop around the window barely changes) and that no rain
    falls inside the test window (it lands on its top edge instead),
  - clicks inside the test window *through* the overlay and checks the window got the click,
  - right-clicks Jimothy and checks the app opened its menu, then drags him and checks he moved.
Prints one GODOT {...} line per setup and SHOT lines (base64 PNG pieces) for a look at the real rendering."""
import base64
import ctypes
import ctypes.wintypes as wt
import io
import json
import os
import subprocess
import sys
import tempfile
import time

from PIL import ImageChops, ImageGrab, ImageStat

GODOT = sys.argv[1]
PROJECT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
u = ctypes.windll.user32
SW, SH = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
TW = (300, 230, 520, 330)          # test window: x, y, w, h

SETUPS = [
    ("compat-default", []),
    ("forward-d3d12", ["--rendering-method", "forward_plus", "--rendering-driver", "d3d12"]),
]


def shot(name, img):
    if img.width > 900:
        img = img.resize((img.width // 2, img.height // 2))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    b = base64.b64encode(buf.getvalue()).decode()
    parts = [b[i:i + 6000] for i in range(0, len(b), 6000)]
    for i, p in enumerate(parts):
        print(f"SHOT {name} {i + 1}/{len(parts)} {p}", flush=True)


class MI(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INP(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MI), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def mouse(flags):
    i = INP(type=0)
    i.mi.dwFlags = flags
    u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INP))


def move(x, y):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.12)


def click(x, y, right=False):
    move(x, y)
    mouse(0x0008 if right else 0x0002)
    time.sleep(0.06)
    mouse(0x0010 if right else 0x0004)


def drag(x0, y0, x1, y1):
    move(x0, y0)
    mouse(0x0002)
    time.sleep(0.15)
    for k in range(1, 13):
        move(x0 + (x1 - x0) * k / 12, y0 + (y1 - y0) * k / 12)
    time.sleep(0.2)
    mouse(0x0004)


def mean_diff(a, b, box):
    d = ImageChops.difference(a.crop(box).convert("L"), b.crop(box).convert("L"))
    return round(ImageStat.Stat(d).mean[0], 2)


def status(path):
    try:
        return json.load(open(path))
    except Exception:
        return {}


tmp = tempfile.mkdtemp()
clicks = os.path.join(tmp, "clicks.txt")
target_py = os.path.join(tmp, "target.py")
open(target_py, "w").write(f"""
import tkinter as tk
r = tk.Tk(); r.title('Probe target'); r.geometry('{TW[2]}x{TW[3]}+{TW[0]}+{TW[1]}'); r.configure(bg='#d8dee6')
r.attributes('-topmost', True); r.lift()
tk.Label(r, text='probe target', bg='#d8dee6', font=('Segoe UI', 14)).pack(pady=40)
def hit(e): open(r'{clicks}', 'a').write('click\\n')
r.bind_all('<Button-1>', hit)
r.mainloop()
""")
# the runner's own console windows cover most of its small screen: minimise them (on GitHub's machine only)
_cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
_wins = []
u.EnumWindows(_cb(lambda h, _: (_wins.append(h) if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h) > 0 else None) or True), 0)
for h in _wins:
    n = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(h, n, 64)
    if n.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
        u.ShowWindow(h, 6)                                      # SW_MINIMIZE
target = subprocess.Popen([sys.executable, target_py])
time.sleep(3)
move(SW - 20, 20)
base = ImageGrab.grab().convert("RGB")
shot("baseline", base)

for name, extra in SETUPS:
    st = os.path.join(tmp, name + ".json")
    log = open(os.path.join(tmp, name + ".log"), "w")
    user = ["--status=" + st, "--rain=1.5", "--pest-x=700"]
    if "--" in extra:
        cmd = [GODOT, "--path", PROJECT] + extra + user
    else:
        cmd = [GODOT, "--path", PROJECT] + extra + ["--"] + user
    if os.path.exists(clicks):
        os.remove(clicks)
    app = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    time.sleep(9)
    info = {"setup": name, "alive": app.poll() is None}
    s = status(st)
    info.update({k: s.get(k) for k in ("fps", "renderer", "method", "window", "exstyle", "drops", "landed", "roofs")})
    img = ImageGrab.grab().convert("RGB")
    shot(name, img)
    if name in ("compat-default", "forward-d3d12"):                  # full-size crops: the rain's real look
        shot(name + "-rain", img.crop((0, 40, 300, 340)))
        shot(name + "-roof", img.crop((TW[0] - 20, TW[1] - 60, TW[0] + 280, TW[1] + 40)))
    wx, wy = (s.get("window") or [0, 0])[:2]
    # see-through: the desktop to the left of the test window should look almost unchanged (faint rain only)
    info["diff_desktop"] = mean_diff(base, img, (20, 60, 260, 400))
    # rain stops on the test window: inside it (below its title bar) should be untouched
    info["diff_inside_window"] = mean_diff(base, img, (TW[0] + 20, TW[1] + 60, TW[0] + TW[2] - 20, TW[1] + TW[3] - 20))
    # clicks pass through the overlay to the test window
    click(TW[0] + TW[2] // 2, TW[1] + TW[3] // 2)
    time.sleep(0.6)
    info["click_through"] = os.path.exists(clicks) and "click" in open(clicks).read()
    # right-click Jimothy -> menu; then drag him
    s = status(st)
    p = s.get("pest") or {}
    if p:
        px, py = wx + p["x"] + p["w"] / 2, wy + p["y"] + p["h"] * 0.6
        click(px, py, right=True)
        time.sleep(1.2)
        s2 = status(st)
        info["menu_opened"] = any("menu opened" in e for e in s2.get("events", []))
        menu_img = ImageGrab.grab(bbox=(max(0, int(px) - 40), max(0, int(py) - 220), min(SW, int(px) + 300), min(SH, int(py) + 160)))
        shot(name + "-menu", menu_img)
        # click "Stop the rain" (the 3rd item) with the mouse, the way a person would
        m = s2.get("menu")
        info["menu_rect"] = m
        if m:
            click(wx + m[0] + 50, wx * 0 + m[1] + 16 + 27 * 2)
            time.sleep(1.2)
            s4 = status(st)
            info["stop_rain_clicked"] = any("menu item 2" in e for e in s4.get("events", []))
            info["rain_after_stop"] = [s4.get("rain_amount"), s4.get("drops")]
            # and back on with the keyboard: right-click, Down x3, Enter
            p = s4.get("pest") or p
            px, py = wx + p["x"] + p["w"] / 2, wy + p["y"] + p["h"] * 0.6
            click(px, py, right=True)
            time.sleep(1.0)
            for vk in (0x28, 0x28, 0x28, 0x0D):
                u.keybd_event(vk, 0, 0, 0)
                u.keybd_event(vk, 0, 2, 0)
                time.sleep(0.15)
            time.sleep(1.2)
            s5 = status(st)
            info["rain_after_keyboard_toggle"] = [s5.get("rain_amount"), s5.get("drops")]
            click(px, py, right=True)                                    # open it again for the Esc test
            time.sleep(1.0)
        u.keybd_event(0x1B, 0, 0, 0)
        u.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.6)
        closed = lambda: any("menu closed" in e for e in status(st).get("events", []))
        info["menu_closed_by_esc"] = closed() and status(st).get("menu") is None
        if not info["menu_closed_by_esc"]:
            click(TW[0] + 40, TW[1] + 120)                      # a click in another window should close it too
            time.sleep(0.6)
            info["menu_closed_by_click_elsewhere"] = closed()
        s = status(st)
        p = s.get("pest") or p
        px, py = wx + p["x"] + p["w"] / 2, wy + p["y"] + p["h"] * 0.6
        drag(px, py, px - 260, py - 240)
        time.sleep(1.5)
        s3 = status(st)
        ev = s3.get("events", [])
        info["picked_up"] = any("picked up" in e for e in ev)
        info["dropped"] = any("dropped at" in e for e in ev)
        p3 = s3.get("pest") or {}
        info["pest_moved_px"] = round(abs((p3.get("x") or 0) - p["x"]))
        info["pest_state_after"] = p3.get("state")
    info["events"] = (status(st).get("events") or [])[-8:]
    app.kill()
    time.sleep(1)
    log.close()
    info["log_tail"] = open(os.path.join(tmp, name + ".log"), errors="replace").read()[-700:]
    print("GODOT " + json.dumps(info), flush=True)

target.kill()

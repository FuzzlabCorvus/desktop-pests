"""Windows check for the Godot build, run by the godot-probe workflow on GitHub's machines (it moves the mouse
and starts the app with its own settings folder, never anyone's real one).

  1. "In front of everything" with rain over the windows: a plain test window (a Tk window that records clicks)
     sits on the screen. Checks: the app starts, the overlay is click-through (a click inside the test window
     gets there), rain stops on the test window's top edge (nothing falls inside it), Jimothy shows up,
     right-click opens the menu and Esc closes it, dragging moves him, the tray icon is there, music plays.
  2. A second copy started while it runs wakes the first one (the Pest Den opens) and exits.
  3. Snow, behind the windows, with the Den open on the Snacks tab (screenshots).
  4. The D3D12 renderer starts and draws.
Prints one GODOT {...} line per step and SHOT lines (base64 PNG pieces) for a look at the real rendering."""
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
TW = (300, 200, 520, 330)          # test window: x, y, w, h
results = []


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


class KI(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class INP(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MI), ("ki", KI), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def mouse(flags):
    i = INP(type=0)
    i.mi.dwFlags = flags
    u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INP))


def key(vk):
    for up in (0, 2):
        i = INP(type=1)
        i.ki.wVk = vk
        i.ki.dwFlags = up
        u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INP))
        time.sleep(0.05)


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


def wait_for(path, pred, secs=6.0):
    end = time.time() + secs
    s = status(path)
    while time.time() < end:
        s = status(path)
        if s and pred(s):
            return s, True
        time.sleep(0.25)
    return s, False


def report(info):
    results.append(info)
    print("GODOT " + json.dumps(info), flush=True)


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


def launch(name, settings, extra=(), user=(), wait=9.0):
    appdata = os.path.join(tmp, "appdata_" + name)
    os.makedirs(os.path.join(appdata, "DesktopPests"), exist_ok=True)
    s = {"splash": False, "setup_done": True, "hydration_enabled": False, "movement_enabled": False, "todo_enabled": False}
    s.update(settings)
    json.dump(s, open(os.path.join(appdata, "DesktopPests", "settings.json"), "w"))
    st = os.path.join(tmp, name + ".json")
    env = dict(os.environ, APPDATA=appdata)
    cmd = [GODOT, "--path", PROJECT] + list(extra) + ["--", "--status=" + st, "--no-intro"] + list(user)
    log = open(os.path.join(tmp, name + ".log"), "w")
    app = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
    time.sleep(wait)
    return app, st, env, appdata


def tail(name):
    try:
        return open(os.path.join(tmp, name + ".log"), errors="replace").read()[-1500:]
    except OSError:
        return ""


# ---- 1. in front of everything, rain over the windows
app, st, env, appdata = launch("front", {"pests": ["jimothy"], "topmost": True, "weather": "rain", "weather_front": True,
                                         "weather_amount": 1.5, "music": True, "pomo_badge": True})
s = status(st)
info = {"step": "front-rain", "alive": app.poll() is None, "fps": s.get("fps"), "renderer": s.get("renderer"),
        "tray": s.get("tray"), "music": s.get("music"), "sky": (s.get("sky") or {}).get("sky"), "windows": s.get("windows")}
move(SW - 20, 20)
time.sleep(0.5)
img = ImageGrab.grab().convert("RGB")
shot("front-rain", img)
x, y, w, h = TW
inner = (x + 30, y + 60, x + w - 30, y + h - 30)
info["diff_inside_window"] = mean_diff(base, img, inner)                   # rain stops on the window's top edge
info["diff_desktop_strip"] = mean_diff(base, img, (x + w + 40, y, x + w + 300, y + h))   # rain falls beside it
if os.path.exists(clicks):
    os.remove(clicks)
click(x + w // 2, y + h // 2)                                               # through the overlay and the rain
time.sleep(0.5)
info["click_through"] = os.path.exists(clicks)
pests = s.get("pests") or []
if pests:
    p = pests[0]
    box = (int(p["x"]), int(p["y"]), int(p["x"] + p["w"]), int(p["y"] + p["h"]))
    info["pest"] = {k: p[k] for k in ("id", "state", "x", "y", "visible")}
    info["diff_at_pest"] = mean_diff(base, img, box)
    cx, cy = p["x"] + p["w"] * 0.5, p["y"] + p["h"] * 0.6
    s2 = status(st)
    p2 = (s2.get("pests") or [p])[0]
    cx, cy = p2["x"] + p2["w"] * 0.5, p2["y"] + p2["h"] * 0.6
    click(cx, cy, right=True)
    s3, ok = wait_for(st, lambda q: q.get("menu"))
    info["menu_opened"] = ok
    info["menu_rect"] = s3.get("menu")
    time.sleep(0.4)
    shot("menu", ImageGrab.grab().convert("RGB"))
    key(0x1B)                                                               # Esc
    s4, ok = wait_for(st, lambda q: not q.get("menu"), 3)
    if not ok:                                                              # fall back to clicking elsewhere
        click(SW - 30, SH // 2)
        s4, ok = wait_for(st, lambda q: not q.get("menu"), 3)
        info["menu_closed_by"] = "click" if ok else None
    else:
        info["menu_closed_by"] = "esc"
    s5 = status(st)
    p5 = (s5.get("pests") or [p])[0]
    sx, sy = p5["x"] + p5["w"] * 0.5, p5["y"] + p5["h"] * 0.5
    drag(sx, sy, sx - 320, sy - 200)
    time.sleep(2.5)
    s6 = status(st)
    p6 = (s6.get("pests") or [p])[0]
    info["dragged_dx"] = round(p6["x"] - p5["x"])
    info["after_drag_state"] = p6["state"]
report(info)

# ---- 2. a second copy wakes the first
app2 = subprocess.Popen([GODOT, "--path", PROJECT], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    app2.wait(timeout=20)
    second_exited = True
except subprocess.TimeoutExpired:
    second_exited = False
    app2.kill()
s7, ok = wait_for(st, lambda q: q.get("den"), 6)
time.sleep(1)
shot("den-woken", ImageGrab.grab().convert("RGB"))
report({"step": "second-copy", "second_exited": second_exited, "den_opened": ok, "events": (s7.get("events") or [])[-6:]})
app.kill()
time.sleep(1)

# ---- 3. snow behind the windows, the Den on the Snacks tab
app, st, env, appdata = launch("behind", {"pests": ["jimothy", "crow", "possum"], "topmost": False, "weather": "blizzard",
                                          "ground": True, "style": "painted"}, user=["--open=den:snacks"], wait=12)
s = status(st)
move(SW - 20, 20)
img = ImageGrab.grab().convert("RGB")
shot("behind-snow-den", img)
report({"step": "behind-snow", "alive": app.poll() is None, "fps": s.get("fps"), "den": s.get("den"),
        "overlays": s.get("overlays"), "sky": (s.get("sky") or {}).get("sky"), "moss": (s.get("sky") or {}).get("moss"),
        "pests": [(p["id"], p["state"]) for p in s.get("pests") or []]})
app.kill()
time.sleep(1)

# ---- 4. the D3D12 renderer
app, st, env, appdata = launch("d3d12", {"pests": ["jimothy"], "topmost": True, "weather": "rain"},
                               extra=["--rendering-method", "forward_plus", "--rendering-driver", "d3d12"])
s = status(st)
img = ImageGrab.grab().convert("RGB")
shot("d3d12", img)
report({"step": "d3d12", "alive": app.poll() is None, "fps": s.get("fps"), "renderer": s.get("renderer"),
        "drawn": ((s.get("sky") or {}).get("sky") or {}).get("drawn")})
app.kill()
target.kill()
for name in ("front", "behind", "d3d12"):
    t = tail(name)
    if "ERROR" in t or "Exception" in t:
        print(f"--- log {name} ---\n{t}", flush=True)
print("SUMMARY " + json.dumps(results), flush=True)

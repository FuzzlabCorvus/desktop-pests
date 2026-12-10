"""Windows check, run by the desktop-probe workflow (on GitHub's machines only -- it moves the mouse and presses
keys): the splash screen and the themed right-click menu on a real desktop.

  splash shows with focus -> Enter releases the pests -> right-click a pest opens the menu with focus ->
  keyboard opens a submenu -> a click elsewhere closes it -> the tray icon opens it -> Esc closes it ->
  clicking "Open the Pest Den" runs it.

Prints MENU {...} plus SHOT lines (base64 PNG pieces) for a look at the real rendering."""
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

from PIL import ImageGrab

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
home = tempfile.mkdtemp()
cfg = os.path.join(home, "DesktopPests")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"setup_done": True, "splash": True, "pests": ["jimothy"], "hydration_enabled": False,
               "movement_enabled": False, "todo_enabled": False, "pomodoro_enabled": False, "style": "painted", "appearance": "light"}, f)
env = dict(os.environ, APPDATA=home)
u = ctypes.windll.user32
info = {}


def shot(name, rect=None):
    img = ImageGrab.grab(bbox=rect) if rect else ImageGrab.grab()
    if img.width > 900:
        img = img.resize((img.width // 2, img.height // 2))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    b = base64.b64encode(buf.getvalue()).decode()
    parts = [b[i:i + 6000] for i in range(0, len(b), 6000)]
    for i, p in enumerate(parts):
        print(f"SHOT {name} {i + 1}/{len(parts)} {p}", flush=True)


def windows(pid):
    out = []
    cb_t = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(h, _):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h):
            r = wt.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            n = ctypes.create_unicode_buffer(200)
            u.GetWindowTextW(h, n, 200)
            out.append((h, n.value, (r.left, r.top, r.right, r.bottom)))
        return True
    u.EnumWindows(cb_t(cb), 0)
    return out


def titled(pid, title):
    return [w for w in windows(pid) if w[1] == title]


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


def send(*inputs):
    arr = (INP * len(inputs))(*inputs)
    u.SendInput(len(inputs), arr, ctypes.sizeof(INP))


def click(x, y, right=False):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    down, up = (0x0008, 0x0010) if right else (0x0002, 0x0004)
    a, b = INP(type=0), INP(type=0)
    a.mi.dwFlags, b.mi.dwFlags = down, up
    send(a)
    time.sleep(0.05)
    send(b)


def key(vk):
    a, b = INP(type=1), INP(type=1)
    a.ki.wVk = b.ki.wVk = vk
    b.ki.dwFlags = 0x0002
    send(a)
    time.sleep(0.04)
    send(b)
    time.sleep(0.12)


def fg_is(h):
    return u.GetForegroundWindow() == h


app = subprocess.Popen([sys.executable, os.path.join(root, "desktop_pests.pyw")], env=env,
                       stdout=open(os.path.join(home, "out.log"), "w"), stderr=subprocess.STDOUT)
time.sleep(7)
pid = app.pid
def splashes():         # the splash card: titled like the app and about 560 px wide (a hidden helper shares the title)
    return [w for w in titled(pid, "Desktop Pests") if 400 < w[2][2] - w[2][0] < 800]


sp = splashes()
info["splash_shown"] = bool(sp)
info["windows_during_splash"] = len(windows(pid))
if sp:
    h, _, r = sp[0]
    info["splash_rect"] = r
    info["splash_has_focus"] = fg_is(h)
    shot("splash", r)
    if not info["splash_has_focus"]:
        click((r[0] + r[2]) / 2, r[1] + 30)          # the art: focuses it without choosing anything
        time.sleep(0.5)
    key(0x0D)                                       # Enter = Release the Pests
time.sleep(5)
info["splash_gone"] = not splashes()
sh = u.GetSystemMetrics(1)
small = [w for w in windows(pid) if 30 < w[2][2] - w[2][0] < 400 and 30 < w[2][3] - w[2][1] < 300
         and w[2][1] > sh // 2]
info["pest_windows_after_release"] = len(small)
shot("released")

# right-click a pest (or the can, which opens the same menu)
if small:
    _, _, r = small[0]
    click((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 10, right=True)
    time.sleep(1.2)
m = titled(pid, "Desktop Pests menu")
info["menu_open"] = len(m) == 1
if m:
    mh, _, mr = m[0]
    info["menu_rect"] = mr
    info["menu_has_focus"] = fg_is(mh)
    shot("menu", (mr[0] - 4, mr[1] - 4, mr[2] + 300, mr[3] + 4))
    for _ in range(7):                               # down to "Pests" (a submenu), then Right opens it
        key(0x28)
    key(0x27)
    time.sleep(0.6)
    info["submenu_by_keyboard"] = len(titled(pid, "Desktop Pests menu")) == 2
    shot("submenu", (mr[0] - 4, mr[1] - 4, mr[2] + 300, mr[3] + 4))
    click(u.GetSystemMetrics(0) // 2, 40)            # somewhere else
    time.sleep(0.8)
    info["closed_by_click_outside"] = not titled(pid, "Desktop Pests menu")

# the tray icon opens it too; Esc closes it
tray = u.FindWindowW("DesktopPestsTray", None)
if tray:
    u.SetCursorPos(u.GetSystemMetrics(0) - 80, u.GetSystemMetrics(1) - 20)
    u.PostMessageW(tray, 0x8000 + 1, 1, 0x0205)
    time.sleep(1.2)
    m = titled(pid, "Desktop Pests menu")
    info["tray_menu_open"] = bool(m)
    info["tray_menu_has_focus"] = bool(m) and fg_is(m[0][0])
    key(0x1B)
    time.sleep(0.6)
    info["closed_by_esc"] = not titled(pid, "Desktop Pests menu")

# click an item: "Open the Pest Den" (header 44 + five orders x 30 + separator 9, from the top padding 6 + border 1)
small = [w for w in windows(pid) if 30 < w[2][2] - w[2][0] < 400 and 30 < w[2][3] - w[2][1] < 300
         and w[2][1] > sh // 2]
if small:
    _, _, r = small[0]
    click((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + 10, right=True)
    time.sleep(1.2)
    m = titled(pid, "Desktop Pests menu")
    if m:
        _, _, mr = m[0]
        click(mr[0] + 60, mr[1] + 1 + 6 + 44 + 150 + 9 + 15)
        time.sleep(2.0)
info["den_opened_from_menu"] = bool(titled(pid, "Pest Den"))
info["menu_closed_after_item"] = not titled(pid, "Desktop Pests menu")
info["alive"] = app.poll() is None
app.kill()
time.sleep(0.5)
info["output"] = open(os.path.join(home, "out.log"), errors="replace").read()[-1200:]
errs = [os.path.join(dp, f) for dp, _, fs in os.walk(home) for f in fs if f.endswith(".log") and f != "out.log"]
info["error_logs"] = {os.path.basename(e): open(e, errors="replace").read()[-1200:] for e in errs}
print("MENU " + json.dumps(info), flush=True)

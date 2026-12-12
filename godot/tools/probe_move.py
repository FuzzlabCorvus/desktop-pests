"""Windows check: rain on a window that's being dragged stays on it (run by the godot-probe workflow with
script=probe_move.py). The test window gets wet, then is moved in small steps (as a drag does) a few times; after
each move every drip still on its way down must sit on the window's side, and the water must be along its new top."""
import ctypes, json, os, sys, time
sys.argv = sys.argv[:2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))
import ctypes.wintypes as wt

def target_hwnd():
    return u.FindWindowW(None, "Probe target")

def frame(h):
    r = wt.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r))
    return r.left, r.top, r.right, r.bottom

def drag(h, dx, dy, steps=30):
    rc = wt.RECT(); u.GetWindowRect(h, ctypes.byref(rc))
    for i in range(1, steps + 1):
        u.SetWindowPos(h, 0, rc.left + dx * i // steps, rc.top + dy * i // steps, 0, 0, 0x0001 | 0x0004 | 0x0010)
        time.sleep(0.033)

def check(name, st):
    time.sleep(0.8)
    s = status(st)
    h = target_hwnd()
    l, t, r, b = frame(h)
    sky = (s.get("sky") or {}).get("sky") or {}
    bad, ok = [], 0
    for d in sky.get("drips") or []:
        phase, xy = d.split(" ")
        x, y = map(float, xy.split(","))
        if phase == "fall": continue
        on_side = (l - 8 <= x <= l + 2 or r - 2 <= x <= r + 8) and t - 2 <= y <= b + 16
        if on_side: ok += 1
        elif x < l - 60 or x > r + 60 or y < t - 60 or y > b + 60: continue      # another window's drip
        else: bad.append(d)
    img = ImageGrab.grab().convert("RGB")
    shot(name, img.crop((max(0, l - 40), max(0, t - 40), min(SW, r + 40), min(SH, t + 120))))
    seen = ((sky.get("rects") or {}).get(str(h)))
    report({"step": name, "window": [l, t, r, b], "app_sees": seen, "drips_on_side": ok, "drips_off": bad, "films": sky.get("films"), "rills": sky.get("rills"),
            "alive": True})

app, st, env, appdata = launch("move", {"pests": ["jimothy"], "weather": "storm", "weather_front": False, "music": False, "topmost": False}, wait=16)
h = target_hwnd()
check("still", st)
drag(h, 220, 40); check("dragged-right-down", st)
drag(h, -300, -60); check("dragged-left-up", st)
for _ in range(3): drag(h, 120, 0, 10); drag(h, -120, 0, 10)
check("shaken", st)
# a real drag by the title bar, as a person does it (Windows runs its own move loop), looked at mid-drag too
def title_drag(h, dx, dy, name):
    l, t, r, b = frame(h)
    x0, y0 = (l + r) // 2, t + 14
    move(x0, y0); mouse(0x0002); time.sleep(0.2)
    for k in range(1, 21):
        u.SetCursorPos(int(x0 + dx * k / 20), int(y0 + dy * k / 20)); time.sleep(0.03)
        if k == 10: check(name + "-mid", st)
    time.sleep(0.2); mouse(0x0004)
    check(name + "-done", st)

# moving at a steady speed, as in a drag: how far the water on top trails (or leads) the window, in the picture
import threading
def glide(h, dx, secs):
    rc = wt.RECT(); u.GetWindowRect(h, ctypes.byref(rc))
    t0 = time.time()
    while True:
        k = min(1.0, (time.time() - t0) / secs)
        u.SetWindowPos(h, 0, int(rc.left + dx * k), rc.top, 0, 0, 0x0001 | 0x0004 | 0x0010)
        if k >= 1: break
        time.sleep(0.004)

def measure(img, l, t, r):
    """In the picture itself: where the window's title bar is, and where the water on its top starts and ends."""
    px = img.load()
    y = t + 15
    bright = [x for x in range(max(0, l - 200), min(SW, r + 200)) if min(px[x, y]) > 225]
    if not bright:
        return None
    wl, wr = bright[0], bright[-1]
    bgs = sorted(sum(px[x, t - 30]) for x in range(max(0, wl - 150), min(SW, wr + 150), 5))
    bg = bgs[len(bgs) // 2]
    def wet(x):
        # the sheet of water lying along the top: three rows in a row, just above the edge
        return any(all(0 <= x < SW and sum(px[x, yy]) > bg + 60 for yy in (y0, y0 + 1, y0 + 2)) for y0 in range(t - 7, t - 1))
    runs, start = [], None
    for x in range(max(0, wl - 120), min(SW, wr + 120)):
        if wet(x):
            if start is None: start = x
        elif start is not None:
            runs.append((start, x - 1)); start = None
    if start is not None: runs.append((start, min(SW, wr + 120) - 1))
    runs = [r for r in runs if r[1] - r[0] >= 20]               # raindrops are a few pixels wide; the sheet is long
    if not runs:
        return {"window": [wl, wr], "water": None}
    x0, x1 = runs[0][0], runs[-1][1]
    return {"window": [wl, wr], "water": [x0, x1], "offset_left": x0 - wl, "offset_right": x1 - wr}

def glides(tag):
  for speed in (500, 800):
    for sign in (1, -1):
        rc = wt.RECT(); u.GetWindowRect(h, ctypes.byref(rc))
        u.SetWindowPos(h, 0, 90 if sign > 0 else 420, rc.top, 0, 0, 0x0001 | 0x0004 | 0x0010)
        time.sleep(1.2)
        th = threading.Thread(target=glide, args=(h, sign * int(speed * 0.4), 0.4)); th.start()
        time.sleep(0.22)
        l, t, r, b = frame(h)
        img = ImageGrab.grab()
        th.join()
        m = measure(img, l, t, r)
        report({"step": f"glide {tag} {sign * speed}px/s", "measured": m})
        shot(f"glide-{tag}{sign * speed}", img.crop((max(0, l - 60), max(0, t - 40), min(SW, r + 60), min(SH, t + 60))))
        time.sleep(1.0)

def send_move(x, y):
    """A real mouse move (SendInput, absolute): Windows' drag loop follows these, not SetCursorPos."""
    i = INP(type=0)
    i.mi.dx = int(x * 65535 / max(1, SW - 1)); i.mi.dy = int(y * 65535 / max(1, SH - 1))
    i.mi.dwFlags = 0x0001 | 0x8000
    u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INP))

def mouse_glides(tag):
    """A real drag by the title bar at a steady speed (Windows' own move loop), looked at mid-drag."""
    for speed in (500, 900):
        for sign in (1, -1):
            rc = wt.RECT(); u.GetWindowRect(h, ctypes.byref(rc))
            u.SetWindowPos(h, 0, 90 if sign > 0 else 520, rc.top, 0, 0, 0x0001 | 0x0004 | 0x0010)
            time.sleep(1.4)
            l, t, r, b = frame(h)
            x0, y0 = (l + r) // 2, t + 14
            send_move(x0, y0); time.sleep(0.15); mouse(0x0002); time.sleep(0.25)
            dist, secs = sign * int(speed * 0.45), 0.45
            def run():
                t0 = time.time()
                while True:
                    k = min(1.0, (time.time() - t0) / secs)
                    send_move(x0 + dist * k, y0)              # real input: the move loop follows it
                    if k >= 1: break
                    time.sleep(0.002)
            th = threading.Thread(target=run); th.start()
            time.sleep(0.25)
            l, t, r, b = frame(h)
            img = ImageGrab.grab()
            th.join(); time.sleep(0.1); mouse(0x0004)
            m = measure(img, l, t, r)
            report({"step": f"mouse {tag} {sign * speed}px/s", "measured": m})
            shot(f"mouse-{tag}{sign * speed}", img.crop((max(0, l - 60), max(0, t - 40), min(SW, r + 60), min(SH, t + 60))))
            time.sleep(1.2)

glides("lead")

title_drag(h, 260, 60, "title-drag")
title_drag(h, -260, -60, "title-drag-back")
app.kill()
app, st, env, appdata = launch("move-grip", {"pests": ["jimothy"], "weather": "rain", "rain_amount": 0.25, "weather_front": False, "music": False, "topmost": False}, wait=16)
h = target_hwnd()
mouse_glides("grip")
app.kill()
app, st, env, appdata = launch("move-nogrip", {"pests": ["jimothy"], "weather": "rain", "rain_amount": 0.25, "weather_front": False, "music": False, "topmost": False, "weather_grip": False}, wait=16)
h = target_hwnd()
mouse_glides("nogrip")
app.kill()
app, st, env, appdata = launch("move-nolead", {"pests": ["jimothy"], "weather": "rain", "weather_front": False, "music": False, "topmost": False, "weather_lead": False}, wait=16)
glides("nolead")
app.kill()
target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

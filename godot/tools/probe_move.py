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

title_drag(h, 260, 60, "title-drag")
title_drag(h, -260, -60, "title-drag-back")
app.kill()
target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

"""Windows check: does touch work? Injects real Windows touch input (InjectTouchInput) on GitHub's machine:
a tap on a pest with the mouse pointer elsewhere (a finger has no hover), a second tap, a press-and-hold (the
touch right-click), and a drag. A mouse click is the control. Run by the godot-probe workflow, script=probe_touch.py."""
import ctypes, json, os, sys, time
from ctypes import wintypes as wt
sys.argv = sys.argv[:2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))

class POINTER_INFO(ctypes.Structure):
    _fields_ = [("pointerType", wt.DWORD), ("pointerId", ctypes.c_uint32), ("frameId", ctypes.c_uint32),
                ("pointerFlags", ctypes.c_uint32), ("sourceDevice", wt.HANDLE), ("hwndTarget", wt.HWND),
                ("ptPixelLocation", wt.POINT), ("ptHimetricLocation", wt.POINT), ("ptPixelLocationRaw", wt.POINT),
                ("ptHimetricLocationRaw", wt.POINT), ("dwTime", wt.DWORD), ("historyCount", ctypes.c_uint32),
                ("InputData", ctypes.c_int32), ("dwKeyStates", wt.DWORD), ("PerformanceCount", ctypes.c_uint64),
                ("ButtonChangeType", ctypes.c_int)]

class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32), ("touchMask", ctypes.c_uint32),
                ("rcContact", wt.RECT), ("rcContactRaw", wt.RECT), ("orientation", ctypes.c_uint32), ("pressure", ctypes.c_uint32)]

DOWN = 0x00010000 | 0x2 | 0x4          # POINTER_FLAG_DOWN | INRANGE | INCONTACT
UPDATE = 0x00020000 | 0x2 | 0x4
UP = 0x00040000
inited = u.InitializeTouchInjection(1, 3)  # one contact, no visual feedback
print("touch injection ready:", bool(inited), "digitizer flags:", u.GetSystemMetrics(94), flush=True)

def touch(x, y, flags):
    t = POINTER_TOUCH_INFO()
    t.pointerInfo.pointerType = 2            # PT_TOUCH
    t.pointerInfo.pointerId = 0
    t.pointerInfo.pointerFlags = flags
    t.pointerInfo.ptPixelLocation = wt.POINT(int(x), int(y))
    t.touchMask = 7                          # contact area, orientation, pressure
    t.rcContact = wt.RECT(int(x) - 2, int(y) - 2, int(x) + 2, int(y) + 2)
    t.orientation = 90
    t.pressure = 32000
    ok = u.InjectTouchInput(1, ctypes.byref(t))
    if not ok:
        print("InjectTouchInput failed", ctypes.GetLastError(), flush=True)
    return ok

def tap(x, y, hold=0.08):
    touch(x, y, DOWN)
    t0 = time.time()
    while time.time() - t0 < hold:            # contacts must keep reporting while held
        time.sleep(0.03)
        touch(x, y, UPDATE)
    touch(x, y, UP)

held = {}
def touch_drag(x0, y0, x1, y1, steps=40):
    touch(x0, y0, DOWN)
    for i in range(1, steps + 1):
        time.sleep(0.025)
        touch(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps, UPDATE)
    for _ in range(12):                       # hold it up there a moment, then see where the pest is
        time.sleep(0.03)
        touch(x1, y1, UPDATE)
    p = (status(st).get("pests") or [{}])[0]
    held["y_while_held"] = round(p.get("y", 0)); held["state_while_held"] = p.get("state")
    touch(x1, y1, UP)

def pest(st):
    s = status(st)
    p = (s.get("pests") or [{}])[0]
    return s, p

def events_since(st, n0):
    return (status(st).get("events") or [])[n0:]

def away():
    move(SW - 20, 20)                         # the mouse pointer far away, like a hand on the screen instead
    time.sleep(0.4)

app, st, env, appdata = launch("touch", {"pests": ["jimothy"], "topmost": True, "weather": "off", "sfx": False, "music": True, "show_can": True}, user=list(sys.argv[2:]))
info = {"step": "touch", "alive": app.poll() is None, "digitizer": u.GetSystemMetrics(94), "injection": bool(inited),
        "overlays": status(st).get("overlays")}
print("overlays", json.dumps(info["overlays"]), flush=True)

def trial(name, fn):
    away()
    s, p = pest(st)
    n0 = len(s.get("events") or [])
    if not p:
        info[name] = "no pest"; return
    cx, cy = p["x"] + p["w"] / 2, p["y"] + p["h"] * 0.6
    fn(cx, cy)
    time.sleep(1.2)
    s2 = status(st)
    ev = (s2.get("events") or [])[n0:]
    p2 = (s2.get("pests") or [{}])[0]
    info[name] = {"at": [round(cx), round(cy)], "events": ev, "menu": s2.get("menu"), "moved_y": round(p2.get("y", 0) - p["y"])}
    print(name, json.dumps(info[name]), flush=True)
    if s2.get("menu"):
        key(0x1B); time.sleep(0.5)

trial("mouse_click", lambda x, y: click(x, y))
trial("tap_1", lambda x, y: tap(x, y))
trial("tap_2_right_after", lambda x, y: tap(x, y))
trial("tap_3", lambda x, y: tap(x, y))
trial("press_and_hold", lambda x, y: tap(x, y, hold=1.6))
trial("touch_drag_up", lambda x, y: touch_drag(x, y, x, y - 250))
info["touch_drag_up"]["held"] = dict(held); print("held", held, flush=True)
trial("touch_drag_up_2", lambda x, y: touch_drag(x, y, x + 150, y - 200))
info["touch_drag_up_2"]["held"] = dict(held); print("held", held, flush=True)
trial("mouse_click_after", lambda x, y: click(x, y))
trial("mouse_drag_after", lambda x, y: drag(x, y, x, y - 250))
# the mixer beside the can: mute, the vibe between < and > (the name opens a menu), the volume, a new piece
def mixer_geom(d):
    x, y, w, h = d; u = h / 48; pad = 4 * u; y1 = y + pad + 11 * u; y2 = y + h - pad - 8 * u
    tx0 = x + pad + 2 * u; tx1 = x + w - pad - 22 * u - 4 * u
    return {"mute": (x + pad + 11 * u, y1), "next": (x + w - pad - 7 * u, y1), "name": (x + w / 2, y1),
            "volume90": (tx0 + (tx1 - tx0) * 0.9, y2), "new": (x + w - pad - 11 * u, y2)}

def saved(key):
    try: return json.load(open(os.path.join(appdata, "DesktopPests", "settings.json"))).get(key)
    except Exception as e: return "error " + str(e)

def dock_trial(name, where, fn):
    away()
    s = status(st); d = s.get("dock")
    if not d:
        info[name] = {"dock": None}; print(name, "no dock", flush=True); return
    x, y = mixer_geom(d)[where]
    m0 = s.get("music") or {}
    fn(x, y); time.sleep(1.5)
    s1 = status(st); m1 = s1.get("music") or {}
    info[name] = {"at": [round(x), round(y)], "muted": [m0.get("muted"), m1.get("muted")], "style": [m0.get("style"), m1.get("style")],
                  "volume": saved("music_volume"), "menu": s1.get("menu")}
    print(name, json.dumps(info[name]), flush=True)
    if s1.get("menu"): key(0x1B); time.sleep(0.6)

dock_trial("mixer_click_mute", "mute", lambda x, y: click(x, y))
dock_trial("mixer_tap_next", "next", lambda x, y: tap(x, y))
dock_trial("mixer_touch_volume_90", "volume90", lambda x, y: tap(x, y))
dock_trial("mixer_click_name_menu", "name", lambda x, y: click(x, y))
shot("touch-end", ImageGrab.grab().convert("RGB"))
# the touch layer must leave everything else clickable: a tap and a click on the probe's own window
x, y, w, h = TW
for name, fn in (("tap_on_target_window", lambda: tap(x + w // 2, y + h // 2)), ("click_on_target_window", lambda: click(x + w // 2, y + h // 2))):
    if os.path.exists(clicks): os.remove(clicks)
    away(); fn(); time.sleep(0.8)
    info[name] = os.path.exists(clicks)
    print(name, info[name], flush=True)
info["log"] = tail("touch")[-600:]
report(info)
app.kill()
target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

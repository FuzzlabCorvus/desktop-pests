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
# the mixer beside the can: master buttons along the top, then a voice's level fader and tone knob
def mixer_geom(d):
    x, y, w, h = d; u = h / 96; pad = 5 * u; btn = (w - 2 * pad) / 4; col = (w - 2 * pad) / 3
    return {"btn": lambda i: (x + pad + btn * (i + 0.5), y + pad + 10 * u),
            "fader_top": (x + pad + col * 0.5, y + 54 * u), "knob": (x + pad + col * 2.5, y + 65 * u)}

def saved_voice():
    try: return (json.load(open(os.path.join(appdata, "DesktopPests", "settings.json"))).get("music_voice") or {}).get("pad") or {}
    except Exception as e: return {"error": str(e)}

def dock_trial(name, where, fn):
    away()
    s = status(st); d = s.get("dock")
    if not d:
        info[name] = {"dock": None}; print(name, "no dock", flush=True); return
    g = mixer_geom(d); x, y = g["btn"](where) if isinstance(where, int) else g[where]
    m0 = s.get("music") or {}
    fn(x, y); time.sleep(1.5)
    m1 = status(st).get("music") or {}
    info[name] = {"at": [round(x), round(y)], "muted": [m0.get("muted"), m1.get("muted")], "style": [m0.get("style"), m1.get("style")], "pad": saved_voice()}
    print(name, json.dumps(info[name]), flush=True)

dock_trial("mixer_click_mute", 0, lambda x, y: click(x, y))
dock_trial("mixer_tap_next_style", 2, lambda x, y: tap(x, y))
dock_trial("mixer_touch_fader_top", "fader_top", lambda x, y: tap(x, y))
dock_trial("mixer_drag_knob_up", "knob", lambda x, y: drag(x, y, x, y - 45))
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

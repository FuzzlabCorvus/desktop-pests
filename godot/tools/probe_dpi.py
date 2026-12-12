"""Windows check for a monitor scaled differently from the "system" scaling the app started with (what happens on a
second monitor with its own scaling). Run by the godot-probe workflow with script=probe_dpi.py, on GitHub's machine
only: it raises the runner's screen resolution and its display scaling (Windows' own Settings > Display > Scale,
set the way the Settings app does), then starts the app, whose idea of the "system" scaling stays at what it was at
sign-in. The pests are photographed with the overlays stretched by Windows (overlay_dpi=stretched, the old way) and
drawn at the monitor's own scaling (native). The scaling is put back at the end."""
import ctypes, ctypes.wintypes as wt, json, os, sys, time
sys.argv = sys.argv[:2]
u = ctypes.windll.user32
u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # this script measures in real pixels

# ---- a bigger screen (more scalings are allowed on it)
class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", wt.WCHAR * 32), ("dmSpecVersion", wt.WORD), ("dmDriverVersion", wt.WORD), ("dmSize", wt.WORD),
                ("dmDriverExtra", wt.WORD), ("dmFields", wt.DWORD), ("dmPosition", wt.POINT), ("dmDisplayOrientation", wt.DWORD),
                ("dmDisplayFixedOutput", wt.DWORD), ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short), ("dmFormName", wt.WCHAR * 32), ("dmLogPixels", wt.WORD),
                ("dmBitsPerPel", wt.DWORD), ("dmPelsWidth", wt.DWORD), ("dmPelsHeight", wt.DWORD), ("dmDisplayFlags", wt.DWORD),
                ("dmDisplayFrequency", wt.DWORD), ("dmICMMethod", wt.DWORD), ("dmICMIntent", wt.DWORD), ("dmMediaType", wt.DWORD),
                ("dmDitherType", wt.DWORD), ("dmReserved1", wt.DWORD), ("dmReserved2", wt.DWORD), ("dmPanningWidth", wt.DWORD),
                ("dmPanningHeight", wt.DWORD)]

def modes():
    out, i = set(), 0
    while True:
        dm = DEVMODEW(); dm.dmSize = ctypes.sizeof(DEVMODEW)
        if not u.EnumDisplaySettingsW(None, i, ctypes.byref(dm)): break
        out.add((dm.dmPelsWidth, dm.dmPelsHeight)); i += 1
    return sorted(out)

cur = DEVMODEW(); cur.dmSize = ctypes.sizeof(DEVMODEW)
u.EnumDisplaySettingsW(None, -1, ctypes.byref(cur))
before_res = (cur.dmPelsWidth, cur.dmPelsHeight)
avail = modes()
want = max([m for m in avail if m[0] <= 1920 and m[1] <= 1200] or [before_res], key=lambda m: m[0] * m[1])
res_result = None
if want != before_res:
    cur.dmPelsWidth, cur.dmPelsHeight = want
    cur.dmFields = 0x80000 | 0x100000
    res_result = u.ChangeDisplaySettingsW(ctypes.byref(cur), 0)
    time.sleep(3)

# ---- the display scaling, as Settings > Display > Scale sets it (DisplayConfig's DPI scale requests)
class LUID(ctypes.Structure): _fields_ = [("Low", wt.DWORD), ("High", ctypes.c_long)]
class SRC(ctypes.Structure): _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32), ("statusFlags", ctypes.c_uint32)]
class PATH(ctypes.Structure): _fields_ = [("src", SRC), ("target", ctypes.c_byte * 48), ("flags", ctypes.c_uint32)]
class MODE(ctypes.Structure): _fields_ = [("raw", ctypes.c_byte * 64)]
class HDR(ctypes.Structure): _fields_ = [("type", ctypes.c_int32), ("size", ctypes.c_uint32), ("adapterId", LUID), ("id", ctypes.c_uint32)]
class GETDPI(ctypes.Structure): _fields_ = [("h", HDR), ("minRel", ctypes.c_int32), ("curRel", ctypes.c_int32), ("maxRel", ctypes.c_int32)]
class SETDPI(ctypes.Structure): _fields_ = [("h", HDR), ("rel", ctypes.c_int32)]
STEPS = [100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500]

def source():
    np_, nm = ctypes.c_uint32(), ctypes.c_uint32()
    u.GetDisplayConfigBufferSizes(2, ctypes.byref(np_), ctypes.byref(nm))
    paths, ms = (PATH * np_.value)(), (MODE * nm.value)()
    u.QueryDisplayConfig(2, ctypes.byref(np_), paths, ctypes.byref(nm), ms, None)
    return paths[0].src

def get_scale():
    s = source(); g = GETDPI(); g.h.type = -3; g.h.size = ctypes.sizeof(GETDPI); g.h.adapterId = s.adapterId; g.h.id = s.id
    r = u.DisplayConfigGetDeviceInfo(ctypes.byref(g))
    return r, g.minRel, g.curRel, g.maxRel

def set_rel(rel):
    s = source(); st = SETDPI(); st.h.type = -4; st.h.size = ctypes.sizeof(SETDPI); st.h.adapterId = s.adapterId; st.h.id = s.id; st.rel = rel
    return u.DisplayConfigSetDeviceInfo(ctypes.byref(st))

def monitor_dpi():
    sh = ctypes.windll.shcore
    m = u.MonitorFromPoint(wt.POINT(10, 10), 1)
    x, y = ctypes.c_uint(), ctypes.c_uint()
    sh.GetDpiForMonitor(m, 0, ctypes.byref(x), ctypes.byref(y))
    return x.value

r0, mn, cur_rel, mx = get_scale()
orig_rel = cur_rel
print("DPI " + json.dumps({"res_before": before_res, "res_now": want, "res_result": res_result, "modes": avail[-6:], "get": r0,
                           "rel": [mn, cur_rel, mx], "monitor_dpi": monitor_dpi()}), flush=True)

# ---- the app, both ways
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))
from PIL import ImageGrab

def crisp(img):
    """Share of the picture in its 12 commonest colours: pixel art drawn 1:1 is nearly all a few flat colours;
    stretched by Windows it smears into many in-between shades."""
    cols = img.getcolors(1 << 20) or []
    cols.sort(reverse=True)
    total = sum(c for c, _ in cols) or 1
    return round(sum(c for c, _ in cols[:12]) / total, 3)

def changed(a, b):
    """How much of the screen differs between two grabs (the app's drawing over the desktop), and where."""
    from PIL import ImageChops
    d = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L").point(lambda v: 255 if v > 24 else 0)
    box = d.getbbox()
    n = sum(1 for v in d.getdata() if v)
    return {"pixels": n, "box": box}

set_result = None
try:
    for mode in ("native", "stretched"):
        set_rel(orig_rel); time.sleep(3)
        move(SW - 20, 20); time.sleep(0.4)
        desk = ImageGrab.grab(all_screens=True)
        # started at the normal scaling, which it keeps as its "system" scaling; then the monitor's scaling goes up,
        # as if it were a second monitor scaled differently
        app, st, env, appdata = launch("dpi-" + mode, {"pests": ["jimothy"], "weather": "off", "music": False, "overlay_dpi": mode,
                                                       "movement_enabled": False, "pomo_badge": False}, wait=9)
        early = changed(desk, ImageGrab.grab(all_screens=True))        # drawn at all, before the scaling changes?
        set_result = set_rel(mx) if mx > orig_rel else None
        time.sleep(7)
        move(SW - 20, 20); time.sleep(0.6)
        late_img = ImageGrab.grab(all_screens=True)
        s = status(st)
        p = (s.get("pests") or [{}])[0]
        info = {"step": mode, "drawn_before": early, "set": set_result, "monitor_dpi": monitor_dpi(), "alive": app.poll() is None, "dpi": s.get("dpi"), "overlays": s.get("overlays"), "pest": p}
        if "x" in p:
            img = ImageGrab.grab(all_screens=True)
            box = (int(p["x"]) - 10, int(p["y"]) - 10, int(p["x"] + p["w"]) + 10, int(p["y"] + p["h"]) + 10)
            crop = img.crop(box).convert("RGB")
            info["crisp"] = crisp(crop)
            shot("pest-" + mode, crop.resize((crop.width * 3, crop.height * 3)))
            shot("screen-" + mode, img.convert("RGB").resize((img.width // 2, img.height // 2)))
        info["log"] = tail("dpi-" + mode)[-700:]
        wins = []
        for o in s.get("overlays") or []:
            h = o.get("hwnd")
            if not h: continue
            rc, cr = wt.RECT(), wt.RECT()
            u.GetWindowRect(h, ctypes.byref(rc)); u.GetClientRect(h, ctypes.byref(cr))
            wins.append({"rect": [rc.left, rc.top, rc.right, rc.bottom], "client": [cr.right, cr.bottom], "visible": u.IsWindowVisible(h),
                         "dpi": u.GetDpiForWindow(h), "ex": hex(u.GetWindowLongPtrW(h, -20) & 0xFFFFFFFF)})
        info["win32"] = wins
        app.kill(); time.sleep(2.0)
        move(SW - 20, 20); time.sleep(0.4)
        info["drawn_after"] = changed(ImageGrab.grab(all_screens=True), late_img)     # against the desktop at the same scaling
        report(info)
finally:
    set_rel(orig_rel)
    target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

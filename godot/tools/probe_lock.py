"""Windows check that music and sounds go quiet while the computer is locked or asleep, and come back after.
Run by the godot-probe workflow with script=probe_lock.py, on GitHub's machine only. It doesn't lock the machine:
it sends the app's overlay the same messages Windows sends (session locked / unlocked, going to sleep / woke up)
and reads the music's level and the app's events from its status file."""
import ctypes, json, os, subprocess, sys, tempfile, time

GODOT = sys.argv[1]
PROJECT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
tmp = tempfile.mkdtemp()
u = ctypes.windll.user32
u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]


def launch(name, settings, wait=12.0):
    appdata = os.path.join(tmp, "appdata_" + name)
    os.makedirs(os.path.join(appdata, "DesktopPests"), exist_ok=True)
    s = {"splash": False, "setup_done": True, "hydration_enabled": False, "movement_enabled": False, "todo_enabled": False}
    s.update(settings)
    json.dump(s, open(os.path.join(appdata, "DesktopPests", "settings.json"), "w"))
    st = os.path.join(tmp, name + ".json")
    log = open(os.path.join(tmp, name + ".log"), "w")
    app = subprocess.Popen([GODOT, "--path", PROJECT, "--", "--status=" + st, "--no-intro"], stdout=log, stderr=subprocess.STDOUT,
                           env=dict(os.environ, APPDATA=appdata))
    time.sleep(wait)
    return app, st


def status(st):
    for _ in range(20):
        try:
            return json.load(open(st, encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.3)
    return {}


def music(st, secs=3.0):
    """The music's level, read through a few seconds (the status file is rewritten twice a second); the last few
    readings are what counts, once a fade has had time."""
    levels, end = [], time.time() + secs
    while time.time() < end:
        m = status(st).get("music") or {}
        levels.append(round(float(m.get("level") or 0), 4))
        time.sleep(0.25)
    s = status(st)
    return {"levels": levels, "end": max(levels[-3:]), "events": [e for e in s.get("events", []) if "lock" in e or "quiet" in e]}


results = {}
app, st = launch("lock", {"pests": ["jimothy"], "weather": "rain", "music": True, "music_volume": 0.6, "sfx": True})
try:
    s = status(st)
    hw = [o["hwnd"] for o in s.get("overlays") or [] if o.get("hwnd")]
    results["start"] = music(st)
    for name, msg, ev in (("locked", 0x02B1, 7), ("unlocked", 0x02B1, 8), ("asleep", 0x0218, 4), ("woke", 0x0218, 0x12)):
        for h in hw[:1]:
            u.PostMessageW(h, msg, ev, 0)
        time.sleep(0.6)
        results[name] = music(st, 3.5)
    results["alive"] = app.poll() is None
finally:
    app.kill()
ok = (results["start"]["end"] > 0.005 and results["locked"]["end"] < 0.002 and results["unlocked"]["end"] > 0.005
      and results["asleep"]["end"] < 0.002 and results["woke"]["end"] > 0.005)
results["ok"] = ok
print("GODOT " + json.dumps(results), flush=True)

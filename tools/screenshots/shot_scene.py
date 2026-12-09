"""Run the real app under Xvfb, set up a scene, and capture the screen (magenta = transparent).
usage: shot_scene.py <repo> <scene> <outdir>"""
import sys, os, json, time, random, subprocess
import tkinter as tk

repo, scene, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
cfg = os.path.expanduser("~/.config/DesktopPests")
os.makedirs(cfg, exist_ok=True)

SCENES = {
    "focus": {"pests": ["jimothy", "raccoon", "possum", "crow"], "style": "pixel", "container": "can", "can_x": 1240},
    "fire": {"pests": ["jimothy", "raccoon", "possum", "rat", "cat"], "style": "painted", "container": "dumpster",
             "can_x": 1560},
    "snow": {"pests": ["jimothy", "raccoon", "possum", "cat", "crow"], "style": "painted", "container": "can",
             "can_x": 1180, "ground": True, "weather": "snow"},
    "murder": {"pests": ["crow", "magpie", "seagull", "cat", "jimothy"], "style": "painted", "container": "bin",
               "can_x": 340, "ground": True},
}
st = dict(SCENES[scene], setup_done=True, pomo_quiet=False, hydration_enabled=False, movement_enabled=False,
          todo_nag_minutes=0, pomodoro_enabled=(scene == "focus"))
json.dump(st, open(os.path.join(cfg, "settings.json"), "w"))

from importlib.machinery import SourceFileLoader
dp = SourceFileLoader("dp", os.path.join(repo, "desktop_pests.pyw")).load_module()
random.seed({"focus": 3, "fire": 5, "murder": 8, "snow": 4}[scene])
app = dp.App()
C = app.critters
R = app.root
W, H = R.winfo_screenwidth(), R.winfo_screenheight()

back = tk.Toplevel(R, bg="#ff00ff")
back.overrideredirect(True)
back.geometry(f"{W}x{H}+0+0")
back.lower()

info = {"scene": scene, "scale": app.scale}


def at(t, fn):
    R.after(int(t * 1000), fn)


def put(k, x, state="idle", anim="idle", facing=None, secs=99):
    c = C[k]
    c.recall()
    c.x, c.y = x, c.ground_y()
    if facing:
        c.facing = facing
    c.anim.play(anim)
    c.go(state, secs)


def shoot():
    # 1) every sprite window's current image and position, back to front, exactly as the app shows it
    wins = [app.can.win] + [c.win for c in C.values()] + [c.win for c in app.flock]
    rows, saved = [], {}
    for i, st in enumerate(app.ground.strips):          # the mossy strip, beneath everything else
        path = os.path.join(out, f"{scene}_ground_{i}.png")
        st["img"].write(path, format="png")
        geo = st["win"].winfo_geometry()
        size, x, y = geo.split("+")
        rows.append([path, int(x), int(y)])
        st["win"].withdraw()
    for sw in wins:
        if not sw.visible or sw.img is None or not sw.geo:
            continue
        key = str(sw.img)
        if key not in saved:
            saved[key] = os.path.join(out, f"{scene}_spr_{len(saved)}.png")
            sw.img.write(saved[key], format="png")
        size, x, y = sw.geo.split("+")
        rows.append([saved[key], int(x), int(y)])
    info["sprites"] = rows
    # 2) then hide the sprites and grab what's left: speech bubbles, the timer badge, the to-do window
    for sw in wins:
        sw.win.withdraw()
    back.lower()
    app.last_lift = time.monotonic() + 999   # no re-stacking during the grab
    for st in app.sky.strips:              # weather band below the bubbles (X11 has no see-through windows)
        st["win"].lower()
    back.lower()
    R.update()
    time.sleep(0.3)
    R.update()
    subprocess.run(["import", "-window", "root", os.path.join(out, f"{scene}.png")])
    if scene == "focus":
        w = app.todo.win
        info["todo"] = [w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()]
    info["states"] = {k: c.state for k, c in C.items()}
    info["bubbles"] = {k: (c.bubble.shown, round(c.bubble.until - time.monotonic(), 1), c.bubble.win.winfo_ismapped(), c.bubble.win.winfo_geometry()) for k, c in C.items()}
    info["flock"] = len(app.flock)
    json.dump(info, open(os.path.join(out, f"{scene}.json"), "w"))
    print(info)
    R.after(200, R.destroy)


if scene == "focus":
    def setup():
        app.todo.items = [
            {"text": "Reply to Dana about the launch date", "done": False, "created": ""},
            {"text": "Finish the itch.io page copy", "done": False, "created": ""},
            {"text": "Record a real desktop GIF", "done": False, "created": ""},
            {"text": "Take out the actual trash", "done": True, "created": ""},
            {"text": "Water the monstera", "done": True, "created": ""},
        ]
        app.todo.open()
        app.todo.win.geometry(f"340x272+{W - 400}+{H - 470}")
        app.pomo.start("focus", announce=False)
        app.pomo.ends = time.time() + 17 * 60 + 46
        put("raccoon", 1000, facing="r")
        put("possum", 420, "sleep", "sleep", facing="l")
        put("crow", 1480, facing="l")
        C["jimothy"].recall()
        C["jimothy"].x = app.can.spot_for(C["jimothy"])
        C["jimothy"].enter_can("dig")
        C["jimothy"].dur = 99
    at(0.8, setup)
    at(1.6, lambda: C["crow"].announce("hydration check! drink some water", 60))
    at(3.0, lambda: C["raccoon"].say("*inspects your cursor*", 30, force=True))
    at(4.5, shoot)

elif scene == "fire":
    def setup():
        put("jimothy", 1090, facing="r")
        put("raccoon", 1360, facing="l")
        put("possum", 820, facing="r")
        put("rat", 1480, facing="r")
        put("cat", 330, facing="l")
    at(0.8, setup)
    at(1.6, lambda: app.can.start_fire(seconds=90))
    at(float(os.environ.get("FIRE_T", "3.0")), shoot)

elif scene == "snow":
    def setup():
        put("jimothy", 640, facing="r")
        put("possum", 900, "sleep", "sleep", facing="l")
        put("cat", 1480, facing="l")
        put("crow", 1620, facing="l")
        C["raccoon"].recall()
        C["raccoon"].x = app.can.spot_for(C["raccoon"])
        C["raccoon"].enter_can("hide")
        C["raccoon"].dur = 99
    at(0.8, setup)
    at(1.5, lambda: C["jimothy"].say("*makes a jimothy-shaped snow angel*", 30, force=True))
    at(2.2, lambda: C["cat"].say("cold floor. disgusting.", 30, force=True))
    at(4.0, shoot)

elif scene == "murder":
    def setup():
        put("cat", 1300, facing="l")
        put("jimothy", 1520, facing="l")
        put("magpie", 900, facing="r")
        put("seagull", 1100, facing="l")
        put("crow", 640, facing="r")
    at(0.8, setup)
    at(1.4, lambda: app.commit_murder(C["crow"]))
    at(float(os.environ.get("MURDER_T", "6.5")), shoot)

app.run()

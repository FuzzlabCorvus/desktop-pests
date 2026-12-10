import sys, os, json, time, subprocess
import tkinter as tk
os.makedirs(os.path.expanduser("~/.config/DesktopPests"), exist_ok=True)
json.dump({"pests": ["jimothy", "crow"], "setup_done": True, "pomodoro_enabled": False, "ground": True,
           "weather": "off", "topmost": True, "weather_front": True, "can_x": 1500, "chatty": False},
          open(os.path.expanduser("~/.config/DesktopPests/settings.json"), "w"))
from importlib.machinery import SourceFileLoader
dp = SourceFileLoader("dp", os.path.join(sys.argv[1], "desktop_pests.pyw")).load_module()
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
app = dp.App(); R = app.root; sky = app.sky
res = {}
wins = {"A": [260, 260, 900, 640], "B": [760, 470, 1380, 860]}     # B is above A
tops = {}
def mkwin(k, col):
    w = tk.Toplevel(R, bg=col); w.overrideredirect(True)
    l, t, r, b = wins[k]; w.geometry(f"{r-l}x{b-t}+{l}+{t}")
    tk.Label(w, text=f"window {k}", bg="#2f3646", fg="white", anchor="w", padx=10).pack(fill="x")
    tops[k] = w
mkwin("A", "#d9dee8"); mkwin("B", "#eef0f4"); tops["B"].lift()
sky.window_source = lambda: [(2, *wins["B"]), (1, *wins["A"])]
def at(t, fn): R.after(int(t * 1000), fn)
def shot(n): subprocess.run(["import", "-window", "root", f"{out}/{n}.png"])
def setw(m): app.vars["weather"].set(m); app.set_weather()
def movea(dx):
    wins["A"][0] += dx; wins["A"][2] += dx
    l, t, r, b = wins["A"]; tops["A"].geometry(f"{r-l}x{b-t}+{l}+{t}")
at(0.5, lambda: setw("blizzard"))
at(30, lambda: (res.update(pile_A=round(max(sky.piles.get(1, [0])), 1), pile_B=round(max(sky.piles.get(2, [0])), 1),
                           pile_ids=len(sky.strips[0]["pile_ids"]), exposedA=sky.exposed.get(1)), shot("snow")))
at(30.3, lambda: movea(40))
at(31.0, lambda: res.update(pile_after_small_move=round(max(sky.piles.get(1, [0])), 1)))
at(31.2, lambda: movea(-260))
at(31.6, lambda: res.update(pile_after_shove=round(max(sky.piles.get(1, [0])), 1), clumps=len(sky.strips[0]["extra"])))
at(32.0, lambda: shot("shake"))
at(33, lambda: setw("rain"))
at(46, lambda: (res.update(wet=sorted((k, round(v, 1)) for k, v in sky.wet.items()), beads=len(sky.strips[0]["bead_ids"]),
                           drips=sum(1 for i in sky.strips[0]["pools"].get("drip", []) if i["until"])), shot("rain")))
at(46.5, lambda: setw("petals"))
at(60, lambda: (res.update(settled_on_windows=sum(1 for i in sky.strips[0]["settled"] if i["hw"]),
                           settled_ground=sum(1 for i in sky.strips[0]["settled"] if not i["hw"])), shot("petals")))
at(60.5, lambda: (print(json.dumps(res)), R.destroy()))
app.run()

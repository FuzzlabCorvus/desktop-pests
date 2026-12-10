"""Windows check for the weather windows only (run by the godot-probe workflow with script=probe_sky.py)."""
import json, os, subprocess, sys, tempfile, time
sys.argv = sys.argv[:2]
import importlib.util
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("pg", os.path.join(here, "probe_godot.py"))
# reuse the helpers without running the main checks: read the file up to the first step
src = open(os.path.join(here, "probe_godot.py")).read()
head = src.split("# ---- 1.")[0]
exec(compile(head, "probe_godot_head", "exec"))

def sky_run(name, settings, user=()):
    shotp = os.path.join(tmp, name + "_win.png")
    app, st, env, appdata = launch(name, settings, user=list(user) + ["--shot=" + shotp, "--shot-at=6"], wait=9)
    s = status(st)
    move(SW - 20, 20)
    img = ImageGrab.grab().convert("RGB")
    shot(name, img)
    x, y, w, h = TW
    info = {"step": name, "alive": app.poll() is None, "fps": s.get("fps"), "sky": (s.get("sky") or {}).get("sky"),
            "overlays": s.get("overlays"), "windows": s.get("windows"),
            "diff_top_band": mean_diff(base, img, (x + w + 10, 0, SW - 10, 150)),
            "diff_inside_window": mean_diff(base, img, (x + 30, y + 60, x + w - 30, y + h - 30))}
    report(info)
    for f in sorted(os.listdir(tmp)):
        if f.startswith(name + "_win") and f.endswith(".png"):
            from PIL import Image
            im = Image.open(os.path.join(tmp, f)).convert("RGBA")
            bg = Image.new("RGBA", im.size, (90, 120, 160, 255))
            bg.alpha_composite(im)
            shot("viewport-" + f[:-4], bg.convert("RGB"))
    app.kill()
    time.sleep(1.5)

sky_run("own-front", {"pests": ["jimothy"], "topmost": True, "weather": "rain", "weather_front": True, "weather_amount": 2})
sky_run("own-behind", {"pests": ["jimothy"], "topmost": False, "weather": "snow", "weather_amount": 2})
sky_run("shared-front", {"pests": ["jimothy"], "topmost": True, "weather": "rain", "weather_front": True, "weather_amount": 2}, user=["--sky-in-overlay"])
target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

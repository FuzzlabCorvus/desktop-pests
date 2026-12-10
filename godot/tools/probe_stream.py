"""Windows check for streaming and screen sharing (run by the godot-probe workflow with script=probe_stream.py):
screen captures leave our windows out when asked (all of them, or just the Den), a call is noticed (a fake
"microphone in use" entry for a made-up Zoom, in the runner's own registry, removed afterwards), and Twitch chat
connects anonymously."""
import json, os, sys, time, winreg
sys.argv = sys.argv[:2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))

def pest_diff(s, img):
    p = (s.get("pests") or [{}])[0]
    if "x" not in p: return None
    return mean_diff(base, img, (int(p["x"]) + 10, int(p["y"]) + 10, int(p["x"] + p["w"]) - 10, int(p["y"] + p["h"]) - 10))

def capture_run(name, hide, extra_user=()):
    app, st, env, appdata = launch(name, {"pests": ["jimothy"], "topmost": True, "weather": "off", "sfx": False, "music": False,
                                          "capture_hide": hide, "movement_enabled": False}, user=list(extra_user), wait=10)
    move(SW - 20, 20); time.sleep(0.5)
    s = status(st)
    img = ImageGrab.grab().convert("RGB")
    shot(name, img)
    info = {"step": name, "alive": app.poll() is None, "capture": (s.get("streaming") or {}).get("capture"),
            "excluded": (s.get("streaming") or {}).get("excluded"), "den": s.get("den"),
            "diff_at_pest": pest_diff(s, img), "diff_middle": mean_diff(base, img, (300, 560, 700, 640))}
    report(info)
    app.kill(); time.sleep(1.5)

capture_run("capture-nothing", "none")
capture_run("capture-everything", "all")
capture_run("capture-private-den-open", "private", ["--open=den:music"])

# a call: a made-up app "using the microphone now" (start set, stop 0), in this runner's registry only
key_path = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged\C:#Probe#FakeZoom.exe"
def fake_call(on):
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
    winreg.SetValueEx(k, "LastUsedTimeStart", 0, winreg.REG_QWORD, 133700000000000000)
    winreg.SetValueEx(k, "LastUsedTimeStop", 0, winreg.REG_QWORD, 0 if on else 133700000100000000)
    winreg.CloseKey(k)
app, st, env, appdata = launch("call", {"pests": ["jimothy"], "weather": "off", "music": True, "calls_calm": "sound"}, wait=8)
s0 = status(st)
fake_call(True); time.sleep(6)
s1 = status(st)
fake_call(False); time.sleep(6)
s2 = status(st)
try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
except OSError: pass
report({"step": "call", "before": (s0.get("streaming") or {}).get("in_call"), "during": (s1.get("streaming") or {}).get("in_call"),
        "after": (s2.get("streaming") or {}).get("in_call"), "events": [e for e in (s2.get("events") or []) if "call" in e]})
app.kill(); time.sleep(1.5)

# Twitch chat, read anonymously
app, st, env, appdata = launch("twitch", {"pests": ["jimothy"], "weather": "off", "twitch_on": True, "twitch_channel": "twitch"}, wait=15)
s = status(st)
report({"step": "twitch", "chat": (s.get("streaming") or {}).get("chat"), "log": tail("twitch")[-300:]})
app.kill()
target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

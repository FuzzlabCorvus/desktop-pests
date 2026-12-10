"""Windows check, run by the desktop-probe workflow: starting Desktop Pests a second time must not start a second
copy -- the running one should open the Pest Den instead. Prints one line: INSTANCE {...}."""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
home = tempfile.mkdtemp()
cfg = os.path.join(home, "DesktopPests")
os.makedirs(cfg, exist_ok=True)
with open(os.path.join(cfg, "settings.json"), "w") as f:
    json.dump({"setup_done": True, "splash": False, "pests": ["crow"], "hydration_enabled": False,
               "movement_enabled": False}, f)
env = dict(os.environ, APPDATA=home)
cmd = [sys.executable, os.path.join(root, "desktop_pests.pyw")]
u = ctypes.windll.user32
log = open(os.path.join(home, "first.log"), "w")
first = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
time.sleep(8)
info = {"first_running": first.poll() is None, "den_before": bool(u.FindWindowW(None, "Pest Den"))}
t0 = time.time()
second = subprocess.Popen(cmd, env=env)
try:
    second.wait(timeout=20)
    info["second_exited_in_s"] = round(time.time() - t0, 1)
except subprocess.TimeoutExpired:
    info["second_exited_in_s"] = None
    second.kill()
time.sleep(2)
info["den_after"] = bool(u.FindWindowW(None, "Pest Den"))
info["first_still_running"] = first.poll() is None
# a right-click on the tray icon should open the menu (and not crash anything)
tray = u.FindWindowW("DesktopPestsTray", None)
info["tray_window"] = bool(tray)
if tray:
    u.PostMessageW(tray, 0x8000 + 1, 1, 0x0205)                 # WM_RBUTTONUP on our icon
    time.sleep(2)
    mw = u.FindWindowW(None, "Desktop Pests menu")
    info["menu_open"] = bool(mw) and bool(u.IsWindowVisible(mw))
    info["alive_after_tray_click"] = first.poll() is None
info["first_exit_code"] = first.poll()
first.kill()
log.close()
info["first_output"] = open(os.path.join(home, "first.log")).read()[-1500:]
errs = [os.path.join(dp, f) for dp, _, fs in os.walk(home) for f in fs if f.endswith(".log") and f != "first.log"]
info["error_logs"] = {os.path.basename(e): open(e, errors="replace").read()[-1500:] for e in errs}
print("INSTANCE " + json.dumps(info), flush=True)

"""Windows check for automatic updates (run by the godot-probe workflow with script=probe_update.py, on GitHub's
machines only). With a throwaway signing key and a local web server: the app finds a newer signed build,
downloads and checks it, and when it quits the install script copies the new files next to the program.
Then the same with a download that doesn't match the signed file: it must be thrown away and nothing copied."""
import base64, hashlib, http.server, json, os, subprocess, sys, threading, time, zipfile
sys.argv = sys.argv[:2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "cryptography"], check=True)
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

target.kill()                                   # not needed here
key = ec.generate_private_key(ec.SECP256R1())
pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
srv = os.path.join(tmp, "srv"); os.makedirs(srv)
app_dir = os.path.dirname(GODOT)                # what the app calls "the program's folder" when run like this
marker = os.path.join(app_dir, "update-marker.txt")

def publish(tag, tamper=False):
    z = os.path.join(srv, "build.zip")
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("DesktopPests.exe", "stand-in")                             # the updater insists on one; lands beside Godot
        f.writestr("update-marker.txt", tag)
    data = open(z, "rb").read()
    m = {"version": "9.9." + tag, "build": 6, "url": "http://127.0.0.1:8799/build.zip", "size": len(data),
         "sha256": hashlib.sha256(data).hexdigest(), "notes": "probe"}
    raw = json.dumps(m).encode()
    open(os.path.join(srv, "latest.json"), "wb").write(raw)
    open(os.path.join(srv, "latest.json.sig"), "w").write(base64.b64encode(key.sign(raw, ec.ECDSA(hashes.SHA256()))).decode())
    if tamper:                                  # swap the download after signing
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("DesktopPests.exe", b"EVIL")
            f.writestr("update-marker.txt", "tampered")

class Quiet(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=srv, **k)
    def log_message(self, *a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8799), Quiet).serve_forever, daemon=True).start()

for tag, tamper in (("good", False), ("bad", True)):
    if os.path.exists(marker): os.remove(marker)
    publish(tag, tamper)
    app, st, env, appdata = launch("update-" + tag, {"pests": ["jimothy"], "weather": "off", "music": False},
                                   user=["--update-url=http://127.0.0.1:8799/latest.json", "--update-key=" + pub, "--update-build=5", "--quit-after=14"], wait=1)
    app.wait(60)
    time.sleep(6)                               # the install script waits for the app to close, then copies
    s = status(st)
    got = open(marker).read() if os.path.exists(marker) else None
    report({"step": "update " + tag, "status": (s.get("update") or {}), "marker": got,
            "ok": (got == "good") if tag == "good" else (got is None)})
print("SUMMARY " + json.dumps(results), flush=True)

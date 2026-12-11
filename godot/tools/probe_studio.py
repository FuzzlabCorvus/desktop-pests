"""Windows check for the Sound studio (run by the godot-probe workflow with script=probe_studio.py): the app listens
on 127.0.0.1:47800 only while Sound studio is on, turns away a connection without its token, and with the token
plays AMELIA's console, saves a palette into the user's palettes.json, plays it, and hands the music back when the
panel goes. A tiny WebSocket client from the standard library stands in for the browser panel."""
import base64, json, os, socket, struct, sys, time
sys.argv = sys.argv[:2]
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "probe_godot.py")).read()
exec(compile(src.split("# ---- 1.")[0], "probe_godot_head", "exec"))


class Ws:
    def __init__(self, port=47800):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: null\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head: head += self.s.recv(1)
        self.ok = b" 101 " in head.split(b"\r\n")[0]
        self.closed = None

    def send(self, text):
        data, mask = text.encode(), os.urandom(4)
        n = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n))
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _exact(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c: raise ConnectionError("closed")
            b += c
        return b

    def lines(self, secs):
        out, end = [], time.time() + secs
        while time.time() < end and self.closed is None:
            self.s.settimeout(max(0.05, end - time.time()))
            try:
                b0, b1 = self._exact(2)
                n = b1 & 0x7F
                if n == 126: n = struct.unpack(">H", self._exact(2))[0]
                elif n == 127: n = struct.unpack(">Q", self._exact(8))[0]
                payload = self._exact(n)
                op = b0 & 0x0F
                if op == 8: self.closed = struct.unpack(">H", payload[:2])[0] if len(payload) >= 2 else 0
                elif op == 1: out += [l for l in payload.decode("utf-8", "replace").split("\n") if l]
            except socket.timeout:
                break
            except (ConnectionError, OSError):
                self.closed = self.closed or -1
        return out

    def close(self):
        try: self.s.sendall(bytes([0x88, 0x80]) + os.urandom(4))
        except OSError: pass
        self.s.close()


def port_open():
    try: socket.create_connection(("127.0.0.1", 47800), timeout=1).close(); return True
    except OSError: return False


# off: nothing listens
app, st, env, appdata = launch("studio-off", {"pests": ["jimothy"], "weather": "off", "music": True}, wait=9)
report({"step": "studio off", "listening": port_open(), "engine": (status(st).get("music") or {}).get("engine")})
app.kill(); time.sleep(1.5)

app, st, env, appdata = launch("studio", {"pests": ["jimothy"], "weather": "off", "music": True, "music_style": "2"},
                               user=["--studio", "--studio-write"], wait=10)
settings = json.load(open(os.path.join(appdata, "DesktopPests", "settings.json")))
token = settings.get("studio_token", "")
page = os.path.join(appdata, "DesktopPests", "AMELIA_Studio.html")
page_ok = os.path.exists(page) and token and token in open(page, encoding="utf-8").read() and "__DESK_TOKEN__" not in open(page, encoding="utf-8").read()

stranger = Ws()
stranger.send("get pad.atk")
got = stranger.lines(3)
report({"step": "stranger", "upgraded": stranger.ok, "got": got[:3], "closed_with": stranger.closed})
stranger.close()

before = (status(st).get("music") or {}).get("piece")
ws = Ws()
ws.send("desk hello " + token)
for l in ["", "stream on", "info", "params", "palettes", "routes", "values"]: ws.send(l)
hand = ws.lines(3)
kinds = {}
for l in hand: kinds[l[:2] if l.startswith("@") else "text"] = kinds.get(l[:2] if l.startswith("@") else "text", 0) + 1
for l in ["set pad.atk 3.5", "set bell.decay 6.5", "set drone.lvl 0.45", "desk save Probe hush"]: ws.send(l)
saved = [l for l in ws.lines(3) if l.startswith("ok saved") or l.startswith("@D {") and "Probe" in l or l.startswith("?")]
pal_path = os.path.join(appdata, "DesktopPests", "palettes.json")
entry = None
if os.path.exists(pal_path):
    entry = next((p for p in json.load(open(pal_path))["palettes"] if p["name"] == "Probe hush"), None)
s_conn = status(st)
ws.send("palette 0"); ws.lines(1)
ws.send("desk use Probe hush"); ws.send("get pad.atk")
used = [l for l in ws.lines(2) if l.startswith("ok playing") or l.startswith("pad.atk")]
ws.close()
time.sleep(3)
s_after = status(st)
report({"step": "studio", "page_written": bool(page_ok), "handshake": kinds, "saved": saved[:3], "entry": entry, "used": used,
        "while_connected": s_conn.get("studio"), "piece_before": before,
        "after": s_after.get("studio"), "piece_after": (s_after.get("music") or {}).get("piece"),
        "events": [e for e in (s_after.get("events") or []) if "studio" in e], "alive": app.poll() is None})
app.kill(); time.sleep(1.5)

target.kill()
print("SUMMARY " + json.dumps(results), flush=True)

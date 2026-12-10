"""Live and fixed weather: the forecast, the sky overlay, and the mossy taskbar."""

import json
import math
import os
import queue
import random
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request

from .core import (app_window_rects, click_through, foreground_covers, HWND_BOTTOM, HWND_TOPMOST, IS_WIN,
    KEY, log_error, make_overlay, on_battery, overlay_hide, overlay_hwnd, overlay_show, pets_dir, PREFS,
    save_settings, SWP_QUIET, TICK_MS, VERSION, window_frame)
from .theme import (Pill, center, dialog, entry, font, label)
from .sprites import (Sprites)
if IS_WIN:
    from .core import (_user32)


# settings that change how the weather looks (a change rebuilds the effects)
LOOK_KEYS = ("weather_frost", "weather_rain_look", "weather_amount", "weather_speed", "weather_wind_mode", "weather_wind", "weather_depth", "weather_clouds",
             "weather_splashes", "weather_glass", "weather_pile", "weather_rays", "weather_rainbow", "weather_night",
             "mix_fog", "mix_wind", "mix_leaves", "mix_petals", "style")

WEATHER_MODES = [("clear", "Always sunny"), ("cloudy", "Always cloudy"), ("drizzle", "Always drizzly"),
                 ("rain", "Always rainy"), ("storm", "Always stormy (no flashes)"), ("hail", "Always hailing"),
                 ("snow", "Always snowy"), ("blizzard", "Always a blizzard"), ("fog", "Always foggy"),
                 ("windy", "Always windy"), ("hot", "Always a heatwave"), ("petals", "Always cherry blossom season"),
                 ("starry", "Always a starry night")]
# WMO weather interpretation codes -> (kind, intensity 0..1, short description)
WMO = {0: ("clear", 0, "Clear"), 1: ("clear", 0, "Mainly clear"), 2: ("cloudy", 0, "Partly cloudy"),
       3: ("cloudy", 0, "Overcast"), 45: ("fog", 0.8, "Fog"), 48: ("fog", 0.9, "Freezing fog"),
       51: ("rain", 0.3, "Light drizzle"), 53: ("rain", 0.4, "Drizzle"), 55: ("rain", 0.5, "Heavy drizzle"),
       56: ("rain", 0.4, "Freezing drizzle"), 57: ("rain", 0.5, "Freezing drizzle"),
       61: ("rain", 0.45, "Light rain"), 63: ("rain", 0.7, "Rain"), 65: ("rain", 1.0, "Heavy rain"),
       66: ("rain", 0.5, "Freezing rain"), 67: ("rain", 0.9, "Freezing rain"),
       71: ("snow", 0.35, "Light snow"), 73: ("snow", 0.6, "Snow"), 75: ("snow", 1.0, "Heavy snow"),
       77: ("snow", 0.3, "Snow grains"), 80: ("rain", 0.5, "Rain showers"), 81: ("rain", 0.75, "Rain showers"),
       82: ("rain", 1.0, "Violent rain showers"), 85: ("snow", 0.5, "Snow showers"), 86: ("snow", 0.9, "Snow showers"),
       95: ("storm", 0.9, "Thunderstorm"), 96: ("storm", 1.0, "Thunderstorm with hail"),
       97: ("storm", 1.0, "Heavy thunderstorm"), 99: ("storm", 1.0, "Thunderstorm with hail")}
WEATHER_LINES = {
    "rain": ["ugh. wet.", "*shakes off*", "the trash is getting soggy", "rain! hide the snacks", "drip. drip. drip."],
    "storm": ["*rumble* nope. nope.", "big storm. staying in the bin.", "the sky is yelling again",
              "this is a lid-down kind of day"],
    "snow": ["snow!! *pounces on a flake*", "cold paws. cold paws.", "winter trash wonderland",
             "*catches a snowflake*"],
    "fog": ["who's there? ...oh. me.", "can't see the trash. can smell it though", "spooky out", "*squints*"],
    "windy": ["*fur goes sideways*", "hold onto your snacks!", "the wind took my napkin", "WHOOSH"],
    "hot": ["too hot. melting.", "*sprawls flat*", "is the trash can shady? asking for me", "need a cold puddle"],
    "cold": ["brr.", "*fluffs up*", "cold. need a warm bin.", "my nose is an ice cube"],
    "night": ["night shift begins", "*yawns*", "the mushrooms are glowing", "dark out. good trash weather."],
    "clear": ["nice day for trash.", "sunshine on my rump", "*basks*", "good day to be a pest"],
    "cloudy": ["grey day. cosy day.", "clouds are just sky trash", "*looks up* hm."],
    "hail": ["OW. ow. sky rocks!", "*hides under the lid*", "ice pebbles?! from the SKY?", "hail no."],
    "petals": ["*achoo*", "pretty sky confetti", "*wears a petal hat*", "spring trash is the best trash"],
    "rainbow": ["ooh. a rainbow.", "is there trash at the end of it?", "*stares at the rainbow*"],
}
SPECIES_WEATHER = {
    "cat": {"rain": ["absolutely not going out in that.", "*glares at the rain*"],
            "snow": ["cold floor. disgusting.", "*shakes each paw*"]},
    "crow": {"rain": ["wet feathers. rude.", "caw. (soggy)"], "windy": ["wheee- *tumbles*"]},
    "magpie": {"rain": ["my shiny things will rust!"]},
    "seagull": {"windy": ["MINE! (the wind)", "*hovers in place, smug*"], "rain": ["just like home"]},
    "possum": {"cold": ["*plays dead to save energy*"], "storm": ["*faints dramatically*"]},
    "jimothy": {"rain": ["Jimothy does not do wet.", "*round and damp*"], "snow": ["*makes a jimothy-shaped snow angel*"]},
    "rat": {"rain": ["*squeak* soggy whiskers"], "cold": ["*squeak* brrr"]},
}


class WeatherNow:
    def __init__(self, kind="clear", intensity=0.0, windy=False, hot=False, cold=False, night=False,
                 temp=None, text="", hail=False, petals=False, wind_x=None):
        self.kind, self.intensity = kind, intensity
        self.wind_x = wind_x            # from the forecast: -1 (blowing west, hard) .. 1 (blowing east, hard)
        self.windy, self.hot, self.cold, self.night = windy, hot, cold, night
        self.temp, self.text = temp, text
        self.hail, self.petals = hail, petals

    def wet(self):
        return self.kind in ("rain", "storm")

    def key(self):
        """The one thing worth remarking on, most dramatic first."""
        for k, on in (("hail", self.hail), ("storm", self.kind == "storm"), ("snow", self.kind == "snow"),
                      ("rain", self.kind == "rain"), ("fog", self.kind == "fog"), ("petals", self.petals),
                      ("windy", self.windy), ("hot", self.hot), ("cold", self.cold), ("night", self.night)):
            if on:
                return k
        return self.kind

    def speed(self):
        return 0.75 if self.kind == "snow" else 0.8 if self.hot else 1.0

    def effects(self):
        return True                         # every kind of weather has something to show now


class Weather:
    """Where the weather comes from: off, the user's town (Open-Meteo, fetched in the background about every
    30 minutes), or a fixed mood picked from the menu."""
    API = "https://api.open-meteo.com/v1/forecast"
    GEO = "https://geocoding-api.open-meteo.com/v1/search"
    EVERY = 30 * 60

    def __init__(self, app):
        self.app = app
        self.q = queue.Queue()
        self.data = None
        self.fetched_at = 0.0
        self.next_fetch = 0.0
        self.busy = False
        self.error = None
        self.last_key = None

    @staticmethod
    def get_json(url, timeout=10):
        req = urllib.request.Request(url, headers={"User-Agent": f"DesktopPests/{VERSION}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    @classmethod
    def search_url(cls, name):
        return cls.GEO + "?" + urllib.parse.urlencode({"name": name, "count": 8, "language": "en", "format": "json"})

    def mode(self):
        return self.app.settings["weather"]

    def now(self):
        """The weather the pests should react to right now, or None (weather off / not known yet)."""
        m = self.mode()
        if m == "off":
            return None
        if m == "local":
            if self.data is not None and time.time() - self.fetched_at < 3 * 3600:
                return self.data
            return None
        hour = time.localtime().tm_hour
        night = hour >= 20 or hour < 6
        return {"clear": WeatherNow("clear", night=night), "cloudy": WeatherNow("cloudy", 0.7, night=night),
                "drizzle": WeatherNow("rain", 0.3, night=night), "rain": WeatherNow("rain", 0.7, night=night),
                "storm": WeatherNow("storm", 1.0, windy=True, night=night),
                "hail": WeatherNow("storm", 0.9, night=night, hail=True),
                "snow": WeatherNow("snow", 0.7, cold=True, night=night),
                "blizzard": WeatherNow("snow", 1.0, windy=True, cold=True, night=night),
                "fog": WeatherNow("fog", 0.85, night=night), "windy": WeatherNow("clear", windy=True, night=night),
                "hot": WeatherNow("clear", hot=True, night=night),
                "petals": WeatherNow("clear", night=night, petals=True),
                "starry": WeatherNow("clear", night=True)}.get(m)

    def parse(self, j):
        c = j["current"]
        code = int(c.get("weather_code") or 0)
        kind, inten, text = WMO.get(code, ("cloudy", 0, "Cloudy"))
        temp = c.get("temperature_2m")
        wind = c.get("wind_speed_10m") or 0
        heading = c.get("wind_direction_10m")       # where the wind comes FROM, in degrees
        wind_x = None
        if heading is not None:
            east = -math.sin(math.radians(float(heading))) * float(wind)   # km/h towards the east
            wind_x = max(-1.0, min(1.0, east / 45.0))
        if kind == "cloudy":
            inten = max(0.3, min(1.0, (c.get("cloud_cover") or 60) / 100))
        return WeatherNow(kind, inten, windy=wind >= 30 or (kind == "storm" and code != 96 and code != 99),
                          hot=temp is not None and temp >= 30, cold=temp is not None and temp <= -2,
                          night=not c.get("is_day", 1), temp=temp, text=text, hail=code in (96, 99),
                          wind_x=wind_x)

    def refresh_now(self):
        self.next_fetch = 0.0
        self.data = None
        self.error = None

    def fetch(self):
        s = self.app.settings
        self.busy = True
        url = self.API + "?" + urllib.parse.urlencode({
            "latitude": f"{float(s['weather_lat']):.2f}", "longitude": f"{float(s['weather_lon']):.2f}",
            "current": "temperature_2m,is_day,precipitation,weather_code,cloud_cover,wind_speed_10m,"
                       "wind_direction_10m",
            "timezone": "auto"})

        def work():
            try:
                self.q.put(("ok", Weather.get_json(url)))
            except Exception as e:                 # offline, timeout, bad reply: try again later
                self.q.put(("err", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def tick(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.busy = False
                if kind == "ok":
                    try:
                        self.data = self.parse(payload)
                        self.fetched_at = time.time()
                        self.error = None
                        self.next_fetch = time.time() + self.EVERY
                    except (KeyError, TypeError, ValueError) as e:
                        self.error = f"unexpected reply ({e})"
                        self.next_fetch = time.time() + 10 * 60
                else:
                    self.error = payload
                    self.next_fetch = time.time() + 10 * 60
                    log_error(f"weather: {payload}")
        except queue.Empty:
            pass
        s = self.app.settings
        if self.mode() == "local" and s["weather_lat"] is not None and not self.busy and time.time() >= self.next_fetch:
            self.fetch()
        wx = self.now()
        key = wx.key() if wx else None
        if key != self.last_key:
            if key and self.last_key is not None:
                self.app.weather_changed(wx)
                # the rain has stopped and it's daytime: rainbow!
                if self.last_key in ("rain", "storm", "hail") and not wx.wet() and not wx.night \
                        and wx.kind in ("clear", "cloudy"):
                    if self.app.settings["weather_rainbow"]:
                        self.app.sky.rainbow()
            self.last_key = key

    def status(self):
        """One line for the menu."""
        m = self.mode()
        if m != "local":
            return None
        if self.data is not None:
            t = self.data.temp
            temp = f", {t:.0f}°C / {t * 9 / 5 + 32:.0f}°F" if t is not None else ""
            return f"Now: {self.data.text}{temp}"
        if self.error:
            return "Couldn't reach the weather service (will retry)"
        return "Looking up the weather..."


class WeatherPlaceWindow:
    """Type a town, pick it from the matches. Only its rough coordinates are kept."""

    def __init__(self, app):
        self.app = app
        self.win = None
        self.q = queue.Queue()
        self.results = []

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        w = self.win = dialog(self.app, "Weather location")
        T = w.T
        label(w, T, "Where are you?", 14, "bold").pack(anchor="w")
        label(w, T, "Your town or city. Add a country or state if there are several, e.g. \"Portland, Oregon\".",
              9, muted=True, wraplength=380, justify="left").pack(anchor="w", pady=(0, 8))
        row = tk.Frame(w, bg=T["bg"])
        row.pack(fill="x", pady=(0, 8))
        box, self.entry = entry(row, T, 32)
        box.pack(side="left", fill="x", expand=True)
        self.entry.insert(0, self.app.settings["weather_place"].split(",")[0])
        self.entry.bind("<Return>", lambda e: self.search())
        Pill(row, T, "Search", command=self.search, kind="primary", bg=T["bg"]).pack(side="left", padx=(8, 0))
        self.lst = tk.Listbox(w, height=6, width=50, activestyle="none", relief="flat", bg=T["card"], fg=T["ink"],
                              selectbackground=T["accent"], selectforeground=T["accent_ink"], font=font(10),
                              highlightthickness=1, highlightbackground=T["line"], bd=0)
        self.lst.pack(fill="x")
        self.lst.bind("<<ListboxSelect>>", lambda e: self.use_btn.set_enabled(True))
        self.lst.bind("<Double-Button-1>", lambda e: self.use())
        self.status = label(w, T, "", 9)
        self.status.configure(fg=T["accent"])
        self.status.pack(anchor="w", pady=(4, 0))
        label(w, T, "Desktop Pests checks the weather for this place at open-meteo.com about every 30 minutes. "
                    "Only the town's rough coordinates are sent. Weather data by Open-Meteo.com (CC BY 4.0).",
              8, muted=True, wraplength=380, justify="left").pack(anchor="w", pady=(6, 10))
        btns = tk.Frame(w, bg=T["bg"])
        btns.pack(fill="x")
        self.use_btn = Pill(btns, T, "Use this place", command=self.use, kind="primary", bg=T["bg"])
        self.use_btn.set_enabled(False)
        self.use_btn.pack(side="right")
        Pill(btns, T, "Cancel", command=w.destroy, kind="ghost", bg=T["bg"]).pack(side="right", padx=8)
        center(w)
        self.entry.focus_set()

    def search(self):
        name = self.entry.get().strip()
        if not name:
            return
        self.status.configure(text="Searching...")
        url = Weather.search_url(name)

        def work():
            try:
                self.q.put(("ok", Weather.get_json(url).get("results") or []))
            except Exception as e:
                self.q.put(("err", str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.win.after(100, self.poll)

    def poll(self):
        try:
            kind, payload = self.q.get_nowait()
        except queue.Empty:
            if self.win is not None and self.win.winfo_exists():
                self.win.after(100, self.poll)
            return
        if self.win is None or not self.win.winfo_exists():
            return
        self.lst.delete(0, "end")
        if kind != "ok":
            self.status.configure(text="Couldn't reach the weather service. Check your connection and try again.")
            return
        self.results = payload
        for r in payload:
            self.lst.insert("end", self.label(r))
        self.status.configure(text="" if payload else "No matches -- try adding the country.")
        self.use_btn.set_enabled(False)

    @staticmethod
    def label(r):
        return ", ".join(x for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)

    def use(self):
        sel = self.lst.curselection()
        if not sel:
            return
        r = self.results[sel[0]]
        s = self.app.settings
        s["weather_lat"], s["weather_lon"] = round(float(r["latitude"]), 2), round(float(r["longitude"]), 2)
        s["weather_place"] = self.label(r)
        s["weather"] = "local"
        save_settings(s)
        self.app.weather.refresh_now()
        self.win.destroy()


# ---------------------------------------------------------------- taskbar bands: mossy ground, weather effects

class Band:
    """Click-through overlay windows along the bottom of each monitor the pests use, kept beneath the pests.
    Subclasses say when they're wanted and build one window per monitor."""

    def __init__(self, app):
        self.app = app
        self.strips = []           # {"area", "win", "shown", ...}
        self.sig = None

    def areas(self):
        a = self.app
        return list(a.monitors) if a.multi_monitor() else [a.primary]

    def wanted(self):
        return not self.app.snoozed() and not self.app.quitting

    def signature(self):
        return (tuple(map(tuple, self.areas())), self.app.scale, self.app.settings["style"])

    def sync(self):
        """Build, rebuild or remove the windows to match the settings, monitors, size and art style."""
        if not self.wanted():
            self.clear()
            return
        sig = self.signature()
        if sig == self.sig:
            return
        self.clear()
        self.sig = sig
        for area in self.areas():
            st = self.build(area)
            st["win"].update_idletasks()
            click_through(st["win"])
            st.update(area=area, shown=True)
            self.strips.append(st)
        self.restack()

    def build(self, area):
        raise NotImplementedError

    def restack(self):
        """Always-on-top: the top band, with the app re-lifting the pests over them.
        Otherwise: the very bottom, so they sit on the desktop like part of the wallpaper."""
        top = self.on_top()
        for st in self.strips:
            win = st["win"]
            try:
                win.attributes("-topmost", top)
            except tk.TclError:
                pass
            h = overlay_hwnd(win) if IS_WIN else None
            if h:
                try:
                    _user32.SetWindowPos(h, HWND_TOPMOST if top else HWND_BOTTOM, 0, 0, 0, 0, SWP_QUIET)
                except OSError:
                    pass
                click_through(win)
            elif not top:
                win.lower()
        self.app.last_lift = 0.0            # pests and the can go back on top right away

    def update(self):
        """Duck out on a monitor showing a fullscreen app, like the pests do."""
        for st in self.strips:
            a = st["area"]
            show = not self.app.covered((a[0] + a[2]) / 2, a[3] - 2)
            if show != st["shown"]:
                st["shown"] = show
                if show:
                    overlay_show(st["win"])
                    self.restack()
                else:
                    overlay_hide(st["win"])

    def on_top(self):
        return PREFS["topmost"]

    def lift(self):
        if not self.on_top():
            return
        for st in self.strips:
            if st["shown"]:
                st["win"].lift()

    def clear(self):
        for st in self.strips:
            try:
                st["win"].destroy()
            except tk.TclError:
                pass
        self.strips = []
        self.sig = None


class Ground(Band):
    """Optional mossy strip (moss, grass, toadstools, glowing mushrooms) along the top edge of the taskbar.
    With weather on it turns wet, snowy, leafy or night-glowy to match."""

    def wanted(self):
        return self.app.settings["ground"] and super().wanted()

    def variant(self):
        wx = self.app.weather.now()
        if not wx:
            return "moss"
        if wx.kind == "snow":
            return "snow"
        if wx.wet():
            return "wet"
        if wx.windy:
            return "leaves"
        return "night" if wx.night else "moss"

    def signature(self):
        return super().signature() + (self.variant(),)

    def build(self, area):
        sp = Sprites("_ground", self.app.scale, self.app.settings["style"])
        v = self.variant()
        name = "moss" if v == "moss" else f"moss_{v}"
        tile = sp.get(name, "r") if (name, "r") in sp.images else sp.get("moss", "r")
        w, h = int(area[2] - area[0]), sp.h
        img = tk.PhotoImage(width=w, height=h)
        img.tk.call(img, "copy", tile, "-to", 0, 0, w, h)          # tiles the 128-px design across
        win = make_overlay(self.app.root)
        tk.Label(win, image=img, bg=KEY, bd=0, padx=0, pady=0, highlightthickness=0).pack()
        # bottom row sits on the taskbar's top edge, exactly like the pests' and the can's
        gx, gy = int(area[0]), int(area[3] - h + sp.scale)
        win.geometry(f"{w}x{h}+{gx}+{gy}")
        return {"win": win, "img": img, "gx": gx, "gy": gy}


class WeatherArt:
    """The weather's sprites (pets/_weather) in the current art style: crisp pixel art zoomed up like the pests,
    or painted sprites at the nearest painted scale. Big see-through ones (clouds, fog, sun shafts, rainbow) only
    come at painted scales 2 and 3 and are zoomed for larger sizes."""

    def __init__(self):
        self.key = None
        self.cache = {}
        self.style = "pixel"
        self.slants = [0.0, 0.15, 0.3, 0.45, 0.6]

    def load(self, style, scale):
        if (style, scale) == self.key:
            return
        self.key, self.cache = (style, scale), {}
        base = os.path.join(pets_dir(), "_weather")
        try:
            with open(os.path.join(base, "pet.json"), encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            meta = {}
        self.slants = meta.get("slants", self.slants)
        self.big = set(meta.get("big", []))
        self.scale = scale
        # the chosen style's weather if there is one, else the painted weather for any non-pixel style
        self.style = "pixel"
        if style != "pixel":
            for cand in (style, "painted"):
                if os.path.isdir(os.path.join(base, "styles", cand)):
                    self.style = cand
                    break
        pdir = os.path.join(base, "styles", self.style)
        self.base = base
        if self.style != "pixel":
            try:
                with open(os.path.join(pdir, "style.json"), encoding="utf-8") as f:
                    sj = json.load(f)
            except (OSError, ValueError):
                sj = {}
            self.small_scales = sj.get("scales", [2, 3, 4, 6])
            self.big_scales = sj.get("big_scales", [2, 3])

    def pick(self, scales):
        """(painted scale, zoom) closest to the wanted size, preferring no zoom."""
        best = min(((ps, z) for ps in scales for z in (1, 2, 3)),
                   key=lambda pz: (abs(pz[0] * pz[1] - self.scale), pz[1]))
        return best

    def get(self, name):
        if name in self.cache:
            return self.cache[name]
        img = None
        try:
            if self.style == "pixel":
                path, zoom = os.path.join(self.base, "frames", f"{name}.png"), self.scale
            else:
                ps, zoom = self.pick(self.big_scales if name in self.big else self.small_scales)
                path = os.path.join(self.base, "styles", self.style, "frames", str(ps), f"{name}.png")
            if os.path.exists(path):
                img = tk.PhotoImage(file=path)
                if zoom > 1:
                    img = img.zoom(zoom)
        except tk.TclError as e:
            log_error(f"weather sprite {name}: {e}")
        self.cache[name] = img
        return img


class Sky(Band):
    """Weather effects over the whole screen (each monitor's work area), behind the pests and click-through.

    Rain falls in up to four depths (far drops short, dim and slow; near ones long and bright), in curtains that
    drift across the screen, slanted by the real wind (or yours), with crown splashes and spray where it lands
    and drops running down the glass, leaving trails. Snow falls in four depths too, carried by gusts with a bit
    of inertia, big flakes tumbling, and piles up on the taskbar and window tops. Hail bounces and shatters.
    Extras -- clouds, fog, sun shafts, a rainbow, fireflies -- are optional (Pest Den > Weather) and the noisy
    ones are off by default. Never any lightning flashes. Calm mode halves everything."""
    FPS = 25
    RAINBOW_SECS = 90
    near = False               # the near-camera layer (NearSky) is a Sky that only draws a few big particles

    def __init__(self, app):
        super().__init__(app)
        self.acc = 0.0
        self.rainbow_until = 0.0
        self.lite = False          # set automatically if the PC can't keep up: half the particles, fewer frames
        self.lag = 0.0
        self.battery = False       # on battery / Energy Saver: lighter too
        self.next_power = 0.0
        # window-aware weather (reads window positions only)
        self.window_source = app_window_rects
        self.frame_source = window_frame if IS_WIN else None     # one window's frame, for tracking (tests swap)
        self.art = WeatherArt()
        self.wins = []             # [(hwnd, l, t, r, b)], top of the stack first
        self.rects = {}            # hwnd -> (l, t, r, b)
        self.exposed = {}          # hwnd -> [(x0, x1)]: stretches of its top edge no other window covers
        self.piles = {}            # hwnd -> snow depth per 8 px along its top edge
        self.wet = {}              # hwnd -> how wet its top edge is (beads and drips)
        self.next_poll = 0.0
        self.next_draw = 0.0
        self.next_decay = 0.0

    def rainbow(self):
        self.rainbow_until = time.monotonic() + self.RAINBOW_SECS
        c = random.choice(self.app.available_critters() or [None])
        if c is not None and not c.hidden:
            c.say(random.choice(WEATHER_LINES["rainbow"]), 3.0)

    def rainbow_on(self):
        return time.monotonic() < self.rainbow_until

    def wanted(self):
        wx = self.app.weather.now()
        return bool(wx and self.app.settings["weather_sky"]) and super().wanted()

    def on_top(self):
        return PREFS["topmost"] and self.app.settings["weather_front"]

    def signature(self):
        wx = self.app.weather.now()
        w = (wx.kind, wx.windy, round(wx.intensity, 1), wx.night, wx.hot, wx.hail, wx.petals) if wx else None
        s = self.app.settings
        look = tuple(s[k] for k in LOOK_KEYS)
        return super().signature() + (w, s["calm"], self.rainbow_on(), self.lite or self.battery, look)

    # ------------------------------------------------------------ building

    def build(self, area):
        x0, y0 = int(area[0]), int(area[1])
        w, h = int(area[2] - area[0]), int(area[3] - area[1])
        win = make_overlay(self.app.root)
        c = tk.Canvas(win, width=w, height=h, bg=KEY, bd=0, highlightthickness=0)
        c.pack()
        win.geometry(f"{w}x{h}+{x0}+{y0}")
        st = {"win": win, "canvas": c, "w": w, "h": h, "parts": [], "pools": {}, "t": 0.0, "gx": x0, "gy": y0,
              "R": random.Random(x0 * 7 + y0 + 11), "next_star": 4.0, "pile": None}
        wx = self.app.weather.now()
        sc = self.app.scale
        # how much of everything: by screen area, weather intensity, calm mode
        st["k"] = (w * h) / (1920 * 1032) * (0.5 if self.app.settings["calm"] else 1.0) * \
            (0.5 if (self.lite or self.battery) else 1.0)
        st.update(cols={}, pile_ids=[], bead_ids=[], settled=[], extra=[], win_items={})
        self.art.load(self.app.settings["style"], sc)
        if wx.wet() and self.img("drip") is not None:
            self.pool(st, "drip", 16, lambda: c.create_image(0, 0, image=self.img("drip"), state="hidden"))
        s = self.app.settings
        st["amount"] = max(0.25, min(2.0, float(s["weather_amount"])))
        st["speed"] = max(0.5, min(1.5, float(s["weather_speed"])))
        windy = wx.windy or s["mix_wind"]
        if s["weather_wind_mode"] == "manual":
            base = max(-1.0, min(1.0, float(s["weather_wind"])))
        elif wx.wind_x is not None:
            base = wx.wind_x if not s["mix_wind"] else math.copysign(max(0.7, abs(wx.wind_x)), wx.wind_x or 1)
        else:
            base = 0.7 if windy else 0.12
        st["wind"] = base * 0.6                       # in "slant" units: sideways pixels per pixel of fall
        st["gust"] = 0.15 + 0.45 * abs(base)
        if self.near:
            if wx.wet():
                self.add_rain(st, wx)
            if wx.kind == "snow":
                self.add_snow(st, wx)
            if (windy and wx.kind in ("clear", "cloudy")) or s["mix_leaves"]:
                self.add_litter(st, wx)
            if wx.petals or s["mix_petals"]:
                self.add_petals(st, wx)
            return st
        if s["weather_frost"] and (wx.cold or wx.kind == "snow" or (wx.temp is not None and wx.temp <= 0)):
            self.add_frost(st)
        if self.rainbow_on() and s["weather_rainbow"]:
            self.add_rainbow(st)
        if s["weather_clouds"] and (wx.kind in ("cloudy", "rain", "storm", "snow") or wx.hail):
            self.add_clouds(st, wx)
        if wx.kind == "fog" or s["mix_fog"]:
            self.add_fog(st, wx, 1.0 if wx.kind == "fog" else 0.55)
        if wx.kind == "clear" and not wx.night and s["weather_rays"]:
            self.add_sun(st, wx)
        if wx.night and wx.kind in ("clear", "cloudy") and (s["weather_night"] or s["weather"] == "starry"):
            self.add_night(st, wx)
        if wx.wet():
            self.add_rain(st, wx)
        if wx.hail:
            self.add_hail(st, wx)
        if wx.kind == "snow":
            self.add_snow(st, wx)
        if (windy and wx.kind in ("clear", "cloudy")) or s["mix_leaves"]:
            self.add_litter(st, wx)
        if wx.petals or s["mix_petals"]:
            self.add_petals(st, wx)
        if s["weather_splashes"] and (wx.wet() or wx.hail):
            self.pool(st, "spray", 60, lambda: c.create_image(0, 0, image=self.img("spray"), state="hidden"))
        if s["weather_glass"] and wx.wet() and self.img("spray") is not None:
            self.pool(st, "trail", 60, lambda: c.create_image(0, 0, image=self.img("spray"), state="hidden"))
        self.index_strip(st)
        return st

    def n(self, st, base, intensity=1.0):
        return max(2, int(base * st["k"] * max(0.3, intensity)))

    def slant_anchor(self, k):
        return "se" if self.art.slants[k] >= 0 else "sw"

    def pool(self, st, name, size, make):
        st["pools"][name] = [{"id": make(), "until": 0.0} for _ in range(size)]

    def img(self, name):
        return self.art.get(name)

    def slant_bin(self, wind, current=None):
        slants = self.art.slants
        k = min(range(len(slants)), key=lambda i: abs(slants[i] - wind))
        if current is not None and k != current and abs(slants[current] - wind) < 0.1:
            return current                      # a little hysteresis, so gusts don't flicker the sprites
        return k

    # depth layers, far to near: (share of drops for each depth setting), speed in screen-heights per second
    RAIN_SHARES = {"flat": (0.0, 0.0, 0.7, 0.3), "normal": (0.38, 0.3, 0.22, 0.1), "deep": (0.5, 0.27, 0.15, 0.08)}
    DEPTH_TOTAL = {"flat": 0.55, "normal": 1.0, "deep": 1.35}
    RAIN_SPEED = (0.72, 0.92, 1.18, 1.45)
    SNOW_SHARES = {"flat": (0.0, 0.25, 0.5, 0.25), "normal": (0.4, 0.3, 0.2, 0.1), "deep": (0.5, 0.27, 0.15, 0.08)}
    SNOW_SPEED = (0.042, 0.06, 0.085, 0.115)

    def depth(self):
        d = self.app.settings["weather_depth"]
        return d if d in self.RAIN_SHARES else "normal"

    def curtain(self, st, x, t):
        """How heavy the rain is at x right now: bands of heavier and lighter rain drift across the screen."""
        f1, f2, p1, p2, w1, w2, k = st["curtain"]
        return max(0.12, 0.6 + k * math.sin(x * f1 + p1 - t * w1) * math.cos(x * f2 + p2 + t * w2))

    def spawn_x(self, st, t, drift):
        """Where a new drop starts: anywhere it can fall onto the screen, more of them inside the heavy bands."""
        R, w = st["R"], st["w"]
        lo, hi = (-drift, w) if drift > 0 else (0, w - drift)
        x = R.uniform(lo, hi)
        if "curtain" in st:
            for _ in range(3):
                if R.random() < self.curtain(st, x + drift * 0.5, t):
                    break
                x = R.uniform(lo, hi)
        return x

    def rain_image(self, layer, k, v):
        kind = "streak" if self.app.settings["weather_rain_look"] == "streaks" else "rain"
        return self.img(f"{kind}_{layer}_{k}_{v}") or self.img(f"rain_{layer}_{k}_{v}")

    def add_rain(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        storm = wx.kind == "storm"
        drizzle = wx.intensity < 0.4 and not storm
        depth = self.depth()
        shares = (0.45, 0.35, 0.2, 0.0) if drizzle and depth != "flat" else self.RAIN_SHARES[depth]
        total = self.n(st, 960 if storm else 760, wx.intensity) * st["amount"] * self.DEPTH_TOTAL[depth]
        if self.near:                                 # just a few big ones, close to your face
            shares, total = (0.0, 0.0, 0.0, 1.0), self.n(st, 36, wx.intensity) * st["amount"]
        st["rain_bin"] = self.slant_bin(st["wind"])
        st["curtain"] = (R.uniform(0.002, 0.005), R.uniform(0.0007, 0.0016), R.uniform(0, 6.3), R.uniform(0, 6.3),
                         R.uniform(0.15, 0.4), R.uniform(0.05, 0.15), 0.5 if storm else 0.38)
        st["drizzle"] = drizzle
        drift = st["wind"] * h
        for layer, share in enumerate(shares):
            if self.rain_image(layer, st["rain_bin"], 0) is None:
                continue
            for _ in range(int(total * share)):
                v = 0 if drizzle else (1 if R.random() < 0.45 else 0)
                spd = self.RAIN_SPEED[layer] * (1.2 if storm else 0.6 if drizzle else 1.0) * st["speed"]
                p = {"t": "rain", "layer": layer, "v": v, "x": self.spawn_x(st, 0.0, drift),
                     "y": R.uniform(-h * 0.2, h), "vy": h * spd * R.uniform(0.9, 1.1)}
                p["id"] = c.create_image(p["x"], p["y"], image=self.rain_image(layer, st["rain_bin"], v),
                                         anchor="se" if self.art.slants[st["rain_bin"]] >= 0 else "sw")
                st["parts"].append(p)
        if self.near:
            return
        if self.app.settings["weather_splashes"]:
            sp = self.img("splash_0")
            if sp is not None:
                self.pool(st, "splash", 36, lambda: c.create_image(0, 0, image=sp, anchor="s", state="hidden"))
            pixel = self.art.style == "pixel"
            self.pool(st, "ripple", 18, lambda: c.create_oval(0, 0, 0, 0, outline="#9fb6dc" if pixel else "#b4c8e6",
                                                               width=max(1, sc // 3) if pixel else 1,
                                                               state="hidden"))
        # drops on the glass: sit for a moment, then run down, leaving a trail of tiny beads
        if self.app.settings["weather_glass"]:
            for _ in range(self.n(st, 18, wx.intensity)):
                im = self.img(R.choice(("glass_s", "glass_m")))
                if im is None:
                    break
                p = {"t": "glass", "x": R.uniform(0, w), "y": R.uniform(0, h * 0.85), "vy": 0.0,
                     "wait": R.uniform(0.5, 5.0), "run": R.uniform(60, 300) * sc / 3, "ran": 0.0, "trail": 0.0}
                p["id"] = c.create_image(p["x"], p["y"], image=im)
                st["parts"].append(p)

    def add_hail(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(int(self.n(st, 140, wx.intensity) * st["amount"])):
            im = self.img(R.choice(("hail_s", "hail_m", "hail_m")))
            if im is None:
                return
            p = {"t": "hail", "x": R.uniform(0, w), "y": R.uniform(-h, h),
                 "vy": h * R.uniform(1.1, 1.5) * st["speed"], "r": im.height() / 2, "vx": 0.0, "bounced": 0}
            p["id"] = c.create_image(p["x"], p["y"], image=im)
            st["parts"].append(p)

    def add_snow(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        depth = self.depth()
        blizzard = wx.windy or self.app.settings["mix_wind"]
        total = self.n(st, 1400 if blizzard else 1000, wx.intensity) * st["amount"] * self.DEPTH_TOTAL[depth]
        shares = self.SNOW_SHARES[depth]
        if self.near:
            shares, total = (0.0, 0.0, 0.0, 1.0), self.n(st, 30, wx.intensity) * st["amount"]
        for layer, share in enumerate(shares):
            for _ in range(int(total * share)):
                tumble = layer == 3 and R.random() < 0.4
                name = "flake_0" if tumble else ("snow_4" if layer == 3 else f"snow_{layer}")
                im = self.img(name)
                if im is None:
                    continue
                vy = h * self.SNOW_SPEED[layer] * R.uniform(0.85, 1.15) * (1.7 if blizzard else 1.0) * st["speed"]
                p = {"t": "snow", "layer": layer, "x": R.uniform(0, w), "y": R.uniform(-h, h), "vy": vy, "vx": 0.0,
                     "r": im.width() / 2, "ph": R.uniform(0, 6.3), "ph2": R.uniform(0, 6.3), "f": R.uniform(0.5, 1.3),
                     "amp": R.uniform(8, 26) * sc / 3 * (0.5 + 0.5 * layer / 3), "tumble": tumble,
                     "spin": R.uniform(1.5, 4.0), "fr": 0}
                p["id"] = c.create_image(p["x"], p["y"], image=im)
                st["parts"].append(p)
        # snow building up along the taskbar
        if self.app.settings["weather_pile"] and not self.near:
            cols = max(8, w // 6)
            seeds = [(R.uniform(0.004, 0.02), R.uniform(0, 6.3)) for _ in range(3)]
            bumps = [sum(math.sin(i * 6 * f + ph) for f, ph in seeds) / 3 for i in range(cols + 1)]
            st["pile"] = {"id": c.create_polygon(0, 0, 0, 0, 0, 0, **self.snow_style()),
                          "bumps": bumps, "max": 9 * sc / 3 * (0.6 + wx.intensity), "grow": 150.0, "next": 0.0}

    def snow_style(self):
        """How settled snow is drawn: stepped and outlined in the pixel style, smooth in the painted one."""
        sc = self.app.scale
        if self.art.style == "pixel":
            return {"fill": "#f2f5fc", "outline": "#8fa3c8", "width": max(1, sc // 2), "smooth": False}
        return {"fill": "#f4f7fd", "outline": "#c3d0ea", "width": 1, "smooth": True}

    def snap(self, v):
        """Pixel style: settled snow lines up with the art's pixel grid."""
        if self.art.style != "pixel":
            return v
        sc = self.app.scale
        return round(v / sc) * sc

    def add_fog(self, st, wx, strength=1.0):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 16 * strength, wx.intensity if wx.kind == "fog" else 0.6)):
            im = self.img(f"fog_{R.randrange(3)}")
            if im is None:
                return
            pw, ph = im.width(), im.height()
            y = h * (0.12 + 0.88 * R.random() ** 0.6) - ph * 0.5          # thicker towards the bottom
            p = {"t": "drift", "x": R.uniform(-pw, w), "y": y, "pw": pw, "ph": ph,
                 "vx": R.uniform(8, 26) * R.choice((-1, 1))}
            p["id"] = c.create_image(p["x"], p["y"], image=im, anchor="nw")
            st["parts"].append(p)

    def add_clouds(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        shade = "dark" if (wx.wet() or wx.hail) else "light"
        # a few, hugging the top of the screen (mostly above it), so they don't sit over your icons
        for _ in range(self.n(st, 7 if wx.kind == "cloudy" else 4, max(0.5, wx.intensity))):
            im = self.img(f"cloud_{shade}_{R.randrange(3)}")
            if im is None:
                return
            pw, ph = im.width(), im.height()
            p = {"t": "drift", "x": R.uniform(-pw, w), "y": -ph * R.uniform(0.35, 0.65), "pw": pw, "ph": ph,
                 "vx": R.uniform(5, 14) * (2.5 if wx.windy else 1.0) * (1 if st["wind"] >= 0 else -1)}
            p["id"] = c.create_image(p["x"], p["y"], image=im, anchor="nw")
            st["parts"].append(p)

    def add_sun(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        side = R.choice("lr")
        im = self.img(f"rays{'_hot' if wx.hot else ''}_{side}")
        if im is not None:
            c.create_image(0 if side == "l" else w, 0, image=im, anchor="nw" if side == "l" else "ne")

    def add_night(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 14)):
            p = {"t": "firefly", "x": R.uniform(0, w), "y": R.uniform(0.55, 0.98) * h, "ph": R.uniform(0, 6.3),
                 "f": R.uniform(0.4, 1.1), "dx": R.uniform(-1, 1), "dy": R.uniform(-1, 1), "on": None}
            p["id"] = c.create_image(p["x"], p["y"], image=self.img("firefly_off"))
            st["parts"].append(p)
        st["star_every"] = (5, 12) if self.app.settings["weather"] == "starry" else (15, 45)
        if wx.kind == "clear":
            for _ in range(self.n(st, 40)):                # a scatter of stars that twinkle
                p = {"t": "twinkle", "x": R.uniform(0, w), "y": R.uniform(0.02, 0.45) * h, "next": R.uniform(0, 3),
                     "on": True}
                p["id"] = c.create_image(p["x"], p["y"], image=self.img("snow_1" if R.random() < 0.35 else "snow_0"))
                st["parts"].append(p)
            phase = moon_phase()
            if phase and self.img(f"moon_{phase}") is not None:      # no moon to see at new moon
                p = {"t": "moon", "next": 0.0}
                p["id"] = c.create_image(0, 0, image=self.img(f"moon_{phase}"))
                st["parts"].append(p)
        self.pool(st, "star", 2, lambda: c.create_image(0, 0, image=self.img("star_r"), state="hidden"))

    def add_frost(self, st):
        """Ice ferns creep in from the corners over a minute or two (Weatherglow-style frost on cold days)."""
        c, w, h = st["canvas"], st["w"], st["h"]
        if self.img("frost_tl_0") is None:
            return
        for corner, x, y, anchor in (("tl", 0, 0, "nw"), ("tr", w, 0, "ne"), ("bl", 0, h, "sw"), ("br", w, h, "se")):
            p = {"t": "frost", "corner": corner, "stage": 0}
            p["id"] = c.create_image(x, y, image=self.img(f"frost_{corner}_0"), anchor=anchor)
            c.tag_lower(p["id"])
            st["parts"].append(p)

    def add_litter(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(self.n(st, 6 if self.near else 35)):
            base = f"leaf_{R.randrange(4)}_" if R.random() < 0.75 else f"paper_{R.randrange(2)}_"
            p = {"t": "leaf", "base_name": base, "fr": 0, "fall": R.random() < 0.35, "vy": h * R.uniform(0.04, 0.08),
                 "x": R.uniform(-w * 0.3, w), "base": R.uniform(0.1, 0.95) * h,
                 "vx": R.uniform(180, 420) * sc / 3, "ph": R.uniform(0, 6.3), "f": R.uniform(1.0, 2.6),
                 "amp": R.uniform(10, 50) * sc / 3, "spin": R.uniform(0, 6.3), "spins": R.uniform(3, 8)}
            p["id"] = c.create_image(p["x"], p["base"], image=self.img(base + "0"))
            st["parts"].append(p)

    def add_petals(self, st, wx):
        c, R, sc, w, h = st["canvas"], st["R"], self.app.scale, st["w"], st["h"]
        for _ in range(int(self.n(st, 10 if self.near else 170) * (1.0 if wx.petals else 0.5))):
            base = f"petal_{R.randrange(2)}_"
            p = {"t": "petal", "base_name": base, "fr": 0, "x": R.uniform(-w * 0.2, w), "y": R.uniform(-h, h),
                 "vy": h * R.uniform(0.05, 0.1), "vx": R.uniform(25, 70) * sc / 3, "ph": R.uniform(0, 6.3),
                 "f": R.uniform(0.8, 2.0), "amp": R.uniform(10, 30) * sc / 3, "spin": R.uniform(0, 6.3),
                 "spins": R.uniform(1.5, 4)}
            p["id"] = c.create_image(p["x"], p["y"], image=self.img(base + "0"))
            st["parts"].append(p)

    def add_rainbow(self, st):
        c, w, h = st["canvas"], st["w"], st["h"]
        im = self.img("rainbow")
        if im is not None:
            i = c.create_image(w * 0.62, h, image=im, anchor="s")
            c.tag_lower(i)
            st["rainbow"] = [i]

    # ------------------------------------------------------------ windows: what the weather lands on

    COLW = 24

    def poll_windows(self):
        wins = self.window_source() if self.app.settings["weather_windows"] else []
        prev = self.rects
        self.wins = wins
        self.rects = {w[0]: w[1:] for w in wins}
        self.exposed = {}
        for i, (hw, l, t, r, b) in enumerate(wins):
            segs = [(l, r)]
            for (_, l2, t2, r2, b2) in wins[:i]:          # windows above it that cover its top edge
                if t2 <= t < b2:
                    cut = []
                    for x0, x1 in segs:
                        if r2 <= x0 or l2 >= x1:
                            cut.append((x0, x1))
                        else:
                            if l2 > x0:
                                cut.append((x0, l2))
                            if r2 < x1:
                                cut.append((r2, x1))
                    segs = cut
            self.exposed[hw] = [sg for sg in segs if sg[1] - sg[0] >= 12]
        moved = {}
        for hw, (l, t, r, b) in self.rects.items():
            if hw in prev:
                pl, pt, pr, pb = prev[hw]
                if (l, t) != (pl, pt):
                    moved[hw] = (l - pl, t - pt)
                if (r - l) != (pr - pl) and hw in self.piles:          # resized: keep the snow that still fits
                    n = (r - l) // 8 + 1
                    old = self.piles[hw]
                    self.piles[hw] = (old + [0.0] * n)[:n]
        for d in (self.piles, self.wet):
            for hw in [hw for hw in d if hw not in self.rects]:
                del d[hw]
        for st in self.strips:
            self.index_strip(st)
            for it in list(st["settled"]):
                if it["hw"] is None:
                    continue
                if it["hw"] not in self.rects:
                    st["canvas"].delete(it["id"])
                    st["settled"].remove(it)
                elif it["hw"] in moved:
                    st["canvas"].move(it["id"], *moved[it["hw"]])
        for hw, (dx, dy) in moved.items():                 # a big shove knocks some snow off
            if abs(dx) + abs(dy) > 120 and hw in self.piles and max(self.piles[hw]) > 1:
                self.shake_off(hw)
        if moved:
            self.next_draw = 0.0

    def index_strip(self, st):
        """Per 24-px column of this monitor: the windows there, top edge first, in canvas coordinates."""
        cols = {}
        ox, oy, w, h = st["gx"], st["gy"], st["w"], st["h"]
        for hw, l, t, r, b in self.wins:
            l, t, r, b = l - ox, t - oy, r - ox, b - oy
            if r < 0 or l > w or b < 0 or t > h:
                continue
            for col in range(max(0, int(l)) // self.COLW, min(w, int(r)) // self.COLW + 1):
                cols.setdefault(col, []).append((t, b, l, r, hw))
        for v in cols.values():
            v.sort()
        st["cols"] = cols

    def hit(self, st, x, y0, y1):
        """Did something falling from y0 to y1 at x land on a window top, or is it inside a window?"""
        lst = st["cols"].get(int(x) // self.COLW)
        if lst:
            for t, b, l, r, hw in lst:
                if l <= x <= r:
                    if y0 < t <= y1:
                        return ("land", t, hw)
                    if t < y1 < b:
                        return ("in", t, hw)
        return None

    def add_snow_to(self, hw, x_screen, amount):
        rect = self.rects.get(hw)
        if not rect:
            return
        l, t, r, b = rect
        n = (r - l) // 8 + 1
        pile = self.piles.setdefault(hw, [0.0] * n)
        i = int((x_screen - l) // 8)
        cap = 18 * self.app.scale / 3
        for j, f in ((i, 1.0), (i - 1, 0.5), (i + 1, 0.5)):
            if 0 <= j < len(pile):
                pile[j] = min(cap, pile[j] + amount * f)

    def shake_off(self, hw):
        pile = self.piles[hw]
        l, t, r, b = self.rects[hw]
        for st in self.strips:
            c, sc = st["canvas"], self.app.scale
            for _ in range(min(14, int(sum(pile) / 6) + 3)):
                x = st["R"].uniform(l, r) - st["gx"]
                if not 0 <= x <= st["w"]:
                    continue
                rr = st["R"].uniform(1.5, 2.6) * sc / 3 * 1.4
                e = {"t": "clump", "x": x, "y": t - st["gy"] - rr, "vy": 0.0, "r": rr}
                e["id"] = c.create_image(x, e["y"], image=self.img("snow_2"))
                st["extra"].append(e)
        self.piles[hw] = [v * 0.35 for v in pile]

    def settle(self, st, kind, p, x, y, hw):
        """A leaf or petal comes to rest on a window ledge (it moves with the window) or on the taskbar."""
        c = st["canvas"]
        sid = c.create_image(x, y + self.app.scale, image=self.img(p["base_name"] + "0"), anchor="s")
        st["settled"].append({"id": sid, "hw": hw, "until": st["t"] + st["R"].uniform(30, 90)})
        mine = [it for it in st["settled"] if it["hw"] == hw]
        if len(mine) > (60 if hw is None else 28):
            old = mine[0]
            c.delete(old["id"])
            st["settled"].remove(old)

    def draw_windows(self, st):
        """Snow drifts, and a sheet of water with beads, along the exposed tops of windows. Each window's items are
        remembered (st["win_items"]) so they can be slid along with it when it moves (see track_windows)."""
        c, sc = st["canvas"], self.app.scale
        for i in st["pile_ids"] + st["bead_ids"]:
            c.delete(i)
        st["pile_ids"], st["bead_ids"], st["win_items"] = [], [], {}
        ox, oy = st["gx"], st["gy"]
        for hw, pile in self.piles.items():
            if hw not in self.rects or max(pile) < 0.8:
                continue
            l, t, r, b = self.rects[hw]
            for x0, x1 in self.exposed.get(hw, []):
                i0, i1 = int((x0 - l) // 8), int((x1 - l) // 8)
                pts = [x0 - ox, t - oy]
                for i in range(i0, min(i1, len(pile) - 1) + 1):
                    pts += [min(max(l + i * 8, x0), x1) - ox, self.snap(t - oy - pile[i])]
                pts += [x1 - ox, t - oy]
                if len(pts) >= 8:
                    i = c.create_polygon(*pts, **self.snow_style())
                    st["pile_ids"].append(i)
                    st["win_items"].setdefault(hw, []).append(i)
        bead = self.img("bead")
        pixel = self.art.style == "pixel"
        sheet_w = max(1, sc // 3) if pixel else max(1, round(sc / 2))
        for hw, wet in self.wet.items():
            if wet < 2 or hw not in self.rects:
                continue
            l, t, r, b = self.rects[hw]
            rng = random.Random(hw)
            for x0, x1 in self.exposed.get(hw, []):
                if wet >= 6:                               # a thin sheet of water clinging to the top edge
                    i = c.create_line(x0 - ox + 2, t - oy, x1 - ox - 2, t - oy, width=sheet_w,
                                      fill="#9db8de" if pixel else "#b9cdea")
                    st["bead_ids"].append(i)
                    st["win_items"].setdefault(hw, []).append(i)
                x = x0 + rng.uniform(6, 30)
                while x < x1 - 6 and len(st["bead_ids"]) < 120:
                    if rng.random() < min(0.85, wet / 30) and bead is not None:
                        i = c.create_image(x - ox, t - oy + sc // 2, image=bead, anchor="s")
                        st["bead_ids"].append(i)
                        st["win_items"].setdefault(hw, []).append(i)
                    x += rng.uniform(18, 60)

    def track_windows(self):
        """Every frame: re-read where the windows with rain, snow or leaves on them are, and slide everything on
        them along at once, so nothing floats behind a window you're dragging."""
        if self.frame_source is None:
            return
        tracked = set(self.piles) | set(self.wet)
        for st in self.strips:
            tracked |= {it["hw"] for it in st["settled"] if it["hw"] is not None}
            tracked |= {it.get("hw") for it in st["pools"].get("drip", []) if it.get("until") and it.get("hw")}
        moved, resized = {}, False
        for hw in tracked:
            if hw not in self.rects:
                continue
            fr = self.frame_source(hw)
            old = self.rects[hw]
            if fr is None:
                resized = True                            # gone or minimised: let the full poll sort it out
                continue
            if fr != tuple(old):
                if (fr[2] - fr[0], fr[3] - fr[1]) != (old[2] - old[0], old[3] - old[1]):
                    resized = True
                dx, dy = fr[0] - old[0], fr[1] - old[1]
                self.rects[hw] = fr
                self.exposed[hw] = [(x0 + dx, x1 + dx) for x0, x1 in self.exposed.get(hw, [])]
                self.wins = [(hw, *fr) if w[0] == hw else w for w in self.wins]
                if dx or dy:
                    moved[hw] = (dx, dy)
        if moved:
            for st in self.strips:
                c = st["canvas"]
                for hw, (dx, dy) in moved.items():
                    for i in st["win_items"].get(hw, []):
                        c.move(i, dx, dy)
                for it in st["settled"]:
                    if it["hw"] in moved:
                        c.move(it["id"], *moved[it["hw"]])
                for it in st["pools"].get("drip", []):
                    if it.get("until") and it.get("hw") in moved:
                        dx, dy = moved[it["hw"]]
                        it["x"] += dx
                        it["y"] += dy
                        it["bottom"] += dy
                self.index_strip(st)
        if resized:
            self.next_poll = 0.0
            self.next_draw = 0.0

    def drips(self, st, dt, wet_weather):
        """Water runs off the corners of wet windows, down their sides, and drops off the bottom."""
        if "drip" not in st["pools"]:
            return
        R = st["R"]
        for hw, wet in self.wet.items():
            if wet < 3 or hw not in self.rects:
                continue
            l, t, r, b = self.rects[hw]
            ex = self.exposed.get(hw, [])
            for side, x, ok in (("l", l - 2, any(x0 <= l + 1 for x0, _ in ex)),
                                ("r", r + 1, any(x1 >= r - 1 for _, x1 in ex))):
                if ok and R.random() < min(1.0, wet / 25) * 0.7 * dt * (1 if wet_weather else 0.3):
                    it = self.free(st, "drip")
                    if it:
                        it.update(x=x - st["gx"], y=t - st["gy"] + 6, vy=0.0, bottom=b - st["gy"], phase="slide",
                                  until=1e9, hw=hw)
                        st["canvas"].itemconfigure(it["id"], state="normal")
                        self.wet[hw] = wet - 1

    # ------------------------------------------------------------ animating

    def step(self, dt):
        if self.strips:
            # if the app's own ticks keep arriving late, the effects are too heavy for this PC: go lighter
            self.lag = self.lag * 0.97 + max(0.0, dt - TICK_MS / 1000 * 1.8) * 0.03
            if not self.lite and self.lag > 0.02:
                self.lite = True
                log_error("weather effects: switched to the lighter mode (the PC was falling behind)")
        self.acc += dt
        if self.acc < 1.0 / (self.FPS * (0.6 if (self.lite or self.battery) else 1.0)):
            return
        dt, self.acc = min(self.acc, 0.2), 0.0
        now = time.monotonic()
        if now > self.next_power:
            self.next_power = now + 20
            self.battery = bool(self.app.settings["weather_battery"] and on_battery())
        if not self.strips:
            return
        if now > self.next_poll:
            self.next_poll = now + 0.15
            self.poll_windows()
        else:
            self.track_windows()
        wx = self.app.weather.now()
        if now > self.next_decay:                    # snow melts and windows dry when the weather moves on
            self.next_decay = now + 1.0
            snowing = bool(wx and wx.kind == "snow")
            for hw in list(self.piles):
                if not snowing:
                    self.piles[hw] = [v * 0.97 for v in self.piles[hw]]
                if max(self.piles[hw]) < 0.3:
                    del self.piles[hw]
                self.next_draw = 0.0
            for hw in list(self.wet):
                self.wet[hw] *= 0.985 if (wx and wx.wet()) else 0.9
                if self.wet[hw] < 0.5:
                    del self.wet[hw]
        redraw = now > self.next_draw
        if redraw:
            self.next_draw = now + 0.3
        for st in self.strips:
            if st["shown"]:
                self.step_strip(st, dt)
                if redraw:
                    self.draw_windows(st)
                    self.icon_holes(st)
                self.drips(st, dt, bool(wx and wx.wet()))

    def dry_spot(self, area, ground, pw, ph, cx):
        """Where a pest standing on the taskbar edge (ground, in screen pixels) would be out of the rain: under a
        window that hovers above that spot -- rain and snow stop on window tops. Windows that end above the
        pest's head come first (you can still see it there). Returns the x to stand at (its centre), cx itself if
        it's already sheltered, or None."""
        s = self.app.settings
        if not (s["weather_windows"] and s["weather_sky"] and s["weather_shelter"] and self.strips):
            return None
        spans = []
        for hw, l, t, r, b in self.wins:
            l, r = max(l, area[0]), min(r, area[2])
            if r - l < pw + 16 or t >= ground - ph or b > ground - ph - 4:
                continue                         # off this screen, too narrow, or reaching down past the pest
            spans.append((l + pw / 2 + 6, r - pw / 2 - 6))
        if not spans:
            return None
        for a, b in spans:
            if a <= cx <= b:
                return cx
        a, b = min(spans, key=lambda sp: abs(max(sp[0], min(sp[1], cx)) - cx))      # the nearest shelter
        taken = [c.x + c.w / 2 for c in self.app.critters.values() if not c.departing and a - pw <= c.x + c.w / 2 <= b + pw]
        spots = [a + (b - a) * i / 8 for i in range(9)]
        free = [x for x in spots if all(abs(x - o) > pw * 0.8 for o in taken)] or spots
        return min(free, key=lambda x: abs(x - cx) + random.uniform(0, pw))   # near, but not all in one spot

    def icon_holes(self, st):
        """Keep the weather off the desktop icons: see-through rectangles (the magenta key colour) over each icon,
        always on top of everything else in this window, so rain, snow, fog and clouds pass *behind* the icons."""
        c = st["canvas"]
        rects = self.app.icon_rects if self.app.settings["clear_of_icons"] and not self.on_top() else None
        local = []
        for l, t, r, b in rects or ():
            l, t, r, b = l - st["gx"], t - st["gy"], r - st["gx"], b - st["gy"]
            if r > 0 and b > 0 and l < st["w"] and t < st["h"]:
                local.append((l, t, r, b))
        if local != st.get("holes"):
            st["holes"] = local
            c.delete("iconhole")
            for l, t, r, b in local:
                c.create_rectangle(l, t, r, b, fill=KEY, outline=KEY, tags="iconhole")
        if local:
            c.tag_raise("iconhole")

    def free(self, st, name):
        for it in st["pools"].get(name, []):
            if not it["until"]:
                return it
        return None

    def step_strip(self, st, dt):
        c, w, h, R = st["canvas"], st["w"], st["h"], st["R"]
        sc = self.app.scale
        st["t"] += dt
        t = st["t"]
        gust = 1.0 + st["gust"] * (0.5 + 0.5 * math.sin(t * 0.35)) * math.sin(t * 0.9 + 1.3)
        wind = st["wind"] * gust
        ground = h - sc
        if "rain_bin" in st:                      # gusts change the angle of the rain
            k = self.slant_bin(wind, st["rain_bin"])
            if k != st["rain_bin"]:
                st["rain_bin"] = k
                anchor = self.slant_anchor(k)
                ims = {(layer, v): self.rain_image(layer, k, v) for layer in range(4) for v in range(2)}
                for p in st["parts"]:
                    if p["t"] == "rain" and ims.get((p["layer"], p["v"])) is not None:
                        c.itemconfigure(p["id"], image=ims[(p["layer"], p["v"])], anchor=anchor)
        splashes = "splash" in st["pools"]
        ptr = None
        if self.app.ptr:
            ptr = (self.app.ptr[0] - st["gx"], self.app.ptr[1] - st["gy"])
            if not (-50 < ptr[0] < w + 50 and -50 < ptr[1] < h + 50):
                ptr = None
        swirl = 70 * sc / 3
        swirl2 = swirl * swirl
        for p in st["parts"]:
            kind = p["t"]
            if kind == "rain":
                y0 = p["y"]
                p["y"] += p["vy"] * dt
                p["x"] += p["vy"] * wind * dt
                hit = self.hit(st, p["x"], y0, p["y"]) if st["cols"] else None
                landed = None
                if hit:
                    if hit[0] == "land":
                        landed = hit[1]
                        hw = hit[2]
                        self.wet[hw] = min(60.0, self.wet.get(hw, 0.0) + 0.5)
                elif p["y"] > ground:
                    landed = ground
                if hit or landed is not None:
                    if landed is not None and splashes and p["layer"] >= 2 - (0 if st["drizzle"] else 1) and \
                            (p["layer"] >= 2 or R.random() < 0.35):
                        self.splash(st, p["x"], landed, t, big=p["layer"] == 3,
                                    ripple=not hit and R.random() < 0.3, spray=p["layer"] >= 2)
                    p["y"] = R.uniform(-h * 0.15, 0)
                    p["x"] = self.spawn_x(st, t, wind * h)
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "snow":
                y0 = p["y"]
                depth_k = 0.55 + 0.45 * p["layer"] / 3       # near flakes feel the gusts more
                target = p["vy"] * wind * 5.0 * depth_k
                p["vx"] += (target - p["vx"]) * min(1.0, dt * 1.2)    # a little inertia: gusts build and fade
                flutter = 1.0 + 0.3 * math.sin(t * p["f"] * 1.7 + p["ph2"])
                p["y"] += p["vy"] * flutter * dt
                p["x"] += p["vx"] * dt
                x = (p["x"] + (math.sin(t * p["f"] + p["ph"]) + 0.45 * math.sin(t * p["f"] * 2.3 + p["ph2"]))
                     * p["amp"]) % (w + 40) - 20
                if ptr:                                   # flakes swirl away from the mouse pointer
                    ddx, ddy = x - ptr[0], p["y"] - ptr[1]
                    d2 = ddx * ddx + ddy * ddy
                    if d2 < swirl2 and d2 > 1:
                        d = math.sqrt(d2)
                        push = (1 - d / swirl) * 320 * dt
                        p["x"] += ddx / d * push
                        p["y"] += ddy / d * push * 0.6
                if p["tumble"]:
                    fr = int(t * p["spin"] + p["ph"]) % 3
                    if fr != p["fr"]:
                        p["fr"] = fr
                        c.itemconfigure(p["id"], image=self.img(f"flake_{fr}"))
                hit = self.hit(st, x, y0, p["y"]) if st["cols"] else None
                if hit:
                    if hit[0] == "land":
                        self.add_snow_to(hit[2], x + st["gx"], p["r"] * 0.45)
                    p["y"] = R.uniform(-h * 0.15, 0)
                    p["x"] = R.uniform(0, w)
                elif p["y"] > ground - p["r"]:
                    p["y"] = R.uniform(-h * 0.15, 0)
                    p["x"] = R.uniform(0, w)
                elif p["y"] < -h * 0.3:                   # a strong updraught: back in from the top later
                    p["y"] = -h * 0.1
                c.coords(p["id"], x, p["y"])
            elif kind == "hail":
                p["vy"] += h * 1.4 * dt if p["bounced"] else 0.0
                y0 = p["y"] + p["r"]
                p["y"] += p["vy"] * dt
                p["x"] += (p["vx"] + (0 if p["bounced"] else p["vy"] * wind * 0.5)) * dt
                hit = self.hit(st, p["x"], y0, p["y"] + p["r"]) if st["cols"] and p["vy"] > 0 else None
                floor = hit[1] if hit and hit[0] == "land" else ground
                if hit and hit[0] == "in":
                    p.update(bounced=0, vy=h * R.uniform(1.1, 1.5) * st["speed"], vx=0.0, y=R.uniform(-h * 0.3, 0),
                             x=R.uniform(0, w))
                elif p["y"] + p["r"] > floor:
                    if p["bounced"] < 2:                  # bounces twice, a bit lower each time
                        if not p["bounced"] and "spray" in st["pools"]:
                            for _ in range(R.randint(1, 2)):
                                self.spray(st, p["x"], floor, t, "ice")
                        p["bounced"] += 1
                        p["vy"] = -abs(p["vy"]) * R.uniform(0.18, 0.3) * (0.5 if p["bounced"] == 2 else 1)
                        p["vx"] = R.uniform(-80, 80) * sc / 3
                        p["y"] = floor - p["r"]
                    else:
                        p.update(bounced=0, vy=h * R.uniform(1.1, 1.5) * st["speed"], vx=0.0,
                                 y=R.uniform(-h * 0.3, 0), x=R.uniform(0, w))
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "glass":
                if p["wait"] > 0:
                    p["wait"] -= dt
                else:
                    p["vy"] = min(p["vy"] + 160 * dt, 220)
                    step = p["vy"] * dt
                    p["y"] += step
                    p["ran"] += step
                    p["trail"] += step
                    p["x"] += math.sin(p["ran"] * 0.05) * 6 * dt        # wanders a little as it runs
                    if p["trail"] > 12 * sc / 3 and "trail" in st["pools"]:
                        p["trail"] = 0.0
                        it = self.free(st, "trail")
                        if it and R.random() < 0.7:
                            it["until"] = t + R.uniform(0.8, 2.0)
                            c.coords(it["id"], p["x"], p["y"] - 4 * sc / 3)
                            c.itemconfigure(it["id"], state="normal")
                    if p["ran"] > p["run"] or p["y"] > ground:
                        p.update(x=R.uniform(0, w), y=R.uniform(0, h * 0.85), vy=0.0, ran=0.0, trail=0.0,
                                 wait=R.uniform(1.0, 6.0), run=R.uniform(60, 300) * sc / 3)
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "drift":
                p["x"] += p["vx"] * dt * (gust if st["gust"] > 0.3 else 1.0)
                if p["x"] > w + 20:
                    p["x"] = -p["pw"] - 20
                elif p["x"] < -p["pw"] - 40:
                    p["x"] = w + 10
                c.coords(p["id"], p["x"], p["y"])
            elif kind == "ray":
                a = p["a"] + math.sin(t * 0.15 + p["ph"]) * math.radians(1.5)
                sp = p["spread"] * (0.85 + 0.15 * math.sin(t * 0.4 + p["ph"]))
                ln = p["len"]
                c.coords(p["id"], p["sx"], p["sy"], p["sx"] + math.cos(a - sp) * ln, p["sy"] + math.sin(a - sp) * ln,
                         p["sx"] + math.cos(a + sp) * ln, p["sy"] + math.sin(a + sp) * ln)
            elif kind == "frost":
                stage = min(3, int(t / 25))           # grows a stage every 25 seconds
                if stage != p["stage"]:
                    p["stage"] = stage
                    c.itemconfigure(p["id"], image=self.img(f"frost_{p['corner']}_{stage}"))
            elif kind == "twinkle":
                if t > p["next"]:
                    p["on"] = not p["on"] or R.random() < 0.3
                    p["next"] = t + (R.uniform(1.5, 5) if p["on"] else R.uniform(0.15, 0.5))
                    c.itemconfigure(p["id"], state="normal" if p["on"] else "hidden")
            elif kind == "moon":
                if t > p["next"]:                     # crosses the sky over the night (re-placed every minute)
                    p["next"] = t + 60
                    lt = time.localtime()
                    f = ((lt.tm_hour + lt.tm_min / 60 - 18) % 24) / 12
                    f = min(1.0, max(0.0, f))
                    c.coords(p["id"], w * (0.06 + 0.88 * f), h * (0.2 - 0.12 * math.sin(math.pi * f)))
            elif kind == "firefly":
                p["dx"] += R.uniform(-1, 1) * dt * 2
                p["dy"] += R.uniform(-1, 1) * dt * 2
                p["dx"], p["dy"] = max(-1, min(1, p["dx"])), max(-1, min(1, p["dy"]))
                p["x"] = (p["x"] + p["dx"] * 22 * dt) % w
                p["y"] = min(max(p["y"] + p["dy"] * 14 * dt, h * 0.45), ground - 4)
                glow = math.sin(t * p["f"] + p["ph"]) > 0.1
                if glow != p["on"]:
                    p["on"] = glow
                    c.itemconfigure(p["id"], image=self.img("firefly_on" if glow else "firefly_off"))
                c.coords(p["id"], p["x"], p["y"])
            elif kind in ("leaf", "petal"):
                if kind == "leaf" and not p["fall"]:
                    p["x"] += p["vx"] * gust * dt
                    y = p["base"] + math.sin(t * p["f"] + p["ph"]) * p["amp"]
                    if p["x"] > w + 30:
                        p["x"], p["base"] = -30 - R.uniform(0, w * 0.3), R.uniform(0.1, 0.95) * h
                else:
                    if kind == "leaf" and "y" not in p:
                        p["y"] = R.uniform(-h, h * 0.6)
                    y0 = p["y"]
                    p["y"] += p["vy"] * dt
                    p["x"] += p["vx"] * gust * dt * (0.35 if kind == "leaf" else 1.0)
                    y = p["y"]
                    xx = p["x"] + (math.sin(t * p["f"] + p["ph"]) * p["amp"] if kind == "petal" else 0)
                    if kind == "petal" and ptr:
                        ddx, ddy = xx - ptr[0], y - ptr[1]
                        if ddx * ddx + ddy * ddy < swirl2:
                            p["x"] += (1 if ddx > 0 else -1) * 200 * dt
                    hit = self.hit(st, xx, y0, y) if st["cols"] else None
                    landed = None
                    if hit and hit[0] == "land":
                        landed = (hit[1], hit[2])
                    elif not hit and y > ground:
                        landed = (ground, None)
                    if landed and R.random() < (0.8 if kind == "leaf" else 0.55):
                        self.settle(st, kind, p, xx, landed[0], landed[1])
                    if hit or landed or p["x"] > w + 30:
                        p["y"], p["x"] = R.uniform(-h * 0.2, 0), R.uniform(-w * 0.3, w)
                        y = p["y"]
                x = p["x"] + (math.sin(t * p["f"] + p["ph"]) * p["amp"] if kind == "petal" else 0)
                fr = int((t * p["spins"] + p["spin"]) / (math.pi / 4)) % 4
                if fr != p["fr"]:
                    p["fr"] = fr
                    c.itemconfigure(p["id"], image=self.img(p["base_name"] + str(fr)))
                c.coords(p["id"], x, y)
        # snow knocked off a window, falling
        for e in list(st["extra"]):
            y0 = e["y"] + e["r"]
            e["vy"] += 700 * dt
            e["y"] += e["vy"] * dt
            hit = self.hit(st, e["x"], y0, e["y"] + e["r"]) if st["cols"] else None
            if (hit and hit[0] == "land") or e["y"] + e["r"] > ground:
                if hit:
                    self.add_snow_to(hit[2], e["x"] + st["gx"], e["r"] * 1.2)
                c.delete(e["id"])
                st["extra"].remove(e)
            else:
                c.coords(e["id"], e["x"], e["y"])
        # drips running down window sides, then dropping
        for it in st["pools"].get("drip", []):
            if not it["until"]:
                continue
            if it["phase"] == "slide":
                it["vy"] = min(it["vy"] + 110 * dt, 170)
                it["y"] += it["vy"] * dt
                if it["y"] >= it["bottom"]:
                    it["phase"] = "fall"
            else:
                y0 = it["y"]
                it["vy"] += 900 * dt
                it["y"] += it["vy"] * dt
                hit = self.hit(st, it["x"], y0, it["y"]) if st["cols"] else None
                if (hit and hit[0] == "land") or it["y"] > ground:
                    self.splash(st, it["x"], hit[1] if hit else ground, t)
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                    continue
            c.coords(it["id"], it["x"], it["y"])
        # settled leaves and petals: they fade away in time, and a strong gust can lift them off
        for it in list(st["settled"]):
            if t > it["until"] or (gust > 1.45 and R.random() < 0.6 * dt):
                c.delete(it["id"])
                st["settled"].remove(it)
        # pools: splashes, ripples, shooting stars
        for it in st["pools"].get("splash", []):
            if it["until"]:
                if t > it["until"]:
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                else:
                    fr = min(3, int((t - it["start"]) / 0.055))
                    if fr != it["fr"]:
                        it["fr"] = fr
                        c.itemconfigure(it["id"], image=self.img(f"splash_{fr}"))
        for it in st["pools"].get("spray", []):           # droplets thrown up by splashes, and hail shards
            if it["until"]:
                it["vy"] += 900 * sc / 3 * dt
                it["x"] += it["vx"] * dt
                it["y"] += it["vy"] * dt
                if t > it["until"] or (it["vy"] > 0 and it["y"] > it["floor"]):
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                else:
                    c.coords(it["id"], it["x"], it["y"])
        for it in st["pools"].get("trail", []):           # beads left behind by drops running down the glass
            if it["until"] and t > it["until"]:
                c.itemconfigure(it["id"], state="hidden")
                it["until"] = 0.0
        for it in st["pools"].get("ripple", []):
            if it["until"]:
                if t > it["until"]:
                    c.itemconfigure(it["id"], state="hidden")
                    it["until"] = 0.0
                else:
                    age = 1 - (it["until"] - t) / 0.6
                    rx = (1.5 + age * 7) * sc
                    c.coords(it["id"], it["x"] - rx, it["y"] - rx * 0.28, it["x"] + rx, it["y"] + rx * 0.28)
        if "star" in st["pools"]:
            for it in st["pools"]["star"]:
                if it["until"]:
                    if t > it["until"]:
                        c.itemconfigure(it["id"], state="hidden")
                        it["until"] = 0.0
                    else:
                        age = 1 - (it["until"] - t) / 0.9
                        c.coords(it["id"], it["x"] + it["vx"] * age, it["y"] + it["vy"] * age)
            if t > st["next_star"]:
                st["next_star"] = t + R.uniform(*st["star_every"])
                it = self.free(st, "star")
                if it:
                    it.update(x=R.uniform(0.1, 0.8) * w, y=R.uniform(0.02, 0.3) * h, until=t + 0.9,
                              vx=R.uniform(0.18, 0.32) * w * R.choice((-1, 1)), vy=R.uniform(0.08, 0.16) * h)
                    c.itemconfigure(it["id"], state="normal",
                                    image=self.img("star_r" if it["vx"] > 0 else "star_l"))
        pile = st["pile"]
        if pile and t > pile["next"]:                  # snow building up, re-shaped about once a second
            pile["next"] = t + 1.0
            hgt = pile["max"] * min(1.0, t / pile["grow"])
            bumps = pile["bumps"]
            n = len(bumps) - 1
            pts = [0, h]
            for i, b in enumerate(bumps):
                pts += [w * i / n, self.snap(ground - hgt * (0.75 + 0.25 * b) + sc)]
            pts += [w, h]
            c.coords(pile["id"], *pts)

    def splash(self, st, x, y, t, ripple=False, big=False, spray=False):
        sc = self.app.scale
        it = self.free(st, "splash")
        if it:
            st["canvas"].coords(it["id"], x, y)
            st["canvas"].itemconfigure(it["id"], state="normal", image=self.img("splash_0"))
            it["until"] = t + 0.22
            it["start"] = t
            it["fr"] = 0
        if spray and "spray" in st["pools"]:
            for _ in range(2 if big else 1):
                self.spray(st, x, y, t)
        if ripple:
            it = self.free(st, "ripple")
            if it:
                it.update(x=x, y=y + sc * 0.3, until=t + 0.6)
                st["canvas"].itemconfigure(it["id"], state="normal")

    def spray(self, st, x, y, t, image="spray"):
        it = self.free(st, "spray")
        if not it:
            return
        R, sc = st["R"], self.app.scale
        it.update(x=x, y=y - sc, vx=R.uniform(30, 110) * R.choice((-1, 1)) * sc / 3,
                  vy=-R.uniform(90, 200) * sc / 3, floor=y + sc, until=t + 0.7)
        st["canvas"].itemconfigure(it["id"], image=self.img(image), state="normal")
        st["canvas"].coords(it["id"], it["x"], it["y"])


def moon_phase(t=None):
    """The moon's phase right now, 0-7 (0 new, 2 first quarter, 4 full, 6 last quarter), from a known new moon."""
    days = ((t or time.time()) - 947182440) / 86400          # 2000-01-06 18:14 UTC was a new moon
    return int((days % 29.530588853) / 29.530588853 * 8 + 0.5) % 8


class NearSky(Sky):
    """The near-camera layer: a sparse handful of big drops, flakes or leaves drifting past *in front* of your
    windows, as if close to your face. Never over a maximised or full-screen window. Off unless you turn it on."""
    near = True

    def __init__(self, app):
        super().__init__(app)
        self.window_source = lambda: []
        self.frame_source = None
        self.next_cover = 0.0

    def wanted(self):
        return bool(self.app.settings["weather_near"]) and super().wanted()

    def on_top(self):
        return True

    def icon_holes(self, st):
        pass

    def update(self):
        """Hide on a monitor with a full-screen app (like everything else) and also while the window you're using
        is maximised over it."""
        now = time.monotonic()
        if now < self.next_cover:
            return
        self.next_cover = now + 0.4
        for st in self.strips:
            a = st["area"]
            show = not self.app.covered((a[0] + a[2]) / 2, a[3] - 2) and not foreground_covers(a)
            if show != st["shown"]:
                st["shown"] = show
                if show:
                    overlay_show(st["win"])
                    self.restack()
                else:
                    overlay_hide(st["win"])

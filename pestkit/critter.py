"""A pest: behaviour, animation states, and how it reacts to you."""

import math
import random
import time
import tkinter as tk

from .core import (IS_WIN, work_area_at)
from .sprites import (Anim, Bubble, SpriteWindow, Sprites)
from .weather import (SPECIES_WEATHER, WEATHER_LINES)
from .needs import (DISLIKES, NEED_LINES, PERS_MULT)


TYPE_LINES = {
    "start": ["*cracks knuckles*", "I'll help!", "tap tap tap", "let's get to work", "*opens tiny laptop*"],
    "during": ["I'm writing a novel too", "wpm: yes", "*furious tapping*", "keeping up!", "type type type",
               "is this a spreadsheet?", "I don't know what I'm typing either"],
    "done": ["*closes laptop*", "good work, team", "*stretches*", "phew", "saved it. probably."],
}
SHELTER_LINES = ["dry under here!", "this window makes a nice roof", "*shakes off the rain*", "ahh, shelter",
                 "I'll wait it out here", "nobody close this window"]
CLICK_LINES = ["click click click!", "whatcha clicking?", "are you winning?", "so much clicking", "*watches the clicks*",
               "you got it, click it", "ooh, a clicking contest"]
WELCOME_LINES = ["welcome back!", "oh hi! you're back!", "there you are!", "we missed you (a little)",
                 "you're back! we didn't touch anything.", "*perks up*"]


class Critter:
    def __init__(self, app, pid, sprites=None, temp=False):
        self.app = app
        self.id = pid
        self.s = sprites or Sprites(pid, app.scale, app.settings["style"])
        self.temp = temp            # a visiting flock member (Commit Murder); leaves on its own
        self.leave_at = None
        self.expired = False
        self.departing = None       # set while walking/flying off for good (sent home, or quitting)
        m = self.s.meta
        self.name = m.get("name", pid.title())
        if not temp:
            self.name = app.pest_state(pid).get("nick") or self.name
        self.kind = m.get("kind", "ground")
        self.spook_style = m.get("spook", "hide")
        self.can_style = m.get("can", "dig")
        self.nocturnal = m.get("nocturnal", True)
        self.grab = m.get("grab", [0.5, 0.15])
        self.hunts = m.get("hunts", [])
        self.prey = None
        self.lines = m.get("lines", {})
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)
        self.bubble = Bubble(app.root, owner=self.win)
        self.anim = Anim(self.s)
        self.facing = random.choice("rl")
        self.area = app.spawn_area()
        self.exiting = False
        self.x = random.uniform(self.area[0] + 50, self.area[2] - self.s.w - 50)
        self.y = self.ground_y()
        self.yoff = 0.0
        self.vx = self.vy = 0.0
        self.state = "idle"
        self.t = 0.0
        self.dur = 2.0
        self.target = None
        self.then = None
        self.speed = 0
        self.flight = None
        self.hidden = False
        self.edge = None
        self.press = None
        self.dragging = False
        self.motion = []
        self.spook_cooldown = time.monotonic() + 5
        self.next_zzz = 0.0
        self.shy_since = None
        lbl = self.win.label
        lbl.bind("<ButtonPress-1>", self.on_press)
        lbl.bind("<B1-Motion>", self.on_motion)
        lbl.bind("<ButtonRelease-1>", self.on_release)
        lbl.bind("<Button-3>", lambda e: app.open_menu(e, self))
        self.anim.play("idle")
        self.go("idle", random.uniform(1.5, 3))

    # ---- helpers
    @property
    def w(self):
        return self.s.w

    @property
    def h(self):
        return self.s.h

    @property
    def sc(self):
        return self.s.scale

    def ground_y(self):
        return self.area[3] - self.s.h + self.s.scale

    def center(self):
        return self.x + self.w / 2, self.y + self.h / 2

    def refresh_area(self):
        cx, cy = self.center()
        self.area = work_area_at(self.app.root, cx, cy)

    def line(self, key, default=""):
        opts = self.lines.get(key)
        return random.choice(opts) if opts else default

    def say(self, text, seconds=3.0, force=False, reply=False):
        """force: always show (reminders). reply: an answer to something you did -- shown even in
        calm mode / focus, as long as speech bubbles are on."""
        if not text:
            return
        if not force:
            if not self.app.settings["chatty"] or self.state == "announce":
                return
            if self.app.quiet() and not reply:
                return
        self.bubble.say(text, seconds)

    # ---- reminders (hydration, movement, pomodoro, to-do) are delivered by a critter
    def announce(self, text, seconds=25):
        self.recall()
        self.anim.play("alert")
        self.go("announce", seconds)
        self.say(text, seconds, force=True)
        self.bubble.on_dismiss = self.end_announce

    def end_announce(self):
        self.bubble.on_dismiss = None
        if self.state == "announce":
            self.anim.play("happy")
            self.go("happy", 1.0)

    def cheer(self, text):
        if self.state not in ("idle", "walk", "look", "hold", "sleep", "happy"):
            self.recall()
        self.anim.play("happy")
        self.go("happy", 1.5)
        self.say(text, 3.5, force=True)

    # ---- hunting (the stray cat stalks birds and the rat, then pounces)
    def find_prey(self):
        ok = ("idle", "walk", "look", "hold")
        prey = [c for c in list(self.app.critters.values()) + list(self.app.flock)
                if c is not self and (c.kind in self.hunts or c.id in self.hunts)
                and not c.hidden and not c.dragging and not c.departing and c.area == self.area and c.state in ok
                and c.shy_since is None]
        if not prey:
            return None
        cx = self.center()[0]
        return min(prey, key=lambda c: abs(c.center()[0] - cx))

    def hunt(self):
        self.prey = self.find_prey()
        if not self.prey:
            self.land()
            return
        self.say(self.line("hunt", "*crouches*"), 1.5)
        self.speed = self.s.meta["speeds"]["walk"] * 0.45 * self.sc / 3
        self.anim.play("walk")
        self.go("stalk", 14)

    def do_stalk(self, dt):
        p = self.prey
        if p is None or p.hidden or p.dragging or p.area != self.area or p.id not in self.app.critters \
                or p.state in ("fly", "perch", "perch_loot", "in_can", "offscreen") or self.t > self.dur:
            self.prey = None
            self.land()
            return
        dx = p.x - self.x
        self.facing = "r" if dx > 0 else "l"
        if abs(dx) < self.w * 1.3:      # close enough: pounce
            self.walk_to(p.x - math.copysign(self.w * 0.35, dx), run=True, then=self.pounce)
            return
        self.x += math.copysign(self.speed * dt, dx)

    def pounce(self):
        p, self.prey = self.prey, None
        self.say(self.line("pounce", "*POUNCE*"), 1.5)
        if p is not None and p.id in self.app.critters and abs(p.x - self.x) < self.w * 0.9:
            p.spook(forced=True)
        self.anim.play("happy")
        self.go("happy", 1.2)

    # ---- moving between monitors
    def travel(self, dest, then=None):
        if dest == self.area:
            if then:
                then()
            else:
                self.land()
            return
        if self.kind == "bird":
            self.fly_to(random.uniform(dest[0] + 40, max(dest[0] + 41, dest[2] - self.w - 40)),
                        dest[3] - self.h + self.sc, then=then)
            return
        going_right = (dest[0] + dest[2]) / 2 >= (self.area[0] + self.area[2]) / 2
        tx = self.area[2] + 2 if going_right else self.area[0] - self.w - 2
        self.exiting = True
        self.walk_to(tx, then=lambda: self.arrive(dest, going_right, then), clamp=False)

    def arrive(self, dest, from_left, then):
        self.exiting = False
        self.area = dest
        self.x = dest[0] - self.w / 2 if from_left else dest[2] - self.w / 2
        self.y = self.ground_y()
        self.facing = "r" if from_left else "l"
        self.win.unhide()
        inside = dest[0] + random.uniform(60, 300) if from_left else dest[2] - self.w - random.uniform(60, 300)
        self.walk_to(inside, then=then)

    def go(self, state, dur=None):
        self.state = state
        self.t = 0.0
        self.dur = dur if dur is not None else 3.0
        self.yoff = 0.0

    def walk_to(self, x, run=False, then=None, clamp=True):
        if clamp:
            x = min(max(x, self.area[0]), self.area[2] - self.w)
        self.target = x
        self.then = then
        self.speed = self.s.meta["speeds"]["run" if run else "walk"] * self.sc / 3
        wx = self.app.weather.now()
        if wx and not run:
            self.speed *= wx.speed()
        self.anim.play("run" if run else "walk")
        self.go("walk")

    def fly_to(self, x, y, then=None, fast=False):
        """Birds only: flap along an arc to (x, y)."""
        dist = math.hypot(x - self.x, y - self.y)
        speed = self.s.meta["speeds"].get("fly", 300) * self.sc / 3 * (1.4 if fast else 1.0)
        arc = min(140 * self.sc / 3, dist * 0.3)
        self.flight = (self.x, self.y, x, y, max(0.35, dist / speed), arc)
        self.then = then
        self.facing = "r" if x >= self.x else "l"
        self.anim.play("fly")
        self.go("fly")

    def can_here(self):
        can = self.app.can
        return self.can_style != "none" and can.free() and can.area == self.area

    def free_sides(self):
        mid = self.y + self.h / 2
        sides = []
        if work_area_at(self.app.root, self.area[0] - 20, mid) == self.area:
            sides.append("l")
        if work_area_at(self.app.root, self.area[2] + 20, mid) == self.area:
            sides.append("r")
        return sides

    # ---- decision making
    def think(self):
        can = self.app.can
        if can.burning() and can.area == self.area:
            self.flee_fire()
            return
        hour = time.localtime().tm_hour
        if self.nocturnal:
            active, sleepy = (hour >= 20 or hour < 6), (9 <= hour < 17)
        else:
            active, sleepy = (7 <= hour < 18), (hour >= 22 or hour < 5)
        can_ok = self.can_here()
        calm = self.app.settings["calm"]
        if calm:            # mostly sitting around; the odd stroll or snack
            options = [("wander", 12), ("look", 22), ("idle", 34), ("dig", 6 if can_ok else 0),
                       ("sleep", 18 if sleepy else 10)]
            if self.kind == "bird":
                options += [("flit", 4), ("peck", 10)]
        else:
            options = [("wander", 40), ("look", 12), ("idle", 14),
                       ("dig", (28 if active else 16) if can_ok else 0),
                       ("sleep", 12 if sleepy else 5), ("hide", 5)]
            if self.kind == "bird":
                options += [("flit", 22), ("peck", 18)]
            if self.spook_style == "play_dead":
                options.append(("dead", 3))     # possums do this for no reason sometimes
            if self.app.multi_monitor():
                options.append(("travel", 7))
            if self.hunts and self.find_prey():
                options.append(("hunt", 14))
        options = self.weather_options(options, can_ok)
        options = self.needs_options(options, can_ok)
        options = self.input_options(options)
        total = sum(w for _, w in options)
        r = random.uniform(0, total)
        for choice, w in options:
            r -= w
            if r <= 0:
                break
        if choice == "wander":
            span = (self.area[2] - self.area[0]) * random.uniform(0.1, 0.45)
            self.walk_to(self.x + random.choice((-1, 1)) * span * (0.4 if self.kind == "bird" else 1))
        elif choice == "flit":
            self.fly_to(random.uniform(self.area[0], self.area[2] - self.w), self.ground_y())
        elif choice == "peck":
            self.anim.play("peck")
            self.go("look", random.uniform(2.5, 5))
        elif choice == "look":
            self.anim.play("stand")
            self.go("look", random.uniform(3, 6))
        elif choice == "dig":
            self.go_dig()
        elif choice == "sleep":
            self.nap()
        elif choice == "hide":
            self.hide()
        elif choice == "dead":
            self.play_dead()
        elif choice == "hunt":
            self.hunt()
        elif choice == "travel":
            others = [m for m in self.app.monitors if m != self.area]
            self.travel(random.choice(others)) if others else self.land()
        elif choice == "type_along":
            self.start_typing()
        elif choice == "snack":
            snack = self.wanted_snack()
            if snack is not None:
                self.go_eat(snack)
            else:
                self.anim.play("idle")
                self.go("idle", 1)
        elif choice == "need_talk":
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", random.uniform(2.5, 4))
            self.say(self.need_line(), 3.0)
        elif choice == "shelter_window":             # rain or snow: go and stand under an open window
            x = self.dry_spot()
            if x is None:
                self.anim.play("idle")
                self.go("idle", 1)
            else:
                tx = x - self.w / 2
                arrive = lambda: (self.anim.play("idle"), self.go("idle", random.uniform(6, 12)),
                                  self.say(random.choice(SHELTER_LINES), 2.5) if random.random() < 0.5 else None)
                if self.kind == "bird":
                    self.fly_to(tx, self.ground_y(), then=arrive)
                else:
                    self.walk_to(tx, run=True, then=arrive)
        elif choice == "shelter":                    # rain: duck into the trash until it eases off
            self.say(self.weather_line(), 2.5)
            self.hide()
        elif choice == "weather_talk":
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", random.uniform(2.5, 4))
            self.say(self.weather_line(), 3.0)
        else:
            self.anim.play("idle")
            self.go("idle", random.uniform(2, 5))

    def dry_spot(self):
        """The x (screen pixels, centre) of the nearest dry spot under an open window, or None."""
        if self.temp or self.hidden or self.departing:
            return None
        return self.app.sky.dry_spot(self.area, self.area[3], self.w, self.h, self.x + self.w / 2)

    def weather_options(self, options, can_ok):
        """Weather nudges what a pest feels like doing next."""
        wx = self.app.weather.now()
        if not wx:
            return options
        o = dict(options)
        bird = self.kind == "bird"

        def mul(k, f):
            if k in o:
                o[k] *= f

        def add(k, v):
            o[k] = o.get(k, 0) + v
        dry = self.dry_spot() if (wx.wet() or wx.kind == "snow" or wx.hail) else None
        if dry is not None:                          # an open window to stand under
            if abs(dry - (self.x + self.w / 2)) < 2:      # already there: stay put and watch it come down
                mul("wander", 0.1)
                mul("flit", 0.1)
                mul("travel", 0.1)
                add("idle", 20)
                add("look", 12)
                add("sleep", 8)
            else:
                add("shelter_window", 70 * (0.6 + wx.intensity))
            if self.app.settings["chatty"]:
                add("weather_talk", 3)
            return list(o.items())
        if wx.wet():
            if bird:
                mul("flit", 0.25)
                add("look", 14)
                add("idle", 10)
            else:
                mul("wander", 0.45)
                add("sleep", 6)
                if can_ok and self.spook_style != "fly_away":
                    add("shelter", 30 * (0.6 + wx.intensity))
        if wx.kind == "snow":
            mul("wander", 0.6)
            mul("flit", 0.5)
            add("sleep", 10)
        if wx.kind == "fog":
            add("look", 14)
        if wx.windy:
            mul("flit", 0.3)
            add("idle" if bird else "look", 8)
        if wx.hot:
            mul("wander", 0.5)
            add("sleep", 22)
        if wx.night and not self.nocturnal:
            add("sleep", 10)
        if self.app.settings["chatty"]:
            add("weather_talk", 3)
        return list(o.items())

    # ---- needs: hunger, thirst, energy, fondness (kept in the app's pest_state)
    @property
    def st(self):
        return self.app.pest_state(self.id)

    def pmult(self, key):
        return PERS_MULT.get(self.st.get("pers"), {}).get(key, 1.0)

    def needs_options(self, options, can_ok):
        if self.temp:
            return options
        o = dict(options)
        st = self.st
        for k in ("wander", "travel", "sleep"):
            if k in o:
                o[k] *= self.pmult(k)
        if self.app.settings["needs"]:
            if st["energy"] < 0.3:
                o["sleep"] = o.get("sleep", 0) + 30 * (0.3 - st["energy"]) / 0.3 + (40 if st["energy"] < 0.1 else 0)
            if st["hunger"] > 0.55 and "dig" in o:
                o["dig"] *= 1.7                      # rummaging for scraps
            talk = (2 if self.app.settings["chatty"] else 0) * self.pmult("talk")
            if talk and (st["hunger"] > 0.6 or st["thirst"] > 0.6 or st["energy"] < 0.2):
                o["need_talk"] = o.get("need_talk", 0) + talk
        if self.wanted_snack() is not None:
            o["snack"] = 60
        return list(o.items())

    # ---- typing along with you (see activity.py: only *that* you type is known, never what)
    def input_options(self, options):
        app = self.app
        if self.temp or not app.settings["react_input"]:
            return options
        o = dict(options)
        now = time.monotonic()
        w = app.watcher
        if w.typing(now) and self.s.meta.get("typing"):
            busy = sum(1 for c in app.critters.values() if c.state == "typing")
            if busy < (1 if app.settings["calm"] else 2):
                o["type_along"] = 70
        idle = w.idle(now)
        if idle > 300:                               # you've wandered off: they get drowsy too
            o["sleep"] = o.get("sleep", 0) + min(60, idle / 15)
        return list(o.items())

    def build_typing(self):
        """Typing frames: the pet's two typing poses with the tiny laptop drawn in front (cached per size/style)."""
        key = (self.s.scale, self.app.settings["style"], id(self.app.item_sprites))
        if getattr(self, "typing_key", None) == key and "typing" in self.s.anims:
            return True
        meta = self.s.meta.get("typing")
        props = self.app.item_sprites
        if not meta:
            return False
        sc = self.s.scale
        lx, lbottom = meta["laptop"]
        try:
            for d in "rl":
                for i, fname in enumerate(meta["frames"][:2]):
                    base = self.s.get(fname, d)
                    lap = props.get(f"laptop_{i % 2}", d)
                    img = tk.PhotoImage(width=base.width(), height=base.height())
                    img.tk.call(img, "copy", base)
                    lw, lh = lap.width(), lap.height()
                    x = round(lx * sc) if d == "r" else base.width() - round(lx * sc) - lw
                    y = round((lbottom + 1) * sc) - lh
                    img.tk.call(img, "copy", lap, "-to", x, y)
                    self.s.images[(f"_type_{i}", d)] = img
        except (KeyError, tk.TclError):
            return False
        self.s.anims["typing"] = {"fps": 0.01, "frames": ["_type_0", "_type_1"]}
        self.typing_key = key
        return True

    def start_typing(self):
        if not self.build_typing():
            self.anim.play("idle")
            self.go("idle", 2)
            return
        self.anim.play("typing", restart=True)
        self.anim.i = 0                              # resting pose; each keystroke is a quick tap (see do_typing)
        self.go("typing", random.uniform(40, 120))
        self.type_seen = self.app.watcher.key_events
        self.tap_until = 0.0
        if random.random() < 0.3:
            self.say(random.choice(TYPE_LINES["start"]), 2.2)

    def do_typing(self, dt):
        w = self.app.watcher
        now = time.monotonic()
        if w.key_events != self.type_seen:           # a keystroke: one quick tap, in time with you
            self.type_seen = w.key_events
            if self.anim.i == 0 and now >= self.tap_until + 0.05:      # (a short pause between taps)
                self.anim.i = 1
                self.anim.t = 0.0
                self.tap_until = now + 0.1
        if self.anim.i == 1 and now >= self.tap_until:
            self.anim.i = 0
            self.anim.t = 0.0
        if now - w.last_key > 1.6 or self.t > self.dur:
            self.anim.play("happy" if random.random() < 0.5 else "idle")
            self.go("idle", random.uniform(1.5, 3))
            if random.random() < 0.35:
                self.say(random.choice(TYPE_LINES["done"]), 2.5)
        elif random.random() < dt / 90 and self.app.settings["chatty"]:
            self.say(random.choice(TYPE_LINES["during"]), 2.5)

    def glance_at(self, px):
        """A click nearby: look over at it."""
        if self.state in ("idle", "look", "typing", "hold", "eat"):
            cx = self.x + self.w / 2
            if self.state != "typing":
                self.facing = "r" if px > cx else "l"

    def likes(self, item):
        return item not in DISLIKES.get(self.id, ())

    def wants(self, item):
        if not self.likes(item):
            return False
        meta = self.app.item_meta.get(item, {})
        if self.id in meta.get("favourite_of", []):
            return True
        fixes = meta.get("fixes", {})
        st = self.st
        if not self.app.settings["needs"]:
            return True
        return ("hunger" in fixes and st["hunger"] > 0.22) or ("thirst" in fixes and st["thirst"] > 0.22)

    def wanted_snack(self):
        best, bd = None, 1e9
        for sn in self.app.snacks:
            if sn.gone or not sn.landed() or sn.area != self.area or (sn.claimed and sn.claimed is not self):
                continue
            if not self.wants(sn.item):
                continue
            d = abs(sn.cx() - (self.x + self.w / 2))
            if d < bd:
                best, bd = sn, d
        return best

    def go_eat(self, snack, shout=False):
        snack.claimed, snack.claimed_at = self, time.monotonic()
        self.eating = snack
        side = -1 if (self.x + self.w / 2) < snack.cx() else 1
        x = snack.cx() - self.w / 2 + side * self.w * 0.32
        if shout:
            self.say(random.choice(NEED_LINES["food"]), 1.8)
        fav = self.id in self.app.item_meta.get(snack.item, {}).get("favourite_of", [])
        if self.kind == "bird":
            self.fly_to(x, self.ground_y(), then=self.start_eat, fast=fav)
        else:
            self.walk_to(x, run=fav or self.st["hunger"] > 0.6, then=self.start_eat)

    def start_eat(self):
        sn = getattr(self, "eating", None)
        if sn is None or sn.gone or (sn.claimed and sn.claimed is not self):
            self.anim.play("idle")
            self.go("idle", 1)
            return
        sn.claimed_at = time.monotonic()
        self.facing = "r" if sn.cx() > self.x + self.w / 2 else "l"
        if not self.likes(sn.item):
            sn.claimed = None
            self.say(random.choice(NEED_LINES["refuse"]), 2.2, reply=True)
            self.anim.play("stand" if self.kind == "bird" else "idle")
            self.go("look", 2)
            return
        fav = self.id in self.app.item_meta.get(sn.item, {}).get("favourite_of", [])
        self.say(random.choice(NEED_LINES["fav" if fav else "nom"]), 2.0, reply=True)
        self.anim.play("peck" if self.kind == "bird" else "hold")
        self.go("eat", 1.1)

    def do_eat(self, dt):
        sn = getattr(self, "eating", None)
        if sn is None or sn.gone:
            self.think()
            return
        sn.claimed_at = time.monotonic()
        if self.t > self.dur:
            if sn.bite():
                self.finish_eat(sn)
            else:
                if random.random() < 0.4:
                    self.say(random.choice(NEED_LINES["nom"]), 1.2)
                self.go("eat", 1.1)

    def finish_eat(self, sn):
        self.eating = None
        meta = self.app.item_meta.get(sn.item, {})
        fixes = meta.get("fixes", {})
        fav = self.id in meta.get("favourite_of", [])
        st = self.st
        k = 1.5 if fav else 1.0
        st["hunger"] = max(0.0, st["hunger"] - fixes.get("hunger", 0) * k)
        st["thirst"] = max(0.0, st["thirst"] - fixes.get("thirst", 0) * k)
        st["fond"] = min(1.0, st["fond"] + fixes.get("fond", 0) + (0.08 if fav else 0.04))
        self.anim.play("happy")
        self.go("happy", 1.6)
        self.say(random.choice(NEED_LINES["full"]), 2.2, reply=True)

    def need_line(self):
        st = self.st
        if st["hunger"] > 0.85:
            return random.choice(NEED_LINES["starving"])
        if st["hunger"] > 0.6:
            return random.choice(NEED_LINES["hungry"])
        if st["thirst"] > 0.6:
            return random.choice(NEED_LINES["thirsty"])
        return random.choice(NEED_LINES["tired"])

    def weather_line(self):
        wx = self.app.weather.now()
        if not wx:
            return ""
        key = wx.key()
        lines = SPECIES_WEATHER.get(self.id, {}).get(key, []) * 2 + WEATHER_LINES.get(key, [])
        return random.choice(lines) if lines else ""

    def go_dig(self):
        can = self.app.can
        if self.can_style == "none":                 # picture pets don't fit in the trash
            self.say("I don't fit in there!", 2.0, reply=True)
            self.anim.play("idle")
            self.go("idle", 2)
            return
        if can.free() and can.area != self.area:
            if self.app.multi_monitor():
                self.travel(can.area, then=self.go_dig)
            else:
                self.say("the trash can is on another screen")
                self.land()
            return
        if not can.free():
            self.say("someone's already in the trash" if can.visible else "no trash can :(")
            self.anim.play("idle")
            self.go("idle", 2)
            return
        if self.can_style == "perch":
            self.fly_to(can.spot_for(self), can.perch_y(self.sc), then=self.perch)
        else:
            self.walk_to(can.spot_for(self), then=lambda: self.enter_can("dig"), clamp=False)

    def nap(self):
        self.anim.play("sleep")
        self.go("sleep", random.uniform(15, 35))
        self.next_zzz = 0.0

    def hide(self):
        if self.spook_style == "fly_away":
            self.fly_away()
            return
        if self.can_style == "dig" and self.can_here() and random.random() < 0.6:
            self.walk_to(self.app.can.spot_for(self), run=True, then=lambda: self.enter_can("hide"), clamp=False)
            return
        if self.spook_style == "play_dead":
            self.play_dead()
            return
        sides = self.free_sides()
        if not sides:
            self.walk_to(self.x + random.choice((-1, 1)) * 400, run=True)
            return
        cx = self.center()[0]
        self.edge = min(sides, key=lambda s: (cx - self.area[0]) if s == "l" else (self.area[2] - cx))
        tx = self.area[0] - self.w if self.edge == "l" else self.area[2]
        self.walk_to(tx, run=True, then=self.offscreen, clamp=False)

    def fly_away(self):
        sides = self.free_sides() or ["l", "r"]
        cx = self.center()[0]
        self.edge = min(sides, key=lambda s: (cx - self.area[0]) if s == "l" else (self.area[2] - cx))
        tx = self.area[0] - self.w - 20 if self.edge == "l" else self.area[2] + 20
        ty = self.area[1] + (self.area[3] - self.area[1]) * random.uniform(0.05, 0.35)
        self.fly_to(tx, ty, then=self.offscreen, fast=True)

    def play_dead(self):
        self.anim.play("dead")
        self.go("dead", random.uniform(6, 12))
        self.say(self.line("dead", "*plays dead*"), 2.5)

    def enter_can(self, mode):
        can = self.app.can
        if not can.free():
            self.anim.play("idle")
            self.go("idle", 1)
            return
        self.hidden = True
        self.win.hide()
        self.bubble.hush()
        can.occupy(self, mode)
        if mode == "dig":
            self.app.trash.refresh()
        self.go("in_can", random.uniform(4.5, 8) if mode == "dig" else random.uniform(5, 11))

    def emerge(self, line=None):
        can = self.app.can
        mode = can.mode
        can.vacate()
        can.rattle(0.4)
        self.hidden = False
        self.area = can.area
        side = random.choice((-1, 1))
        reach = can.win.w / 2 + self.w * 0.2           # step out beside the container, whatever its size
        x = can.spot_for(self) + side * reach
        if x < self.area[0] or x > self.area[2] - self.w:
            side, x = -side, can.spot_for(self) - side * reach
        self.x, self.y = x, self.ground_y()
        self.facing = "r" if side > 0 else "l"
        self.win.unhide()
        if line:
            self.anim.play("alert")
            self.go("idle", 1.5)
            self.say(line, 2.5)
        elif mode == "dig":
            self.anim.play("hold")
            self.go("hold", random.uniform(3.5, 5))
            if not self.temp:
                self.st["hunger"] = max(0.0, self.st["hunger"] - 0.06)     # nibbled some scraps
            if not self.temp and random.random() < 0.12:
                item = self.app.earn_snack(reason="found")
                if item:
                    self.say(random.choice(NEED_LINES["found"]).format(
                        item=self.app.item_meta[item]["label"].lower()), 4.0)
                    return
            self.say(self.loot_line(), 5.0)
        else:
            self.anim.play("idle")
            self.go("idle", 1.5)

    def perch(self):
        can = self.app.can
        if not can.free():           # someone beat us to the lid: flutter down beside the can instead
            side = random.choice((-1, 1))
            x = can.spot_for(self) + side * (can.win.w / 2 + random.uniform(0.1, 0.8) * self.w)
            x = min(max(x, self.area[0]), self.area[2] - self.w)
            self.fly_to(x, self.ground_y())
            return
        can.percher = self
        self.facing = random.choice("rl")
        self.anim.play("peck")
        self.go("perch", random.uniform(4, 7))
        self.app.trash.refresh()

    def leave_perch(self, line=None):
        can = self.app.can
        if can.percher is self:
            can.percher = None
        self.area = can.area
        tx = random.uniform(self.area[0], self.area[2] - self.w)
        self.fly_to(tx, self.ground_y(), fast=bool(line))
        if line:
            self.say(line, 2)

    def evict(self):
        if self.state == "in_can":
            self.emerge(self.line("evicted", "HEY"))
        elif self.state in ("perch", "perch_loot"):
            self.leave_perch(self.line("evicted", "HEY"))

    def loot_line(self):
        name = self.app.trash.pick() if (IS_WIN and self.app.settings["real_trash"]) else None
        if name:
            short = name if len(name) <= 30 else name[:27] + "..."
            return self.line("loot_real", '"{f}"').format(f=short)
        return self.line("loot_junk", "found some trash")

    def offscreen(self):
        self.hidden = True
        self.win.hide()
        if self.temp:                 # a visiting flock crow has gone home
            self.expired = True
            self.go("offscreen", 999)
            return
        self.go("offscreen", random.uniform(2, 5) if self.kind != "bird" else random.uniform(5, 12))

    def come_back(self):
        if self.kind == "bird":
            self.hidden = False
            self.win.unhide()
            self.fly_to(random.uniform(self.area[0] + 50, self.area[2] - self.w - 50), self.ground_y())
            self.say(self.line("back"), 2)
            return
        self.hidden = False
        tucked = self.s.meta.get("peek_cols", 20) * self.sc    # columns kept off-screen; the head shows
        if self.edge == "l":
            self.facing, self.x = "r", self.area[0] - tucked
        else:
            self.facing, self.x = "l", self.area[2] - (self.w - tucked)
        self.y = self.ground_y()
        self.win.unhide()
        self.anim.play("idle")
        self.go("peek", random.uniform(2.5, 5))

    def land(self):
        self.anim.play("idle")
        self.go("idle", random.uniform(1.5, 3))

    # ---- leaving for good: sent home, or the app is quitting
    def depart(self, on_gone, fast=False):
        """Walk (or fly) off the nearest edge of the screen, then call on_gone()."""
        if self.departing:
            return
        self.recall()
        self.departing = on_gone
        self.prey = None
        self.bubble.on_dismiss = None
        a = self.area
        cx = self.center()[0]
        side = "l" if cx - a[0] < a[2] - cx else "r"
        limit = 3.5 if fast else 6.0          # seconds, so a wide screen isn't a marathon
        if self.kind == "bird":
            tx = a[0] - self.w - 30 if side == "l" else a[2] + 30
            ty = a[1] + (a[3] - a[1]) * random.uniform(0.05, 0.3)
            self.fly_to(tx, ty, then=self._gone, fast=True)
            x0, y0, x1, y1, T, arc = self.flight
            self.flight = (x0, y0, x1, y1, min(T, limit), arc)
        else:
            tx = a[0] - self.w - 2 if side == "l" else a[2] + 2
            dist = abs(tx - self.x)
            walk = self.s.meta["speeds"]["walk"] * self.sc / 3
            self.exiting = True                # hide on crossing the edge (no floating on a neighbour monitor)
            self.walk_to(tx, run=dist / limit > walk * 1.8, then=self._gone, clamp=False)
            self.speed = max(self.speed, dist / limit)

    def _gone(self):
        self.exiting = False
        self.hidden = True
        self.win.hide()
        self.bubble.hush()
        self.go("offscreen", 999)
        cb = self.departing
        if callable(cb):
            cb()

    def cancel_depart(self):
        """Changed your mind before it got off screen: it turns around and stays."""
        if not self.departing:
            return
        self.departing = None
        self.recall()
        self.land()
        self.say(random.choice(["...actually, I'll stay.", "oh! ok!", "*turns around*"]), 2, reply=True)

    # ---- dumpster fire: run to the far side of the screen and cower until it's out
    FIRE_LINES = ["FIRE!!", "nope nope nope", "this is fine.", "*runs*", "AAAA!"]
    PHEW_LINES = ["phew.", "is it out?", "*cautiously returns*", "that was a lot."]

    def flee_fire(self):
        can = self.app.can
        if self.departing or self.dragging or (self.hidden and self.state != "in_can") or can.area != self.area:
            return
        if self.state == "in_can":
            self.emerge()
        if self.state in ("perch", "perch_loot") and can.percher is self:
            can.percher = None
        self.prey = None
        self.bubble.on_dismiss = None
        a = self.area
        right = can.cx() < (a[0] + a[2]) / 2
        margin = random.uniform(0, self.w * 3.0)
        tx = a[2] - self.w - margin if right else a[0] + margin
        self.say(self.line("fire") or random.choice(self.FIRE_LINES), 2.0, reply=True)
        if self.kind == "bird":
            self.fly_to(tx, self.ground_y(), then=self.cower, fast=True)
        else:
            if self.state in ("fall", "dangle", "dead", "sleep"):
                self.y = self.ground_y()
            self.walk_to(tx, run=True, then=self.cower)

    def cower(self):
        can = self.app.can
        self.facing = "r" if can.cx() > self.x + self.w / 2 else "l"     # keep an eye on it
        self.anim.play("alert")
        self.go("cower", 999)

    def do_cower(self, dt):
        can = self.app.can
        if not can.burning():
            self.say(random.choice(self.PHEW_LINES), 2.0)
            self.land()
            return
        if random.random() < dt * 0.12:
            self.say(self.line("fire") or random.choice(self.FIRE_LINES), 1.5)

    def spook(self, forced=False):
        if self.departing or self.state == "cower":
            return
        if self.state in ("sleep", "dead", "fly", "perch", "perch_loot", "announce", "in_can", "offscreen"):
            return
        if self.dragging or self.hidden:
            return
        self.spook_cooldown = time.monotonic() + 20
        self.anim.play("alert")
        self.say(self.line("spook", "!"), 1.2)
        self.go("alert", 0.45)

    # ---- per-frame update
    GROUNDED = ("idle", "walk", "look", "hold", "happy", "sleep", "alert", "stalk", "dead", "peek", "cower", "eat",
                "typing")

    def update(self, dt):
        self.t += dt
        # safety net: nothing should stand or walk on thin air
        if self.state in self.GROUNDED and not self.dragging and not self.hidden \
                and self.y < self.ground_y() - 2 * self.sc:
            if self.kind == "bird":
                self.fly_to(self.x, self.ground_y())
            else:
                self.vx = self.vy = 0.0
                self.go("fall")
        if self.temp and self.leave_at and time.monotonic() > self.leave_at \
                and self.state in ("idle", "walk", "look", "hold", "sleep", "happy"):
            self.leave_at = None
            if random.random() < 0.35:
                self.say(random.choice(["caw.", "*flaps off*", "CAW"]), 1.2)
            self.fly_away()
        getattr(self, "do_" + self.state)(dt)
        if self.hidden:
            return
        self.anim.step(dt)
        self.win.show(self.anim.image(self.facing))
        self.win.move(self.x, self.y + self.yoff)

    def bubble_anchor(self):
        can = self.app.can
        if self.state == "in_can":
            return can.cx(), can.y + 4 * can.s.scale, can.area
        top = self.s.meta.get("top_row", 4) * self.sc
        return self.x + self.w / 2, self.y + self.yoff + top, self.area

    def do_idle(self, dt):
        if self.t > self.dur:
            self.think()

    def do_look(self, dt):
        if self.t > self.dur:
            self.think()

    def do_hold(self, dt):
        if self.t > self.dur:
            if random.random() < 0.5:
                self.walk_to(self.x + (1 if self.facing == "r" else -1) * random.uniform(150, 400))
            else:
                self.think()

    def do_alert(self, dt):
        if self.t > self.dur:
            if self.spook_style == "play_dead":
                self.play_dead()
            else:
                self.hide()

    def do_walk(self, dt):
        if self.exiting:
            cx = self.x + self.w / 2
            if cx < self.area[0] or cx > self.area[2]:
                self.win.hide()          # don't show up floating on the neighbouring monitor
                self.x = self.target
        dx = self.target - self.x
        if dx:
            self.facing = "r" if dx > 0 else "l"
        step = self.speed * dt
        if abs(dx) <= step:
            self.x = self.target
            then, self.then = self.then, None
            if then:
                then()
            else:
                self.land()
        else:
            self.x += math.copysign(step, dx)

    def do_fly(self, dt):
        x0, y0, x1, y1, T, arc = self.flight
        p = min(1.0, self.t / T)
        e = p * p * (3 - 2 * p)                 # ease in/out
        self.x = x0 + (x1 - x0) * e
        self.y = y0 + (y1 - y0) * e - math.sin(math.pi * p) * arc
        if p >= 1.0:
            then, self.then = self.then, None
            self.refresh_area()
            if then:
                then()
            else:
                self.land()

    def do_perch(self, dt):
        can = self.app.can
        self.x, self.y = can.spot_for(self), can.perch_y(self.sc)     # ride along if the can moves
        if self.app.settings["chatty"] and random.random() < dt * 0.3:
            self.say(self.line("dig"), 1.5)
        if random.random() < dt * 0.8:
            can.rattle(0.25)
        if self.t > self.dur:
            self.anim.play("hold")
            self.go("perch_loot", random.uniform(3.5, 5))
            self.say(self.loot_line(), 5)

    def do_perch_loot(self, dt):
        can = self.app.can
        self.x, self.y = can.spot_for(self), can.perch_y(self.sc)
        if self.t > self.dur:
            self.leave_perch()

    def do_sleep(self, dt):
        if self.t > self.next_zzz:
            self.say("z z Z", 2.2)
            self.next_zzz = self.t + 4.5
        if self.t > self.dur:
            self.say("*big yawn*", 2)
            self.anim.play("stand")
            self.go("look", 2.5)

    def do_dead(self, dt):
        if self.t > self.dur:
            self.say(self.line("revive", "...is it gone?"), 2)
            self.anim.play("stand")
            self.go("look", 2.5)

    def do_happy(self, dt):
        self.yoff = -abs(math.sin(self.t * 9)) * 4 * self.sc
        if self.t > self.dur:
            self.land()

    def do_in_can(self, dt):
        can = self.app.can
        if not can.visible:
            self.emerge()
            return
        if can.mode == "dig" and self.app.settings["chatty"] and random.random() < dt * 0.35:
            self.say(self.line("dig", "*rummage*"), 1.6)
        if self.t > self.dur:
            self.emerge()

    def do_intro(self, dt):
        pass                  # waiting off stage for the startup show (App.intro)

    def do_offscreen(self, dt):
        if self.t > self.dur:
            self.come_back()

    def do_peek(self, dt):
        if self.t > self.dur:
            target = self.area[0] + random.uniform(100, 400) if self.edge == "l" \
                else self.area[2] - self.w - random.uniform(100, 400)
            self.walk_to(target)

    def do_dangle(self, dt):
        pass   # position is driven by the mouse

    def do_announce(self, dt):
        if self.anim.name == "alert" and self.t > 0.7:
            self.anim.play("stand")
        if self.t > self.dur:
            self.bubble.on_dismiss = None
            self.land()

    def do_fall(self, dt):
        self.vy += 2600 * self.sc / 3 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= (1 - 1.5 * dt)
        if self.y < self.area[1]:
            self.y = self.area[1]
            self.vy = abs(self.vy) * 0.3
        self.refresh_area()
        self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
        if self.y >= self.ground_y():
            self.y = self.ground_y()
            hard = self.vy > 1500 * self.sc / 3
            self.vx = self.vy = 0
            can = self.app.can
            if self.can_style == "dig" and self.can_here() and \
                    abs(self.center()[0] - can.cx()) < can.win.w * 0.3:
                self.x = can.spot_for(self)
                self.enter_can("hide")
                return
            if hard and self.spook_style == "play_dead":
                self.anim.play("dead")
                self.go("dead", random.uniform(5, 9))
                self.say(self.line("land", "*faints*"), 2)
                return
            self.anim.play("alert")
            self.go("idle", 1.2)
            if hard:
                self.say(self.line("land", "oof"), 1.5)

    # ---- mouse
    def watch_pointer(self, px, py, speed):
        if self.departing:
            return
        if self.app.settings["calm"]:
            return
        if self.hidden or self.dragging or self.state not in ("idle", "walk", "look", "hold"):
            return
        if time.monotonic() < self.spook_cooldown:
            return
        cx, cy = self.center()
        if math.hypot(px - cx, py - cy) < self.w * 0.9 and speed > 1800 * self.app.dpi:
            self.spook()

    def on_press(self, e):
        if self.departing:
            return
        self.press = (e.x_root, e.y_root)
        self.motion = [(time.monotonic(), e.x_root, e.y_root)]

    def on_motion(self, e):
        if not self.press:
            return
        sx, sy = self.press
        if not self.dragging and abs(e.x_root - sx) + abs(e.y_root - sy) > 6:
            if self.state in ("perch", "perch_loot"):
                can = self.app.can
                if can.percher is self:
                    can.percher = None
            self.dragging = True
            self.anim.play("dangle")
            self.go("dangle")
            self.bubble.hush()
            if random.random() < 0.4:
                self.say(self.line("grabbed", "hey!!"), 1.5)
        if self.dragging:
            self.x = e.x_root - self.w * self.grab[0]
            self.y = e.y_root - self.h * self.grab[1]
            now = time.monotonic()
            self.motion.append((now, e.x_root, e.y_root))
            self.motion = [m for m in self.motion if now - m[0] < 0.12]

    def on_release(self, e):
        was_drag = self.dragging
        self.dragging = False
        self.press = None
        if not was_drag:
            self.petted()
            return
        self.refresh_area()
        if self.kind == "bird":            # birds just glide back down
            self.fly_to(min(max(self.x, self.area[0]), self.area[2] - self.w), self.ground_y())
            return
        if len(self.motion) >= 2:
            (t0, x0, y0), (t1, x1, y1) = self.motion[0], self.motion[-1]
            dt = max(t1 - t0, 1e-3)
            self.vx = max(-2500, min(2500, (x1 - x0) / dt))
            self.vy = max(-1500, min(1500, (y1 - y0) / dt))
        else:
            self.vx = self.vy = 0
        self.go("fall")

    def petted(self):
        if self.departing:
            return
        if self.hidden or self.state in ("fly", "perch", "perch_loot"):
            return
        if self.state == "announce":
            self.bubble.dismiss()
            return
        if self.state == "sleep":
            self.say(self.line("wake", "mrrf"), 2, reply=True)
            self.anim.play("stand")
            self.go("look", 2)
            return
        if self.state == "dead":
            self.say(self.line("still_dead", "(still dead)"), 1.8, reply=True)
            self.dur = max(self.dur, self.t + 3)
            return
        if not self.temp:
            self.st["fond"] = min(1.0, self.st["fond"] + 0.03)
        self.anim.play("happy")
        self.go("happy", 1.3)
        self.say(self.line("pet", "♥"), 1.5, reply=True)

    def come_here(self):
        if self.hidden:
            return
        px, py = self.app.root.winfo_pointerxy()
        if self.kind == "bird":
            self.fly_to(px - self.w / 2, self.ground_y())
        else:
            self.walk_to(px - self.w / 2, run=True)

    def recall(self):
        """Pull the critter out of wherever it is so it can take an order."""
        if self.exiting:
            self.exiting = False
            self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
            self.win.unhide()
        if self.state == "in_can":
            self.emerge()
        elif self.state in ("perch", "perch_loot"):
            can = self.app.can
            if can.percher is self:
                can.percher = None
        if self.hidden:
            self.hidden = False
            self.x = min(max(self.x, self.area[0]), self.area[2] - self.w)
            self.y = self.ground_y()
            self.win.unhide()
        if self.state in ("fly", "dangle", "fall", "perch", "perch_loot"):
            self.y = self.ground_y()

    def rescale(self):
        old = self.sc
        if self.state == "typing":
            self.anim.play("idle")
            self.go("idle", 1)
        self.typing_key = None
        self.s.load(self.app.scale, self.app.settings["style"])
        self.win.resize(self.s.w, self.s.h)
        if self.state in ("fly", "perch", "perch_loot"):
            self.recall()
            self.land()
        self.y = self.ground_y()
        self.speed *= self.sc / old

    def destroy(self):
        can = self.app.can
        if can.occupant is self:
            can.vacate()
        if can.percher is self:
            can.percher = None
        self.win.destroy()
        self.bubble.destroy()

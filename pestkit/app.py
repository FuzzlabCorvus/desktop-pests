"""The app: owns every pest, overlay, tool and the main loop."""

import json
import math
import os
import random
import sys
import time
import tkinter as tk

from .core import (all_work_areas, APP_NAME, DEFAULTS, available_pests, available_styles,
    fullscreen_monitor, IS_WIN, load_settings, log_error, make_overlay, overlay_hwnd, pest_dir, pets_dir,
    PREFS, resource_dir, save_settings, SIZES, stack_on_desktop, TICK_MS, TrashIntel)
from .sprites import (Bubble, Sprites)
from .can import (TrashCan)
from .weather import (Ground, NearSky, Sky, WEATHER_MODES, Weather, WeatherPlaceWindow)
from .needs import (DEFAULT_PERSONALITY, HUNGER_RATE, PERSONALITIES, PERS_MULT, REST_RATE,
    SNACK_CAP, STARTER_SNACKS, Snack, THIRST_RATE, TIRE_RATE)
from .activity import (ActivityStats, InputWatcher)
from .icons import (desktop_icon_rects)
from .critter import (CLICK_LINES, Critter, WELCOME_LINES)
from .tools import (Pomodoro, Reminders, SnoozeTag, Todo)
from .den import (PestDen)
from .pictures import (PictureWizard)
from .menu import (Menu)
from .theme import (apply_appearance, apply_bubble_style)
from .splash import (Splash)
from .ui import (AboutWindow, SettingsWindow, SetupWindow, Tray)
if IS_WIN:
    from .core import (_user32)


class App:
    STARTUP_SHOW = True          # pests arrive from the can / the sky at startup (tests that poke pests at t=0 skip it)

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.settings = load_settings()
        PREFS["topmost"] = self.settings["topmost"]
        apply_appearance(self.settings["appearance"])
        self.look_checked = time.monotonic()
        self.dpi = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.scale = self.scale_for(self.settings["size"])
        self.monitors, self.primary = all_work_areas(self.root)
        self.area = self.primary
        self.ptr = None
        self.fs_mon = None
        self.todo = Todo(self)
        self.pomo = Pomodoro(self)
        self.reminders = Reminders(self)
        self.settings_win = SettingsWindow(self)
        self.trash = TrashIntel()
        self.weather = Weather(self)
        self.place_win = WeatherPlaceWindow(self)
        self.sky = Sky(self)
        self.near = NearSky(self)
        self.ground = Ground(self)
        self.can = TrashCan(self)
        self.can.place_default(self.settings.get("can_x"))
        self.available = available_pests()
        self.styles = available_styles()
        if self.settings["style"] not in [sid for sid, _ in self.styles]:
            self.settings["style"] = "pixel"
        self.loaded_style = self.settings["style"]
        apply_bubble_style(self.loaded_style)
        self.names = {}
        for pid in self.available:
            try:
                with open(os.path.join(pest_dir(pid), "pet.json"), encoding="utf-8") as f:
                    self.names[pid] = json.load(f).get("name", pid.title())
            except Exception:
                self.names[pid] = pid.title()
        self.icon_rects = None
        self.snooze_tag = SnoozeTag(self)
        self.watcher = InputWatcher()
        self.stats = ActivityStats(self)
        self.seen_clicks = 0
        self.click_said = 0.0
        self.away = False
        self.stats_at = time.monotonic()
        self.load_items()
        self.snacks = []
        self.den = PestDen(self)
        self.picture_wizard = PictureWizard(self)
        self.catch_up_needs()
        self.critters = {}
        self.flock = []             # temporary crows from Commit Murder
        self.quitting = False
        self.murder_id = 0
        self.vars = {}
        self.make_vars()
        self.menu = None
        self.snooze_until = 0.0
        self.snoozing = False
        self.about = AboutWindow(self)
        self.menu_anchor = None
        if IS_WIN:          # an invisible window the tray menu can belong to, so it closes properly
            try:
                self.menu_anchor = make_overlay(self.root)
                self.menu_anchor.geometry("1x1+-60+-60")
                self.menu_anchor.attributes("-alpha", 0.0)
            except tk.TclError:
                self.menu_anchor = None
        self.tray = Tray(self)
        self.watcher.attach(getattr(self.tray, "hwnd", None))
        self.last_layer = 0.0
        self.told_empty = False
        self.can_bubble = None
        self.last = time.monotonic()
        self.last_lift = 0.0
        self.fs_checked = 0.0
        self.slow_checked = 0.0
        self.mon_checked = time.monotonic()
        self.released = False
        self.splash = None
        if self.settings["splash"]:
            self.splash = Splash(self, self.release, self.cancel_start)
        else:
            self.release()
        self.root.after(TICK_MS, self.tick)

    def release(self):
        """"Release the Pests" (or straight away with the splash turned off)."""
        self.released = True
        self.splash = None
        if self.settings["setup_done"]:
            self.spawn_initial(intro=True)
        else:
            self.setup = SetupWindow(self, lambda: self.spawn_initial(intro=True))

    def cancel_start(self):
        """"Cancel" on the splash: nothing was shown, so just close."""
        self.quitting = True
        try:
            self.tray.remove()
        finally:
            self.root.destroy()

    def intro(self, critters):
        """The startup show: the can rattles and the ground pests hop out of it one by one; birds fly in from
        the top corners. (Without the can on show, ground pests walk in from the sides.)"""
        can = self.can
        use_can = self.settings["show_can"] and can.visible
        t = 0.35
        for c in critters:
            c.hidden = True
            c.win.hide()
            c.go("intro", 999)
            self.root.after(int(t * 1000), lambda c=c, uc=use_can: self.intro_one(c, uc))
            t += 0.75

    def intro_one(self, c, use_can):
        if c.id not in self.critters or c.departing or self.snoozed():
            return
        a = c.area
        if c.kind == "bird":
            left = random.random() < 0.5
            c.x = a[0] - c.w if left else a[2]
            c.y = a[1] + (a[3] - a[1]) * random.uniform(0.05, 0.25)
            c.hidden = False
            c.win.unhide()
            c.fly_to(random.uniform(a[0] + 60, a[2] - c.w - 60), c.ground_y())
        elif use_can and self.can.free():
            c.enter_can("hide")
            c.dur = 0.5                                   # pops straight back out, with a rattle
        else:
            left = random.random() < 0.5
            c.hidden = False
            c.edge = "l" if left else "r"
            c.arrive(a, left, None)
        self.root.after(1400, lambda: c.say(c.line("hello", "hi"), 2.5) if c.id in self.critters else None)

    def spawn_initial(self, intro=False):
        self.root.after(800, self.apply_layer)
        wanted = [p for p in self.settings["pests"] if p in self.available]
        if not wanted and self.settings["pests"]:          # saved names that no longer exist: bring one back
            wanted = self.available[:1]
        if not wanted and not self.can_run_empty():         # no tray icon and no can: there'd be no way back
            wanted = self.available[:1]
        for pid in wanted:
            self.add_critter(pid, greet=not (intro and self.STARTUP_SHOW))
        if intro and self.STARTUP_SHOW:
            self.intro([self.critters[p] for p in wanted if p in self.critters])
        if not wanted:
            self.root.after(1500, self.all_gone_notice)
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        self.reminders.reschedule()
        self.apply_monitor_mode()

    def scale_for(self, size):
        return max(1, int(round(SIZES.get(size, 3) * self.dpi)))

    def any_critter(self):
        return next(iter(self.critters.values()), None)

    # ---- monitors
    def multi_monitor(self):
        return self.settings["monitors"] == "all" and len(self.monitors) > 1

    def spawn_area(self):
        return random.choice(self.monitors) if self.multi_monitor() else self.primary

    def apply_monitor_mode(self):
        """In single-monitor mode, bring everyone (and the can) home to the main monitor."""
        if self.settings["monitors"] != "primary":
            return
        p = self.primary
        for c in self.critters.values():
            if c.area != p and not c.dragging:
                c.recall()
                c.area = p
                c.x = random.uniform(p[0] + 40, max(p[0] + 41, p[2] - c.w - 40))
                c.y = c.ground_y()
                c.win.unhide()
                c.land()
        if self.can.area != p and self.can.occupant is None and self.can.percher is None:
            self.can.x = p[2] - self.can.win.w - 160
            self.can.y = p[3] - self.can.win.h
            self.can.ground()

    # ---- productivity hooks
    def quiet(self):
        return self.settings["calm"] or (
            self.settings["pomodoro_enabled"] and self.settings["pomo_quiet"] and self.pomo.focusing())

    # ---- snooze: everyone disappears for a while (reminders pause too)
    def snoozed(self):
        return time.time() < self.snooze_until

    def snooze(self, minutes=60):
        self.disperse_murder(instant=True)
        self.snooze_until = time.time() + minutes * 60
        self.snoozing = True
        until = time.strftime("%I:%M %p", time.localtime(self.snooze_until)).lstrip("0")
        self.tray.set_tip(f"{APP_NAME} -- snoozing until {until}. Click to wake them.")
        self.tray.balloon(APP_NAME, f"The pests are snoozing until {until}. To wake them early, click here, the "
                                    "little zzz tag on your desktop, or the Desktop Pests tray icon.", action="wake")
        self.snooze_tag.show(True)
        self.den.refresh(once=True)
        for c in self.critters.values():
            c.recall()
            c.land()
            c.win.hide()
            c.bubble.hush()
        self.can.win.hide()
        self.ground.clear()
        self.sky.clear()
        self.near.clear()

    def unsnooze(self):
        self.snooze_until = 0.0
        self.snoozing = False
        self.snooze_tag.show(False)
        self.tray.set_tip()
        self.den.refresh(once=True)
        for c in self.critters.values():
            if not c.hidden:
                c.win.unhide()
        self.reminders.reschedule()
        c = self.any_critter()
        if c:
            c.say(random.choice(["we're back!", "did you miss us?", "*yawn* ok we're up"]), 2.5, reply=True)

    def wake_from_outside(self):
        """Desktop Pests was started again, or the tray icon / a notification was clicked to wake things up:
        end a snooze, bring everyone back if they'd all gone home, and open the Pest Den."""
        if self.snoozed() or self.snoozing:
            self.unsnooze()
        elif not any(not c.departing for c in self.critters.values()):
            self.bring_all_back()
        self.den.open("pests")

    def send_all_home(self):
        """Everyone heads off screen at once. The lineup is remembered for "Bring everyone back"."""
        out = [p for p, c in self.critters.items() if not c.departing]
        if not out:
            return
        self.settings["lineup"] = [p for p in self.available if p in out]
        for pid in out:
            self.vars["pest_" + pid].set(False)
            self.toggle_pest(pid, False)
        self.den.refresh(once=True)

    def bring_all_back(self):
        """Everyone who was out before "Send everyone home" (or the usual crew) comes back."""
        lineup = [p for p in (self.settings.get("lineup") or DEFAULTS["pests"]) if p in self.available]
        for pid in lineup or self.available[:1]:
            c = self.critters.get(pid)
            if c is None or c.departing:
                self.vars["pest_" + pid].set(True)
                self.toggle_pest(pid, True)
        self.told_empty = False
        self.den.refresh(once=True)

    def everyone_home(self):
        return not any(not c.departing for c in self.critters.values())

    def open_tray_menu(self):
        try:
            if IS_WIN and self.menu_anchor is not None:
                _user32.SetForegroundWindow(int(self.menu_anchor.wm_frame(), 16))
        except Exception:
            pass
        px, py = self.root.winfo_pointerxy()
        self.open_menu(type("E", (), {"x_root": px, "y_root": py})(), None)

    def available_critters(self):
        return [c for c in self.critters.values() if c.shy_since is None and not c.dragging and not c.departing]

    def nearest_to_pointer(self, cands):
        px, py = self.ptr or (0, 0)
        return min(cands, key=lambda c: math.hypot(c.center()[0] - px, c.center()[1] - py))

    def announce(self, key, lines, seconds=25, **fmt):
        cands = [c for c in self.available_critters() if c.state != "announce"]
        if not cands:
            # nobody out at all (every pest sent home): the reminder comes from the tray icon instead
            if not any(not c.departing for c in self.critters.values()) and not self.snoozed():
                try:
                    text = random.choice(lines).format(**fmt)
                except (KeyError, IndexError, ValueError):
                    text = random.choice(lines)
                return self.tray.balloon(APP_NAME, text)
            return False
        c = self.nearest_to_pointer(cands)
        try:
            text = random.choice(c.lines.get(key) or lines).format(**fmt)
        except (KeyError, IndexError, ValueError):
            text = random.choice(lines).format(**fmt)
        c.announce(text, seconds)
        if key == "water":              # clicking the reminder ("I drank it") earns a bottle of water
            done = c.bubble.on_dismiss

            def drank():
                self.earn_snack(item="water", reason="water")
                done()
            c.bubble.on_dismiss = drank
        return True

    def cheer(self, text):
        cands = self.available_critters()
        if cands:
            self.nearest_to_pointer(cands).cheer(text)

    # ---- needs and snacks
    def load_items(self):
        self.item_sprites = Sprites("_items", self.scale, self.settings["style"])
        self.item_meta = self.item_sprites.meta.get("items", {})

    def pest_state(self, pid):
        all_st = self.settings.setdefault("pest_state", {})
        st = all_st.get(pid)
        if not isinstance(st, dict):
            st = all_st[pid] = {}
        st.setdefault("hunger", 0.25)
        st.setdefault("thirst", 0.2)
        st.setdefault("energy", 0.85)
        st.setdefault("fond", 0.2)
        st.setdefault("nick", "")
        if st.get("pers") not in PERSONALITIES:
            st["pers"] = DEFAULT_PERSONALITY.get(pid, "easygoing")
        return st

    def inventory(self):
        inv = self.settings.get("inventory")
        if not isinstance(inv, dict):
            inv = self.settings["inventory"] = {k: v for k, v in STARTER_SNACKS.items() if k in self.item_meta}
        return inv

    def earn_snack(self, item=None, reason="", n=1):
        """A reward: adds snacks to the Den (capped). Returns the item, or None if it's switched off/full."""
        inv = self.inventory()
        got = None
        for _ in range(n):
            if sum(inv.values()) >= SNACK_CAP * len(self.item_meta) // 4:
                break
            it = item or random.choices(list(self.item_meta),
                                        weights=[3 if k in ("pizza", "cookie", "fries", "bread") else 2
                                                 for k in self.item_meta])[0]
            if inv.get(it, 0) >= SNACK_CAP:
                continue
            inv[it] = inv.get(it, 0) + 1
            got = it
        if got:
            save_settings(self.settings)
        return got

    def drop_snack(self, item, x_root, y_root):
        inv = self.inventory()
        if inv.get(item, 0) <= 0:
            return None
        inv[item] -= 1
        save_settings(self.settings)
        sn = Snack(self, item, x_root, y_root)
        self.snacks.append(sn)
        self.last_layer = 0.0
        self.root.after(900, lambda: self.call_to_snack(sn))
        return sn

    def call_to_snack(self, sn):
        """Whoever wants it most (favourite first, then hungriest, then nearest) comes running."""
        if sn.gone or sn.claimed is not None:
            return
        best, score = None, -1e9
        for c in self.critters.values():
            if c.departing or c.hidden or c.dragging or c.area != sn.area:
                continue
            if c.state in ("announce", "dead", "dangle", "fall", "fly", "eat", "offscreen") or not c.wants(sn.item):
                continue
            st = c.st
            fav = c.id in self.item_meta.get(sn.item, {}).get("favourite_of", [])
            sc = (3 if fav else 0) + st["hunger"] * 2 + st["thirst"] - abs(sn.cx() - c.x) / 2000
            if sc > score:
                best, score = c, sc
        if best is not None:
            if best.state == "sleep":
                best.say("*sniff* ...!", 1.2)
            best.recall()
            best.go_eat(sn, shout=True)
        elif not sn.gone:
            self.root.after(8000, lambda: self.call_to_snack(sn))

    def input_reactions(self, now, px, py):
        """Clicks: nearby pests glance over; a flurry of clicks gets a comment. Coming back after a while away
        gets a hello."""
        if not self.settings["react_input"]:
            return
        w = self.watcher
        idle = w.idle(now)
        if idle > 600:
            self.away = True
        elif self.away and idle < 1:
            self.away = False
            cands = self.available_critters()
            if cands and not self.quiet():
                c = self.nearest_to_pointer(cands)
                c.cheer(random.choice(c.lines.get("welcome") or WELCOME_LINES))
        if w.clicks != self.seen_clicks:
            self.seen_clicks = w.clicks
            for c in self.critters.values():
                if not c.hidden and not c.departing and abs(c.x + c.w / 2 - px) < 420 and abs(c.y - py) < 500:
                    c.glance_at(px)
            if w.click_burst(now) and now - self.click_said > 90 and self.settings["chatty"] and not self.quiet():
                cands = [c for c in self.available_critters() if c.state in ("idle", "look", "walk", "typing")]
                if cands:
                    self.click_said = now
                    c = self.nearest_to_pointer(cands)
                    c.say(random.choice(c.lines.get("clicks") or CLICK_LINES), 2.5)

    def pest_mood(self, pid, c=None):
        st = self.pest_state(pid)
        if c is None or c.departing:
            return "at home"
        if c.state == "eat":
            return "eating"
        if c.state == "sleep":
            return "asleep"
        if not self.settings["needs"]:
            return "happy" if st["fond"] > 0.5 else "content"
        if st["hunger"] > 0.85:
            return "starving!"
        if st["hunger"] > 0.6:
            return "hungry"
        if st["thirst"] > 0.6:
            return "thirsty"
        if st["energy"] < 0.2:
            return "exhausted"
        if st["energy"] < 0.35:
            return "sleepy"
        return "happy" if st["fond"] > 0.5 else "content"

    def needs_tick(self, wall):
        last = getattr(self, "needs_at", None)
        self.needs_at = wall
        if last is None:
            return
        dt = max(0.0, min(wall - last, 60.0))
        if dt <= 0:
            return
        if self.settings["needs"]:
            wx = self.weather.now()
            for pid, c in self.critters.items():
                if c.departing:
                    continue
                self.decay(pid, dt, asleep=c.state == "sleep" or (c.state == "in_can" and self.can.mode == "hide"),
                           wet=bool(wx and wx.wet() and not c.hidden), hot=bool(wx and wx.hot))
            for pid in self.available:           # pests at home rest up and get fed (slowly)
                if pid not in self.critters:
                    st = self.pest_state(pid)
                    st["energy"] = min(1.0, st["energy"] + REST_RATE * dt * 0.5)
                    st["hunger"] = max(0.15, st["hunger"] - HUNGER_RATE * dt)
                    st["thirst"] = max(0.15, st["thirst"] - THIRST_RATE * dt)
        if wall - (self.settings.get("needs_saved_at") or 0) > 120:
            self.settings["needs_saved_at"] = wall
            save_settings(self.settings)

    def decay(self, pid, dt, asleep=False, wet=False, hot=False):
        st = self.pest_state(pid)
        m = PERS_MULT.get(st["pers"], {})
        st["hunger"] = min(1.0, st["hunger"] + HUNGER_RATE * dt * m.get("hunger", 1.0) * (0.5 if asleep else 1.0))
        thirst = THIRST_RATE * dt * (1.6 if hot else 1.0) * (0.5 if asleep else 1.0)
        st["thirst"] = max(0.0, min(1.0, st["thirst"] + thirst - (THIRST_RATE * 6 * dt if wet else 0)))
        if asleep:
            st["energy"] = min(1.0, st["energy"] + REST_RATE * dt)
        else:
            st["energy"] = max(0.0, st["energy"] - TIRE_RATE * dt * m.get("energy", 1.0))
        st["fond"] = max(0.1, st["fond"] - dt / (14 * 86400))     # fades only very slowly

    def catch_up_needs(self):
        """Time away: needs move on a little, but never into the red (it's a cozy app, not a guilt trip)."""
        saved = self.settings.get("needs_saved_at") or 0.0
        if not saved or not self.settings["needs"]:
            return
        away = min(max(0.0, time.time() - saved), 8 * 3600)
        for pid in self.available:
            st = self.pest_state(pid)
            st["hunger"] = min(max(st["hunger"], 0.0) + HUNGER_RATE * away * 0.5, max(st["hunger"], 0.65))
            st["thirst"] = min(st["thirst"] + THIRST_RATE * away * 0.5, max(st["thirst"], 0.6))
            st["energy"] = min(1.0, st["energy"] + REST_RATE * away)

    def settings_changed(self):
        save_settings(self.settings)
        if PREFS["topmost"] != bool(self.settings["topmost"]):
            self.vars["top"].set(bool(self.settings["topmost"]))
            self.toggle_topmost()
        self.vars["behind_icons"].set(bool(self.settings["clear_of_icons"]))
        self.icon_zone_at = -99
        self.apply_layer()
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        self.reminders.reschedule()
        if not self.settings["pomodoro_enabled"]:
            self.pomo.stop()
        if self.settings["style"] != self.loaded_style:
            self.set_style(self.settings["style"])
        self.apply_monitor_mode()

    def covered(self, x, y):
        m = self.fs_mon
        return bool(m) and m[0] <= x < m[2] and m[1] <= y < m[3]

    def add_critter(self, pid, greet=True):
        if pid in self.critters:
            return
        c = Critter(self, pid)
        self.critters[pid] = c
        self.last_layer = 0.0          # new windows start on top: tuck them down on the next tick
        if greet:
            c.say(c.line("hello", "hi"), 3)

    # ---- Commit Murder: a flock of crows floods the screen, lands, wanders, and drifts away
    def commit_murder(self, crow):
        if crow.id not in self.critters:
            return
        if self.flock:               # a few stragglers left over: send them off first
            self.disperse_murder(instant=True)
        crow.recall()
        crow.anim.play("alert")
        crow.go("idle", 2.0)
        crow.say(crow.line("murder", "CAW CAW CAW!!"), 2.5, reply=True)
        a = crow.area
        n = max(10, min(26, int((a[2] - a[0]) / (crow.w * 0.9))))
        self.murder_id += 1
        mid = self.murder_id
        for i in range(n):
            self.root.after(int(i * random.uniform(70, 150)), lambda: self.spawn_flock_crow(crow, mid))

    def spawn_flock_crow(self, crow, mid):
        if crow.id not in self.critters or self.snoozed() or mid != self.murder_id:
            return
        c = Critter(self, crow.id, sprites=crow.s, temp=True)
        a = c.area = crow.area
        side = random.choice(("l", "r", "t", "t"))
        if side == "l":
            c.x, c.y = a[0] - c.w - random.uniform(0, 160), random.uniform(a[1], a[1] + (a[3] - a[1]) * 0.6)
        elif side == "r":
            c.x, c.y = a[2] + random.uniform(0, 160), random.uniform(a[1], a[1] + (a[3] - a[1]) * 0.6)
        else:
            c.x, c.y = random.uniform(a[0], a[2] - c.w), a[1] - c.h - random.uniform(0, 120)
        swirl = (random.uniform(a[0], a[2] - c.w), random.uniform(a[1] + 40, max(a[1] + 41, a[3] - c.h * 2.5)))
        land_x = random.uniform(a[0], a[2] - c.w)
        c.fly_to(*swirl, then=lambda: c.fly_to(land_x, c.ground_y()), fast=True)
        c.leave_at = time.monotonic() + random.uniform(15, 80)
        c.spook_cooldown = time.monotonic() + 3
        if random.random() < 0.3:
            c.say(random.choice(["CAW!", "caw caw", "CAW CAW", "*flap flap*"]), 1.5)
        self.flock.append(c)
        self.last_layer = 0.0

    def fire_alarm(self):
        for c in list(self.critters.values()) + list(self.flock):
            c.flee_fire()

    def set_container(self, kind=None):
        kind = kind or self.vars["container"].get()
        self.settings["container"] = kind
        self.can.set_kind(kind)
        save_settings(self.settings)

    def disperse_murder(self, instant=False):
        self.murder_id += 1          # crows still on their way in stay away
        for c in list(self.flock):
            if instant:
                self.flock.remove(c)
                c.destroy()
            elif c.state == "fly":
                c.leave_at = time.monotonic()        # leaves as soon as it lands
            elif c.state != "offscreen":
                c.recall()
                c.leave_at = None
                c.fly_away()

    def remove_critter(self, pid):
        c = self.critters.pop(pid, None)
        if c:
            c.destroy()

    def tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self.last)
        self.last = now
        if not self.released:                     # the splash is up: nothing else moves yet
            if self.tray.pending:
                self.tray.pending.clear()
                if self.splash is not None:
                    self.splash.lift()
            if not self.quitting:
                self.root.after(TICK_MS, self.tick)
            return
        if self.settings["appearance"] == "auto" and now - self.look_checked > 5:
            self.look_checked = now               # Windows switched between light and dark
            if apply_appearance("auto"):
                self.restyle_ui()
        try:
            if now - self.fs_checked > 0.5:
                self.fs_checked = now
                self.fs_mon = fullscreen_monitor() if self.settings["hide_fullscreen"] else None
            px, py = self.root.winfo_pointerxy()
            speed = 0.0 if self.ptr is None else math.hypot(px - self.ptr[0], py - self.ptr[1]) / max(dt, 1e-3)
            self.ptr = (px, py)
            self.watcher.poll(now, (px, py))
            self.tray.drain()
            if self.snoozed():
                self.snoozing = True
                if now - self.slow_checked > 0.25:
                    self.slow_checked = now
                    self.pomo.tick(time.time())
                    self.snooze_tag.update()
                self.root.after(TICK_MS, self.tick)
                return
            if self.snoozing:
                self.unsnooze()
            for c in [c for c in self.flock if c.expired]:
                self.flock.remove(c)
                c.destroy()
            for c in list(self.critters.values()) + list(self.flock):
                if c.dragging or not self.covered(*c.center()):
                    if c.shy_since is not None:          # the fullscreen app is gone: come back
                        away = now - c.shy_since
                        c.shy_since = None
                        if not c.hidden:
                            c.win.unhide()
                            if away > 5:
                                c.say(c.line("back"), 2.5)
                    c.watch_pointer(px, py, speed)
                    c.update(dt)
                    c.bubble.follow(*c.bubble_anchor())
                elif c.shy_since is None:                # duck out and freeze until it's gone
                    c.shy_since = now
                    c.win.hide()
                    c.bubble.hush()
            self.input_reactions(now, px, py)
            self.can.update(dt)
            for sn in list(self.snacks):
                sn.update(dt)
            self.layer_upkeep(now)
            if self.can_bubble is not None and self.can_bubble.until:
                self.can_bubble.follow(self.can.cx(), self.can.y + 4 * self.can.s.scale, self.can.area)
            self.sky.update()
            self.sky.step(dt)
            self.near.update()
            self.near.step(dt)
            self.ground.update()
            if PREFS["topmost"] and now - self.last_lift > 4:   # stay above other always-on-top windows
                self.last_lift = now
                self.sky.lift()                                 # weather and moss first, so the pests stand in front
                self.ground.lift()
                wins = [self.can.win] + [c.win for c in self.critters.values()]
                for w in wins:
                    if w.visible:
                        w.win.lift()
                for sn in self.snacks:
                    sn.win.win.lift()
                for c in list(self.critters.values()) + list(self.flock):    # speech bubbles above everything
                    if c.bubble.shown:
                        c.bubble.win.lift()
                if self.pomo.badge.visible:
                    self.pomo.badge.win.lift()
            if now - self.slow_checked > 0.25:
                self.slow_checked = now
                wall = time.time()
                self.pomo.tick(wall)
                self.reminders.tick(wall)
                self.weather.tick()
                self.needs_tick(wall)
                if self.stats.tick(now, now - self.stats_at, self.watcher) and \
                        any(not c.departing for c in self.critters.values()):
                    self.earn_snack(reason="active")         # another active half hour
                self.stats_at = now
                self.sky.sync()                         # cheap unless something changed
                self.near.sync()
                self.ground.sync()
            if now - self.mon_checked > 5:      # monitors plugged in / unplugged / taskbar moved
                self.mon_checked = now
                mons, prim = all_work_areas(self.root)
                if (mons, prim) != (self.monitors, self.primary):
                    self.monitors, self.primary = mons, prim
                    for c in self.critters.values():
                        if c.area not in mons and not c.hidden and not c.dragging:
                            c.refresh_area()
                            c.y = c.ground_y()
                    self.can.ground()
                    self.apply_monitor_mode()
            if self.settings["real_trash"]:
                self.trash.refresh()
        except Exception:
            import traceback
            log_error(traceback.format_exc())
        self.root.after(TICK_MS, self.tick)

    # ---- menu
    def make_vars(self):
        v = self.vars
        v["can"] = tk.BooleanVar(value=self.settings["show_can"])
        v["ground"] = tk.BooleanVar(value=self.settings["ground"])
        v["weather"] = tk.StringVar(value=self.settings["weather"])
        v["weather_sky"] = tk.BooleanVar(value=self.settings["weather_sky"])
        v["weather_front"] = tk.BooleanVar(value=self.settings["weather_front"])
        v["weather_windows"] = tk.BooleanVar(value=self.settings["weather_windows"])
        v["real"] = tk.BooleanVar(value=self.settings["real_trash"])
        v["chat"] = tk.BooleanVar(value=self.settings["chatty"])
        v["top"] = tk.BooleanVar(value=self.settings["topmost"])
        v["behind_icons"] = tk.BooleanVar(value=self.settings["clear_of_icons"])
        v["fs"] = tk.BooleanVar(value=self.settings["hide_fullscreen"])
        v["size"] = tk.StringVar(value=self.settings["size"])
        v["start"] = tk.BooleanVar(value=self.startup_enabled())
        for pid in self.available:
            v["pest_" + pid] = tk.BooleanVar(value=pid in self.critters)
        for key in ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "pomo_badge"):
            v[key] = tk.BooleanVar(value=self.settings[key])
        v["monitors"] = tk.StringVar(value=self.settings["monitors"])
        v["calm"] = tk.BooleanVar(value=self.settings["calm"])
        v["style"] = tk.StringVar(value=self.settings["style"])
        v["appearance"] = tk.StringVar(value=self.settings["appearance"])
        v["container"] = tk.StringVar(value=self.settings.get("container", "can"))

    def open_menu(self, e, critter):
        """The right-click (and tray) menu: what you can ask of this pest first, then everything else grouped into
        a few submenus. Everything here is also in the Pest Den."""
        if self.menu is not None:
            self.menu.destroy()
        m = self.menu = Menu(self.root, app=self)
        if critter is not None and critter.departing:
            critter = None
        if critter is not None and critter.temp:      # one of the visiting flock
            m.add_header("A visiting crow", "part of the murder")
            m.add_command(label="Pet this crow", command=critter.petted)
            m.add_command(label="Shoo", command=lambda: (critter.recall(), critter.fly_away()))
            m.add_command(label="Disperse the murder", command=self.disperse_murder)
            m.tk_popup(e.x_root, e.y_root)
            return
        s, v = self.settings, self.vars
        if self.snoozed():                            # the way back from a snooze comes first
            left = int((self.snooze_until - time.time()) / 60) + 1
            m.add_command(label=f"Wake the pests up ({left} min left)", command=self.unsnooze)
            m.add_separator()
        if critter:
            n = critter.name
            bird = critter.kind == "bird"
            trait = PERSONALITIES.get(self.pest_state(critter.id).get("pers"), ("",))[0]
            m.add_header(n, " \u00b7 ".join(x for x in (trait, self.pest_mood(critter.id, critter)) if x))
            m.add_command(label=f"Pet {n}", command=critter.petted)
            m.add_command(label="Come here", command=lambda: self.order(critter, critter.come_here))
            m.add_command(label="Go raid the trash" if bird else "Go dig in the trash",
                          command=lambda: self.order(critter, critter.go_dig))
            hide_label = {"fly_away": "Fly away", "play_dead": "Play dead"}.get(critter.spook_style, "Go hide")
            hide_fn = critter.play_dead if critter.spook_style == "play_dead" else critter.hide
            m.add_command(label=hide_label, command=lambda: self.order(critter, hide_fn))
            m.add_command(label="Nap time", command=lambda: self.order(critter, critter.nap))
            if critter.s.meta.get("murder"):
                if self.flock:
                    m.add_command(label="Disperse the murder", command=self.disperse_murder)
                else:
                    m.add_command(label="Commit Murder", command=lambda: self.commit_murder(critter))
            m.add_separator()
        else:
            m.add_header(APP_NAME, f"{len([c for c in self.critters.values() if not c.departing])} pests out")
        for key in ("todo_enabled", "pomodoro_enabled", "hydration_enabled", "movement_enabled", "pomo_badge",
                    "calm"):
            v[key].set(s[key])
        v["real"].set(s["real_trash"])
        v["chat"].set(s["chatty"])
        v["can"].set(s["show_can"])
        v["ground"].set(s["ground"])
        v["monitors"].set(s["monitors"])
        v["appearance"].set(s["appearance"])
        m.add_command(label="Open the Pest Den", command=self.den.open)
        if s["todo_enabled"]:
            left = sum(1 for i in self.todo.items if not i["done"])
            m.add_command(label=f"To-do list ({left} open)" if left else "To-do list", command=self.todo.open)
        if s["pomodoro_enabled"]:
            P = self.pomo
            pm = Menu(m)
            if P.phase == "idle":
                pm.add_command(label=f"Start focus ({P.minutes('focus')} min)", command=lambda: P.start("focus"))
                pm.add_command(label=f"Short break ({P.minutes('short')} min)", command=lambda: P.start("short"))
                pm.add_command(label=f"Long break ({P.minutes('long')} min)", command=lambda: P.start("long"))
            else:
                secs = int(P.remaining())
                pm.add_label(f"{P.LABELS[P.phase]}: {secs // 60}:{secs % 60:02d} left")
                pm.add_command(label="Resume" if P.paused else "Pause", command=P.toggle)
                pm.add_command(label="Skip to break" if P.phase == "focus" else "Skip break", command=P.skip)
                pm.add_command(label="Stop", command=P.stop)
            pm.add_separator()
            pm.add_checkbutton(label="Show timer badge", variable=v["pomo_badge"],
                               command=lambda: self.set_feature("pomo_badge"))
            m.add_cascade(label="Focus timer", menu=pm)
        m.add_separator()

        # -- the pests
        pests = Menu(m)
        if self.everyone_home():
            pests.add_command(label="Bring everyone back", command=self.bring_all_back)
        else:
            pests.add_command(label="Send everyone home", command=self.send_all_home)
        pests.add_separator()
        pests.add_label("Who's out")
        for pid in self.available:
            self.vars["pest_" + pid].set(pid in self.critters and not self.critters[pid].departing)
            pests.add_checkbutton(label=self.names[pid], variable=self.vars["pest_" + pid],
                                  command=lambda p=pid: self.toggle_pest(p))
        if critter and len(self.critters) > 1:
            pests.add_separator()
            pests.add_command(label=f"Send {critter.name} home", command=lambda: self.toggle_pest(critter.id, False))
        m.add_cascade(label="Pests", menu=pests)

        # -- weather
        wm = Menu(m)
        v["weather"].set(s["weather"])
        v["weather_sky"].set(s["weather_sky"])
        status = self.weather.status()
        if status:
            wm.add_label(status)
        wm.add_radiobutton(label="Off", value="off", variable=v["weather"], command=self.set_weather)
        place = s["weather_place"]
        wm.add_radiobutton(label=f"Live: {place}" if place else "Live, where I am...", value="local",
                           variable=v["weather"], command=self.set_weather)
        moods = Menu(wm)
        for val, label in WEATHER_MODES:
            moods.add_radiobutton(label=label, value=val, variable=v["weather"], command=self.set_weather)
        wm.add_cascade(label="Always...", menu=moods)
        wm.add_separator()
        wm.add_checkbutton(label="Show weather effects", variable=v["weather_sky"], command=self.toggle_weather_sky)
        wm.add_command(label="Set my location...", command=self.place_win.open)
        wm.add_command(label="More weather options...", command=lambda: self.den.open("weather"))
        m.add_cascade(label="Weather", menu=wm)

        # -- the trash can and the taskbar
        tm = Menu(m)
        tm.add_checkbutton(label="Show the trash can", variable=v["can"], command=self.toggle_can)
        v["container"].set(self.can.kind)
        tm.add_label("Container")
        for kind, info in self.can.containers().items():
            tm.add_radiobutton(label=info.get("name", kind.title()), value=kind, variable=v["container"],
                               command=self.set_container)
        if self.can.can_burn() and s["show_can"]:
            tm.add_separator()
            if self.can.burning():
                tm.add_command(label="Put out the fire", command=self.can.put_out)
            else:
                tm.add_command(label="Start a dumpster fire", command=self.can.start_fire)
        tm.add_separator()
        tm.add_checkbutton(label="Mossy taskbar", variable=v["ground"], command=self.toggle_ground)
        if IS_WIN:
            tm.add_checkbutton(label="Recycle Bin jokes (file names only)", variable=v["real"],
                               command=self.toggle_real)
        m.add_cascade(label="Trash & taskbar", menu=tm)

        # -- look and feel
        lf = Menu(m)
        lf.add_label("Appearance")
        for val, label in (("auto", "Match Windows"), ("light", "Light"), ("dark", "Dark")):
            lf.add_radiobutton(label=label, value=val, variable=v["appearance"],
                               command=lambda: self.set_appearance(v["appearance"].get()))
        lf.add_label("Art style")
        v["style"].set(s["style"])
        for sid, label in self.styles:
            lf.add_radiobutton(label=label, value=sid, variable=v["style"], command=self.set_style)
        lf.add_label("Size")
        for name in ("small", "medium", "large"):
            lf.add_radiobutton(label=name.title(), value=name, variable=v["size"],
                               command=lambda n=name: self.set_size(n))
        lf.add_separator()
        lf.add_checkbutton(label="Speech bubbles", variable=v["chat"], command=self.toggle_chat)
        lf.add_checkbutton(label="Calm mode (less moving and talking)", variable=v["calm"],
                           command=lambda: self.set_feature("calm"))
        m.add_cascade(label="Look & feel", menu=lf)

        # -- where they live
        lm = Menu(m)
        lm.add_radiobutton(label="Behind my windows", value=False, variable=v["top"], command=self.toggle_topmost)
        lm.add_radiobutton(label="In front of everything", value=True, variable=v["top"],
                           command=self.toggle_topmost)
        lm.add_separator()
        n = len(self.monitors)
        lm.add_radiobutton(label="My main monitor", value="primary", variable=v["monitors"],
                           command=self.set_monitors)
        lm.add_radiobutton(label=f"All monitors ({n})", value="all", variable=v["monitors"],
                           command=self.set_monitors)
        lm.add_separator()
        lm.add_checkbutton(label="Keep the weather off my icons", variable=v["behind_icons"],
                           command=self.toggle_behind_icons)
        if IS_WIN:
            lm.add_checkbutton(label="Duck out of fullscreen apps", variable=v["fs"],
                               command=self.toggle_fullscreen)
        m.add_cascade(label="Where they live", menu=lm)

        # -- helpers
        feats = Menu(m)
        for key, label in (("todo_enabled", "To-do list"), ("pomodoro_enabled", "Focus timer"),
                           ("hydration_enabled", f"Drink water (every {s['hydration_minutes']} min)"),
                           ("movement_enabled", f"Stretch (every {s['movement_minutes']} min)")):
            feats.add_checkbutton(label=label, variable=v[key], command=lambda k=key: self.set_feature(k))
        m.add_cascade(label="Helpers", menu=feats)
        m.add_separator()

        if self.snoozed():
            left = int((self.snooze_until - time.time()) / 60) + 1
            m.add_command(label=f"Wake the pests up ({left} min left)", command=self.unsnooze)
        else:
            snz = Menu(m)
            for mins, label in ((15, "15 minutes"), (60, "1 hour"), (240, "4 hours")):
                snz.add_command(label=label, command=lambda mm=mins: self.snooze(mm))
            m.add_cascade(label="Snooze", menu=snz)
        m.add_command(label="Settings", command=self.settings_win.open)
        m.add_command(label=f"About {APP_NAME}", command=self.about.open)
        m.add_command(label="Quit", command=self.quit)
        m.tk_popup(e.x_root, e.y_root)

    def set_feature(self, key):
        self.settings[key] = self.vars[key].get()
        self.settings_changed()

    def set_monitors(self):
        self.settings["monitors"] = self.vars["monitors"].get()
        self.settings_changed()

    def order(self, critter, fn):
        critter.recall()
        fn()

    def toggle_pest(self, pid, on=None):
        if on is None:
            on = self.vars["pest_" + pid].get()
        if on:
            c = self.critters.get(pid)
            if c is not None and c.departing:      # still on its way out: call it back
                c.cancel_depart()
            else:
                self.add_critter(pid)
        else:
            staying_now = [p for p, c in self.critters.items() if not c.departing]
            if staying_now == [pid] and not self.can_run_empty():
                self.vars["pest_" + pid].set(True)
                self.critters[pid].say("I'm the last one (and there's no tray icon). use Quit to close.", 3,
                                       force=True)
                return
            c = self.critters.get(pid)
            if c and not c.departing:
                if any(f.id == pid for f in self.flock):
                    self.disperse_murder()
                c.depart(lambda p=pid: self.remove_critter(p))
                c.say(c.line("bye", "bye!"), 2.0, reply=True)
        staying = {p for p, c in self.critters.items() if not c.departing}
        self.settings["pests"] = [p for p in self.available if p in staying]
        save_settings(self.settings)
        if not staying:
            self.root.after(2500, self.all_gone_notice)

    # ---- pets made from a picture
    def pest_added(self, pid):
        """A new pest folder appeared (made in the Pest Den): list it, bring it out, show it in the Den."""
        self.available = available_pests()
        try:
            with open(os.path.join(pest_dir(pid), "pet.json"), encoding="utf-8") as f:
                self.names[pid] = json.load(f).get("name", pid)
        except (OSError, ValueError):
            self.names[pid] = pid
        self.vars["pest_" + pid] = tk.BooleanVar(value=True)
        self.toggle_pest(pid, True)
        self.den.rebuild("pests")
        c = self.critters.get(pid)
        if c is not None:
            self.root.after(1200, lambda: c.say(random.choice(c.lines.get("hello") or ["hi!"]), 3.0, force=True))

    def pest_removed(self, pid):
        c = self.critters.get(pid)
        if c is not None:
            c.destroy()
            self.critters.pop(pid, None)
        self.settings.get("pest_state", {}).pop(pid, None)
        self.settings["pests"] = [p for p in self.settings["pests"] if p != pid]
        self.available = [p for p in self.available if p != pid]
        self.names.pop(pid, None)
        save_settings(self.settings)
        self.den.rebuild("pests")

    def can_run_empty(self):
        """With no pests out, the tray icon (or the trash can's right-click menu) is the way back."""
        return self.tray.ok or self.settings["show_can"]

    # ---- layering
    def apply_layer(self):
        """Re-stack everything soon (after a layering setting changed)."""
        self.last_layer = 0.0

    def layer_upkeep(self, now):
        """Behind-windows mode: every so often, tuck every overlay back down just above the desktop (in case
        anything raised one), and notice if Explorer restarted and took the behind-the-icons windows with it."""
        if now - self.last_layer < 1.5:
            return
        self.last_layer = now
        if now - getattr(self, "icon_zone_at", -99) > 15:      # where the desktop icons are (for the weather)
            self.icon_zone_at = now
            want = self.settings["clear_of_icons"] and self.settings["weather"] != "off" and self.settings["weather_sky"]
            self.icon_rects = desktop_icon_rects() if want else None
        if PREFS["topmost"]:
            return
        wins = []
        for c in list(self.critters.values()) + list(self.flock):
            if c.bubble.shown:
                wins.append(c.bubble.win)
        if self.can_bubble is not None and self.can_bubble.shown:
            wins.append(self.can_bubble.win)
        if self.pomo.badge.visible:
            wins.append(self.pomo.badge.win)
        wins += [c.win.win for c in list(self.critters.values()) + list(self.flock) if c.win.visible]
        wins += [sn.win.win for sn in self.snacks if not sn.gone]
        if self.can.win.visible:
            wins.append(self.can.win.win)
        wins += [st["win"] for st in self.ground.strips + self.sky.strips if st["shown"]]
        stack_on_desktop(wins)

    def can_say(self, text, seconds=8.0):
        """The trash can itself says something (when no pest is around and there's no tray icon)."""
        if not self.settings["show_can"]:
            return
        if self.can_bubble is None:
            self.can_bubble = Bubble(self.root, owner=self.can.win)
        self.can_bubble.say(text, seconds)

    def all_gone_notice(self):
        """Once per session: say where the app went when every pest has been sent home."""
        if self.told_empty or self.quitting or any(not c.departing for c in self.critters.values()):
            return
        self.told_empty = True
        msg = ("All the pests have gone home, but Desktop Pests is still running. Click here (or the tray icon) "
               "to bring them back.")
        if not self.tray.balloon(APP_NAME, msg, action="back") and self.settings["show_can"]:
            self.can_say("everyone went home. right-click me to call them back.")

    def weather_changed(self, wx):
        """Someone remarks on the new weather."""
        c = random.choice(self.available_critters() or [None])
        if c is not None and not c.hidden and c.state not in ("announce", "dead", "cower"):
            c.say(c.weather_line(), 3.0)

    def set_weather(self):
        val = self.vars["weather"].get()
        if val == "local" and self.settings["weather_lat"] is None:
            self.vars["weather"].set(self.settings["weather"])      # stays as it was until a place is chosen
            self.place_win.open()
            return
        self.settings["weather"] = val
        save_settings(self.settings)
        self.weather.refresh_now()

    def toggle_weather_sky(self):
        self.settings["weather_sky"] = self.vars["weather_sky"].get()
        save_settings(self.settings)

    def toggle_weather_front(self):
        self.settings["weather_front"] = self.vars["weather_front"].get()
        save_settings(self.settings)
        self.sky.restack()

    def toggle_ground(self):
        self.settings["ground"] = self.vars["ground"].get()
        save_settings(self.settings)
        self.ground.sync()

    def toggle_can(self):
        self.settings["show_can"] = self.vars["can"].get()
        if not self.settings["show_can"]:
            self.can.put_out(quiet=True)
            for c in self.critters.values():
                if c.state in ("perch", "perch_loot"):
                    c.leave_perch()
                elif c.state == "in_can":
                    c.emerge()
        save_settings(self.settings)

    def toggle_real(self):
        self.settings["real_trash"] = self.vars["real"].get()
        if self.settings["real_trash"]:
            self.trash.refresh(force=True)
        save_settings(self.settings)

    def toggle_chat(self):
        self.settings["chatty"] = self.vars["chat"].get()
        if not self.settings["chatty"]:
            for c in self.critters.values():
                c.bubble.hush()
        save_settings(self.settings)

    def toggle_topmost(self):
        on = self.vars["top"].get()
        self.settings["topmost"] = PREFS["topmost"] = on
        wins = [self.can.win.win, self.pomo.badge.win] + \
            [w for c in list(self.critters.values()) + list(self.flock) for w in (c.win.win, c.bubble.win)]
        for w in wins:
            try:
                w.attributes("-topmost", on)
                if on:
                    w.lift()
            except tk.TclError:
                pass
        self.sky.restack()
        self.ground.restack()
        self.apply_layer()
        self.layer_upkeep(time.monotonic() + 10)           # straight back down if we just left on-top mode
        save_settings(self.settings)

    def toggle_behind_icons(self):
        self.settings["clear_of_icons"] = self.vars["behind_icons"].get()
        self.icon_zone_at = -99
        save_settings(self.settings)
        self.apply_layer()

    def toggle_fullscreen(self):
        self.settings["hide_fullscreen"] = self.vars["fs"].get()
        if not self.settings["hide_fullscreen"]:
            self.fs_mon = None
        save_settings(self.settings)

    def set_size(self, name):
        self.settings["size"] = name
        save_settings(self.settings)
        self.scale = self.scale_for(name)
        self.disperse_murder(instant=True)
        self.can.rescale()
        for c in self.critters.values():
            c.rescale()
        self.load_items()
        for sn in self.snacks:
            sn.rescale()

    def set_style(self, name=None):
        self.settings["style"] = name or self.vars["style"].get()
        self.loaded_style = self.settings["style"]
        save_settings(self.settings)
        self.disperse_murder(instant=True)
        self.can.rescale()
        for c in self.critters.values():
            c.rescale()
        self.load_items()
        for sn in self.snacks:
            sn.rescale()
        self.restyle_ui()

    def set_appearance(self, mode):
        self.settings["appearance"] = mode
        save_settings(self.settings)
        self.vars["appearance"].set(mode)
        apply_appearance(mode)
        self.restyle_ui()

    def restyle_ui(self):
        """Light/dark or the art style changed: repaint the bubbles, badges and any open windows."""
        apply_bubble_style(self.settings["style"])
        self.pomo.badge.last = None
        self.den.restyle()
        for c in self.critters.values():
            if c.bubble.shown:
                c.bubble.hush()

    # ---- start with Windows (HKCU\\...\\Run registry value; per-user, no admin rights needed)
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    RUN_NAME = "DesktopPests"

    def startup_command(self):
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        script = os.path.join(resource_dir(), "desktop_pests.pyw")
        return f'"{pyw if os.path.exists(pyw) else sys.executable}" "{script}"'

    def startup_enabled(self):
        if not IS_WIN:
            return False
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, self.RUN_NAME)
            return True
        except OSError:
            return False

    def set_startup(self, on):
        self.vars["start"].set(bool(on))
        self.toggle_startup()

    def toggle_startup(self):
        if not IS_WIN:
            return
        import winreg
        on = self.vars["start"].get()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, self.RUN_NAME, 0, winreg.REG_SZ, self.startup_command())
                else:
                    try:
                        winreg.DeleteValue(k, self.RUN_NAME)
                    except FileNotFoundError:
                        pass
        except OSError as e:
            log_error(f"startup: {e}")
        self.vars["start"].set(self.startup_enabled())

    def quit(self):
        """Everyone heads off screen, then the app closes. Quitting a second time closes immediately."""
        inv = self.inventory()
        for sn in list(self.snacks):          # anything still lying around goes back in the stash
            if sn.bites == 0:
                inv[sn.item] = inv.get(sn.item, 0) + 1
            sn.remove()
        self.settings["needs_saved_at"] = time.time()
        save_settings(self.settings)
        if self.quitting or self.snoozed():
            self.root.destroy()
            return
        self.quitting = True
        self.ground.clear()
        self.sky.clear()
        self.near.clear()
        self.tray.remove()
        self.pomo.badge.show(False)
        self.disperse_murder()
        leaving = [c for c in self.critters.values()
                   if not (c.hidden and c.state == "offscreen") and c.shy_since is None]
        left = {"n": len(leaving)}

        def one_gone():
            left["n"] -= 1
            if left["n"] <= 0:
                self.root.after(300, self.root.destroy)
        for c in leaving:
            c.departing = None
            c.depart(one_gone, fast=True)
            c.say(c.line("bye", "bye!"), 2.5, force=True)
        if not leaving:
            self.root.after(200, self.root.destroy)
        self.root.after(6000, self.root.destroy)       # in case anyone dawdles

    def run(self):
        self.root.mainloop()

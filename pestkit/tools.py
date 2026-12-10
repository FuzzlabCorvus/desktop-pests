"""Productivity helpers: reminders, the Pomodoro timer and the to-do list."""

import json
import math
import os
import random
import time
import tkinter as tk

from .theme import (BUBBLE)
from .core import (IS_WIN, KEY, log_error, make_overlay, overlay_hide, overlay_show, save_settings,
    settings_path)


WATER_LINES = ["hydration check! drink some water", "sip sip. water time.", "glug glug. your turn.",
               "water break! (raccoons wash their food in it. you can just drink it)"]
MOVE_LINES = ["stretch break! stand up for a minute", "time to move! walk around a little",
              "get up and do a little waddle", "roll your shoulders. look at something far away."]
FOCUS_LINES = ["focus time! {n} minutes. I'll guard the trash.", "ok, {n} minutes of focus. go go go",
               "focus mode: on. we'll be quiet. mostly."]
BREAK_LINES = ["pomodoro done! take a {n} minute break", "break time! {n} minutes. go touch grass",
               "nice work. {n} minute break -- stretch, drink water"]
LONG_BREAK_LINES = ["{c} pomodoros! you earned a {n} minute break", "big break time: {n} minutes. go wander"]
BREAK_OVER_LINES = ["break's over. ready for another? (click the timer)", "back to it? click the timer to start"]
NAG_LINES = ['psst. still need to: "{task}"', 'have you done "{task}" yet?', 'reminder: "{task}"',
             '"{task}" is waiting for you']
DONE_LINES = ['nice! "{task}" done \u2665', 'yesss "{task}" -- crossed off!', '"{task}": DONE. proud of you']


# ---------------------------------------------------------------- productivity: scheduler

class Reminders:
    """Hydration, movement and to-do nudges. Delivered by whichever pest is closest to your mouse."""

    def __init__(self, app):
        self.app = app
        self.pending = []          # (created, key, lines, fmt)
        self.reschedule()

    @staticmethod
    def next_time(minutes, on_clock, now):
        step = max(1, int(minutes)) * 60
        if on_clock:               # e.g. 60 -> top of every hour, 30 -> :00 and :30
            lt = time.localtime(now)
            midnight = now - (lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec)
            return midnight + (math.floor((now - midnight) / step) + 1) * step
        return now + step

    def reschedule(self):
        s, now = self.app.settings, time.time()
        self.water_at = self.next_time(s["hydration_minutes"], s["hydration_on_clock"], now)
        self.move_at = self.next_time(s["movement_minutes"], s["movement_on_clock"], now)
        self.nag_at = now + max(5, int(s["todo_nag_minutes"] or 45)) * 60

    def queue(self, key, lines, **fmt):
        self.pending = [p for p in self.pending if p[1] != key]    # never stack the same reminder
        self.pending.append((time.time(), key, lines, fmt))

    def tick(self, now):
        s = self.app.settings
        if s["hydration_enabled"] and now >= self.water_at:
            self.water_at = self.next_time(s["hydration_minutes"], s["hydration_on_clock"], now + 1)
            self.queue("water", WATER_LINES)
        if s["movement_enabled"] and now >= self.move_at:
            self.move_at = self.next_time(s["movement_minutes"], s["movement_on_clock"], now + 1)
            self.queue("move", MOVE_LINES)
        if s["todo_enabled"] and int(s["todo_nag_minutes"] or 0) > 0 and now >= self.nag_at:
            self.nag_at = now + int(s["todo_nag_minutes"]) * 60
            open_tasks = [t["text"] for t in self.app.todo.items if not t["done"]]
            if open_tasks and not self.app.pomo.focusing():
                task = random.choice(open_tasks)
                self.queue("todo_nag", NAG_LINES, task=task if len(task) <= 40 else task[:37] + "...")
        for item in list(self.pending):
            created, key, lines, fmt = item
            if now - created > 20 * 60:          # stale (e.g. a long fullscreen game) -- drop it
                self.pending.remove(item)
            elif self.app.announce(key, lines, **fmt):
                self.pending.remove(item)


# ---------------------------------------------------------------- productivity: pomodoro

class Badge:
    """Small draggable timer badge. Click: start / pause. Right-click: menu."""

    def __init__(self, app):
        self.app = app
        self.win = make_overlay(app.root, hidden=True)
        self.c = tk.Canvas(self.win, bg=KEY, bd=0, highlightthickness=0)
        self.c.pack()
        self.visible = False
        self.last = None
        self.size = (10, 10)
        self.font = ("Segoe UI", 11, "bold") if IS_WIN else ("TkDefaultFont", 11, "bold")
        self.drag = None
        s = app.settings
        p = app.primary
        self.x = s["badge_x"] if s["badge_x"] is not None else p[2] - 210
        self.y = s["badge_y"] if s["badge_y"] is not None else p[1] + 14
        self.c.bind("<ButtonPress-1>", self.on_press)
        self.c.bind("<B1-Motion>", self.on_motion)
        self.c.bind("<ButtonRelease-1>", self.on_release)
        self.c.bind("<Button-3>", lambda e: app.open_menu(e, None))

    def render(self, text, dot):
        if (text, dot) == self.last:
            return
        self.last = (text, dot)
        c = self.c
        c.delete("all")
        tid = c.create_text(0, 0, text=text, font=self.font, anchor="nw", fill=BUBBLE["text"])
        x1, y1, x2, y2 = c.bbox(tid)
        w, h = (x2 - x1) + 40, (y2 - y1) + 14
        c.create_rectangle(0, 0, w - 1, h - 1, fill=BUBBLE["edge"], outline="")
        c.create_rectangle(2, 2, w - 3, h - 3, fill=BUBBLE["fill"], outline="")
        c.create_rectangle(10, h // 2 - 5, 20, h // 2 + 5, fill=dot, outline=BUBBLE["edge"])
        c.coords(tid, 28, 7)
        c.tag_raise(tid)
        self.size = (w, h)
        c.configure(width=w, height=h)
        self.place()

    def place(self):
        self.win.geometry(f"{self.size[0]}x{self.size[1]}+{int(self.x)}+{int(self.y)}")

    def show(self, on):
        if on and not self.visible:
            self.place()
            overlay_show(self.win)
        elif not on and self.visible:
            overlay_hide(self.win)
        self.visible = on

    def on_press(self, e):
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def on_motion(self, e):
        if not self.drag:
            return
        sx, sy, ox, oy, moved = self.drag
        if moved or abs(e.x_root - sx) + abs(e.y_root - sy) > 4:
            self.drag = (sx, sy, ox, oy, True)
            self.x, self.y = ox + e.x_root - sx, oy + e.y_root - sy
            self.place()

    def on_release(self, e):
        if not self.drag:
            return
        moved = self.drag[4]
        self.drag = None
        if moved:
            self.app.settings["badge_x"], self.app.settings["badge_y"] = int(self.x), int(self.y)
            save_settings(self.app.settings)
        else:
            self.app.pomo.toggle()


class SnoozeTag:
    """While the pests are snoozing: a small "zzz" tag at the bottom of the main screen, where they usually are.
    Click it to wake them up early (right-click for the menu)."""

    def __init__(self, app):
        self.app = app
        self.win = make_overlay(app.root, hidden=True)
        self.c = tk.Canvas(self.win, bg=KEY, bd=0, highlightthickness=0, cursor="hand2")
        self.c.pack()
        self.visible = False
        self.last = None
        self.font = ("Segoe UI", 10, "bold") if IS_WIN else ("TkDefaultFont", 10, "bold")
        self.c.bind("<ButtonRelease-1>", lambda e: app.unsnooze())
        self.c.bind("<Button-3>", lambda e: app.open_menu(e, None))

    def update(self):
        if not self.visible:
            return
        left = max(0, int(self.app.snooze_until - time.time()))
        mins = (left + 59) // 60
        text = f"zzz  snoozing, {mins} min left  \u00b7  click to wake them"
        if text == self.last:
            return
        self.last = text
        c = self.c
        c.delete("all")
        tid = c.create_text(0, 0, text=text, font=self.font, anchor="nw", fill=BUBBLE["text"])
        x1, y1, x2, y2 = c.bbox(tid)
        w, h = (x2 - x1) + 24, (y2 - y1) + 12
        c.create_rectangle(0, 0, w, h, fill=BUBBLE["edge"], outline="")
        c.create_rectangle(2, 2, w - 2, h - 2, fill=BUBBLE["fill"], outline="")
        c.coords(tid, 12, 6)
        c.tag_raise(tid)
        c.configure(width=w, height=h)
        p = self.app.primary                    # bottom-right of the main screen, just above the taskbar
        self.win.geometry(f"{w}x{h}+{int(p[2] - w - 24)}+{int(p[3] - h - 12)}")

    def show(self, on):
        if on and not self.visible:
            self.visible = True
            self.last = None
            self.update()
            overlay_show(self.win)
            try:
                self.win.attributes("-topmost", True)    # easy to find, even over your windows
            except tk.TclError:
                pass
        elif not on and self.visible:
            self.visible = False
            overlay_hide(self.win)


class Pomodoro:
    LABELS = {"focus": "FOCUS", "short": "BREAK", "long": "LONG BREAK"}
    DOTS = {"focus": "#d9483b", "short": "#5aa04a", "long": "#3f8fd0", "idle": "#8a8590", "paused": "#e0a030"}

    def __init__(self, app):
        self.app = app
        self.phase = "idle"
        self.paused = False
        self.ends = 0.0
        self.left = 0.0
        self.count = 0
        self.badge = Badge(app)

    def minutes(self, phase):
        s = self.app.settings
        return max(1, int({"focus": s["pomo_work"], "short": s["pomo_short"], "long": s["pomo_long"]}[phase]))

    def focusing(self):
        return self.phase == "focus" and not self.paused

    def start(self, phase, announce=True):
        self.phase, self.paused = phase, False
        self.ends = time.time() + self.minutes(phase) * 60
        if announce:
            n = self.minutes(phase)
            if phase == "focus":
                self.app.announce("focus_start", FOCUS_LINES, seconds=6, n=n)
            elif phase == "long":
                self.app.announce("break_start", LONG_BREAK_LINES, n=n, c=self.count)
            else:
                self.app.announce("break_start", BREAK_LINES, n=n)

    def toggle(self):
        if self.phase == "idle":
            self.start("focus")
        elif self.paused:
            self.ends = time.time() + self.left
            self.paused = False
        else:
            self.left = max(0.0, self.ends - time.time())
            self.paused = True

    def skip(self):
        self.finish(skipped=True)

    def stop(self):
        self.phase, self.paused = "idle", False

    def remaining(self):
        if self.phase == "idle":
            return self.minutes("focus") * 60
        return self.left if self.paused else max(0.0, self.ends - time.time())

    def finish(self, skipped=False):
        s = self.app.settings
        if self.phase == "focus":
            if not skipped:
                self.count += 1
                self.app.earn_snack(reason="focus", n=2)
            nxt = "long" if self.count and self.count % max(1, int(s["pomo_long_every"])) == 0 and not skipped \
                else "short"
            if s["pomo_auto_breaks"]:
                self.start(nxt)
            else:
                self.phase = "idle"
                self.app.announce("break_start", ["pomodoro done! take a break, then click the timer"])
        else:
            if s["pomo_auto_focus"]:
                self.start("focus")
            else:
                self.phase = "idle"
                if not skipped:
                    self.app.announce("break_over", BREAK_OVER_LINES)

    def tick(self, now):
        s = self.app.settings
        if not s["pomodoro_enabled"] or self.app.quitting:
            self.badge.show(False)
            return
        if self.phase != "idle" and not self.paused and now >= self.ends:
            self.finish()
        show = s["pomo_badge"] and not self.app.covered(self.badge.x + 5, self.badge.y + 5)
        self.badge.show(show)
        if show:
            secs = int(math.ceil(self.remaining()))
            clock = f"{secs // 60:02d}:{secs % 60:02d}"
            if self.phase == "idle":
                self.badge.render(f"\u25b6 focus {clock}", self.DOTS["idle"])
            elif self.paused:
                self.badge.render(f"{self.LABELS[self.phase]} {clock}  (paused)", self.DOTS["paused"])
            else:
                self.badge.render(f"{self.LABELS[self.phase]} {clock}", self.DOTS[self.phase])


# ---------------------------------------------------------------- productivity: to-do list

class Todo:
    def __init__(self, app):
        self.app = app
        self.path = os.path.join(os.path.dirname(settings_path()), "todo.json")
        self.items = []
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = [i for i in json.load(f) if isinstance(i, dict) and "text" in i]
        except Exception:
            pass
        self.win = None

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.items, f, indent=2, ensure_ascii=False)
        except Exception as e:
            log_error(f"todo save: {e}")

    def open(self):
        self.app.den.open("tools")

    def refresh(self):
        self.app.den.refresh_todo()

    def set_done(self, idx, done):
        if 0 <= idx < len(self.items):
            self.items[idx]["done"] = done
            self.save()
            self.refresh()
            if done:
                self.app.earn_snack(reason="todo")
                task = self.items[idx]["text"]
                self.app.cheer(random.choice(DONE_LINES).format(task=task if len(task) <= 40 else task[:37] + "..."))

    def delete(self, idx):
        if 0 <= idx < len(self.items):
            self.items.pop(idx)
            self.save()
            self.refresh()

    def clear_done(self):
        self.items = [i for i in self.items if not i["done"]]
        self.save()
        self.refresh()

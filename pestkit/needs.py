"""Needs (hunger, thirst, energy, fondness), personalities, and snacks dropped on the desktop."""

import time
import tkinter as tk

from .core import (click_through, work_area_at)
from .sprites import (SpriteWindow)


PERSONALITIES = {
    "easygoing": ("Easygoing", "content with whatever comes along"),
    "greedy": ("Greedy", "gets hungry sooner and runs for snacks"),
    "sleepy": ("Sleepy", "tires quickly and naps a lot"),
    "chatty": ("Chatty", "has a lot to say"),
    "quiet": ("Quiet", "keeps to themself"),
    "adventurous": ("Adventurous", "wanders, explores, sleeps less"),
}
PERS_MULT = {"greedy": {"hunger": 1.4}, "sleepy": {"energy": 1.5, "sleep": 1.6},
             "chatty": {"talk": 1.8}, "quiet": {"talk": 0.4},
             "adventurous": {"wander": 1.5, "travel": 1.6, "sleep": 0.7}}
DEFAULT_PERSONALITY = {"jimothy": "greedy", "raccoon": "adventurous", "possum": "sleepy", "rat": "chatty",
                       "cat": "quiet", "crow": "chatty", "magpie": "adventurous", "seagull": "greedy"}
DISLIKES = {"cat": {"apple", "berries", "bread", "juice"}}
STARTER_SNACKS = {"pizza": 2, "cookie": 2, "fish": 1, "peanut": 3, "water": 2, "apple": 1, "cheese": 1,
                  "fries": 1, "bread": 2, "berries": 1, "juice": 1}
SNACK_CAP = 20
# how fast needs build up, per second (hunger and thirst go up; energy goes down while awake)
HUNGER_RATE, THIRST_RATE, TIRE_RATE, REST_RATE = 1 / 14400, 1 / 10800, 1 / 10800, 1 / 1500
NEED_LINES = {
    "hungry": ["I'm peckish...", "*stomach rumbles*", "is it snack time? it feels like snack time.",
               "the trash is looking tasty", "I could eat. I can always eat."],
    "starving": ["I'm STARVING.", "food. please. anything.", "*stares at you meaningfully*", "feed meeee"],
    "thirsty": ["so thirsty...", "is there a puddle anywhere?", "*licks lips*"],
    "tired": ["*yawns*", "so sleepy...", "nap. need nap."],
    "food": ["FOOD!", "snack!!", "ooh, is that for me?", "mine!", "*sniff sniff* ...!"],
    "nom": ["nom nom", "*munch munch*", "nom", "*crunch*", "*slurp*"],
    "fav": ["MY FAVOURITE!", "you remembered!!", "best. day. ever.", "*happy wiggle*"],
    "full": ["*satisfied burp*", "that hit the spot", "thank you!", "*content sigh*"],
    "refuse": ["*sniffs* ...no.", "absolutely not.", "I don't eat that.", "*turns up nose*"],
    "found": ["found a {item} in the trash! stashing it in the Den.", "ooh, a {item}! saving it for later."],
}


class Snack:
    """A snack dropped on the desktop: falls to the taskbar, waits to be eaten (three bites), then is gone."""

    def __init__(self, app, item, x_root, y_root):
        self.app, self.item = app, item
        self.s = app.item_sprites
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)
        self.area = work_area_at(app.root, x_root, y_root)
        self.w, self.h = self.s.w, self.s.h
        self.x = min(max(x_root - self.w / 2, self.area[0]), self.area[2] - self.w)
        self.y = min(y_root - self.h / 2, self.ground())
        self.vy = 0.0
        self.bites = 0
        self.claimed = None
        self.claimed_at = 0.0
        self.born = time.monotonic()
        self.gone = False
        self.win.show(self.s.get(f"{item}_0", "r"))
        self.win.move(self.x, self.y)
        click_through(self.win.win)

    def ground(self):
        return self.area[3] - self.h + self.s.scale

    def landed(self):
        return self.y >= self.ground() - 0.5

    def cx(self):
        return self.x + self.w / 2

    def update(self, dt):
        if self.gone:
            return
        if not self.landed():
            self.vy += 2600 * dt
            self.y = min(self.y + self.vy * dt, self.ground())
        if self.claimed is not None:
            c = self.claimed
            if c.departing or c.hidden or c not in self.app.critters.values() or \
                    (c.state not in ("walk", "fly", "eat") and time.monotonic() - self.claimed_at > 2):
                self.claimed = None
        if time.monotonic() - self.born > 30 * 60 and self.claimed is None:
            self.remove()                         # nobody wanted it; it quietly goes off
            return
        self.win.move(self.x, self.y)

    def bite(self):
        self.bites += 1
        if self.bites >= 3:
            self.remove()
            return True
        self.win.show(self.s.get(f"{self.item}_{self.bites}", "r"))
        return False

    def remove(self):
        self.gone = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self in self.app.snacks:
            self.app.snacks.remove(self)

    def rescale(self):
        self.s = self.app.item_sprites
        self.w, self.h = self.s.w, self.s.h
        self.win.resize(self.w, self.h)
        self.win.show(self.s.get(f"{self.item}_{min(self.bites, 2)}", "r"))
        self.y = self.ground()

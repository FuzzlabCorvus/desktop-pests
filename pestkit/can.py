"""The shared trash can (dumpster / wheelie bin)."""

import time
import tkinter as tk

from .core import (FEET_ROW, save_settings, work_area_at)
from .sprites import (Anim, SpriteWindow, Sprites)


class TrashCan:
    def __init__(self, app):
        self.app = app
        self.s = Sprites("_trashcan", app.scale, app.settings["style"])
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)      # resized per container in fit_window()
        self.anim = Anim(self.s)
        self.kind = app.settings.get("container", "can")
        if self.kind not in self.containers():
            self.kind = "can"
        self.anim.play(f"{self.kind}_idle")
        self.fit_window()
        self.occ_anim = None
        self.fire_until = 0.0       # dumpster fire
        self.smoke_until = 0.0
        self.x = 0.0
        self.y = 0.0
        self.occupant = None        # critter inside the can
        self.mode = None            # None | "dig" | "hide"
        self.percher = None         # bird standing on the lid
        self.rattle_until = 0.0
        self.drag = None
        self.area = app.area
        self.bind_events()

    def bind_events(self):
        app = self.app
        lbl = self.win.label
        lbl.bind("<ButtonPress-1>", self.on_press)
        lbl.bind("<B1-Motion>", self.on_motion)
        lbl.bind("<ButtonRelease-1>", self.on_release)
        lbl.bind("<Button-3>", lambda e: app.open_menu(e, self.occupant or self.percher or app.any_critter()))

    def rebuild_window(self):
        """A fresh window (e.g. after Explorer restarted and took the behind-the-icons one with it)."""
        old = self.win
        try:
            old.win.destroy()
        except tk.TclError:
            pass
        self.win = SpriteWindow(self.app.root, self.s.w, self.s.h)
        self.fit_window()
        self.bind_events()
        self.win.img = None

    def rescale(self):
        cx = self.cx()
        self.s.load(self.app.scale, self.app.settings["style"])
        self.fit_window()
        self.x = cx - self.win.w / 2
        if self.occ_anim:
            self.win.img = None
        self.ground()

    def fit_window(self):
        """The dumpster is bigger than the other containers, so the window is sized per container."""
        fw, fh = self.containers().get(self.kind, {}).get("frame_size") or self.s.meta["frame_size"]
        self.win.resize(fw * self.s.scale, fh * self.s.scale)

    def cx(self):
        return self.x + self.win.w / 2

    def spot_for(self, critter):
        """Window x that centres a critter on the container."""
        return self.cx() - critter.w / 2

    def place_default(self, saved_x):
        a = self.app.area
        x = saved_x if saved_x is not None else a[2] - self.win.w - 160
        self.x = min(max(x, a[0]), a[2] - self.win.w)
        self.ground()

    def ground(self):
        self.area = work_area_at(self.app.root, self.x + self.win.w / 2, self.y + self.win.h / 2)
        self.y = self.area[3] - self.win.h + self.s.scale
        self.x = min(max(self.x, self.area[0]), self.area[2] - self.win.w)

    def containers(self):
        """{"can": {...}, "dumpster": {...}, "bin": {...}} from pets/_trashcan/pet.json."""
        return self.s.meta.get("containers") or {"can": {"name": "Trash can", "perch_row": 7}}

    def perch_y(self, critter_scale):
        """Window y for a bird whose feet should stand on the lid (or its handle)."""
        row = self.containers().get(self.kind, {}).get("perch_row", self.s.meta.get("perch_row", 7))
        return self.y + row * self.s.scale - FEET_ROW * critter_scale

    # ---- which container, and setting it on fire
    def can_burn(self):
        return bool(self.containers().get(self.kind, {}).get("fire"))

    def burning(self):
        return time.monotonic() < self.fire_until

    def smoking(self):
        return time.monotonic() < self.smoke_until

    def set_kind(self, kind):
        if kind not in self.containers() or kind == self.kind:
            return
        self.fire_until = self.smoke_until = 0.0
        if self.occupant:
            self.occupant.evict()
        if self.percher:
            self.percher.evict()
        cx = self.cx()
        self.kind = kind
        self.fit_window()
        self.x = cx - self.win.w / 2
        self.ground()
        self.win.img = None
        self.rattle(0.4)

    def start_fire(self, seconds=22):
        if not self.can_burn() or not self.visible:
            return
        if self.occupant:
            self.occupant.emerge(self.occupant.line("fire", "FIRE!!"))
        if self.percher:
            self.percher.leave_perch()
        self.fire_until = time.monotonic() + seconds
        self.smoke_until = self.fire_until + 6
        self.app.fire_alarm()

    def put_out(self, quiet=False):
        if self.burning():
            self.fire_until = time.monotonic()
            self.smoke_until = self.fire_until + (0 if quiet else 5)

    @property
    def visible(self):
        return self.app.settings["show_can"]

    def free(self):
        return self.visible and self.occupant is None and self.percher is None and not self.burning()

    def occupy(self, critter, mode):
        self.occupant, self.mode = critter, mode
        self.occ_anim = Anim(critter.s)
        name = f"{self.kind}_{'dig' if mode == 'dig' else 'peek'}"
        if name not in critter.s.anims:        # a pest drawn before this container existed
            name = "can_dig" if mode == "dig" else "can_peek"
        self.occ_anim.play(name)

    def vacate(self):
        self.occupant, self.mode, self.occ_anim = None, None, None

    def rattle(self, seconds=0.5):
        self.rattle_until = time.monotonic() + seconds

    def update(self, dt):
        if not self.visible or self.app.covered(self.x + self.win.w / 2, self.y + self.win.h / 2):
            self.win.hide()
            return
        self.win.unhide()
        k = self.kind
        if self.burning() and self.can_burn() and "dumpster_fire" in self.s.anims:
            self.anim.play("dumpster_fire")
            self.anim.step(dt)
            img = self.anim.image("r")
        elif self.smoking() and self.can_burn() and "dumpster_smoke" in self.s.anims and not self.occupant:
            self.anim.play("dumpster_smoke")
            self.anim.step(dt)
            img = self.anim.image("r")
        elif self.occupant and self.occ_anim:
            self.occ_anim.step(dt)
            img = self.occ_anim.image("r")
        else:
            self.anim.play(f"{k}_rattle" if time.monotonic() < self.rattle_until else f"{k}_idle")
            self.anim.step(dt)
            img = self.anim.image("r")
        self.win.show(img)
        self.win.move(self.x, self.y)

    # dragging the can around
    def on_press(self, e):
        self.drag = (e.x_root, e.y_root, self.x, self.y, False)

    def on_motion(self, e):
        if not self.drag:
            return
        sx, sy, ox, oy, moved = self.drag
        if moved or abs(e.x_root - sx) + abs(e.y_root - sy) > 5:
            self.drag = (sx, sy, ox, oy, True)
            self.x = ox + e.x_root - sx
            self.y = oy + e.y_root - sy

    def on_release(self, e):
        if not self.drag:
            return
        moved = self.drag[4]
        self.drag = None
        if moved:
            self.ground()
            self.app.settings["can_x"] = int(self.x)
            save_settings(self.app.settings)
        else:
            self.rattle()
        if self.occupant:
            self.occupant.evict()
        if self.percher:
            self.percher.evict()

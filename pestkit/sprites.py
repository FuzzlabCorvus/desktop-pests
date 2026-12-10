"""Sprite sheets, animation, sprite windows and speech bubbles."""

import json
import os
import time
import tkinter as tk

from .theme import (BUBBLE)
from .core import (IS_WIN, KEY, PREFS, make_overlay, overlay_hide, overlay_show, pest_dir)
if IS_WIN:
    import ctypes
    from ctypes import wintypes
    from .core import (_user32)


class Sprites:
    """Frames for one pest (or the trash can) in the chosen art style.

    Pixel art is one small PNG per frame, scaled up with crisp nearest-neighbour zoom.
    Other styles (pets/<pest>/styles/<style>/) are pre-rendered at several sizes; the nearest size
    is used as-is. Any frame a style doesn't have falls back to the pixel-art frame."""

    def __init__(self, folder, scale, style="pixel"):
        self.dir = pest_dir(folder)
        with open(os.path.join(self.dir, "pet.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        self.anims = self.meta["animations"]
        self.style = style
        self.load(scale)

    def load(self, scale, style=None):
        if style is not None:
            self.style = style
        self.sdir, scales = None, None
        # a style folder for the chosen style, or "_all" (a picture pet: the same frames in every style)
        for st in ([self.style] if self.style != "pixel" else []) + ["_all"]:
            sd = os.path.join(self.dir, "styles", st)
            try:
                with open(os.path.join(sd, "style.json"), encoding="utf-8") as f:
                    scales = json.load(f).get("scales") or None
                self.sdir = sd if scales else None
            except (OSError, ValueError):
                self.sdir = None
            if self.sdir:
                break
        zoom = 1
        if self.sdir:
            divisors = [v for v in scales if scale % v == 0 and scale // v <= 3]
            if scale not in scales and divisors:
                src = max(divisors)                     # e.g. scale 6 = the scale-3 frames zoomed 2x
                zoom, scale = scale // src, scale
            else:
                src = min(scales, key=lambda v: (abs(v - scale), -v))
                scale = src
        self.scale = scale
        fw, fh = self.meta["frame_size"]
        self.w, self.h = fw * scale, fh * scale
        self.images = {}
        for anim in self.anims.values():
            for name in anim["frames"]:
                for d in "rl":
                    if (name, d) in self.images:
                        continue
                    styled = os.path.join(self.sdir, "frames", str(scale // zoom), f"{name}_{d}.png") \
                        if self.sdir else None
                    if styled and os.path.exists(styled):
                        img = tk.PhotoImage(file=styled)
                        self.images[(name, d)] = img.zoom(zoom) if zoom > 1 else img
                    elif styled and d == "l" and (name, "r") in self.images and \
                            os.path.exists(styled[:-6] + "_r.png"):
                        self.images[(name, d)] = self.images[(name, "r")]    # one-way frames (containers)
                    else:
                        base = tk.PhotoImage(file=os.path.join(self.dir, "frames", f"{name}_{d}.png"))
                        self.images[(name, d)] = base.zoom(scale) if scale > 1 else base

    def get(self, name, facing):
        return self.images[(name, facing)]

    @staticmethod
    def species_name(pid):
        try:
            with open(os.path.join(pest_dir(pid), "pet.json"), encoding="utf-8") as f:
                return json.load(f).get("name", pid.title())
        except (OSError, ValueError):
            return pid.title()


class Anim:
    def __init__(self, sprites):
        self.s = sprites
        self.name = None
        self.i = 0
        self.t = 0.0

    def play(self, name, restart=False):
        if name != self.name or restart:
            self.name, self.i, self.t = name, 0, 0.0

    def step(self, dt):
        a = self.s.anims[self.name]
        self.t += dt
        per = 1.0 / a["fps"]
        while self.t >= per:
            self.t -= per
            self.i = (self.i + 1) % len(a["frames"])

    def image(self, facing):
        a = self.s.anims[self.name]
        return self.s.get(a["frames"][self.i % len(a["frames"])], facing)


# ---------------------------------------------------------------- windows

if IS_WIN:
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, wintypes.UINT]
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]


class SpriteWindow:
    def __init__(self, root, w, h):
        self.win = make_overlay(root)
        self.label = tk.Label(self.win, bg=KEY, bd=0, padx=0, pady=0, highlightthickness=0)
        self.label.pack()
        self.w, self.h = w, h
        self.img = None
        self.geo = None
        self.ticks = 0
        self.visible = True
        self.offset = (0, 0)          # set when tucked behind the desktop icons (child windows use parent coords)

    def resize(self, w, h):
        self.w, self.h = w, h
        self.geo = None
        self.img = None

    def show(self, img):
        if img is not self.img:
            self.label.configure(image=img)
            self.img = img

    def move(self, x, y):
        geo = f"{self.w}x{self.h}+{int(round(x - self.offset[0]))}+{int(round(y - self.offset[1]))}"
        self.ticks += 1
        if geo != self.geo or self.ticks % 20 == 0:   # re-assert now and then; some WMs drop the first one
            self.win.geometry(geo)
            self.geo = geo

    def hide(self):
        if self.visible:
            overlay_hide(self.win)
            self.visible = False

    def unhide(self):
        if not self.visible:
            overlay_show(self.win)
            self.visible = True

    def destroy(self):
        self.win.destroy()


class Bubble:
    """Pixel-style speech bubble that floats above whoever is talking."""

    def __init__(self, root, owner=None):
        self.win = make_overlay(root, hidden=True)
        self.owner = owner              # the pest's SpriteWindow: with always-on-top off, the bubble sits beside it
        self.c = tk.Canvas(self.win, bg=KEY, bd=0, highlightthickness=0)
        self.c.pack()
        self.shown = False
        self.until = 0.0
        self.size = (0, 0)
        self.font = ("Segoe UI", 10, "bold") if IS_WIN else ("TkDefaultFont", 10, "bold")
        self.on_dismiss = None
        self.c.bind("<Button-1>", lambda e: self.dismiss())

    def dismiss(self):
        self.hush()
        cb, self.on_dismiss = self.on_dismiss, None
        if cb:
            cb()

    def say(self, text, seconds=3.0):
        c = self.c
        c.delete("all")
        tid = c.create_text(0, 0, text=text, font=self.font, anchor="nw", width=240, fill=BUBBLE["text"])
        x1, y1, x2, y2 = c.bbox(tid)
        pad, k, tail = 9, 4, 8
        w, h = (x2 - x1) + 2 * pad, (y2 - y1) + 2 * pad
        pts = [k, 0, w - k, 0, w - k, 2, w - 2, 2, w - 2, k, w, k, w, h - k, w - 2, h - k, w - 2, h - 2,
               w - k, h - 2, w - k, h, k, h, k, h - 2, 2, h - 2, 2, h - k, 0, h - k, 0, k, 2, k, 2, 2, k, 2]
        c.create_polygon(pts, fill=BUBBLE["edge"], outline="")
        c.create_rectangle(2, 2, w - 3, h - 3, fill=BUBBLE["fill"], outline="")
        mx = w // 2
        c.create_polygon(mx - 7, h - 3, mx + 7, h - 3, mx, h + tail - 1, fill=BUBBLE["edge"], outline="")
        c.create_polygon(mx - 4, h - 3, mx + 4, h - 3, mx, h + tail - 5, fill=BUBBLE["fill"], outline="")
        c.coords(tid, pad, pad)
        c.tag_raise(tid)
        self.size = (w + 1, h + tail + 1)
        c.configure(width=self.size[0], height=self.size[1])
        self.until = time.monotonic() + seconds
        if not self.shown or PREFS["topmost"]:
            overlay_show(self.win, beside=self.owner.win if self.owner else None)
            self.shown = True

    def follow(self, cx, top, area):
        if not self.until:
            return
        if time.monotonic() > self.until:
            self.hush()
            return
        w, h = self.size
        x = min(max(cx - w // 2, area[0] + 2), area[2] - w - 2)
        y = max(top - h, area[1])
        self.win.geometry(f"{w}x{h}+{int(x)}+{int(y)}")

    def hush(self):
        self.until = 0.0
        if self.shown:
            overlay_hide(self.win)
            self.shown = False

    def destroy(self):
        self.win.destroy()

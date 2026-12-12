"""
Procedural pixel-art generator for the Desktop Pests:
  jimothy  - the short-spined Seattle raccoon (round, no neck, stub tail, long legs)
  raccoon  - a regular trash panda with a long ringed tail
  possum   - Virginia opossum: pale face, pink nose, naked tail, plays dead
  crow     - struts, hops, flies, steals shiny things
  _trashcan - the shared trash can

Run:  python tools/make_pests.py                 (all pests; needs Pillow: pip install pillow)
      python tools/make_pests.py rat cat         (only these -- leaves hand-made art elsewhere alone)
The app itself needs nothing but Python + Tkinter.

Every frame is a 40x32 grid, auto-outlined, saved at 1x as <name>_r.png plus a
mirrored <name>_l.png. Critters stand with their feet on row 29.
"""
import json
import math
import os
import random
import sys
from PIL import Image

W, H = 40, 32
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets")

PAL = {
    "K": (35, 31, 38),      # outline
    # raccoons
    "G": (139, 133, 142), "H": (171, 165, 172), "L": (204, 198, 196),
    "D": (78, 72, 82), "F": (58, 53, 62), "M": (26, 23, 29),
    "W": (240, 235, 226), "E": (255, 255, 255), "N": (15, 12, 16), "P": (214, 150, 156),
    # possum
    "O": (196, 192, 186), "o": (138, 134, 134), "U": (70, 64, 68), "T": (226, 176, 172), "t": (190, 140, 140),
    # crow
    "B": (30, 30, 38), "b": (66, 72, 98), "w": (46, 48, 64), "k": (96, 94, 104), "g": (72, 70, 76),
    # trash can + loot
    "C": (122, 136, 148), "c": (166, 180, 191), "R": (86, 98, 110), "r": (64, 72, 82),
    "Y": (236, 201, 75), "y": (180, 140, 40), "A": (200, 64, 58), "S": (110, 160, 90), "Q": (226, 222, 210),
    # magpie / seagull
    "u": (70, 104, 182), "v": (58, 136, 118), "m": (150, 160, 174),
    # rat
    "X": (124, 108, 98), "x": (86, 74, 68), "Z": (176, 164, 150),
    # stray cat (ginger tabby)
    "J": (214, 128, 60), "j": (156, 84, 38), "h": (242, 216, 172), "V": (132, 204, 88),
    # dumpster (green steel, black plastic lid), wheelie bin (grey-blue plastic), fire, smoke
    "d": (58, 102, 72), "e": (36, 66, 48), "f": (98, 146, 104), "i": (38, 38, 44), "l": (78, 80, 90),
    "n": (50, 84, 142), "p": (34, 58, 102), "q": (104, 142, 204),
    "a": (255, 226, 96), "s": (250, 146, 40), "z": (206, 62, 30), "I": (128, 124, 128),
}


class Pix:
    def __init__(self, w=None, h=None):
        self.p = {}
        self.w, self.h = w or W, h or H

    def set(self, x, y, c):
        x, y = int(round(x)) if isinstance(x, float) else x, int(round(y)) if isinstance(y, float) else y
        if 0 <= x < self.w and 0 <= y < self.h and c:
            self.p[(x, y)] = c

    def get(self, x, y):
        return self.p.get((int(x), int(y)))

    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                dx = (x + 0.5 - cx) / rx
                dy = (y + 0.5 - cy) / ry
                if dx * dx + dy * dy <= 1.0:
                    self.set(x, y, color(dx, dy, x, y) if callable(color) else color)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.set(x, y, c)

    def line(self, x0, y0, x1, y1, c, width=2):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(int(math.ceil(steps)) + 1):
            t = i / math.ceil(steps)
            x = round(x0 + (x1 - x0) * t)
            y = round(y0 + (y1 - y0) * t)
            for w in range(width):
                self.set(x + w, y, c)

    def poly(self, pts, c):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)) - 1, int(max(ys)) + 2):
            for x in range(int(min(xs)) - 1, int(max(xs)) + 2):
                px, py, inside = x + 0.5, y + 0.5, False
                j = len(pts) - 1
                for i in range(len(pts)):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
                        inside = not inside
                    j = i
                if inside:
                    self.set(x, y, c)

    def only_on(self, x, y, c, allowed):
        if self.get(x, y) in allowed:
            self.set(x, y, c)

    def shift(self, dx, dy):
        self.p = {(x + dx, y + dy): c for (x, y), c in self.p.items()
                  if 0 <= x + dx < self.w and 0 <= y + dy < self.h}

    def outline(self, c="K"):
        add = [(x, y) for y in range(self.h) for x in range(self.w) if (x, y) not in self.p and any(
            n in self.p for n in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))]
        for xy in add:
            self.p[xy] = c
        return self

    def image(self):
        img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        for (x, y), c in self.p.items():
            img.putpixel((x, y), PAL[c] + (255,))
        return img


def draw_item(c, item, x, y):
    if item == "banana":
        for i, (dx, dy) in enumerate(((0, 2), (1, 3), (2, 3), (3, 2), (4, 1), (4, 0))):
            c.set(x + dx, y + dy, "Y" if i % 3 else "y")
    elif item == "apple":
        c.rect(x, y + 1, x + 2, y + 3, "A")
        c.set(x + 1, y, "S")
    elif item == "paper":
        c.rect(x, y, x + 3, y + 3, "Q")
        c.set(x + 1, y + 1, "R")
        c.set(x + 2, y + 2, "R")
    elif item == "chip":
        c.rect(x, y, x + 2, y + 1, "Y")
        c.set(x + 1, y + 2, "y")
    elif item == "cheese":
        c.poly([(x, y + 3), (x + 4, y + 3), (x + 4, y), ], "Y")
        c.set(x + 3, y + 2, "y")
    elif item == "fishbone":
        c.rect(x, y + 1, x + 4, y + 1, "Q")
        for k in (1, 3):
            c.set(x + k, y, "Q")
            c.set(x + k, y + 2, "Q")
        c.set(x + 5, y + 1, "Q")
    elif item == "shiny":
        c.rect(x, y, x + 1, y + 1, "Y")
        c.set(x + 1, y, "E")


# =========================================================================== trash can

def can_body(c, ox=0, lid=True, banana=True):
    c.rect(11 + ox, 14, 28 + ox, 30, "C")
    c.rect(12 + ox, 15, 13 + ox, 28, "c")
    for rx in (16, 20, 24):
        c.rect(rx + ox, 16, rx + ox, 28, "R")
    c.rect(27 + ox, 15, 28 + ox, 29, "R")
    c.rect(10 + ox, 13, 29 + ox, 14, "c")
    c.rect(11 + ox, 29, 28 + ox, 30, "r")
    if lid:
        c.rect(9 + ox, 11, 30 + ox, 12, "C")
        c.rect(11 + ox, 10, 28 + ox, 10, "c")
        c.rect(17 + ox, 8, 22 + ox, 8, "R")
        c.set(17 + ox, 9, "R")
        c.set(22 + ox, 9, "R")
    if banana:
        c.rect(11 + ox, 13, 12 + ox, 13, "Y")
        c.set(10 + ox, 14, "Y")
        c.set(10 + ox, 15, "y")
        c.set(11 + ox, 16, "y")


def can_idle(rattle=0):
    c = Pix()
    can_body(c, ox=rattle)
    return c.outline()


DEBRIS = [[("paper", 4, 3), ("banana", 30, 6)], [("apple", 31, 1), ("paper", 3, 7)],
          [("banana", 2, 2), ("apple", 32, 8)], [("paper", 33, 3), ("apple", 3, 4)]]


def can_dig(frame, rump):
    """Lid knocked off, something's rump sticking out of the can, trash flying."""
    c = Pix()
    ox = (0, 1, 0, -1)[frame]
    c.rect(5, 17, 7, 30, "C")
    c.rect(6, 18, 6, 29, "c")
    c.rect(4, 21, 4, 25, "R")
    can_body(c, ox=ox, lid=False, banana=False)
    c.rect(12 + ox, 13, 27 + ox, 13, "M")
    rump(c, ox, frame)
    for name, x, y in DEBRIS[frame]:
        draw_item(c, name, x, y)
    return c.outline()


def can_peek(eyes, face):
    """Hiding in the can: lid propped up, a face glinting in the dark."""
    c = Pix()
    can_body(c, lid=False, banana=True)
    c.rect(11, 10, 28, 12, "M")
    c.rect(9, 7, 30, 8, "C")
    c.rect(11, 6, 28, 6, "c")
    c.rect(17, 4, 22, 4, "R")
    c.set(17, 5, "R")
    c.set(22, 5, "R")
    face(c, eyes)
    return c.outline()


def raccoon_face_in_dark(c, eyes):
    e = eyes or 0
    c.rect(13, 9, 14, 9, "D")
    c.rect(15 + e, 10, 24 + e, 10, "W")
    if eyes is not None:
        for ex in (16, 22):
            c.set(ex + e, 11, "E")
            c.set(ex + e + 1, 11, "E")


def possum_face_in_dark(c, eyes):
    e = eyes or 0
    c.rect(13, 9, 14, 9, "T")
    c.rect(16 + e, 10, 23 + e, 12, "W")
    c.rect(18 + e, 12, 21 + e, 12, "W")
    c.rect(19 + e, 12, 20 + e, 12, "P")
    if eyes is not None:
        c.set(17 + e, 11, "M")
        c.set(22 + e, 11, "M")
    else:
        c.set(17 + e, 11, "o")
        c.set(22 + e, 11, "o")


# =========================================================================== dumpster & wheelie bin

def dumpster_body(c, ox=0, lid="closed"):
    """Front view, 32 wide. lid: closed | open (flipped back) | raised (propped up at the front)."""
    if lid == "open":                          # lid flipped back, standing up behind
        c.poly([(5 + ox, 14), (35 + ox, 14), (34 + ox, 6), (6 + ox, 6)], "i")
        for x in (10, 16, 22, 28):
            c.line(x + ox, 7, x + ox, 13, "l", 1)
        c.rect(5 + ox, 13, 34 + ox, 14, "M")
    elif lid == "raised":
        c.rect(5 + ox, 11, 34 + ox, 14, "M")
        c.poly([(4 + ox, 11), (36 + ox, 11), (35 + ox, 9), (5 + ox, 9)], "i")
        c.rect(6 + ox, 9, 34 + ox, 9, "l")
    c.rect(4 + ox, 15, 35 + ox, 29, "d")         # body
    c.rect(4 + ox, 15, 35 + ox, 15, "f")         # rim
    for x in (9, 15, 24, 30):
        c.rect(x + ox, 17, x + ox, 27, "e")      # ribs
    c.rect(5 + ox, 17, 6 + ox, 27, "f")
    c.rect(4 + ox, 28, 35 + ox, 29, "e")
    c.rect(2 + ox, 18, 3 + ox, 20, "e")          # lifting sleeves
    c.rect(36 + ox, 18, 37 + ox, 20, "e")
    c.rect(17 + ox, 19, 22 + ox, 21, "W")        # a scuffed sticker
    c.rect(18 + ox, 20, 21 + ox, 20, "e")
    c.set(12 + ox, 22, "j")                      # rust spots
    c.set(27 + ox, 24, "j")
    c.set(28 + ox, 24, "j")
    for wx in (7, 32):
        c.ellipse(wx + ox, 29.6, 1.4, 1.2, "M")
    if lid == "closed":
        c.poly([(4 + ox, 15), (36 + ox, 15), (35 + ox, 12.5), (5 + ox, 12.5)], "i")
        c.rect(6 + ox, 12, 34 + ox, 12, "l")
        c.rect(5 + ox, 14, 35 + ox, 14, "l")


def bin_body(c, ox=0, lid="closed"):
    """Wheelie bin, front view. lid: closed | open | raised."""
    if lid == "open":
        c.poly([(12 + ox, 12.5), (28 + ox, 12.5), (27 + ox, 4), (13 + ox, 4)], "p")
        c.rect(13 + ox, 5, 27 + ox, 5, "q")
        c.rect(12 + ox, 12, 27 + ox, 12, "M")
    elif lid == "raised":
        c.rect(12 + ox, 9, 27 + ox, 12, "M")
        c.poly([(11 + ox, 9), (29 + ox, 9), (28 + ox, 7), (12 + ox, 7)], "p")
        c.rect(12 + ox, 7, 27 + ox, 7, "q")
    c.poly([(12 + ox, 13), (28 + ox, 13), (27 + ox, 28.5), (13 + ox, 28.5)], "n")
    c.rect(14 + ox, 14, 15 + ox, 27, "q")
    c.rect(25 + ox, 14, 26 + ox, 27, "p")
    c.rect(13 + ox, 17, 26 + ox, 17, "p")        # groove
    c.poly([(19.5 + ox, 20), (21.5 + ox, 23), (17.5 + ox, 23)], "Y")     # recycling triangle
    c.set(19 + ox, 22, "n")
    c.rect(15 + ox, 28, 24 + ox, 29, "p")        # foot
    for wx in (27.5,):                           # one wheel, at the back (the bin is seen a little from the side)
        c.ellipse(wx + ox, 28.6, 1.6, 1.6, "M")
        c.set(int(wx + ox), 28, "l")
    if lid == "closed":
        c.rect(13 + ox, 9, 26 + ox, 9, "M")      # handle bar behind the lid
        c.rect(11 + ox, 10, 28 + ox, 11, "p")
        c.rect(11 + ox, 12, 28 + ox, 12, "n")
        c.rect(12 + ox, 10, 27 + ox, 10, "q")


BIG = 1.75                     # the dumpster is drawn 75% bigger than the classic can...
BIG_W, BIG_H = 70, 56
BIN_K = 2.0                    # ...and the wheelie bin twice as big
BIN_W, BIN_H = 80, 64
BIG_SIZES = {"dumpster": (BIG, BIG_W, BIG_H), "bin": (BIN_K, BIN_W, BIN_H)}
# where a normal-size pest's 40x32 layer goes inside each big frame: (dx, dy) for digging and for peeking
BIG_DIG = {"dumpster": (15, 10), "bin": (20, 12)}
BIG_PEEK = {"dumpster": (15, 12), "bin": (20, 10)}
# the opening a peeking face shows through, in 40x32 design coordinates: x0, x1 (exclusive), y0, y1 (exclusive)
BIG_GAP = {"dumpster": (5, 35, 11, 15), "bin": (12, 28, 9, 13)}


class Scaled:
    """Draws a design made for the 40x32 grid k times bigger into a bigger Pix, centred and on the same ground line."""

    def __init__(self, pix, k=BIG):
        self.pix = pix
        self.k = k

    def X(self, x):
        return self.pix.w / 2 + (x - 20) * self.k

    def Y(self, y):
        return self.pix.h - 1 + (y - 31) * self.k

    def rect(self, x0, y0, x1, y1, c):
        self.pix.rect(round(self.X(x0)), round(self.Y(y0)), round(self.X(x1 + 1)) - 1, round(self.Y(y1 + 1)) - 1, c)

    def set(self, x, y, c):
        self.rect(x, y, x, y, c)

    def poly(self, pts, c):
        self.pix.poly([(self.X(x), self.Y(y)) for x, y in pts], c)

    def ellipse(self, cx, cy, rx, ry, color):
        self.pix.ellipse(self.X(cx), self.Y(cy), rx * self.k, ry * self.k, color)

    def line(self, x0, y0, x1, y1, c, width=2):
        self.pix.line(self.X(x0), self.Y(y0), self.X(x1), self.Y(y1), c, max(1, round(width * self.k)))


def big_pix(kind="dumpster"):
    k, w, h = BIG_SIZES[kind]
    return Pix(w, h)


BODIES = {"dumpster": dumpster_body, "bin": bin_body}


def paste(dst, src, dx, dy, clip=None):
    """Copy a (normal-size) layer into a bigger Pix at an offset, optionally only inside (x0, x1, y0, y1)."""
    for (x, y), col in src.p.items():
        nx, ny = x + dx, y + dy
        if clip is None or (clip[0] <= nx <= clip[1] and clip[2] <= ny <= clip[3]):
            dst.set(nx, ny, col)


def container_idle(kind, rattle=0):
    c = big_pix(kind)
    BODIES[kind](Scaled(c, BIG_SIZES[kind][0]), ox=rattle)
    return c.outline()


def dumpster_fire(frame):
    """The lid is thrown back and the dumpster is ablaze."""
    big = big_pix()
    c = Scaled(big)
    dumpster_body(c, lid="open")
    rnd = [(0.6, 1.0, 0.7, 0.9, 0.5, 0.8, 1.0, 0.6, 0.85), (0.9, 0.6, 1.0, 0.7, 0.85, 0.5, 0.8, 1.0, 0.6),
           (0.7, 0.85, 0.6, 1.0, 0.7, 0.9, 0.6, 0.8, 1.0), (1.0, 0.7, 0.85, 0.6, 1.0, 0.7, 0.9, 0.7, 0.75)][frame]
    for k, h in enumerate(rnd):
        x = 7 + k * 3.2
        top = 14 - 10 * h
        sway = (1 if (k + frame) % 2 else -1)
        c.poly([(x - 2, 14.5), (x + sway, top), (x + 2, 14.5)], "z")
        c.poly([(x - 1.3, 14.5), (x + sway * 0.6, top + 2.5), (x + 1.3, 14.5)], "s")
        c.poly([(x - 0.6, 14.5), (x + sway * 0.3, top + 5), (x + 0.6, 14.5)], "a")
    for (x, y) in ((9, 2), (19, 1), (30, 3), (14, 0), (25, 1))[frame % 2::2]:
        c.set(x + frame, y, "a")
    for (x, y) in ((12, 3), (23, 2), (31, 1)):
        c.set(x - frame, y, "I")
    c.rect(4, 15, 35, 15, "s")                   # glowing rim
    return big.outline()


def dumpster_smoke(frame):
    big = big_pix()
    c = Scaled(big)
    dumpster_body(c, lid="open")
    for k, (x, y) in enumerate(((12, 10), (20, 8), (28, 11), (16, 5), (25, 4))):
        yy = y - frame * 2 - (k % 2)
        if yy > 0:
            c.ellipse(x + (frame % 2), yy, 1.8 + k * 0.2, 1.5, "I")
    c.set(14, 13, "s")
    c.set(26, 13, "z")
    return big.outline()




def container_dig(frame, rump, kind):
    if kind == "can":
        return can_dig(frame, rump)
    # a normal-size critter in the big container's opening
    big = big_pix(kind)
    ox = (0, 1, 0, -1)[frame]
    BODIES[kind](Scaled(big, BIG_SIZES[kind][0]), ox=ox, lid="open")
    dx, dy = BIG_DIG[kind]
    r = Pix()
    rump(r, ox, frame)
    paste(big, r, dx, dy)
    d = Pix()
    for name, x, y in DEBRIS[frame]:
        draw_item(d, name, x, y)
    paste(big, d, dx, dy)
    return big.outline()


def container_peek(eyes, face, kind):
    if kind == "can":
        return can_peek(eyes, face)
    big = big_pix(kind)
    sc = Scaled(big, BIG_SIZES[kind][0])
    BODIES[kind](sc, lid="raised")
    f = Pix()
    face(f, eyes)
    x0, x1, y0, y1 = BIG_GAP[kind]
    clip = (round(sc.X(x0)), round(sc.X(x1)) - 1, round(sc.Y(y0)), round(sc.Y(y1)) - 1)
    paste(big, f, *BIG_PEEK[kind], clip)
    return big.outline()


def add_containers(f, rump, face):
    """Dig / peek frames for the dumpster and the wheelie bin."""
    for kind in ("dumpster", "bin"):
        for i in range(4):
            f[f"{kind}_dig_{i}"] = container_dig(i, rump, kind)
        for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
            f[f"{kind}_peek_{n}"] = container_peek(e, face, kind)


CONTAINER_ANIMS = {}
for _k in ("dumpster", "bin"):
    CONTAINER_ANIMS[f"{_k}_dig"] = {"fps": 8, "frames": [f"{_k}_dig_{i}" for i in range(4)]}
    CONTAINER_ANIMS[f"{_k}_peek"] = {"fps": 1.5, "frames": [f"{_k}_peek_0", f"{_k}_peek_1", f"{_k}_peek_0",
                                                            f"{_k}_peek_2", f"{_k}_peek_0", f"{_k}_peek_blink"]}

CONTAINERS = {
    "can": {"name": "Classic can", "perch_row": 7},
    "dumpster": {"name": "Dumpster", "perch_row": 21, "fire": True, "frame_size": [BIG_W, BIG_H]},
    "bin": {"name": "Wheelie bin", "perch_row": 18, "frame_size": [BIN_W, BIN_H]},
}


# =========================================================================== raccoons

def body_shade(dx, dy, x, y):
    if dy < -0.55:
        return "H"
    if dy > 0.42:
        return "L"
    return "G"


def leg(c, hx, hy, fx, fy, col, paw="M"):
    c.line(hx, hy, fx, fy, col, width=2)
    c.rect(fx, fy + 1, fx + 2, fy + 1, paw)


def tail_stub(c, cx, cy, up=0):
    def col(dx, dy, x, y):
        if dx < -0.45 or -0.05 < dx < 0.25:
            return "M"
        return "H" if dy < -0.4 else "G"
    c.ellipse(cx, cy - up, 3.6, 2.6, col)


def tail_long(c, x0, y0, x1, y1, r0=2.6, r1=1.8, arc=1.0):
    n = 16
    for i in range(n + 1):
        t = i / n
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t - math.sin(t * math.pi) * arc
        r = r0 + (r1 - r0) * t
        col = "M" if t > 0.86 else ("M" if int(t * 6.5) % 2 else ("H" if i % 3 == 0 else "G"))
        c.ellipse(x, y, r, r * 0.92, col)


def raccoon_head(c, hx, hy, eye="open"):
    for ex in (hx - 5, hx - 2):
        c.set(ex + 1, hy - 6, "D")
        c.rect(ex, hy - 5, ex + 2, hy - 4, "D")
        c.set(ex + 1, hy - 5, "P")
    c.ellipse(hx, hy, 6.2, 5.0, lambda dx, dy, x, y: "H" if dy < -0.55 else "G")
    c.ellipse(hx + 6, hy + 1.2, 2.8, 1.9, "W")
    for x in range(hx - 1, hx + 5):
        c.only_on(x, hy - 2, "W", ("G", "H"))
    for x in range(hx - 2, hx + 5):
        c.only_on(x, hy + 2, "W", ("G", "H"))
        c.only_on(x + 1, hy + 3, "L", ("G",))
    for x in range(hx - 4, hx + 5):
        c.only_on(x, hy - 1, "M", ("G", "H", "W"))
    for x in range(hx - 2, hx + 6):
        c.only_on(x, hy, "M", ("G", "H", "W"))
    c.only_on(hx + 5, hy + 1, "M", ("W",))
    if eye == "open":
        c.set(hx + 2, hy - 1, "E")
    elif eye == "wide":
        c.set(hx + 2, hy - 1, "E")
        c.set(hx + 2, hy, "E")
    elif eye == "closed":
        c.set(hx + 1, hy, "H")
        c.set(hx + 2, hy, "H")
    c.rect(hx + 8, hy, hx + 9, hy + 1, "N")


JIMOTHY = dict(by=16, body=(17, 8.4, 7.6), hips=(11, 21, 13, 20), head=(25, -3), long_tail=False)
RACCOON = dict(by=17, body=(19, 10.6, 6.0), hips=(12, 25, 14, 24), head=(29, -3), long_tail=True)


def raccoon(B, stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, tail_up=0, eye="open"):
    c = Pix()
    by = B["by"] + bob
    hips = B["hips"]
    cols = ("F", "F", "D", "D")
    for i in (0, 1):
        leg(c, hips[i], by + 3, hips[i] + stride[i], 28 - lift[i], cols[i])
    bx, rx, ry = B["body"]
    if B["long_tail"]:
        tail_long(c, bx - rx + 2.5, by - 1, bx - rx - 7.5, by - 4 - tail_up)
    else:
        tail_stub(c, 9, by - 3, tail_up)
    c.ellipse(bx, by, rx, ry, body_shade)
    for i in (2, 3):
        leg(c, hips[i], by + 3, hips[i] + stride[i], 28 - lift[i], cols[i])
    raccoon_head(c, B["head"][0], by + B["head"][1], eye)
    return c.outline()


def raccoon_standing(B, eye="open", arm="down", item=None, legs_hang=0, look=0):
    c = Pix()
    long = B["long_tail"]
    base = 0 if not legs_hang else -2
    tall = 1 if long else 0
    if legs_hang:
        if long:
            tail_long(c, 15, 20, 12, 30, 2.4, 1.7, arc=-1)
        else:
            tail_stub(c, 13, 24 + base, 0)
    elif long:
        tail_long(c, 14, 27, 2, 28.5, 2.4, 1.8, arc=0.5)
    else:
        c.ellipse(11, 27, 3.6, 2.2, lambda dx, dy, x, y: "M" if dx < -0.45 or -0.05 < dx < 0.25 else "G")
    if legs_hang:
        leg(c, 16, 22 + base, 15 + (legs_hang % 2), 28 + base, "F")
        leg(c, 21, 22 + base, 22 - (legs_hang % 2), 28 + base, "D")
    else:
        leg(c, 15, 24, 14, 28, "F")
        leg(c, 21, 24, 21, 28, "D")
    c.ellipse(18.5, 18.5 + base - tall, 7.0 if long else 7.6, 8.2 + tall,
              lambda dx, dy, x, y: "L" if dx > 0.3 and dy > -0.3 else ("H" if dx < -0.55 else "G"))
    if arm == "down":
        c.line(22, 17 + base, 24, 21 + base, "D")
        c.rect(24, 22 + base, 25, 22 + base, "M")
    elif arm == "hold":
        c.line(21, 17, 25, 18, "D")
        c.rect(25, 17, 26, 18, "M")
    elif arm in ("type0", "type1"):              # paws on a little laptop resting on its lap
        y2 = 21 if arm == "type0" else 20
        c.line(21, 17, 25, y2, "D")
        c.rect(25, y2, 26, y2, "M")
    raccoon_head(c, 20 + look, 9 + base - tall, eye)
    if item:
        draw_item(c, item, 26, 14)
    return c.outline()


def raccoon_sleeping(B, breath=0):
    c = Pix()
    if not B["long_tail"]:
        tail_stub(c, 8, 25, 0)
    c.ellipse(18, 23.5 - breath * 0.5, 9.4 if not B["long_tail"] else 10.6, 7.2 + breath * 0.5, body_shade)
    c.rect(11, 29, 13, 29, "M")
    c.rect(20, 29, 22, 29, "M")
    raccoon_head(c, 25, 24, "closed")
    if B["long_tail"]:
        tail_long(c, 7, 28.6, 27, 29.2, 2.0, 1.6, arc=0.3)
    return c.outline()


def raccoon_rump(B):
    def rump(c, ox, frame):
        k = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
        c.line(15 + ox, 11, 9 + ox + k[0], 7 + k[0], "F")
        c.line(24 + ox, 11, 29 + ox + k[1], 7 - k[1], "D")
        c.rect(7 + ox + k[0], 5 + k[0], 9 + ox + k[0], 6 + k[0], "M")
        c.rect(30 + ox + k[1], 5 - k[1], 32 + ox + k[1], 6 - k[1], "M")
        c.ellipse(19.5 + ox, 11, 7.4, 4.6, lambda dx, dy, x, y: "H" if dy < -0.5 else "G")
        wag = (0, 1, 0, -1)[frame]
        if B["long_tail"]:
            tail_long(c, 19.5 + ox, 8, 20.5 + ox + wag * 2, -0.5, 2.3, 1.7, arc=0.6 * wag)
        else:
            c.ellipse(19.5 + ox + wag, 4.5, 2.4, 3.6,
                      lambda dx, dy, x, y: "M" if dy < -0.5 or -0.05 < dy < 0.3 else ("H" if dx < -0.3 else "G"))
    return rump


WALK_CYCLE = [((3, -3, -3, 3), (0, 0, 0, 0), 0), ((0, 0, 0, 0), (0, 2, 2, 0), -1),
              ((-3, 3, 3, -3), (0, 0, 0, 0), 0), ((0, 0, 0, 0), (2, 0, 0, 2), -1)]


def raccoon_frames(B):
    f = {}
    for i, (st, lf, bob) in enumerate(WALK_CYCLE):
        f[f"walk_{i}"] = raccoon(B, st, lf, bob=bob, tail_up=(i % 2))
    f["idle_0"] = raccoon(B)
    f["idle_1"] = raccoon(B, tail_up=1)
    f["idle_blink"] = raccoon(B, eye="none")
    f["happy_0"] = raccoon(B, eye="closed", tail_up=1)
    f["happy_1"] = raccoon(B, eye="closed", bob=-1)
    f["alert"] = raccoon(B, eye="wide", tail_up=1)
    f["stand_0"] = raccoon_standing(B)
    f["stand_1"] = raccoon_standing(B, look=-1)
    f["stand_blink"] = raccoon_standing(B, eye="none")
    f["hold_0"] = raccoon_standing(B, arm="hold", item="paper")
    f["hold_1"] = raccoon_standing(B, arm="hold", item="paper", eye="closed")
    f["type_0"] = raccoon_standing(B, arm="type0")
    f["type_1"] = raccoon_standing(B, arm="type1", look=-1)
    f["dangle_0"] = raccoon_standing(B, legs_hang=1, eye="wide")
    f["dangle_1"] = raccoon_standing(B, legs_hang=2, eye="wide")
    f["sleep_0"] = raccoon_sleeping(B, 0)
    f["sleep_1"] = raccoon_sleeping(B, 1)
    rump = raccoon_rump(B)
    for i in range(4):
        f[f"can_dig_{i}"] = can_dig(i, rump)
    for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
        f[f"can_peek_{n}"] = can_peek(e, raccoon_face_in_dark)
    add_containers(f, rump, raccoon_face_in_dark)
    return f


RACCOON_ANIMS = {
    "idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
    "walk": {"fps": 9, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 16, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "happy": {"fps": 4, "frames": ["happy_0", "happy_1"]},
    "alert": {"fps": 1, "frames": ["alert"]},
    "stand": {"fps": 1.2, "frames": ["stand_0", "stand_0", "stand_1", "stand_blink", "stand_0", "stand_1"]},
    "hold": {"fps": 2, "frames": ["hold_0", "hold_0", "hold_1"]},
    "dangle": {"fps": 4, "frames": ["dangle_0", "dangle_1"]},
    "sleep": {"fps": 0.8, "frames": ["sleep_0", "sleep_1"]},
    "can_dig": {"fps": 8, "frames": ["can_dig_0", "can_dig_1", "can_dig_2", "can_dig_3"]},
    "can_peek": {"fps": 1.5, "frames": ["can_peek_0", "can_peek_1", "can_peek_0", "can_peek_2",
                                        "can_peek_0", "can_peek_blink"]},
}


# =========================================================================== possum

def possum_fur(dx, dy, x, y):
    if dy > 0.55:
        return "o"
    if dy < -0.6:
        return "W" if (x + y) % 3 == 0 else "O"
    return "o" if (x * 3 + y * 5) % 7 == 0 else "O"


def possum_head(c, hx, hy, eye="open", mouth=None):
    c.ellipse(hx - 4, hy + 1, 2.8, 2.8, "o")                 # dark neck
    c.ellipse(hx - 3.2, hy - 3.6, 1.9, 2.1, "M")              # far ear
    c.ellipse(hx, hy, 4.4, 3.7, "W")
    c.ellipse(hx + 4.6, hy + 1.2, 3.4, 1.9, "W")              # long snout
    c.ellipse(hx - 1.2, hy - 3.6, 1.8, 2.0, "M")              # near ear
    c.set(hx - 1, hy - 5, "Q")
    c.rect(hx + 7, hy + 1, hx + 8, hy + 1, "P")               # pink nose
    c.set(hx + 8, hy + 2, "P")
    c.set(hx, hy - 1, "o")                                    # eye shadow
    if eye == "open":
        c.rect(hx + 1, hy - 1, hx + 2, hy - 1, "M")
    elif eye == "wide":
        c.rect(hx + 1, hy - 1, hx + 2, hy - 1, "M")
        c.set(hx + 1, hy, "M")
    elif eye == "closed":
        c.rect(hx + 1, hy, hx + 2, hy, "o")
    elif eye == "x":
        for dx, dy in ((0, -2), (2, -2), (1, -1), (0, 0), (2, 0)):
            c.set(hx + dx, hy + dy, "M")
    if mouth == "hiss":
        c.rect(hx + 3, hy + 2, hx + 7, hy + 2, "M")
        for x in range(hx + 3, hx + 8):
            c.set(x, hy + 3, "E" if x % 2 else "M")
    elif mouth == "tongue":
        c.rect(hx + 4, hy + 2, hx + 6, hy + 2, "M")
        c.rect(hx + 5, hy + 3, hx + 5, hy + 4, "P")


def possum_tail(c, base_x, base_y, phase=0):
    pts = [(base_x, base_y), (base_x - 3, base_y + 2), (base_x - 6, base_y + 5),
           (base_x - 7 + phase, base_y + 8), (base_x - 5 + phase, base_y + 9)]
    c.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], "U", 2)
    c.line(pts[1][0], pts[1][1], pts[2][0], pts[2][1], "T", 2)
    c.line(pts[2][0], pts[2][1], pts[3][0], pts[3][1], "T", 1)
    c.line(pts[3][0], pts[3][1], pts[4][0], pts[4][1], "t", 1)


def possum(stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, tail=0, eye="open", mouth=None, head_up=0, item=None):
    c = Pix()
    by = 19 + bob
    hips = (12, 22, 14, 21)
    for i in (0, 1):
        leg(c, hips[i], by + 3, hips[i] + stride[i] * 2 // 3, 28 - lift[i], "U", "t")
    possum_tail(c, 10, by, tail)
    c.ellipse(18, by, 10, 6, possum_fur)
    for i in (2, 3):
        leg(c, hips[i], by + 3, hips[i] + stride[i] * 2 // 3, 28 - lift[i], "U", "P")
    possum_head(c, 29, by - 2 - head_up, eye, mouth)
    if item:
        draw_item(c, item, 36, by - 1 - head_up)
    return c.outline()


def possum_sleep(breath=0):
    c = Pix()
    c.ellipse(19, 24 - breath * 0.5, 9.6, 6.4 + breath * 0.5, possum_fur)
    possum_head(c, 27, 25, "closed")
    c.line(6, 29, 30, 29, "T", 1)
    c.line(6, 29, 9, 28, "U", 1)
    return c.outline()


def possum_dead(frame=0):
    c = Pix()
    c.line(9, 26, 2, 28 + frame % 2, "T", 1)
    c.line(9, 26, 6, 27, "U", 2)
    for i, (hx, fx) in enumerate(((12, 11), (15, 15), (21, 22), (24, 25))):
        twitch = 1 if (frame == 1 and i == 2) else 0
        c.line(hx, 22, fx + twitch, 17, "U", 2)
        c.rect(fx + twitch, 16, fx + twitch + 1, 16, "P")
    c.ellipse(18, 25, 10, 4.6, lambda dx, dy, x, y: "W" if dy < -0.25 else ("O" if dy < 0.4 else "o"))
    possum_head(c, 30, 26, "x", "tongue")
    return c.outline()


def possum_dangle(sway=0):
    """Hanging upside-down by the tail."""
    c = Pix()
    c.line(19, 0, 19 + sway, 4, "T", 2)
    c.set(21, 0, "T")
    for (hx, hy, fx, fy) in ((15, 8, 11, 10), (24, 8, 28, 10)):          # hind legs
        c.line(hx + sway, hy, fx + sway, fy, "U", 2)
        c.rect(fx + sway, fy + 1, fx + sway + 1, fy + 1, "P")
    c.ellipse(19.5 + sway, 13, 5.6, 8.4, possum_fur)
    for (hx, hy, fx, fy) in ((16, 18, 12, 22), (23, 18, 27, 22)):        # front legs
        c.line(hx + sway, hy, fx + sway, fy, "U", 2)
        c.rect(fx + sway, fy + 1, fx + sway + 1, fy + 1, "P")
    hx = 19.5 + sway
    c.ellipse(hx - 3.4, 21, 1.7, 1.9, "M")
    c.ellipse(hx + 3.4, 21, 1.7, 1.9, "M")
    c.ellipse(hx, 23.5, 4, 3.8, "W")
    c.ellipse(hx, 27, 2.1, 2.4, "W")
    c.rect(int(hx) - 1, 29, int(hx), 29, "P")
    c.set(int(hx) - 2, 23, "M")
    c.set(int(hx) + 2, 23, "M")
    return c.outline()


def possum_rump(c, ox, frame):
    k = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
    c.line(15 + ox, 11, 10 + ox + k[0], 7 + k[0], "U")
    c.line(24 + ox, 11, 28 + ox + k[1], 7 - k[1], "U")
    c.rect(8 + ox + k[0], 6 + k[0], 10 + ox + k[0], 6 + k[0], "P")
    c.rect(29 + ox + k[1], 6 - k[1], 31 + ox + k[1], 6 - k[1], "P")
    c.ellipse(19.5 + ox, 11, 7.2, 4.4, possum_fur)
    wag = (0, 1, 0, -1)[frame]
    c.line(19 + ox, 8, 20 + ox, 4, "U", 2)
    c.line(20 + ox, 4, 22 + ox + wag, 1, "T", 2)
    c.line(22 + ox + wag, 1, 24 + ox + wag, 0, "T", 1)


def possum_frames():
    f = {}
    for i, (st, lf, bob) in enumerate(WALK_CYCLE):
        f[f"walk_{i}"] = possum(st, lf, bob=bob, tail=(i % 2))
    f["idle_0"] = possum()
    f["idle_1"] = possum(tail=1)
    f["idle_blink"] = possum(eye="closed")
    f["happy_0"] = possum(eye="closed", tail=1)
    f["happy_1"] = possum(eye="closed", bob=-1)
    f["alert"] = possum(eye="wide", mouth="hiss")
    f["stand_0"] = possum(head_up=2)
    f["stand_1"] = possum(head_up=3, tail=1)
    f["stand_blink"] = possum(head_up=2, eye="closed")
    f["hold_0"] = possum(item="apple")
    f["hold_1"] = possum(item="apple", eye="closed", tail=1)
    f["dangle_0"] = possum_dangle(0)
    f["dangle_1"] = possum_dangle(1)
    f["sleep_0"] = possum_sleep(0)
    f["sleep_1"] = possum_sleep(1)
    f["dead_0"] = possum_dead(0)
    f["dead_1"] = possum_dead(1)
    for i in range(4):
        f[f"can_dig_{i}"] = can_dig(i, possum_rump)
    for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
        f[f"can_peek_{n}"] = can_peek(e, possum_face_in_dark)
    add_containers(f, possum_rump, possum_face_in_dark)
    return f


# =========================================================================== rat

def rat_fur(dx, dy, x, y):
    if dy > 0.45:
        return "Z"
    if dy < -0.55:
        return "x"
    return "x" if (x * 5 + y * 3) % 9 == 0 else "X"


def rat_head(c, hx, hy, eye="open", up=0):
    hy -= up
    c.ellipse(hx - 1.5, hy - 2.6, 1.7, 1.7, "x")                 # ear
    c.set(int(hx - 1.5), int(hy - 2.6), "P")
    c.ellipse(hx, hy, 3.2, 2.6, lambda dx, dy, x, y: "Z" if dy > 0.5 else "X")
    c.ellipse(hx + 3.0, hy + 0.7, 2.4, 1.5, lambda dx, dy, x, y: "Z" if dy > 0.3 else "X")
    c.rect(hx + 5, hy + 0, hx + 5, hy + 1, "P")                   # pink nose
    if eye == "open":
        c.set(hx + 1, hy - 1, "M")
    elif eye == "wide":
        c.rect(hx + 1, hy - 1, hx + 1, hy, "M")
    elif eye == "closed":
        c.set(hx + 1, hy - 1, "x")
    c.set(hx + 6, hy + 2, "Q")                                    # whisker hint


def rat_tail(c, bx, by, phase=0):
    pts = [(bx, by), (bx - 4, by + 2), (bx - 8, by + 4 + phase), (bx - 11, by + 4), (bx - 13, by + 2 + phase)]
    for i in range(len(pts) - 1):
        c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], "T" if i else "t", 2 if i < 2 else 1)


def rat(stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, tail=0, eye="open", head_up=0, item=None):
    c = Pix()
    by = 24 + bob
    hips = (16, 23, 17, 22)
    for i in (0, 1):
        leg(c, hips[i], by + 2, hips[i] + stride[i] // 2, 28 - lift[i], "x", "t")
    rat_tail(c, 14, by + 1, tail)
    c.ellipse(19.5, by, 6.4, 4.0, rat_fur)
    for i in (2, 3):
        leg(c, hips[i], by + 2, hips[i] + stride[i] // 2, 28 - lift[i], "x", "P")
    rat_head(c, 26, by - 1, eye, head_up)
    if item:
        draw_item(c, item, 31, by - 3 - head_up)
    return c.outline()


def rat_dangle(sway=0):
    c = Pix()
    c.line(19, 0, 19 + sway, 9, "T", 1)
    c.ellipse(19.5 + sway, 15, 3.8, 5.8, rat_fur)
    for (hx, hy, fx, fy) in ((16, 12, 13, 14), (23, 12, 26, 14), (16.5, 18, 14, 21), (22.5, 18, 25, 21)):
        c.line(hx + sway, hy, fx + sway, fy, "x", 1)
        c.set(fx + sway, fy + 1, "P")
    hx = 19.5 + sway
    c.ellipse(hx - 2.8, 21, 1.4, 1.4, "x")
    c.ellipse(hx + 2.8, 21, 1.4, 1.4, "x")
    c.ellipse(hx, 23, 2.8, 2.8, "X")
    c.ellipse(hx, 26, 1.6, 2.0, "Z")
    c.set(int(hx), 28, "P")
    c.set(int(hx) - 1, 23, "M")
    c.set(int(hx) + 1, 23, "M")
    return c.outline()


def rat_sleep(breath=0):
    c = Pix()
    c.ellipse(19, 25.5 - breath * 0.5, 7, 4.4 + breath * 0.5, rat_fur)
    rat_head(c, 24, 26, "closed")
    c.line(8, 29, 24, 29, "T", 1)
    return c.outline()


def rat_rump(c, ox, frame):
    k = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
    c.line(16 + ox, 11, 12 + ox + k[0], 8 + k[0], "x")
    c.line(23 + ox, 11, 27 + ox + k[1], 8 - k[1], "x")
    c.rect(11 + ox + k[0], 7 + k[0], 12 + ox + k[0], 7 + k[0], "P")
    c.rect(27 + ox + k[1], 7 - k[1], 28 + ox + k[1], 7 - k[1], "P")
    c.ellipse(19.5 + ox, 11, 5.2, 3.4, rat_fur)
    wag = (0, 1, 0, -1)[frame]
    c.line(19 + ox, 8, 21 + ox + wag, 3, "T", 1)
    c.line(21 + ox + wag, 3, 24 + ox + wag, 1, "T", 1)


def rat_face_in_dark(c, eyes):
    e = eyes or 0
    c.rect(13, 9, 14, 9, "P")
    c.ellipse(16.5 + e, 10.3, 1.4, 1.2, "x")
    c.ellipse(23.5 + e, 10.3, 1.4, 1.2, "x")
    c.rect(19 + e, 12, 20 + e, 12, "P")
    if eyes is not None:
        c.set(18 + e, 11, "A")
        c.set(21 + e, 11, "A")


def rat_frames():
    f = {}
    for i, (st, lf, bob) in enumerate(WALK_CYCLE):
        f[f"walk_{i}"] = rat(st, lf, bob=bob, tail=(i % 2))
    f["idle_0"] = rat()
    f["idle_1"] = rat(tail=1)
    f["idle_blink"] = rat(eye="closed")
    f["happy_0"] = rat(eye="closed", tail=1)
    f["happy_1"] = rat(eye="closed", bob=-1)
    f["alert"] = rat(eye="wide", head_up=2, tail=1)
    f["stand_0"] = rat(head_up=2)
    f["stand_1"] = rat(head_up=3, tail=1)
    f["stand_blink"] = rat(head_up=2, eye="closed")
    f["hold_0"] = rat(item="cheese")
    f["hold_1"] = rat(item="cheese", eye="closed", tail=1)
    f["dangle_0"] = rat_dangle(0)
    f["dangle_1"] = rat_dangle(1)
    f["sleep_0"] = rat_sleep(0)
    f["sleep_1"] = rat_sleep(1)
    for i in range(4):
        f[f"can_dig_{i}"] = can_dig(i, rat_rump)
    for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
        f[f"can_peek_{n}"] = can_peek(e, rat_face_in_dark)
    add_containers(f, rat_rump, rat_face_in_dark)
    return f


# =========================================================================== stray cat (ginger tabby, notched ear)

def tabby(dx, dy, x, y):
    if dy > 0.5:
        return "h"
    if dy < 0.25 and x % 3 == 0:
        return "j"
    return "J"


def cat_head(c, hx, hy, eye="open", mouth=None, item=None):
    for (ex, notch) in ((hx - 3, False), (hx + 0.5, True)):     # ears; the near one has a notch
        c.poly([(ex - 1.6, hy - 2), (ex, hy - 5.6), (ex + 1.6, hy - 2)], "J")
        c.set(int(ex), int(hy - 3), "P")
        if notch:
            c.p.pop((int(ex) + 1, int(hy - 4)), None)
            c.p.pop((int(ex) + 1, int(hy - 5)), None)
    c.ellipse(hx, hy, 4.2, 3.7, lambda dx, dy, x, y: "h" if dy > 0.45 else ("j" if dy < -0.6 and x % 2 else "J"))
    c.ellipse(hx + 3.2, hy + 1.2, 1.9, 1.5, "h")                 # muzzle
    c.set(hx + 5, hy + 0, "P")
    if eye == "open":
        c.rect(hx + 1, hy - 1, hx + 2, hy - 1, "V")
        c.set(hx + 2, hy - 1, "M")
    elif eye == "wide":
        c.rect(hx + 1, hy - 1, hx + 2, hy, "V")
        c.set(hx + 2, hy - 1, "M")
    elif eye == "closed":
        c.rect(hx + 1, hy - 1, hx + 2, hy - 1, "j")
    if mouth == "hiss":
        c.rect(hx + 3, hy + 2, hx + 5, hy + 2, "M")
        c.set(hx + 4, hy + 3, "E")
    elif mouth == "lick":
        c.set(hx + 4, hy + 2, "P")
    if item:
        draw_item(c, item, hx + 4, hy + 2)


def cat_tail(c, bx, by, mode=0):
    if mode == "puff":
        pts = [(bx, by), (bx - 1, by - 5), (bx - 1, by - 10)]
        w = 3
    elif mode == "down":
        pts = [(bx, by), (bx - 3, by + 4), (bx - 4, by + 8)]
        w = 2
    else:
        sway = mode or 0
        pts = [(bx, by), (bx - 3, by - 3), (bx - 4 - sway, by - 7), (bx - 2 - sway, by - 10)]
        w = 2
    for i in range(len(pts) - 1):
        c.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], "J" if i % 2 == 0 else "j", w)
    c.set(int(pts[-1][0]), int(pts[-1][1]), "j")


def cat(stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, tail=0, eye="open", mouth=None, arch=0):
    c = Pix()
    by = 20 + bob - arch
    hips = (12, 23, 13, 22)
    for i in (0, 1):
        leg(c, hips[i], by + 3, hips[i] + stride[i], 28 - lift[i], "j", "j")
    cat_tail(c, 10.5, by - 1, "puff" if arch else tail)
    c.ellipse(17.5, by, 8.6, 4.6 + arch, tabby)
    for i in (2, 3):
        leg(c, hips[i], by + 3, hips[i] + stride[i], 28 - lift[i], "J", "h")
    cat_head(c, 27, by - 4 + arch, eye, mouth)
    return c.outline()


def cat_sit(eye="open", tail=0, groom=False, item=None):
    c = Pix()
    # tail curled round the front on the ground
    c.line(10, 28, 18, 29, "J", 2)
    c.line(18, 29, 24 + tail, 28, "j", 2)
    c.ellipse(15.5, 24, 5.6, 4.6, tabby)                       # haunch
    c.ellipse(18.5, 20.5, 5.0, 6.6, lambda dx, dy, x, y: "h" if dx > 0.35 else ("j" if x % 3 == 0 and dx < 0 else "J"))
    c.line(21, 22, 21, 28, "J", 2)                              # front legs
    if groom:
        c.line(22, 22, 25, 17, "J", 2)
        c.rect(25, 16, 26, 16, "h")
    else:
        c.line(23, 22, 23, 28, "J", 2)
        c.rect(23, 29, 24, 29, "h")
    c.rect(21, 29, 22, 29, "h")
    cat_head(c, 22, 13 + (1 if groom else 0), "closed" if groom else eye, "lick" if groom else None, item)
    return c.outline()


def cat_dangle(sway=0):
    c = Pix()
    cat_tail(c, 18 + sway, 24, "down")
    for (hx, fx) in ((16, 15 + sway % 2), (21, 22 - sway % 2)):
        leg(c, hx, 20, fx, 27, "J", "h")
    c.ellipse(18.5, 15.5, 5.4, 7.4, lambda dx, dy, x, y: "h" if dx > 0.3 and dy > -0.2 else ("j" if x % 3 == 0 else "J"))
    c.line(22, 13, 24, 18, "J", 2)
    cat_head(c, 20, 6, "wide")
    return c.outline()


def cat_sleep(breath=0):
    c = Pix()
    c.ellipse(19, 24.5 - breath * 0.5, 9.4, 5.6 + breath * 0.5, tabby)
    cat_head(c, 25, 24, "closed")
    c.line(9, 29, 26, 29, "J", 2)
    c.set(26, 28, "j")
    return c.outline()


def cat_rump(c, ox, frame):
    k = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
    c.line(15 + ox, 11, 10 + ox + k[0], 6 + k[0], "J")
    c.line(24 + ox, 11, 29 + ox + k[1], 6 - k[1], "J")
    c.rect(9 + ox + k[0], 5 + k[0], 11 + ox + k[0], 5 + k[0], "h")
    c.rect(29 + ox + k[1], 5 - k[1], 31 + ox + k[1], 5 - k[1], "h")
    c.ellipse(19.5 + ox, 11, 7.0, 4.4, tabby)
    wag = (0, 1, 0, -1)[frame]
    for i, (x0, y0, x1, y1) in enumerate(((19, 8, 20, 4), (20, 4, 19 + wag, 0))):
        c.line(x0 + ox, y0, x1 + ox, y1, "J" if i == 0 else "j", 2)


def cat_face_in_dark(c, eyes):
    e = eyes or 0
    c.rect(13, 9, 14, 9, "J")
    c.poly([(15 + e, 11), (16.5 + e, 8.6), (18 + e, 11)], "J")
    c.poly([(21 + e, 11), (22.5 + e, 8.6), (24 + e, 11)], "J")
    if eyes is not None:
        c.rect(16 + e, 11, 17 + e, 11, "V")
        c.rect(22 + e, 11, 23 + e, 11, "V")
        c.set(17 + e, 11, "M")
        c.set(23 + e, 11, "M")


def cat_frames():
    f = {}
    for i, (st, lf, bob) in enumerate(WALK_CYCLE):
        f[f"walk_{i}"] = cat(st, lf, bob=bob, tail=(i % 2))
    f["idle_0"] = cat()
    f["idle_1"] = cat(tail=1)
    f["idle_blink"] = cat(eye="closed")
    f["happy_0"] = cat(eye="closed", tail=-1)
    f["happy_1"] = cat(eye="closed", bob=-1, tail=-1)
    f["alert"] = cat(eye="wide", mouth="hiss", arch=2)
    f["stand_0"] = cat_sit()
    f["stand_1"] = cat_sit(tail=1)
    f["stand_blink"] = cat_sit(eye="closed")
    f["groom_0"] = cat_sit(groom=True)
    f["hold_0"] = cat_sit(item="fishbone")
    f["hold_1"] = cat_sit(item="fishbone", eye="closed")
    f["dangle_0"] = cat_dangle(0)
    f["dangle_1"] = cat_dangle(1)
    f["sleep_0"] = cat_sleep(0)
    f["sleep_1"] = cat_sleep(1)
    for i in range(4):
        f[f"can_dig_{i}"] = can_dig(i, cat_rump)
    for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
        f[f"can_peek_{n}"] = can_peek(e, cat_face_in_dark)
    add_containers(f, cat_rump, cat_face_in_dark)
    return f


# =========================================================================== crow

BIRDS = {
    "crow": dict(body="B", sheen="b", wing="w", tip=None, beak="k", leg="g", eye="E", head="B", head_sheen="b",
                 tail_len=0, big=0, belly=None, scap=None, spot=None, closed="b"),
    "magpie": dict(body="B", sheen="u", wing="B", tip=None, beak="k", leg="g", eye="E", head="B", head_sheen="u",
                   tail_len=4, big=0, belly="W", scap="W", spot=None, closed="u", tail_sheen="v"),
    "seagull": dict(body="W", sheen="W", wing="m", tip="B", beak="Y", leg="P", eye="M", head="W", head_sheen="W",
                    tail_len=0, big=1, belly=None, scap=None, spot="A", closed="L", shade="L"),
}


def bird(cfg, by=20, legs="stand", phase=0, head="fwd", eye="open", beak="closed", item=False,
         wings="folded", fluff=0.0, hx=26):
    c = Pix()
    big = cfg["big"]
    hx += big
    hy = by - 6 - big * 0.5
    L, BODY, SH, WING = cfg["leg"], cfg["body"], cfg["sheen"], cfg["wing"]
    shade = cfg.get("shade")
    # legs
    if legs == "stand":
        dx = ((2, -1), (0, 0), (-1, 2), (0, 0))[phase]
        for lx, d in ((18, dx[0]), (21, dx[1])):
            c.line(lx, by + 4, lx + d, 28, L, 1)
            c.rect(lx + d - 1, 29, lx + d + 1, 29, L)
    elif legs == "tucked":
        c.line(17, by + 4, 14, by + 6, L, 1)
        c.line(20, by + 4, 17, by + 6, L, 1)
    elif legs == "dangle":
        c.line(18, by + 4, 17, by + 10, L, 1)
        c.line(21, by + 4, 22, by + 10, L, 1)
        c.rect(16, by + 11, 18, by + 11, L)
        c.rect(21, by + 11, 23, by + 11, L)
    elif legs == "crouch":
        c.line(18, by + 4, 17, 28, L, 1)
        c.line(21, by + 4, 21, 28, L, 1)
        c.rect(16, 29, 18, 29, L)
        c.rect(20, 29, 22, 29, L)
    # tail
    tl = cfg["tail_len"]
    tail_col = "B" if cfg["body"] == "B" else BODY
    c.poly([(14, by - 1.5), (4.5 - tl, by + 1.5 - tl * 0.25), (4.5 - tl, by + 4 - tl * 0.2), (14, by + 3)], tail_col)
    c.line(6 - tl, by + 2 - tl * 0.2, 12, by + 1, cfg.get("tail_sheen", WING if WING != "B" else SH), 1)
    # far wing when flying
    if wings == "up":
        c.poly([(15, by - 2), (21, by - 2), (14, by - 14), (9, by - 12)], WING if WING != "B" else "w")
    # body
    rx, ry = 7 + fluff + big, 5 + fluff * 0.6 + big * 0.6
    def body_col(dx, dy, x, y):
        if shade and dy > 0.35:
            return shade
        return SH if dy < -0.55 else BODY
    c.ellipse(19, by, rx, ry, body_col)
    if cfg["belly"]:
        for y in range(int(by - 1), int(by + ry) + 1):
            for x in range(16, 27):
                if ((x + 0.5 - 21) / 4.6) ** 2 + ((y + 0.5 - by - 1.6) / 2.8) ** 2 <= 1:
                    c.only_on(x, y, cfg["belly"], (BODY, SH))
    # near wing
    tips = []
    if wings == "folded":
        c.ellipse(17, by + 0.5, 6 + big * 0.5, 3.2, WING if WING != "B" else "w")
        c.poly([(13, by + 0.5), (8 - tl * 0.3, by + 3), (13, by + 3)], WING if WING != "B" else "w")
        tips = [(8.5 - tl * 0.3, by + 3)]
        if cfg["scap"]:
            c.rect(14, by - 2, 20, by - 1, cfg["scap"])
            c.rect(13, by - 1, 15, by - 1, cfg["scap"])
    else:
        nw = "B" if WING == "w" or WING == "B" else WING
        if wings == "up":
            c.poly([(16, by - 1), (23, by - 1), (19, by - 15), (13, by - 13)], nw)
            c.line(14, by - 12, 19, by - 14, SH if SH != BODY else "L", 1)
            tips = [(16, by - 14)]
        elif wings == "mid":
            c.poly([(14, by - 2), (24, by - 2), (14, by - 5), (4, by - 4)], nw)
            c.line(5, by - 4, 14, by - 4, SH if SH != BODY else "L", 1)
            tips = [(5, by - 4)]
        elif wings == "down":
            c.poly([(16, by + 1), (23, by + 1), (20, by + 12), (14, by + 11)], nw)
            c.line(15, by + 10, 19, by + 11, SH if SH != BODY else "L", 1)
            tips = [(17, by + 11.5)]
        elif wings == "out":
            c.poly([(15, by - 1), (23, by - 1), (12, by - 7), (7, by - 3)], nw)
            tips = [(9, by - 5)]
        if cfg["scap"]:
            for x in range(15, 22):
                c.only_on(x, by - 1, cfg["scap"], (nw,))
    if cfg["tip"]:       # black wingtips (gull)
        for (tx, ty) in tips:
            for y in range(int(ty) - 4, int(ty) + 5):
                for x in range(int(tx) - 4, int(tx) + 5):
                    if math.hypot(x - tx, y - ty) < 3.2:
                        c.only_on(x, y, cfg["tip"], (WING, "w", "B" if WING != "B" else "_"))
            c.only_on(int(tx), int(ty), "W", (cfg["tip"],))
    HEAD, HS = cfg["head"], cfg["head_sheen"]
    def head_col(dx, dy, x, y):
        if shade and dy > 0.5:
            return shade
        return HS if dy < -0.55 else HEAD
    # head
    if head == "tucked":
        c.ellipse(25 + big, by - 3.5, 3.4 + big * 0.4, 3.0, head_col)
        c.poly([(27 + big, by - 3), (30.5 + big, by - 1.5), (27 + big, by - 0.5)], cfg["beak"])
        c.rect(26 + big, by - 4, 27 + big, by - 4, cfg["closed"])
        return c.outline()
    if head == "peck":
        hy, hx = by + 1, 28 + big
    elif head == "peck_low":
        hy, hx = by + 4, 29 + big
    elif head == "back":
        hy -= 3
        hx -= 1
    hr = 3.8 + big * 0.4
    c.ellipse(hx, hy, hr, 3.4 + big * 0.3, head_col)
    bl = 8.5 + big * 1.0
    BK = cfg["beak"]
    if head == "back":
        c.poly([(hx - 3, hy - 1.5), (hx - bl, hy + 0.3), (hx - 3, hy + 1.8)], BK)
        ex = hx - 1
        spot = (hx - bl + 2, hy + 1)
    elif head in ("peck", "peck_low"):
        c.poly([(hx + 2, hy - 1), (hx + 5, hy + 5 - (head == "peck_low")), (hx + 1, hy + 2)], BK)
        ex = hx + 1
        spot = (hx + 3, hy + 3)
    elif beak == "open":
        c.poly([(hx + 3, hy - 1.5), (hx + bl, hy - 0.8), (hx + 3, hy + 0.4)], BK)
        c.poly([(hx + 3, hy + 1.2), (hx + bl - 1, hy + 3.2), (hx + 3, hy + 2.4)], BK)
        ex = hx + 1
        spot = (hx + bl - 2.5, hy + 2.5)
    else:
        c.poly([(hx + 3, hy - 1.5), (hx + bl, hy + 0.3), (hx + 3, hy + 1.8)], BK)
        if big:    # hooked tip
            c.set(int(hx + bl - 0.5), int(hy + 1), BK)
        ex = hx + 1
        spot = (hx + bl - 2.5, hy + 1)
    if cfg["spot"]:
        c.set(int(spot[0]), int(spot[1]), cfg["spot"])
    if eye == "open":
        c.set(ex, hy - 1, cfg["eye"])
    elif eye == "closed":
        c.rect(ex - 1, hy - 1, ex, hy - 1, cfg["closed"])
    if item:
        draw_item(c, "shiny" if not big else "chip", hx + 7 + big, hy)
    return c.outline()


def crow(**kw):
    return bird(BIRDS["crow"], **kw)


def bird_frames(cfg):
    f = {}
    for i in range(4):
        f[f"walk_{i}"] = bird(cfg, phase=i, hx=26 + (1 if i in (0, 2) else 0), by=20 - (i % 2 == 1))
    f["hop_0"] = bird(cfg, by=21, legs="crouch")
    f["hop_1"] = bird(cfg, by=16, legs="tucked")
    f["idle_0"] = bird(cfg, )
    f["idle_1"] = bird(cfg, hx=27)
    f["idle_blink"] = bird(cfg, eye="closed")
    f["stand_0"] = bird(cfg, head="back")
    f["stand_1"] = bird(cfg, by=19)
    f["happy_0"] = bird(cfg, fluff=0.8, eye="closed")
    f["happy_1"] = bird(cfg, fluff=0.8, eye="closed", by=19)
    f["alert"] = bird(cfg, beak="open", wings="out", by=19)
    f["hold_0"] = bird(cfg, item=True)
    f["hold_1"] = bird(cfg, item=True, hx=27)
    f["peck_0"] = bird(cfg, head="peck")
    f["peck_1"] = bird(cfg, head="peck_low")
    f["fly_0"] = bird(cfg, by=17, legs="tucked", wings="up")
    f["fly_1"] = bird(cfg, by=17, legs="tucked", wings="mid")
    f["fly_2"] = bird(cfg, by=17, legs="tucked", wings="down")
    f["dangle_0"] = bird(cfg, by=14, legs="dangle", wings="up", beak="open")
    f["dangle_1"] = bird(cfg, by=14, legs="dangle", wings="down", beak="open")
    f["sleep_0"] = bird(cfg, by=23, legs="none", head="tucked", fluff=1.2)
    f["sleep_1"] = bird(cfg, by=23, legs="none", head="tucked", fluff=1.5)
    return f


def crow_frames():
    return bird_frames(BIRDS["crow"])


CROW_ANIMS = {
    "idle": {"fps": 2.5, "frames": ["idle_0", "idle_1", "idle_0", "idle_0", "idle_blink"]},
    "walk": {"fps": 8, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 7, "frames": ["hop_0", "hop_1"]},
    "fly": {"fps": 10, "frames": ["fly_0", "fly_1", "fly_2", "fly_1"]},
    "peck": {"fps": 5, "frames": ["idle_0", "peck_0", "peck_1", "peck_0", "peck_1", "idle_0", "idle_1"]},
    "happy": {"fps": 4, "frames": ["happy_0", "happy_1"]},
    "alert": {"fps": 1, "frames": ["alert"]},
    "stand": {"fps": 1.5, "frames": ["stand_0", "idle_0", "stand_1", "stand_0", "idle_blink", "idle_0"]},
    "hold": {"fps": 2, "frames": ["hold_0", "hold_1"]},
    "dangle": {"fps": 8, "frames": ["dangle_0", "dangle_1"]},
    "sleep": {"fps": 0.8, "frames": ["sleep_0", "sleep_1"]},
}

RACCOON_ANIMS.update(CONTAINER_ANIMS)
POSSUM_ANIMS = dict(RACCOON_ANIMS)
POSSUM_ANIMS.update({
    "run": {"fps": 14, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "walk": {"fps": 7, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "stand": {"fps": 1.5, "frames": ["stand_0", "stand_1", "stand_0", "stand_blink", "stand_1"]},
    "dead": {"fps": 0.7, "frames": ["dead_0", "dead_0", "dead_1"]},
})


# =========================================================================== manifests

PESTS = {
    "jimothy": dict(
        typing={"frames": ["type_1", "type_0"], "laptop": [21, 24]},
        name="Jimothy", kind="ground", spook="hide", can="dig", nocturnal=True,
        grab=[0.52, 0.12], top_row=4, peek_cols=20, speeds={"walk": 55, "run": 230},
        lines={
            "hello": ["hi. it's me, Jimothy.", "Jimothy has arrived.", "*round raccoon noises*"],
            "pet": ["♥", "*chitter*", "♥ ♥", "*happy trill*", "hehe"],
            "dig": ["*rummage rummage*", "*clatter*", "*crinkle crinkle*", "*CLANG*", "*sniff sniff*"],
            "loot_real": ['found "{f}" in your trash. mine now.', 'why would you throw out "{f}"?? it\'s perfectly good',
                          '"{f}"... crunchy.', 'ooh, "{f}". saving this for later', '"{f}" -- smells like regret',
                          'you deleted "{f}"? bold.'],
            "loot_junk": ["found half a burrito. score.", "a single grape. a feast.", "vintage pizza crust (2019)",
                          "someone's homework. delicious.", "a shiny wrapper!!", "mystery sauce packet. yes.",
                          "coffee grounds. for the energy.", "an entire banana peel. 10/10", "a sock. just one."],
            "spook": ["!"], "grabbed": ["put me DOWN", "hey!!", "unhand me", "wheee"],
            "land": ["oof", "ow.", "rude"], "wake": ["...five more minutes", "mrrf", "*grumble*"],
            "evicted": ["HEY. I was in there.", "occupied!!", "do you MIND", "*hiss*"],
            "back": ["*peeks* ...is it over?", "is it safe?", "missed me?"], "bye": ["bye!! *scurries off*"],
            "water": ["Jimothy says: drink some water. stay round.", "hydration check! I'll wait."],
            "move": ["get up and do a little waddle. like me.", "stretch break! even round guys stretch"],
        },
        animations=dict(RACCOON_ANIMS, type={"fps": 1, "frames": ["type_0", "type_1"]})),
    "raccoon": dict(
        typing={"frames": ["type_1", "type_0"], "laptop": [21, 24]},
        name="Regular Raccoon", kind="ground", spook="hide", can="dig", nocturnal=True,
        grab=[0.55, 0.1], top_row=3, peek_cols=23, speeds={"walk": 60, "run": 260},
        lines={
            "hello": ["*trash panda noises*", "evening. got any trash?", "a regular raccoon has entered the chat"],
            "pet": ["*chirr*", "♥", "*washes your hand*", "ok, that's nice"],
            "dig": ["*rummage*", "*CLANG CLANG*", "*crinkle*", "*industrious rustling*"],
            "loot_real": ['"{f}". premium garbage.', 'acquired: "{f}"', 'I am washing "{f}" now',
                          'you threw out "{f}"? amateur.'],
            "loot_junk": ["a whole bagel. jackpot.", "chicken bone. classic.", "half a donut, washed",
                          "a lid. I collect lids.", "fries. cold. perfect."],
            "spook": ["!", "nope"], "grabbed": ["hey!!", "*angry chitter*", "this is assault"],
            "land": ["oof", "rude"], "wake": ["*grumble*", "it's DAYTIME", "mrrrf"],
            "evicted": ["occupied!!", "*HISS*", "I was WORKING"],
            "back": ["coast clear?", "*peeks*"], "bye": ["*waddles off into the night*"],
            "water": ["go wash something. then drink some water.", "water time. I'm going to go wash a grape."],
            "move": ["stretch! raccoons stretch. probably."],
        },
        animations=dict(RACCOON_ANIMS, type={"fps": 1, "frames": ["type_0", "type_1"]})),
    "possum": dict(
        typing={"frames": ["stand_0", "idle_0"], "laptop": [28, 29]},
        name="Possum", kind="ground", spook="play_dead", can="dig", nocturnal=True,
        grab=[0.5, 0.02], top_row=11, peek_cols=24, speeds={"walk": 40, "run": 150},
        lines={
            "hello": ["hsss... hi.", "*possum has entered your computer*", "it's me, a possum. don't scream"],
            "pet": ["*happy hiss*", "♥", "*cautious sniff*", "ok I like you"],
            "dig": ["*rummage*", "*crunch crunch*", "*sniff sniff sniff*"],
            "loot_real": ['ate "{f}". no regrets.', '"{f}"... I will eat this', 'mmm, "{f}". vintage.',
                          '"{f}" is mine. it lives in my pouch now'],
            "loot_junk": ["ate a tick. you're welcome.", "a rotten apple. delicacy.", "old cat food. score!",
                          "some kind of peel", "ate a slug. 5 stars."],
            "spook": ["*HISS*", "!!"], "dead": ["*plays dead*", "(I'm dead)", "x_x"],
            "still_dead": ["(still dead)", "(very dead)", "(do not poke the dead)"],
            "revive": ["...is it gone?", "*cautious sniff*", "I live again"],
            "grabbed": ["*dangles*", "this is my natural state", "hsss"],
            "land": ["*faints*"], "wake": ["...hsss", "five more hours"],
            "evicted": ["*HISS*", "this is MY can now"],
            "back": ["...is it over?"], "bye": ["*scurries away at 3 km/h*"],
            "water": ["drink water. or I'll play dead. out of disappointment."],
            "move": ["move a little. or play dead. your choice. (please move)"],
        },
        animations=POSSUM_ANIMS),
    "crow": dict(
        typing={"frames": ["peck_0", "peck_1"], "laptop": [27, 29]},
        name="Crow", kind="bird", spook="fly_away", can="perch", nocturnal=False, murder=True,
        grab=[0.5, 0.4], top_row=10, peek_cols=0, speeds={"walk": 40, "run": 90, "fly": 320},
        lines={
            "hello": ["CAW.", "caw caw. hello.", "*lands dramatically*"],
            "pet": ["*soft caw*", "♥", "*fluffs up*", "you may stay"],
            "dig": ["*tap tap tap*", "*rustle*", "*CAW*", "*inspects*"],
            "loot_real": ['brought you a gift: "{f}". from your own trash.', 'stole "{f}". it\'s shiny now',
                          '"{f}"... adding to the collection', 'I remember "{f}". I remember everything.'],
            "loot_junk": ["shiny bottle cap!!", "a ring pull. treasure.", "a key. whose key? mine now.",
                          "a french fry. acceptable.", "a marble!!"],
            "spook": ["CAW!", "CAW CAW!!"], "grabbed": ["CAW!!", "*flaps furiously*", "unhand me, mammal"],
            "land": ["*hop*"], "wake": ["*grumpy caw*", "too early."],
            "evicted": ["CAW!", "*indignant flapping*"],
            "back": ["caw?", "*returns*"], "bye": ["*flies off into the sunset* CAW"],
            "murder": ["CAW CAW CAW!!", "*summons the murder*", "FRIENDS!!"],
            "water": ["CAW. water. now.", "the birdbath is calling. drink water."],
            "move": ["CAW! up! stretch your wings.", "go for a walk. I'll watch your stuff. *eyes your stuff*"],
        },
        animations=CROW_ANIMS),
    "rat": dict(
        typing={"frames": ["stand_0", "idle_0"], "laptop": [29, 29]},
        name="Rat", kind="ground", spook="hide", can="dig", nocturnal=True,
        grab=[0.49, 0.02], top_row=16, peek_cols=24, speeds={"walk": 70, "run": 300},
        lines={
            "hello": ["*squeak*", "hi. I live here now.", "a rat has entered the chat. don't panic."],
            "pet": ["*happy bruxing*", "*happy squeak*", "\u2665", "*boggles eyes contentedly*"],
            "dig": ["*nibble nibble*", "*scritch scritch*", "*rustle*"],
            "loot_real": ['nibbled "{f}". 3/5.', 'shredding "{f}" for my nest', '"{f}"... I\'m keeping this',
                          'found "{f}". smells like snacks were near it once.'],
            "loot_junk": ["CHEESE.", "a whole crust!!", "a pizza rind. paradise.", "a noodle. one (1) noodle."],
            "spook": ["*SQUEAK*", "!!"], "grabbed": ["*squeak squeak*", "this is undignified"],
            "land": ["*squeak*"], "wake": ["*grumpy squeak*"], "evicted": ["*SQUEAK*", "I was NESTING"],
            "back": ["*whiskers peek out*"], "bye": ["*vanishes into a wall*"],
            "water": ["drink some water. even I do. (from... places.)"],
            "move": ["scurry break! move around a bit."],
        },
        animations=RACCOON_ANIMS),
    "cat": dict(
        typing={"frames": ["stand_0", "stand_blink"], "laptop": [23, 29]},
        name="Stray Cat", kind="ground", spook="hide", can="dig", nocturnal=True, hunts=["bird", "rat"],
        grab=[0.5, 0.1], top_row=8, peek_cols=22, speeds={"walk": 50, "run": 280},
        lines={
            "hello": ["mrrp.", "*stares at you, then sits*", "I am not your cat. (I am your cat now.)"],
            "pet": ["*purrs*", "*headbutt*", "...ok. one more.", "*slow blink*"],
            "dig": ["*rustle*", "*CLANG*", "*sniff sniff*"],
            "loot_real": ['found "{f}". knocking it off your desk later.', '"{f}"... not food. disappointing.',
                          'I sat on "{f}". it\'s mine now.'],
            "loot_junk": ["a fish skeleton. elegant.", "half a sardine!!", "a bottle cap to bat around", "string!!!"],
            "spook": ["*HISS*", "!!"], "grabbed": ["*goes limp*", "unhand me, servant", "mrrOW"],
            "land": ["*lands on feet, obviously*"], "wake": ["...", "*one eye opens*"],
            "evicted": ["*HISS*", "*swats*"], "back": ["*slinks back*"], "bye": ["*leaves without looking back*"],
            "water": ["drink water. I'll watch. judgmentally."], "move": ["stretch! like this. *big stretch*"],
            "hunt": ["*wiggles butt*", "*chitters at it*", "*crouches*"], "pounce": ["*POUNCE*", "mrrRAH!"],
        },
        animations=dict(RACCOON_ANIMS, stand={"fps": 1.2, "frames": ["stand_0", "stand_0", "stand_1", "stand_blink",
                                                                     "groom_0", "groom_0", "stand_0", "stand_1"]})),
    "magpie": dict(
        typing={"frames": ["peck_0", "peck_1"], "laptop": [27, 29]},
        name="Magpie", kind="bird", spook="fly_away", can="perch", nocturnal=False,
        grab=[0.5, 0.4], top_row=10, peek_cols=0, speeds={"walk": 45, "run": 100, "fly": 340},
        lines={
            "hello": ["*chatter chatter*", "ooh, what have you got?", "chak chak. hello."],
            "pet": ["*happy chatter*", "*bows*", "\u2665"],
            "dig": ["*tap tap*", "*chak chak*", "*rustle*"],
            "loot_real": ['took "{f}". it sparkles (to me).', '"{f}" goes in the nest', 'trade you "{f}" for a button?'],
            "loot_junk": ["a foil wrapper!!", "a paperclip. treasure.", "a ring pull!!", "a shiny button!"],
            "spook": ["CHAK CHAK!"], "grabbed": ["*furious chattering*", "CHAK!!"], "land": ["*hop*"],
            "wake": ["*chak*"], "evicted": ["*chatters rudely*"], "back": ["*chak?*"], "bye": ["*flies off with your stuff*"],
            "water": ["one for sorrow, two for joy, three for... drinking water!"], "move": ["hop up! stretch those wings!"],
        },
        animations=CROW_ANIMS),
    "seagull": dict(
        typing={"frames": ["peck_0", "peck_1"], "laptop": [27, 29]},
        name="Seagull", kind="bird", spook="fly_away", can="perch", nocturnal=False,
        grab=[0.5, 0.4], top_row=9, peek_cols=0, speeds={"walk": 40, "run": 90, "fly": 300},
        lines={
            "hello": ["MINE.", "*stares at your lunch*", "ha-ha-ha-HAAA"],
            "pet": ["...mine?", "*suspicious stare*", "*happy screech*"],
            "dig": ["*PECK PECK*", "*rip*", "MINE"],
            "loot_real": ['MINE: "{f}"', 'ate "{f}". whole.', '"{f}"? not chips. MINE anyway.'],
            "loot_junk": ["CHIPS!!!", "half a sandwich. MINE.", "a whole fish. how?!", "someone's ice cream"],
            "spook": ["SCREEEE!"], "grabbed": ["SCREEEE", "MINE?!"], "land": ["*plonk*"], "wake": ["MINE?"],
            "evicted": ["SCREE"], "back": ["*returns, staring*"], "bye": ["*flies off screaming*"],
            "water": ["drink water. seawater not recommended."],
            "move": ["go for a walk. leave your food here. I'll watch it."],
        },
        animations=CROW_ANIMS)
}


FIRE_LINES = {
    "jimothy": [
        "Jimothy does not like fire.",
        "FIRE!! *round panic*"
    ],
    "raccoon": [
        "not the TRASH!!",
        "my dinner!!"
    ],
    "possum": [
        "*faints from a safe distance*",
        "hsss!! FIRE!"
    ],
    "rat": [
        "*SQUEAK* FIRE",
        "abandon nest!!"
    ],
    "cat": [
        "*HISS*",
        "nine lives. not testing them."
    ],
    "crow": [
        "CAW!! FIRE!",
        "CAW CAW CAW"
    ],
    "magpie": [
        "CHAK CHAK CHAK!",
        "the shinies!!"
    ],
    "seagull": [
        "MY CHIPS!!",
        "SCREEEE"
    ]
}
for _pid, _lines in FIRE_LINES.items():
    PESTS[_pid]["lines"]["fire"] = _lines


# =========================================================================== brown bear
# A friendly brown bear: big, round, a soft shoulder hump, little round ears and a tan muzzle. Fills more of the
# 40x32 frame than the raccoons, but stands on the same row.

PAL.update({"b1": (176, 124, 78), "b2": (138, 92, 54), "b3": (102, 66, 38), "b4": (70, 45, 28),
            "b5": (214, 176, 128), "b6": (36, 26, 24), "b7": (232, 178, 168)})


def bear_fur(dx, dy, x, y):
    if dy < -0.55:
        return "b1"
    if dy > 0.5:
        return "b3"
    return "b2"


def bear_leg(c, hx, hy, fx, fy, col):
    c.line(hx - 1, hy, fx - 1, fy, col, width=3)
    c.rect(fx - 1, fy + 1, fx + 2, fy + 1, "b4")


def bear_head(c, hx, hy, eye="open", ears=True, mouth=None):
    if ears:
        for ex, ey in ((hx - 3, hy - 4.6), (hx + 1, hy - 5.2)):
            c.ellipse(ex, ey, 2.2, 2.0, "b3")
            c.set(ex, ey, "b4")
    c.ellipse(hx, hy, 5.0, 4.4, bear_fur)
    c.ellipse(hx + 4.6, hy + 1.3, 2.9, 2.0, "b5")                    # muzzle
    c.rect(hx + 6, hy, hx + 7, hy, "b6")                            # nose
    c.set(hx + 7, hy + 1, "b6")
    if mouth == "open":
        c.rect(hx + 4, hy + 2, hx + 5, hy + 3, "b6")
        c.set(hx + 5, hy + 3, "b7")
    else:
        c.set(hx + 4, hy + 3, "b3")                                 # the smile
        c.set(hx + 5, hy + 3, "b3")
    if eye == "open":
        c.set(hx + 2, hy - 1, "b6")
        c.set(hx + 2, hy - 2, "E")
    elif eye == "wide":
        c.rect(hx + 2, hy - 2, hx + 2, hy - 1, "b6")
        c.set(hx + 1, hy - 2, "E")
    elif eye == "closed":
        c.set(hx + 1, hy - 1, "b4")
        c.set(hx + 2, hy - 2, "b4")
        c.set(hx + 3, hy - 1, "b4")
    else:
        c.rect(hx + 1, hy - 1, hx + 3, hy - 1, "b4")
    c.set(hx - 1, hy + 2, "b1")                                     # cheek fluff


BEAR_HIPS = (9, 25, 12, 27)


def bear(stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, eye="open", head_up=0, mouth=None):
    c = Pix()
    by = 17 + bob
    for i, col in ((0, "b3"), (1, "b3")):
        bear_leg(c, BEAR_HIPS[i], by + 3, BEAR_HIPS[i] + stride[i], 28 - lift[i], col)
    c.ellipse(5.6, by - 2.5, 1.7, 1.5, "b3")                          # the little tail
    c.ellipse(17.5, by, 11.6, 7.4, bear_fur)                         # body
    c.ellipse(23, by - 3.6, 6, 4.2, bear_fur)                        # the shoulder hump
    for x in range(10, 26):
        c.only_on(x, by + 6, "b3", ("b2",))
    for i in (2, 3):
        bear_leg(c, BEAR_HIPS[i], by + 3, BEAR_HIPS[i] + stride[i], 28 - lift[i], "b2")
    bear_head(c, 30, by - 3 - head_up, eye, mouth=mouth)
    return c.outline()


def honey_pot(c, x, y):
    c.rect(x, y + 1, x + 4, y + 5, "y")
    c.rect(x + 1, y + 2, x + 3, y + 4, "Y")
    c.rect(x - 1, y, x + 5, y, "Q")                                  # cloth over the top
    c.set(x + 5, y + 1, "Y")                                         # a drip


def bear_standing(eye="open", arm="down", item=None, hang=0, look=0, mouth=None):
    c = Pix()
    base = -1 if hang else 0
    if hang:
        sw = hang % 2
        bear_leg(c, 15, 23 + base, 14 + sw, 28 + base, "b3")
        bear_leg(c, 22, 23 + base, 23 - sw, 28 + base, "b2")
    else:
        c.ellipse(13, 27.5, 4.2, 1.8, "b3")                          # sitting: the far foot
        bear_leg(c, 21, 24, 22, 28, "b2")
        c.rect(21, 29, 25, 29, "b4")
    c.ellipse(18.5, 18 + base, 8.6, 9.6, lambda dx, dy, x, y: "b1" if dx > 0.25 and dy > -0.2 else ("b3" if dx < -0.6 else "b2"))
    if arm == "down":
        c.line(22, 15 + base, 25, 21 + base, "b3", width=3)
        c.rect(25, 22 + base, 27, 22 + base, "b4")
    elif arm == "hold":
        c.line(22, 15, 26, 17, "b3", width=3)
    elif arm in ("type0", "type1"):
        y2 = 22 if arm == "type0" else 21
        c.line(22, 16, 26, y2, "b3", width=3)
        c.rect(26, y2, 28, y2, "b4")
    bear_head(c, 21 + (0 if arm == "wave" else look), 7 + base, eye, mouth=mouth)
    if arm == "wave":                                                # a big friendly wave, past the muzzle
        w = look % 2
        c.line(23, 15, 30 + w, 7 - w, "b2", width=3)
        c.rect(30 + w, 5 - w, 33 + w, 6 - w, "b4")
    if item == "honey":
        honey_pot(c, 26, 13)
        c.rect(26, 17, 28, 17, "b4")                                 # paw round the pot
    return c.outline()


def bear_sleeping(breath=0):
    c = Pix()
    c.ellipse(17.5, 23.5 - breath * 0.5, 11.4, 6.6 + breath * 0.5, bear_fur)
    c.rect(9, 29, 12, 29, "b4")
    c.rect(22, 29, 25, 29, "b4")
    c.ellipse(29.5, 26, 3.4, 2.2, "b3")                              # paws under the chin
    bear_head(c, 28, 23, "closed")
    return c.outline()


def bear_rump(c, ox, frame):
    k = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
    c.line(14 + ox, 11, 8 + ox + k[0], 6 + k[0], "b3", width=3)
    c.line(24 + ox, 11, 30 + ox + k[1], 6 - k[1], "b2", width=3)
    c.rect(6 + ox + k[0], 4 + k[0], 9 + ox + k[0], 5 + k[0], "b4")
    c.rect(30 + ox + k[1], 4 - k[1], 33 + ox + k[1], 5 - k[1], "b4")
    c.ellipse(19.5 + ox, 11, 8.6, 5.2, lambda dx, dy, x, y: "b1" if dy < -0.5 else "b2")
    wag = (0, 1, 0, -1)[frame]
    c.ellipse(19.5 + ox + wag, 6, 1.6, 1.4, "b3")                    # the little tail


def bear_face_in_dark(c, eyes):
    e = eyes or 0
    for ex in (14, 24):
        c.rect(ex + e, 9, ex + 1 + e, 9, "b4")                       # round ears over the rim
    c.rect(15 + e, 10, 24 + e, 10, "b4")
    c.rect(18 + e, 12, 21 + e, 12, "b5")                             # muzzle
    c.set(19 + e, 12, "b6")
    if eyes is not None:
        for ex in (16, 22):
            c.set(ex + e, 11, "Y")
            c.set(ex + e + 1, 11, "Y")


def bear_frames():
    f = {}
    for i, (st, lf, bob) in enumerate(WALK_CYCLE):
        f[f"walk_{i}"] = bear(st, lf, bob=bob)
    f["idle_0"] = bear()
    f["idle_1"] = bear(head_up=1)
    f["idle_blink"] = bear(eye="none")
    f["happy_0"] = bear(eye="closed", mouth="open")
    f["happy_1"] = bear(eye="closed", bob=-1, mouth="open")
    f["alert"] = bear(eye="wide", head_up=1)
    f["stand_0"] = bear_standing()
    f["stand_1"] = bear_standing(look=-1)
    f["stand_blink"] = bear_standing(eye="none")
    f["hold_0"] = bear_standing(arm="hold", item="honey")
    f["hold_1"] = bear_standing(arm="hold", item="honey", eye="closed", mouth="open")
    f["type_0"] = bear_standing(arm="type0")
    f["type_1"] = bear_standing(arm="type1", look=-1)
    f["wave_0"] = bear_standing(arm="wave", look=0, mouth="open")
    f["wave_1"] = bear_standing(arm="wave", look=1, mouth="open")
    f["dangle_0"] = bear_standing(hang=1, eye="wide")
    f["dangle_1"] = bear_standing(hang=2, eye="wide")
    f["sleep_0"] = bear_sleeping(0)
    f["sleep_1"] = bear_sleeping(1)
    for i in range(4):
        f[f"can_dig_{i}"] = can_dig(i, bear_rump)
    for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
        f[f"can_peek_{n}"] = can_peek(e, bear_face_in_dark)
    add_containers(f, bear_rump, bear_face_in_dark)
    return f


PESTS["bear"] = dict(
    typing={"frames": ["type_1", "type_0"], "laptop": [23, 25]},
    name="Brown Bear", kind="ground", spook="hide", can="dig", nocturnal=False, size=1.35,   # drawn 35% bigger than its art: a big bear
    grab=[0.5, 0.1], top_row=2, peek_cols=24, speeds={"walk": 42, "run": 210},
    lines={
        "hello": ["hello friend! *big friendly wave*", "a bear! (a nice one)", "*gentle bear noises*"],
        "pet": ["♥", "*happy rumble*", "aww shucks", "♥ ♥", "*leans into it*"],
        "dig": ["*rummage*", "*sniff sniff*", "*polite clatter*", "*crinkle*"],
        "loot_real": ['found "{f}". smells like honey? no.', '"{f}"... I\'ll keep it safe for you',
                      'you threw out "{f}"? I\'ll hibernate on it', 'ooh, "{f}". cosy.'],
        "loot_junk": ["half a sandwich. sharing is caring.", "berries! a few squished ones", "a whole fish (?!)",
                      "a honey wrapper. sticky. perfect.", "a pinecone. for later."],
        "spook": ["!", "oh!"], "grabbed": ["whoa, you're strong", "*dangles politely*", "careful, I'm big"],
        "land": ["*thump*", "oof"], "wake": ["*big yawn*", "is it spring?", "five more months"],
        "evicted": ["oh! sorry, my bad", "I'll just... squeeze out", "*backs out apologetically*"],
        "back": ["*peeks* hi again!", "is it safe?"], "bye": ["*lumbers off, waving*"],
        "water": ["water break! bears love a good stream.", "have a drink. I'll wait."],
        "move": ["big stretch! reach for the honey on the top shelf.", "shake it out, like a bear after a swim."],
        "fire": ["FIRE! only you can prevent... wait", "*worried bear noises*"],
    },
    animations=dict(RACCOON_ANIMS, type={"fps": 1, "frames": ["type_0", "type_1"]},
                    wave={"fps": 3, "frames": ["wave_0", "wave_1"]}))


# =========================================================================== mossy ground strip

PAL.update({"0": (34, 58, 38), "1": (56, 94, 50), "2": (84, 128, 60), "3": (128, 172, 84), "4": (100, 152, 62),
            "5": (196, 54, 46), "6": (244, 236, 218), "7": (63, 216, 192), "8": (170, 244, 232), "9": (118, 112, 118)})
GROUND_W, GROUND_H = 128, 8      # one tile; tiled along the whole taskbar. Bottom row sits on the taskbar's top edge


GROUND_VARIANTS = ("moss", "night", "wet", "snow", "leaves")


def ground_tile(variant="moss"):
    """Seamless moss, grass, toadstools, glowing mushrooms and pebbles. Drawn three times side by side and outlined,
    then the middle copy is cut out, so the left and right edges join up without a seam.
    Weather variants: night (brighter glow, fireflies), wet (puddles, droplets), snow, leaves (autumn leaves)."""
    rng = random.Random(7)
    base = [rng.choice((4, 5, 5, 5, 6)) for _ in range(GROUND_W)]
    mounds = [(rng.uniform(0, GROUND_W), rng.uniform(2.5, 5.5), rng.uniform(1.4, 2.4)) for _ in range(11)]
    blades = [(rng.randrange(GROUND_W), rng.randint(1, 4), rng.choice("4433"), rng.choice((0, 0, -1, 1)))
              for _ in range(52)]
    toads = [(14, 0), (61, 1), (99, 0)]
    glows = [(33, 0), (37, 1), (80, 0), (118, 1)]
    pebbles = [rng.randrange(GROUND_W) for _ in range(5)]
    flowers = [rng.randrange(GROUND_W) for _ in range(6)]
    puddles = [(6, 9), (44, 7), (86, 11)]
    leaves = [(rng.randrange(GROUND_W), rng.choice((3, 4, 5, 6)), rng.choice("j5yX")) for _ in range(26)]
    flies = [(rng.randrange(GROUND_W), rng.choice((0, 1, 2))) for _ in range(9)]
    wide = Pix(GROUND_W * 3, GROUND_H)
    for k in range(3):
        o = k * GROUND_W
        for x, top in enumerate(base):
            wide.rect(o + x, top, o + x, 7, "1")
            wide.set(o + x, top, "2")
            wide.set(o + x, 7, "0")
        for cx, rx, ry in mounds:
            wide.ellipse(o + cx, 5.6, rx, ry, "1")
            wide.ellipse(o + cx - 0.4, 5.0, rx * 0.6, ry * 0.4, "2")
            wide.set(int(o + cx - rx * 0.3), int(5.6 - ry + 0.6), "3")
        for x in pebbles:
            wide.rect(o + x, 6, o + x + 1, 6, "9")
        for x, h, col, lean in blades:
            for i in range(h):
                wide.set(o + x + (lean if i == h - 1 else 0), 4 - i, col)
        for x in flowers:
            wide.set(o + x, 2, "Y")
            wide.set(o + x, 3, "4")
        for x, tall in toads:
            wide.rect(o + x, 4 - tall, o + x, 5, "6")                    # stem
            wide.rect(o + x - 2, 3 - tall, o + x + 2, 3 - tall, "5")     # cap
            wide.rect(o + x - 1, 2 - tall, o + x + 1, 2 - tall, "5")
            wide.set(o + x - 1, 3 - tall, "6")
            wide.set(o + x + 1, 2 - tall, "6")
        for x, tall in glows:
            wide.rect(o + x, 5 - tall, o + x, 5, "6")
            wide.rect(o + x - 1, 4 - tall, o + x + 1, 4 - tall, "7")
            wide.set(o + x, 3 - tall, "8")
            if variant == "night":                     # brighter caps with a glow around them
                wide.rect(o + x - 1, 4 - tall, o + x + 1, 4 - tall, "8")
                for gx, gy in ((-2, 4), (2, 4), (0, 2), (-1, 3), (1, 3)):
                    if (o + x + gx, gy - tall) not in wide.p:
                        wide.set(o + x + gx, gy - tall, "7")
        if variant == "wet":
            for x, w in puddles:
                wide.rect(o + x, 6, o + x + w, 7, "u")
                wide.rect(o + x + 1, 6, o + x + w - 2, 6, "q")
                wide.set(o + x + 2, 7, "m")
            for x, h, col, lean in blades[::4]:
                wide.set(o + x + lean, 4 - h, "q")      # droplets on blade tips
        elif variant == "snow":
            for x, top in enumerate(base):
                wide.rect(o + x, top - 1, o + x, 6, "W")
                wide.set(o + x, 7, "m")
            for cx, rx, ry in mounds:
                wide.ellipse(o + cx, 5.4, rx, ry, "W")
                wide.set(int(o + cx + rx * 0.4), 6, "m")
            for x, tall in toads:
                wide.rect(o + x - 2, 2 - tall, o + x + 2, 2 - tall, "W")     # snow on the caps
            for x, tall in glows:
                wide.set(o + x, 3 - tall, "W")
            for x, h, col, lean in blades[::3]:
                wide.set(o + x, 3, col)                 # a few tips poke through
        elif variant == "leaves":
            for x, y, col in leaves:
                wide.rect(o + x, y, o + x + 1, y, col)
                if (x + y) % 3 == 0:
                    wide.set(o + x + 1, y - 1, col)
    if variant == "night":                             # fireflies (no outline -- added after)
        pass
    wide.outline()
    if variant == "night":
        for k in range(3):
            for x, y in flies:
                wide.set(k * GROUND_W + x, y, "Y")
    tile = Pix(GROUND_W, GROUND_H)
    for (x, y), col in wide.p.items():
        if GROUND_W <= x < 2 * GROUND_W:
            tile.p[(x - GROUND_W, y)] = col
    return tile


def ground_frame(variant):
    return "moss" if variant == "moss" else f"moss_{variant}"


def save_ground():
    out = os.path.join(ROOT, "_ground")
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    for v in GROUND_VARIANTS:
        img = ground_tile(v).image()
        img.save(os.path.join(out, "frames", f"{ground_frame(v)}_r.png"))
        img.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(out, "frames", f"{ground_frame(v)}_l.png"))
    anims = {("idle" if v == "moss" else v): {"fps": 1, "frames": [ground_frame(v)]} for v in GROUND_VARIANTS}
    meta = {"name": "Mossy taskbar", "frame_size": [GROUND_W, GROUND_H], "animations": anims}
    with open(os.path.join(out, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


def save(folder, frames, meta):
    out = os.path.join(ROOT, folder)
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    for name, pix in frames.items():
        img = pix.image()
        img.save(os.path.join(out, "frames", f"{name}_r.png"))
        img.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(out, "frames", f"{name}_l.png"))
    meta = dict(meta, frame_size=[W, H])
    used = {n for a in meta["animations"].values() for n in a["frames"]}
    missing = used - set(frames)
    assert not missing, f"{folder}: missing frames {missing}"
    with open(os.path.join(out, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    return frames


def contact_sheet(frames, path, cols=8, sc=3):
    names = list(frames)
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * W * sc, rows * H * sc), (236, 240, 232, 255))
    for i, n in enumerate(names):
        img = frames[n].image().resize((W * sc, H * sc), Image.NEAREST)
        sheet.alpha_composite(img, ((i % cols) * W * sc, (i // cols) * H * sc))
    sheet.save(path)


def icon(pix, path):
    face = pix.image().crop((4, 0, 40, 32))
    sq = Image.new("RGBA", (36, 36), (0, 0, 0, 0))
    sq.alpha_composite(face, (0, 2))
    sq.resize((144, 144), Image.NEAREST).save(path, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)])


def main():
    built = {
        "jimothy": raccoon_frames(JIMOTHY),
        "raccoon": raccoon_frames(RACCOON),
        "possum": possum_frames(),
        "rat": rat_frames(),
        "cat": cat_frames(),
        "crow": crow_frames(),
        "magpie": bird_frames(BIRDS["magpie"]),
        "seagull": bird_frames(BIRDS["seagull"]),
        "bear": bear_frames(),
    }
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    for pid, frames in built.items():
        if only and pid not in only:
            continue
        save(pid, frames, PESTS[pid])
        contact_sheet(frames, os.path.join(ROOT, pid, "preview_sheet.png"))
    if not only or "_ground" in only:
        save_ground()
    if only and "_trashcan" not in only:
        print("built:", {k: len(v) for k, v in built.items() if not only or k in only})
        return
    can = {"can_idle": can_idle(), "can_rattle_0": can_idle(1), "can_rattle_1": can_idle(-1)}
    for kind in ("dumpster", "bin"):
        can[f"{kind}_idle"] = container_idle(kind)
        can[f"{kind}_rattle_0"] = container_idle(kind, 1)
        can[f"{kind}_rattle_1"] = container_idle(kind, -1)
    for i in range(4):
        can[f"dumpster_fire_{i}"] = dumpster_fire(i)
    for i in range(3):
        can[f"dumpster_smoke_{i}"] = dumpster_smoke(i)
    anims = {}
    for kind in ("can", "dumpster", "bin"):
        anims[f"{kind}_idle"] = {"fps": 1, "frames": [f"{kind}_idle"]}
        anims[f"{kind}_rattle"] = {"fps": 12, "frames": [f"{kind}_rattle_0", f"{kind}_idle", f"{kind}_rattle_1",
                                                         f"{kind}_idle"]}
    anims["dumpster_fire"] = {"fps": 9, "frames": [f"dumpster_fire_{i}" for i in range(4)]}
    anims["dumpster_smoke"] = {"fps": 3, "frames": [f"dumpster_smoke_{i}" for i in range(3)]}
    save("_trashcan", can, {"name": "Trash can", "perch_row": 7, "containers": CONTAINERS, "animations": anims})
    icon(built["jimothy"]["idle_0"], os.path.join(ROOT, "_trashcan", "app.ico"))
    print("built:", {k: len(v) for k, v in built.items()})


if __name__ == "__main__":
    main()

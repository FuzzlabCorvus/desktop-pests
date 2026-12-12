"""Snack sprites for feeding the pests -> pets/_items/ (pixel frames + painted style; run make_cyber.py after
for the cyberpunk style).

    python tools/make_items.py            (needs Pillow and numpy)

Each snack has three frames: whole, half eaten, crumbs. Frames are 12x12 logical pixels with the snack
resting on the bottom row, exactly like the pests stand on theirs. Pixel frames get the pests' dark outline;
painted ones are shaded and outlined at each painted scale.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import render, smooth, finish, coords, pool, SS, outlined  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_items")
SCALES = [2, 3, 4]
LW = LH = 12
OUTLINE = (34, 28, 38)

# id: (label, what it fixes, favourite of)
ITEMS = {
    "pizza": ("Pizza slice", {"hunger": 0.45}, ["jimothy"]),
    "cookie": ("Cookie", {"hunger": 0.3, "fond": 0.08}, ["raccoon"]),
    "apple": ("Apple", {"hunger": 0.3, "thirst": 0.1}, ["possum"]),
    "cheese": ("Cheese", {"hunger": 0.35}, ["rat"]),
    "fish": ("Fish", {"hunger": 0.4}, ["cat"]),
    "peanut": ("Peanut", {"hunger": 0.18}, ["crow"]),
    "berries": ("Berries", {"hunger": 0.22, "thirst": 0.08}, ["magpie", "bear"]),
    "fries": ("Fries", {"hunger": 0.35}, ["seagull"]),
    "bread": ("Bread crust", {"hunger": 0.25}, []),
    "bananabread": ("Banana bread", {"hunger": 0.4, "fond": 0.06}, []),
    "water": ("Water bowl", {"thirst": 0.6}, []),
    "juice": ("Juice box", {"thirst": 0.4, "hunger": 0.05}, []),
}


# ---------------------------------------------------------------- shape helpers (logical units)

def circle(x, y, cx, cy, r):
    return smooth(r + 0.12, r - 0.12, np.hypot(x - cx, y - cy))


def ellipse(x, y, cx, cy, rx, ry):
    d = np.hypot((x - cx) / rx, (y - cy) / ry)
    return smooth(1 + 0.12 / min(rx, ry), 1 - 0.12 / min(rx, ry), d)


def poly(x, y, pts):
    """Soft-edged filled polygon."""
    pts = np.array(pts, np.float64)
    inside = np.zeros(x.shape, bool)
    dmin = np.full(x.shape, 1e9)
    n = len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
        inside ^= cond
        vx, vy = x2 - x1, y2 - y1
        t = np.clip(((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy + 1e-12), 0, 1)
        dmin = np.minimum(dmin, np.hypot(x - (x1 + t * vx), y - (y1 + t * vy)))
    sd = np.where(inside, -dmin, dmin)
    return smooth(0.12, -0.12, sd)


def capsule(x, y, x1, y1, x2, y2, r):
    vx, vy = x2 - x1, y2 - y1
    t = np.clip(((x - x1) * vx + (y - y1) * vy) / (vx * vx + vy * vy + 1e-12), 0, 1)
    return smooth(r + 0.12, r - 0.12, np.hypot(x - (x1 + t * vx), y - (y1 + t * vy)))


def bite(x, y, cx, cy, r):
    """1 where a bite has been taken out."""
    return circle(x, y, cx, cy, r)


def compose(layers, x, y, style):
    """layers: [(coverage, colour, shade?)] back to front -> rgb, coverage."""
    rgb = np.zeros(x.shape + (3,))
    cov = np.zeros(x.shape)
    top = y.min()
    for c, col, shade in layers:
        col = np.array(col, np.float64)
        if shade:                                   # lighter on top, a little darker towards the ground
            k = np.clip(0.82 + 0.3 * (1 - (y - 3) / 9) * shade, 0.6, 1.25)
            colour = col * k[..., None]
        else:
            colour = np.broadcast_to(col, x.shape + (3,))
        rgb = rgb * (1 - c[..., None]) + colour * c[..., None]
        cov = np.maximum(cov, c)
    return rgb, cov


# ---------------------------------------------------------------- the snacks (frame 0 whole, 1 half, 2 crumbs)

def pizza(x, y, f, st):
    tri = poly(x, y, [(1.0, 9.6), (10.6, 6.0), (10.6, 11.4), (3.0, 11.4)])
    if f == 1:
        tri = tri * (1 - bite(x, y, 3.2, 9.6, 2.6)) * (1 - bite(x, y, 5.0, 11.2, 1.6))
    crust = capsule(x, y, 10.2, 6.2, 10.2, 11.0, 1.05)
    layers = []
    if f < 2:
        layers += [(tri, (246, 190, 64), 1), (tri * circle(x, y, 7.0, 8.6, 0.95), (196, 52, 40), 1),
                   (tri * circle(x, y, 8.9, 10.2, 0.85), (196, 52, 40), 1),
                   (tri * circle(x, y, 5.4, 10.6, 0.7), (196, 52, 40), 1)]
        layers += [(crust, (196, 128, 62), 1)]
    else:
        layers += [(capsule(x, y, 7.2, 10.6, 10.0, 10.6, 0.9), (196, 128, 62), 1)]
        for cx, cy in ((4.0, 11.2), (5.6, 11.1), (2.8, 11.3)):
            layers += [(circle(x, y, cx, cy, 0.45), (230, 170, 70), 0)]
    return compose(layers, x, y, st)


def cookie(x, y, f, st):
    body = ellipse(x, y, 6, 9.4, 4.6, 2.2)
    if f == 1:
        body = body * (1 - bite(x, y, 2.0, 8.6, 2.2)) * (1 - bite(x, y, 3.4, 10.8, 1.4))
    if f == 2:
        body = ellipse(x, y, 7.8, 10.6, 1.8, 0.9)
    layers = [(body, (206, 150, 84), 1)]
    for cx, cy in ((4.6, 9.0), (7.2, 8.6), (8.6, 9.8), (6.0, 10.2), (8.2, 10.6)):
        layers += [(body * circle(x, y, cx, cy, 0.5), (90, 52, 32), 0)]
    if f == 2:
        layers += [(circle(x, y, 4.0, 11.2, 0.45), (206, 150, 84), 0), (circle(x, y, 5.2, 11.3, 0.35), (206, 150, 84), 0)]
    return compose(layers, x, y, st)


def apple(x, y, f, st):
    if f < 2:
        body = circle(x, y, 6.0, 7.8, 3.5)
        flesh = np.zeros_like(x)
        if f == 1:
            b = bite(x, y, 9.4, 6.4, 2.4)
            flesh = body * b * (1 - bite(x, y, 10.0, 6.0, 2.0))
            body = body * (1 - b)
        layers = [(body, (206, 46, 52), 1), (flesh, (246, 232, 190), 0),
                  (body * circle(x, y, 4.6, 6.4, 0.9), (250, 150, 150), 0),
                  (capsule(x, y, 6.0, 4.6, 6.4, 3.0, 0.35), (100, 70, 40), 0),
                  (ellipse(x, y, 7.6, 3.4, 1.3, 0.6), (90, 160, 70), 1)]
    else:
        core = ellipse(x, y, 6.0, 8.4, 1.3, 2.8) + ellipse(x, y, 6.0, 5.6, 2.0, 0.9) + ellipse(x, y, 6.0, 11.0, 1.9, 0.6)
        core = np.clip(core, 0, 1)
        layers = [(core, (240, 224, 180), 1), (ellipse(x, y, 6.0, 5.4, 1.8, 0.6), (196, 52, 52), 0),
                  (capsule(x, y, 6.0, 4.6, 6.4, 3.2, 0.32), (100, 70, 40), 0),
                  (circle(x, y, 6.0, 8.2, 0.35), (70, 40, 30), 0)]
    return compose(layers, x, y, st)


def cheese(x, y, f, st):
    w = [1.0, 0.6, 0.3][f]
    x0 = 10.6 - 9.0 * w
    wedge = poly(x, y, [(x0, 11.4), (10.6, 11.4), (10.6, 11.4 - 5.0 * w - 0.6)])
    top = poly(x, y, [(x0, 11.4), (10.6, 11.4 - 5.0 * w - 0.6), (10.6, 11.4 - 5.0 * w - 1.6), (x0 + 0.8, 11.0)])
    layers = [(wedge, (246, 206, 72), 1), (top, (254, 230, 120), 0)]
    for cx, cy, r in ((8.6, 9.8, 0.7), (6.2, 10.6, 0.5), (9.6, 8.0, 0.45)):
        layers += [(wedge * circle(x, y, cx, cy, r), (214, 168, 52), 0)]
    return compose(layers, x, y, st)


def fish(x, y, f, st):
    if f < 2:
        body = ellipse(x, y, 5.6, 9.4, 4.2, 1.9)
        tail = poly(x, y, [(9.0, 9.4), (11.4, 7.6), (11.4, 11.2)])
        if f == 1:
            body = body * (1 - bite(x, y, 1.6, 9.0, 2.6))
        layers = [(np.maximum(body, tail), (120, 150, 186), 1),
                  (body * smooth(9.6, 10.6, y), (226, 232, 240), 0),
                  (body * circle(x, y, 3.0, 8.8, 0.45) * (f == 0), (30, 30, 40), 0),
                  (capsule(x, y, 5.0, 8.0, 7.6, 8.0, 0.18) * body, (80, 110, 150), 0)]
    else:
        spine = capsule(x, y, 2.8, 9.6, 9.4, 9.6, 0.22)
        ribs = np.zeros_like(x)
        for rx in (4.2, 5.6, 7.0, 8.2):
            ribs = np.maximum(ribs, capsule(x, y, rx, 8.2, rx + 0.4, 11.0, 0.18))
        head = ellipse(x, y, 2.4, 9.6, 1.3, 1.2) * (1 - ellipse(x, y, 2.4, 9.6, 0.7, 0.6))
        tail = poly(x, y, [(9.2, 9.6), (11.0, 8.4), (11.0, 10.8)])
        layers = [(np.clip(spine + ribs + head + tail, 0, 1), (232, 228, 214), 0)]
    return compose(layers, x, y, st)


def peanut(x, y, f, st):
    if f == 0:
        shell = np.clip(ellipse(x, y, 4.4, 9.6, 2.4, 1.8) + ellipse(x, y, 7.8, 9.6, 2.4, 1.8)
                        + ellipse(x, y, 6.1, 9.8, 1.4, 1.2), 0, 1)
        layers = [(shell, (214, 176, 120), 1)]
        for cx in (3.6, 5.0, 7.0, 8.6):
            layers += [(shell * capsule(x, y, cx, 8.4, cx, 10.8, 0.12), (180, 140, 90), 0)]
    elif f == 1:
        half = ellipse(x, y, 4.4, 10.2, 2.4, 1.2) * smooth(9.4, 9.9, y)
        layers = [(half, (214, 176, 120), 1), (ellipse(x, y, 4.4, 9.8, 1.6, 0.8), (196, 120, 80), 1),
                  (ellipse(x, y, 8.2, 10.4, 2.2, 1.0), (214, 176, 120), 1)]
    else:
        layers = [(ellipse(x, y, 3.6, 10.8, 1.8, 0.7) * smooth(10.2, 10.6, y), (214, 176, 120), 1),
                  (ellipse(x, y, 8.4, 10.8, 1.8, 0.7) * smooth(10.2, 10.6, y), (214, 176, 120), 1)]
    return compose(layers, x, y, st)


def berries(x, y, f, st):
    spots = [(4.2, 9.6), (6.2, 9.8), (8.2, 9.6), (5.2, 7.8), (7.2, 7.8)][:[5, 2, 1][f]]
    layers = [(capsule(x, y, 6.2, 7.0, 7.0, 4.8, 0.3), (90, 120, 60), 0),
              (ellipse(x, y, 8.2, 5.0, 1.5, 0.7), (90, 160, 70), 1)] if f < 2 else []
    for cx, cy in spots:
        c = circle(x, y, cx, cy, 1.25)
        layers += [(c, (82, 64, 168), 1), (c * circle(x, y, cx - 0.4, cy - 0.4, 0.35), (190, 180, 240), 0)]
    return compose(layers, x, y, st)


def fries(x, y, f, st):
    box = poly(x, y, [(3.2, 6.4), (8.8, 6.4), (8.0, 11.4), (4.0, 11.4)])
    layers = []
    for i, (fx, h) in enumerate(((4.0, 3.2), (5.0, 4.2), (6.0, 3.6), (7.0, 4.6), (8.0, 3.0))):
        if i < [5, 3, 0][f]:
            layers += [(poly(x, y, [(fx - 0.45, 7), (fx + 0.45, 7), (fx + 0.45 + 0.2 * (i - 2), 7 - h),
                                    (fx - 0.45 + 0.2 * (i - 2), 7 - h)]), (246, 206, 80), 1)]
    layers += [(box, (210, 52, 48), 1), (box * smooth(8.2, 8.8, y) * smooth(9.8, 9.2, y), (250, 220, 90), 0)]
    return compose(layers, x, y, st)


def bread(x, y, f, st):
    shape = np.clip(poly(x, y, [(2.4, 11.4), (9.6, 11.4), (9.6, 7.6), (2.4, 7.6)])
                    + circle(x, y, 4.2, 7.4, 2.0) + circle(x, y, 7.8, 7.4, 2.0), 0, 1)
    if f == 1:
        shape = shape * (1 - bite(x, y, 9.8, 7.0, 2.6))
    if f == 2:
        shape = poly(x, y, [(3.0, 11.4), (6.0, 11.4), (5.6, 9.8), (3.2, 10.0)])
    inner = shape * (1 - np.clip(1 - np.minimum.reduce([np.ones_like(x) * 9]) * 0, 0, 1))
    soft = np.clip(poly(x, y, [(3.2, 10.8), (8.8, 10.8), (8.8, 8.0), (3.2, 8.0)])
                   + circle(x, y, 4.2, 7.6, 1.3) + circle(x, y, 7.8, 7.6, 1.3), 0, 1) * shape
    layers = [(shape, (186, 120, 58), 1), (soft if f < 2 else shape * 0, (244, 216, 160), 1)]
    if f == 2:
        layers += [(circle(x, y, 8.0, 11.2, 0.4), (186, 120, 58), 0), (circle(x, y, 9.2, 11.3, 0.3), (244, 216, 160), 0)]
    return compose(layers, x, y, st)


def bananabread(x, y, f, st):
    """A thick slice of banana bread, end on: a domed, cracked dark-brown top over a golden crumb with flecks
    of banana, and a round of banana baked on top."""
    body = poly(x, y, [(1.6, 11.4), (10.4, 11.4), (10.4, 6.6), (1.6, 6.6)])
    dome = ellipse(x, y, 6.0, 7.0, 4.4, 3.4)
    shape = np.clip(body + dome * (y < 7.0), 0, 1)
    if f == 1:
        shape = shape * (1 - bite(x, y, 10.6, 6.2, 2.9))
    if f == 2:
        shape = np.clip(poly(x, y, [(2.4, 11.4), (6.2, 11.4), (5.8, 9.6), (2.8, 9.8)]) + circle(x, y, 8.4, 11.0, 0.7), 0, 1)
    crust = shape * np.clip(1 - np.clip((x - 2.4) * 2.2, 0, 1) * np.clip((10.0 - x) * 2.2, 0, 1) * smooth(6.4, 7.6, y), 0, 1)
    crack = shape * (np.abs(y - (5.4 + 0.4 * np.sin(x * 2.1))) < 0.22) * (x > 7.0) * (x < 9.2) * (f < 2) * (st != "pixel")
    flecks = shape * (1 - crust) * (np.sin(x * 4.7 + y * 2.3) * np.sin(y * 5.3 - x * 1.7) > (0.8 if st == "pixel" else 0.72))
    slice_ = ellipse(x, y, 5.4, 4.3, 1.7, 1.1) * (f == 0)
    layers = [(shape, (226, 176, 100), 1), (crust, (122, 72, 36), 1), (crack, (84, 46, 22), 0),
              (flecks, (160, 112, 58), 0), (slice_, (252, 234, 146), 0), (slice_ * ellipse(x, y, 5.4, 4.3, 0.6, 0.35), (200, 172, 96), 0)]
    return compose(layers, x, y, st)


def water(x, y, f, st):
    bowl = poly(x, y, [(1.6, 8.4), (10.4, 8.4), (9.0, 11.4), (3.0, 11.4)])
    rim = ellipse(x, y, 6.0, 8.4, 4.4, 0.9)
    level = [8.5, 9.4, 99][f]
    surf = ellipse(x, y, 6.0, level, 3.9 - (level - 8.5) * 0.6, 0.7) if f < 2 else np.zeros_like(x)
    layers = [(bowl, (90, 120, 170), 1), (rim, (150, 176, 214), 0), (rim * ellipse(x, y, 6, 8.5, 3.9, 0.65), (60, 80, 120), 0),
              (surf, (120, 196, 240), 0), (surf * ellipse(x, y, 4.6, level - 0.2, 1.0, 0.25), (230, 246, 255), 0)]
    return compose(layers, x, y, st)


def juice(x, y, f, st):
    if f < 2:
        squash = [0.0, 0.8][f]
        box = poly(x, y, [(4.0, 4.6 + squash), (8.0, 4.6 + squash * 1.4), (8.2, 11.4), (3.8, 11.4)])
        layers = [(box, (246, 150, 52), 1), (box * smooth(7.0, 7.6, y) * smooth(9.6, 9.0, y), (90, 170, 80), 0),
                  (box * circle(x, y, 6.0, 8.3, 0.9), (250, 210, 80), 0),
                  (capsule(x, y, 7.2, 4.6 + squash, 8.4, 2.0, 0.28), (240, 240, 250), 0)]
    else:
        flat = poly(x, y, [(2.6, 10.0), (9.4, 9.6), (9.6, 11.4), (2.4, 11.4)])
        layers = [(flat, (246, 150, 52), 1), (flat * smooth(10.2, 10.6, y), (90, 170, 80), 0),
                  (capsule(x, y, 9.0, 10.2, 10.8, 9.0, 0.25), (240, 240, 250), 0)]
    return compose(layers, x, y, st)


def laptop(x, y, f, st):
    """Props, not snacks: the tiny laptop pests type along on. Side view, keyboard on the left, lid tilted back,
    screen facing the pest (who stands to the left). Two frames of screen flicker."""
    base = poly(x, y, [(1.4, 9.3), (9.4, 9.3), (9.7, 11.4), (1.1, 11.4)])
    keys = base * smooth(10.3, 9.9, y) * (0.5 + 0.5 * (np.floor(x * 1.2) % 2))
    shell = capsule(x, y, 9.4, 10.3, 10.6, 4.2, 0.95)
    screen = capsule(x, y, 8.6, 9.4, 9.7, 4.6, 0.42)
    glow = [(140, 226, 255), (196, 246, 255)][f]
    spill = ellipse(x, y, 6.4, 9.4, 3.0, 0.45) * (0.4 if f == 0 else 0.65)
    layers = [(base, (150, 156, 172), 1), (keys, (206, 212, 226), 0), (shell, (84, 90, 108), 1),
              (screen, glow, 0), (spill * base, glow, 0)]
    return compose(layers, x, y, st)


PROPS = {"laptop": 2}

DRAW = {"laptop": laptop, "pizza": pizza, "cookie": cookie, "apple": apple, "cheese": cheese, "fish": fish, "peanut": peanut,
        "berries": berries, "fries": fries, "bread": bread, "bananabread": bananabread, "water": water, "juice": juice}


def painted_outline(im, scale):
    a = np.array(im)
    on = a[..., 3] > 0
    grown = on.copy()
    for _ in range(max(1, round(scale * 0.45))):
        g = grown.copy()
        g[1:] |= grown[:-1]
        g[:-1] |= grown[1:]
        g[:, 1:] |= grown[:, :-1]
        g[:, :-1] |= grown[:, 1:]
        grown = g
    ring = grown & ~on
    a[ring] = (*OUTLINE, 255)
    return Image.fromarray(a, "RGBA")


def frame(item, f, style, scale):
    fn = lambda x, y, st: DRAW[item](x, y, f, st)
    im = render(fn, LW, LH, style, scale)
    if style == "pixel":          # props get the pests' dark outline; snacks a darker shade of their own colour
        return painted_outline(im, 1) if item in PROPS else outlined(im)
    return painted_outline(im, scale)


def main():
    os.makedirs(os.path.join(ROOT, "frames"), exist_ok=True)
    anims, meta_items = {}, {}
    for item, (label, fixes, fav) in ITEMS.items():
        names = []
        for f in range(3):
            name = f"{item}_{f}"
            names.append(name)
            im = frame(item, f, "pixel", 1)
            im.save(os.path.join(ROOT, "frames", f"{name}_r.png"))
            im.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(ROOT, "frames", f"{name}_l.png"))
            for sc in SCALES:
                d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
                os.makedirs(d, exist_ok=True)
                pim = frame(item, f, "painted", sc)
                pim.save(os.path.join(d, f"{name}_r.png"), optimize=True)
                pim.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, f"{name}_l.png"), optimize=True)
        anims[item] = {"fps": 1, "frames": names}
        meta_items[item] = {"label": label, "fixes": fixes, "favourite_of": fav}
    for prop, nframes in PROPS.items():
        names = [f"{prop}_{f}" for f in range(nframes)]
        for f, name in enumerate(names):
            im = frame(prop, f, "pixel", 1)
            im.save(os.path.join(ROOT, "frames", f"{name}_r.png"))
            im.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(ROOT, "frames", f"{name}_l.png"))
            for sc in SCALES:
                d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
                pim = frame(prop, f, "painted", sc)
                pim.save(os.path.join(d, f"{name}_r.png"), optimize=True)
                pim.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, f"{name}_l.png"), optimize=True)
        anims[prop] = {"fps": 2, "frames": names}
    meta = {"name": "Snacks", "frame_size": [LW, LH], "animations": anims, "items": meta_items,
            "props": list(PROPS)}
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES}, f, indent=2)
    print(f"wrote {len(ITEMS)} snacks x 3 frames")


if __name__ == "__main__":
    main()

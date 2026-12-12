"""Painted decorations for the taskbar -> pets/_decor/styles/painted/ (and the decor list in pets/_decor/pet.json).

    python tools/paint_decor.py [kind ...]        (needs Pillow and numpy)

Drawn with the same paint kit as the pests, the cans and the ground (lit shapes, texture, a rim of moonlight and
the dark ink outline), so they sit in the same world. 36x48 logical frames standing on the bottom row, two
frames each: the second sways a little (the app swaps them in the wind, or when you poke one).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paintkit as pk  # noqa: E402
from paintkit import Canvas, rgb, lit, mask_poly, mask_ellipse, mask_line, blur, noise, streaks, lines_mask  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_decor")
SCALES = [2, 3, 4]
LW, LH = 36, 48
G = 47.4                                    # the ground line
OUTLINE = rgb("#09080d")
MOON = rgb("#a9c4ff")
LEAF_RIM = rgb("#c4e07a")

# id: (label, sign board box for the app's text, or None)
DECOR = {
    "tree": ("Leafy tree", None),
    "pine": ("Pine tree", None),
    "bush": ("Berry bush", None),
    "sunflower": ("Sunflower", None),
    "mushrooms": ("Mushrooms", None),
    "sign": ("Signpost", [5, 13, 31, 26]),
    "lamp": ("Street lamp", None),
    "bench": ("Park bench", None),
    "log": ("Mossy log", None),
    "birdhouse": ("Birdhouse", None),
}


def S():
    return pk.S


def tex(col, scale, seed, amt):
    """A colour with painterly mottling."""
    return col * (1 + amt * noise(S() * scale, seed))[..., None]


def bark(mask, base, seed, angle=90, rim=0.25):
    col = lit(mask, base, 0.5 * S(), amb=0.42, diff=0.85, rim=rim, rim_col=MOON)
    return col * (1 + 0.22 * streaks(angle, seed=seed, length=1.6, width=0.08))[..., None]


def leaf_clump(c, pts, base, seed, rim_col=LEAF_RIM, spread=0.16):
    """Many small lit cushions of leaves, back (dark) to front (light): reads as a painted canopy."""
    rng = np.random.default_rng(seed)
    pts = sorted(pts, key=lambda p: p[1])
    for i, (x, y, r) in enumerate(pts):
        k = 0.78 + 0.32 * i / max(1, len(pts) - 1) + rng.uniform(-spread, spread)
        m = mask_ellipse(x, y, r * 1.15, r * 0.95)
        col = lit(m, base * k, 0.45 * S(), amb=0.42, diff=0.9, rim=0.4, rim_col=rim_col, spec=0.08)
        c.paint(m, col * (1 + 0.16 * noise(S() * 0.18, seed + i))[..., None])


def canopy_points(cx, cy, rx, ry, n, seed, rmin=1.6, rmax=3.0):
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        a, d = rng.uniform(0, math.tau), math.sqrt(rng.uniform(0, 1))
        x, y = cx + math.cos(a) * rx * d, cy + math.sin(a) * ry * d
        out.append((x, y, rng.uniform(rmin, rmax) * (1.05 - 0.3 * d)))
    return out


def sway_pts(pts, f, top, amt=0.9):
    """Frame 1 leans the top a little, more the higher it is."""
    if not f:
        return pts
    return [(x + amt * max(0.0, (G - y) / (G - top)), y, r) for x, y, r in pts]


# ---------------------------------------------------------------- the decorations
def tree(f):
    c = Canvas()
    trunk = mask_poly([(15.6, G), (16.4, 30), (16.0, 24), (17.4, 22), (18.6, 24), (19.6, 22.6), (20.0, 30), (20.6, G),
                       (22.8, G + 0.2), (13.4, G + 0.2)])
    c.paint(trunk, bark(trunk, rgb("#6b4a35"), 3))
    pts = sway_pts(canopy_points(18.0, 15.0, 12.0, 10.5, 95, 11), f, 2.0)
    c.paint(mask_ellipse(18.0 + 0.5 * f, 15.5, 9.0, 7.5), rgb("#28432a"))             # the shade deep inside the crown, well within the leaves
    leaf_clump(c, pts, rgb("#4f8f3c"), 21)
    rng = np.random.default_rng(5)
    for _ in range(7):                                                                 # a few apples
        x, y = 18.0 + rng.uniform(-9, 9) + 0.6 * f, 15.0 + rng.uniform(-6, 8)
        m = mask_ellipse(x, y, 0.95, 0.9)
        c.paint(m, lit(m, rgb("#c8402e"), 0.2 * S(), amb=0.5, diff=0.8, spec=0.9, shine=14))
    return c.finish(OUTLINE)


def pine(f):
    c = Canvas()
    trunk = mask_poly([(16.8, G), (17.2, 36), (18.8, 36), (19.2, G), (20.4, G + 0.2), (15.6, G + 0.2)])
    c.paint(trunk, bark(trunk, rgb("#5e3f2c"), 4))
    tiers = [(39.5, 14.5, 9.0), (32.0, 12.0, 8.5), (25.0, 9.5, 8.0), (18.5, 7.0, 7.5), (12.5, 4.6, 6.5)]
    for i, (base, half, h) in enumerate(tiers):
        lean = 0.35 * f * (5 - i) / 5 + 0.25 * f
        pts = [(18 - half + lean * 0.3, base)]
        for k in range(1, 6):                                   # ragged lower edge: drooping branch tips
            x = 18 - half + 2 * half * k / 6 + lean * 0.3
            pts.append((x, base - (0.9 if k % 2 else -0.3)))
        pts += [(18 + half + lean * 0.3, base), (18 + lean + 0.6, base - h), (18 + lean - 0.6, base - h)]
        m = mask_poly(pts)
        col = lit(m, rgb("#2f6a4a") * (0.9 + 0.05 * i), 0.6 * S(), amb=0.4, diff=0.9, rim=0.45, rim_col=MOON)
        c.paint(m, col * (1 + 0.25 * streaks(115, seed=7 + i, length=0.9, width=0.06))[..., None])
        needles = lines_mask([((18 + lean * 0.6 + d * half * 0.9, base - 1.2 - abs(d) * 0.8),
                               (18 + lean * 0.6 + d * half * 0.9 + d * 1.4, base - 0.2)) for d in np.linspace(-1, 1, 9)], 0.16)
        c.paint(needles, rgb("#6fae7a"), 0.55, silhouette=False)
    top = mask_poly([(17.4 + f * 0.6, 4.2), (18.0 + f * 0.6, 1.6), (18.6 + f * 0.6, 4.2)])
    c.paint(top, lit(top, rgb("#3c7a55"), 0.2 * S(), rim=0.4, rim_col=MOON))
    return c.finish(OUTLINE)


def bush(f):
    c = Canvas()
    pts = sway_pts(canopy_points(18.0, 39.0, 13.0, 7.0, 60, 31, 1.5, 2.6), f, 31.0, 0.6)
    pts += [(x, G - 1.6, 1.8) for x in np.linspace(7.0, 29.0, 9)]              # cushions right down to the ground
    c.paint(mask_poly([(6.0, G), (4.8, 40.0), (10.0, 32.8), (18.0, 31.4), (26.0, 32.8), (31.2, 40.0), (30.0, G)]), rgb("#23402a"))
    leaf_clump(c, pts, rgb("#3f7d3a"), 33)
    rng = np.random.default_rng(9)
    for _ in range(16):
        x, y = 18 + rng.uniform(-11, 11), 39.5 + rng.uniform(-4.5, 5)
        x += 0.5 * f * (G - y) / 16
        m = mask_ellipse(x, y, 0.75, 0.72)
        c.paint(m, lit(m, rgb(rng.choice(["#b8303f", "#d2445a", "#7a2a5c"])), 0.15 * S(), amb=0.5, diff=0.8, spec=1.0, shine=18))
    return c.finish(OUTLINE)


def sunflower(f):
    c = Canvas()
    hx, hy = 18.0 + 1.0 * f, 10.0
    stem = mask_line([(18.0, G), (18.3, 34), (18.0 + 0.5 * f, 20), (hx, hy + 2)], 0.75)
    c.paint(stem, lit(stem, rgb("#4e8a3a"), 0.2 * S(), amb=0.5, diff=0.8, rim=0.3, rim_col=LEAF_RIM))
    for (x0, y0, x1, y1, side) in ((18.2, 33, 24.5, 29.5, 1), (18.1, 25, 11.5, 22.0, -1), (18.2, 40, 23.0, 38.0, 1)):
        x1 += 0.4 * f
        mid = ((x0 + x1) / 2, (y0 + y1) / 2 - 1.6)
        leaf = mask_poly([(x0, y0), mid, (x1, y1), ((x0 + x1) / 2 + side * 0.4, (y0 + y1) / 2 + 1.0)])
        c.paint(leaf, lit(leaf, rgb("#4f9440"), 0.3 * S(), amb=0.45, diff=0.85, rim=0.35, rim_col=LEAF_RIM))
        c.paint(mask_line([(x0, y0), (x1, y1)], 0.12, smooth=False), rgb("#2e5f2a"), 0.7, silhouette=False)
    for k in range(18):                                               # petals: a back ring and a front ring
        a = k / 18 * math.tau + (0.17 if k % 2 else 0)
        r0, r1 = 3.6, 8.0 if k % 2 == 0 else 7.2
        p0 = (hx + math.cos(a) * r0, hy + math.sin(a) * r0 * 0.92)
        p1 = (hx + math.cos(a) * r1, hy + math.sin(a) * r1 * 0.92)
        n = (-math.sin(a) * 1.0, math.cos(a) * 1.0)
        pm = mask_poly([(p0[0] + n[0], p0[1] + n[1]), (p1[0], p1[1]), (p0[0] - n[0], p0[1] - n[1])])
        shade = rgb("#f2b62c") if k % 2 else rgb("#ffd34a")
        c.paint(pm, lit(pm, shade, 0.25 * S(), amb=0.55, diff=0.75, rim=0.25, rim_col=rgb("#fff2b0")))
    head = mask_ellipse(hx, hy, 4.1, 3.9)
    c.paint(head, lit(head, rgb("#5a3418"), 0.6 * S(), amb=0.45, diff=0.8, spec=0.2) * (1 + 0.35 * noise(S() * 0.09, 51))[..., None])
    seeds = [(hx + math.cos(i * 2.4) * 0.4 * math.sqrt(i), hy + math.sin(i * 2.4) * 0.38 * math.sqrt(i)) for i in range(1, 90)]
    for x, y in seeds:
        c.paint(mask_ellipse(x, y, 0.14, 0.14), rgb("#2c1a10"), 0.8, silhouette=False)
    return c.finish(OUTLINE)


def toadstool(c, x, h, r, cap, glow=False, f=0):
    lean = 0.25 * f * h / 10
    stem = mask_poly([(x - r * 0.28, G), (x - r * 0.22 + lean, G - h), (x + r * 0.22 + lean, G - h), (x + r * 0.32, G)])
    c.paint(stem, lit(stem, rgb("#eee4cc"), 0.3 * S(), amb=0.55, diff=0.75) * (1 + 0.08 * noise(S() * 0.2, int(x)))[..., None])
    gill = mask_ellipse(x + lean, G - h + 0.3, r * 0.9, r * 0.22)
    c.paint(gill, rgb("#c9b79a"))
    capm = mask_poly([(x + lean - r, G - h + 0.4), (x + lean - r * 0.75, G - h - r * 0.55), (x + lean, G - h - r * 0.82),
                      (x + lean + r * 0.75, G - h - r * 0.55), (x + lean + r, G - h + 0.4)])
    if glow:
        c.paint(capm, lit(capm, rgb("#3fd8c0"), 0.4 * S(), amb=0.8, diff=0.5, spec=0.8, shine=8))
        c.glaze(blur(capm, S() * 0.8), rgb("#5ff0d8"), 0.45, mode="add")
        return
    c.paint(capm, lit(capm, rgb(cap), 0.45 * S(), amb=0.5, diff=0.8, spec=0.6, shine=10, rim=0.3, rim_col=MOON))
    rng = np.random.default_rng(int(x * 10))
    for _ in range(int(3 + r)):
        dx, dy = rng.uniform(-0.65, 0.65), rng.uniform(-0.62, -0.1)
        c.paint(mask_ellipse(x + lean + dx * r, G - h + dy * r, 0.22 * r ** 0.5, 0.17 * r ** 0.5), rgb("#f6efe0"))


def mushrooms(f):
    c = Canvas()
    blades = lines_mask([((x, G), (x + d + 0.4 * f, G - h)) for x, h, d in
                         ((7.5, 3.2, -0.6), (9.0, 2.4, 0.4), (13.6, 3.6, 0.5), (22.8, 2.8, -0.4), (28.0, 3.4, 0.6), (29.4, 2.2, -0.3))], 0.32)
    c.paint(blades, lit(blades, rgb("#5f9a3e"), 0.12 * S(), amb=0.7, diff=0.6))
    toadstool(c, 12.0, 8.5, 4.2, "#c63a2e", f=f)
    toadstool(c, 21.5, 12.5, 5.4, "#d1402f", f=f)
    toadstool(c, 27.6, 6.0, 3.0, "#d98a2c", f=f)
    toadstool(c, 16.8, 3.6, 1.6, None, glow=True, f=f)
    moss = mask_poly([(5, G + 0.3), (31, G + 0.3), (30, G - 1.1), (24, G - 1.6), (16, G - 1.2), (8, G - 1.5)])
    c.paint(moss, lit(moss, rgb("#4f7a3a"), 0.3 * S(), amb=0.45, diff=0.8, rim=0.3, rim_col=LEAF_RIM))
    return c.finish(OUTLINE)


def plank(c, x0, y0, x1, y1, seed, base="#a8763e", angle=0):
    m = mask_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], smooth=False)
    col = lit(m, rgb(base), 0.3 * S(), amb=0.5, diff=0.8, rim=0.2, rim_col=MOON)
    c.paint(m, col * (1 + 0.25 * streaks(angle, seed=seed, length=2.0, width=0.05))[..., None])
    return m


def sign(f):
    c = Canvas()
    lean = 0.3 * f
    post = mask_poly([(16.9, G), (17.0 + lean, 12.0), (19.2 + lean, 12.0), (19.3, G)], smooth=False)
    c.paint(post, bark(post, rgb("#6b4a2c"), 13))
    plank(c, 5.0 + lean, 13.0, 31.0 + lean, 19.6, 14)
    plank(c, 5.0 + lean, 19.4, 31.0 + lean, 26.0, 15, "#9c6c37")
    for x, y in ((6.4, 14.4), (29.6, 14.4), (6.4, 24.6), (29.6, 24.6)):
        m = mask_ellipse(x + lean, y, 0.42, 0.42)
        c.paint(m, lit(m, rgb("#8b8f99"), 0.1 * S(), spec=0.9, shine=20))
    grass = lines_mask([((x, G), (x + d + 0.3 * f, G - h)) for x, h, d in ((15.0, 2.6, -0.5), (16.2, 3.4, 0.2), (20.0, 3.0, 0.5), (21.0, 2.0, -0.2))], 0.3)
    c.paint(grass, lit(grass, rgb("#5f9a3e"), 0.12 * S(), amb=0.7, diff=0.6))
    return c.finish(OUTLINE)


def lamp(f):
    """An old iron street lamp, its lantern glowing warm (a touch brighter in frame 1: the flame flickers)."""
    c = Canvas()
    iron = rgb("#3b404c")
    base = mask_poly([(14.6, G), (15.4, 44.0), (16.6, 42.6), (19.4, 42.6), (20.6, 44.0), (21.4, G)])
    c.paint(base, lit(base, iron, 0.4 * S(), amb=0.45, diff=0.85, spec=0.6, shine=16, rim=0.4, rim_col=MOON))
    post = mask_poly([(17.2, 42.8), (17.4, 10.5), (18.6, 10.5), (18.8, 42.8)], smooth=False)
    c.paint(post, lit(post, iron, 0.3 * S(), amb=0.45, diff=0.85, spec=0.7, shine=18, rim=0.45, rim_col=MOON))
    for y in (30.0, 18.0):
        ring = mask_ellipse(18.0, y, 1.3, 0.5)
        c.paint(ring, lit(ring, iron, 0.15 * S(), spec=0.6))
    arm = mask_line([(18.0, 15.0), (21.0, 13.0), (22.2, 14.4)], 0.42)
    c.paint(arm, lit(arm, iron, 0.1 * S(), spec=0.5))
    cap = mask_poly([(13.6, 6.4), (18.0, 2.2), (22.4, 6.4)])
    c.paint(cap, lit(cap, iron, 0.4 * S(), amb=0.45, diff=0.85, spec=0.7, rim=0.4, rim_col=MOON))
    c.paint(mask_ellipse(18.0, 2.0, 0.6, 0.6), lit(mask_ellipse(18.0, 2.0, 0.6, 0.6), iron, 0.1 * S(), spec=0.8))
    glass = mask_poly([(14.6, 6.4), (21.4, 6.4), (20.4, 10.6), (15.6, 10.6)], smooth=False)
    warm = rgb("#ffd27a") * (1.08 if f else 1.0)
    c.paint(glass, lit(glass, warm, 0.6 * S(), amb=0.85, diff=0.3))
    core = blur(mask_ellipse(18.0, 8.4, 1.6, 1.8), S() * 0.9)
    c.glaze(core, rgb("#fff4d0"), 0.9 if f else 0.75, mode="add")
    c.paint(lines_mask([((18.0, 6.4), (18.0, 10.6)), ((15.6, 8.5), (20.4, 8.5))], 0.22), iron, 0.9)
    sill = mask_poly([(14.8, 10.5), (21.2, 10.5), (20.6, 11.4), (15.4, 11.4)], smooth=False)
    c.paint(sill, lit(sill, iron, 0.1 * S(), spec=0.5))
    # the lamp lights the top of its own post a little
    c.glaze(blur(mask_ellipse(18.0, 12.5, 1.8, 2.5), S() * 1.2), rgb("#ffcf80"), 0.35, mode="add")
    return c.finish(OUTLINE)


def bench(f):
    """A park bench: three seat slats, two back slats, iron legs and armrests."""
    c = Canvas()
    iron = rgb("#33373f")
    for x in (6.2, 29.8):                                            # legs and arms, iron
        leg = mask_line([(x - 0.8, G), (x, 39.2), (x + 0.1, 33.0)], 0.7)
        c.paint(leg, lit(leg, iron, 0.15 * S(), spec=0.6, rim=0.4, rim_col=MOON))
        arm = mask_line([(x + (1.6 if x < 18 else -1.6), 37.6), (x, 34.0), (x + (-0.6 if x < 18 else 0.6), 31.0)], 0.55)
        c.paint(arm, lit(arm, iron, 0.1 * S(), spec=0.5))
        foot = mask_ellipse(x - 0.8, G - 0.2, 1.3, 0.4)
        c.paint(foot, iron)
    for x in (10.5, 25.5):
        leg = mask_line([(x + 0.6, G), (x, 39.2)], 0.6)
        c.paint(leg, lit(leg, iron, 0.1 * S(), spec=0.5))
    for i, (y0, y1) in enumerate(((26.6, 28.6), (29.4, 31.4))):
        plank(c, 5.0, y0, 31.0, y1, 40 + i, "#9a6334")
    for x in (8.0, 28.0):
        post = mask_poly([(x - 0.5, 26.4), (x + 0.5, 26.4), (x + 0.5, 37.0), (x - 0.5, 37.0)], smooth=False)
        c.paint(post, lit(post, iron, 0.1 * S(), spec=0.5))
    for i, (y0, y1) in enumerate(((36.4, 37.6), (37.7, 38.9), (39.0, 40.2))):
        plank(c, 4.4, y0, 31.6, y1, 50 + i, "#a8703a" if i != 1 else "#99652f")
    if f:                                                             # a leaf blew onto it
        lf = mask_poly([(20.0, 36.4), (21.0, 35.6), (22.2, 36.0), (21.2, 36.6)])
        c.paint(lf, lit(lf, rgb("#d0782a"), 0.1 * S(), amb=0.6, diff=0.7))
    return c.finish(OUTLINE)


def log(f):
    """A fallen log, its top furred with moss, a cut end showing rings, little mushrooms and a fern sprig."""
    c = Canvas()
    body = mask_poly([(4.6, 37.6), (28.6, 36.8), (29.2, G - 0.4), (5.0, G)])
    c.paint(body, bark(body, rgb("#5e4230"), 61, angle=2))
    c.paint(mask_ellipse(4.8, 42.6, 1.8, 5.0), bark(mask_ellipse(4.8, 42.6, 1.8, 5.0), rgb("#4e3626"), 62, angle=2))
    end = mask_ellipse(28.9, 42.0, 2.6, 5.4)
    c.paint(end, lit(end, rgb("#c9a26e"), 0.4 * S(), amb=0.55, diff=0.75))
    for k in (1.0, 0.68, 0.4):
        ring = np.clip(mask_ellipse(28.9, 42.0, 2.6 * k, 5.4 * k) - mask_ellipse(28.9, 42.0, 2.6 * k - 0.22, 5.4 * k - 0.3), 0, 1)
        c.paint(ring, rgb("#8a6440"), 0.8, silhouette=False)
    c.paint(mask_line([(28.9, 42.0), (29.8, 39.8)], 0.12, smooth=False), rgb("#6e4c30"), 0.8, silhouette=False)
    rng = np.random.default_rng(66)
    pts = [(rng.uniform(6, 27), 37.4 + rng.uniform(-0.8, 0.6), rng.uniform(0.9, 1.7)) for _ in range(34)]
    leaf_clump(c, pts, rgb("#4f7a3a"), 67, rim_col=rgb("#9bc25a"), spread=0.1)
    for x, h, r, col in ((11.5, 3.0, 1.5, "#c63a2e"), (13.4, 2.0, 1.0, "#d98a2c")):
        stem = mask_line([(x, 36.6), (x, 36.6 - h)], 0.4, smooth=False)
        c.paint(stem, lit(stem, rgb("#eee4cc"), 0.1 * S()))
        cap = mask_poly([(x - r, 36.8 - h), (x, 36.6 - h - r * 0.8), (x + r, 36.8 - h)])
        c.paint(cap, lit(cap, rgb(col), 0.2 * S(), amb=0.55, diff=0.8, spec=0.5))
    fx = 22.0 + 0.6 * f
    frond = [((22.0, 36.4), (fx + 2.4, 30.0))]
    for t in np.linspace(0.15, 0.9, 7):
        px, py = 22.0 + (fx + 2.4 - 22.0) * t, 36.4 - 6.4 * t
        frond += [((px, py), (px - 1.4 * (1 - t) - 0.3, py - 0.2)), ((px, py), (px + 1.4 * (1 - t) + 0.3, py + 0.4))]
    fm = lines_mask(frond, 0.3)
    c.paint(fm, lit(fm, rgb("#6fae4a"), 0.1 * S(), amb=0.7, diff=0.6))
    return c.finish(OUTLINE)


def birdhouse(f):
    """A little birdhouse on a post, with a round door, a perch, and flowers at its foot."""
    c = Canvas()
    lean = 0.25 * f
    post = mask_poly([(16.9, G), (17.0 + lean, 24.0), (19.0 + lean, 24.0), (19.1, G)], smooth=False)
    c.paint(post, bark(post, rgb("#6b4a2c"), 71))
    body = mask_poly([(11.0 + lean, 25.0), (11.0 + lean, 14.0), (18.0 + lean, 8.6), (25.0 + lean, 14.0), (25.0 + lean, 25.0)], smooth=False)
    c.paint(body, lit(body, rgb("#e3c58c"), 0.5 * S(), amb=0.5, diff=0.8, rim=0.25, rim_col=MOON) *
            (1 + 0.2 * streaks(90, seed=72, length=1.8, width=0.05))[..., None])
    for x in (14.5, 18.0, 21.5):
        c.paint(mask_line([(x + lean, 14.0), (x + lean, 25.0)], 0.1, smooth=False), rgb("#a98858"), 0.7, silhouette=False)
    roof_l = mask_poly([(9.2 + lean, 15.4), (18.0 + lean, 7.6), (18.0 + lean, 9.4), (10.4 + lean, 16.4)])
    roof_r = mask_poly([(26.8 + lean, 15.4), (18.0 + lean, 7.6), (18.0 + lean, 9.4), (25.6 + lean, 16.4)])
    for m in (roof_l, roof_r):
        c.paint(m, lit(m, rgb("#2f6e7c"), 0.3 * S(), amb=0.45, diff=0.85, spec=0.3, rim=0.4, rim_col=MOON) *
                (1 + 0.18 * streaks(40, seed=73, length=0.8, width=0.05))[..., None])
    door = mask_ellipse(18.0 + lean, 17.6, 1.9, 1.9)
    c.paint(door, rgb("#1d1612"))
    perch = mask_line([(18.0 + lean, 21.4), (18.0 + lean + 2.4, 21.6)], 0.4, smooth=False)
    c.paint(perch, lit(perch, rgb("#7a5634"), 0.05 * S()))
    floor = mask_poly([(10.4 + lean, 25.0), (25.6 + lean, 25.0), (25.6 + lean, 26.0), (10.4 + lean, 26.0)], smooth=False)
    c.paint(floor, lit(floor, rgb("#8b6440"), 0.1 * S()))
    for x, h, col in ((13.6, 3.6, "#f1d36a"), (15.4, 2.6, "#e86a8a"), (20.8, 3.2, "#9a8af0"), (22.6, 2.4, "#f1d36a")):
        st = mask_line([(x, G), (x + 0.3 * f, G - h)], 0.2, smooth=False)
        c.paint(st, rgb("#4d8a34"))
        fl = mask_ellipse(x + 0.3 * f, G - h, 0.75, 0.6)
        c.paint(fl, lit(fl, rgb(col), 0.1 * S(), amb=0.7, diff=0.6))
        c.paint(mask_ellipse(x + 0.3 * f, G - h, 0.22, 0.2), rgb("#fff3c8"))
    return c.finish(OUTLINE)


DRAW = {"tree": tree, "pine": pine, "bush": bush, "sunflower": sunflower, "mushrooms": mushrooms, "sign": sign,
        "lamp": lamp, "bench": bench, "log": log, "birdhouse": birdhouse}


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    base = os.path.join(ROOT, "styles", "painted")
    for sc in SCALES:
        os.makedirs(os.path.join(base, "frames", str(sc)), exist_ok=True)
    anims, meta = {}, {}
    for kind, (label, board) in DECOR.items():
        names = [f"{kind}_0", f"{kind}_1"]
        anims[kind] = {"fps": 1, "frames": names}
        meta[kind] = {"label": label, **({"board": board} if board else {})}
        if only and kind not in only:
            continue
        for f, name in enumerate(names):
            with pk.grid(LW, LH, pk.BASE_S):
                prem = DRAW[kind](f)
            for sc in SCALES:
                d = os.path.join(base, "frames", str(sc))
                pk.to_sprite(prem, sc, OUTLINE).save(os.path.join(d, f"{name}_r.png"))
                pk.to_sprite(prem, sc, OUTLINE, flip=True).save(os.path.join(d, f"{name}_l.png"))
        print(f"  _decor: painted {kind}", flush=True)
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "Decorations", "frame_size": [LW, LH], "animations": anims, "decor": meta}, fh, indent=1)
    with open(os.path.join(base, "style.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES}, fh, indent=2)


if __name__ == "__main__":
    main()

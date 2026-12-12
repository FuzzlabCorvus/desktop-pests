"""Props scattered along the taskbar ground -> pets/_ground/styles/painted/frames/ (and their list in pet.json).

    python tools/paint_ground_props.py [ground ...]        (needs Pillow and numpy)

The ground strips themselves are plain and tile; these are placed one by one by the app (WeatherFx in Sky.cs)
at uneven gaps, never the same one twice in a row, so the scene doesn't repeat. Each prop has a plain frame and
a snowy one (snow on its tops); at night and in the rain the app tints them to match the strip. Same paint kit
as everything else: lit shapes, texture, a moonlit rim and the ink outline. Each prop's canvas is its own size;
its feet are 1.6 rows above the bottom, like the strips' ground line.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paintkit as pk  # noqa: E402
from paintkit import Canvas, rgb, lit, mask_poly, mask_ellipse, mask_line, blur, noise, streaks, lines_mask  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_ground")
SCALES = [2, 3, 4]
OUTLINE = rgb("#09080d")
MOON = rgb("#a9c4ff")
LEAF_RIM = rgb("#c4e07a")
SNOW = rgb("#f2f5fb")


def S():
    return pk.S


def box(x0, y0, x1, y1):
    return mask_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], smooth=False)


def metal(m, col, rad=0.3, spec=0.6):
    return lit(m, col, rad * S(), amb=0.45, diff=0.85, spec=spec, shine=16, rim=0.4, rim_col=MOON)


def wood(m, col, seed, angle=0):
    return lit(m, col, 0.3 * S(), amb=0.5, diff=0.8, rim=0.2, rim_col=MOON) * (1 + 0.24 * streaks(angle, seed=seed, length=1.8, width=0.05))[..., None]


def stripes(m, x0, y0, x1, y1, a, b, width=2.2, angle=1.0):
    """Diagonal hazard stripes (a, b) inside mask m."""
    yy, xx = np.mgrid[0:pk.H, 0:pk.W].astype(np.float32) / S()
    band = ((xx + yy * angle) / width).astype(int) % 2 == 0
    return np.where(band[..., None], a, b)


# ---------------------------------------------------------------- street
def hydrant(c, F, W):
    hx, k = W / 2, 3.3                                 # just taller than the cone
    def X(x): return hx + x * k
    def Y(y): return F - y * k
    red = rgb("#c8342c")
    body = mask_poly([(X(-1.0), Y(0.2)), (X(-1.0), Y(3.8)), (X(1.0), Y(3.8)), (X(1.0), Y(0.2))], smooth=False)
    c.paint(body, metal(body, red, 0.8, 0.5))
    dome = mask_ellipse(hx, Y(3.8), 1.25 * k, 0.9 * k)
    c.paint(dome, metal(dome, red, 0.7, 0.6))
    nut = mask_poly([(X(-0.28), Y(4.6)), (X(-0.18), Y(5.0)), (X(0.18), Y(5.0)), (X(0.28), Y(4.6))])
    c.paint(nut, metal(nut, rgb("#8f2621"), 0.2))
    for ry in (3.2, 1.0):
        ring = box(X(-1.3), Y(ry + 0.45), X(1.3), Y(ry))
        c.paint(ring, metal(ring, rgb("#a92c26"), 0.3, 0.4))
    for sx in (-1, 1):
        nz = mask_ellipse(X(sx * 1.3), Y(2.05), 0.55 * k, 0.5 * k)
        c.paint(nz, metal(nz, rgb("#b7302a"), 0.3))
        cap = mask_ellipse(X(sx * 1.55), Y(2.05), 0.22 * k, 0.36 * k)
        c.paint(cap, metal(cap, rgb("#9a2a24"), 0.2))
    base = box(X(-1.55), F, X(1.55), Y(0.55))
    c.paint(base, metal(base, rgb("#8e2620"), 0.3, 0.3))
    return [(hx, Y(4.4), 1.3 * k, 0.4 * k)]


def cone(c, F, W):
    kx, k = W / 2, 3.6
    def X(x): return kx + x * k
    def Y(y): return F - y * k
    m = mask_poly([(X(-1.2), Y(0.3)), (X(-0.25), Y(3.9)), (X(0.25), Y(3.9)), (X(1.2), Y(0.3))])
    c.paint(m, lit(m, rgb("#ee7a2a"), 0.8 * S(), amb=0.5, diff=0.8, spec=0.4, rim=0.3, rim_col=MOON))
    for y0, y1 in ((1.1, 1.55), (2.25, 2.65)):
        f0, f1 = 1.2 - y0 / 3.6 * 0.95, 1.2 - y1 / 3.6 * 0.95
        c.paint(mask_poly([(X(-f0), Y(y0)), (X(f0), Y(y0)), (X(f1), Y(y1)), (X(-f1), Y(y1))]), rgb("#f4f1ea"))
    cb = box(X(-1.7), F, X(1.7), Y(0.45))
    c.paint(cb, lit(cb, rgb("#c85a1e"), 0.4 * S()))
    return [(kx, Y(3.8), 0.45 * k, 0.22 * k)]


def barricade(c, F, W):
    """A sawhorse barricade: striped board, white legs, an amber lamp on top."""
    for x0, x1 in ((4.0, 7.0), (W - 4.0, W - 7.0)):
        for d in (-1.6, 1.6):
            leg = mask_line([(x0 + d, F), (x1 if x0 < W / 2 else x1, F - 12.0)], 0.9, smooth=False)
            c.paint(leg, lit(leg, rgb("#e9e6de"), 0.2 * S(), amb=0.55, diff=0.75, rim=0.3, rim_col=MOON))
    board = box(2.0, F - 13.6, W - 2.0, F - 9.8)
    c.paint(board, lit(board, rgb("#ffffff"), 0.3 * S(), amb=0.55, diff=0.75) * stripes(board, 0, 0, 0, 0, rgb("#f07a24"), rgb("#f6f3ec"), 2.4, -1.0))
    board2 = box(4.0, F - 7.2, W - 4.0, F - 5.6)
    c.paint(board2, lit(board2, rgb("#f6f3ec"), 0.2 * S()) * stripes(board2, 0, 0, 0, 0, rgb("#f07a24"), rgb("#f6f3ec"), 2.4, -1.0))
    lx = W - 7.0
    c.paint(box(lx - 0.4, F - 15.0, lx + 0.4, F - 13.5), rgb("#2b2d33"))
    lamp = mask_ellipse(lx, F - 16.0, 1.4, 1.2)
    c.paint(lamp, lit(lamp, rgb("#ffb43a"), 0.3 * S(), amb=0.8, diff=0.4, spec=0.9))
    c.glaze(blur(mask_ellipse(lx, F - 16.2, 0.7, 0.6), S() * 0.6), rgb("#fff0c0"), 0.8, mode="add")
    return [(W / 2, F - 13.7, W / 2 - 2.5, 0.55)]


def roadsign(c, F, W):
    """A folding road-works sign: an orange diamond with a little digger on it, on a stand."""
    cx, cy, r = W / 2, F - 15.5, 7.0
    for d in (-1, 1):
        leg = mask_line([(cx + d * 4.6, F), (cx + d * 0.6, F - 9.5)], 0.6, smooth=False)
        c.paint(leg, metal(leg, rgb("#7b808c"), 0.1))
    dia = mask_poly([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], smooth=False)
    c.paint(dia, lit(dia, rgb("#f08a22"), 0.5 * S(), amb=0.55, diff=0.75, spec=0.3, rim=0.3, rim_col=MOON))
    rim = np.clip(dia - mask_poly([(cx, cy - r + 1.0), (cx + r - 1.0, cy), (cx, cy + r - 1.0), (cx - r + 1.0, cy)], smooth=False), 0, 1)
    c.paint(rim, rgb("#1f1c20"))
    ink = rgb("#1f1c20")
    c.paint(mask_ellipse(cx - 1.2, cy - 2.6, 0.75, 0.75), ink)                          # a worker with a shovel
    c.paint(mask_line([(cx - 1.2, cy - 1.8), (cx - 0.4, cy + 0.8), (cx - 1.6, cy + 3.0)], 0.5), ink)
    c.paint(mask_line([(cx - 0.4, cy + 0.8), (cx + 0.6, cy + 3.0)], 0.5), ink)
    c.paint(mask_line([(cx - 1.0, cy - 0.8), (cx + 1.8, cy + 0.6)], 0.4), ink)
    c.paint(mask_line([(cx + 1.8, cy + 0.6), (cx + 2.6, cy + 2.8)], 0.3), ink)
    c.paint(mask_poly([(cx + 1.8, cy + 3.0), (cx + 3.6, cy + 3.0), (cx + 2.7, cy + 2.0)]), ink)
    return [(cx, cy - r + 0.8, 1.4, 0.6)]


def drum(c, F, W):
    """A construction drum: orange with white reflective bands, on a black rubber base."""
    cx = W / 2
    base = box(cx - 5.4, F - 1.4, cx + 5.4, F)
    c.paint(base, metal(base, rgb("#25262b"), 0.2, 0.2))
    body = mask_poly([(cx - 4.6, F - 1.2), (cx - 4.2, F - 13.0), (cx + 4.2, F - 13.0), (cx + 4.6, F - 1.2)])
    c.paint(body, lit(body, rgb("#f07020"), 0.9 * S(), amb=0.45, diff=0.9, spec=0.4, rim=0.3, rim_col=MOON))
    for y in (4.2, 8.6):
        band = box(cx - 4.6, F - y - 1.3, cx + 4.6, F - y)
        c.paint(band * body, lit(band, rgb("#f4f1ea"), 0.5 * S(), amb=0.6, diff=0.7, spec=0.5))
    top = mask_ellipse(cx, F - 13.0, 4.2, 0.9)
    c.paint(top, lit(top, rgb("#d9621c"), 0.2 * S()))
    return [(cx, F - 13.2, 4.0, 0.9)]


def wheelbarrow(c, F, W):
    """A wheelbarrow with a heap of sand."""
    wheel = mask_ellipse(W - 5.0, F - 2.6, 2.6, 2.6)
    c.paint(wheel, metal(wheel, rgb("#2a2b30"), 0.2, 0.3))
    c.paint(mask_ellipse(W - 5.0, F - 2.6, 0.7, 0.7), rgb("#8b8f99"))
    for x0 in (7.0, 10.0):
        leg = mask_line([(x0, F), (x0 + 1.0, F - 4.5)], 0.5, smooth=False)
        c.paint(leg, metal(leg, rgb("#3b404c"), 0.1))
    handle = mask_line([(1.5, F - 6.6), (W - 5.0, F - 2.6)], 0.5, smooth=False)
    c.paint(handle, metal(handle, rgb("#3b404c"), 0.1))
    c.paint(mask_ellipse(1.6, F - 6.7, 1.0, 0.6), rgb("#1f2024"))
    sand = mask_poly([(6.0, F - 9.6), (9.0, F - 12.2), (13.0, F - 13.0), (17.5, F - 11.4), (W - 4.0, F - 9.4)])
    c.paint(sand, lit(sand, rgb("#d7b77a"), 0.4 * S(), amb=0.55, diff=0.8) * (1 + 0.18 * noise(S() * 0.08, 81))[..., None])
    tray = mask_poly([(5.0, F - 10.0), (W - 2.6, F - 10.0), (W - 5.5, F - 4.2), (8.0, F - 4.2)])
    c.paint(tray, metal(tray, rgb("#3f8a5a"), 0.5, 0.5))
    c.paint(box(5.0, F - 10.2, W - 2.6, F - 9.6), rgb("#2f6a45"))
    shovel = mask_line([(13.0, F - 12.6), (19.5, F - 19.5)], 0.4, smooth=False)
    c.paint(shovel, wood(shovel, rgb("#8a6038"), 82, 45))
    blade = mask_poly([(11.6, F - 12.0), (13.6, F - 14.4), (15.0, F - 12.6), (13.0, F - 10.8)])
    c.paint(blade, metal(blade, rgb("#8b8f99"), 0.2, 0.7))
    return [(12.5, F - 12.6, 4.6, 0.8)]


def meter(c, F, W):
    """A parking meter."""
    cx = W / 2
    post = box(cx - 0.6, F, cx + 0.6, F - 13.0)
    c.paint(post, metal(post, rgb("#5a606c"), 0.2))
    c.paint(box(cx - 1.4, F, cx + 1.4, F - 0.8), rgb("#3b404c"))
    head = mask_poly([(cx - 2.6, F - 13.0), (cx - 2.8, F - 19.0), (cx - 1.8, F - 20.6), (cx + 1.8, F - 20.6), (cx + 2.8, F - 19.0), (cx + 2.6, F - 13.0)])
    c.paint(head, metal(head, rgb("#7d8491"), 0.5, 0.7))
    win = mask_ellipse(cx, F - 17.8, 1.7, 1.3)
    c.paint(win, lit(win, rgb("#d6e4ec"), 0.2 * S(), amb=0.7, diff=0.5, spec=0.9))
    c.paint(mask_line([(cx - 0.9, F - 17.4), (cx + 0.7, F - 18.4)], 0.22, smooth=False), rgb("#c8342c"))
    c.paint(box(cx - 0.9, F - 15.2, cx + 0.9, F - 14.6), rgb("#2a2d33"))
    return [(cx, F - 20.5, 2.0, 0.6)]


def newsbox(c, F, W):
    """A newspaper box on short legs."""
    for x in (3.0, W - 3.0):
        c.paint(box(x - 0.5, F, x + 0.5, F - 3.0), metal(box(x - 0.5, F, x + 0.5, F - 3.0), rgb("#2e4f86"), 0.1))
    body = box(1.8, F - 3.0, W - 1.8, F - 15.0)
    c.paint(body, metal(body, rgb("#3566a8"), 0.6, 0.4))
    win = box(3.4, F - 13.6, W - 3.4, F - 8.4)
    c.paint(win, lit(win, rgb("#cfdce4"), 0.3 * S(), amb=0.7, diff=0.5, spec=0.8))
    paper = box(4.2, F - 12.8, W - 4.2, F - 9.2)
    c.paint(paper, rgb("#ece6d6"))
    c.paint(lines_mask([((4.8, F - 11.8 + i * 0.8), (W - 4.8 - (i % 2) * 1.5, F - 11.8 + i * 0.8)) for i in range(4)], 0.16), rgb("#8a8478"), 0.9)
    c.paint(box(4.6, F - 6.6, W - 4.6, F - 5.6), rgb("#22385e"))
    top = box(1.4, F - 15.6, W - 1.4, F - 15.0)
    c.paint(top, metal(top, rgb("#2e4f86"), 0.1))
    return [(W / 2, F - 15.6, W / 2 - 1.2, 0.6)]


def bags(c, F, W):
    """Two tied trash bags."""
    for cx, r, h, seed in ((6.0, 4.6, 7.6, 91), (12.6, 3.8, 6.0, 92)):
        bag = mask_poly([(cx - r, F), (cx - r - 0.4, F - h * 0.5), (cx - r * 0.5, F - h * 0.95), (cx, F - h),
                         (cx + r * 0.5, F - h * 0.95), (cx + r + 0.3, F - h * 0.5), (cx + r, F)])
        c.paint(bag, lit(bag, rgb("#26272d"), 0.8 * S(), amb=0.35, diff=0.9, spec=0.9, shine=12, rim=0.5, rim_col=MOON) *
                (1 + 0.12 * streaks(80, seed=seed, length=1.0, width=0.08))[..., None])
        tie = mask_poly([(cx - 0.9, F - h - 1.8), (cx, F - h + 0.2), (cx + 0.9, F - h - 1.8)])
        c.paint(tie, lit(tie, rgb("#26272d"), 0.2 * S(), spec=0.8))
        c.paint(mask_line([(cx - 0.7, F - h - 0.3), (cx + 0.7, F - h - 0.3)], 0.3), rgb("#e2c53a"))
    return [(6.0, F - 7.4, 2.4, 0.7), (12.6, F - 5.9, 2.0, 0.6)]


# ---------------------------------------------------------------- grass
def flower(c, x, y, col, r=0.9, n=6):
    for k in range(n):
        a = k / n * math.tau
        m = mask_ellipse(x + math.cos(a) * r * 0.75, y + math.sin(a) * r * 0.6, r * 0.55, r * 0.42)
        c.paint(m, lit(m, rgb(col), 0.1 * S(), amb=0.75, diff=0.45))
    c.paint(mask_ellipse(x, y, r * 0.4, r * 0.36), rgb("#f2c23a"))


def stems(c, pts, F):
    m = lines_mask([((x, F), (x + d, y)) for x, y, d in pts], 0.3)
    c.paint(m, lit(m, rgb("#4d8a34"), 0.1 * S(), amb=0.7, diff=0.6))


def tuft(c, x, F, n=7, h=3.0, seed=0):
    rng = np.random.default_rng(seed)
    m = lines_mask([((x + rng.uniform(-1.6, 1.6), F), (x + rng.uniform(-2.6, 2.6), F - rng.uniform(h * 0.5, h))) for _ in range(n)], 0.28)
    c.paint(m, lit(m, rgb("#6cb043"), 0.1 * S(), amb=0.7, diff=0.6))


def daisies(c, F, W):
    tuft(c, W / 2, F, 12, 3.5, 1)
    heads = [(3.6, F - 7.5, -0.4), (6.8, F - 9.6, 0.2), (9.6, F - 6.4, 0.4), (W - 3.6, F - 8.2, 0.6)]
    stems(c, heads, F)
    for x, y, d in heads:
        flower(c, x + d, y, "#fbf8ef", 1.1, 8)
    return [(x + d, y - 0.8, 0.9, 0.35) for x, y, d in heads[:2]]


def tulips(c, F, W):
    tuft(c, W / 2, F, 8, 3.0, 2)
    heads = [(3.6, F - 9.0, -0.3, "#d9364a"), (6.6, F - 11.2, 0.1, "#f2c23a"), (9.4, F - 8.4, 0.4, "#e2577a")]
    stems(c, [(x, y, d) for x, y, d, _ in heads], F)
    for x, y, d, col in heads:
        x += d
        cup = mask_poly([(x - 1.2, y - 1.6), (x - 0.4, y - 0.8), (x, y - 1.8), (x + 0.4, y - 0.8), (x + 1.2, y - 1.6), (x + 1.0, y + 0.6), (x - 1.0, y + 0.6)])
        c.paint(cup, lit(cup, rgb(col), 0.2 * S(), amb=0.6, diff=0.7, spec=0.3))
        lf = mask_poly([(x - d, F), (x - d - 1.6, F - 4.0), (x - d + 0.2, F - 1.4)])
        c.paint(lf, lit(lf, rgb("#4f9440"), 0.1 * S()))
    return [(x + d, y - 1.4, 0.8, 0.35) for x, y, d, _ in heads]


def rock(c, F, W, mossy=False):
    m = mask_poly([(1.0, F), (1.6, F - 3.6), (4.6, F - 6.2), (9.0, F - 6.8), (W - 3.0, F - 4.6), (W - 1.0, F)])
    c.paint(m, lit(m, rgb("#8d8890"), 0.9 * S(), amb=0.42, diff=0.9, spec=0.2, rim=0.4, rim_col=MOON) * (1 + 0.16 * noise(S() * 0.12, 7))[..., None])
    if mossy:
        rng = np.random.default_rng(4)
        for i in range(14):
            x = rng.uniform(3, W - 4)
            mm = mask_ellipse(x, F - 5.6 + abs(x - W / 2) * 0.12 + rng.uniform(-0.4, 0.6), rng.uniform(1.0, 1.8), rng.uniform(0.6, 1.0))
            c.paint(mm, lit(mm, rgb("#4f7a3a"), 0.2 * S(), amb=0.45, diff=0.85, rim=0.3, rim_col=rgb("#9bc25a")))
    else:
        tuft(c, 2.0, F, 6, 2.6, 3)
        tuft(c, W - 2.4, F, 5, 2.2, 4)
        for x in (5.0, 7.0):
            for dx, dy in ((-0.35, 0), (0.35, 0), (0, -0.35)):
                cm = mask_ellipse(x + dx, F - 0.6 + dy, 0.4, 0.34)
                c.paint(cm, lit(cm, rgb("#3f8a3a"), 0.1 * S()))
    return [(8.0, F - 6.4, 4.2, 0.8)]


def wateringcan(c, F, W):
    green = rgb("#3f8a6a")
    body = mask_poly([(3.0, F), (3.4, F - 7.6), (10.0, F - 7.6), (10.4, F)])
    c.paint(body, metal(body, green, 0.6, 0.6))
    spout = mask_poly([(10.0, F - 2.0), (W - 1.0, F - 8.6), (W - 0.4, F - 7.8), (10.2, F - 0.8)])
    c.paint(spout, metal(spout, green, 0.2, 0.5))
    rose = mask_ellipse(W - 0.8, F - 8.4, 0.9, 1.2)
    c.paint(rose, metal(rose, rgb("#2f6a52"), 0.1))
    handle = np.clip(mask_ellipse(6.7, F - 7.6, 3.4, 3.0) - mask_ellipse(6.7, F - 7.6, 2.6, 2.3), 0, 1) * (mask_poly([(0, 0), (40, 0), (40, F - 7.8), (0, F - 7.8)], smooth=False))
    c.paint(handle, metal(handle, green, 0.1))
    c.paint(box(3.2, F - 5.6, 10.2, F - 4.8), rgb("#2f6a52"))
    tuft(c, 2.0, F, 5, 2.4, 5)
    return [(6.7, F - 10.4, 1.6, 0.5)]


def fence(c, F, W):
    """A few white pickets with a rail, a bit weathered."""
    paint = rgb("#efebe2")
    for y in (F - 4.0, F - 8.6):
        rail = box(1.0, y - 1.0, W - 1.0, y)
        c.paint(rail, wood(rail, paint * 0.92, 101))
    for i, x in enumerate(np.arange(2.6, W - 1.6, 3.2)):
        h = 11.5 + (0.6 if i % 2 else 0)
        p = mask_poly([(x - 1.0, F), (x - 1.0, F - h), (x, F - h - 1.4), (x + 1.0, F - h), (x + 1.0, F)], smooth=False)
        c.paint(p, wood(p, paint, 102 + i, 90))
    tuft(c, 3.0, F, 6, 2.8, 6)
    tuft(c, W - 6.0, F, 7, 3.4, 7)
    return [(x, F - 12.4, 1.0, 0.35) for x in np.arange(2.6, W - 1.6, 3.2)]


def dandelions(c, F, W):
    tuft(c, W / 2, F, 9, 3.0, 8)
    heads = [(3.0, F - 7.0, -0.2, "y"), (5.8, F - 9.8, 0.2, "puff"), (8.4, F - 6.2, 0.4, "y")]
    stems(c, [(x, y, d) for x, y, d, _ in heads], F)
    for x, y, d, k in heads:
        x += d
        if k == "y":
            m = mask_ellipse(x, y, 1.1, 0.9)
            c.paint(m, lit(m, rgb("#f5d03a"), 0.15 * S(), amb=0.7, diff=0.6))
        else:
            m = mask_ellipse(x, y, 1.9, 1.9)
            c.paint(m, lit(m, rgb("#f4f2ea"), 0.4 * S(), amb=0.75, diff=0.4), 0.9)
            c.paint(lines_mask([((x, y), (x + math.cos(a) * 1.8, y + math.sin(a) * 1.8)) for a in np.linspace(0, math.tau, 14, endpoint=False)], 0.1), rgb("#cfcac0"), 0.8, silhouette=False)
    return []


def flowerpot(c, F, W):
    cx = W / 2
    pot = mask_poly([(cx - 2.6, F), (cx - 3.4, F - 5.4), (cx + 3.4, F - 5.4), (cx + 2.6, F)])
    c.paint(pot, lit(pot, rgb("#c0663c"), 0.5 * S(), amb=0.5, diff=0.8, spec=0.2, rim=0.3, rim_col=MOON))
    lip = box(cx - 3.8, F - 6.4, cx + 3.8, F - 5.2)
    c.paint(lip, lit(lip, rgb("#b05a34"), 0.2 * S()))
    rng = np.random.default_rng(12)
    for i in range(10):
        m = mask_ellipse(cx + rng.uniform(-3.2, 3.2), F - 7.6 - rng.uniform(0, 2.4), rng.uniform(1.0, 1.6), rng.uniform(0.8, 1.2))
        c.paint(m, lit(m, rgb("#4a8a3c"), 0.2 * S(), amb=0.45, diff=0.85, rim=0.3, rim_col=LEAF_RIM))
    for x, y in ((cx - 1.6, F - 10.0), (cx + 1.4, F - 10.6), (cx + 0.2, F - 8.8)):
        flower(c, x, y, "#e2405a", 1.0, 6)
    return [(cx, F - 10.4, 3.0, 0.7)]


# ---------------------------------------------------------------- moss
def toadstools(c, F, W, glow=False):
    rng = np.random.default_rng(21 if not glow else 22)
    specs = ((4.0, 6.0, 2.6), (8.6, 8.4, 3.2), (W - 3.4, 4.0, 1.8)) if not glow else ((3.4, 3.6, 1.4), (6.0, 5.0, 1.8), (8.4, 2.8, 1.1))
    caps = []
    for x, h, r in specs:
        stem = mask_poly([(x - r * 0.3, F), (x - r * 0.24, F - h), (x + r * 0.24, F - h), (x + r * 0.34, F)])
        c.paint(stem, lit(stem, rgb("#eee4cc"), 0.2 * S(), amb=0.55, diff=0.75))
        cap = mask_poly([(x - r, F - h + 0.3), (x - r * 0.7, F - h - r * 0.55), (x, F - h - r * 0.8), (x + r * 0.7, F - h - r * 0.55), (x + r, F - h + 0.3)])
        if glow:
            c.paint(cap, lit(cap, rgb("#3fd8c0"), 0.3 * S(), amb=0.8, diff=0.5, spec=0.8, shine=8))
            c.glaze(blur(cap, S() * 0.8), rgb("#5ff0d8"), 0.5, mode="add")
        else:
            c.paint(cap, lit(cap, rgb("#c63a2e"), 0.4 * S(), amb=0.5, diff=0.8, spec=0.6, shine=10, rim=0.3, rim_col=MOON))
            for _ in range(int(2 + r)):
                c.paint(mask_ellipse(x + rng.uniform(-0.6, 0.6) * r, F - h - rng.uniform(0.1, 0.6) * r, 0.24 * r ** 0.5, 0.18 * r ** 0.5), rgb("#f6efe0"))
        caps.append((x, F - h - r * 0.6, r * 0.8, r * 0.3))
    moss_cushions(c, F, W, 23)
    return caps


def moss_cushions(c, F, W, seed, n=8):
    rng = np.random.default_rng(seed)
    for i in range(n):
        m = mask_ellipse(rng.uniform(1.5, W - 1.5), F - 0.4, rng.uniform(1.0, 2.0), rng.uniform(0.6, 1.0))
        c.paint(m, lit(m, rgb("#4f7a3a") * rng.uniform(0.85, 1.1), 0.2 * S(), amb=0.45, diff=0.85, rim=0.35, rim_col=rgb("#9bc25a")))


def fern(c, F, W):
    for k, (ang, ln) in enumerate(((-1.15, 11.0), (-1.5, 13.0), (-1.9, 10.5), (-0.75, 8.0), (-2.35, 8.5))):
        x0, y0 = W / 2, F
        segs = []
        tip = (x0 + math.cos(ang) * ln, y0 + math.sin(ang) * ln * 0.9)
        segs.append(((x0, y0), tip))
        for t in np.linspace(0.12, 0.92, 8):
            px, py = x0 + (tip[0] - x0) * t, y0 + (tip[1] - y0) * t
            l = 2.2 * (1 - t) + 0.4
            nx, ny = -math.sin(ang), math.cos(ang)
            segs += [((px, py), (px + nx * l + math.cos(ang) * 0.6, py + ny * l * 0.6 - 0.4)), ((px, py), (px - nx * l + math.cos(ang) * 0.6, py - ny * l * 0.6 - 0.4))]
        m = lines_mask(segs, 0.32)
        c.paint(m, lit(m, rgb("#5fa046") * (0.85 + 0.06 * k), 0.12 * S(), amb=0.7, diff=0.6))
    moss_cushions(c, F, W, 31, 5)
    return []


def stump(c, F, W):
    cx = W / 2
    body = mask_poly([(cx - 6.4, F), (cx - 5.4, F - 2.0), (cx - 5.0, F - 9.0), (cx + 5.0, F - 9.0), (cx + 5.4, F - 2.0), (cx + 6.6, F)])
    c.paint(body, lit(body, rgb("#5e4230"), 0.6 * S(), amb=0.42, diff=0.85, rim=0.3, rim_col=MOON) * (1 + 0.24 * streaks(90, seed=41, length=1.6, width=0.08))[..., None])
    top = mask_ellipse(cx, F - 9.0, 5.0, 1.4)
    c.paint(top, lit(top, rgb("#c9a26e"), 0.3 * S(), amb=0.55, diff=0.75))
    for k in (0.72, 0.45, 0.2):
        ring = np.clip(mask_ellipse(cx, F - 9.0, 5.0 * k, 1.4 * k) - mask_ellipse(cx, F - 9.0, 5.0 * k - 0.24, 1.4 * k - 0.12), 0, 1)
        c.paint(ring, rgb("#8a6440"), 0.8, silhouette=False)
    rng = np.random.default_rng(42)
    for i in range(9):
        m = mask_ellipse(cx + rng.uniform(-5.0, 5.0), F - rng.uniform(0.4, 5.0), rng.uniform(0.9, 1.6), rng.uniform(0.6, 1.0))
        c.paint(m, lit(m, rgb("#4f7a3a"), 0.2 * S(), amb=0.45, diff=0.85, rim=0.35, rim_col=rgb("#9bc25a")))
    for x, y in ((cx + 5.4, F - 6.0), (cx + 5.8, F - 4.4)):                        # bracket fungus
        m = mask_ellipse(x, y, 1.6, 0.6)
        c.paint(m, lit(m, rgb("#d8a65a"), 0.1 * S(), amb=0.6, diff=0.7))
    return [(cx, F - 9.3, 4.6, 1.0)]


def pinecones(c, F, W):
    twig = mask_line([(1.0, F - 0.6), (8.0, F - 1.6), (W - 1.0, F - 1.0)], 0.45)
    c.paint(twig, lit(twig, rgb("#6b4a35"), 0.1 * S(), rim=0.3, rim_col=MOON))
    c.paint(mask_line([(8.0, F - 1.6), (10.0, F - 3.4)], 0.3, smooth=False), rgb("#6b4a35"))
    for x, r in ((4.6, 1.6), (11.6, 1.9)):
        m = mask_ellipse(x, F - r * 0.9, r * 1.3, r)
        c.paint(m, lit(m, rgb("#7a5032"), 0.3 * S(), amb=0.45, diff=0.85, spec=0.2))
        c.paint(lines_mask([((x - r, F - r * 0.9 + d), (x + r, F - r * 0.9 + d * 0.4)) for d in (-0.6, 0.0, 0.6)], 0.14), rgb("#4b3020"), 0.8, silhouette=False)
    moss_cushions(c, F, W, 51, 4)
    return [(4.6, F - 2.6, 1.2, 0.35), (11.6, F - 3.4, 1.4, 0.4)]


def branch(c, F, W):
    b = mask_line([(1.0, F - 1.0), (9.0, F - 2.2), (16.0, F - 1.6), (W - 1.0, F - 2.8)], 1.0)
    c.paint(b, lit(b, rgb("#5e4230"), 0.2 * S(), amb=0.45, diff=0.85, rim=0.3, rim_col=MOON) * (1 + 0.2 * streaks(5, seed=61, length=1.4, width=0.06))[..., None])
    for (x0, y0, x1, y1) in ((9.0, F - 2.4, 11.6, F - 5.2), (16.0, F - 1.8, 15.0, F - 4.6)):
        s = mask_line([(x0, y0), (x1, y1)], 0.4, smooth=False)
        c.paint(s, lit(s, rgb("#5e4230"), 0.1 * S()))
    rng = np.random.default_rng(62)
    for i in range(6):                                                               # pale lichen
        m = mask_ellipse(rng.uniform(3, W - 3), F - 2.2 - rng.uniform(0, 0.6), 0.7, 0.4)
        c.paint(m, rgb("#b8c49a"), 0.9)
    moss_cushions(c, F, W, 63, 6)
    return [(9.0, F - 2.9, 3.0, 0.4), (19.0, F - 3.0, 3.0, 0.4)]


# (name, function, canvas width, canvas height); the ground's feet line is 1.6 rows above the bottom
PROPS = {
    "street": [("hydrant", hydrant, 12, 20), ("cone", cone, 10, 18), ("barricade", barricade, 30, 22), ("roadsign", roadsign, 18, 26),
               ("drum", drum, 14, 18), ("wheelbarrow", wheelbarrow, 26, 24), ("meter", meter, 10, 24), ("newsbox", newsbox, 14, 20),
               ("bags", bags, 18, 14)],
    "grass": [("daisies", daisies, 14, 14), ("tulips", tulips, 12, 16), ("rock", rock, 16, 10), ("wateringcan", wateringcan, 18, 14),
              ("fence", fence, 30, 18), ("dandelions", dandelions, 12, 14), ("flowerpot", flowerpot, 12, 16)],
    "moss": [("toadstools", toadstools, 14, 14), ("glowshrooms", lambda c, F, W: toadstools(c, F, W, glow=True), 11, 10),
             ("mossrock", lambda c, F, W: rock(c, F, W, mossy=True), 18, 11), ("fern", fern, 22, 16), ("stump", stump, 18, 14),
             ("pinecones", pinecones, 16, 8), ("branch", branch, 28, 9)],
}


def render(fn, w, h, snow):
    with pk.grid(w, h, pk.BASE_S):
        c = Canvas()
        F = h - 1.6
        caps = fn(c, F, w) or []
        if snow:
            for x, y, rx, ry in caps:
                m = mask_ellipse(x, y, rx, ry)
                c.paint(m, lit(m, SNOW, 0.3 * S(), amb=0.72, diff=0.45, rim=0.35, rim_col=rgb("#a9bdf0")))
            drift = mask_ellipse(w / 2, F + 0.4, w * 0.5, 0.9)
            c.paint(drift, lit(drift, SNOW, 0.3 * S(), amb=0.72, diff=0.45))
        return c.finish(OUTLINE)


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    base = os.path.join(ROOT, "styles", "painted", "frames")
    meta_path = os.path.join(ROOT, "pet.json")
    meta = json.load(open(meta_path, encoding="utf-8"))
    anims = meta["animations"]
    for k in [k for k in anims if k.startswith("prop_")]:
        del anims[k]
    meta["props"] = {}
    for ground, props in PROPS.items():
        meta["props"][ground] = [{"name": n, "w": w} for n, _, w, _ in props]
        for name, fn, w, h in props:
            for snow in (False, True):
                frame = f"prop_{ground}_{name}" + ("_snow" if snow else "")
                anims[frame] = {"fps": 1, "frames": [frame]}
                if only and ground not in only:
                    continue
                prem = render(fn, w, h, snow)
                for sc in SCALES:
                    os.makedirs(os.path.join(base, str(sc)), exist_ok=True)
                    pk.to_sprite(prem, sc, OUTLINE).save(os.path.join(base, str(sc), f"{frame}_r.png"))
                    pk.to_sprite(prem, sc, OUTLINE, flip=True).save(os.path.join(base, str(sc), f"{frame}_l.png"))
            print(f"  _ground: {ground} {name}", flush=True)
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)


if __name__ == "__main__":
    main()

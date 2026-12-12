"""Painted snacks (and the typing laptop) -> pets/_items/styles/painted/ at twice the detail.

    python tools/paint_items.py [item ...]        (needs Pillow and numpy)

Same paint kit as the pests, the decorations and the ground: lit shapes, texture, a moonlit rim and the ink
outline. Each snack has three frames: whole, bitten, and what's left. The frames are on the old 12x12 grid but
saved at twice the pixels ("detail": 2 in style.json), so they stay sharp when the Snacks tab and the bag show
them big; the app draws them at half size on the desktop. make_items.py still makes the pixel frames and the
snack list (pet.json).
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paintkit as pk  # noqa: E402
from paintkit import Canvas, rgb, lit, mask_poly, mask_ellipse, mask_line, blur, noise, streaks, lines_mask  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_items")
SCALES = [2, 3, 4]
DETAIL = 2
LW = LH = 12
MASTER = 48                                  # supersampling of the master, in pixels per grid unit
OUTLINE = rgb("#09080d")
MOON = rgb("#a9c4ff")
G = 11.4                                     # where things rest


def S():
    return pk.S


def L(m, col, rad=0.35, amb=0.48, diff=0.82, spec=0.0, shine=12, rim=0.3):
    return lit(m, rgb(col) if isinstance(col, str) else col, rad * S(), amb=amb, diff=diff, spec=spec, shine=shine, rim=rim, rim_col=MOON)


def tex(col, amt, scale, seed):
    return col * (1 + amt * noise(S() * scale, seed))[..., None]


def bite(m, x, y, r):
    """Take a round bite out of a mask."""
    return np.clip(m - mask_ellipse(x, y, r, r * 0.95), 0, 1)


def crumbs(c, pts, col):
    for x, y, r in pts:
        m = mask_ellipse(x, y, r, r * 0.8)
        c.paint(m, L(m, col, 0.1))


# ---------------------------------------------------------------- the snacks
def pizza(c, f):
    if f == 2:
        cr = mask_line([(7.4, 10.8), (10.2, 10.6)], 0.9)
        c.paint(cr, tex(L(cr, "#c4803e"), 0.15, 0.1, 1))
        crumbs(c, [(4.0, 11.0, 0.45), (5.6, 10.9, 0.4), (2.8, 11.1, 0.35)], "#e6aa46")
        return
    tri = mask_poly([(1.0, 9.6), (10.6, 6.0), (10.6, G), (3.0, G)])
    if f == 1:
        tri = bite(bite(bite(tri, 3.2, 9.6, 2.6), 5.0, 11.2, 1.6), 1.2, 9.8, 1.4)
    c.paint(tri, tex(L(tri, "#f4bc40", spec=0.25), 0.07, 0.3, 2))
    for x, y, r in ((7.0, 8.6, 0.95), (8.9, 10.2, 0.85), (5.4, 10.6, 0.7)):
        p = mask_ellipse(x, y, r, r * 0.92) * tri
        c.paint(p, L(p, "#c4342a", 0.2, spec=0.6, shine=16))
    crust = mask_line([(10.2, 6.2), (10.2, 11.0)], 1.05)
    c.paint(crust, tex(L(crust, "#c4803e", 0.4), 0.08, 0.3, 3))


def cookie(c, f):
    if f == 2:
        crumbs(c, [(6.8, 10.8, 1.0), (4.6, 11.0, 0.55), (3.4, 11.1, 0.4), (8.6, 11.0, 0.45)], "#c9924e")
        return
    disc = mask_ellipse(6.0, 9.4, 4.6, 2.2)
    if f == 1:
        disc = bite(bite(disc, 2.0, 8.8, 1.5), 2.6, 10.6, 1.1)
    c.paint(disc, tex(L(disc, "#cf9550", 0.6, spec=0.1), 0.09, 0.3, 4))
    for x, y in ((4.6, 8.8), (6.8, 8.4), (8.0, 9.8), (5.6, 10.2), (7.4, 9.2)):
        m = mask_ellipse(x, y, 0.55, 0.42) * disc
        c.paint(m, L(m, "#4a2a18", 0.1, spec=0.4))


def apple(c, f):
    if f == 2:
        core = mask_poly([(5.4, G), (5.0, 9.6), (5.6, 8.2), (5.2, 6.6), (6.8, 6.6), (6.4, 8.2), (7.0, 9.6), (6.6, G)])
        c.paint(core, tex(L(core, "#f2e6c4"), 0.1, 0.1, 5))
        for y0, y1 in ((G, 10.4), (6.6, 5.8)):
            cap = mask_poly([(4.9, y0), (7.1, y0), (6.6, y1), (5.4, y1)])
            c.paint(cap, L(cap, "#c8302a", 0.15, spec=0.4))
        c.paint(mask_line([(6.0, 5.8), (6.3, 4.4)], 0.22), rgb("#5a3a20"))
        for y in (8.6, 9.4):
            c.paint(mask_ellipse(6.0, y, 0.25, 0.35), rgb("#4a2a18"))
        return
    body = np.clip(mask_ellipse(5.3, 8.3, 3.2, 3.1) + mask_ellipse(6.9, 8.3, 3.2, 3.1), 0, 1)
    flesh = None
    if f == 1:
        flesh = body * mask_ellipse(9.6, 8.0, 1.9, 2.0)
        body = bite(body, 10.0, 8.0, 1.8)
    c.paint(body, L(body, "#d23a30", 0.9, spec=0.8, shine=20, rim=0.35))
    c.paint(mask_ellipse(4.6, 6.9, 0.7, 0.45), rgb("#ffd6c8"), 0.7, silhouette=False)
    if flesh is not None:
        fm = np.clip(flesh - mask_ellipse(10.0, 8.0, 1.8, 1.71), 0, 1)
        c.paint(mask_ellipse(8.9, 8.0, 0.9, 1.7) * body, L(mask_ellipse(8.9, 8.0, 0.9, 1.7) * body, "#f3e6c0", 0.2))
    stem = mask_line([(6.1, 5.4), (6.5, 3.6)], 0.28)
    c.paint(stem, rgb("#5a3a20"))
    leaf = mask_poly([(6.5, 4.2), (8.2, 3.2), (9.0, 3.8), (7.6, 4.8)])
    c.paint(leaf, L(leaf, "#5aa040", 0.2, rim=0.3))


def cheese(c, f):
    pts = {0: [(1.2, G), (11.0, G), (11.0, 7.0)], 1: [(4.6, G), (11.0, G), (11.0, 7.0)], 2: [(8.4, G), (11.0, G), (11.0, 9.6)]}[f]
    w = mask_poly(pts)
    c.paint(w, tex(L(w, "#f2c84a", 0.6, spec=0.2), 0.05, 0.35, 6))
    rind = mask_poly([(pts[0][0], G - 0.9), (11.0, G - 0.9), (11.0, G), (pts[0][0], G)]) * w
    c.paint(rind, L(rind, "#e0a830", 0.1))
    for x, y, r in ((8.4, 9.6, 0.6), (9.8, 8.6, 0.45), (6.4, 10.4, 0.5), (9.9, 10.4, 0.4)):
        m = mask_ellipse(x, y, r, r * 0.85) * w
        c.paint(m, L(m, "#c8962a", 0.1), 1.0)


def fish(c, f):
    if f == 2:
        bones = [((2.6, 9.2), (9.2, 9.2))] + [((x, 9.2), (x + 0.3, 7.8)) for x in (4.0, 5.2, 6.4, 7.6)] + [((x, 9.2), (x + 0.3, 10.6)) for x in (4.0, 5.2, 6.4, 7.6)]
        bm = lines_mask(bones, 0.22)
        c.paint(bm, L(bm, "#ece6da", 0.05, amb=0.7))
        head = np.clip(mask_ellipse(2.4, 9.2, 1.3, 1.1) - mask_ellipse(2.4, 9.2, 0.8, 0.65), 0, 1)
        c.paint(head, rgb("#ece6da"))
        tail = mask_poly([(9.0, 9.2), (10.8, 8.0), (10.4, 9.2), (10.8, 10.4)])
        c.paint(tail, rgb("#ece6da"))
        return
    body = mask_ellipse(5.6, 9.2, 4.2, 1.8)
    tail = mask_poly([(9.0, 9.2), (11.2, 7.6), (10.6, 9.2), (11.2, 10.8)])
    if f == 1:
        body = bite(body, 1.4, 9.2, 1.9)
    c.paint(tail, L(tail, "#7a9ab8", 0.2, spec=0.4))
    c.paint(body, L(body, "#a8c0d8", 0.7, spec=0.9, shine=24, rim=0.35))
    belly = mask_ellipse(5.4, 10.1, 3.4, 0.8) * body
    c.paint(belly, rgb("#e2ecf4"), 0.8)
    for x in np.arange(4.0, 8.6, 0.9):
        c.paint(mask_ellipse(x, 8.6, 0.35, 0.25) * body, rgb("#6f8fb0"), 0.6, silhouette=False)
    fin = mask_poly([(5.0, 7.6), (6.6, 6.8), (7.2, 7.8)])
    c.paint(fin, L(fin, "#7a9ab8", 0.1))
    if f == 0:
        c.paint(mask_ellipse(2.6, 8.8, 0.45, 0.45), rgb("#1a1a22"))
        c.paint(mask_ellipse(2.5, 8.7, 0.15, 0.15), rgb("#ffffff"))


def peanut(c, f):
    if f == 2:
        for cx in (4.0, 7.8):
            half = np.clip(mask_ellipse(cx, 10.6, 1.8, 0.9) - mask_ellipse(cx, 10.3, 1.5, 0.6), 0, 1)
            c.paint(half, tex(L(half, "#cfa66c", 0.1), 0.2, 0.2, 7))
        return
    shell = np.clip(mask_ellipse(4.4, 9.6, 2.4, 1.7) + mask_ellipse(7.6, 9.6, 2.4, 1.8) + mask_ellipse(6.0, 9.6, 1.6, 1.3), 0, 1)
    if f == 1:
        shell = np.clip(shell - mask_poly([(6.0, 7.0), (11.0, 7.0), (11.0, 12.0), (6.4, 12.0)]), 0, 1)
        nut = mask_ellipse(7.2, 9.7, 1.4, 1.1)
        c.paint(nut, L(nut, "#c87a4a", 0.3, spec=0.3))
    c.paint(shell, tex(L(shell, "#d9b27a", 0.5), 0.08, 0.3, 8))
    c.paint(lines_mask([((x, 8.2), (x + 0.4, 11.0)) for x in (3.2, 4.4, 5.6, 7.0, 8.2, 9.2)], 0.12) * shell, rgb("#b08850"), 0.7, silhouette=False)


def berries(c, f):
    pos = {0: [(4.6, 9.6), (6.4, 9.8), (8.2, 9.6), (5.4, 8.0), (7.3, 8.1), (6.3, 6.6), (4.0, 7.9), (8.6, 8.0)],
           1: [(5.0, 9.8), (6.8, 9.8), (5.9, 8.2)], 2: [(6.0, 10.2)]}[f]
    if f < 2:
        st = mask_line([(6.3, 6.4 if f == 0 else 8.0), (6.8, 4.2), (7.8, 3.6)], 0.24)
        c.paint(st, rgb("#4a6a2a"))
        leaf = mask_poly([(7.0, 4.0), (9.4, 3.0), (10.2, 3.8), (8.6, 4.6)])
        c.paint(leaf, L(leaf, "#5aa040", 0.15))
    for x, y in pos:
        m = mask_ellipse(x, y, 1.05, 1.0)
        c.paint(m, L(m, "#5a3a9a", 0.25, spec=1.0, shine=22, rim=0.35))


def fries(c, f):
    sticks = {0: [(4.4, 3.4, -0.3), (5.4, 2.6, 0.0), (6.4, 3.0, 0.2), (7.4, 2.4, 0.3), (8.2, 3.6, 0.5), (5.9, 3.8, 0.1), (6.9, 3.6, -0.1)],
              1: [(5.2, 3.6, -0.2), (6.6, 3.0, 0.2), (7.6, 4.0, 0.4)], 2: []}[f]
    for x, top, lean in sticks:
        s = mask_poly([(x - 0.42, 7.6), (x - 0.42 + lean, top), (x + 0.42 + lean, top), (x + 0.42, 7.6)])
        c.paint(s, L(s, "#f6cc4a", 0.15, spec=0.2))
    box = mask_poly([(3.6, 6.6), (9.0, 6.6), (8.4, G), (4.2, G)])
    c.paint(box, L(box, "#d8342c", 0.5, spec=0.3, rim=0.3))
    band = mask_poly([(3.8, 8.6), (8.8, 8.6), (8.7, 9.4), (3.9, 9.4)]) * box
    c.paint(band, L(band, "#f6cc4a", 0.15))


def bread(c, f):
    if f == 2:
        crumbs(c, [(5.4, 10.8, 0.95), (7.4, 11.0, 0.5), (8.4, 11.1, 0.35)], "#c08a4a")
        return
    slice_ = np.clip(mask_ellipse(4.6, 6.4, 2.6, 2.2) + mask_ellipse(7.4, 6.4, 2.6, 2.2) + mask_poly([(2.4, 6.6), (9.6, 6.6), (9.6, G), (2.4, G)], smooth=False), 0, 1)
    if f == 1:
        slice_ = bite(bite(slice_, 9.8, 5.2, 1.6), 10.2, 7.4, 1.2)
    c.paint(slice_, L(slice_, "#b8763a", 0.5, rim=0.3))
    crumb = np.clip(mask_ellipse(4.6, 6.6, 2.0, 1.6) + mask_ellipse(7.4, 6.6, 2.0, 1.6) + mask_poly([(3.1, 6.8), (8.9, 6.8), (8.9, G - 0.7), (3.1, G - 0.7)], smooth=False), 0, 1) * slice_
    c.paint(crumb, tex(L(crumb, "#f0d8a4", 0.3, amb=0.6), 0.08, 0.25, 9))


def bananabread(c, f):
    if f == 2:
        crumbs(c, [(4.6, 10.8, 1.1), (6.8, 10.9, 0.55), (7.8, 11.1, 0.4)], "#8a5a30")
        return
    loaf = np.clip(mask_ellipse(6.0, 7.2, 4.6, 2.6) + mask_poly([(1.4, 7.4), (10.6, 7.4), (10.4, G), (1.6, G)], smooth=False), 0, 1)
    if f == 1:
        loaf = bite(bite(loaf, 10.6, 6.6, 1.8), 10.8, 9.2, 1.4)
    c.paint(loaf, L(loaf, "#7a4a24", 0.6, spec=0.2, rim=0.3) * (1 + 0.15 * streaks(80, seed=10, length=0.6, width=0.05))[..., None])
    crumb = mask_poly([(2.4, 8.4), (9.6, 8.4), (9.6, G - 0.6), (2.4, G - 0.6)]) * loaf
    c.paint(crumb, tex(L(crumb, "#d6a868", 0.3, amb=0.6), 0.08, 0.25, 11))
    rng = np.random.default_rng(12)
    for _ in range(8):
        c.paint(mask_ellipse(rng.uniform(3, 9), rng.uniform(8.8, 10.6), 0.22, 0.16) * crumb, rgb("#5a3418"), 0.9, silhouette=False)
    c.paint(mask_line([(4.2, 5.4), (5.4, 6.2), (6.8, 5.6)], 0.16) * loaf, rgb("#4a2a14"), 0.8, silhouette=False)
    ban = mask_ellipse(6.0, 4.8, 1.5, 0.75)
    c.paint(ban, L(ban, "#f6dc7a", 0.2, spec=0.3))
    c.paint(mask_ellipse(6.0, 4.7, 0.5, 0.25), rgb("#d9b44a"), 0.8, silhouette=False)


def water(c, f):
    bowl = mask_poly([(1.4, 8.0), (10.6, 8.0), (9.4, G), (2.6, G)])
    c.paint(bowl, L(bowl, "#4a6aa8", 0.6, spec=0.6, shine=18, rim=0.35))
    rim = mask_ellipse(6.0, 8.0, 4.6, 0.95)
    c.paint(rim, L(rim, "#5a7cbc", 0.2, spec=0.5))
    inner = mask_ellipse(6.0, 8.05, 4.0, 0.65)
    c.paint(inner, rgb("#2c3e66"))
    if f < 2:
        w = mask_ellipse(6.0, 8.15 + (0.15 if f == 1 else 0), 3.6 if f == 0 else 2.8, 0.5)
        c.paint(w, L(w, "#8fd0f0", 0.2, amb=0.7, spec=1.0, shine=30))
        c.paint(mask_line([(4.0, 8.0), (5.6, 7.95)], 0.12) * w, rgb("#ffffff"), 0.9, silhouette=False)


def juice(c, f):
    if f == 2:
        flat = mask_poly([(1.6, G), (1.8, 10.0), (9.6, 9.6), (10.2, G)])
        c.paint(flat, L(flat, "#ee8a2a", 0.2, spec=0.2))
        c.paint(mask_poly([(4.0, 10.0), (7.4, 9.9), (7.4, 10.9), (4.0, 11.0)]) * flat, rgb("#5aa040"), 0.9)
        c.paint(mask_line([(9.6, 9.8), (11.2, 8.6)], 0.18), rgb("#f4f1ea"))
        return
    squeeze = 0.35 if f == 1 else 0.0
    box = mask_poly([(3.4 + squeeze, 4.6), (8.4 - squeeze, 4.6), (8.4, G), (3.4, G)])
    c.paint(box, L(box, "#ee8a2a", 0.6, spec=0.3, rim=0.3))
    top = mask_poly([(3.4 + squeeze, 4.6), (8.4 - squeeze, 4.6), (8.0 - squeeze, 3.8), (3.8 + squeeze, 3.8)])
    c.paint(top, L(top, "#d9741c", 0.1))
    lab = mask_ellipse(5.9, 8.4, 1.6, 1.5) * box
    c.paint(lab, L(lab, "#5aa040", 0.2))
    c.paint(mask_ellipse(5.9, 8.4, 0.75, 0.7) * box, L(mask_ellipse(5.9, 8.4, 0.75, 0.7) * box, "#f6d040", 0.1))
    straw = mask_line([(7.0, 4.0), (7.6, 1.2), (8.6, 0.6)], 0.24)
    c.paint(straw, L(straw, "#f4f1ea", 0.05, amb=0.7))


def laptop(c, f):
    """Not a snack: the tiny laptop pests type along on (side view, keyboard to the left, screen facing the pest)."""
    base = mask_poly([(1.4, 9.3), (9.4, 9.3), (9.7, G), (1.1, G)])
    c.paint(base, L(base, "#9aa0b0", 0.3, spec=0.6, shine=18, rim=0.35))
    keys = lines_mask([((x, 9.6), (x + 0.5, 9.6)) for x in np.arange(2.0, 8.6, 0.85)], 0.2) * base
    c.paint(keys, rgb("#d0d6e2"), 0.9, silhouette=False)
    shell = mask_line([(9.4, 10.3), (10.6, 4.2)], 0.95)
    c.paint(shell, L(shell, "#545a6c", 0.2, spec=0.6, rim=0.4))
    glow = rgb(["#8ce2ff", "#c4f6ff"][f])
    screen = mask_line([(8.6, 9.4), (9.7, 4.6)], 0.42)
    c.paint(screen, L(screen, glow, 0.1, amb=0.9, diff=0.3))
    spill = blur(mask_ellipse(6.4, 9.4, 3.0, 0.45), S() * 0.3) * base
    c.glaze(spill, glow, 0.35 if f == 0 else 0.55, mode="add")


DRAW = {"pizza": pizza, "cookie": cookie, "apple": apple, "cheese": cheese, "fish": fish, "peanut": peanut, "berries": berries,
        "fries": fries, "bread": bread, "bananabread": bananabread, "water": water, "juice": juice}
PROPS = {"laptop": (laptop, 2)}


def render(fn, f):
    with pk.grid(LW, LH, MASTER):
        c = Canvas()
        fn(c, f)
        return c.finish(OUTLINE)


def save(prem, name):
    for sc in SCALES:
        d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
        os.makedirs(d, exist_ok=True)
        k = sc * DETAIL * MASTER / MASTER
        # to_sprite sizes from the master: (master px / BASE_S) * scale, so pass the scale that gives 12*sc*DETAIL px
        s = sc * DETAIL * pk.BASE_S / MASTER
        pk.to_sprite(prem, s, OUTLINE).save(os.path.join(d, f"{name}_r.png"))
        pk.to_sprite(prem, s, OUTLINE, flip=True).save(os.path.join(d, f"{name}_l.png"))


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    for item, fn in DRAW.items():
        if only and item not in only:
            continue
        for f in range(3):
            save(render(fn, f), f"{item}_{f}")
        print(f"  _items: painted {item}", flush=True)
    for prop, (fn, n) in PROPS.items():
        if only and prop not in only:
            continue
        for f in range(n):
            save(render(fn, f), f"{prop}_{f}")
        print(f"  _items: painted {prop}", flush=True)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES, "detail": DETAIL}, fh, indent=2)


if __name__ == "__main__":
    main()

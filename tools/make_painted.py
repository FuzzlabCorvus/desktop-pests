"""
Painted fantasy style for Desktop Pests: every pest and the trash can.

Run:  python tools/make_painted.py          (needs numpy + Pillow: pip install numpy pillow)
      python tools/make_painted.py --quick  (scale 4 only, for fast previews)

Writes pets/<pest>/styles/painted/ and pets/_trashcan/styles/painted/ with the same frame names the
pixel-art versions use, pre-rendered at every size the app can ask for (scale 2, 3, 4 and 6).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

import paintkit as pk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paintkit import (S, W, H, Canvas, rgb, lit, mask_poly, mask_ellipse, mask_line, taper_poly, feather,
                      rotate, mirror_x, blur, noise, streaks, lines_mask, polys_mask, catmull, to_sprite, preview)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets")
SCALES = [2, 3, 4]             # the app picks the nearest; 6 = scale 3 zoomed 2x

# ---------------------------------------------------------------- palette (moonlit fantasy)
OUTLINE = rgb("#09080d")
INK = rgb("#0f0f18")
FEATHER = rgb("#17171f")
FEATHER_LIGHT = rgb("#34374a")
TEAL = rgb("#2f6e7c")
VIOLET = rgb("#5a4590")
MOON = rgb("#a9c4ff")
WARM = rgb("#6b4a35")
BEAK = rgb("#2a2a33")
BEAK_HI = rgb("#8b8fa3")
LEG = rgb("#2c2c35")
EYE = rgb("#ffb43a")
EYE_DEEP = rgb("#c4561b")
GOLD = rgb("#f2c45a")
GOLD_DEEP = rgb("#9a6420")
GEM = rgb("#46e0c8")


# ================================================================= birds (crow, magpie, seagull)

BIRDS = {
    "crow": dict(body=FEATHER, body_edge=FEATHER_LIGHT, head=FEATHER, head_edge=FEATHER_LIGHT, wing=rgb("#18181f"),
                 wing_mass=rgb("#15151d"), primary=rgb("#18181f"), wing_edge=FEATHER_LIGHT, covert=rgb("#1f2030"),
                 covert_line=rgb("#454a63"), tail=FEATHER, tail_edge=FEATHER_LIGHT, sheen=(TEAL, VIOLET), spec=0.3,
                 beak=BEAK, beak_hi=BEAK_HI, beak_len=1.0, spot=None, bristles=True, hackles=True, leg=LEG,
                 eye=EYE, eye_deep=EYE_DEEP, eye_glow=0.35, eye_ring=None, tail_len=0.0, belly=None, scap=None,
                 item="ring", rim=0.6),
    "magpie": dict(body=rgb("#111115"), body_edge=rgb("#2a2c38"), head=rgb("#0f0f13"), head_edge=rgb("#2a2c38"),
                   wing=rgb("#121624"), wing_mass=rgb("#11141f"), primary=rgb("#131a2c"), wing_edge=rgb("#3a5a9a"),
                   covert=rgb("#18203a"), covert_line=rgb("#4d6fb0"), tail=rgb("#10181c"), tail_edge=rgb("#3d8a7c"),
                   sheen=(rgb("#2c4f9c"), rgb("#2a7a6c")), spec=0.22, beak=rgb("#1c1c22"), beak_hi=rgb("#7a7e90"),
                   beak_len=0.8, spot=None, bristles=True, hackles=False, leg=rgb("#24242a"),
                   eye=rgb("#5a3a24"), eye_deep=rgb("#241208"), eye_glow=0.12, eye_ring=None, tail_len=3.4,
                   belly=rgb("#f2f0ea"), scap=rgb("#f2f0ea"), item="ring", rim=0.6),
    "seagull": dict(body=rgb("#eceef2"), body_edge=rgb("#b9c0cc"), head=rgb("#f2f3f6"), head_edge=rgb("#c3c9d4"),
                    wing=rgb("#9aa6b6"), wing_mass=rgb("#97a3b3"), primary=rgb("#1c1c22"), wing_edge=rgb("#d7dde6"),
                    covert=rgb("#a7b2c1"), covert_line=rgb("#7b8798"), tail=rgb("#eceef2"), tail_edge=rgb("#b9c0cc"),
                    sheen=(rgb("#c9d8ff"), rgb("#ffffff")), spec=0.15, beak=rgb("#f0c232"), beak_hi=rgb("#fff1a8"),
                    beak_len=1.12, spot=rgb("#d9322a"), bristles=False, hackles=False, leg=rgb("#e7a59a"),
                    eye=rgb("#f6e59a"), eye_deep=rgb("#b89b3a"), eye_glow=0.0, eye_ring=rgb("#d9502f"), tail_len=0.0,
                    belly=None, scap=None, item="fry", rim=0.35, white=True),
}
BC = dict(BIRDS["crow"])


def feather_layer(c, feathers, base, edge_col, rad=0.9, sheen=0.3, rim=0.45, vane=True, barbs=True,
                  streak=0.22):
    """Draw feathers back-to-front, each lit separately so they overlap like real feathers,
    with brush streaks along the feather and fine barbs for painted detail."""
    for f in feathers:
        poly, spine, width = f[0], f[1], (f[2] if len(f) > 2 else 1.0)
        m = mask_poly(poly, smooth=False)
        root, tip = spine[0], spine[-1]
        ang = math.degrees(math.atan2(tip[1] - root[1], tip[0] - root[0]))
        col = lit(m, base, rad * S, amb=0.45, diff=0.75, spec=sheen, sheen=BC["sheen"], shine=9,
                  rim=rim * (0.5 if BC.get("white") else 1.0), rim_col=MOON)
        col = col * (1 + streak * streaks(ang, seed=len(spine)))[..., None]
        c.paint(m, col)
        if barbs:
            segs = []
            dx, dy = tip[0] - root[0], tip[1] - root[1]
            ln = math.hypot(dx, dy) or 1
            ux, uy = dx / ln, dy / ln
            n_b = max(4, int(ln * 2.2))
            for i in range(1, n_b):
                t = i / n_b
                k = min(len(spine) - 1, int(t * (len(spine) - 1)))
                px = spine[k][0] + (spine[min(k + 1, len(spine) - 1)][0] - spine[k][0]) * (t * (len(spine) - 1) - k)
                py = spine[k][1] + (spine[min(k + 1, len(spine) - 1)][1] - spine[k][1]) * (t * (len(spine) - 1) - k)
                half = width * 0.5 * math.sin(math.pi * min(1.0, t * 1.1)) * 0.95
                for side in (1, -1):
                    # barbs sweep back toward the tip at ~40 degrees
                    bx = -uy * side * 0.77 + ux * 0.64
                    by_ = ux * side * 0.77 + uy * 0.64
                    segs.append(((px, py), (px + bx * half * 1.25, py + by_ * half * 1.25)))
            bm = lines_mask(segs, 0.05) * m
            c.paint(bm, edge_col, 0.22, silhouette=False)
        if vane:   # light rachis down the middle + a soft lighter edge
            c.paint(mask_line(spine[:-1], 0.08) * m, edge_col, 0.5, silhouette=False)
            inner = blur(m, S * 0.22)
            rim_band = np.clip(m - inner * 1.12, 0, 1)
            c.paint(rim_band, edge_col, 0.5, silhouette=False)


def crow_tail(c, by, spread=0.0, lift=0.0):
    tl = BC["tail_len"]
    tips = [(4.2 - tl, by + 2.0 - lift - tl * 0.2), (3.9 - tl, by + 3.0 - lift - tl * 0.15),
            (4.1 - tl, by + 4.0 - lift - tl * 0.1), (4.6 - tl, by + 4.9 - lift - tl * 0.05)]
    fs = []
    for i, (tx, ty) in enumerate(tips):
        ty += (i - 1.5) * spread
        fs.append(feather((13.6, by + 0.6 + i * 0.45), (tx, ty), 1.7 - BC["tail_len"] * 0.05, bend=-0.3,
                          round_tip=0.55))
    feather_layer(c, fs, BC["tail"], BC["tail_edge"], rad=0.7, sheen=BC["spec"] + 0.1)


def crow_body(c, by, fluff=0.0):
    f = 1 + fluff * 0.12
    pts = [(24.8, by - 3.0), (25.9, by - 0.5), (25.0, by + 2.6), (21.5, by + 4.9), (17.0, by + 4.7),
           (13.6, by + 2.5), (12.3, by - 0.4), (14.8, by - 3.6), (19.5, by - 4.9), (23.0, by - 4.7)]
    pts = [(19 + (x - 19) * f, by + (y - by) * f) for x, y in pts]
    m = mask_poly(pts)
    col = lit(m, BC["body"], 2.6 * S, amb=0.42, diff=0.72, spec=BC["spec"], sheen=BC["sheen"], shine=7,
              rim=BC["rim"], rim_col=MOON, bounce=0.3, bounce_col=WARM)
    col = col * (1 + 0.14 * streaks(200, seed=2, length=0.6))[..., None]
    c.paint(m, col)
    # breast/belly feather scallops: many small soft arcs
    segs = []
    for row in range(7):
        for k in range(7):
            x = 25.0 - row * 1.05 - (k % 2) * 0.4
            y = by - 2.6 + k * 1.05 + row * 0.12
            segs += [((x - 0.6, y - 0.25), (x, y + 0.2)), ((x, y + 0.2), (x + 0.35, y - 0.05))]
    c.paint(lines_mask(segs, 0.07) * m, BC["body_edge"], 0.3, silhouette=False)
    if BC["belly"] is not None:      # magpie's white belly
        bel = mask_ellipse(21.4, by + 1.9, 5.0 * f, 3.3 * f) * m
        bcol = lit(bel, BC["belly"], 1.2 * S, amb=0.55, diff=0.55, rim=0.3, rim_col=MOON)
        c.paint(bel, bcol * (1 + 0.08 * streaks(200, seed=12, length=0.5))[..., None])
    return m


def crow_wing_folded(c, by, fluff=0.0):
    f = 1 + fluff * 0.08
    def F(pts):
        return [(19 + (x - 19) * f, by + (y - by) * f) for x, y in pts]
    # one defined wing mass lying along the side of the body
    wing = F([(23.4, by - 2.4), (21.0, by - 3.7), (17.2, by - 3.2), (13.2, by - 1.2), (9.4, by + 1.4),
              (6.6, by + 3.0), (8.6, by + 3.7), (12.6, by + 3.6), (17.0, by + 3.0), (20.8, by + 1.8), (23.2, by - 0.2)])
    wm = mask_poly(wing)
    col = lit(wm, BC["wing_mass"], 1.3 * S, amb=0.45, diff=0.72, spec=BC["spec"], sheen=BC["sheen"], shine=8,
              rim=BC["rim"], rim_col=MOON)
    c.paint(wm, col * (1 + 0.16 * streaks(200, seed=6, length=1.4))[..., None])
    # flight feathers along the trailing edge, back to front
    fs = []
    tl = BC["tail_len"] * 0.25
    prim_tips = [(6.7 - tl, by + 3.0), (7.6 - tl, by + 3.4), (8.7 - tl, by + 3.6), (9.9, by + 3.7), (11.2, by + 3.7)]
    for i, tip in enumerate(prim_tips):
        fs.append(feather(F([(15.2 - i * 0.2, by + 0.6 + i * 0.25)])[0], F([tip])[0], 1.35, bend=-0.3))
    feather_layer(c, fs, BC["primary"], BC["wing_edge"] if not BC.get("white") else rgb("#3a3a44"), rad=0.6,
                  sheen=BC["spec"] * 0.8, rim=0.35)
    if BC.get("white"):     # white "mirror" spots near the gull's wingtips
        for tip in prim_tips[:3]:
            tx, ty = F([tip])[0]
            c.paint(mask_ellipse(tx + 1.1, ty - 0.35, 0.35, 0.22), (0.95, 0.96, 0.98), 0.9, silhouette=False)
    fs = []
    sec_tips = [(12.6, by + 3.6), (13.9, by + 3.55), (15.2, by + 3.35), (16.5, by + 3.0), (17.8, by + 2.5)]
    for i, tip in enumerate(sec_tips):
        fs.append(feather(F([(19.0 - i * 0.15, by - 0.2 + i * 0.3)])[0], F([tip])[0], 1.5, bend=-0.35, round_tip=0.6))
    feather_layer(c, fs, BC["wing"], BC["wing_edge"], rad=0.6, sheen=BC["spec"] * 0.8, rim=0.35)
    # coverts: soft scallop edges, no separate shapes
    segs = []
    for row, (y0, n, x0) in enumerate(((by - 2.6, 5, 22.2), (by - 1.6, 6, 21.8), (by - 0.6, 6, 21.2), (by + 0.5, 5, 20.4))):
        for k in range(n):
            x = x0 - k * 1.05 - row * 0.3
            y = y0 + k * 0.18
            segs += [((x - 0.9, y - 0.15), (x - 0.35, y + 0.35)), ((x - 0.35, y + 0.35), (x + 0.15, y + 0.15))]
    segs = [(F([a])[0], F([b])[0]) for a, b in segs]
    c.paint(lines_mask(segs, 0.09) * wm, BC["covert_line"], 0.55, silhouette=False)
    if BC["scap"] is not None:       # magpie's white shoulder patch
        sp = mask_poly(F([(22.6, by - 2.0), (19.5, by - 2.9), (15.5, by - 2.2), (14.2, by - 1.2), (17.5, by - 0.8),
                          (21.5, by - 0.7)])) * wm
        c.paint(sp, lit(sp, BC["scap"], 0.6 * S, amb=0.55, diff=0.55))


def crow_wing_open(c, by, mode, far=False):
    """Flight wings: 'up', 'mid', 'down', 'out'. The far wing is drawn darker, behind the body."""
    sx, sy = (20.6, by - 2.3) if not far else (19.6, by - 2.8)
    tips = {
        "up": [(8.5, by - 12.5), (10.8, by - 14.2), (13.3, by - 15.0), (15.8, by - 14.6), (17.8, by - 13.3),
               (19.3, by - 11.4), (20.4, by - 9.6)],
        "mid": [(1.6, by - 4.4), (2.4, by - 5.9), (3.9, by - 7.0), (5.9, by - 7.4), (8.2, by - 7.2),
                (10.6, by - 6.6), (13.0, by - 5.8)],
        "down": [(12.4, by + 11.2), (14.0, by + 11.9), (15.7, by + 12.0), (17.4, by + 11.5), (18.9, by + 10.4),
                 (20.1, by + 9.0), (21.0, by + 7.4)],
        "out": [(6.0, by - 6.0), (7.0, by - 7.5), (8.6, by - 8.6), (10.6, by - 9.0), (12.8, by - 8.6),
                (14.8, by - 7.7), (16.6, by - 6.5)],
    }[mode]
    if far:
        tips = [(x + 1.6, y + (0.8 if mode != "down" else -0.6)) for x, y in tips]
    prim, secs = [], []
    for i, tip in enumerate(tips):
        w = 1.9 if i < 4 else 2.2
        root = (sx - 0.4 * i, sy + 0.15 * i)
        (prim if i < 4 else secs).append(feather(root, tip, w, bend=0.35 if mode != "down" else -0.35))
    dim = 1.0 if not far else 0.62
    pcol = BC["primary"] * dim
    if BC["scap"] is not None and not far:      # magpie: white inner primaries flash in flight
        pcol = BC["primary"]
    feather_layer(c, prim, pcol, BC["wing_edge"] * dim, rad=0.8, sheen=BC["spec"] if not far else 0.1,
                  rim=0.6 if not far else 0.2)
    if BC["scap"] is not None and not far:
        for poly, spine, w in prim:
            inner = mask_poly(taper_poly(spine[:4], w * 0.25, w * 0.15), smooth=False)
            c.paint(inner * mask_poly(poly, smooth=False), BC["scap"], 0.85, silhouette=False)
    feather_layer(c, secs, BC["wing"] * dim, BC["wing_edge"] * dim, rad=0.8, sheen=BC["spec"] if not far else 0.1,
                  rim=0.6 if not far else 0.2)
    # covert patch near the shoulder
    if not far:
        ang = {"up": -70, "mid": -160, "down": 75, "out": -140}[mode]
        cov = []
        for k in range(4):
            a = math.radians(ang + (k - 1.5) * 14)
            ln = 3.4
            cov.append(feather((sx, sy), (sx + math.cos(a) * ln, sy + math.sin(a) * ln), 1.6, bend=0.2, round_tip=0.7))
        feather_layer(c, cov, BC["covert"], BC["covert_line"], rad=0.45, sheen=BC["spec"], vane=False, barbs=False)
        if BC["scap"] is not None:
            c.paint(mask_ellipse(sx - 0.6, sy + 0.2, 1.3, 1.0), BC["scap"], 0.9)


def crow_leg(c, hip, foot, curl=0.0, far=False, toes=True):
    col = BC["leg"] if not far else BC["leg"] * 0.7
    hx, hy = hip
    fx, fy = foot
    m = mask_poly(taper_poly([hip, ((hx + fx) / 2, (hy + fy) / 2), foot], 0.75, 0.5), smooth=False)
    c.paint(m, lit(m, col, 0.3 * S, amb=0.45, diff=0.7, spec=0.5, spec_col=(0.6, 0.6, 0.7), shine=14))
    # scales
    n = 5
    for i in range(1, n):
        t = i / n
        x, y = hx + (fx - hx) * t, hy + (fy - hy) * t
        c.paint(mask_line([(x - 0.3, y), (x + 0.3, y + 0.05)], 0.06) * m, (0.45, 0.45, 0.5), 0.5, silhouette=False)
    if not toes:
        return
    for (dx, dy, w) in ((1.6, 0.25 + curl, 0.32), (1.1, 0.5 + curl, 0.3), (-1.0, 0.35 + curl * 0.6, 0.3)):
        tip = (fx + dx, fy + dy)
        tm = mask_poly(taper_poly([foot, ((fx + tip[0]) / 2, fy + dy * 0.3), tip], w, 0.1), smooth=False)
        c.paint(tm, lit(tm, col, 0.2 * S, amb=0.45, diff=0.7))
        claw = (tip[0] + (0.35 if dx > 0 else -0.35), tip[1] + 0.25)
        cm = mask_line([tip, claw], 0.12)
        c.paint(cm, rgb("#0d0d10"))


def beak_points(open_=False):
    """Beak relative to its base (0, 0), pointing right."""
    upper = [(0.0, -1.55), (1.6, -1.45), (3.4, -0.95), (5.0, -0.1), (5.9, 0.75), (5.5, 0.95), (3.6, 0.55),
             (1.6, 0.35), (0.0, 0.35)]
    lower = [(0.1, 0.3), (2.2, 0.55), (4.6, 0.95), (5.3, 1.1), (4.0, 1.5), (2.0, 1.75), (0.2, 1.9)]
    if open_:
        lower = rotate(lower, 0, 0.3, 22)
        upper = rotate(upper, 0, 0.3, -6)
    return upper, lower


def crow_head(c, hx, hy, look="fwd", beak="closed", eye="open", item=False, beak_angle=0.0):
    # neck / throat mass + shaggy hackles (raven-ish, very fantasy)
    if look != "tucked" and BC["hackles"]:
        hack = []
        for k in range(6):
            x = hx - 0.6 + k * 0.55
            hack.append(feather((x, hy + 1.6), (x + 0.9 + k * 0.08, hy + 4.4 + (k % 2) * 0.4), 0.9, bend=0.25,
                                round_tip=0.2))
        feather_layer(c, hack, BC["head"], BC["head_edge"], rad=0.4, vane=False)
    r = 3.9 if look != "tucked" else 3.4
    head_pts = [(hx - r, hy + 0.4), (hx - r * 0.75, hy - r * 0.65), (hx, hy - r * 0.92), (hx + r * 0.7, hy - r * 0.75),
                (hx + r * 0.95, hy - 0.1), (hx + r * 0.6, hy + r * 0.7), (hx - 0.2, hy + r * 0.85),
                (hx - r * 0.8, hy + r * 0.55)]
    hm = mask_poly(head_pts)
    hcol = lit(hm, BC["head"], 1.4 * S, amb=0.42, diff=0.78, spec=BC["spec"] + 0.08, sheen=BC["sheen"], shine=8,
               rim=BC["rim"] + 0.1, rim_col=MOON)
    c.paint(hm, hcol * (1 + 0.18 * streaks(170, seed=4, length=0.6))[..., None])
    # crown streaks
    for k in range(5):
        x = hx - 2.4 + k * 1.0
        c.paint(mask_line([(x, hy - 2.9 + abs(k - 2) * 0.2), (x + 0.9, hy - 2.2 + abs(k - 2) * 0.2)], 0.11) * hm,
                BC["head_edge"], 0.4, silhouette=False)

    flip = look == "back"
    if look == "tucked":
        base = (hx + 2.0, hy + 0.6)
        angle, scale_b = 38, 0.62
    elif look in ("peck", "peck_low"):
        base = (hx + 2.4, hy + 0.2)
        angle, scale_b = (55 if look == "peck" else 72), 1.0
    else:
        base = (hx + 2.6, hy - 0.1)
        angle, scale_b = beak_angle, 1.0
    scale_b *= BC["beak_len"]
    up, lo = beak_points(beak == "open")
    def place(pts):
        pts = [(base[0] + x * scale_b, base[1] + y * scale_b) for x, y in pts]
        pts = rotate(pts, base[0], base[1], angle)
        return mirror_x(pts, hx) if flip else pts
    upper, lower = place(up), place(lo)
    if beak == "open":
        mouth = place([(0.1, 0.2), (3.8, 0.6), (3.6, 1.2), (0.2, 1.4)])
        c.paint(mask_poly(mouth), rgb("#3a1f2a"))
    for pts, hi in ((lower, 0.45), (upper, 1.0)):
        m = mask_poly(pts)
        c.paint(m, lit(m, BC["beak"], 0.55 * S, amb=0.45, diff=0.7, spec=0.9 * hi, spec_col=BC["beak_hi"], shine=16,
                       rim=0.5, rim_col=MOON))
    if BC["spot"] is not None:       # gull's red spot on the lower bill
        sx_, sy_ = place([(4.6, 1.25)])[0]
        c.paint(mask_ellipse(sx_, sy_, 0.42 * scale_b, 0.32 * scale_b), BC["spot"], 1.0, silhouette=False)
    # culmen highlight + nasal bristles
    ridge = place([(0.4, -1.2), (2.4, -1.0), (4.2, -0.35)])
    c.paint(mask_line(ridge, 0.13), BC["beak_hi"], 0.55, silhouette=False)
    for k in range(4 if BC["bristles"] else 0):
        bx0, by0 = place([(0.0 - k * 0.15, -1.2 + k * 0.45)])[0]
        bx1, by1 = place([(1.4 - k * 0.1, -0.9 + k * 0.3)])[0]
        c.paint(mask_line([(bx0, by0), (bx1, by1)], 0.22), BC["head_edge"], 0.9)

    # eye: glowing amber with a soft halo (inside the head)
    if look == "tucked":
        ex, ey = hx + 0.9, hy - 0.5
    elif flip:
        ex, ey = hx - 1.2, hy - 0.9
    elif look in ("peck", "peck_low"):
        ex, ey = hx + 1.0, hy - 0.6
    else:
        ex, ey = hx + 1.1, hy - 0.9
    if eye == "open":
        if BC["eye_glow"]:
            glow = mask_ellipse(ex, ey, 1.6, 1.6)
            c.glaze(blur(glow, S * 0.4) * hm, BC["eye"] * BC["eye_glow"], 1.0, mode="add")
        if BC["eye_ring"] is not None:
            c.paint(mask_ellipse(ex, ey, 0.95, 0.95), BC["eye_ring"])
        c.paint(mask_ellipse(ex, ey, 0.78, 0.78), rgb("#08070a"))
        iris = mask_ellipse(ex, ey, 0.6, 0.6)
        ir = lit(iris, BC["eye"], 0.25 * S, amb=0.75, diff=0.5)
        ir = ir * 0.65 + BC["eye_deep"][None, None, :] * 0.35 * (1 - blur(iris, S * 0.15))[..., None] + ir * 0.35
        c.paint(iris, ir)
        c.paint(mask_ellipse(ex + 0.1, ey, 0.24, 0.32), rgb("#050405"))
        c.paint(mask_ellipse(ex - 0.2, ey - 0.25, 0.14, 0.14), (1, 1, 0.95))
    else:
        c.paint(mask_line([(ex - 0.7, ey + 0.1), (ex, ey + 0.4), (ex + 0.7, ey + 0.1)], 0.16), BC["head_edge"], 0.9)

    if item and BC["item"] == "fry":     # the seagull's stolen chip
        tipx, tipy = place([(5.6, 1.0)])[0]
        fm = mask_line([(tipx - 0.6, tipy + 0.3), (tipx + 2.2, tipy + 1.6)], 0.55, smooth=False)
        c.paint(fm, lit(fm, rgb("#f0c060"), 0.2 * S, amb=0.6, diff=0.6, spec=0.4))
    elif item:   # a stolen golden ring with a glowing gem
        tipx, tipy = place([(5.6, 1.0)])[0]
        cx, cy = tipx + 0.2, tipy + 0.9
        ring = np.clip(mask_ellipse(cx, cy, 1.05, 1.05) - mask_ellipse(cx, cy, 0.6, 0.6), 0, 1)
        c.paint(ring, lit(ring, GOLD, 0.25 * S, amb=0.5, diff=0.7, spec=1.0, spec_col=(1, 0.95, 0.8), shine=12))
        gem = mask_ellipse(cx, cy - 1.0, 0.45, 0.45)
        c.paint(gem, lit(gem, GEM, 0.2 * S, amb=0.7, diff=0.5, spec=1.0, shine=10))
    return hm


def sparkle(c, x, y, r):
    pts = [(x, y - r), (x + r * 0.22, y - r * 0.22), (x + r, y), (x + r * 0.22, y + r * 0.22), (x, y + r),
           (x - r * 0.22, y + r * 0.22), (x - r, y), (x - r * 0.22, y - r * 0.22)]
    m = mask_poly(pts, smooth=False)
    c.paint(m, GOLD * 0.6 + np.array([0.4, 0.38, 0.3], np.float32))
    c.paint(mask_ellipse(x, y, r * 0.25, r * 0.25), (1, 1, 0.95))


def bird(kind, **kw):
    BC.clear()
    BC.update(BIRDS[kind])
    return crow(**kw)


def crow(by=20.0, legs="stand", phase=0, look="fwd", eye="open", beak="closed", item=False, wings="folded",
         fluff=0.0, hx=26.3, sparkles=False, beak_angle=0.0):
    c = Canvas()
    hy = by - 6.2
    flying = wings in ("up", "mid", "down", "out")
    if flying:
        crow_wing_open(c, by, wings, far=True)
    crow_tail(c, by, spread=0.35 if flying else 0.0)
    # legs
    hipf, hipn = (18.2, by + 3.4), (21.0, by + 3.6)
    if legs == "stand":
        dx = ((1.4, -0.7), (0, 0), (-0.7, 1.4), (0, 0))[phase]
        crow_leg(c, hipf, (18.0 + dx[0], 28.55), far=True)
    elif legs == "crouch":
        crow_leg(c, hipf, (17.4, 28.55), far=True)
    elif legs == "tucked":
        crow_leg(c, hipf, (15.6, by + 5.4), curl=0.4, far=True)
    elif legs == "dangle":
        crow_leg(c, hipf, (17.6, by + 9.6), curl=0.7, far=True)
    crow_body(c, by, fluff)
    if legs == "stand":
        crow_leg(c, hipn, (21.2 + dx[1], 28.55))
    elif legs == "crouch":
        crow_leg(c, hipn, (21.0, 28.55))
    elif legs == "tucked":
        crow_leg(c, hipn, (18.6, by + 5.6), curl=0.4)
    elif legs == "dangle":
        crow_leg(c, hipn, (22.2, by + 9.8), curl=0.7)
    if flying:
        crow_wing_open(c, by, wings)
    else:
        crow_wing_folded(c, by, fluff)
    if look == "tucked":
        crow_head(c, 24.6, by - 3.0, look="tucked", eye="closed")
    else:
        if look == "peck":
            hx2, hy2 = 28.0, by + 0.8
        elif look == "peck_low":
            hx2, hy2 = 29.0, by + 3.6
        elif look == "back":
            hx2, hy2 = hx - 1.0, hy - 2.4
        else:
            hx2, hy2 = hx, hy
        crow_head(c, hx2, hy2, look=look, beak=beak, eye=eye, item=item, beak_angle=beak_angle)
    if sparkles:
        sparkle(c, 33.8, by - 9.0, 0.9)
        sparkle(c, 30.5, by - 11.2, 0.55)
    c.texture(0.05, seed=3)
    return c.finish(OUTLINE)


def bird_frames(kind):
    return {name: (lambda make=make: (BC.clear(), BC.update(BIRDS[kind]), make())[2])
            for name, make in crow_frames().items()}


def crow_frames():
    f = {}
    for i in range(4):
        f[f"walk_{i}"] = lambda i=i: crow(phase=i, hx=26.3 + (0.6 if i in (0, 2) else 0), by=20 - (0.7 if i % 2 else 0))
    f["hop_0"] = lambda: crow(by=21, legs="crouch")
    f["hop_1"] = lambda: crow(by=16.5, legs="tucked", wings="out")
    f["idle_0"] = lambda: crow()
    f["idle_1"] = lambda: crow(hx=26.9, beak_angle=-4)
    f["idle_blink"] = lambda: crow(eye="closed")
    f["stand_0"] = lambda: crow(look="back")
    f["stand_1"] = lambda: crow(by=19.4, beak_angle=-8)
    f["happy_0"] = lambda: crow(fluff=0.9, eye="closed", sparkles=True)
    f["happy_1"] = lambda: crow(fluff=0.9, eye="closed", by=19.2)
    f["alert"] = lambda: crow(beak="open", wings="out", by=19, beak_angle=-10)
    f["hold_0"] = lambda: crow(item=True, sparkles=True)
    f["hold_1"] = lambda: crow(item=True, hx=26.9, beak_angle=-5)
    f["peck_0"] = lambda: crow(look="peck")
    f["peck_1"] = lambda: crow(look="peck_low")
    f["fly_0"] = lambda: crow(by=17, legs="tucked", wings="up")
    f["fly_1"] = lambda: crow(by=17, legs="tucked", wings="mid")
    f["fly_2"] = lambda: crow(by=17, legs="tucked", wings="down")
    f["dangle_0"] = lambda: crow(by=14.5, legs="dangle", wings="up", beak="open", beak_angle=-12)
    f["dangle_1"] = lambda: crow(by=14.5, legs="dangle", wings="down", beak="open", beak_angle=-12)
    f["sleep_0"] = lambda: crow(by=22.6, legs="none", look="tucked", fluff=1.3)
    f["sleep_1"] = lambda: crow(by=22.4, legs="none", look="tucked", fluff=1.55)
    return f


# ================================================================= the trash can

IRON = rgb("#46505c")
IRON_DARK = rgb("#2a3039")
BRASS = rgb("#b98a3e")
RUST = rgb("#8a4a22")
MOSS = rgb("#4f7a3a")
MOSS_LIGHT = rgb("#9bc25a")
RUNE = rgb("#5ff0d8")
PARCH = rgb("#e8d8b0")


def cylinder_shade(mask, x_left, x_right, base, ribs=0, rib_depth=0.18, spec=0.6, spec_col=(1, 1, 1)):
    """Shading for a front-facing cylinder between x_left..x_right (logical), lit from the upper left."""
    xs = (np.arange(pk.W, dtype=np.float32) + 0.5) / pk.S
    u = np.clip((xs - (x_left + x_right) / 2) / ((x_right - x_left) / 2), -0.999, 0.999)
    nz = np.sqrt(1 - u * u)
    diff = np.clip(-0.62 * u + 0.78 * nz, 0, 1)
    s = np.clip(-0.35 * u + 0.94 * nz, 0, 1) ** 24 * spec
    shade = 0.28 + 0.85 * diff
    if ribs:
        shade = shade * (1 - rib_depth * (0.5 + 0.5 * np.cos(u * math.pi * ribs)) ** 3)
    col = np.asarray(base, np.float32)[None, None, :] * shade[None, :, None] + \
        np.asarray(spec_col, np.float32)[None, None, :] * s[None, :, None]
    return np.broadcast_to(col, (pk.H, pk.W, 3)) * mask[..., None]


def draw_lid(c, o, dy=0.0, tilt=0.0):
    """Domed lid + rim + brass handle. dy lifts it, tilt rotates it (degrees) around its left edge."""
    def T(pts):
        pts = [(x, y + dy) for x, y in pts]
        return rotate(pts, 9.4 + o, 12.6 + dy, tilt) if tilt else pts
    dome = mask_poly(T([(10.0 + o, 12.3), (12.2 + o, 10.9), (16.0 + o, 10.0), (20.0 + o, 9.8), (24.0 + o, 10.0),
                        (27.8 + o, 10.9), (30.0 + o, 12.3), (20 + o, 12.6)]))
    c.paint(dome, lit(dome, rgb("#6c7886"), 1.2 * S, amb=0.38, diff=0.85, spec=0.7, spec_col=(0.85, 0.9, 1),
                      shine=14, rim=0.6, rim_col=MOON))
    lidrim = mask_poly(T([(9.4 + o, 12.0), (30.6 + o, 12.0), (30.4 + o, 13.1), (9.6 + o, 13.1)]), smooth=False)
    c.paint(lidrim, cylinder_shade(lidrim, 9.4 + o, 30.6 + o, rgb("#8794a3"), spec=1.0))
    handle = mask_line(T([(16.9 + o, 10.1), (17.3 + o, 8.6), (20.0 + o, 8.0), (22.7 + o, 8.6), (23.1 + o, 10.1)]), 0.6)
    c.paint(handle, lit(handle, BRASS, 0.25 * S, amb=0.4, diff=0.8, spec=1.0, spec_col=(1, 0.92, 0.7), shine=12,
                        rim=0.6, rim_col=MOON))


def trash_can(rattle=0.0, shift=0.0, lid="on", behind=None, in_gap=None, after=None):
    """lid: "on" | "off" (knocked off, leaning beside the can) | "raised" (propped up, something peeking out).
    behind(c, o) draws before the can, in_gap(c, o, gap_mask) inside the dark gap under a raised lid,
    after(c, o) on top of everything (e.g. a rump sticking out of the open can)."""
    c = Canvas()
    o = shift
    if behind:
        behind(c, o)
    if lid == "off":     # the lid, standing on its edge, leaning against the can
        lm = mask_poly([(5.4 + o, 30.2), (4.9 + o, 24.0), (5.6 + o, 17.6), (7.3 + o, 17.2), (8.2 + o, 23.6),
                        (7.8 + o, 30.2)])
        c.paint(lm, lit(lm, rgb("#6c7886"), 0.8 * S, amb=0.4, diff=0.85, spec=0.7, spec_col=(0.85, 0.9, 1),
                        rim=0.5, rim_col=MOON))
        c.paint(mask_line([(7.6 + o, 17.6), (8.1 + o, 23.6), (7.7 + o, 29.8)], 0.35), rgb("#8794a3"), 0.9)
        hb = mask_line([(5.0 + o, 21.6), (4.1 + o, 23.2), (4.9 + o, 25.0)], 0.45)
        c.paint(hb, lit(hb, BRASS, 0.2 * S, amb=0.45, diff=0.8, spec=0.9))
    # body
    body_pts = [(10.6 + o, 13.8), (29.4 + o, 13.8), (28.5 + o, 30.1), (11.5 + o, 30.1)]
    bm = mask_poly(body_pts, smooth=False)
    c.paint(bm, cylinder_shade(bm, 10.6 + o, 29.4 + o, IRON, ribs=7, rib_depth=0.35, spec=0.45, spec_col=(0.8, 0.85, 0.95)))
    # hammered dents + grime
    dents = noise(S * 0.9, 11) * 0.6 + noise(S * 0.25, 12) * 0.4
    c.rgb = c.rgb * (1 + 0.1 * dents * bm)[..., None]
    c.rgb = c.rgb * (1 + 0.12 * streaks(90, seed=8, length=1.6) * bm)[..., None]     # vertical brushed wear
    rng0 = np.random.default_rng(3)
    scratches = [((x, y), (x + rng0.uniform(-0.8, 0.8), y + rng0.uniform(0.3, 1.2)))
                 for x, y in zip(rng0.uniform(11.5, 28.5, 40) + o, rng0.uniform(15, 29, 40))]
    c.paint(lines_mask(scratches, 0.05) * bm, rgb("#9aa6b4"), 0.25, silhouette=False)
    grime_y = np.clip(((np.arange(pk.H, dtype=np.float32) / pk.S) - 22) / 8, 0, 1)[:, None]
    c.glaze(bm * grime_y * (0.6 + 0.4 * noise(S * 1.5, 13)), rgb("#3b3326"), 0.55, mode="mix")
    # rust drips under the bands
    rng = np.random.default_rng(5)
    for x in (12.6, 15.4, 19.8, 24.2, 27.3):
        for y0 in (17.4, 27.8):
            ln = rng.uniform(1.5, 4.5) if y0 < 20 else rng.uniform(0.8, 1.8)
            drip = mask_line([(x + o, y0), (x + o + rng.uniform(-0.2, 0.2), y0 + ln)], rng.uniform(0.25, 0.5))
            c.glaze(blur(drip, S * 0.25) * bm, RUST, 0.55, mode="mix")
    # rolled top rim
    rim = mask_poly([(10.2 + o, 13.0), (29.8 + o, 13.0), (29.8 + o, 14.5), (10.2 + o, 14.5)], smooth=False)
    c.paint(rim, cylinder_shade(rim, 10.2 + o, 29.8 + o, rgb("#7c8896"), spec=0.9))
    c.paint(mask_line([(10.4 + o, 14.45), (29.6 + o, 14.45)], 0.12), IRON_DARK, 0.8, silhouette=False)
    # brass bands with rivets
    for (y0, y1) in ((16.3, 17.4), (26.5, 27.7)):
        band = mask_poly([(10.5 + o, y0), (29.4 + o, y0), (29.0 + o, y1), (10.9 + o, y1)], smooth=False)
        c.paint(band, cylinder_shade(band, 10.4 + o, 29.4 + o, BRASS, spec=1.1, spec_col=(1, 0.9, 0.6)))
        c.paint(mask_line([(10.6 + o, y1), (29.2 + o, y1)], 0.1), rgb("#4a3214"), 0.8, silhouette=False)
        for x in (12.2, 15.0, 17.9, 20.0, 22.1, 25.0, 27.8):
            rv = mask_ellipse(x + o, (y0 + y1) / 2, 0.32, 0.32)
            c.paint(rv, lit(rv, BRASS * 1.1, 0.12 * S, amb=0.4, diff=0.8, spec=1.0, spec_col=(1, 0.95, 0.75), shine=10))
    # glowing rune sigil
    cx, cy = 20 + o, 21.9
    ring = np.clip(mask_ellipse(cx, cy, 2.7, 2.7) - mask_ellipse(cx, cy, 2.35, 2.35), 0, 1)
    glyph = np.maximum.reduce([
        mask_line([(cx, cy - 1.8), (cx, cy + 1.8)], 0.2, smooth=False),
        mask_line([(cx - 1.3, cy - 0.6), (cx, cy + 0.3), (cx + 1.3, cy - 0.6)], 0.2, smooth=False),
        mask_line([(cx - 0.9, cy + 1.2), (cx + 0.9, cy + 1.2)], 0.2, smooth=False),
        mask_ellipse(cx, cy - 1.95, 0.3, 0.3),
    ])
    sig = np.maximum(ring, glyph)
    c.glaze(blur(sig, S * 0.9) * bm, RUNE, 0.55, mode="add")           # soft glow
    c.paint(sig * bm, RUNE * 0.55 + np.array([0.4, 0.45, 0.42], np.float32), 0.95, silhouette=False)
    if lid == "on":
        draw_lid(c, o)
    elif lid == "off":   # dark open mouth of the can
        c.paint(mask_poly([(10.8 + o, 13.15), (29.2 + o, 13.15), (28.8 + o, 13.9), (11.2 + o, 13.9)], smooth=False),
                rgb("#060608"))
    elif lid == "raised":
        gap = mask_poly([(10.4 + o, 13.2), (10.9 + o, 9.6), (29.4 + o, 8.4), (29.8 + o, 13.2)], smooth=False)
        c.paint(gap, rgb("#050507"))
        if in_gap:
            in_gap(c, o, gap)
        draw_lid(c, o, dy=-3.3, tilt=-4.0)
    # a glowing potion bottle wedged under the lid
    if lid == "on":
        draw_bottle(c, o)
    if lid == "on" or lid == "raised":
        draw_ivy_and_moss(c, o)
    else:
        draw_ivy_and_moss(c, o)
    if after:
        after(c, o)
    c.texture(0.05, seed=21)
    prem = c.finish(OUTLINE)
    if rattle:
        prem = rotate_master(prem, rattle, (20 + o) * pk.S, 30 * pk.S)
    return prem


def draw_bottle(c, o):
    bottle = mask_poly([(26.4 + o, 13.2), (25.4 + o, 11.4), (26.2 + o, 9.9), (27.9 + o, 9.4), (29.2 + o, 10.4),
                        (29.2 + o, 12.2), (28.4 + o, 13.4)])
    neck = mask_line([(28.6 + o, 9.9), (30.4 + o, 8.2)], 0.75, smooth=False)
    glass = np.maximum(bottle, neck)
    c.glaze(blur(bottle, S * 0.8), rgb("#7dff8a"), 0.35, mode="add")
    c.paint(glass, lit(glass, rgb("#3fbf5a"), 0.5 * S, amb=0.7, diff=0.5, spec=1.2, spec_col=(0.9, 1, 0.9), shine=20))
    c.paint(mask_ellipse(26.7 + o, 11.3, 0.35, 0.7) * bottle, (0.9, 1.0, 0.9), 0.6, silhouette=False)
    cork = mask_line([(30.2 + o, 8.4), (30.9 + o, 7.7)], 0.7, smooth=False)
    c.paint(cork, lit(cork, rgb("#9a6b3e"), 0.2 * S, amb=0.5, diff=0.7))


def draw_ivy_and_moss(c, o):
    # ivy creeping up the left side
    vine = [(11.6 + o, 30.0), (11.0 + o, 27.0), (12.4 + o, 24.4), (11.2 + o, 21.6), (12.2 + o, 19.0),
            (11.0 + o, 16.4), (11.8 + o, 14.2)]
    c.paint(mask_line(vine, 0.22), rgb("#3b4a24"))
    rng = np.random.default_rng(4)
    for i, (vx, vy) in enumerate(vine[1:]):
        side = 1 if i % 2 else -1
        lx, ly = vx + side * 0.9, vy - 0.4
        leaf = mask_poly([(vx, vy), (lx - 0.2 * side, ly - 0.7), (lx + 0.7 * side, ly - 0.2), (lx + 0.2 * side, ly + 0.6)])
        c.paint(leaf, lit(leaf, rgb("#4f8a3a") * rng.uniform(0.85, 1.15), 0.3 * S, amb=0.45, diff=0.8,
                          spec=0.3, rim=0.4, rim_col=MOSS_LIGHT))
        c.paint(mask_line([(vx, vy), (lx + 0.3 * side, ly - 0.1)], 0.06) * leaf, MOSS_LIGHT, 0.6, silhouette=False)
    # moss, grass and glowing mushrooms at the foot
    for k in range(16):
        x = 10.8 + k * 1.2 + rng.uniform(-0.3, 0.3)
        r = rng.uniform(0.55, 1.0)
        mm = mask_ellipse(x + o, 29.9 - r * 0.3, r * 1.15, r * 0.8)
        mcol = lit(mm, MOSS * rng.uniform(0.75, 1.1), 0.4 * S, amb=0.4, diff=0.85, rim=0.35, rim_col=MOSS_LIGHT)
        c.paint(mm, mcol * (1 + 0.25 * noise(S * 0.12, 30))[..., None])
    blades = []
    for k in range(34):
        x = 10.6 + k * 0.56 + rng.uniform(-0.2, 0.2)
        h = rng.uniform(0.7, 1.8)
        blades.append(((x + o, 30.2), (x + o + rng.uniform(-0.5, 0.5), 30.2 - h)))
    gm = lines_mask(blades, 0.12)
    c.paint(gm, lit(gm, rgb("#6f9e45"), 0.15 * S, amb=0.6, diff=0.6))
    for (mx, mh, mr) in ((12.8, 2.3, 0.95), (14.0, 1.5, 0.6), (27.2, 1.9, 0.8)):
        stem = mask_line([(mx + o, 30.0), (mx + o + 0.1, 30.0 - mh)], 0.3, smooth=False)
        c.paint(stem, lit(stem, rgb("#e8e2cc"), 0.12 * S))
        cap = mask_poly([(mx - mr + o, 30.0 - mh + 0.15), (mx + o, 30.0 - mh - mr * 0.85), (mx + mr + o, 30.0 - mh + 0.15)])
        c.glaze(blur(cap, S * 0.7), RUNE, 0.45, mode="add")
        c.paint(cap, lit(cap, rgb("#3fd8c0"), 0.25 * S, amb=0.75, diff=0.5, spec=0.8, shine=8))
        for sx2 in (-0.35, 0.25):
            c.paint(mask_ellipse(mx + o + sx2 * mr, 30.0 - mh - mr * 0.35, 0.12, 0.09), (0.95, 1, 0.98),
                    silhouette=False)


def rotate_master(prem, deg, cx, cy):
    out = []
    for i in range(4):
        im = Image.fromarray(np.ascontiguousarray(prem[..., i]), "F")
        out.append(np.asarray(im.rotate(deg, resample=Image.BICUBIC, center=(cx, cy)), dtype=np.float32))
    return np.dstack(out)




# ================================================================= dumpster & wheelie bin

DUMP_GREEN = rgb("#2f5a3e")
DUMP_LIGHT = rgb("#4f8460")
LID_BLACK = rgb("#26272d")
BIN_BODY = rgb("#2c4f86")
BIN_LIGHT = rgb("#6d93cf")
FIRE_RED = rgb("#d4421c")
FIRE_ORANGE = rgb("#f6962a")
FIRE_CORE = rgb("#ffe48a")
SMOKE = rgb("#6d6a70")


def ground_moss(c, x0, x1, seed=0, mushrooms=()):
    rng = np.random.default_rng(seed)
    n = int((x1 - x0) / 1.2)
    for k in range(n):
        x = x0 + k * 1.2 + rng.uniform(-0.3, 0.3)
        r = rng.uniform(0.5, 0.95)
        mm = mask_ellipse(x, 29.9 - r * 0.3, r * 1.15, r * 0.8)
        mcol = lit(mm, MOSS * rng.uniform(0.75, 1.1), 0.4 * S, amb=0.4, diff=0.85, rim=0.35, rim_col=MOSS_LIGHT)
        c.paint(mm, mcol * (1 + 0.25 * noise(S * 0.12, 30))[..., None])
    blades = []
    for k in range(int((x1 - x0) / 0.55)):
        x = x0 + k * 0.55 + rng.uniform(-0.2, 0.2)
        h = rng.uniform(0.6, 1.7)
        blades.append(((x, 30.2), (x + rng.uniform(-0.5, 0.5), 30.2 - h)))
    gm = lines_mask(blades, 0.12)
    c.paint(gm, lit(gm, rgb("#6f9e45"), 0.15 * S, amb=0.6, diff=0.6))
    for (mx, mh, mr) in mushrooms:
        stem = mask_line([(mx, 30.0), (mx + 0.1, 30.0 - mh)], 0.3, smooth=False)
        c.paint(stem, lit(stem, rgb("#e8e2cc"), 0.12 * S))
        cap = mask_poly([(mx - mr, 30.0 - mh + 0.15), (mx, 30.0 - mh - mr * 0.85), (mx + mr, 30.0 - mh + 0.15)])
        c.glaze(blur(cap, S * 0.7), RUNE, 0.45, mode="add")
        c.paint(cap, lit(cap, rgb("#3fd8c0"), 0.25 * S, amb=0.75, diff=0.5, spec=0.8, shine=8))


def wear(c, m, o, seed, rust_spots=6, x0=5, x1=35, y0=15, y1=29):
    """Brushed wear, scratches, chipped paint with rust, and grime towards the ground."""
    c.rgb = c.rgb * (1 + 0.1 * (noise(S * 0.9, 11 + seed) * 0.6 + noise(S * 0.25, 12 + seed) * 0.4) * m)[..., None]
    rng = np.random.default_rng(seed)
    scratches = [((x, y), (x + rng.uniform(-0.8, 0.8), y + rng.uniform(0.3, 1.2)))
                 for x, y in zip(rng.uniform(x0, x1, 40) + o, rng.uniform(y0, y1, 40))]
    c.paint(lines_mask(scratches, 0.05) * m, rgb("#b4bcb0"), 0.22, silhouette=False)
    for k in range(rust_spots):
        x, y = rng.uniform(x0 + 1, x1 - 1) + o, rng.uniform(y0 + 1, y1 - 1)
        spot = blur(mask_ellipse(x, y, rng.uniform(0.4, 1.0), rng.uniform(0.3, 0.7)), S * 0.15) * m
        c.glaze(spot, RUST, 0.8, mode="mix")
        c.glaze(blur(mask_line([(x, y), (x + rng.uniform(-0.2, 0.2), y + rng.uniform(1, 3))], 0.3), S * 0.2) * m,
                RUST, 0.45, mode="mix")
    grime_y = np.clip(((np.arange(pk.H, dtype=np.float32) / pk.S) - 22) / 8, 0, 1)[:, None]
    c.glaze(m * grime_y * (0.6 + 0.4 * noise(S * 1.5, 13)), rgb("#2e2a20"), 0.5, mode="mix")


def rune_mark(c, m, cx, cy, r=1.9):
    ring = np.clip(mask_ellipse(cx, cy, r, r) - mask_ellipse(cx, cy, r * 0.84, r * 0.84), 0, 1)
    glyph = np.maximum.reduce([
        mask_line([(cx - r * 0.55, cy + r * 0.5), (cx, cy - r * 0.6), (cx + r * 0.55, cy + r * 0.5)], 0.18, smooth=False),
        mask_line([(cx - r * 0.45, cy + r * 0.05), (cx + r * 0.45, cy + r * 0.05)], 0.18, smooth=False),
    ])
    sig = np.maximum(ring, glyph)
    c.glaze(blur(sig, S * 0.8) * m, RUNE, 0.5, mode="add")
    c.paint(sig * m, RUNE * 0.55 + np.array([0.4, 0.45, 0.42], np.float32), 0.9, silhouette=False)


def plastic_slab(c, pts, base, ribs=0, smooth=True):
    m = mask_poly(pts, smooth=smooth)
    c.paint(m, lit(m, base, 0.8 * S, amb=0.42, diff=0.8, spec=0.6, spec_col=(0.7, 0.72, 0.8), shine=16,
                   rim=0.5, rim_col=MOON))
    if ribs:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        segs = [((x0 + (x1 - x0) * k / (ribs + 1), y0 + 0.4), (x0 + (x1 - x0) * k / (ribs + 1), y1 - 0.4))
                for k in range(1, ribs + 1)]
        c.paint(lines_mask(segs, 0.14) * m, base * 1.8, 0.5, silhouette=False)
    return m


def fire_layer(c, frame, x0=6.5, x1=33.5, base_y=14.8, height=10.5, seed=0):
    """Tongues of flame rising from base_y; drawn before the front of the container."""
    rng = np.random.default_rng(100 + seed)
    phases = rng.uniform(0, 2 * math.pi, 12)
    n = 10
    outer, mid, core = [], [], []
    for k in range(n):
        x = x0 + (x1 - x0) * (k + 0.5) / n
        h = height * (0.55 + 0.45 * (0.5 + 0.5 * math.sin(phases[k] + frame * 1.7)))
        sway = 1.2 * math.sin(phases[k] * 2 + frame * 2.1)
        w = (x1 - x0) / n * 1.25
        def tongue(f_h, f_w):
            top = base_y - h * f_h
            return [(x - w * f_w, base_y), (x - w * f_w * 0.55, base_y - h * f_h * 0.45),
                    (x + sway * f_h, top), (x + w * f_w * 0.55, base_y - h * f_h * 0.5), (x + w * f_w, base_y)]
        outer.append(tongue(1.0, 1.0))
        mid.append(tongue(0.72, 0.68))
        core.append(tongue(0.42, 0.38))
    om = polys_mask([catmull(p, n=6, closed=True) for p in outer])
    c.glaze(blur(om, S * 1.2), FIRE_ORANGE * 0.6, 1.0, mode="add")
    c.paint(om, lit(om, FIRE_RED, 0.8 * S, amb=0.95, diff=0.25))
    mm = polys_mask([catmull(p, n=6, closed=True) for p in mid])
    c.paint(mm, lit(mm, FIRE_ORANGE, 0.6 * S, amb=1.0, diff=0.2), silhouette=False)
    cm = polys_mask([catmull(p, n=6, closed=True) for p in core])
    c.paint(blur(cm, S * 0.12), FIRE_CORE, 1.0, silhouette=False)
    # embers drifting up
    for k in range(7):
        ex = x0 + rng.uniform(0, x1 - x0) + math.sin(frame + k) * 0.6
        ey = base_y - height - 0.6 - ((frame * 1.3 + k * 1.7) % 4.0)
        if ey > 0.6:
            c.paint(mask_ellipse(ex, ey, 0.32, 0.32), FIRE_CORE)


def smoke_layer(c, frame, x0=8, x1=32, base_y=13.5):
    rng = np.random.default_rng(7)
    for k in range(6):
        x = x0 + (x1 - x0) * rng.uniform(0, 1)
        y = base_y - 2 - ((frame * 2.2 + k * 1.9) % 9.0)
        if y < 1.5:
            continue
        r = 1.2 + (base_y - y) * 0.12
        m = mask_ellipse(x + math.sin(frame + k) * 0.6, y, r * 1.2, r)
        c.paint(m, lit(m, SMOKE * rng.uniform(0.85, 1.1), 0.8 * S, amb=0.6, diff=0.5, rim=0.3, rim_col=MOON))


DUMPSTER_SCALE = 1.75          # drawn 75% bigger than the other containers, on a 70x56 frame


def dumpster(**kw):
    """Painted fantasy dumpster, 1.75x the size of the other containers (70x56 frame).
    Hooks (inside / in_gap / after) are called on the big canvas; see painted_mammals.big_layer."""
    with pk.grid(40, 32, pk.BASE_S * DUMPSTER_SCALE):
        return _dumpster(**kw)


def _dumpster(rattle=0.0, shift=0.0, lid="closed", in_gap=None, after=None, fire=None, smoke=None, inside=None):
    """Painted fantasy dumpster. lid: closed | off (thrown back) | raised. fire/smoke: animation frame or None."""
    c = Canvas()
    o = shift
    if lid in ("off", "fire"):
        plastic_slab(c, [(5.2 + o, 13.6), (34.8 + o, 13.6), (34.0 + o, 5.6), (6.0 + o, 5.6)], LID_BLACK, ribs=5,
                     smooth=False)
        c.paint(mask_poly([(4.8 + o, 13.3), (35.2 + o, 13.3), (35.6 + o, 15.2), (4.4 + o, 15.2)], smooth=False),
                rgb("#060608"))
    elif lid == "raised":
        gap = mask_poly([(4.6 + o, 11.0), (35.4 + o, 11.0), (35.6 + o, 15.2), (4.4 + o, 15.2)], smooth=False)
        c.paint(gap, rgb("#050507"))
        if in_gap:
            in_gap(c, o, gap)
        plastic_slab(c, [(4.2 + o, 11.2), (35.8 + o, 11.2), (35.0 + o, 9.0), (5.0 + o, 9.0)], LID_BLACK, ribs=5,
                     smooth=False)
    if inside:                      # something in the open dumpster, behind its front wall
        inside(c, o)
    if fire is not None:
        fire_layer(c, fire, x0=6.0 + o, x1=34.0 + o, base_y=15.0)
    if smoke is not None:
        smoke_layer(c, smoke, x0=7 + o, x1=33 + o)
    # sleeves, body, rim
    for sx in (2.4, 35.6):
        sl = mask_poly([(sx + o, 17.6), (sx + 2.0 + o, 17.6), (sx + 2.0 + o, 20.4), (sx + o, 20.4)], smooth=False)
        c.paint(sl, lit(sl, DUMP_GREEN * 0.7, 0.3 * S, amb=0.45, diff=0.7))
    bm = mask_poly([(4.2 + o, 15.0), (35.8 + o, 15.0), (35.2 + o, 29.4), (4.8 + o, 29.4)], smooth=False)
    c.paint(bm, cylinder_shade(bm, 3.0 + o, 37.0 + o, DUMP_GREEN, ribs=9, rib_depth=0.28, spec=0.35,
                               spec_col=(0.75, 0.9, 0.8)))
    wear(c, bm, o, seed=3, rust_spots=8)
    rim = mask_poly([(4.0 + o, 14.6), (36.0 + o, 14.6), (36.0 + o, 15.8), (4.0 + o, 15.8)], smooth=False)
    c.paint(rim, cylinder_shade(rim, 3.5 + o, 36.5 + o, DUMP_LIGHT, spec=0.8))
    band = mask_poly([(4.6 + o, 27.6), (35.4 + o, 27.6), (35.3 + o, 29.0), (4.7 + o, 29.0)], smooth=False)
    c.paint(band, cylinder_shade(band, 3.5 + o, 36.5 + o, DUMP_GREEN * 0.7, spec=0.3))
    # a peeling paper notice + the glowing rune someone painted on it
    note = mask_poly([(16.4 + o, 18.6), (22.4 + o, 18.3), (22.6 + o, 21.6), (16.6 + o, 21.9)], smooth=False)
    c.paint(note, lit(note, rgb("#d9d2bc"), 0.4 * S, amb=0.6, diff=0.5))
    c.paint(lines_mask([((17.2 + o, 19.4), (21.6 + o, 19.2)), ((17.2 + o, 20.4), (20.8 + o, 20.3))], 0.12) * note,
            rgb("#5a5446"), 0.7, silhouette=False)
    rune_mark(c, bm, 27.4 + o, 22.2)
    for wx in (7.6, 32.4):
        wm = mask_ellipse(wx + o, 29.5, 1.35, 1.15)
        c.paint(wm, lit(wm, rgb("#18181b"), 0.4 * S, amb=0.5, diff=0.7, spec=0.5))
        c.paint(mask_ellipse(wx + o, 29.5, 0.45, 0.4), rgb("#6a6a70"), silhouette=False)
    if lid == "closed":
        plastic_slab(c, [(4.0 + o, 15.0), (36.0 + o, 15.0), (35.2 + o, 12.4), (4.8 + o, 12.4)], LID_BLACK, ribs=6,
                     smooth=False)
    if fire is not None:     # firelight on the rim and the top of the body
        c.glaze(blur(mask_ellipse(20 + o, 14.8, 16, 2.6), S * 1.0), FIRE_ORANGE * 0.45, 1.0, mode="add")
    ground_moss(c, 5.0 + o, 35.0 + o, seed=17, mushrooms=((9.2 + o, 2.0, 0.85), (10.4 + o, 1.3, 0.55),
                                                         (30.6 + o, 1.7, 0.7)))
    if after:
        after(c, o)
    c.texture(0.05, seed=23)
    prem = c.finish(OUTLINE)
    if rattle:
        prem = rotate_master(prem, rattle, (20 + o) * pk.S, 30 * pk.S)
    return prem


BIN_SCALE = 2.0                # the wheelie bin is drawn twice as big, on an 80x64 frame


def wheelie_bin(**kw):
    """Painted wheelie bin, twice the size of the classic can (80x64 frame); see dumpster()."""
    with pk.grid(40, 32, pk.BASE_S * BIN_SCALE):
        return _wheelie_bin(**kw)


def _wheelie_bin(rattle=0.0, shift=0.0, lid="closed", in_gap=None, after=None, inside=None):
    c = Canvas()
    o = shift
    if lid == "off":
        plastic_slab(c, [(12.2 + o, 12.8), (27.8 + o, 12.8), (27.0 + o, 4.0), (13.0 + o, 4.0)], BIN_BODY * 0.8,
                     smooth=False)
        c.paint(mask_line([(13.2 + o, 4.6), (26.8 + o, 4.6)], 0.45), BIN_LIGHT, 0.9)
        c.paint(mask_poly([(12.0 + o, 12.3), (28.0 + o, 12.3), (28.0 + o, 13.4), (12.0 + o, 13.4)], smooth=False),
                rgb("#060608"))
    elif lid == "raised":
        gap = mask_poly([(12.0 + o, 9.0), (28.0 + o, 9.0), (28.0 + o, 12.8), (12.0 + o, 12.8)], smooth=False)
        c.paint(gap, rgb("#050507"))
        if in_gap:
            in_gap(c, o, gap)
        plastic_slab(c, [(11.4 + o, 9.2), (28.6 + o, 9.2), (28.0 + o, 7.0), (12.0 + o, 7.0)], BIN_BODY * 0.9,
                     smooth=False)
    if inside:
        inside(c, o)
    bm = mask_poly([(12.0 + o, 12.6), (28.0 + o, 12.6), (27.0 + o, 28.8), (13.0 + o, 28.8)], smooth=False)
    # matte moulded plastic: soft broad shading, a gentle highlight down the left, faint scuffs
    col = lit(bm, BIN_BODY, 2.2 * S, amb=0.5, diff=0.7, spec=0.18, spec_col=(0.8, 0.85, 1.0), shine=6,
              rim=0.35, rim_col=MOON)
    c.paint(bm, col * (1 + 0.06 * streaks(90, seed=3, length=1.2))[..., None])
    c.paint(blur(mask_poly([(13.6 + o, 13.2), (15.4 + o, 13.2), (15.0 + o, 28.0), (14.2 + o, 28.0)], smooth=False),
                 S * 0.35) * bm, BIN_LIGHT, 0.35, silhouette=False)
    wear(c, bm, o, seed=5, rust_spots=0, x0=13, x1=27, y0=13, y1=28)
    for gy in (17.2, 24.6):
        c.paint(mask_line([(12.8 + o, gy), (27.2 + o, gy)], 0.22), BIN_BODY * 0.6, 0.8, silhouette=False)
        c.paint(mask_line([(12.8 + o, gy + 0.25), (27.2 + o, gy + 0.25)], 0.08), BIN_LIGHT, 0.6, silhouette=False)
    # embossed recycling triangle + a moon sticker
    tri = [(20.0 + o, 18.8), (21.9 + o, 22.0), (18.1 + o, 22.0), (20.0 + o, 18.8)]
    c.paint(mask_line(tri, 0.22, smooth=False) * bm, BIN_LIGHT * 1.2, 0.8, silhouette=False)
    moon = np.clip(mask_ellipse(16.0 + o, 26.4, 1.0, 1.0) - mask_ellipse(16.5 + o, 26.1, 0.85, 0.85), 0, 1)
    c.glaze(blur(moon, S * 0.4), RUNE * 0.5, 1.0, mode="add")
    c.paint(moon, rgb("#f2e9b0"), silhouette=False)
    foot = mask_poly([(15.0 + o, 28.4), (25.0 + o, 28.4), (25.0 + o, 29.8), (15.0 + o, 29.8)], smooth=False)
    c.paint(foot, lit(foot, BIN_BODY * 0.7, 0.3 * S))
    if lid == "closed":
        handle = mask_line([(13.4 + o, 9.9), (26.6 + o, 9.9)], 0.6, smooth=False)
        c.paint(handle, lit(handle, rgb("#202228"), 0.2 * S, amb=0.5, diff=0.7, spec=0.6))
        plastic_slab(c, [(11.4 + o, 12.8), (28.6 + o, 12.8), (28.2 + o, 10.4), (11.8 + o, 10.4)], BIN_BODY * 0.9,
                     smooth=False)
        c.paint(mask_line([(11.8 + o, 12.6), (28.2 + o, 12.6)], 0.3), BIN_LIGHT, 0.7, silhouette=False)
    # ivy up the right side
    vine = [(27.6 + o, 30.0), (28.2 + o, 26.4), (27.2 + o, 23.0), (28.0 + o, 19.6), (27.2 + o, 16.6)]
    c.paint(mask_line(vine, 0.2), rgb("#3b4a24"))
    rng = np.random.default_rng(8)
    for i, (vx, vy) in enumerate(vine[1:]):
        side = 1 if i % 2 else -1
        lx, ly = vx + side * 0.9, vy - 0.4
        leaf = mask_poly([(vx, vy), (lx - 0.2 * side, ly - 0.7), (lx + 0.7 * side, ly - 0.2), (lx + 0.2 * side, ly + 0.6)])
        c.paint(leaf, lit(leaf, rgb("#4f8a3a") * rng.uniform(0.85, 1.15), 0.3 * S, amb=0.45, diff=0.8,
                          rim=0.4, rim_col=MOSS_LIGHT))
    ground_moss(c, 15.0 + o, 25.0 + o, seed=19, mushrooms=((16.2 + o, 1.6, 0.6),))
    for wx in (28.1,):           # one chunky wheel, at the back, in front of the moss
        wm = mask_ellipse(wx + o, 28.6, 1.75, 1.7)
        c.paint(wm, lit(wm, rgb("#1a1a1e"), 0.5 * S, amb=0.5, diff=0.75, spec=0.5, rim=0.4, rim_col=MOON))
        c.paint(mask_ellipse(wx + o, 28.6, 0.7, 0.65), rgb("#8a8a92"), silhouette=False)
        c.paint(mask_ellipse(wx + o, 28.6, 0.25, 0.25), rgb("#2a2a30"), silhouette=False)
    if after:
        after(c, o)
    c.texture(0.05, seed=25)
    prem = c.finish(OUTLINE)
    if rattle:
        prem = rotate_master(prem, rattle, (20 + o) * pk.S, 30 * pk.S)
    return prem


CONTAINER_FUNCS = {"can": None, "dumpster": dumpster, "bin": wheelie_bin}


# ================================================================= output

def pixel_ground(folder, ref):
    """Bottom edge (in logical rows) of the pixel-art version of this pest -- where its feet meet the taskbar."""
    path = os.path.join(ROOT, folder, "frames", f"{ref}_r.png")
    alpha = np.asarray(Image.open(path).convert("RGBA"))[..., 3]
    rows = np.nonzero(alpha.max(axis=1) > 0)[0]
    return float(rows.max() + 1)


CONTAINER_PREFIXES = ("can_", "dumpster_", "bin_")


def container_shift():
    """How far to lower every frame that shows each trash container (can / dumpster / bin), so each sits on
    exactly the pixel-art ground line and never jumps between its frames."""
    out = {}
    for kind, make in (("can", trash_can), ("dumpster", dumpster), ("bin", wheelie_bin)):
        m = make()
        rows = np.nonzero(m[..., 3].max(axis=1) >= 0.5)[0]
        out[kind] = int(round((pixel_ground("_trashcan", f"{kind}_idle") - (rows.max() + 1) / pk.BASE_S) * pk.BASE_S))
    return out


def save_style(folder, frames, scales, meta, cshift=None):
    """Render every frame, lowered so the painted feet sit on exactly the same ground line as the pixel art."""
    base = os.path.join(ROOT, folder, "styles", "painted")
    for s in scales:
        os.makedirs(os.path.join(base, "frames", str(s)), exist_ok=True)
    ref = "can_idle" if "can_idle" in frames else "idle_0"
    ref_master = frames[ref]()
    rows = np.nonzero(ref_master[..., 3].max(axis=1) >= 0.5)[0]
    painted_ground = (rows.max() + 1) / S
    own_shift = int(round((pixel_ground(folder, ref) - painted_ground) * S))
    masters = {}
    for name, make in frames.items():
        prem = ref_master if name == ref else make()
        shift = own_shift
        if cshift is not None and name.startswith(CONTAINER_PREFIXES):
            shift = cshift[name.split("_")[0]]
        if shift > 0:                      # move down; whatever falls off the bottom is cropped
            prem = np.concatenate([np.zeros((shift,) + prem.shape[1:], prem.dtype), prem[:-shift]], axis=0)
        elif shift < 0:
            prem = np.concatenate([prem[-shift:], np.zeros((-shift,) + prem.shape[1:], prem.dtype)], axis=0)
        masters[name] = prem
        for s in scales:
            d = os.path.join(base, "frames", str(s))
            to_sprite(prem, s, OUTLINE).save(os.path.join(d, f"{name}_r.png"), optimize=True)
            if not name.startswith(CONTAINER_PREFIXES):    # containers are only ever shown facing right
                to_sprite(prem, s, OUTLINE, flip=True).save(os.path.join(d, f"{name}_l.png"), optimize=True)
        print(f"  {folder}/{name}", flush=True)
    print(f"  {folder}: lowered {own_shift / S:.2f} px to match the pixel-art ground line", flush=True)
    with open(os.path.join(base, "style.json"), "w", encoding="utf-8") as f:
        json.dump(dict(meta, scales=scales), f, indent=2)
    return masters


GROUND_W = 128     # logical width of one ground tile (8 rows tall), same as the pixel-art tile
STREET_W = 384     # the street's tile is wider: its hydrant and cone shouldn't repeat every few inches


GROUND_VARIANTS = ("moss", "night", "wet", "snow", "leaves")


def ground_strip(variant="moss"):
    """Mossy ground along the taskbar: three identical copies side by side, so the middle one tiles seamlessly.
    Painted on the bottom of a 32-row grid (the ground line is at y=31, like every other frame)."""
    rng = np.random.default_rng(31)
    cushions = [(rng.uniform(0, GROUND_W), r) for r in rng.uniform(0.7, 1.7, 90)] + \
               [(rng.uniform(0, GROUND_W), r) for r in rng.uniform(2.0, 3.0, 9)]
    cushions.sort(key=lambda t: -t[1])                      # big cushions first, small ones in front
    tints = rng.uniform(0.72, 1.12, len(cushions))
    blades = [(rng.uniform(0, GROUND_W), rng.uniform(0.9, 3.4), rng.uniform(-0.7, 0.7)) for _ in range(230)]
    shrooms = [(9.0, 2.3, 0.85), (33.0, 1.5, 0.6), (36.5, 2.4, 0.8), (80.0, 1.9, 0.75), (117.0, 1.4, 0.6)]
    toads = [(14.5, 2.9, 1.5), (61.0, 3.6, 1.8), (99.0, 2.5, 1.3)]
    pebbles = [(rng.uniform(0, GROUND_W), rng.uniform(0.4, 0.7)) for _ in range(7)]
    flowers = [(rng.uniform(0, GROUND_W), rng.uniform(1.8, 3.0)) for _ in range(9)]
    puddles = [(8.0, 4.5), (47.0, 3.5), (90.0, 5.5)]
    leaves = [(rng.uniform(0, GROUND_W), rng.uniform(28.6, 30.9), rng.uniform(0, 3.1),
               rng.choice(["#c8641e", "#b8361f", "#e0a92a", "#8a5a2b"])) for _ in range(34)]
    flies = [(rng.uniform(0, GROUND_W), rng.uniform(24.6, 27.4)) for _ in range(8)]
    wet = 0.68 if variant == "wet" else 1.0
    spec = 0.28 if variant == "wet" else 0.0
    with pk.grid(GROUND_W * 3, 32, pk.BASE_S):
        c = Canvas()
        for k in range(3):
            o = k * GROUND_W
            band = mask_poly([(o - 0.5, 30.3), (o + GROUND_W + 0.5, 30.3), (o + GROUND_W + 0.5, 32.0),
                              (o - 0.5, 32.0)], smooth=False)
            c.paint(band, lit(band, MOSS * 0.62, 0.3 * pk.S, amb=0.5, diff=0.7))
            for (x, r), t in zip(cushions, tints):
                m = mask_ellipse(o + x, 31.0 - r * 0.45, r * 1.25, r * 0.85)
                col = lit(m, MOSS * t * wet, 0.45 * pk.S, amb=0.42, diff=0.85, rim=0.35, rim_col=MOSS_LIGHT,
                          spec=spec, shine=14)
                c.paint(m, col * (1 + 0.28 * noise(pk.S * 0.12, 30))[..., None])
            for px, r in pebbles:
                pm = mask_ellipse(o + px, 30.7, r * 1.3, r * 0.8)
                c.paint(pm, lit(pm, rgb("#8d8890"), 0.3 * pk.S, amb=0.45, diff=0.8, spec=0.3))
            gm = lines_mask([((o + x, 30.8), (o + x + lean, 30.8 - h)) for x, h, lean in blades], 0.22)
            c.paint(gm, lit(gm, rgb("#8cc055"), 0.15 * pk.S, amb=0.7, diff=0.6))
            for x, h in flowers:
                fl = mask_ellipse(o + x, 30.8 - h, 0.28, 0.24)
                c.paint(fl, rgb("#f1d36a"))
            for x, h, r in shrooms:
                x += o
                stem = mask_line([(x, 30.9), (x + 0.1, 30.9 - h)], 0.34, smooth=False)
                c.paint(stem, lit(stem, rgb("#e8e2cc"), 0.12 * pk.S))
                cap = mask_poly([(x - r, 30.9 - h + 0.15), (x, 30.9 - h - r * 0.85), (x + r, 30.9 - h + 0.15)])
                c.glaze(blur(cap, pk.S * 0.7), RUNE, 0.45, mode="add")
                if variant == "night":
                    c.glaze(blur(cap, pk.S * 1.6), RUNE, 0.6, mode="add")
                c.paint(cap, lit(cap, rgb("#3fd8c0"), 0.25 * pk.S, amb=0.75, diff=0.5, spec=0.8, shine=8))
            for x, h, r in toads:
                x += o
                stem = mask_line([(x, 31.0), (x + 0.1, 31.0 - h)], 0.5, smooth=False)
                c.paint(stem, lit(stem, rgb("#efe6cf"), 0.15 * pk.S))
                cap = mask_poly([(x - r, 31.0 - h + 0.3), (x - r * 0.6, 31.0 - h - r * 0.55), (x, 31.0 - h - r * 0.75),
                                 (x + r * 0.6, 31.0 - h - r * 0.55), (x + r, 31.0 - h + 0.3)])
                c.paint(cap, lit(cap, rgb("#c63a2e"), 0.3 * pk.S, amb=0.55, diff=0.7, spec=0.6, shine=10))
                for dx, dy in ((-0.45, -0.2), (0.25, -0.45), (0.6, 0.05)):
                    c.paint(mask_ellipse(x + dx * r, 31.0 - h + dy * r, 0.2, 0.15), rgb("#f6efe0"))
                if variant == "snow":                        # a cap of snow on each toadstool
                    sc = mask_ellipse(x, 31.0 - h - r * 0.55, r * 0.95, r * 0.42)
                    c.paint(sc, lit(sc, rgb("#f4f6fb"), 0.3 * pk.S, amb=0.7, diff=0.5, rim=0.3, rim_col=rgb("#b8c8ff")))
            if variant == "wet":
                for x, w in puddles:
                    pm = mask_ellipse(o + x, 31.25, w, 0.55)
                    c.paint(pm, lit(pm, rgb("#3a5a86"), 0.2 * pk.S, amb=0.6, diff=0.4, spec=1.0, shine=30))
                    c.paint(mask_line([(o + x - w * 0.5, 31.05), (o + x + w * 0.2, 31.05)], 0.12, smooth=False),
                            rgb("#bcd4f4"))
                drops = [(o + bx + lean, 30.8 - h) for bx, h, lean in blades[::5]]
                for dx, dy in drops:
                    c.paint(mask_ellipse(dx, dy, 0.17, 0.2), rgb("#cfe4ff"))
            elif variant == "snow":
                for (x, r), t in zip(cushions, tints):
                    sm = mask_ellipse(o + x, 31.0 - r * 0.5, r * 1.3, r * 0.75)
                    c.paint(sm, lit(sm, rgb("#eef2fa") * (0.94 + 0.06 * t), 0.5 * pk.S, amb=0.62, diff=0.55,
                                    rim=0.35, rim_col=rgb("#a9bdf0")))
                drift = mask_poly([(o - 0.5, 30.2), (o + GROUND_W + 0.5, 30.2), (o + GROUND_W + 0.5, 32.0),
                                   (o - 0.5, 32.0)], smooth=False)
                c.paint(drift, lit(drift, rgb("#e4e9f4"), 0.3 * pk.S, amb=0.7, diff=0.4))
                tips = lines_mask([((o + x, 30.0), (o + x + lean * 0.5, 30.0 - h * 0.45)) for x, h, lean in blades[::4]],
                                  0.2)
                c.paint(tips, lit(tips, rgb("#7aa64a"), 0.15 * pk.S, amb=0.7, diff=0.6))
            elif variant == "leaves":
                for x, y, ang, col in leaves:
                    x += o
                    dx, dy = math.cos(ang) * 0.55, math.sin(ang) * 0.3
                    lm = mask_poly([(x - dx, y - dy), (x - dy * 0.8, y + dx * 0.5), (x + dx, y + dy),
                                    (x + dy * 0.8, y - dx * 0.5)])
                    c.paint(lm, lit(lm, rgb(col), 0.2 * pk.S, amb=0.6, diff=0.7, spec=0.2))
            elif variant == "night":
                for x, y in flies:
                    fm = mask_ellipse(o + x, y, 0.22, 0.22)
                    c.glaze(blur(fm, pk.S * 0.9), rgb("#ffe680"), 0.9, mode="add")
                    c.paint(fm, rgb("#ffe46a"))
        return c.finish(OUTLINE)


def _leaf_litter(c, o, leaves):
    for x, y, ang, col in leaves:
        x += o
        dx, dy = math.cos(ang) * 0.55, math.sin(ang) * 0.3
        lm = mask_poly([(x - dx, y - dy), (x - dy * 0.8, y + dx * 0.5), (x + dx, y + dy), (x + dy * 0.8, y - dx * 0.5)])
        c.paint(lm, lit(lm, rgb(col), 0.2 * pk.S, amb=0.6, diff=0.7, spec=0.2))


def _night(c, o, glows=(), flies=(), width=GROUND_W):
    """Darker and bluer, with warm pools of light and fireflies."""
    whole = mask_poly([(o - 0.5, 20.0), (o + width + 0.5, 20.0), (o + width + 0.5, 32.0), (o - 0.5, 32.0)], smooth=False)
    c.glaze(whole, np.array([0.56, 0.6, 0.82], np.float32), 1.0, mode="mul")
    for gx, gw in glows:
        g = blur(mask_ellipse(o + gx, 30.6, gw, 1.6), pk.S * 1.6)
        c.glaze(g, rgb("#ffb35a"), 0.9, mode="add")
    for x, y in flies:
        fm = mask_ellipse(o + x, y, 0.22, 0.22)
        c.glaze(blur(fm, pk.S * 0.9), rgb("#ffe680"), 0.9, mode="add")
        c.paint(fm, rgb("#ffe46a"))


def street_strip(variant="moss"):
    """A kerb along the taskbar: worn concrete with joints and cracks, a weed or two, a storm drain, litter and
    a fire hydrant. One tile is three times as wide as the moss, so the hydrant and the cone come along rarely.
    Three copies side by side like the moss, so the middle one tiles."""
    rng = np.random.default_rng(57)
    joints = list(np.arange(16.0, STREET_W, 32.0))
    cracks = [[(x, 30.4), (x + rng.uniform(-0.8, 0.8), 31.0), (x + rng.uniform(-1.2, 1.2), 31.8)] for x in (27.0, 103.0, 170.0, 246.0, 329.0)]
    weeds = [(27.2, 1.8), (103.3, 2.4), (170.0, 1.5), (329.2, 2.0)]
    gum = [(rng.uniform(0, STREET_W), rng.uniform(30.6, 31.6)) for _ in range(26)]
    specks = [(rng.uniform(0, STREET_W), rng.uniform(30.4, 31.9)) for _ in range(180)]
    leaves = [(rng.uniform(0, STREET_W), rng.uniform(29.6, 30.4), rng.uniform(0, 3.1),
               rng.choice(["#c8641e", "#b8361f", "#e0a92a", "#8a5a2b"])) for _ in range(80)]
    concrete = rgb("#a3a2a6") * (0.72 if variant == "wet" else 1.0)
    spec = 0.5 if variant == "wet" else 0.05
    with pk.grid(STREET_W * 3, 32, pk.BASE_S):
        c = Canvas()
        for k in range(3):
            o = k * STREET_W
            kerb = mask_poly([(o - 0.5, 30.0), (o + STREET_W + 0.5, 30.0), (o + STREET_W + 0.5, 32.0), (o - 0.5, 32.0)], smooth=False)
            c.paint(kerb, lit(kerb, concrete, 0.25 * pk.S, amb=0.55, diff=0.6, spec=spec, shine=20) * (1 + 0.08 * noise(pk.S * 0.2, 41))[..., None])
            lip = mask_poly([(o - 0.5, 30.0), (o + STREET_W + 0.5, 30.0), (o + STREET_W + 0.5, 30.45), (o - 0.5, 30.45)], smooth=False)
            c.paint(lip, rgb("#c9c8cc") * (0.75 if variant == "wet" else 1.0))
            for x, y in specks:
                c.paint(mask_ellipse(o + x, y, 0.16, 0.12), rgb("#7c7b82"), 0.7)
            jm = lines_mask([((o + x, 30.05), (o + x, 32.0)) for x in joints], 0.16)
            c.paint(jm, rgb("#5d5c63"))
            for pts in cracks:
                c.paint(mask_line([(o + x, y) for x, y in pts], 0.13), rgb("#56555c"))
            for x, h in weeds:
                wm = lines_mask([((o + x, 30.3), (o + x + d, 30.3 - h * f)) for d, f in ((-0.7, 0.8), (-0.2, 1.0), (0.4, 0.9), (0.8, 0.6))], 0.2)
                c.paint(wm, lit(wm, rgb("#6fa845"), 0.12 * pk.S, amb=0.7, diff=0.6), silhouette=False)
            for x, y in gum:
                c.paint(mask_ellipse(o + x, y, 0.32, 0.18), rgb("#6e6c74"), 0.8)
            # storm drain in the kerb face
            dr = mask_poly([(o + 214.0, 30.7), (o + 226.0, 30.7), (o + 226.0, 32.0), (o + 214.0, 32.0)], smooth=False)
            c.paint(dr, lit(dr, rgb("#3a3940"), 0.15 * pk.S, amb=0.6, diff=0.5))
            c.paint(lines_mask([((o + x, 30.9), (o + x, 31.9)) for x in np.arange(215.0, 225.6, 1.1)], 0.3), rgb("#18171c"))
            # a crumpled paper and a bottle cap
            pm = mask_poly([(o + 40.0, 30.2), (o + 40.6, 29.3), (o + 41.6, 29.1), (o + 42.4, 29.6), (o + 42.2, 30.3)])
            c.paint(pm, lit(pm, rgb("#ece6d6"), 0.2 * pk.S, amb=0.6, diff=0.7))
            cm = mask_ellipse(o + 75.0, 30.15, 0.55, 0.28)
            c.paint(cm, lit(cm, rgb("#c63a2e"), 0.1 * pk.S, amb=0.6, diff=0.6, spec=0.8))
            # fire hydrant
            # fire hydrant, about three-quarters as tall as a pest: drawn small and scaled up around its foot
            hx, hk, foot = o + 56.0, 5.0, 30.4
            def HX(x): return hx + (x - hx) * hk
            def HY(y): return foot - (foot - y) * hk
            red = rgb("#c8342c")
            body = mask_poly([(HX(hx - 1.0), HY(30.2)), (HX(hx - 1.0), HY(26.6)), (HX(hx + 1.0), HY(26.6)), (HX(hx + 1.0), HY(30.2))], smooth=False)
            c.paint(body, lit(body, red, 1.2 * pk.S, amb=0.45, diff=0.85, spec=0.5, shine=12))
            dome = mask_ellipse(hx, HY(26.6), 1.25 * hk, 0.9 * hk)
            c.paint(dome, lit(dome, red, 1.0 * pk.S, amb=0.5, diff=0.8, spec=0.6))
            nut = mask_poly([(hx - 0.9, HY(25.75)), (hx - 0.6, HY(25.4)), (hx + 0.6, HY(25.4)), (hx + 0.9, HY(25.75)), (hx + 0.9, HY(25.95)), (hx - 0.9, HY(25.95))])
            c.paint(nut, lit(nut, rgb("#8f2621"), 0.3 * pk.S, amb=0.5, diff=0.8, spec=0.6))
            for ry in (27.2, 29.4):                              # the bonnet ring and a band near the foot
                ring = mask_poly([(HX(hx - 1.3), HY(ry)), (HX(hx + 1.3), HY(ry)), (HX(hx + 1.3), HY(ry + 0.45)), (HX(hx - 1.3), HY(ry + 0.45))], smooth=False)
                c.paint(ring, lit(ring, rgb("#a92c26"), 0.4 * pk.S, amb=0.5, diff=0.8, spec=0.4))
            for sx in (-1.0, 1.0):                               # side outlets with their caps
                nz = mask_ellipse(HX(hx + sx * 1.3), HY(28.35), 0.55 * hk, 0.5 * hk)
                c.paint(nz, lit(nz, rgb("#b7302a"), 0.5 * pk.S, amb=0.5, diff=0.8, spec=0.5))
                cap = mask_ellipse(HX(hx + sx * 1.55), HY(28.35), 0.22 * hk, 0.36 * hk)
                c.paint(cap, lit(cap, rgb("#9a2a24"), 0.3 * pk.S, amb=0.5, diff=0.8, spec=0.6))
            c.paint(mask_line([(HX(hx - 1.5), HY(28.7)), (HX(hx - 0.4), HY(29.15)), (HX(hx + 0.5), HY(29.1))], 0.18), rgb("#5b5b62"))   # a little chain
            c.paint(mask_ellipse(hx, HY(28.35), 0.4 * hk, 0.4 * hk), lit(mask_ellipse(hx, HY(28.35), 0.4 * hk, 0.4 * hk), rgb("#b02e28"), 0.4 * pk.S, spec=0.5))
            base = mask_poly([(HX(hx - 1.55), foot), (HX(hx - 1.55), HY(29.85)), (HX(hx + 1.55), HY(29.85)), (HX(hx + 1.55), foot)], smooth=False)
            c.paint(base, lit(base, rgb("#8e2620"), 0.4 * pk.S, amb=0.5, diff=0.8))
            # a traffic cone, a bit over half as tall as a pest
            kx, kk = o + 300.0, 3.6
            def KX(x): return kx + (x - kx) * kk
            def KY(y): return 30.3 - (30.3 - y) * kk
            cone = mask_poly([(KX(kx - 1.2), 30.0), (KX(kx - 0.25), KY(26.4)), (KX(kx + 0.25), KY(26.4)), (KX(kx + 1.2), 30.0)])
            c.paint(cone, lit(cone, rgb("#ee7a2a"), 0.8 * pk.S, amb=0.5, diff=0.8, spec=0.4))
            for y0, y1 in ((28.9, 28.45), (27.75, 27.35)):
                fx0, fx1 = 1.2 - (30.0 - y0) / 3.6 * 0.95, 1.2 - (30.0 - y1) / 3.6 * 0.95
                c.paint(mask_poly([(KX(kx - fx0), KY(y0)), (KX(kx + fx0), KY(y0)), (KX(kx + fx1), KY(y1)), (KX(kx - fx1), KY(y1))]), rgb("#f4f1ea"))
            cb = mask_poly([(KX(kx - 1.7), 30.35), (KX(kx + 1.7), 30.35), (KX(kx + 1.7), KY(29.85)), (KX(kx - 1.7), KY(29.85))], smooth=False)
            c.paint(cb, lit(cb, rgb("#c85a1e"), 0.4 * pk.S))
            if variant == "wet":
                for x, w in ((10.0, 4.5), (70.0, 3.5), (150.0, 5.0), (260.0, 4.0), (350.0, 3.0)):
                    pm = mask_ellipse(o + x, 30.35, w, 0.32)
                    c.paint(pm, lit(pm, rgb("#3a4a66"), 0.2 * pk.S, amb=0.6, diff=0.4, spec=1.0, shine=30))
                    c.paint(mask_line([(o + x - w * 0.5, 30.3), (o + x + w * 0.2, 30.3)], 0.1, smooth=False), rgb("#c6d6f0"))
                c.paint(mask_line([(HX(hx + 0.6), HY(27.0)), (HX(hx + 0.6), HY(29.6))], 0.3, smooth=False), rgb("#f08a80"))
                c.paint(mask_line([(KX(kx + 0.5), KY(27.0)), (KX(kx + 0.7), KY(29.6))], 0.25, smooth=False), rgb("#ffc49a"))
            elif variant == "snow":
                drift = mask_poly([(o - 0.5, 29.6), (o + STREET_W + 0.5, 29.6), (o + STREET_W + 0.5, 30.5), (o - 0.5, 30.5)], smooth=False)
                c.paint(drift, lit(drift, rgb("#e7ebf4"), 0.3 * pk.S, amb=0.7, diff=0.45))
                for x, r in ((8.0, 2.4), (31.0, 1.6), (62.0, 2.0), (95.0, 2.8), (141.0, 1.4), (190.0, 2.2), (236.0, 1.8), (282.0, 2.6), (318.0, 1.5), (365.0, 2.1)):
                    sm = mask_ellipse(o + x, 29.8, r * 1.6, r * 0.6)
                    c.paint(sm, lit(sm, rgb("#f1f4fa"), 0.4 * pk.S, amb=0.65, diff=0.55, rim=0.3, rim_col=rgb("#a9bdf0")))
                cap = mask_ellipse(hx, HY(26.0), 1.3 * hk, 0.42 * hk)
                c.paint(cap, lit(cap, rgb("#f4f6fb"), 0.6 * pk.S, amb=0.7, diff=0.5, rim=0.3, rim_col=rgb("#a9bdf0")))
                ccap = mask_ellipse(kx, KY(26.5), 0.45 * kk, 0.22 * kk)
                c.paint(ccap, lit(ccap, rgb("#f4f6fb"), 0.4 * pk.S, amb=0.7, diff=0.5))
                c.paint(mask_poly([(o + 212.0, 30.6), (o + 228.0, 30.6), (o + 228.0, 31.2), (o + 212.0, 31.2)], smooth=False), rgb("#5c6270"), 0.6)
            elif variant == "leaves":
                _leaf_litter(c, o, leaves)
            elif variant == "night":
                _night(c, o, glows=((20.0, 11.0), (150.0, 12.0), (280.0, 11.0)), width=STREET_W)
        return c.finish(OUTLINE)


def grass_strip(variant="moss"):
    """A lawn along the taskbar: thick bright grass, clover, daisies, a dandelion and a few pebbles."""
    rng = np.random.default_rng(73)
    blades_back = [(rng.uniform(0, GROUND_W), rng.uniform(1.2, 3.2), rng.uniform(-0.8, 0.8)) for _ in range(300)]
    blades_front = [(rng.uniform(0, GROUND_W), rng.uniform(0.8, 2.2), rng.uniform(-0.6, 0.6)) for _ in range(340)]
    clover = [(rng.uniform(0, GROUND_W), rng.uniform(30.2, 30.9)) for _ in range(16)]
    daisies = [(7.0, 3.3), (23.0, 2.6), (44.0, 3.8), (71.0, 2.9), (93.0, 3.4), (110.0, 2.4)]
    dandelions = [(58.0, 4.2), (121.0, 3.6)]
    pebbles = [(rng.uniform(0, GROUND_W), rng.uniform(0.35, 0.6)) for _ in range(6)]
    leaves = [(rng.uniform(0, GROUND_W), rng.uniform(28.6, 30.9), rng.uniform(0, 3.1),
               rng.choice(["#c8641e", "#b8361f", "#e0a92a", "#8a5a2b"])) for _ in range(34)]
    flies = [(rng.uniform(0, GROUND_W), rng.uniform(24.6, 27.4)) for _ in range(8)]
    wet = 0.72 if variant == "wet" else 1.0
    with pk.grid(GROUND_W * 3, 32, pk.BASE_S):
        c = Canvas()
        for k in range(3):
            o = k * GROUND_W
            band = mask_poly([(o - 0.5, 30.2), (o + GROUND_W + 0.5, 30.2), (o + GROUND_W + 0.5, 32.0), (o - 0.5, 32.0)], smooth=False)
            c.paint(band, lit(band, rgb("#3f7a30") * wet, 0.3 * pk.S, amb=0.5, diff=0.7) * (1 + 0.18 * noise(pk.S * 0.15, 43))[..., None])
            gb = lines_mask([((o + x, 30.9), (o + x + lean, 30.9 - h)) for x, h, lean in blades_back], 0.24)
            c.paint(gb, lit(gb, rgb("#4f9638") * wet, 0.15 * pk.S, amb=0.65, diff=0.6), silhouette=False)   # no ink outline on blades
            for x, h in daisies:
                x += o
                c.paint(mask_line([(x, 30.9), (x + 0.15, 30.9 - h)], 0.16, smooth=False), rgb("#4d8a34"), silhouette=False)
                cy = 30.9 - h
                for a in np.linspace(0, math.tau, 8, endpoint=False):
                    pm = mask_ellipse(x + math.cos(a) * 0.55, cy + math.sin(a) * 0.4, 0.34, 0.24)
                    c.paint(pm, lit(pm, rgb("#fbf8ef"), 0.08 * pk.S, amb=0.8, diff=0.4))
                c.paint(mask_ellipse(x, cy, 0.3, 0.26), rgb("#f2c23a"))
            for x, h in dandelions:
                x += o
                c.paint(mask_line([(x, 30.9), (x - 0.2, 30.9 - h)], 0.16, smooth=False), rgb("#4d8a34"), silhouette=False)
                dm = mask_ellipse(x - 0.2, 30.9 - h, 0.75, 0.6)
                c.paint(dm, lit(dm, rgb("#f5d03a"), 0.15 * pk.S, amb=0.7, diff=0.6))
            for x, y in clover:
                for dx, dy in ((-0.35, 0.0), (0.35, 0.0), (0.0, -0.35)):
                    cm = mask_ellipse(o + x + dx, y + dy, 0.36, 0.3)
                    c.paint(cm, lit(cm, rgb("#3f8a3a") * wet, 0.1 * pk.S, amb=0.6, diff=0.7))
            for px, r in pebbles:
                pm = mask_ellipse(o + px, 31.0, r * 1.3, r * 0.8)
                c.paint(pm, lit(pm, rgb("#9a948c"), 0.3 * pk.S, amb=0.45, diff=0.8, spec=0.3))
            gf = lines_mask([((o + x, 31.2), (o + x + lean, 31.2 - h)) for x, h, lean in blades_front], 0.22)
            c.paint(gf, lit(gf, rgb("#7cc04a") * wet, 0.15 * pk.S, amb=0.72, diff=0.6, spec=0.4 if variant == "wet" else 0.0), silhouette=False)
            if variant == "wet":
                for x, w in ((15.0, 4.0), (64.0, 3.0), (100.0, 4.5)):
                    pm = mask_ellipse(o + x, 31.3, w, 0.45)
                    c.paint(pm, lit(pm, rgb("#3a5a86"), 0.2 * pk.S, amb=0.6, diff=0.4, spec=1.0, shine=30))
                for bx, h, lean in blades_front[::6]:
                    c.paint(mask_ellipse(o + bx + lean, 31.2 - h, 0.17, 0.2), rgb("#d4e8ff"), silhouette=False)
            elif variant == "snow":
                drift = mask_poly([(o - 0.5, 30.0), (o + GROUND_W + 0.5, 30.0), (o + GROUND_W + 0.5, 32.0), (o - 0.5, 32.0)], smooth=False)
                c.paint(drift, lit(drift, rgb("#e6ebf5"), 0.3 * pk.S, amb=0.7, diff=0.45))
                for x in np.arange(4.0, GROUND_W, 11.0):
                    sm = mask_ellipse(o + x + rng.uniform(-2, 2), 30.0, rng.uniform(2.0, 4.0), 0.7)
                    c.paint(sm, lit(sm, rgb("#f1f4fa"), 0.4 * pk.S, amb=0.65, diff=0.55, rim=0.3, rim_col=rgb("#a9bdf0")))
                tips = lines_mask([((o + x, 29.9), (o + x + lean * 0.5, 29.9 - h * 0.4)) for x, h, lean in blades_back[::3]], 0.2)
                c.paint(tips, lit(tips, rgb("#6c9e46"), 0.15 * pk.S, amb=0.7, diff=0.6), silhouette=False)
            elif variant == "leaves":
                _leaf_litter(c, o, leaves)
            elif variant == "night":
                _night(c, o, flies=flies)
        return c.finish(OUTLINE)


GROUND_KINDS = {"moss": ground_strip, "street": street_strip, "grass": grass_strip}
GROUND_WIDTHS = {"street": STREET_W}
GROUND_TOPS = {"street": 0}        # the street's tile is the full height: the hydrant stands taller than the 8-row strip


def save_ground(scales, kinds=None, variants=None):
    """pets/_ground/styles/painted/: the middle tile of each ground's strip at each scale, for every weather
    variant (moss, moss_wet, street, street_snow, grass_night, ...)."""
    out = os.path.join(ROOT, "_ground", "styles", "painted")
    for kind, strip in GROUND_KINDS.items():
      if kinds and kind not in kinds:
          continue
      gw = GROUND_WIDTHS.get(kind, GROUND_W)
      for variant in GROUND_VARIANTS:
        if variants and variant not in variants:
            continue
        prem = strip(variant)
        name = kind if variant == "moss" else f"{kind}_{variant}"
        for sc in scales:
            os.makedirs(os.path.join(out, "frames", str(sc)), exist_ok=True)
            wide = pk.to_sprite(prem, sc, OUTLINE)
            tile = wide.crop((gw * sc, GROUND_TOPS.get(kind, 24) * sc, 2 * gw * sc, 32 * sc))
            tile.save(os.path.join(out, "frames", str(sc), f"{name}_r.png"))
            tile.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(out, "frames", str(sc), f"{name}_l.png"))
        print(f"  _ground: painted {name}")
    with open(os.path.join(out, "style.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Painted", "smooth": True, "scales": scales}, f, indent=2)


def main():
    quick = "--quick" in sys.argv
    scales = [4] if quick else SCALES
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    grounds = [a for a in only if a in ("street", "grass")]
    if grounds:                                  # just these grounds: python make_painted.py street grass [--variants=wet,snow]
        vs = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--variants=")), None)
        save_ground(scales, grounds, vs)
        return
    if not only or "ground" in only:
        save_ground(scales)
        if only == ["ground"]:
            return
    meta = {"name": "Painted", "smooth": True}
    cshift = container_shift()
    for kind in ("crow", "magpie", "seagull"):
        if not only or kind in only:
            save_style(kind, bird_frames(kind), scales, meta, cshift)
    import painted_mammals
    for kind in ("jimothy", "raccoon", "possum", "rat", "cat", "bear"):
        if not only or kind in only:
            save_style(kind, painted_mammals.frames_for(kind), scales, meta, cshift)
    if not only or "can" in only:
        cans = {"can_idle": lambda: trash_can(),
                "can_rattle_0": lambda: trash_can(rattle=3.0, shift=0.4),
                "can_rattle_1": lambda: trash_can(rattle=-3.0, shift=-0.4),
                "dumpster_idle": lambda: dumpster(),
                "dumpster_rattle_0": lambda: dumpster(rattle=1.2, shift=0.4),
                "dumpster_rattle_1": lambda: dumpster(rattle=-1.2, shift=-0.4),
                "bin_idle": lambda: wheelie_bin(),
                "bin_rattle_0": lambda: wheelie_bin(rattle=3.0, shift=0.4),
                "bin_rattle_1": lambda: wheelie_bin(rattle=-3.0, shift=-0.4)}
        for i in range(4):
            cans[f"dumpster_fire_{i}"] = lambda i=i: dumpster(lid="fire", fire=i)
        for i in range(3):
            cans[f"dumpster_smoke_{i}"] = lambda i=i: dumpster(lid="off", smoke=i)
        save_style("_trashcan", cans, scales, meta, cshift)


if __name__ == "__main__":
    main()

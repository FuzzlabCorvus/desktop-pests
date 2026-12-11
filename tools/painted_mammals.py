"""
Painted (fantasy) style for the ground pests: Jimothy, the regular raccoon, the possum, the rat and the
stray cat -- including their dig / hide animations inside the painted trash can.

Geometry follows the pixel-art versions (same 40x32 logical grid, feet on row 29) so every
animation and behaviour lines up between the two styles.
"""
import math

import numpy as np

from paintkit import (S, W, H, Canvas, rgb, lit, mask_poly, mask_ellipse, mask_line, taper_poly, blur, streaks,
                      lines_mask, polys_mask, rotate)
import make_painted as MP
import paintkit as PK

OUTLINE = MP.OUTLINE
MOON = MP.MOON
WARM = MP.WARM

SPECIES = {
    "jimothy": dict(kind="raccoon", fur=rgb("#8e8992"), light=rgb("#c3bec4"), dark=rgb("#4b4751"),
                    belly=rgb("#cdc7c3"), leg=rgb("#615c66"), paw=rgb("#2a262d"), mask=rgb("#141217"),
                    face=rgb("#eeebe4"), ear_in=rgb("#8c6f72"), nose=rgb("#121014"),
                    by=16, body=(17, 8.4, 7.6), hips=(11, 21, 13, 20), head=(25, -3), tail="stub",
                    item="paper"),
    "raccoon": dict(kind="raccoon", fur=rgb("#87828b"), light=rgb("#bdb7bd"), dark=rgb("#47434c"),
                    belly=rgb("#c9c3bf"), leg=rgb("#5a555f"), paw=rgb("#28242b"), mask=rgb("#131116"),
                    face=rgb("#ece9e2"), ear_in=rgb("#8c6f72"), nose=rgb("#121014"),
                    by=17, body=(19, 10.6, 6.0), hips=(12, 25, 14, 24), head=(29, -3), tail="ringed",
                    item="paper"),
    "possum": dict(kind="possum", fur=rgb("#c9c6c1"), light=rgb("#efede8"), dark=rgb("#6c686a"),
                   belly=rgb("#8d898a"), leg=rgb("#2c282c"), paw=rgb("#e6a5a8"), face=rgb("#f3f1ec"),
                   ear=rgb("#16131a"), nose=rgb("#e08f98"), tail_col=rgb("#e2b0ac"),
                   by=19, body=(18, 10.0, 6.0), hips=(12, 22, 14, 21), head=(29, -2), tail="naked", item="apple"),
    "rat": dict(kind="rat", fur=rgb("#7c6c62"), light=rgb("#a8978a"), dark=rgb("#4e423c"), belly=rgb("#b5a796"),
                leg=rgb("#5a4b44"), paw=rgb("#e3a6a6"), nose=rgb("#e39aa0"), ear=rgb("#a98a86"),
                tail_col=rgb("#d9a8a2"), by=24, body=(19.5, 6.4, 4.0), hips=(16, 23, 17, 22), head=(26, -1),
                tail="naked_thin", item="cheese"),
    "cat": dict(kind="cat", fur=rgb("#d9873f"), light=rgb("#f2b878"), dark=rgb("#8f4a1d"), belly=rgb("#f4dcb4"),
                leg=rgb("#d07e38"), paw=rgb("#f2dcb6"), nose=rgb("#e58f92"), stripe=rgb("#9a4f1f"),
                eye=rgb("#9fe060"), by=20, body=(17.5, 8.6, 4.6), hips=(12, 23, 13, 22), head=(27, -4),
                tail="cat", item="fishbone"),
    "bear": dict(kind="bear", fur=rgb("#8a5a34"), light=rgb("#c28c5a"), dark=rgb("#4c301e"), belly=rgb("#a9784a"),
                 leg=rgb("#6c4428"), paw=rgb("#2c1e16"), muzzle=rgb("#d9b58a"), nose=rgb("#1c1412"),
                 ear_in=rgb("#a0705a"), by=17, body=(17.5, 11.6, 7.4), hips=(9, 25, 12, 27), head=(30, -3),
                 tail="bear", item="honey"),
}

M = dict(SPECIES["jimothy"])     # the species being drawn


def use(name):
    M.clear()
    M.update(SPECIES[name])


# ---------------------------------------------------------------- fur helpers

def fur_strokes(c, m, angle, density=1.0, length=0.55, seed=0, light=None, dark=None, op=0.33):
    """Short painted strokes following the fur direction, inside mask m."""
    ys, xs = np.nonzero(m > 0.5)
    if len(xs) == 0:
        return
    rng = np.random.default_rng(seed + len(xs) % 997)
    n = int(len(xs) / (S * S) * 9 * density)
    idx = rng.integers(0, len(xs), size=max(8, n))
    light_s, dark_s = [], []
    for k, i in enumerate(idx):
        x, y = xs[i] / S, ys[i] / S
        a = math.radians(angle + rng.uniform(-18, 18))
        ln = length * rng.uniform(0.6, 1.3)
        seg = ((x, y), (x + math.cos(a) * ln, y + math.sin(a) * ln))
        (light_s if k % 2 else dark_s).append(seg)
    c.paint(lines_mask(light_s, 0.07) * m, light if light is not None else M["light"], op, silhouette=False)
    c.paint(lines_mask(dark_s, 0.07) * m, dark if dark is not None else M["dark"], op * 0.9, silhouette=False)


def tufts(c, cx, cy, rx, ry, col, arc=(200, 340), n=14, ln=0.8, back=0.5, seed=1):
    """Little fur tufts sticking out of an ellipse's edge (top arc by default)."""
    rng = np.random.default_rng(seed)
    polys = []
    a0, a1 = arc
    for k in range(n):
        a = math.radians(a0 + (a1 - a0) * (k + rng.uniform(0.1, 0.9)) / n)
        px, py = cx + math.cos(a) * rx * 0.96, cy + math.sin(a) * ry * 0.96
        nx, ny = math.cos(a), math.sin(a)
        tx, ty = px + (nx - back) * ln * rng.uniform(0.6, 1.2), py + ny * ln * rng.uniform(0.6, 1.2)
        w = 0.42
        polys.append([(px - ny * w, py + nx * w), (tx, ty), (px + ny * w, py - nx * w)])
    m = polys_mask(polys)
    c.paint(m, lit(m, col, 0.3 * S, amb=0.5, diff=0.7, rim=0.5, rim_col=MOON))


def furry(c, m, base, rad, angle=200, density=1.0, seed=0, rim=0.55):
    col = lit(m, base, rad * S, amb=0.42, diff=0.78, spec=0.06, rim=rim, rim_col=MOON, bounce=0.25, bounce_col=WARM)
    col = col * (1 + 0.16 * streaks(angle, seed=seed % 5, length=0.5))[..., None]
    c.paint(m, col)
    fur_strokes(c, m, angle, density=density, seed=seed)


def ellipse_pts(cx, cy, rx, ry, n=16):
    return [(cx + math.cos(2 * math.pi * k / n) * rx, cy + math.sin(2 * math.pi * k / n) * ry) for k in range(n)]


# ---------------------------------------------------------------- limbs & tails

def leg(c, hip, foot, far=False, width=1.45, paw_fwd=1.0):
    col = M["leg"] * (0.72 if far else 1.0)
    hx, hy = hip
    fx, fy = foot
    m = mask_poly(taper_poly([hip, ((hx + fx) / 2, (hy + fy) / 2), foot], width, width * 0.72), smooth=False)
    c.paint(m, lit(m, col, 0.45 * S, amb=0.45, diff=0.75, rim=0.4, rim_col=MOON))
    fur_strokes(c, m, 100, density=0.8, seed=int(hx * 7 + fy), light=col * 1.4, dark=col * 0.6, op=0.25)
    pm = mask_ellipse(fx + 0.35 * paw_fwd, fy + 0.62, 1.05, 0.55)
    c.paint(pm, lit(pm, M["paw"] * (0.8 if far else 1.0), 0.25 * S, amb=0.5, diff=0.7, spec=0.2))


def tail_stub(c, cx, cy, up=0.0):
    m = mask_ellipse(cx, cy - up, 3.6, 2.7)
    furry(c, m, M["fur"], 1.1, angle=180, seed=3)
    for dx in (-2.3, -0.2):
        band = mask_ellipse(cx + dx, cy - up, 0.75, 2.8) * m
        c.paint(blur(band, S * 0.12) * m, M["mask"], 0.85, silhouette=False)
    tufts(c, cx, cy - up, 3.6, 2.7, M["fur"], arc=(140, 260), n=8, ln=0.7, back=0.0, seed=4)


def tail_path(c, path, w0, w1, base, ringed=False, stripes=False, tip=None, naked=False, fluffy=True, seed=5):
    m = mask_poly(taper_poly(path, w0, w1), smooth=False)
    if naked:
        c.paint(m, lit(m, base, 0.35 * S, amb=0.5, diff=0.7, spec=0.5, spec_col=(1, 0.9, 0.9), shine=12))
        # faint scale rings
        n = len(path)
        segs = []
        for i in range(1, n - 1, 2):
            (x0, y0), (x1, y1) = path[i - 1], path[i + 1]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln, dx / ln
            x, y = path[i]
            segs.append(((x - nx * w0 * 0.5, y - ny * w0 * 0.5), (x + nx * w0 * 0.5, y + ny * w0 * 0.5)))
        c.paint(lines_mask(segs, 0.05) * m, base * 0.7, 0.4, silhouette=False)
        return m
    furry(c, m, base, 0.8, angle=math.degrees(math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])),
          seed=seed)
    if ringed or stripes:
        bands = []
        k = 0
        for i in range(2, len(path) - 1, 3):
            (x0, y0), (x1, y1) = path[i - 1], path[i + 1]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln, dx / ln
            x, y = path[i]
            w = (w0 + (w1 - w0) * i / len(path)) * 0.75
            if k % 2 == 0:
                bands.append([(x - nx * w - dx * 0.25, y - ny * w - dy * 0.25), (x + nx * w - dx * 0.25, y + ny * w - dy * 0.25),
                              (x + nx * w + dx * 0.25, y + ny * w + dy * 0.25), (x - nx * w + dx * 0.25, y - ny * w + dy * 0.25)])
            k += 1
        bm = blur(polys_mask(bands), S * 0.1) * m
        c.paint(bm, M["mask"] if ringed else M["stripe"], 0.85 if ringed else 0.7, silhouette=False)
    if tip is not None:
        tm = mask_ellipse(path[-1][0], path[-1][1], w1 * 0.75, w1 * 0.75) * m
        c.paint(blur(tm, S * 0.15), tip, 0.9, silhouette=False)
    return m


def spine(x0, y0, x1, y1, bend=0.0, n=13):
    pts = []
    for i in range(n):
        t = i / (n - 1)
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t - math.sin(math.pi * t) * bend
        pts.append((x, y))
    return pts


# ---------------------------------------------------------------- heads

def eye_dot(c, ex, ey, r, state, glint=(1, 1, 0.95), iris=None):
    if state in ("closed", "none"):
        c.paint(mask_line([(ex - r * 1.1, ey), (ex, ey + r * 0.6), (ex + r * 1.1, ey)], 0.16), M["light"] * 0.9, 0.95,
                silhouette=False)
        return
    rr = r * (1.25 if state == "wide" else 1.0)
    c.paint(mask_ellipse(ex, ey, rr, rr), rgb("#070608"), silhouette=False)
    if iris is not None:
        c.paint(mask_ellipse(ex, ey, rr * 0.72, rr * 0.72), iris, 0.55, silhouette=False)
    c.paint(mask_ellipse(ex - rr * 0.35, ey - rr * 0.35, rr * 0.3, rr * 0.3), glint, silhouette=False)


def whiskers(c, x, y, n=3, ln=2.2, col=(0.92, 0.9, 0.86)):
    segs = [((x, y + k * 0.3), (x + ln, y - 0.4 + k * 0.55)) for k in range(n)]
    c.paint(lines_mask(segs, 0.05), col, 0.55, silhouette=False)


def raccoon_head(c, hx, hy, eye="open"):
    for k, ex in enumerate((hx - 4.4, hx - 1.4)):
        ey = hy - 4.2
        em = mask_poly([(ex - 1.5, ey + 1.6), (ex - 0.7, ey - 1.3), (ex + 0.4, ey - 1.7), (ex + 1.5, ey + 1.3)])
        c.paint(em, lit(em, M["dark"] * (0.8 if k == 0 else 1.0), 0.4 * S, amb=0.5, diff=0.7, rim=0.5, rim_col=MOON))
        c.paint(mask_line([(ex - 1.2, ey + 0.4), (ex - 0.5, ey - 1.3), (ex + 0.5, ey - 1.6), (ex + 1.2, ey + 0.3)], 0.22) * em,
                M["face"], 0.85, silhouette=False)
        c.paint(mask_ellipse(ex, ey + 0.1, 0.55, 0.85), M["ear_in"], 0.8, silhouette=False)
    pts = [(hx - 5.8, hy + 0.6), (hx - 4.8, hy - 3.0), (hx - 1.5, hy - 4.6), (hx + 2.2, hy - 4.2), (hx + 5.4, hy - 1.8),
           (hx + 6.0, hy + 1.6), (hx + 2.5, hy + 4.4), (hx - 2.5, hy + 4.6), (hx - 5.4, hy + 3.0)]
    hm = mask_poly(pts)
    furry(c, hm, M["fur"], 1.6, angle=190, seed=7)
    tufts(c, hx - 1.2, hy + 1.5, 4.8, 3.3, M["light"], arc=(110, 200), n=7, ln=0.9, back=-0.4, seed=8)
    # white brow, black bandit mask, white muzzle
    brow = mask_ellipse(hx + 2.0, hy - 2.1, 3.9, 1.05) * hm
    c.paint(blur(brow, S * 0.18) * hm, M["face"], 0.9, silhouette=False)
    # bandit mask: a soft lobe around the eye sweeping back to the cheek, plus a dark stripe down the nose
    band = mask_poly([(hx - 4.4, hy - 0.9), (hx - 1.2, hy - 1.7), (hx + 1.6, hy - 2.0), (hx + 3.6, hy - 1.4),
                      (hx + 4.4, hy - 0.2), (hx + 3.8, hy + 0.9), (hx + 2.0, hy + 1.3), (hx - 0.6, hy + 1.0),
                      (hx - 3.8, hy + 0.9)])
    c.paint(blur(band, S * 0.22) * hm, M["mask"], 0.93, silhouette=False)
    cheek = mask_ellipse(hx + 1.8, hy + 2.5, 3.6, 1.4) * hm
    c.paint(blur(cheek, S * 0.2) * hm, M["face"], 0.85, silhouette=False)
    sn = mask_ellipse(hx + 5.9, hy + 1.3, 2.9, 1.9)
    c.paint(sn, lit(sn, M["face"], 0.8 * S, amb=0.55, diff=0.6, rim=0.3, rim_col=MOON))
    c.paint(blur(mask_line([(hx + 3.6, hy - 0.5), (hx + 7.6, hy + 0.2)], 0.45), S * 0.12) * np.maximum(sn, hm),
            M["mask"], 0.75, silhouette=False)
    nm = mask_ellipse(hx + 8.4, hy + 0.7, 0.95, 0.8)
    c.paint(nm, lit(nm, M["nose"], 0.25 * S, amb=0.5, diff=0.6, spec=1.0, shine=10))
    if eye not in ("closed", "none"):
        c.paint(mask_ellipse(hx + 2.1, hy - 0.4, 0.95, 0.85), rgb("#3a3540"), 0.9, silhouette=False)
    eye_dot(c, hx + 2.1, hy - 0.4, 0.62, eye, iris=rgb("#b07a2e"))
    whiskers(c, hx + 6.6, hy + 1.6, ln=2.0)
    return hm


def bear_head(c, hx, hy, eye="open", mouth=None):
    """A friendly brown bear: round head, round ears, tan muzzle, small kind eyes."""
    for k, (ex, ey) in enumerate(((hx - 3.0, hy - 4.4), (hx + 1.0, hy - 5.0))):
        em = mask_ellipse(ex, ey, 2.1, 1.95)
        c.paint(em, lit(em, M["fur"] * (0.78 if k == 0 else 0.95), 0.6 * S, amb=0.5, diff=0.7, rim=0.5, rim_col=MOON))
        c.paint(blur(mask_ellipse(ex + 0.2, ey + 0.2, 1.05, 0.95), S * 0.12) * em, M["ear_in"], 0.8, silhouette=False)
    hm = mask_ellipse(hx, hy, 5.1, 4.5)
    furry(c, hm, M["fur"], 1.7, angle=190, seed=71)
    tufts(c, hx - 0.8, hy + 1.6, 4.8, 3.2, M["light"], arc=(100, 200), n=7, ln=0.8, back=-0.4, seed=72)
    c.paint(blur(mask_ellipse(hx - 0.6, hy - 2.4, 3.2, 1.3), S * 0.4) * hm, M["light"], 0.4, silhouette=False)
    mz = mask_ellipse(hx + 4.6, hy + 1.3, 3.0, 2.1)
    c.paint(mz, lit(mz, M["muzzle"], 0.8 * S, amb=0.55, diff=0.6, rim=0.3, rim_col=MOON))
    fur_strokes(c, mz, 180, density=0.6, seed=73, light=M["muzzle"] * 1.1, dark=M["muzzle"] * 0.8, op=0.2)
    nm = mask_ellipse(hx + 7.0, hy + 0.5, 1.05, 0.8)
    c.paint(nm, lit(nm, M["nose"], 0.25 * S, amb=0.5, diff=0.6, spec=1.0, shine=10))
    if mouth == "open":
        om = mask_ellipse(hx + 4.8, hy + 2.6, 0.9, 0.65)
        c.paint(om, rgb("#2a1612"), silhouette=False)
        c.paint(mask_ellipse(hx + 4.9, hy + 2.95, 0.55, 0.3) * om, rgb("#e7a2a0"), silhouette=False)
    else:
        c.paint(mask_line([(hx + 3.5, hy + 2.5), (hx + 4.6, hy + 3.1), (hx + 5.9, hy + 2.6)], 0.12), M["dark"] * 0.8, 0.8,
                silhouette=False)                                         # a little smile
    eye_dot(c, hx + 2.2, hy - 1.2, 0.6, eye, iris=rgb("#6a3e1e"))
    return hm


def item_honey(c, x, y):
    pot = mask_ellipse(x + 1.8, y + 2.5, 2.0, 2.2)
    c.paint(pot, lit(pot, rgb("#c9862a"), 0.6 * S, amb=0.5, diff=0.7, spec=0.7, shine=14))
    c.paint(blur(mask_ellipse(x + 1.3, y + 2.0, 0.8, 1.2), S * 0.2) * pot, rgb("#ffd56a"), 0.6, silhouette=False)
    cloth = mask_poly([(x - 0.4, y + 0.9), (x + 1.8, y - 0.1), (x + 4.0, y + 0.9), (x + 1.8, y + 1.5)])
    c.paint(cloth, lit(cloth, rgb("#e8dcc0"), 0.3 * S, amb=0.6, diff=0.6))
    c.paint(mask_line([(x - 0.2, y + 1.2), (x + 3.8, y + 1.2)], 0.14), rgb("#a2463a"), 0.9)
    drip = mask_poly(taper_poly([(x + 3.4, y + 1.4), (x + 3.6, y + 2.6)], 0.5, 0.3), smooth=False)
    c.paint(drip, lit(drip, rgb("#f0b034"), 0.2 * S, amb=0.6, diff=0.6, spec=0.8))


def possum_head(c, hx, hy, eye="open", mouth=None):
    nk = mask_ellipse(hx - 4, hy + 1, 2.8, 2.8)
    furry(c, nk, M["dark"], 1.0, angle=180, seed=11)
    em = mask_ellipse(hx - 3.0, hy - 3.3, 1.5, 1.75)
    c.paint(em, lit(em, M["ear"], 0.5 * S, amb=0.5, diff=0.7, spec=0.4, rim=0.4, rim_col=MOON))
    pts = [(hx - 4.2, hy + 0.8), (hx - 3.6, hy - 2.6), (hx - 0.5, hy - 3.6), (hx + 3.0, hy - 2.4), (hx + 6.4, hy - 0.4),
           (hx + 8.2, hy + 0.9), (hx + 7.6, hy + 2.6), (hx + 3.6, hy + 3.2), (hx - 1.0, hy + 3.6), (hx - 3.6, hy + 2.6)]
    hm = mask_poly(pts)
    furry(c, hm, M["face"], 1.3, angle=185, seed=12, density=0.7)
    c.paint(blur(mask_ellipse(hx + 1.6, hy - 0.8, 1.4, 1.0), S * 0.3) * hm, M["dark"], 0.35, silhouette=False)
    em2 = mask_ellipse(hx - 1.0, hy - 3.4, 1.45, 1.7)
    c.paint(em2, lit(em2, M["ear"], 0.5 * S, amb=0.5, diff=0.7, spec=0.5, rim=0.5, rim_col=MOON))
    c.paint(blur(mask_ellipse(hx - 1.0, hy - 4.7, 1.0, 0.5), S * 0.1) * em2, M["light"], 0.8, silhouette=False)
    nm = mask_ellipse(hx + 7.9, hy + 1.2, 0.8, 0.65)
    c.paint(nm, lit(nm, M["nose"], 0.2 * S, amb=0.6, diff=0.6, spec=0.9, shine=10))
    if eye == "x":
        segs = [((hx + 0.8, hy - 1.5), (hx + 2.2, hy - 0.1)), ((hx + 2.2, hy - 1.5), (hx + 0.8, hy - 0.1))]
        c.paint(lines_mask(segs, 0.2), rgb("#0b0a0c"), silhouette=False)
    else:
        eye_dot(c, hx + 1.5, hy - 0.8, 0.5, eye)
    if mouth == "hiss":
        mm = mask_poly([(hx + 2.6, hy + 2.0), (hx + 7.4, hy + 2.0), (hx + 6.4, hy + 3.6), (hx + 3.0, hy + 3.2)], smooth=False)
        c.paint(mm, rgb("#5a2430"))
        teeth = [[(x, hy + 2.0), (x + 0.25, hy + 2.8), (x + 0.5, hy + 2.0)] for x in np.arange(hx + 3.0, hx + 7.0, 0.65)]
        c.paint(polys_mask(teeth), rgb("#f6f2e8"))
    elif mouth == "tongue":
        tm = mask_ellipse(hx + 5.4, hy + 3.4, 0.55, 1.1)
        c.paint(tm, lit(tm, rgb("#e07a88"), 0.2 * S, amb=0.6, diff=0.6, spec=0.6))
    whiskers(c, hx + 6.6, hy + 1.8, ln=2.0)
    return hm


def rat_head(c, hx, hy, eye="open"):
    em = mask_ellipse(hx - 1.4, hy - 2.7, 1.9, 1.9)
    c.paint(em, lit(em, M["ear"], 0.5 * S, amb=0.55, diff=0.7, rim=0.4, rim_col=MOON))
    c.paint(mask_ellipse(hx - 1.3, hy - 2.6, 1.1, 1.1), M["paw"], 0.75, silhouette=False)
    pts = [(hx - 3.2, hy + 0.4), (hx - 2.4, hy - 2.0), (hx + 0.4, hy - 2.6), (hx + 3.4, hy - 1.2), (hx + 5.4, hy + 0.4),
           (hx + 5.0, hy + 1.6), (hx + 2.0, hy + 2.4), (hx - 1.6, hy + 2.6)]
    hm = mask_poly(pts)
    furry(c, hm, M["fur"], 1.0, angle=185, seed=21)
    c.paint(blur(mask_ellipse(hx + 1.6, hy + 1.6, 3.0, 0.9), S * 0.2) * hm, M["belly"], 0.6, silhouette=False)
    nm = mask_ellipse(hx + 5.3, hy + 0.6, 0.5, 0.45)
    c.paint(nm, lit(nm, M["nose"], 0.15 * S, amb=0.6, diff=0.6, spec=0.8))
    eye_dot(c, hx + 1.3, hy - 0.6, 0.48, eye)
    whiskers(c, hx + 4.4, hy + 0.8, ln=2.2)
    return hm


def cat_head(c, hx, hy, eye="open", mouth=None, item=None):
    for k, ex in enumerate((hx - 3.0, hx + 0.6)):
        ey = hy - 3.3
        ear = mask_poly([(ex - 1.8, ey + 1.6), (ex + 0.2, ey - 2.6), (ex + 1.8, ey + 1.4)], smooth=False)
        if k == 1:     # the stray's notched ear
            ear = np.clip(ear - mask_poly([(ex + 0.6, ey - 1.6), (ex + 1.6, ey - 1.0), (ex + 0.9, ey - 0.6)], smooth=False), 0, 1)
        c.paint(ear, lit(ear, M["fur"] * (0.85 if k == 0 else 1.0), 0.4 * S, amb=0.5, diff=0.75, rim=0.5, rim_col=MOON))
        inner = mask_poly([(ex - 0.9, ey + 1.2), (ex + 0.2, ey - 1.2), (ex + 0.9, ey + 1.1)]) * ear
        c.paint(blur(inner, S * 0.1) * ear, M["nose"] * 0.9, 0.7, silhouette=False)
    pts = [(hx - 4.2, hy + 0.4), (hx - 3.6, hy - 2.4), (hx - 0.6, hy - 3.6), (hx + 2.6, hy - 3.0), (hx + 4.4, hy - 0.8),
           (hx + 5.4, hy + 1.2), (hx + 3.8, hy + 3.2), (hx + 0.4, hy + 3.7), (hx - 3.2, hy + 2.8)]
    hm = mask_poly(pts)
    furry(c, hm, M["fur"], 1.3, angle=190, seed=31)
    tufts(c, hx - 1.4, hy + 1.2, 3.6, 2.6, M["light"], arc=(100, 190), n=6, ln=0.9, back=-0.3, seed=32)
    segs = [((hx - 1.0 + k * 0.9, hy - 3.3), (hx - 0.6 + k * 0.9, hy - 1.9)) for k in range(3)]
    c.paint(blur(lines_mask(segs, 0.28), S * 0.06) * hm, M["stripe"], 0.75, silhouette=False)
    mz = mask_ellipse(hx + 3.4, hy + 1.4, 2.1, 1.5) * hm
    c.paint(blur(mz, S * 0.15) * hm, M["belly"], 0.95, silhouette=False)
    c.paint(mask_poly([(hx + 4.6, hy + 0.2), (hx + 5.5, hy + 0.2), (hx + 5.1, hy + 0.9)], smooth=False), M["nose"])
    ex, ey = hx + 1.7, hy - 0.8
    if eye in ("closed", "none"):
        c.paint(mask_line([(ex - 0.8, ey), (ex, ey + 0.4), (ex + 0.8, ey)], 0.16), M["dark"], 0.95, silhouette=False)
    else:
        rr = 0.75 if eye == "open" else 0.9
        em = mask_ellipse(ex, ey, rr * 1.15, rr)
        c.glaze(blur(mask_ellipse(ex, ey, 1.6, 1.4), S * 0.35) * hm, M["eye"] * 0.35, 1.0, mode="add")
        c.paint(em, lit(em, M["eye"], 0.2 * S, amb=0.75, diff=0.5))
        c.paint(mask_ellipse(ex + 0.1, ey, 0.18 if eye == "open" else 0.45, rr * 0.85), rgb("#060507"), silhouette=False)
        c.paint(mask_ellipse(ex - 0.3, ey - 0.3, 0.17, 0.17), (1, 1, 0.95), silhouette=False)
    if mouth == "hiss":
        mm = mask_poly([(hx + 2.4, hy + 2.2), (hx + 5.0, hy + 2.0), (hx + 4.4, hy + 3.4), (hx + 2.8, hy + 3.2)], smooth=False)
        c.paint(mm, rgb("#6a2832"))
        c.paint(polys_mask([[(hx + 4.2, hy + 2.0), (hx + 4.4, hy + 2.9), (hx + 4.6, hy + 2.0)]]), rgb("#f6f2e8"))
    elif mouth == "lick":
        tm = mask_ellipse(hx + 4.6, hy + 2.4, 0.5, 0.45)
        c.paint(tm, lit(tm, rgb("#e57f8c"), 0.15 * S))
    whiskers(c, hx + 4.2, hy + 1.4, ln=2.4)
    if item == "fishbone":
        bx, by = hx + 4.6, hy + 2.6
        segs = [((bx, by), (bx + 3.2, by + 0.2))]
        for k in range(4):
            x = bx + 0.6 + k * 0.6
            segs += [((x, by), (x - 0.3, by - 0.6)), ((x, by), (x - 0.3, by + 0.6))]
        c.paint(lines_mask(segs, 0.13), rgb("#eee8d8"))
        c.paint(mask_poly([(bx + 3.1, by), (bx + 3.9, by - 0.6), (bx + 3.9, by + 0.6)], smooth=False), rgb("#eee8d8"))
    return hm


def item_paint(c, item, x, y):
    if item == "paper":
        m = mask_poly([(x, y + 0.4), (x + 1.2, y - 0.2), (x + 2.8, y + 0.3), (x + 3.1, y + 1.8), (x + 1.8, y + 2.8),
                       (x + 0.3, y + 2.2)])
        c.paint(m, lit(m, rgb("#e9e2cf"), 0.5 * S, amb=0.6, diff=0.6))
        c.paint(lines_mask([((x + 0.6, y + 0.8), (x + 2.2, y + 1.7)), ((x + 1.4, y + 0.3), (x + 1.0, y + 2.1))], 0.07) * m,
                rgb("#9a907a"), 0.7, silhouette=False)
    elif item == "apple":
        m = mask_ellipse(x + 1.2, y + 1.4, 1.3, 1.2)
        c.paint(m, lit(m, rgb("#c8443a"), 0.4 * S, amb=0.5, diff=0.75, spec=0.8, shine=12))
        c.paint(mask_line([(x + 1.2, y + 0.3), (x + 1.5, y - 0.5)], 0.18), rgb("#5a3a1a"))
        c.paint(mask_ellipse(x + 1.8, y - 0.3, 0.55, 0.3), rgb("#6aa84a"))
    elif item == "cheese":
        m = mask_poly([(x, y + 2.2), (x + 3.0, y + 2.2), (x + 3.0, y)], smooth=False)
        c.paint(m, lit(m, rgb("#f2c84a"), 0.4 * S, amb=0.6, diff=0.6, spec=0.3))
        c.paint(mask_ellipse(x + 2.2, y + 1.4, 0.3, 0.3), rgb("#c99a26"), silhouette=False)


# ---------------------------------------------------------------- whole-body poses

def side(stride=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0.0, tail_up=0.0, eye="open", mouth=None, head_up=0.0,
         item=None, arch=0.0, tail_mode=0):
    c = Canvas()
    k = M["kind"]
    by = M["by"] + bob - arch
    bx, rx, ry = M["body"]
    hips = M["hips"]
    short = k in ("possum", "rat")
    hip_y = by + (2.0 if k == "rat" else 3.0)
    lw = {"raccoon": 1.5, "possum": 1.4, "rat": 0.9, "cat": 1.35, "bear": 3.0}[k]
    for i in (0, 1):
        sx = stride[i] * (0.66 if short else 1.0)
        leg(c, (hips[i], hip_y), (hips[i] + sx, 28 - lift[i]), far=True, width=lw)
    # tail
    if M["tail"] == "stub":
        tail_stub(c, 9, by - 3, tail_up)
    elif M["tail"] == "ringed":
        tx0, ty0 = bx - rx + 2.5, by - 1
        tail_path(c, spine(tx0, ty0, tx0 - 10.0, ty0 - 3.2 - tail_up, bend=1.0), 5.0, 3.4, M["fur"], ringed=True,
                  tip=M["mask"])
    elif M["tail"] == "naked":
        ph = tail_up
        path = [(10, by), (7, by + 2), (4, by + 5), (3 + ph, by + 8), (5 + ph, by + 9)]
        from paintkit import catmull
        tail_path(c, catmull(path, n=4, closed=False), 1.5, 0.45, M["tail_col"], naked=True)
        c.paint(mask_poly(taper_poly([(10.5, by), (8.0, by + 1.6)], 1.6, 1.3), smooth=False), M["dark"] * 0.7, 0.9)
    elif M["tail"] == "naked_thin":
        ph = tail_up
        path = [(14, by + 1), (10, by + 3), (6, by + 5 + ph), (3, by + 5), (1, by + 3 + ph)]
        from paintkit import catmull
        tail_path(c, catmull(path, n=4, closed=False), 0.9, 0.3, M["tail_col"], naked=True)
    elif M["tail"] == "bear":
        tm = mask_ellipse(5.8, by - 2.6, 1.8, 1.5)
        furry(c, tm, M["fur"] * 0.9, 0.6, angle=180, seed=74)
    elif M["tail"] == "cat":
        if tail_mode == "puff":
            p = spine(10.8, by - 0.5, 9.6, by - 11.0, bend=-0.8)
            tail_path(c, p, 3.0, 2.4, M["fur"], stripes=True, seed=41)
            tufts(c, 9.8, by - 6.0, 1.5, 5.2, M["fur"], arc=(90, 270), n=10, ln=0.8, back=0.0, seed=42)
        else:
            sway = tail_up
            from paintkit import catmull
            p = catmull([(10.8, by - 0.5), (7.6, by - 3.2), (6.4 - sway, by - 7.2), (8.2 - sway, by - 10.2)], n=5,
                        closed=False)
            tail_path(c, p, 1.9, 1.5, M["fur"], stripes=True, seed=43)
    # body
    bm = mask_ellipse(bx, by, rx, ry + arch * 0.6)
    if k == "bear":                                    # the shoulder hump
        bm = np.maximum(bm, mask_ellipse(bx + 5.5, by - 3.6, 6.0, 4.2))
    furry(c, bm, M["fur"], rx * 0.32, angle=195, seed=hash(k) % 50)
    belly = blur(mask_ellipse(bx + 0.5, by + ry * 0.75, rx * 0.8, ry * 0.45), S * 0.5) * bm
    c.paint(belly, M["belly"], 0.55, silhouette=False)
    c.paint(blur(mask_ellipse(bx - 0.5, by - ry * 0.75, rx * 0.8, ry * 0.4), S * 0.5) * bm, M["dark"], 0.35,
            silhouette=False)
    if k == "cat":
        segs = []
        for j in range(6):
            x = bx - rx * 0.75 + j * rx * 0.3
            segs.append(((x + 0.5, by - ry * 0.95), (x - 0.4, by + ry * 0.15)))
        c.paint(blur(lines_mask(segs, 0.55), S * 0.12) * bm, M["stripe"], 0.7, silhouette=False)
    if k == "possum":
        fur_strokes(c, bm, 250, density=1.6, length=0.8, seed=9, light=M["light"], dark=M["dark"] * 0.8, op=0.4)
    tufts(c, bx, by, rx, ry + arch * 0.6, M["fur"], arc=(195, 330), n=int(rx * 1.8), ln=0.75, back=0.6,
          seed=int(rx * 10))
    if k == "bear":
        tufts(c, bx + 5.5, by - 3.6, 6.0, 4.2, M["fur"], arc=(200, 320), n=9, ln=0.8, back=0.6, seed=75)
    for i in (2, 3):
        sx = stride[i] * (0.66 if short else 1.0)
        leg(c, (hips[i], hip_y), (hips[i] + sx, 28 - lift[i]), width=lw)
    hx, hyo = M["head"]
    hy = by + hyo - head_up
    if k == "raccoon":
        raccoon_head(c, hx, hy, eye)
    elif k == "possum":
        possum_head(c, hx, hy, eye, mouth)
    elif k == "rat":
        rat_head(c, hx, hy, eye)
    elif k == "bear":
        bear_head(c, hx, hy, eye, mouth)
    else:
        cat_head(c, hx, hy + arch, eye, mouth)
    if item:
        ix, iy = {"possum": (35.4, hy + 1.0), "rat": (30.6, hy - 0.6)}.get(k, (hx + 6, hy))
        item_paint(c, item, ix, iy)
    c.texture(0.04, seed=5)
    return c.finish(OUTLINE)


def upright(eye="open", arm="down", item=None, hang=0, look=0.0):
    """Raccoons standing on their hind legs, or dangling by the scruff (hang = 1 / 2)."""
    c = Canvas()
    long = M["tail"] == "ringed"
    base = 0 if not hang else -2
    tall = 1 if long else 0
    if hang:
        if long:
            tail_path(c, spine(15, 20, 12, 30.2, bend=-0.6), 4.6, 3.2, M["fur"], ringed=True, tip=M["mask"])
        else:
            tail_stub(c, 13, 24 + base, 0)
        sw = 0.6 if hang == 1 else -0.6
        leg(c, (16, 22 + base), (15 + sw, 28 + base), far=True)
        leg(c, (21, 22 + base), (22 - sw, 28 + base))
    else:
        if long:
            tail_path(c, spine(14, 27, 2.0, 28.6, bend=0.6), 4.4, 3.2, M["fur"], ringed=True, tip=M["mask"])
        else:
            tail_stub(c, 11, 27.5, 0)
        leg(c, (15, 24), (14, 28), far=True)
        leg(c, (21, 24), (21, 28))
    bm = mask_ellipse(18.5, 18.5 + base - tall, 7.0 if long else 7.6, 8.2 + tall)
    furry(c, bm, M["fur"], 2.4, angle=260, seed=13)
    c.paint(blur(mask_ellipse(21.0, 20.5 + base, 4.0, 6.5), S * 0.6) * bm, M["belly"], 0.6, silhouette=False)
    tufts(c, 18.5, 18.5 + base - tall, 7.0 if long else 7.6, 8.2 + tall, M["fur"], arc=(150, 260), n=10, ln=0.8,
          back=0.2, seed=14)
    if arm == "down":
        leg(c, (22, 16.5 + base), (24.2, 21.2 + base), width=1.3)
    elif arm == "hold":
        leg(c, (21, 17), (25, 17.4), width=1.3)
    elif arm in ("type0", "type1"):              # paws on a little laptop resting on its lap
        leg(c, (21, 17), (25.2, 21.0 if arm == "type0" else 19.9), width=1.3)
    raccoon_head(c, int(20 + look), 9 + base - tall, eye)
    if item:
        item_paint(c, item, 25.2, 13.6)
        leg(c, (21.5, 17.6), (25.6, 16.6), width=1.2)
    c.texture(0.04, seed=6)
    return c.finish(OUTLINE)


def bear_upright(eye="open", arm="down", item=None, hang=0, look=0.0, mouth=None):
    """The bear sitting up (or dangling by the scruff): big round body, feet out in front."""
    c = Canvas()
    base = -1 if hang else 0
    if hang:
        sw = 0.6 if hang == 1 else -0.6
        leg(c, (15, 23 + base), (14 + sw, 28 + base), far=True, width=2.6)
        leg(c, (22, 23 + base), (23 - sw, 28 + base), width=2.6)
    else:
        fm = mask_ellipse(13, 27.6, 4.2, 1.8)
        c.paint(fm, lit(fm, M["leg"] * 0.8, 0.5 * S, amb=0.5, diff=0.7))
        leg(c, (21, 24), (22.5, 28), width=2.6)
    bm = mask_ellipse(18.5, 18 + base, 8.6, 9.6)
    furry(c, bm, M["fur"], 2.6, angle=260, seed=76)
    c.paint(blur(mask_ellipse(21.2, 20.5 + base, 4.6, 6.8), S * 0.6) * bm, M["belly"], 0.6, silhouette=False)
    tufts(c, 18.5, 18 + base, 8.6, 9.6, M["fur"], arc=(150, 260), n=12, ln=0.85, back=0.2, seed=77)
    if arm == "down":
        leg(c, (22, 15 + base), (25.4, 21.4 + base), width=2.3)
    elif arm == "hold":
        leg(c, (22, 15), (26, 17), width=2.3)
    elif arm in ("type0", "type1"):
        leg(c, (22, 16), (26.4, 21.6 if arm == "type0" else 20.6), width=2.3)
    bear_head(c, 21 + (0 if arm == "wave" else look), 7 + base, eye, mouth)
    if arm == "wave":
        w = int(look) % 2
        leg(c, (23, 15), (30.5 + w, 6.5 - w), width=2.3)
    if item == "honey":
        item_honey(c, 25.6, 13.2)
        leg(c, (22.5, 16.4), (27.4, 17.4), width=2.0)
    c.texture(0.04, seed=78)
    return c.finish(OUTLINE)


def cat_sit(eye="open", tail=0.0, groom=False, item=None):
    c = Canvas()
    tail_path(c, spine(9.8, 28.2, 24.5 + tail, 28.4, bend=0.4), 1.9, 1.6, M["fur"], stripes=True, seed=51)
    hm = mask_ellipse(15.5, 24.0, 5.6, 4.7)
    furry(c, hm, M["fur"], 1.8, angle=200, seed=52)
    tufts(c, 15.5, 24, 5.6, 4.7, M["fur"], arc=(190, 300), n=8, ln=0.7, back=0.5, seed=53)
    bm = mask_ellipse(18.5, 20.5, 5.0, 6.6)
    furry(c, bm, M["fur"], 1.8, angle=250, seed=54)
    c.paint(blur(mask_ellipse(21.6, 20.5, 2.6, 5.6), S * 0.5) * bm, M["belly"], 0.85, silhouette=False)
    segs = [((14.5 + j * 1.5, 16.5 + j * 0.2), (15.4 + j * 1.2, 21.0)) for j in range(3)]
    c.paint(blur(lines_mask(segs, 0.5), S * 0.12) * bm, M["stripe"], 0.6, silhouette=False)
    leg(c, (21.2, 22), (21.0, 28.0), width=1.3, paw_fwd=0.8)
    if groom:
        leg(c, (22.4, 21.6), (25.3, 16.4), width=1.2)
    else:
        leg(c, (23.0, 22), (23.2, 28.0), width=1.3, paw_fwd=0.8)
    cat_head(c, 22, 13 + (1 if groom else 0), "closed" if groom else eye, "lick" if groom else None, item)
    c.texture(0.04, seed=7)
    return c.finish(OUTLINE)


def cat_dangle(sway=0):
    c = Canvas()
    tail_path(c, spine(18 + sway, 24, 15 + sway, 31.0, bend=-0.4), 1.8, 1.4, M["fur"], stripes=True, seed=61)
    leg(c, (16, 20), (15 + sway % 2, 27.2), far=True, width=1.3)
    leg(c, (21, 20), (22 - sway % 2, 27.2), width=1.3)
    bm = mask_ellipse(18.5, 15.5, 5.4, 7.4)
    furry(c, bm, M["fur"], 1.8, angle=260, seed=62)
    c.paint(blur(mask_ellipse(20.6, 16.5, 2.8, 5.6), S * 0.5) * bm, M["belly"], 0.8, silhouette=False)
    leg(c, (22, 13), (24, 18.4), width=1.2)
    cat_head(c, 20, 6.2, "wide")
    c.texture(0.04, seed=8)
    return c.finish(OUTLINE)


def hang_by_tail(sway=0):
    """Possum / rat dangling upside-down by the tail."""
    c = Canvas()
    k = M["kind"]
    sm = k == "rat"
    from paintkit import catmull
    tail_path(c, catmull([(19, 0), (19.3 + sway * 0.5, 3), (19.5 + sway, 6 if not sm else 9.5)], n=4, closed=False),
              0.9 if not sm else 0.6, 1.4 if not sm else 0.8, M["tail_col"], naked=True)
    cy, ry, rx = (13, 8.4, 5.6) if not sm else (15, 5.8, 3.8)
    for (hx, hy, fx, fy) in (((15, 8, 11, 10.5), (24, 8, 28, 10.5)) if not sm else ((16, 12, 13, 14.5), (23, 12, 26, 14.5))):
        leg(c, (hx + sway, hy), (fx + sway, fy), far=True, width=1.2 if not sm else 0.8)
    bm = mask_ellipse(19.5 + sway, cy, rx, ry)
    furry(c, bm, M["fur"], 1.6 if not sm else 1.1, angle=90, seed=71)
    if k == "possum":
        fur_strokes(c, bm, 80, density=1.5, length=0.8, seed=72, light=M["light"], dark=M["dark"] * 0.8, op=0.4)
    tufts(c, 19.5 + sway, cy, rx, ry, M["fur"], arc=(-60, 60), n=8, ln=0.6, back=0.0, seed=73)
    for (hx, hy, fx, fy) in (((16, 18, 12, 22.5), (23, 18, 27, 22.5)) if not sm else ((16.5, 18, 14, 21.5), (22.5, 18, 25, 21.5))):
        leg(c, (hx + sway, hy), (fx + sway, fy), width=1.2 if not sm else 0.8)
    hx = 19.5 + sway
    hy = 23.6 if not sm else 23.0
    r = 1.0 if not sm else 0.75
    for dx in (-3.4 * r, 3.4 * r):
        em = mask_ellipse(hx + dx, hy - 2.2 * r, 1.7 * r, 1.9 * r)
        c.paint(em, lit(em, M["ear"], 0.5 * S, amb=0.5, diff=0.7, rim=0.4, rim_col=MOON))
    head = mask_ellipse(hx, hy, 3.9 * r, 3.6 * r)
    furry(c, head, M["face"] if k == "possum" else M["fur"], 1.2, angle=90, seed=74, density=0.7)
    sn = mask_ellipse(hx, hy + 3.2 * r, 2.1 * r, 2.5 * r)
    c.paint(sn, lit(sn, M["face"] if k == "possum" else M["fur"], 0.6 * S, amb=0.5, diff=0.7))
    nm = mask_ellipse(hx, hy + 5.4 * r, 0.8 * r, 0.6 * r)
    c.paint(nm, lit(nm, M["nose"], 0.2 * S, amb=0.6, diff=0.6, spec=0.8))
    for dx in (-1.6 * r, 1.6 * r):
        eye_dot(c, hx + dx, hy + 0.2, 0.45 * r + 0.05, "wide")
    c.texture(0.04, seed=9)
    return c.finish(OUTLINE)


def curled(breath=0):
    c = Canvas()
    k = M["kind"]
    sizes = {"raccoon": (18, 23.5, 9.6 if M["tail"] == "stub" else 10.6, 7.2), "possum": (19, 24, 9.6, 6.4),
             "rat": (19, 25.5, 7.0, 4.4), "cat": (19, 24.5, 9.4, 5.6), "bear": (17.5, 23.5, 11.4, 6.6)}
    cx, cy, rx, ry = sizes[k]
    cy -= breath * 0.5
    ry += breath * 0.5
    if M["tail"] == "stub":
        tail_stub(c, 8, 25, 0)
    bm = mask_ellipse(cx, cy, rx, ry)
    furry(c, bm, M["fur"], rx * 0.3, angle=200, seed=81)
    c.paint(blur(mask_ellipse(cx - 0.5, cy - ry * 0.7, rx * 0.85, ry * 0.4), S * 0.5) * bm, M["dark"], 0.3,
            silhouette=False)
    if k == "cat":
        segs = [((cx - rx * 0.7 + j * rx * 0.3 + 0.4, cy - ry * 0.95), (cx - rx * 0.7 + j * rx * 0.3 - 0.4, cy + ry * 0.1))
                for j in range(6)]
        c.paint(blur(lines_mask(segs, 0.55), S * 0.12) * bm, M["stripe"], 0.65, silhouette=False)
    if k == "possum":
        fur_strokes(c, bm, 240, density=1.5, length=0.8, seed=82, light=M["light"], dark=M["dark"] * 0.8, op=0.4)
    tufts(c, cx, cy, rx, ry, M["fur"], arc=(190, 340), n=int(rx * 1.6), ln=0.7, back=0.5, seed=83)
    hx = {"raccoon": 25, "possum": 27, "rat": 24, "cat": 25, "bear": 28}[k]
    hy = {"raccoon": 24, "possum": 25, "rat": 26, "cat": 24, "bear": 23}[k]
    if k == "bear":                                    # paws tucked under the chin
        pm = mask_ellipse(29.6, 26.2, 3.4, 2.1)
        c.paint(pm, lit(pm, M["leg"], 0.6 * S, amb=0.5, diff=0.7))
    if k == "raccoon":
        raccoon_head(c, hx, hy, "closed")
    elif k == "possum":
        possum_head(c, hx, hy, "closed")
    elif k == "rat":
        rat_head(c, hx, hy, "closed")
    elif k == "bear":
        bear_head(c, hx, hy, "closed")
    else:
        cat_head(c, hx, hy, "closed")
    # tail wrapped round the front
    if M["tail"] == "ringed":
        tail_path(c, spine(7, 28.4, 27, 28.9, bend=0.3), 3.6, 3.0, M["fur"], ringed=True, tip=M["mask"])
    elif M["tail"] in ("naked", "naked_thin"):
        w = 1.1 if M["tail"] == "naked" else 0.7
        tail_path(c, spine(6, 29.0, 27 if k == "possum" else 24, 29.2, bend=0.2), w, w * 0.4, M["tail_col"], naked=True)
    elif M["tail"] == "cat":
        tail_path(c, spine(8.5, 28.8, 26.5, 28.6, bend=0.4), 1.8, 1.5, M["fur"], stripes=True, seed=84)
    c.texture(0.04, seed=10)
    return c.finish(OUTLINE)


def possum_dead(frame=0):
    c = Canvas()
    from paintkit import catmull
    tail_path(c, catmull([(9, 26), (5, 27.2), (2, 28 + frame % 2)], n=4, closed=False), 1.1, 0.4, M["tail_col"], naked=True)
    for i, (hx, fx) in enumerate(((12, 11), (15, 15), (21, 22), (24, 25))):
        tw = 0.8 if (frame == 1 and i == 2) else 0
        leg(c, (hx, 22.5), (fx + tw, 16.6), far=i in (1, 3), width=1.3)
    bm = mask_ellipse(18, 25, 10, 4.8)
    furry(c, bm, M["fur"], 2.0, angle=180, seed=91)
    c.paint(blur(mask_ellipse(18, 23.2, 8.5, 2.2), S * 0.5) * bm, M["light"], 0.6, silhouette=False)
    fur_strokes(c, bm, 180, density=1.4, length=0.8, seed=92, light=M["light"], dark=M["dark"] * 0.8, op=0.35)
    possum_head(c, 30, 26, "x", "tongue")
    c.texture(0.04, seed=11)
    return c.finish(OUTLINE)


# ---------------------------------------------------------------- in the trash can

DEBRIS = [[("paper", 3.6, 3), ("banana", 30, 5.4)], [("apple", 31, 1.2), ("paper", 2.6, 6.4)],
          [("banana", 1.6, 2), ("apple", 32, 7.4)], [("paper", 32.6, 3), ("apple", 2.6, 4)]]


def debris(c, frame):
    for name, x, y in DEBRIS[frame]:
        if name == "banana":
            m = mask_poly(taper_poly([(x, y + 2.2), (x + 1.6, y + 3.0), (x + 3.4, y + 2.2), (x + 4.2, y)], 0.9, 0.4),
                          smooth=False)
            c.paint(m, lit(m, rgb("#f0c84a"), 0.3 * S, amb=0.55, diff=0.7, spec=0.4))
            c.paint(mask_line([(x + 4.0, y + 0.2), (x + 4.4, y - 0.4)], 0.25), rgb("#5a4020"))
        else:
            item_paint(c, "paper" if name == "paper" else "apple", x, y)


def rump(c, o, frame):
    k = M["kind"]
    kk = ((0, 0), (-1, 1), (1, -1), (0, 0))[frame]
    sm = 0.75 if k == "rat" else (1.15 if k == "bear" else 1.0)
    lw = 0.85 if k == "rat" else (2.2 if k == "bear" else 1.3)
    leg(c, (15 + o + (1 - sm) * 4, 11.2), (10 + o + kk[0] + (1 - sm) * 5, 6.6 + kk[0]), far=True, width=lw)
    leg(c, (24 + o - (1 - sm) * 4, 11.2), (28.6 + o + kk[1] - (1 - sm) * 5, 6.6 - kk[1]), width=lw)
    rx, ry = 7.2 * sm, 4.6 * sm
    bm = mask_ellipse(19.5 + o, 11.2, rx, ry)
    furry(c, bm, M["fur"], 1.4 * sm, angle=270, seed=95)
    if k == "possum":
        fur_strokes(c, bm, 270, density=1.4, length=0.7, seed=96, light=M["light"], dark=M["dark"] * 0.8, op=0.4)
    if k == "cat":
        segs = [((14 + o + j * 2.2, 7.4), (14.5 + o + j * 2.2, 10.5)) for j in range(5)]
        c.paint(blur(lines_mask(segs, 0.5), S * 0.12) * bm, M["stripe"], 0.6, silhouette=False)
    tufts(c, 19.5 + o, 11.2, rx, ry, M["fur"], arc=(190, 350), n=10, ln=0.6, back=0.0, seed=97)
    wag = (0, 1, 0, -1)[frame]
    from paintkit import catmull
    if M["tail"] == "stub":
        sm2 = mask_ellipse(19.5 + o + wag * 0.6, 5.6, 2.5, 3.4)
        furry(c, sm2, M["fur"], 0.9, angle=270, seed=98)
        for dy in (-2.0, 0.2):
            band = blur(mask_ellipse(19.5 + o + wag * 0.6, 5.6 + dy, 2.6, 0.7), S * 0.1) * sm2
            c.paint(band, M["mask"], 0.85, silhouette=False)
    elif M["tail"] == "ringed":
        tail_path(c, spine(19.5 + o, 8.4, 20.5 + o + wag * 2, -0.6, bend=wag * 0.6), 4.2, 3.0, M["fur"], ringed=True,
                  tip=M["mask"])
    elif M["tail"] in ("naked", "naked_thin"):
        w = 1.2 if M["tail"] == "naked" else 0.75
        tail_path(c, catmull([(19.5 + o, 8.4), (20.0 + o, 4.4), (22.0 + o + wag, 1.4), (24.0 + o + wag, 0.4)], n=4,
                             closed=False), w, w * 0.35, M["tail_col"], naked=True)
    elif M["tail"] == "cat":
        tail_path(c, catmull([(19.5 + o, 8.4), (20.2 + o, 4.2), (19.0 + o + wag, 0.6)], n=4, closed=False), 1.9, 1.5,
                  M["fur"], stripes=True, seed=99)
    elif M["tail"] == "bear":
        tm = mask_ellipse(19.5 + o + wag * 0.6, 5.8, 1.7, 1.5)
        furry(c, tm, M["fur"] * 0.9, 0.6, angle=270, seed=100)


def face_in_dark(c, o, gap, eyes):
    k = M["kind"]
    e = 0 if eyes is None else eyes
    # a paw holding the lid up
    pm = mask_ellipse(13.6 + o, 9.8, 1.0, 0.55)
    c.paint(pm, lit(pm, M["paw"] if k != "raccoon" else M["leg"], 0.2 * S, amb=0.5, diff=0.7))
    ex1, ex2, ey = 17.0 + o + e, 22.6 + o + e, 11.2
    if k == "raccoon":
        c.paint(blur(mask_ellipse(19.8 + o + e, 10.4, 4.6, 0.6), S * 0.2) * gap, M["face"], 0.45, silhouette=False)
        glow = rgb("#ffd36a")
    elif k == "possum":
        fm = mask_ellipse(19.8 + o + e, 11.4, 3.6, 1.9) * gap
        c.paint(fm, lit(fm, M["face"] * 0.75, 0.6 * S, amb=0.5, diff=0.6))
        c.paint(mask_ellipse(19.8 + o + e, 12.6, 0.7, 0.45) * gap, M["nose"], silhouette=False)
        glow = None
    elif k == "bear":
        c.paint(blur(mask_ellipse(19.8 + o + e, 11.0, 5.0, 1.6), S * 0.3) * gap, M["fur"] * 0.45, 0.8, silhouette=False)
        c.paint(mask_ellipse(19.8 + o + e, 12.5, 1.6, 0.8) * gap, M["muzzle"] * 0.6, 0.9, silhouette=False)
        c.paint(mask_ellipse(19.8 + o + e, 12.2, 0.55, 0.4) * gap, M["nose"], silhouette=False)
        glow = rgb("#ffb84a")
    elif k == "rat":
        c.paint(mask_ellipse(19.8 + o + e, 12.4, 0.5, 0.4) * gap, M["nose"], silhouette=False)
        ex1, ex2 = 18.4 + o + e, 21.2 + o + e
        glow = rgb("#ff7a4a")
    else:
        glow = M["eye"]
        for ex in (ex1, ex2):
            ear = mask_poly([(ex - 1.4, 11.0), (ex - 0.2, 9.2), (ex + 1.0, 11.0)], smooth=False) * gap
            c.paint(ear, M["fur"] * 0.35, 0.9, silhouette=False)
    for ex in (ex1, ex2):
        if eyes is None:
            c.paint(mask_line([(ex - 0.6, ey), (ex + 0.6, ey)], 0.14) * gap, (0.3, 0.3, 0.3), 0.8, silhouette=False)
            continue
        if glow is not None:
            c.glaze(blur(mask_ellipse(ex, ey, 1.4, 1.2), S * 0.5) * gap, glow * 0.6, 1.0, mode="add")
            c.paint(mask_ellipse(ex, ey, 0.65, 0.55) * gap, glow, silhouette=False)
            if k == "cat":
                c.paint(mask_ellipse(ex, ey, 0.14, 0.45) * gap, rgb("#060507"), silhouette=False)
        else:
            c.paint(mask_ellipse(ex, ey, 0.42, 0.42) * gap, rgb("#060507"), silhouette=False)
        c.paint(mask_ellipse(ex - 0.2, ey - 0.15, 0.13, 0.13) * gap, (1, 1, 0.95), silhouette=False)


# where each container's opening is, relative to the classic can (logical px, + = lower)
DIG_DY = {"can": 0.0, "bin": 0.0}
PEEK_DY = {"can": 0.0, "bin": -0.5}
# the big containers: scale, frame size, and where a normal-size critter goes on that frame, as (dx, dy),
# when digging and when peeking
BIG = {"dumpster": {"k": MP.DUMPSTER_SCALE, "size": (70, 56), "dig": (15.5, 11.6), "peek": (15.5, 11.2)},
       "bin": {"k": MP.BIN_SCALE, "size": (80, 64), "dig": (20.0, 12.8), "peek": (20.0, 10.4)}}


def big_layer(draw, dx, dy, size=(70, 56)):
    """Paint something at normal size on a big container's canvas, then move it by (dx, dy)."""
    with PK.grid(size[0], size[1], PK.BASE_S):
        layer = Canvas()
        draw(layer)
        return layer.shifted(dy, dx)


def can_dig(frame, kind="can"):
    o = (0.0, 0.4, 0.0, -0.4)[frame]
    tilt = (0, 1.2, 0, -1.2)[frame]

    def after(c, o2):
        layer = Canvas()
        if kind == "can":
            rump(layer, o2, frame)
        debris(layer, frame)
        c.merge(layer.shifted(DIG_DY[kind]))

    def inside(c, o2):               # dumpster / bin: the rump sits inside, behind the front wall
        layer = Canvas()
        rump(layer, o2, frame)
        c.merge(layer.shifted(DIG_DY[kind]))
    if kind in BIG:
        b = BIG[kind]
        k, size, at = b["k"], b["size"], b["dig"]
        make = MP.dumpster if kind == "dumpster" else MP.wheelie_bin
        return make(shift=o, lid="off", rattle=tilt * (0.5 if kind == "dumpster" else 0.6),
                    inside=lambda c, o2: c.merge(big_layer(lambda L: rump(L, o2 * k, frame), *at, size)),
                    after=lambda c, o2: c.merge(big_layer(lambda L: debris(L, frame), *at, size)))
    return MP.trash_can(shift=o, lid="off", after=after, rattle=tilt)


def can_peek(eyes, kind="can"):
    def in_gap(c, o, gap):
        layer = Canvas()
        face_in_dark(layer, o, np.ones((PK.H, PK.W), np.float32), eyes)
        c.merge(layer.shifted(PEEK_DY[kind]), clip=gap)

    def big_gap(c, o, gap):
        b = BIG[kind]
        layer = big_layer(lambda L: face_in_dark(L, o, np.ones((PK.H, PK.W), np.float32), eyes), *b["peek"], b["size"])
        c.merge(layer, clip=gap)
    if kind == "dumpster":
        return MP.dumpster(lid="raised", in_gap=big_gap)
    if kind == "bin":
        return MP.wheelie_bin(lid="raised", in_gap=big_gap)
    return MP.trash_can(lid="raised", in_gap=in_gap)


# ---------------------------------------------------------------- frame sets

WALK = [((3, -3, -3, 3), (0, 0, 0, 0), 0), ((0, 0, 0, 0), (0, 2, 2, 0), -1),
        ((-3, 3, 3, -3), (0, 0, 0, 0), 0), ((0, 0, 0, 0), (2, 0, 0, 2), -1)]


def frames_for(name):
    """{frame name: zero-arg renderer} for one species, matching its pixel-art frame names."""
    k = SPECIES[name]["kind"]
    item = SPECIES[name]["item"]

    def w(fn, *a, **kw):
        def make():
            use(name)
            return fn(*a, **kw)
        return make
    f = {}
    for i, (st, lf, bob) in enumerate(WALK):
        f[f"walk_{i}"] = w(side, st, lf, bob=bob, tail_up=(i % 2))
    f["idle_0"] = w(side)
    f["idle_1"] = w(side, tail_up=1)
    f["idle_blink"] = w(side, eye="closed")
    f["happy_0"] = w(side, eye="closed", tail_up=1 if k != "cat" else -1)
    f["happy_1"] = w(side, eye="closed", bob=-1, tail_up=0 if k != "cat" else -1)
    if k == "bear":
        f["happy_0"] = w(side, eye="closed", mouth="open")
        f["happy_1"] = w(side, eye="closed", bob=-1, mouth="open")
        f["alert"] = w(side, eye="wide", head_up=1)
        f["stand_0"] = w(bear_upright)
        f["stand_1"] = w(bear_upright, look=-1)
        f["stand_blink"] = w(bear_upright, eye="closed")
        f["hold_0"] = w(bear_upright, arm="hold", item="honey")
        f["hold_1"] = w(bear_upright, arm="hold", item="honey", eye="closed", mouth="open")
        f["type_0"] = w(bear_upright, arm="type0")
        f["type_1"] = w(bear_upright, arm="type1", look=-1)
        f["wave_0"] = w(bear_upright, arm="wave", look=0, mouth="open")
        f["wave_1"] = w(bear_upright, arm="wave", look=1, mouth="open")
        f["dangle_0"] = w(bear_upright, hang=1, eye="wide")
        f["dangle_1"] = w(bear_upright, hang=2, eye="wide")
    elif k == "raccoon":
        f["alert"] = w(side, eye="wide", tail_up=1)
        f["stand_0"] = w(upright)
        f["stand_1"] = w(upright, look=-1)
        f["stand_blink"] = w(upright, eye="closed")
        f["hold_0"] = w(upright, arm="hold", item=item)
        f["hold_1"] = w(upright, arm="hold", item=item, eye="closed")
        f["type_0"] = w(upright, arm="type0")
        f["type_1"] = w(upright, arm="type1", look=-1)
        f["dangle_0"] = w(upright, hang=1, eye="wide")
        f["dangle_1"] = w(upright, hang=2, eye="wide")
    elif k in ("possum", "rat"):
        f["alert"] = w(side, eye="wide", mouth="hiss" if k == "possum" else None, head_up=2 if k == "rat" else 0,
                       tail_up=1)
        f["stand_0"] = w(side, head_up=2)
        f["stand_1"] = w(side, head_up=3, tail_up=1)
        f["stand_blink"] = w(side, head_up=2, eye="closed")
        f["hold_0"] = w(side, item=item)
        f["hold_1"] = w(side, item=item, eye="closed", tail_up=1)
        f["dangle_0"] = w(hang_by_tail, 0)
        f["dangle_1"] = w(hang_by_tail, 1)
        if k == "possum":
            f["dead_0"] = w(possum_dead, 0)
            f["dead_1"] = w(possum_dead, 1)
    else:   # cat
        f["alert"] = w(side, eye="wide", mouth="hiss", arch=2, tail_mode="puff")
        f["stand_0"] = w(cat_sit)
        f["stand_1"] = w(cat_sit, tail=1)
        f["stand_blink"] = w(cat_sit, eye="closed")
        f["groom_0"] = w(cat_sit, groom=True)
        f["hold_0"] = w(cat_sit, item="fishbone")
        f["hold_1"] = w(cat_sit, item="fishbone", eye="closed")
        f["dangle_0"] = w(cat_dangle, 0)
        f["dangle_1"] = w(cat_dangle, 1)
    f["sleep_0"] = w(curled, 0)
    f["sleep_1"] = w(curled, 1)
    for kind in ("can", "dumpster", "bin"):
        for i in range(4):
            f[f"{kind}_dig_{i}"] = w(can_dig, i, kind)
        for n, e in (("0", 0), ("1", -1), ("2", 1), ("blink", None)):
            f[f"{kind}_peek_{n}"] = w(can_peek, e, kind)
    return f

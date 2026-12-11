"""Decorations for the taskbar -> pets/_decor/ (pixel frames + painted style, like the snacks).

    python tools/make_decor.py            (needs Pillow and numpy)

Trees, plants, a signpost (its words are written by the app) and the like. Frames are 36x48 logical pixels
with the decoration standing on the bottom row, exactly like the pests stand on theirs. Two frames each: the
second sways a little in the wind (the app swaps them now and then).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import render  # noqa: E402
from make_items import circle, ellipse, poly, capsule, painted_outline  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_decor")
SCALES = [2, 3, 4]
LW, LH = 36, 48
G = 47.6                                    # the ground line (feet row)

# id: (label, sign board box for the app's text, or None)
DECOR = {
    "tree": ("Leafy tree", None),
    "pine": ("Pine tree", None),
    "bush": ("Berry bush", None),
    "potted": ("Potted plant", None),
    "sunflower": ("Sunflower", None),
    "cactus": ("Cactus", None),
    "mushrooms": ("Mushrooms", None),
    "sign": ("Signpost", [5, 13, 31, 26]),
}


def rect(x, y, x0, y0, x1, y1, r=0.6):
    return poly(x, y, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]) if r <= 0 else np.clip(
        np.minimum.reduce([(x - x0) / r, (x1 - x) / r, (y - y0) / r, (y1 - y) / r]) + 0.5, 0, 1)


def compose(layers, x, y):
    """layers: [(coverage, colour, shade)] back to front. Shade lights each shape from the top-left, darker
    towards its own bottom-right, so big shapes read round."""
    rgb = np.zeros(x.shape + (3,))
    cov = np.zeros(x.shape)
    for c, col, shade in layers:
        col = np.array(col, np.float64)
        if shade:
            on = c > 0.5
            if on.any():
                ys, xs = y[on], x[on]
                v = ((y - ys.min()) / max(1e-3, ys.max() - ys.min()) * 0.7 + (x - xs.min()) / max(1e-3, xs.max() - xs.min()) * 0.3)
                k = np.clip(1.16 - 0.34 * v * shade, 0.7, 1.2)
            else:
                k = np.ones(x.shape)
            colour = col * k[..., None]
        else:
            colour = np.broadcast_to(col, x.shape + (3,))
        rgb = rgb * (1 - c[..., None]) + colour * c[..., None]
        cov = np.maximum(cov, c)
    return np.clip(rgb, 0, 255), cov


def blobs(x, y, pts):
    out = np.zeros(x.shape)
    for cx, cy, r in pts:
        out = np.maximum(out, circle(x, y, cx, cy, r))
    return out


def sway(f, amt=0.8):
    return amt if f == 1 else 0.0


def tree(x, y, f):
    s = sway(f)
    trunk = capsule(x, y, 18, G - 0.6, 18 + s * 0.3, 27, 2.1) + poly(x, y, [(15.2, G), (20.8, G), (19.2, G - 3), (16.8, G - 3)])
    trunk = np.clip(trunk, 0, 1)
    can = blobs(x, y, [(18 + s, 21, 9.5), (10.5 + s, 25, 6.8), (25.5 + s, 25, 7.2), (13 + s, 14, 7), (23 + s, 14.5, 7.4), (18 + s, 9.5, 6.6)])
    hi = blobs(x, y, [(14 + s, 12.5, 3.6), (20.5 + s, 9, 3), (9.5 + s, 22.5, 3)]) * can
    apples = blobs(x, y, [(13 + s, 22, 1.1), (23 + s, 19, 1.1), (19 + s, 27, 1.1), (26 + s, 26.5, 1.0)]) * can
    return compose([(trunk, (124, 86, 54), 1), (can, (86, 152, 70), 1), (hi, (126, 186, 92), 0), (apples, (206, 64, 52), 0)], x, y)


def pine(x, y, f):
    s = sway(f, 0.6)
    trunk = rect(x, y, 16.6, 38, 19.4, G, 0.5)
    tiers = np.zeros(x.shape)
    for top, bot, half in ((5, 18, 7.5), (11, 27, 10.5), (18, 38.5, 13.5)):
        tiers = np.maximum(tiers, poly(x, y, [(18 + s * (1 - top / 40), top), (18 + half, bot), (18 - half, bot)]))
    snow = np.zeros(x.shape)
    return compose([(trunk, (112, 78, 50), 1), (tiers, (46, 118, 78), 1), (snow, (240, 244, 250), 0)], x, y)


def bush(x, y, f):
    s = sway(f, 0.4)
    b = blobs(x, y, [(10 + s, 41, 6.5), (18 + s, 38, 8), (26 + s, 41, 6.5), (14 + s, 43.5, 5), (22 + s, 43.5, 5)]) * (y < G)
    hi = blobs(x, y, [(15 + s, 35, 2.8), (9 + s, 39, 2)]) * b
    ber = blobs(x, y, [(12 + s, 38.5, 1.0), (20 + s, 35.5, 1.0), (24 + s, 40.5, 1.0), (16 + s, 42.5, 0.95), (28 + s, 43.5, 0.9)]) * b
    return compose([(b, (70, 138, 74), 1), (hi, (110, 172, 96), 0), (ber, (196, 40, 70), 0)], x, y)


def potted(x, y, f):
    s = sway(f, 0.7)
    pot = poly(x, y, [(11, 37), (25, 37), (23.2, G), (12.8, G)])
    rim = rect(x, y, 10, 35, 26, 38.4, 0.5)
    soil = ellipse(x, y, 18, 35.6, 7, 1.1)
    leaves = np.zeros(x.shape)
    for ang, ln in ((-60, 15), (-95, 19), (-125, 15), (-35, 11), (-150, 11), (-80, 13), (-110, 13)):
        a = math.radians(ang)
        ex, ey = 18 + math.cos(a) * ln + s * ln / 15, 35 + math.sin(a) * ln
        leaves = np.maximum(leaves, capsule(x, y, 18, 35, ex, ey, 1.9 if ln > 14 else 1.6))
    vein = np.zeros(x.shape)
    return compose([(leaves, (72, 150, 84), 1), (vein, (40, 100, 60), 0), (pot, (196, 106, 70), 1), (rim, (214, 124, 84), 1),
                    (soil * (y < 36), (92, 64, 48), 0)], x, y)


def sunflower(x, y, f):
    s = sway(f, 1.0)
    cx, cy = 18 + s, 12
    stem = capsule(x, y, 18, G, cx, cy + 3, 1.1)
    leafL = ellipse(x, y, 14.2, 33, 3.6, 1.6) * (x < 18)
    leafR = ellipse(x, y, 21.8 + s * 0.4, 27, 3.6, 1.6) * (x > 18)
    ang = np.arctan2(y - cy, x - cx)
    rr = np.hypot(x - cx, y - cy)
    petal_r = 6.8 + 1.1 * np.cos(ang * 12)
    petals = np.clip((petal_r - rr) * 1.5 + 0.5, 0, 1)
    disc = circle(x, y, cx, cy, 3.4)
    seeds = disc * (0.5 + 0.5 * np.sign(np.sin(x * 3.1) * np.sin(y * 3.1)))
    return compose([(stem, (88, 150, 66), 1), (leafL, (88, 160, 72), 1), (leafR, (88, 160, 72), 1), (petals, (246, 196, 52), 1),
                    (disc, (120, 72, 36), 1), (seeds * 0.35, (80, 46, 24), 0)], x, y)


def cactus(x, y, f):
    body = capsule(x, y, 18, G - 3, 18, 14, 4.4)
    armL = capsule(x, y, 10.5, 29, 10.5, 21, 2.4) + capsule(x, y, 10.5, 29, 16, 29, 2.4)
    armR = capsule(x, y, 25.5, 24, 25.5, 17.5, 2.3) + capsule(x, y, 25.5, 24, 20, 24, 2.3)
    plant = np.clip(body + armL + armR, 0, 1)
    ribs = plant * ((np.abs(((x - 18) % 2.6) - 1.3) < 0.28) & (y > 12)).astype(float) * 0.55
    pot = poly(x, y, [(11.5, G - 5), (24.5, G - 5), (23, G), (13, G)])
    flower = blobs(x, y, [(18 + 1.6 * math.cos(a), 9.4 + 1.6 * math.sin(a), 1.4) for a in np.linspace(0, math.tau, 6, endpoint=False)])
    return compose([(plant, (92, 152, 96), 1), (ribs, (60, 112, 70), 0), (pot, (210, 168, 108), 1), (flower, (238, 110, 150), 1),
                    (circle(x, y, 18, 9.4, 0.9), (252, 214, 96), 0)], x, y)


def mushrooms(x, y, f):
    layers = []
    for cx, base, h, r, col in ((11, G, 9, 5.2, (206, 60, 52)), (23, G, 13, 6.4, (206, 60, 52)), (29.5, G, 6, 3.6, (220, 150, 72))):
        stem = capsule(x, y, cx, base - 1, cx, base - h + 1, r * 0.38)
        cap = ellipse(x, y, cx, base - h, r, r * 0.72) * (y < base - h + 1.2)
        dots = blobs(x, y, [(cx - r * 0.45, base - h - r * 0.3, r * 0.17), (cx + r * 0.35, base - h - r * 0.45, r * 0.15), (cx + r * 0.05, base - h + 0.1, r * 0.13)]) * cap
        layers += [(stem, (238, 226, 204), 1), (cap, col, 1)]
        if col[0] > 200 and col[1] < 100:
            layers += [(dots, (250, 246, 236), 0)]
    grass = np.zeros(x.shape)
    for gx in (7, 15, 18, 27, 33):
        grass = np.maximum(grass, capsule(x, y, gx, G, gx + 0.8, G - 3.2, 0.45))
    layers += [(grass, (84, 150, 70), 0)]
    return compose(layers, x, y)


def sign(x, y, f):
    post = rect(x, y, 16.6, 24, 19.4, G, 0.4)
    board = rect(x, y, 5, 13, 31, 26, 0.9)
    planks = board * (np.abs(y - 19.5) < 0.3).astype(float) * 0.6
    nails = blobs(x, y, [(7, 15, 0.45), (29, 15, 0.45), (7, 24, 0.45), (29, 24, 0.45)])
    return compose([(post, (122, 86, 54), 1), (board, (196, 148, 96), 1), (planks, (160, 112, 70), 0), (nails, (90, 80, 76), 0)], x, y)


DRAW = {"tree": tree, "pine": pine, "bush": bush, "potted": potted, "sunflower": sunflower, "cactus": cactus,
        "mushrooms": mushrooms, "sign": sign}


def frame(kind, f, style, scale):
    im = render(lambda x, y, st: DRAW[kind](x, y, f), LW, LH, style, scale)
    return painted_outline(im, 1 if style == "pixel" else scale)


def main():
    os.makedirs(os.path.join(ROOT, "frames"), exist_ok=True)
    anims, meta = {}, {}
    for kind, (label, board) in DECOR.items():
        names = []
        for f in range(2):
            name = f"{kind}_{f}"
            names.append(name)
            im = frame(kind, f, "pixel", 1)
            im.save(os.path.join(ROOT, "frames", f"{name}_r.png"))
            im.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(ROOT, "frames", f"{name}_l.png"))
            for sc in SCALES:
                d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
                os.makedirs(d, exist_ok=True)
                pim = frame(kind, f, "painted", sc)
                pim.save(os.path.join(d, f"{name}_r.png"), optimize=True)
                pim.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, f"{name}_l.png"), optimize=True)
        anims[kind] = {"fps": 1, "frames": names}
        meta[kind] = {"label": label, **({"board": board} if board else {})}
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "Decorations", "frame_size": [LW, LH], "animations": anims, "decor": meta}, fh, indent=1)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES}, fh, indent=2)
    print(f"wrote {len(DECOR)} decorations x 2 frames")


if __name__ == "__main__":
    main()

"""Weather sprites for both art styles -> pets/_weather/

    python tools/make_weather.py            (needs Pillow and numpy)

Every sprite is drawn from the same shapes twice:
  * pixel   -- at 1 px per logical pixel, a few flat tones, and chunky 4x4 Bayer dithering for anything
               see-through (the app zooms it up like the pests' pixel art)
  * painted -- at each painted scale, shaded and anti-aliased, then given hard edges; anything see-through
               (clouds, fog, sun shafts, rainbow, glows) uses a fine, irregular dither so it reads as soft
               light rather than a pattern.
The desktop window can only show pixels fully on or fully off, so every pixel ends up fully opaque or fully
transparent -- the dithering is what makes things look translucent.

Big see-through sprites (clouds, fog, shafts, rainbow) are only drawn at painted scales 2 and 3; the app
zooms those 2x for scales 4 and 6, which keeps the download small.
"""
import json
import math
import os

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "_weather")
SOLID_SCALES = [2, 3, 4, 6]
SOFT_SCALES = [2, 3]
SS = 4                          # supersampling for painted solid sprites

BAYER4 = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + 0.5) / 16


def bayer(h, w):
    return np.tile(BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w]


_BLUE = None


def blue_tile(n=128):
    """A tileable blue-noise threshold map: high-passed white noise, turned back into an even spread of values.
    Dithering with it reads as soft grain, with none of the stripes or grids of simpler patterns."""
    global _BLUE
    if _BLUE is None:
        rng = np.random.default_rng(1234)
        w = rng.random((n, n))
        fy = np.fft.fftfreq(n)[:, None]
        fx = np.fft.fftfreq(n)[None, :]
        lowpass = np.exp(-(fx * fx + fy * fy) / (2 * 0.09 ** 2))
        for _ in range(3):
            w = w - np.real(np.fft.ifft2(np.fft.fft2(w) * lowpass))
            ranks = np.argsort(np.argsort(w.ravel()))
            w = ((ranks + 0.5) / ranks.size).reshape(n, n)
        _BLUE = w
    return _BLUE


def ign(h, w, seed=0):
    """Blue-noise thresholds for an h x w sprite (offset by seed so sprites don't share a pattern)."""
    t = blue_tile()
    n = t.shape[0]
    oy, ox = (seed * 37) % n, (seed * 71) % n
    t = np.roll(np.roll(t, oy, 0), ox, 1)
    return np.tile(t, (h // n + 1, w // n + 1))[:h, :w]


def coords(lw, lh, res):
    """Pixel-centre coordinates in logical units for a lw x lh sprite at `res` pixels per logical pixel."""
    W, H = max(1, int(round(lw * res))), max(1, int(round(lh * res)))
    y, x = np.mgrid[0:H, 0:W].astype(np.float64)
    return (x + 0.5) / res, (y + 0.5) / res


def pool(a, k):
    if k == 1:
        return a
    H, W = a.shape[0] // k, a.shape[1] // k
    a = a[:H * k, :W * k]
    return a.reshape(H, k, W, k, *a.shape[2:]).mean(axis=(1, 3))


def smooth(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def finish(rgb, cov, thresh):
    """rgb (H,W,3) floats 0..255, cov 0..1 coverage, thresh: per-pixel threshold -> RGBA, alpha 0/255."""
    a = (cov > thresh).astype(np.uint8) * 255
    out = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = a
    out[..., :3][a == 0] = 0
    # never exactly magenta (that colour is see-through on the desktop)
    m = (out[..., 0] == 255) & (out[..., 1] == 0) & (out[..., 2] == 255)
    out[..., 1][m] = 1
    return Image.fromarray(out, "RGBA")


def render(fn, lw, lh, style, scale, soft=False, seed=0):
    """fn(x, y, style) -> (rgb, coverage). Solid sprites: hard edge at 50%. Soft ones: dithered alpha."""
    if style == "pixel":
        if soft:
            x, y = coords(lw, lh, 1)
            rgb, cov = fn(x, y, style)
            return finish(rgb, cov, bayer(*cov.shape))
        x, y = coords(lw, lh, SS)
        rgb, cov = fn(x, y, style)
        cov2 = pool(cov, SS)
        rgb2 = pool(rgb * cov[..., None], SS) / np.maximum(cov2[..., None], 1e-6)
        return finish(quantize(rgb2), cov2, 0.5)
    if soft:
        x, y = coords(lw, lh, scale)
        rgb, cov = fn(x, y, style)
        return finish(rgb, cov, ign(*cov.shape, seed))
    x, y = coords(lw, lh, scale * SS)
    rgb, cov = fn(x, y, style)
    cov2 = pool(cov, SS)
    rgb2 = pool(rgb * cov[..., None], SS) / np.maximum(cov2[..., None], 1e-6)
    return finish(rgb2, cov2, 0.5)


def quantize(rgb, step=24):
    """Pixel style: fewer, flatter tones."""
    return np.round(rgb / step) * step


def mix(a, b, t):
    a, b = np.array(a, np.float64), np.array(b, np.float64)
    t = np.asarray(t)[..., None] if np.ndim(t) else t
    return a + (b - a) * t


def seg_dist(x, y, ax, ay, bx, by):
    """Distance to segment AB and position along it (0 at A, 1 at B)."""
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy or 1e-9
    t = np.clip(((x - ax) * vx + (y - ay) * vy) / L2, 0, 1)
    dx, dy = x - (ax + t * vx), y - (ay + t * vy)
    return np.sqrt(dx * dx + dy * dy), t


def rot(x, y, cx, cy, a):
    c, s = math.cos(a), math.sin(a)
    dx, dy = x - cx, y - cy
    return dx * c + dy * s, -dx * s + dy * c


# ---------------------------------------------------------------- rain

# four depths, far to near: far drops are short, thin and dim; near ones long, wide and bright. Two lengths each.
RAIN_LEN = [(2.5, 3.8), (4.5, 6.5), (7.0, 10.0), (11.0, 15.0)]
RAIN_W = [0.22, 0.32, 0.46, 0.62]
RAIN_COL = [((84, 102, 134), (124, 144, 178)), ((106, 128, 164), (164, 184, 218)),
            ((136, 160, 198), (212, 226, 248)), ((164, 188, 222), (246, 250, 255))]
SLANTS = [-0.6, -0.45, -0.3, -0.15, 0.0, 0.15, 0.3, 0.45, 0.6]    # leftwards ... straight down ... rightwards


def rain_sprite(d, k, v, style, scale):
    """A falling drop's streak. Right-leaning ones have the head at the bottom-right (the app anchors "se"),
    left-leaning ones are mirrored (anchored "sw")."""
    sl = SLANTS[k]
    im = rain_streak(d, abs(sl), RAIN_LEN[d][v], style, scale, seed=d * 7 + k * 3 + v)
    return im.transpose(Image.FLIP_LEFT_RIGHT) if sl < 0 else im


def rain_streak(d, sl, L, style, scale, seed=0):
    lw, lh = math.ceil(L * sl) + 2, L + 1.5
    hx, hy = lw - 1.0, lh - 0.8
    tx, ty = hx - sl * L, hy - L
    tail, head = RAIN_COL[d]
    if style == "pixel":
        img = np.zeros((int(math.ceil(lh)), int(lw), 4), np.uint8)
        r0, r1 = int(math.floor(ty)), int(math.floor(hy))
        for row in range(r0, r1 + 1):                  # exactly one pixel per row: a clean pixel-art line
            u = min(1.0, max(0.0, (row + 0.5 - ty) / max(hy - ty, 1e-6)))
            if d == 0 and row % 2 and row < r1:
                continue                               # far drops: broken, so they read as further away
            px = min(img.shape[1] - 1, int(math.floor(tx + (hx - tx) * u)))
            if 0 <= row < img.shape[0]:
                c = np.clip(np.round(mix(tail, head, u ** 0.7) / 16) * 16, 0, 255)
                img[row, px] = (*c, 255) if (row < r1 or d < 2) else (240, 246, 255, 255)
        return Image.fromarray(img, "RGBA")

    def fn(x, y, st):
        dist, t = seg_dist(x, y, tx, ty, hx, hy)
        r = RAIN_W[d] * (0.3 + 0.7 * t)
        cov = smooth(r + 0.22, r - 0.12, dist) * (0.3 + 0.7 * t ** 0.9)
        rgb = mix(tail, head, t ** 0.7)
        if d >= 2:                                      # a bright, rounder head on near drops
            hd = np.hypot(x - hx, y - hy)
            cov = np.maximum(cov, smooth(RAIN_W[d] + 0.2, RAIN_W[d] - 0.1, hd))
            rgb = mix(rgb, (250, 252, 255), smooth(RAIN_W[d] * 1.6, 0, hd))
        return rgb, cov
    xs, ys = coords(lw, lh, scale * SS)
    rgbs, covs = fn(xs, ys, "painted")
    cov2 = pool(covs, SS)
    rgb2 = pool(rgbs * covs[..., None], SS) / np.maximum(cov2[..., None], 1e-6)
    # the faint tail breaks up into droplets instead of fading (no partial transparency)
    return finish(rgb2, cov2, np.maximum(0.35, ign(*cov2.shape, seed)))


# "soft streaks": long, hair-thin, faint rain (like a photo with a slow shutter). Far streaks are shorter and
# fainter. Faintness is faked by breaking the streak up (we only have fully opaque or fully clear pixels).
STREAK_LEN = [(8.0, 11.0), (12.0, 16.0), (17.0, 22.0), (24.0, 30.0)]
STREAK_DENSITY = [0.38, 0.5, 0.64, 0.78]
STREAK_COL = [(150, 166, 190), (172, 188, 210), (196, 210, 228), (216, 226, 240)]


def streak_sprite(d, k, v, style, scale):
    sl = SLANTS[k]
    im = soft_streak(d, abs(sl), STREAK_LEN[d][v], style, scale, seed=100 + d * 7 + k * 3 + v)
    return im.transpose(Image.FLIP_LEFT_RIGHT) if sl < 0 else im


def soft_streak(d, sl, L, style, scale, seed=0):
    lw, lh = math.ceil(L * sl) + 2, L + 1.0
    hx, hy = lw - 1.0, lh - 0.5
    tx, ty = hx - sl * L, hy - L
    col = np.array(STREAK_COL[d], float)
    rng = np.random.default_rng(seed)
    if style == "pixel":
        img = np.zeros((int(math.ceil(lh)), int(lw), 4), np.uint8)
        r0, r1 = int(math.floor(ty)), int(math.floor(hy))
        keep = 2 if d <= 1 else 1                         # far: every other pixel; near: a solid thin line
        for i, row in enumerate(range(r0, r1 + 1)):
            if i % keep and row < r1:
                continue
            u = (row + 0.5 - ty) / max(hy - ty, 1e-6)
            px = min(img.shape[1] - 1, int(math.floor(tx + (hx - tx) * min(1.0, max(0.0, u)))))
            if 0 <= row < img.shape[0]:
                c = np.clip(np.round(col * (0.8 + 0.2 * u) / 16) * 16, 0, 255)
                img[row, px] = (*c, 255)
        return Image.fromarray(img, "RGBA")
    W, H = int(math.ceil(lw * scale)), int(math.ceil(lh * scale))
    img = np.zeros((H, W, 4), np.uint8)
    steps = int(L * scale * 1.5)
    for i in range(steps):                                 # walk down the streak, one screen pixel wide
        u = i / max(1, steps - 1)
        x = (tx + (hx - tx) * u) * scale
        y = (ty + (hy - ty) * u) * scale
        fade = min(1.0, u * 3) * min(1.0, (1 - u) * 6 + 0.3)    # thinner at the tail, soft at the head
        if rng.random() < STREAK_DENSITY[d] * fade:
            xi, yi = min(W - 1, int(x)), min(H - 1, int(y))
            img[yi, xi] = (*np.clip(col * (0.85 + 0.15 * u), 0, 255).astype(int), 255)
    return Image.fromarray(img, "RGBA")


# ---------------------------------------------------------------- small solid things

def disc_shade(x, y, cx, cy, r, base, light=(-0.5, -0.7), amb=0.55, spec=0.5, edge=0.0):
    dx, dy = (x - cx) / r, (y - cy) / r
    rr = dx * dx + dy * dy
    nz = np.sqrt(np.clip(1 - rr, 0, 1))
    lx, ly = light
    lz = math.sqrt(max(0.0, 1 - lx * lx - ly * ly))
    lam = np.clip(dx * lx + dy * ly + nz * lz, 0, 1)
    rgb = np.array(base, np.float64) * (amb + (1 - amb) * lam)[..., None]
    hl = np.clip(lam, 0, 1) ** 18 * spec * 255
    rgb = rgb + hl[..., None]
    if edge:
        rgb = rgb * (1 - edge * smooth(0.6, 1.0, np.sqrt(rr)))[..., None]
    return rgb, rr


def drop_fn(cx, cy, r, base, tear=0.0, spec=0.7):
    def fn(x, y, st):
        yy = y.copy()
        if tear:                                   # a teardrop: stretched and pointed at the top
            k = np.clip((cy - y) / (r * (1 + tear)), 0, 1)
            yy = cy - (cy - y) / (1 + tear)
            rx = r * (1 - 0.75 * k ** 1.5)
            xx = cx + (x - cx) * r / np.maximum(rx, 1e-3)
        else:
            xx = x
        rgb, rr = disc_shade(xx, yy, cx, cy, r, base, spec=spec, edge=0.35)
        cov = smooth(1.0 + 0.08, 1.0 - 0.08, np.sqrt(rr))
        return rgb, cov
    return fn


def snow_blob(cx, cy, r, lumps=0.0, seed=0):
    """A soft, matte snowflake clump: flat white with a faint cool shade underneath, slightly lumpy edge."""
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 6.3, 3)

    def fn(x, y, st):
        a = np.arctan2(y - cy, x - cx)
        rr = r * (1 + lumps * (0.5 * np.sin(3 * a + ph[0]) + 0.3 * np.sin(5 * a + ph[1]) + 0.2 * np.sin(7 * a + ph[2])))
        d = np.hypot(x - cx, y - cy)
        cov = smooth(rr + 0.18, rr - 0.18, d)
        rgb = mix((250, 252, 255), (206, 218, 238), smooth(cy - r * 0.2, cy + r, y) * 0.8)
        return rgb, cov
    return fn


SMALL = {
    # name: (lw, lh, fn)
    "bead": (3, 3, drop_fn(1.5, 1.6, 1.15, (176, 204, 238))),
    "drip": (3, 5, drop_fn(1.5, 3.4, 1.1, (176, 204, 238), tear=1.2)),
    "glass_s": (4, 5, drop_fn(2.0, 2.8, 1.6, (190, 214, 242), tear=0.25, spec=0.9)),
    "glass_m": (5, 6, drop_fn(2.5, 3.3, 2.1, (190, 214, 242), tear=0.3, spec=0.9)),
    "hail_s": (3, 3, drop_fn(1.5, 1.5, 1.15, (226, 236, 248), spec=0.9)),
    "hail_m": (4, 4, drop_fn(2.0, 2.0, 1.6, (226, 236, 248), spec=0.9)),
    "snow_0": (2, 2, drop_fn(1.0, 1.0, 0.42, (176, 190, 216), spec=0.1)),
    "snow_4": (5, 5, snow_blob(2.5, 2.5, 1.95, 0.16, 3)),
    "spray": (2, 2, drop_fn(1.0, 1.0, 0.6, (190, 212, 240), spec=0.8)),
    "ice": (2, 2, drop_fn(1.0, 1.0, 0.62, (228, 238, 250), spec=0.9)),
    "snow_1": (3, 3, snow_blob(1.5, 1.5, 0.95, 0.06, 1)),
    "snow_2": (4, 4, snow_blob(2.0, 2.0, 1.4, 0.10, 2)),
}

PIXEL_MAPS = {
    # a few sprites are simply drawn by hand in the pixel style
    "snow_0": ["v"], "snow_1": [".w", "wW"], "snow_2": [".w.", "wWw", ".w."],
    "snow_3": ["..w..", "w.w.w", ".wWw.", "w.w.w", "..w.."],
    "snow_4": [".ww.", "wWWw", "wWWw", ".ww."],
    "flake_0": ["..w..", "..w..", "wwWww", "..w..", "..w.."],
    "flake_1": ["w...w", ".w.w.", "..W..", ".w.w.", "w...w"],
    "flake_2": ["..w..", "w.w.w", ".wWw.", "w.w.w", "..w.."],
    "spray": ["b"], "ice": ["i"],
    "bead": [".b.", "bWb", ".d."], "drip": [".b.", ".b.", "bWb", "bbb", ".d."],
    "glass_s": [".bb.", "bWbb", "bbbb", "bbbd", ".dd."], "glass_m": [".bbb.", "bWWbb", "bWbbb", "bbbbd", "bbbdd", ".ddd."],
    "hail_s": [".i.", "iWi", ".j."], "hail_m": [".ii.", "iWii", "iiij", ".jj."],
    "splash_0": [".........", ".........", ".........", "...b.b...", "..bWWWb.."],
    "splash_1": [".........", "..b...b..", ".b.b.b.b.", ".b.....b.", "........."],
    "splash_2": [".b.....b.", "...b.b...", "b.......b", ".........", "........."],
    "splash_3": [".........", "b.......b", ".........", "b.......b", "........."],
    "glint_0": [".........", ".........", ".........", "....y....", "...yWy...", "....y....", ".........", ".........", "........."],
    "glint_1": [".........", ".........", "....y....", "....y....", "..yyWyy..", "....y....", "....y....", ".........", "........."],
    "glint_2": [".........", "....y....", "....y....", "..y.y.y..", ".yyyWyyy.", "..y.y.y..", "....y....", "....y....", "........."],
    "glint_3": ["....y....", "....y....", ".y..y..y.", "...yyy...", "yyyyWyyyy", "...yyy...", ".y..y..y.", "....y....", "....y...."],
    "firefly_off": [".........", ".........", ".........", ".........", "....f....", ".........", ".........", ".........", "........."],
}
PIXEL_PAL = {"v": (170, 184, 212), "w": (214, 224, 242), "W": (255, 255, 255), "b": (164, 192, 232), "d": (104, 132, 180),
             "i": (214, 228, 246), "j": (150, 170, 204), "y": (255, 240, 170), "f": (150, 150, 86)}


def from_map(rows):
    h, w = len(rows), len(rows[0])
    img = np.zeros((h, w, 4), np.uint8)
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                img[j, i] = (*PIXEL_PAL[ch], 255)
    return Image.fromarray(img, "RGBA")


def snow_crystal(style, scale, turn=0.0):
    """A six-armed crystal; turn (radians) rotates it, so a few frames make it tumble."""
    def fn(x, y, st):
        cx = cy = 3.0
        cov = np.zeros_like(x)
        for i in range(6):
            a = i * math.pi / 3 + turn
            ex, ey = cx + math.cos(a) * 2.6, cy + math.sin(a) * 2.6
            dist, t = seg_dist(x, y, cx, cy, ex, ey)
            cov = np.maximum(cov, smooth(0.36, 0.16, dist))
            for s in (-1, 1):                                  # little side branches
                bx, by = cx + math.cos(a) * 1.5, cy + math.sin(a) * 1.5
                b2x, b2y = bx + math.cos(a + s * 0.9) * 0.8, by + math.sin(a + s * 0.9) * 0.8
                d2, _ = seg_dist(x, y, bx, by, b2x, b2y)
                cov = np.maximum(cov, smooth(0.3, 0.12, d2))
        r = np.hypot(x - cx, y - cy)
        cov = np.maximum(cov, smooth(0.9, 0.5, r))
        rgb = mix((210, 224, 248), (255, 255, 255), smooth(2.8, 0.0, r))
        return rgb, cov
    return render(fn, 6, 6, style, scale)


# a crown splash in four frames: the sheet, the crown rising, droplets flying out, droplets falling
SPLASH_DROPS = [
    [(-1.2, 0.2, 0.40), (1.2, 0.2, 0.40), (-0.5, 0.7, 0.34), (0.5, 0.7, 0.34)],
    [(-2.0, 1.4, 0.40), (2.0, 1.4, 0.40), (-1.1, 2.4, 0.34), (1.1, 2.4, 0.34), (0.0, 2.9, 0.30)],
    [(-3.0, 2.2, 0.36), (3.0, 2.2, 0.36), (-1.7, 3.4, 0.30), (1.7, 3.4, 0.30)],
    [(-3.7, 1.2, 0.32), (3.7, 1.2, 0.32), (-2.2, 2.0, 0.26), (2.2, 2.0, 0.26)],
]


def splash_sprite(f, style, scale):
    if style == "pixel":
        return from_map(PIXEL_MAPS[f"splash_{f}"])

    def fn(x, y, st):
        cov = np.zeros_like(x)
        base = 4.5
        for dx, h, r in SPLASH_DROPS[f]:
            cov = np.maximum(cov, smooth(r + 0.1, r - 0.1, np.hypot(x - (4.5 + dx), y - (base - h))))
        if f <= 1:                                         # the sheet of water where the drop landed
            w = [1.6, 2.4][f]
            d, _ = seg_dist(x, y, 4.5 - w, 4.55, 4.5 + w, 4.55)
            cov = np.maximum(cov, smooth(0.34, 0.12, d))
        rgb = mix((140, 168, 212), (238, 246, 255), smooth(4.8, 0.5, y))
        return rgb, cov
    return render(fn, 9, 5, style, scale)


def leaf_fn(color, angle, kind="leaf"):
    base = np.array(color, np.float64)

    def fn(x, y, st):
        u, v = rot(x, y, 3.5, 3.5, angle)
        if kind == "leaf":
            # a lens-shaped leaf with a midrib and a little stem
            L, W = 3.0, 1.35
            w = W * np.sqrt(np.clip(1 - (u / L) ** 2, 0, 1)) * (1 - 0.25 * (u / L))
            inside = np.abs(v) - w
            cov = smooth(0.18, -0.18, inside) * (np.abs(u) < L)
            stem, _ = seg_dist(u, v, -L - 0.7, 0.2, -L + 0.2, 0)
            cov = np.maximum(cov, smooth(0.25, 0.08, stem))
            shade = 0.72 + 0.28 * np.clip(-v / np.maximum(w, 1e-3), -1, 1) * 0.5 + 0.14
            rib = smooth(0.2, 0.05, np.abs(v)) * (np.abs(u) < L * 0.85)
            rgb = base * shade[..., None] * (1 - 0.28 * rib)[..., None]
        elif kind == "petal":
            L, W = 2.1, 1.25
            uu = u + 0.2
            w = W * np.sqrt(np.clip(1 - (uu / L) ** 2, 0, 1)) * (0.55 + 0.45 * (uu + L) / (2 * L))
            notch = smooth(0.35, 0.0, np.hypot(uu - L * 0.95, v)) * 0.9
            cov = smooth(0.15, -0.15, np.abs(v) - w) * (np.abs(uu) < L) * (1 - notch)
            shade = 0.85 + 0.15 * (uu / L)
            rgb = base * shade[..., None] + 22 * smooth(1.2, 0, np.hypot(uu + 0.6, v + 0.3))[..., None]
        else:                                      # paper scrap: a slightly bent rectangle with a printed line
            cov = smooth(0.15, -0.15, np.maximum(np.abs(u) - 2.4, np.abs(v + 0.15 * u * u / 2.4) - 1.6))
            line = smooth(0.18, 0.06, np.abs(v + 0.15 * u * u / 2.4 - 0.2)) * (np.abs(u) < 1.8)
            rgb = base * (0.9 + 0.1 * (v / 1.6))[..., None] * (1 - 0.35 * line)[..., None]
        return rgb, cov
    return fn


def outlined(im):
    """Pixel style: a 1-px outline in a darker shade of the neighbouring colour, like the pests have."""
    a = np.array(im)
    on = a[..., 3] > 0
    pad = np.pad(a, ((1, 1), (1, 1), (0, 0)))
    pon = pad[..., 3] > 0
    out = a.copy()
    h, w = on.shape
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nb = pon[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        col = pad[1 + dy:1 + dy + h, 1 + dx:1 + dx + w, :3]
        m = ~on & nb & (out[..., 3] == 0)
        out[..., :3][m] = (col[m] * 0.5).astype(np.uint8)
        out[..., 3][m] = 255
    return Image.fromarray(out, "RGBA")


def leafy(fn, lw, lh, st, sc):
    im = render(fn, lw, lh, st, sc)
    return outlined(im) if st == "pixel" else im


LEAF_COLS = [(200, 100, 30), (184, 54, 31), (224, 169, 42), (138, 90, 43)]
PETAL_COLS = [(246, 180, 202), (250, 214, 226)]
PAPER_COLS = [(240, 236, 224), (222, 232, 240)]


# ---------------------------------------------------------------- glows and streaks (soft)

def firefly_on(style, scale):
    def fn(x, y, st):
        r = np.hypot(x - 4.5, y - 4.5)
        halo = 0.55 * np.exp(-(r / 1.9) ** 2)
        core = smooth(1.1, 0.6, r)
        cov = np.maximum(halo, core)
        rgb = mix((214, 232, 96), (255, 252, 196), core)
        return rgb, cov
    return render(fn, 9, 9, style, scale, soft=True, seed=3)


def glint(f, style, scale):
    if style == "pixel":
        return from_map(PIXEL_MAPS[f"glint_{f}"])
    arm = [1.2, 2.2, 3.2, 4.2][f]

    def fn(x, y, st):
        dx, dy = np.abs(x - 4.5), np.abs(y - 4.5)
        cross = np.exp(-(dy / 0.22) ** 2) * smooth(arm, 0, dx) + np.exp(-(dx / 0.22) ** 2) * smooth(arm, 0, dy)
        diag = np.exp(-(np.abs(dx - dy) / 0.25) ** 2) * smooth(arm * 0.55, 0, np.hypot(dx, dy))
        glow = np.exp(-(np.hypot(dx, dy) / 0.9) ** 2)
        cov = np.clip(cross + 0.6 * diag + glow, 0, 1)
        rgb = mix((255, 236, 170), (255, 255, 240), np.clip(glow + cross * 0.5, 0, 1))
        return rgb, cov
    return render(fn, 9, 9, style, scale, soft=True, seed=11 + f)


def shooting_star(direction, style, scale):
    lw, lh = 26, 10
    hx, hy = (lw - 2.5, lh - 2.5) if direction == "r" else (2.5, lh - 2.5)
    tx, ty = (1.0, 1.0) if direction == "r" else (lw - 1.0, 1.0)

    def fn(x, y, st):
        d, t = seg_dist(x, y, tx, ty, hx, hy)
        cov = smooth(0.25 + 0.5 * t, 0.0, d) * t ** 1.3
        head = np.exp(-(np.hypot(x - hx, y - hy) / 1.0) ** 2)
        cov = np.clip(cov + head, 0, 1)
        rgb = mix((190, 210, 255), (255, 255, 255), np.clip(t * 1.2, 0, 1))
        return rgb, cov
    return render(fn, lw, lh, style, scale, soft=True, seed=17)


# ---------------------------------------------------------------- big soft things

def cloud(seed, dark, style, scale):
    rng = np.random.default_rng(seed)
    lw, lh = 160, 56
    puffs = [(80, 40, 62, 14)]                     # a long base
    for _ in range(9):
        cx = rng.uniform(22, 138)
        r = rng.uniform(11, 22) * (1.15 - abs(cx - 80) / 140)
        puffs.append((cx, 40 - r * rng.uniform(0.6, 0.95), r * 1.15, r))
    hi = (230, 234, 242) if not dark else (150, 158, 172)
    lo = (176, 186, 204) if not dark else (88, 96, 112)
    peak = 0.62 if not dark else 0.78

    def fn(x, y, st):
        f = np.zeros_like(x)
        top = np.zeros_like(x)
        for cx, cy, rx, ry in puffs:
            g = np.exp(-(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) * 1.6)
            f = np.maximum(f, g)
            top = np.maximum(top, g * smooth(cy + ry * 0.2, cy - ry, y))
        cov = smooth(0.18, 0.75, f) * peak
        shade = np.clip(0.35 + 0.65 * top + 0.25 * smooth(52, 20, y), 0, 1)
        rgb = mix(lo, hi, shade)
        return rgb, cov
    return render(fn, lw, lh, style, scale, soft=True, seed=seed)


def fog(seed, style, scale):
    rng = np.random.default_rng(seed + 100)
    lw, lh = 220, 48
    blobs = [(rng.uniform(55, 165), rng.uniform(20, 30), rng.uniform(24, 48), rng.uniform(7, 12)) for _ in range(7)]

    def fn(x, y, st):
        f = np.zeros_like(x)
        for cx, cy, rx, ry in blobs:
            f += np.exp(-(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))
        edges = smooth(0, 40, x) * smooth(lw, lw - 40, x) * smooth(0, 10, y) * smooth(lh, lh - 10, y)
        cov = np.clip(f, 0, 1) ** 1.2 * 0.42 * edges
        rgb = mix((200, 208, 222), (232, 236, 244), smooth(40, 10, y))
        return rgb, cov
    return render(fn, lw, lh, style, scale, soft=True, seed=seed + 40)


def sun_shafts(hot, style, scale):
    lw, lh = 300, 240
    ox, oy = -10.0, -14.0
    rays = [(math.radians(a), w) for a, w in ((26, 0.05), (38, 0.035), (49, 0.06), (61, 0.03), (72, 0.045))]
    col_core = (255, 246, 214) if not hot else (255, 232, 170)
    col_far = (255, 228, 170) if not hot else (255, 206, 120)
    peak = 0.34 if not hot else 0.44

    def fn(x, y, st):
        dx, dy = x - ox, y - oy
        dist = np.hypot(dx, dy)
        ang = np.arctan2(dy, dx)
        f = np.zeros_like(x)
        for a, wdt in rays:
            da = np.abs(ang - a)
            f = np.maximum(f, np.exp(-(da / wdt) ** 2))
        fall = smooth(lw * 1.05, 20, dist) * smooth(0, 30, dist)
        glow = np.exp(-(dist / 60) ** 2) * 0.6
        cov = np.clip(f * fall * peak + glow * peak, 0, 1)
        rgb = mix(col_far, col_core, smooth(220, 0, dist))
        return rgb, cov
    return render(fn, lw, lh, style, scale, soft=True, seed=23 + hot)


def rainbow(style, scale):
    lw, lh = 440, 222
    cx, cy, r0, band = 220.0, 222.0, 212.0, 3.6
    cols = [(232, 80, 91), (243, 154, 61), (245, 213, 71), (105, 194, 107), (79, 155, 224), (91, 98, 201),
            (154, 91, 199)]

    def fn(x, y, st):
        r = np.hypot(x - cx, y - cy)
        k = (r0 - r) / band
        idx = np.clip(np.floor(k), 0, 6).astype(int)
        inside = (k >= 0) & (k < 7)
        rgb = np.array(cols, np.float64)[idx]
        frac = k - np.floor(k)
        soft_edges = smooth(0, 1.0, k) * smooth(7, 6.0, k)
        ends = smooth(cy, cy - 70, y)                  # fades out towards the horizon
        cov = np.where(inside, 0.5 * soft_edges * ends, 0.0)
        if st == "painted":                            # neighbouring colours blend a little
            nxt = np.array(cols, np.float64)[np.clip(idx + 1, 0, 6)]
            rgb = rgb + (nxt - rgb) * smooth(0.6, 1.0, frac)[..., None]
        return rgb, cov
    return render(fn, lw, lh, style, scale, soft=True, seed=29)


def moon(phase, style, scale):
    """The moon in one of eight phases (0 new, 2 first quarter, 4 full, 6 last quarter): only the lit part is
    drawn (pale gold, with a couple of soft maria), so it reads cleanly on any wallpaper."""
    phi = phase / 8 * 2 * math.pi
    k = math.cos(phi)

    def fn(x, y, st):
        cx = cy = 7.0
        r = 5.6
        dx, dy = x - cx, y - cy
        d = np.hypot(dx, dy)
        disc = smooth(r + 0.25, r - 0.25, d)
        half = np.sqrt(np.clip(r * r - dy * dy, 0, None))
        if phase == 4:
            lit = np.ones_like(dx)
        elif phase < 4:
            lit = smooth(k * half - 0.2, k * half + 0.2, dx)
        else:
            lit = smooth(-k * half + 0.2, -k * half - 0.2, dx)
        maria = (smooth(1.6, 0.6, np.hypot(dx + 1.6, dy + 1.2)) * 0.5 +
                 smooth(1.3, 0.4, np.hypot(dx - 1.4, dy - 1.8)) * 0.4)
        rgb = mix((252, 244, 210), (206, 200, 176), maria)
        return rgb, disc * lit
    return render(fn, 14, 14, style, scale, seed=41 + phase)


def frost(corner, stage, style, scale):
    """Feathery ice ferns growing in from a corner of the screen: stage 0 (a touch) to 3 (well in)."""
    lw, lh = 96, 72
    rng = np.random.default_rng(7)
    segs = []                       # (x0, y0, x1, y1, dist-from-corner, width)

    def fern(x, y, ang, length, width, depth, dist):
        side = 1
        while length > 0.8:
            step = rng.uniform(1.2, 2.0)
            nx, ny = x + math.cos(ang) * step, y + math.sin(ang) * step
            segs.append((x, y, nx, ny, dist, width))
            # feather needles off both sides, shorter towards the tip
            for sgn in (side, -side):
                if rng.random() < 0.85:
                    nl = min(3.2, length * 0.35) * rng.uniform(0.6, 1.0)
                    na = ang + sgn * rng.uniform(0.9, 1.15)
                    segs.append((nx, ny, nx + math.cos(na) * nl, ny + math.sin(na) * nl, dist, width * 0.55))
            side = -side
            if depth < 2 and rng.random() < 0.12:
                fern(nx, ny, ang + rng.choice((-1, 1)) * rng.uniform(0.8, 1.1), length * 0.45, width * 0.8,
                     depth + 1, dist)
            dist += step
            x, y = nx, ny
            length -= step
            ang += rng.normal(0, 0.12)
    for _ in range(22):                          # stems start along the two edges of the corner
        if rng.random() < 0.5:
            x0, y0, ang = rng.uniform(0, lw * 0.7), 0.0, rng.uniform(0.5, 1.3)
        else:
            x0, y0, ang = 0.0, rng.uniform(0, lh * 0.7), rng.uniform(0.3, 1.1)
        fern(x0, y0, ang, rng.uniform(12, 34) * (1.0 - 0.5 * max(x0 / lw, y0 / lh)), 0.38, 0,
             math.hypot(x0, y0))
    reach = [0.28, 0.48, 0.7, 1.0][stage] * math.hypot(lw, lh) * 0.62

    def fn(x, y, st):
        cov = np.zeros_like(x)
        for x0, y0, x1, y1, dist, wdt in segs:
            if dist > reach:
                continue
            if max(x0, x1) + 2 < x.min() or min(x0, x1) - 2 > x.max():
                continue
            d, _ = seg_dist(x, y, x0, y0, x1, y1)
            cov = np.maximum(cov, smooth(wdt + 0.2, wdt - 0.1, d))
        r = np.hypot(x, y)
        film = smooth(reach * 0.45, reach * 0.1, r) * 0.45          # a frosted film right in the corner
        rgb = mix((208, 226, 246), (250, 252, 255), smooth(0.3, 1.0, cov))
        return rgb, np.clip(np.maximum(cov, film), 0, 1)
    im = render(fn, lw, lh, style, scale, soft=True, seed=50 + stage)
    if "r" in corner:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if "b" in corner:
        im = im.transpose(Image.FLIP_TOP_BOTTOM)
    return im


# ---------------------------------------------------------------- catalogue

def catalogue():
    """name -> (soft?, maker(style, scale) -> PIL image)"""
    cat = {}
    for d in range(len(RAIN_LEN)):
        for k in range(len(SLANTS)):
            for v in range(2):
                cat[f"rain_{d}_{k}_{v}"] = (False, lambda st, sc, d=d, k=k, v=v: rain_sprite(d, k, v, st, sc))
                cat[f"streak_{d}_{k}_{v}"] = (False, lambda st, sc, d=d, k=k, v=v: streak_sprite(d, k, v, st, sc))
    for f in range(4):
        cat[f"splash_{f}"] = (False, lambda st, sc, f=f: splash_sprite(f, st, sc))
    for name, (lw, lh, fn) in SMALL.items():
        cat[name] = (False, lambda st, sc, lw=lw, lh=lh, fn=fn, name=name:
                     from_map(PIXEL_MAPS[name]) if st == "pixel" and name in PIXEL_MAPS else render(fn, lw, lh, st, sc))
    cat["snow_3"] = (False, lambda st, sc: from_map(PIXEL_MAPS["snow_3"]) if st == "pixel" else snow_crystal(st, sc))
    for f in range(3):
        cat[f"flake_{f}"] = (False, lambda st, sc, f=f: from_map(PIXEL_MAPS[f"flake_{f}"]) if st == "pixel" else
                             snow_crystal(st, sc, turn=f * math.pi / 9))
    for c, col in enumerate(LEAF_COLS):
        for r in range(4):
            cat[f"leaf_{c}_{r}"] = (False, lambda st, sc, col=col, r=r:
                                    leafy(leaf_fn(col, r * math.pi / 4), 7, 7, st, sc))
    for c, col in enumerate(PETAL_COLS):
        for r in range(4):
            cat[f"petal_{c}_{r}"] = (False, lambda st, sc, col=col, r=r:
                                     leafy(leaf_fn(col, r * math.pi / 4, "petal"), 7, 7, st, sc))
    for c, col in enumerate(PAPER_COLS):
        for r in range(4):
            cat[f"paper_{c}_{r}"] = (False, lambda st, sc, col=col, r=r:
                                     leafy(leaf_fn(col, r * math.pi / 4 + 0.2, "paper"), 7, 7, st, sc))
    cat["firefly_on"] = (True, firefly_on)
    cat["firefly_off"] = (False, lambda st, sc: from_map(PIXEL_MAPS["firefly_off"]) if st == "pixel" else
                          render(lambda x, y, s: (np.full(x.shape + (3,), 150.0) * [1, 1, 0.6],
                                                  smooth(0.7, 0.4, np.hypot(x - 4.5, y - 4.5))), 9, 9, st, sc))
    for f in range(4):
        cat[f"glint_{f}"] = (True, lambda st, sc, f=f: glint(f, st, sc))
    cat["star_r"] = (True, lambda st, sc: shooting_star("r", st, sc))
    for ph in range(8):
        cat[f"moon_{ph}"] = (False, lambda st, sc, ph=ph: moon(ph, st, sc))
    cat["star_l"] = (True, lambda st, sc: shooting_star("l", st, sc))
    return cat


def big_catalogue():
    cat = {}
    for i in range(3):
        cat[f"cloud_light_{i}"] = lambda st, sc, i=i: cloud(i, False, st, sc)
        cat[f"cloud_dark_{i}"] = lambda st, sc, i=i: cloud(i + 10, True, st, sc)
        cat[f"fog_{i}"] = lambda st, sc, i=i: fog(i, st, sc)
    for corner in ("tl", "tr", "bl", "br"):
        for stage in range(4):
            cat[f"frost_{corner}_{stage}"] = lambda st, sc, c=corner, g=stage: frost(c, g, st, sc)
    cat["rays_l"] = lambda st, sc: sun_shafts(False, st, sc)
    cat["rays_r"] = lambda st, sc: sun_shafts(False, st, sc).transpose(Image.FLIP_LEFT_RIGHT)
    cat["rays_hot_l"] = lambda st, sc: sun_shafts(True, st, sc)
    cat["rays_hot_r"] = lambda st, sc: sun_shafts(True, st, sc).transpose(Image.FLIP_LEFT_RIGHT)
    cat["rainbow"] = rainbow
    return cat


def main():
    os.makedirs(os.path.join(ROOT, "frames"), exist_ok=True)
    small, big = catalogue(), big_catalogue()
    sizes = {}
    for name, (soft, make) in small.items():
        im = make("pixel", 1)
        im.save(os.path.join(ROOT, "frames", f"{name}.png"))
        sizes[name] = list(im.size)
        for sc in SOLID_SCALES:
            d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
            os.makedirs(d, exist_ok=True)
            make("painted", sc).save(os.path.join(d, f"{name}.png"), optimize=True)
    for name, make in big.items():
        im = make("pixel", 1)
        im.save(os.path.join(ROOT, "frames", f"{name}.png"), optimize=True)
        sizes[name] = list(im.size)
        for sc in SOFT_SCALES:
            d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
            os.makedirs(d, exist_ok=True)
            make("painted", sc).save(os.path.join(d, f"{name}.png"), optimize=True)
        print("  ", name)
    meta = {"name": "Weather", "sprites": sizes, "big": sorted(big), "slants": SLANTS}
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Painted", "smooth": True, "scales": SOLID_SCALES, "big_scales": SOFT_SCALES}, f,
                  indent=2)
    print(f"wrote {len(sizes)} weather sprites")


if __name__ == "__main__":
    main()

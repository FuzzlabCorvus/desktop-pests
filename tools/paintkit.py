"""
Tiny painterly renderer used by make_painted.py (needs numpy + Pillow).

Everything is drawn on a high-resolution "master" canvas (S pixels per logical sprite pixel), with
lit volumes (a soft height map from each shape gives it a rounded, painted feel), layered strokes,
texture noise and glows. The master is then downsampled to each size the app uses, with a
clean dark outline and hard alpha edges -- the desktop window can only do fully-opaque /
fully-transparent pixels, so the outline keeps edges smooth without a coloured fringe.
"""
import math
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 16                      # master pixels per logical pixel
LW, LH = 40, 32             # logical frame size (same as the pixel-art frames)
W, H = LW * S, LH * S
BASE_S = S                  # output sizes are always worked out at 16 master px per logical px


@contextmanager
def grid(lw, lh, s):
    """Temporarily draw on a different grid: lw x lh logical px at s master px each.
    e.g. grid(40, 32, 28) draws a 40x32 design 1.75x bigger on a 1120x896 canvas,
    and grid(70, 56, 16) draws normal-size things on that same canvas."""
    global S, W, H, LW, LH
    old = (S, W, H, LW, LH)
    S, LW, LH = s, lw, lh
    W, H = int(round(lw * s)), int(round(lh * s))
    try:
        yield
    finally:
        S, W, H, LW, LH = old

LIGHT = np.array([-0.55, -0.72, 0.42])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
RIM_DIR = np.array([0.75, -0.66])
RIM_DIR = RIM_DIR / np.linalg.norm(RIM_DIR)


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


# ---------------------------------------------------------------- geometry helpers

def P(x, y):
    return (x * S, y * S)


def catmull(points, n=10, closed=True):
    pts = list(points)
    if len(pts) < 3:
        return pts
    out = []
    count = len(pts) if closed else len(pts) - 1
    for i in range(count):
        p0 = pts[(i - 1) % len(pts)] if closed or i > 0 else pts[0]
        p1 = pts[i]
        p2 = pts[(i + 1) % len(pts)]
        p3 = pts[(i + 2) % len(pts)] if closed or i + 2 < len(pts) else pts[-1]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed:
        out.append(pts[-1])
    return out


def rotate(points, cx, cy, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in points]


def mirror_x(points, cx):
    return [(2 * cx - x, y) for x, y in points]


def mask_poly(points, smooth=True):
    """Logical-coordinate polygon -> float mask (H, W)."""
    pts = catmull(points) if smooth else points
    img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(img).polygon([P(x, y) for x, y in pts], fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def mask_ellipse(cx, cy, rx, ry):
    img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(img).ellipse([P(cx - rx, cy - ry), P(cx + rx, cy + ry)], fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def mask_line(points, width, smooth=True):
    pts = catmull(points, closed=False) if smooth and len(points) > 2 else points
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.line([P(x, y) for x, y in pts], fill=255, width=max(1, int(width * S)), joint="curve")
    r = width * S / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x * S - r, y * S - r, x * S + r, y * S + r], fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def taper_poly(points, w0, w1, wmid=None, n=24):
    """A tapered stroke (feather, toe, hackle) as a polygon around a spline path."""
    path = catmull(points, n=n // max(1, len(points) - 1) + 2, closed=False) if len(points) > 2 else \
        [(points[0][0] + (points[1][0] - points[0][0]) * t / n, points[0][1] + (points[1][1] - points[0][1]) * t / n)
         for t in range(n + 1)]
    left, right = [], []
    m = len(path)
    for i, (x, y) in enumerate(path):
        t = i / (m - 1)
        if wmid is None:
            w = w0 + (w1 - w0) * t
        else:
            w = (w0 * (1 - t) + w1 * t) + (wmid - (w0 + w1) / 2) * math.sin(math.pi * t)
        a = path[max(0, i - 1)]
        b = path[min(m - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        left.append((x + nx * w / 2, y + ny * w / 2))
        right.append((x - nx * w / 2, y - ny * w / 2))
    return left + right[::-1]


def feather(root, tip, width, bend=0.0, round_tip=0.35):
    """Leaf-shaped feather from root to tip; bend pushes the middle sideways (in logical px)."""
    rx, ry = root
    tx, ty = tip
    dx, dy = tx - rx, ty - ry
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    mid = (rx + dx * 0.5 + nx * bend, ry + dy * 0.5 + ny * bend)
    spine = [root, (rx + dx * 0.2 + nx * bend * 0.6, ry + dy * 0.2 + ny * bend * 0.6), mid,
             (rx + dx * 0.85 + nx * bend * 0.5, ry + dy * 0.85 + ny * bend * 0.5), tip]
    return taper_poly(spine, width * 0.45, width * round_tip, wmid=width), spine, width


# ---------------------------------------------------------------- image ops

def box1d(a, r, axis):
    if r < 1:
        return a
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    p = np.pad(a, pad, mode="constant")
    c = np.cumsum(p, axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def blur(a, sigma):
    """Gaussian-ish blur (three box passes) in master pixels."""
    if sigma < 0.5:
        return a
    r = max(1, int(round((math.sqrt(4 * sigma * sigma + 1) - 1) / 2)))
    for _ in range(3):
        a = box1d(box1d(a, r, 0), r, 1)
    return a


_rng = np.random.default_rng(7)
_noise_cache = {}


def noise(sigma, seed=0):
    key = (sigma, seed, H, W)
    if key not in _noise_cache:
        rng = np.random.default_rng(1000 + seed)
        n = blur(rng.standard_normal((H, W)).astype(np.float32), sigma)
        n = n / (np.std(n) + 1e-6)
        _noise_cache[key] = n
    return _noise_cache[key]


_streak_cache = {}


def streaks(angle_deg, seed=0, length=1.1, width=0.06):
    """Brush-stroke texture: noise smeared along a direction (cached per 10 degrees)."""
    a = int(round(angle_deg / 10.0)) * 10 % 180
    key = (a, seed, length, width, H, W, S)
    if key not in _streak_cache:
        rng = np.random.default_rng(500 + seed)
        n = rng.standard_normal((H, W)).astype(np.float32)
        im = Image.fromarray(n, "F").rotate(a, resample=Image.BILINEAR)
        arr = np.asarray(im, dtype=np.float32)
        rl, rw = max(1, int(length * S / 2)), max(1, int(width * S))
        for _ in range(2):
            arr = box1d(box1d(arr, rl, 1), rw, 0)
        arr = np.asarray(Image.fromarray(arr, "F").rotate(-a, resample=Image.BILINEAR), dtype=np.float32)
        arr = arr / (np.std(arr) + 1e-6)
        _streak_cache[key] = arr
    return _streak_cache[key]


def lines_mask(segments, width):
    """Many thin straight lines (logical coords) in one mask -- for feather barbs, scratches, grass."""
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    w = max(1, int(width * S))
    for (x0, y0), (x1, y1) in segments:
        d.line([P(x0, y0), P(x1, y1)], fill=255, width=w)
    return np.asarray(img, dtype=np.float32) / 255.0


def polys_mask(polys):
    """Many polygons (logical coords) in one mask -- for fur tufts and the like."""
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    for pts in polys:
        d.polygon([P(x, y) for x, y in pts], fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def bbox(mask, pad):
    ys, xs = np.nonzero(mask > 0.002)
    if len(xs) == 0:
        return None
    return (max(0, ys.min() - pad), min(H, ys.max() + pad + 1), max(0, xs.min() - pad), min(W, xs.max() + pad + 1))


def lit(mask, base, rad, amb=0.30, diff=0.85, spec=0.0, spec_col=None, shine=18, rim=0.0, rim_col=None,
        strength=1.0, bounce=0.0, bounce_col=None, sheen=None):
    """Colour for a shape lit like a soft rounded volume. Returns (H, W, 3) (only valid inside mask)."""
    out = np.zeros((H, W, 3), dtype=np.float32)
    bb = bbox(mask, int(rad * 3) + 4)
    if bb is None:
        return out
    y0, y1, x0, x1 = bb
    m = mask[y0:y1, x0:x1]
    h = blur(m, rad)
    gy, gx = np.gradient(h)
    k = rad * 2.4 * strength
    nx, ny, nz = -gx * k, -gy * k, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    d = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    base = np.asarray(base, dtype=np.float32)
    col = base[None, None, :] * (amb + diff * d)[..., None]
    if spec:
        hv = LIGHT + np.array([0, 0, 1.0])
        hv = hv / np.linalg.norm(hv)
        s = np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1) ** shine * spec
        sc = np.asarray(spec_col if spec_col is not None else (1, 1, 1), dtype=np.float32)
        if sheen is not None:      # iridescence: spec colour shifts with surface direction
            a, b = np.asarray(sheen[0], np.float32), np.asarray(sheen[1], np.float32)
            t = np.clip(0.5 + ny * 1.6 + nx * 0.6, 0, 1)[..., None]
            sc = a[None, None, :] * (1 - t) + b[None, None, :] * t
            col = col + sc * s[..., None]
        else:
            col = col + sc[None, None, :] * s[..., None]
    if rim:
        edge = np.clip(1 - nz, 0, 1) ** 1.3
        dirf = np.clip(nx * RIM_DIR[0] + ny * RIM_DIR[1], 0, 1) / np.maximum(np.sqrt(nx * nx + ny * ny), 1e-4)
        rc = np.asarray(rim_col if rim_col is not None else (0.6, 0.75, 1.0), dtype=np.float32)
        col = col + rc[None, None, :] * (edge * np.clip(dirf, 0, 1) * rim)[..., None]
    if bounce:
        up = np.clip(ny, 0, 1) * np.clip(1 - nz, 0, 1)
        bc = np.asarray(bounce_col if bounce_col is not None else (0.5, 0.35, 0.25), dtype=np.float32)
        col = col + bc[None, None, :] * (up * bounce)[..., None]
    out[y0:y1, x0:x1] = col
    return out


class Canvas:
    def __init__(self):
        self.rgb = np.zeros((H, W, 3), dtype=np.float32)
        self.a = np.zeros((H, W), dtype=np.float32)
        self.sil = np.zeros((H, W), dtype=np.float32)

    def paint(self, mask, color, opacity=1.0, silhouette=True):
        m = np.clip(mask * opacity, 0, 1)
        if isinstance(color, np.ndarray) and color.ndim == 3:
            col = color
        else:
            col = np.asarray(color, dtype=np.float32)[None, None, :]
        self.rgb = self.rgb * (1 - m[..., None]) + col * m[..., None]
        self.a = self.a + m * (1 - self.a)
        if silhouette:
            self.sil = np.maximum(self.sil, mask)

    def glaze(self, mask, color, opacity=1.0, mode="add"):
        """Colour adjustments inside what's already painted (no new coverage)."""
        m = np.clip(mask * opacity, 0, 1)[..., None] * self.a[..., None]
        col = np.asarray(color, dtype=np.float32)
        if col.ndim == 1:
            col = col[None, None, :]
        if mode == "add":
            self.rgb = self.rgb + col * m
        elif mode == "mul":
            self.rgb = self.rgb * (1 - m + col * m)
        else:
            self.rgb = self.rgb * (1 - m) + col * m

    def shifted(self, dy_logical, dx_logical=0.0):
        """A copy moved down (negative: up) by dy and right (negative: left) by dx logical pixels."""
        ky, kx = int(round(dy_logical * S)), int(round(dx_logical * S))
        out = Canvas()
        for name in ("rgb", "a", "sil"):
            src = getattr(self, name)
            dst = np.zeros_like(src)
            h, w = src.shape[0], src.shape[1]
            ys = slice(max(0, ky), min(h, h + ky)), slice(max(0, -ky), min(h, h - ky))
            xs = slice(max(0, kx), min(w, w + kx)), slice(max(0, -kx), min(w, w - kx))
            dst[ys[0], xs[0]] = src[ys[1], xs[1]]
            setattr(out, name, dst)
        return out

    def merge(self, layer, clip=None):
        """Composite another canvas (painted from empty) on top of this one, optionally clipped to a mask."""
        la = layer.a if clip is None else layer.a * clip
        scale = np.where(layer.a > 1e-6, la / np.maximum(layer.a, 1e-6), 0)[..., None]
        self.rgb = self.rgb * (1 - la[..., None]) + layer.rgb * scale
        self.a = self.a + la * (1 - self.a)
        self.sil = np.maximum(self.sil, layer.sil if clip is None else layer.sil * clip)

    def texture(self, amount=0.06, fine=1.6, coarse=10.0, seed=0):
        n = noise(fine, seed) * 0.6 + noise(coarse, seed + 1) * 0.4
        self.rgb = self.rgb * (1 + amount * n)[..., None]

    def finish(self, outline_col, outline_px=None):
        """Add the dark outline under everything and return an RGBA float array."""
        op = outline_px if outline_px is not None else int(S * 0.32)
        sil = (self.sil > 0.35).astype(np.uint8) * 255
        size = op * 2 + 1
        img = Image.fromarray(sil, "L")
        while size > 1:
            step = min(size, 9 if size >= 9 else (size if size % 2 else size - 1))
            if step < 3:
                break
            img = img.filter(ImageFilter.MaxFilter(step))
            size -= step - 1
        out = blur(np.asarray(img, dtype=np.float32) / 255.0, S * 0.08)
        oc = np.asarray(outline_col, dtype=np.float32)
        a = self.a + out * (1 - self.a)
        rgb_prem = self.rgb * self.a[..., None] + oc[None, None, :] * (out * (1 - self.a))[..., None]
        return np.dstack([rgb_prem, a])     # premultiplied RGB + alpha


def to_sprite(prem_rgba, scale, outline_col, flip=False):
    """Downsample the master to a frame of 40*scale x 32*scale with hard alpha edges."""
    tw = int(round(prem_rgba.shape[1] / BASE_S * scale))     # e.g. 40 * scale, or 70 * scale for the big dumpster
    th = int(round(prem_rgba.shape[0] / BASE_S * scale))
    chans = []
    for i in range(4):
        im = Image.fromarray(np.ascontiguousarray(prem_rgba[..., i]).astype(np.float32), "F")
        chans.append(np.asarray(im.resize((tw, th), Image.LANCZOS), dtype=np.float32))
    pr, pg, pb, a = chans
    a = np.clip(a, 0, 1)
    oc = np.asarray(outline_col, dtype=np.float32)
    keep = a >= 0.5
    rgb = np.dstack([pr, pg, pb]) + oc[None, None, :] * (1 - a)[..., None]     # edge pixels lean to outline
    rgb = np.clip(rgb, 0, 1)
    out = np.zeros((th, tw, 4), dtype=np.uint8)
    out[..., :3] = (rgb * 255 + 0.5).astype(np.uint8)
    out[..., 3] = np.where(keep, 255, 0).astype(np.uint8)
    # never produce the window's see-through key colour
    key = (out[..., 0] == 255) & (out[..., 1] == 0) & (out[..., 2] == 255)
    out[key, 1] = 1
    img = Image.fromarray(out, "RGBA")
    return img.transpose(Image.FLIP_LEFT_RIGHT) if flip else img


def preview(prem_rgba, bg=(0.17, 0.2, 0.26)):
    """Master composited over a flat colour, for quick looks."""
    a = prem_rgba[..., 3:4]
    rgb = prem_rgba[..., :3] + np.asarray(bg, np.float32)[None, None, :] * (1 - a)
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB")

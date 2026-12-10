"""The "Cyberpunk" art style -> pets/*/styles/cyber/, built from the painted style.

    python tools/make_cyber.py [pest ...]          (needs Pillow and numpy; default: everything)

Every painted frame gets:
  * a night-city grade: darker, cooler colours with a bit more contrast
  * a neon tube outline -- cyan where light comes from the left, magenta from the right, like signs on either
    side of a street -- plus a softer neon rim just inside it
  * a dithered neon glow just outside the silhouette (fully-on/fully-off pixels, like everything else)
  * faint hologram scanlines across the body
Weather sprites are re-tinted instead (neon rain and snow, magenta leaves, dark violet clouds...).
Pixels stay fully opaque or fully transparent, and never exactly magenta #FF00FF.
"""
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import ign  # noqa: E402  (blue-noise thresholds)

PETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets")
CYAN = np.array([40, 236, 255], np.float64)
MAGENTA = np.array([255, 56, 196], np.float64)
VIOLET = np.array([110, 60, 200], np.float64)


def shift(a, dy, dx):
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = a[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
    return out


def erode(m):
    return m & shift(m, 1, 0) & shift(m, -1, 0) & shift(m, 0, 1) & shift(m, 0, -1)


def dilate(m):
    return m | shift(m, 1, 0) | shift(m, -1, 0) | shift(m, 0, 1) | shift(m, 0, -1)


def box_blur(a, r):
    if r < 1:
        return a
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge")
    c = np.cumsum(np.cumsum(p, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def neon_side(alpha, r):
    """Per pixel: 0 = lit from the left (cyan) ... 1 = from the right (magenta), from the silhouette's slope."""
    b = box_blur(alpha.astype(np.float64), r)
    gx = np.zeros_like(b)
    gx[:, 1:-1] = b[:, 2:] - b[:, :-2]
    gy = np.zeros_like(b)
    gy[1:-1] = b[2:] - b[:-2]
    t = 0.5 - np.clip(gx / (np.abs(gx) + np.abs(gy) * 0.6 + 1e-6), -1, 1) * 0.5
    return t


def cyber_frame(img, scale):
    a = np.array(img.convert("RGBA"))
    on = a[..., 3] > 0
    if not on.any():
        return img
    rgb = a[..., :3].astype(np.float64)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    # night-city grade
    graded = rgb * np.array([0.52, 0.58, 0.82]) + lum[..., None] * np.array([0.06, 0.04, 0.16])
    graded = (graded - 60) * 1.12 + 60
    ring = max(1, round(scale * 0.5))
    side = neon_side(on, max(2, scale * 2))[..., None]
    neon = CYAN * (1 - side) + MAGENTA * side
    # the outline becomes a neon tube, with a softer rim just inside
    inner = on.copy()
    for _ in range(ring):
        inner = erode(inner)
    tube = on & ~inner
    rim_in = inner.copy()
    for _ in range(ring + 1):
        rim_in = erode(rim_in)
    rim = inner & ~rim_in
    out = graded.copy()
    # things that glow stay lit: fire, glowing mushrooms, eye highlights, runes
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1)
    emissive = on & (((mx > 205) & (sat > 0.42)) | (lum > 215))
    out[emissive] = rgb[emissive] * 1.04
    out[rim & ~emissive] = graded[rim & ~emissive] * 0.45 + neon[rim & ~emissive] * 0.55
    out[tube] = neon[tube] * 0.85 + 255 * 0.15
    # hologram scanlines
    h, w = on.shape
    rows = (np.arange(h) // max(1, scale // 2)) % 3 == 0
    scan = rows[:, None] & inner & ~emissive
    out[scan] *= 0.86
    # dithered glow just outside the silhouette
    glow_r = max(2, round(scale * 1.3))
    alpha = on.copy()
    grown = on.copy()
    noise = ign(h, w, seed=scale * 13 + w)
    for i in range(1, glow_r + 1):
        nxt = dilate(grown)
        band = nxt & ~grown
        keep = band & (noise < 0.55 * (1 - (i - 1) / glow_r))
        out[keep] = neon[keep]
        alpha |= keep
        grown = nxt
    res = np.zeros_like(a)
    res[..., :3] = np.clip(out, 0, 255).astype(np.uint8)
    res[..., 3] = np.where(alpha, 255, 0)
    res[..., :3][~alpha] = 0
    m = (res[..., 0] == 255) & (res[..., 1] == 0) & (res[..., 2] == 255) & alpha
    res[..., 1][m] = 1
    return Image.fromarray(res, "RGBA")


WEATHER_TINTS = [
    # (name prefix, tint colour, how much of the original lightness to keep)
    ("rain_", CYAN, 1.0), ("splash_", CYAN, 1.0), ("bead", CYAN, 1.0), ("drip", CYAN, 1.0), ("glass_", CYAN, 1.0),
    ("hail_", CYAN * 0.6 + 255 * 0.4, 1.0), ("snow_", CYAN * 0.35 + 255 * 0.65, 1.0),
    ("leaf_", MAGENTA, 1.9), ("petal_", MAGENTA * 0.6 + 255 * 0.4, 1.2), ("paper_", CYAN * 0.5 + 255 * 0.5, 0.9),
    ("glint_", CYAN * 0.5 + 255 * 0.5, 1.0), ("firefly_", MAGENTA, 1.1), ("star_", CYAN, 1.1),
    ("cloud_light", VIOLET * 0.8 + 60, 0.75), ("cloud_dark", VIOLET * 0.5 + 20, 0.7), ("fog_", VIOLET + 60, 0.8),
    ("rays", MAGENTA * 0.7 + 255 * 0.3, 1.0),
]


def cyber_weather(img, name):
    if name == "rainbow":
        a = np.array(img.convert("RGBA")).astype(np.float64)
        on = a[..., 3] > 0
        rgb = a[..., :3]
        lum = rgb.mean(axis=2, keepdims=True)
        a[..., :3] = np.clip(lum + (rgb - lum) * 1.5, 0, 255)            # neon-saturated
        a[..., :3][~on] = 0
        return Image.fromarray(a.astype(np.uint8), "RGBA")
    for prefix, col, keep in WEATHER_TINTS:
        if name.startswith(prefix):
            a = np.array(img.convert("RGBA")).astype(np.float64)
            on = a[..., 3] > 0
            lum = (a[..., :3] @ np.array([0.299, 0.587, 0.114]) / 255)[..., None]
            a[..., :3] = np.clip(col * np.clip(lum * keep * 1.15, 0, 1.2), 0, 255)
            a[..., :3][~on] = 0
            out = a.astype(np.uint8)
            m = (out[..., 0] == 255) & (out[..., 1] == 0) & (out[..., 2] == 255) & on
            out[..., 1][m] = 1
            return Image.fromarray(out, "RGBA")
    return img


def build(folder):
    src = os.path.join(PETS, folder, "styles", "painted")
    if not os.path.isdir(src):
        return 0
    dst = os.path.join(PETS, folder, "styles", "cyber")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    with open(os.path.join(src, "style.json"), encoding="utf-8") as f:
        sj = json.load(f)
    n = 0
    for sc_dir in sorted(os.listdir(os.path.join(src, "frames"))):
        sdir = os.path.join(src, "frames", sc_dir)
        odir = os.path.join(dst, "frames", sc_dir)
        os.makedirs(odir, exist_ok=True)
        scale = int(sc_dir)
        for fn in sorted(os.listdir(sdir)):
            if not fn.endswith(".png"):
                continue
            im = Image.open(os.path.join(sdir, fn))
            name = fn[:-4]
            out = cyber_weather(im, name) if folder == "_weather" else cyber_frame(im, scale)
            out.save(os.path.join(odir, fn), optimize=True)
            n += 1
    sj["name"] = "Cyberpunk"
    with open(os.path.join(dst, "style.json"), "w", encoding="utf-8") as f:
        json.dump(sj, f, indent=2)
    return n


def main():
    only = sys.argv[1:]
    for folder in sorted(os.listdir(PETS)):
        if only and folder not in only:
            continue
        n = build(folder)
        if n:
            print(f"  {folder}: {n} frames")


if __name__ == "__main__":
    main()

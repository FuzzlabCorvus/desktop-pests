"""Steam store and library art for Desktop Pests, painted from the same masters as the in-app painted sprites
(rendered big, straight from the paint masters, so they stay sharp at capsule sizes).

    python tools/make_steam.py [out_dir]          (default: docs/steam)

Writes, at Steam's exact sizes:
  header_capsule_920x430.png, small_capsule_462x174.png, main_capsule_1232x706.png, vertical_capsule_748x896.png,
  page_background_1438x810.png, library_capsule_600x900.png, library_header_920x430.png,
  library_hero_3840x1240.png (no text), library_logo_1280x...png (transparent)
The only text anywhere is the game's name, as Steam requires. Lettering: Fredoka (SIL OFL, tools/fonts).
Needs numpy + Pillow."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import paintkit as pk                    # noqa: E402
import make_painted as MP                # noqa: E402
import painted_mammals as PM             # noqa: E402

FONT = os.path.join(HERE, "fonts", "fredoka-latin-600-normal.woff")
INK, ACCENT = (240, 236, 226), (233, 140, 92)
SKY_TOP, SKY_BOT = (28, 46, 60), (112, 142, 132)
BAR, BAR_LINE = (27, 33, 33), (62, 74, 70)

_cache = {}


def master(kind, name):
    """The paint master (premultiplied RGBA, 16 px per logical pixel) of one frame."""
    key = (kind, name)
    if key not in _cache:
        if kind in ("crow", "magpie", "seagull"):
            frames = MP.bird_frames(kind)
        elif kind == "_can":
            frames = {"can": lambda: MP.trash_can(), "dumpster": lambda: MP.dumpster(), "bin": lambda: MP.wheelie_bin()}
        else:
            frames = PM.frames_for(kind)
        _cache[key] = frames[name]()
    return _cache[key]


def sprite(kind, name, px_per_unit, flip=False):
    """The frame at px_per_unit pixels per logical pixel, cropped to its content; returns (image, feet offset)
    where feet offset = rows from the image top to where it stands."""
    m = master(kind, name)
    img = pk.to_sprite(m, px_per_unit, MP.OUTLINE, flip=flip)
    a = np.asarray(img)[..., 3]
    rows = np.nonzero(a.max(axis=1))[0]
    cols = np.nonzero(a.max(axis=0))[0]
    box = (cols.min(), rows.min(), cols.max() + 1, rows.max() + 1)
    return img.crop(box), rows.max() + 1 - rows.min(), box[0]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def backdrop(w, h, ground, taskbar=True, windows=(), stars=True, moon=None, seed=3, bar_h=None):
    """A night desktop: a deep teal sky, stars, a moon, faint app windows, a taskbar along the bottom."""
    y = np.linspace(0, 1, h)[:, None]
    t = np.clip(y ** 0.9, 0, 1)
    arr = np.zeros((h, w, 3), np.float32)
    for i in range(3):
        arr[..., i] = SKY_TOP[i] + (SKY_BOT[i] - SKY_TOP[i]) * t
    im = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    rng = np.random.default_rng(seed)
    if stars:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for _ in range(int(w * h / 9000)):
            x, yy = rng.uniform(0, w), rng.uniform(0, ground * 0.65)
            r = max(1, h / 700) * (1.6 if rng.random() < 0.12 else 0.8)
            d.ellipse((x - r, yy - r, x + r, yy + r), fill=(255, 250, 232, int(rng.uniform(80, 210))))
        im = Image.alpha_composite(im, layer)
    if moon:
        mx, my, mr = moon
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((mx - mr * 2.2, my - mr * 2.2, mx + mr * 2.2, my + mr * 2.2), fill=(255, 232, 196, 70))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(mr * 0.9)))
        m = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dm = ImageDraw.Draw(m)
        dm.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(255, 238, 206, 255))
        dm.ellipse((mx - mr * 0.45, my - mr * 1.25, mx + mr * 1.55, my + mr * 0.75), fill=(0, 0, 0, 0))   # a crescent
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=255)
        ImageDraw.Draw(mask).ellipse((mx - mr * 0.45, my - mr * 1.25, mx + mr * 1.55, my + mr * 0.75), fill=0)
        crescent = Image.new("RGBA", (w, h), (255, 238, 206, 255))
        im.paste(crescent, (0, 0), mask.filter(ImageFilter.GaussianBlur(max(0.6, mr / 60))))
    # faint app windows, so it reads as a desktop
    for (x0, y0, x1, y1) in windows:
        win = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dw = ImageDraw.Draw(win)
        r = max(4, (y1 - y0) * 0.04)
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + r, x1, y1 + r), r, fill=(0, 0, 0, 80))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(r * 1.5)))
        dw.rounded_rectangle((x0, y0, x1, y1), r, fill=(36, 44, 52, 215), outline=(78, 92, 100, 255), width=max(1, int(r / 4)))
        bar = (y1 - y0) * 0.085
        dw.rounded_rectangle((x0, y0, x1, y0 + bar), r, fill=(46, 56, 64, 230))
        dw.rectangle((x0, y0 + bar - r, x1, y0 + bar), fill=(46, 56, 64, 230))
        for k in range(3):                                   # window buttons
            cx = x1 - bar * (0.7 + k * 0.9)
            dw.ellipse((cx - bar * 0.16, y0 + bar * 0.34, cx + bar * 0.16, y0 + bar * 0.66), fill=(120, 134, 140, 200))
        lines = rng.uniform(0.35, 0.95, 7)                    # some content: bars of "text"
        for k, ln in enumerate(lines):
            yy = y0 + bar * 1.8 + k * (y1 - y0 - bar * 2.6) / 7
            dw.rounded_rectangle((x0 + (x1 - x0) * 0.07, yy, x0 + (x1 - x0) * (0.07 + 0.8 * ln), yy + bar * 0.28),
                                 bar * 0.14, fill=(96, 110, 118, 150))
        # water along the top edge, like the app's rain build-up
        dw.rounded_rectangle((x0 + r, y0 - bar * 0.12, x1 - r, y0 + bar * 0.06), bar * 0.1, fill=(190, 214, 240, 150))
        dw.line((x0 + r, y0 - bar * 0.12, x1 - r, y0 - bar * 0.12), fill=(240, 248, 255, 210), width=max(1, int(bar * 0.05)))
        im = Image.alpha_composite(im, win)
    if taskbar:
        d = ImageDraw.Draw(im)
        d.rectangle((0, ground, w, h), fill=BAR)
        d.line((0, ground, w, ground), fill=BAR_LINE, width=max(1, int((h - ground) / 30)))
        th = bar_h or (h - ground)                          # the band the icons sit in
        cy = ground + th / 2
        s = th * 0.2
        for i, col in enumerate([(255, 255, 255, 150), (120, 170, 230, 200), (240, 190, 90, 200), (140, 200, 140, 200)]):
            x = th * 0.45 + i * s * 3.2
            d.rounded_rectangle((x, cy - s, x + s * 2, cy + s), s * 0.5, fill=col)
        moss = Image.new("RGBA", (w, h), (0, 0, 0, 0))       # the mossy edge the pests walk on
        dm = ImageDraw.Draw(moss)
        for x in np.arange(0, w, max(2, th / 18)):
            hh = th * rng.uniform(0.05, 0.16)
            dm.ellipse((x - hh, ground - hh * 0.9, x + hh * 1.4, ground + hh * 0.3),
                       fill=(int(70 + rng.uniform(0, 40)), int(120 + rng.uniform(0, 50)), int(58 + rng.uniform(0, 20)), 255))
        im = Image.alpha_composite(im, moss)
    return im


def place(im, kind, name, x, feet_y, unit, flip=False, anchor="left"):
    """Paste a pest with its feet at feet_y; x is its left edge (or centre with anchor='center')."""
    spr, feet, _ = sprite(kind, name, unit, flip)
    if anchor == "center":
        x -= spr.width / 2
    im.alpha_composite(spr, (int(round(x)), int(round(feet_y - feet))))
    return spr


def wordmark(width, shadow=True):
    """'Desktop Pests', two-tone, at the given width, on a transparent background (with a soft shadow for
    legibility over art)."""
    size = 400
    f = ImageFont.truetype(FONT, size)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    a, b = "Desktop ", "Pests"
    wa, wb = probe.textlength(a, font=f), probe.textlength(b, font=f)
    asc, desc = f.getmetrics()
    W, H = int(wa + wb + size * 0.3), int(asc + desc + size * 0.3)
    big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    ox, oy = size * 0.15, size * 0.08
    if shadow:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        ds.text((ox + size * 0.03, oy + size * 0.05), a + b, font=f, fill=(8, 12, 16, 200))
        big = Image.alpha_composite(big, sh.filter(ImageFilter.GaussianBlur(size * 0.05)))
        d = ImageDraw.Draw(big)
    d.text((ox, oy), a, font=f, fill=INK + (255,), stroke_width=int(size * 0.035), stroke_fill=(20, 24, 28, 255))
    d.text((ox + wa, oy), b, font=f, fill=ACCENT + (255,), stroke_width=int(size * 0.035), stroke_fill=(20, 24, 28, 255))
    box = big.getbbox()
    big = big.crop(box)
    k = width / big.width
    return big.resize((int(width), int(big.height * k)), Image.LANCZOS)


def stacked_wordmark(width):
    """'Desktop' over 'Pests', for tall formats."""
    top = wordmark_part("Desktop", INK)
    bot = wordmark_part("Pests", ACCENT)
    k = width / max(top.width, bot.width)
    top = top.resize((int(top.width * k), int(top.height * k)), Image.LANCZOS)
    bot = bot.resize((int(bot.width * k), int(bot.height * k)), Image.LANCZOS)
    out = Image.new("RGBA", (int(width), int(top.height + bot.height * 0.92)), (0, 0, 0, 0))
    out.alpha_composite(top, ((out.width - top.width) // 2, 0))
    out.alpha_composite(bot, ((out.width - bot.width) // 2, int(top.height * 0.82)))
    return out


def wordmark_part(text, col):
    size = 400
    f = ImageFont.truetype(FONT, size)
    W, H = int(size * len(text) * 0.75), int(size * 1.6)
    big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((size * 0.13, size * 0.13), text, font=f, fill=(8, 12, 16, 200))
    big = Image.alpha_composite(big, sh.filter(ImageFilter.GaussianBlur(size * 0.05)))
    ImageDraw.Draw(big).text((size * 0.1, size * 0.08), text, font=f, fill=col + (255,), stroke_width=int(size * 0.035),
                             stroke_fill=(20, 24, 28, 255))
    return big.crop(big.getbbox())


def can_with_crow(im, cx, ground, unit, peek="rat"):
    """The painted trash can (someone peeking out) with the crow perched on the lid."""
    spr = place(im, peek, "can_peek_1", cx, ground, unit, anchor="center")
    lid = ground - spr.height                            # the can's top
    place(im, "crow", "idle_0", cx - unit * 1.5, lid + unit * 1.2, unit, flip=True, anchor="center")


def scene_cast(im, ground, unit, xs, cast):
    for (x, (kind, name, flip, lift)) in zip(xs, cast):
        if kind == "_canrow":
            can_with_crow(im, x, ground, unit)
        else:
            place(im, kind, name, x, ground - lift * unit, unit, flip=flip, anchor="center")


CAST_WIDE = [("jimothy", "walk_1", False, 0), ("bear", "wave_0", False, 0), ("_canrow", None, False, 0),
             ("possum", "idle_0", True, 0), ("cat", "stand_0", True, 0)]


def main_capsule(w, h, logo_frac=0.56, unit=None, cast=CAST_WIDE, xs=None, logo_y=0.07, windows=True):
    ground = int(h * 0.86)
    unit = unit or h / 115
    win = [(w * 0.64, h * 0.32, w * 0.95, h * 0.64)] if windows else []
    im = backdrop(w, h, ground, windows=win, moon=(w * 0.9, h * 0.13, h * 0.055))
    # a magpie and a seagull in the air
    place(im, "magpie", "fly_1", w * 0.78, h * 0.52, unit * 0.85, flip=True, anchor="center")
    place(im, "seagull", "fly_0", w * 0.13, h * 0.4, unit * 0.8, anchor="center")
    xs = xs or [w * f for f in (0.12, 0.32, 0.52, 0.72, 0.9)]
    scene_cast(im, ground, unit, xs, cast)
    logo = wordmark(w * logo_frac)
    im.alpha_composite(logo, (int((w - logo.width) / 2), int(h * logo_y)))
    return im.convert("RGB")


def vertical(w, h):
    ground = int(h * 0.9)
    unit = w / 100
    im = backdrop(w, h, ground, windows=[(w * 0.1, h * 0.44, w * 0.6, h * 0.63)], moon=(w * 0.86, h * 0.43, w * 0.05))
    logo = stacked_wordmark(w * 0.78)
    im.alpha_composite(logo, (int((w - logo.width) / 2), int(h * 0.04)))
    place(im, "magpie", "fly_1", w * 0.76, h * 0.6, unit * 0.8, flip=True, anchor="center")
    can_with_crow(im, w * 0.52, ground, unit)
    place(im, "bear", "wave_0", w * 0.2, ground, unit, anchor="center")
    place(im, "possum", "idle_0", w * 0.82, ground, unit * 0.72, flip=True, anchor="center")
    return im.convert("RGB")


def small_capsule(w, h):
    ground = int(h * 0.97)
    unit = h / 48
    im = backdrop(w, h, ground, taskbar=False, windows=[], moon=None)
    d = ImageDraw.Draw(im)
    d.rectangle((0, ground, w, h), fill=BAR)
    logo = wordmark(w * 0.92)
    im.alpha_composite(logo, (int((w - logo.width) / 2), int((h - logo.height) / 2 - h * 0.02)))
    return im.convert("RGB")


def hero(w, h):
    """Library hero: no text. Key characters inside the centred 860x380 safe area (of 3840x1240)."""
    ground = int(h * 0.655)                 # the safe area is the middle 860x380: the cast stands in it
    unit = h / 112
    win = [(w * 0.06, h * 0.1, w * 0.27, h * 0.5), (w * 0.73, h * 0.08, w * 0.94, h * 0.48)]
    im = backdrop(w, h, ground, windows=win, moon=(w * 0.6, h * 0.12, h * 0.045), bar_h=h * 0.09)
    place(im, "magpie", "fly_1", w * 0.36, h * 0.28, unit * 0.8, flip=True, anchor="center")
    place(im, "seagull", "fly_0", w * 0.68, h * 0.3, unit * 0.8, flip=True, anchor="center")
    cx = w / 2
    can_with_crow(im, cx, ground, unit)
    place(im, "bear", "wave_0", cx - unit * 34, ground, unit, anchor="center")
    place(im, "jimothy", "walk_1", cx - unit * 72, ground, unit, anchor="center")
    place(im, "possum", "idle_0", cx + unit * 34, ground, unit, flip=True, anchor="center")
    place(im, "cat", "stand_0", cx + unit * 70, ground, unit, flip=True, anchor="center")
    place(im, "raccoon", "walk_2", cx - unit * 115, ground, unit, anchor="center")
    place(im, "rat", "idle_0", cx + unit * 105, ground, unit, flip=True, anchor="center")
    return im.convert("RGB")


def background(w, h):
    """Page background: ambient and quiet, so it doesn't compete with the page."""
    ground = int(h * 0.9)
    im = backdrop(w, h, ground, windows=[(w * 0.62, h * 0.18, w * 0.92, h * 0.6)], moon=(w * 0.15, h * 0.18, h * 0.05))
    unit = h / 130
    place(im, "possum", "sleep_0", w * 0.82, ground, unit, flip=True, anchor="center")
    place(im, "cat", "sleep_0", w * 0.2, ground, unit, anchor="center")
    im = im.filter(ImageFilter.GaussianBlur(2))
    dark = Image.new("RGBA", (w, h), (10, 14, 18, 120))
    return Image.alpha_composite(im, dark).convert("RGB")


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "steam")
    os.makedirs(out, exist_ok=True)

    def save(img, name):
        p = os.path.join(out, name)
        img.save(p)
        print("wrote", name, img.size)

    save(main_capsule(920, 430, logo_frac=0.6), "header_capsule_920x430.png")
    save(main_capsule(920, 430, logo_frac=0.6), "library_header_920x430.png")
    save(main_capsule(1232, 706, logo_frac=0.58), "main_capsule_1232x706.png")
    save(small_capsule(462, 174), "small_capsule_462x174.png")
    save(vertical(748, 896), "vertical_capsule_748x896.png")
    save(vertical(600, 900), "library_capsule_600x900.png")
    save(hero(3840, 1240), "library_hero_3840x1240.png")
    save(background(1438, 810), "page_background_1438x810.png")
    logo = wordmark(1280)
    save(logo, f"library_logo_1280x{logo.height}.png")


if __name__ == "__main__":
    main()

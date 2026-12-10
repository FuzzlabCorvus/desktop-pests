"""Splash-screen art: a little desktop scene (the trash can with Jimothy peeking out, a few pests around it, a
taskbar) in each art style, with the "Desktop Pests" wordmark under it. One picture per art style and light/dark
mode, already cut to the splash card's colour so its edges and lettering are smooth.

    python tools/make_brand.py        ->  pets/_brand/splash_<style>_<light|dark>.png, logo_<style>_<mode>.png

Lettering: Fredoka (SIL Open Font License, tools/fonts/Fredoka-OFL.txt). Needs Pillow and numpy."""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
PETS = os.path.join(ROOT, "pets")
OUT = os.path.join(PETS, "_brand")
FONT = os.path.join(HERE, "fonts", "fredoka-latin-600-normal.woff")

W, H = 512, 232          # the scene
TASKBAR = 30
GROUND = H - TASKBAR     # pests' feet

CARDS = {   # the splash card's colour, accent and ink for each style and mode (matches pestkit/theme.py)
    ("pixel", "light"): ("#fffdf8", "#e2763f", "#2b2430"),
    ("pixel", "dark"): ("#25222a", "#ef8a55", "#f4ede3"),
    ("painted", "light"): ("#fdfcf8", "#b8643d", "#2c2a26"),
    ("painted", "dark"): ("#232420", "#d9845a", "#eeebe1"),
    ("cyber", "light"): ("#1a1828", "#ff3ea5", "#ece9ff"),
    ("cyber", "dark"): ("#1a1828", "#ff3ea5", "#ece9ff"),
}

SKIES = {   # top colour, bottom colour, taskbar, taskbar line
    "pixel": ((246, 196, 160), (190, 168, 214), (52, 44, 62), (90, 78, 104)),
    "painted": ((44, 70, 84), (126, 154, 138), (31, 38, 37), (60, 72, 68)),
    "cyber": ((22, 12, 44), (70, 18, 84), (12, 10, 22), (255, 62, 165)),
}

BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def frame(pid, name, style):
    if style == "pixel":
        im = Image.open(os.path.join(PETS, pid, "frames", name + ".png")).convert("RGBA")
        return im.resize((im.width * 4, im.height * 4), Image.NEAREST)
    return Image.open(os.path.join(PETS, pid, "styles", style, "frames", "4", name + ".png")).convert("RGBA")


def sky(style):
    top, bot, bar, line = SKIES[style]
    t = np.linspace(0, 1, H)[:, None, None]
    grad = np.array(top)[None, None, :] * (1 - t) + np.array(bot)[None, None, :] * t
    grad = np.repeat(grad, W, axis=1)
    if style == "pixel":                          # chunky ordered dither between 8 bands, like the sprites
        steps = 8.0
        q = grad / 255.0 * steps
        th = np.tile(BAYER, (H // 4 + 1, W // 4 + 1))[:H, :W][:, :, None]
        q = np.floor(q + th) / steps
        grad = np.clip(q * 255, 0, 255)
        grad = grad.reshape(H // 2, 2, W // 2, 2, 3).mean(axis=(1, 3)).repeat(2, 0).repeat(2, 1)
    im = Image.fromarray(grad.astype("uint8"), "RGB").convert("RGBA")
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(7)
    if style == "pixel":                          # a low sun and a couple of blocky clouds
        d.ellipse((370, 40, 430, 100), fill=(255, 226, 170))
        for cx, cy, s in ((92, 54, 1.0), (250, 30, 0.7)):
            for dx, dy, r in ((0, 0, 18), (20, -8, 22), (44, 0, 18), (22, 6, 20)):
                x, y, rr = cx + dx * s, cy + dy * s, r * s
                d.rectangle((x - rr, y - rr * 0.6, x + rr, y + rr * 0.6), fill=(255, 238, 226))
    else:                                         # stars and a moon
        for _ in range(60 if style == "cyber" else 40):
            x, y = int(rng.uniform(0, W)), int(rng.uniform(0, GROUND * 0.6))
            a = int(rng.uniform(90, 230))
            s = 1 if rng.random() < 0.8 else 2
            d.rectangle((x, y, x + s - 1, y + s - 1), fill=(255, 250, 230, a))
        mc = (255, 236, 200) if style == "painted" else (255, 170, 230)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((380, 18, 440, 78), fill=mc + (90,))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(14)))
        d = ImageDraw.Draw(im)
        d.ellipse((392, 30, 428, 66), fill=mc)
        d.ellipse((402, 24, 440, 62), fill=im.getpixel((450, 40)))   # a crescent
        if style == "cyber":                      # a neon skyline
            for i, x in enumerate(range(0, W, 34)):
                h = int(rng.uniform(24, 70))
                d.rectangle((x, GROUND - h, x + 28, GROUND), fill=(30, 18, 52))
                for wy in range(GROUND - h + 6, GROUND - 4, 9):
                    for wx in (x + 5, x + 14):
                        if rng.random() < 0.35:
                            d.rectangle((wx, wy, wx + 4, wy + 3), fill=(45, 226, 230) if rng.random() < 0.5
                                        else (255, 62, 165))
    # the taskbar, with a start button and a few app icons
    d.rectangle((0, GROUND, W, H), fill=bar)
    d.line((0, GROUND, W, GROUND), fill=line, width=1 if style != "cyber" else 2)
    cy = GROUND + TASKBAR // 2
    icons = [(255, 255, 255, 150)] + [(120, 170, 230, 200), (240, 190, 90, 200), (140, 200, 140, 200)]
    for i, col in enumerate(icons):
        x = 14 + i * 26
        d.rounded_rectangle((x, cy - 8, x + 16, cy + 8), 4, fill=col)
    d.text((W - 46, cy - 7), "9:41", fill=(255, 255, 255, 170), font=ImageFont.truetype(FONT, 12))
    return im


def scene(style):
    im = sky(style)
    cast = [            # (pest, frame, left x, feet row) -- feet at row 124 of a 160x128 frame
        ("jimothy", "walk_1_r", 14, GROUND),
        ("rat", "can_peek_1_r", 176, GROUND),          # the can, with the rat peeking out of it
        ("crow", "idle_0_l", 180, GROUND - 96),        # perched on the lid
        ("possum", "idle_0_l", 336, GROUND),
    ]
    for pid, name, x, feet in cast:
        try:
            f = frame(pid, name, style)
        except FileNotFoundError:
            f = frame(pid, "idle_0_r", style)
        im.alpha_composite(f, (x, feet - 124))
    return im


def splash(style, mode):
    card, accent, ink = (hexrgb(c) for c in CARDS[(style, mode)])
    pad, gap, word_h = 0, 16, 64
    out = Image.new("RGB", (W, H + gap + word_h), card)
    sc = scene(style)
    mask = Image.new("L", (W * 4, H * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W * 4 - 1, H * 4 - 1), 16 * 4, fill=255)
    mask = mask.resize((W, H), Image.LANCZOS)
    out.paste(sc.convert("RGB"), (pad, 0), mask)
    # the wordmark: "Desktop" in ink, "Pests" in the accent, drawn big and shrunk for smooth edges
    f = ImageFont.truetype(FONT, 46 * 3)
    big = Image.new("RGB", (W * 3, word_h * 3), card)
    d = ImageDraw.Draw(big)
    a, b = "Desktop ", "Pests"
    wa = d.textlength(a, font=f)
    wb = d.textlength(b, font=f)
    x0 = (W * 3 - (wa + wb)) / 2
    d.text((x0, 0), a, font=f, fill=ink)
    d.text((x0 + wa, 0), b, font=f, fill=accent)
    out.paste(big.resize((W, word_h), Image.LANCZOS), (0, H + gap))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    for style in ("pixel", "painted", "cyber"):
        for mode in ("light", "dark"):
            if style == "cyber" and mode == "light":
                continue                          # Neon is always dark
            img = splash(style, mode)
            img.save(os.path.join(OUT, f"splash_{style}_{mode}.png"), optimize=True)
            print("wrote", f"splash_{style}_{mode}.png", img.size)


if __name__ == "__main__":
    main()

"""Build the 630x500 cover / placeholder image (itch.io cover size) from the painted sprites.

    python tools/make_cover.py [out.png]

Needs Pillow. Writes docs/cover-630x500.png by default.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PETS = os.path.join(ROOT, "pets")
W, H = 630, 500
TASKBAR = 40
GROUND = H - TASKBAR            # top of the taskbar: the line the pests walk on
SC = 4                          # painted frame scale used for the scene

FONT_CANDIDATES = {
    "title": ["Poppins-Bold.ttf", "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
              "C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf"],
    "body": ["Poppins-Medium.ttf", "/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf",
             "C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"],
    "bubble": ["DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf"],
}


def font(kind, size):
    for name in FONT_CANDIDATES[kind]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def frame(pet, name, facing="r", sc=SC):
    base = os.path.join(PETS, pet, "styles", "painted", "frames", str(sc))
    p = os.path.join(base, f"{name}_{facing}.png")
    if not os.path.exists(p):
        p = os.path.join(base, f"{name}_r.png")
    return Image.open(p).convert("RGBA")


def put(img, spr, x, ground=GROUND, sc=SC, lift=0):
    """Stand a sprite on the ground line: frame bottom row 31 is the ground boundary (row 32 sits under it)."""
    y = ground - spr.height + sc - lift
    img.alpha_composite(spr, (int(x), int(y)))


def shadow(img, x, w, ground=GROUND):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((x, ground - 5, x + w, ground + 5), fill=(0, 0, 0, 70))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))


def outlined_text(img, xy, text, fnt, fill, outline, width, anchor="mm", shadow_off=(0, 5)):
    d = ImageDraw.Draw(img)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0] + shadow_off[0], xy[1] + shadow_off[1]), text, font=fnt, anchor=anchor,
                            fill=(0, 0, 0, 120), stroke_width=width, stroke_fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    d.text(xy, text, font=fnt, anchor=anchor, fill=fill, stroke_width=width, stroke_fill=outline)


def bubble(img, text, cx, bottom):
    fnt = font("bubble", 13)
    d = ImageDraw.Draw(img)
    l, t, r, b = d.textbbox((0, 0), text, font=fnt)
    w, h = r - l + 16, b - t + 12
    x0, y0 = int(cx - w / 2), int(bottom - h - 7)
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), 3, fill=(255, 255, 255), outline=(40, 40, 40), width=1)
    d.polygon([(cx - 6, y0 + h), (cx + 6, y0 + h), (cx, y0 + h + 7)], fill=(255, 255, 255))
    d.line([(cx - 6, y0 + h), (cx, y0 + h + 7), (cx + 6, y0 + h)], fill=(40, 40, 40), width=1)
    d.text((x0 + 8 - l, y0 + 6 - t), text, font=fnt, fill=(20, 20, 20))


def background():
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    top, mid, bot = (22, 26, 52), (58, 52, 92), (196, 120, 92)       # dusk: night blue -> violet -> warm glow
    for y in range(GROUND):
        t = y / GROUND
        if t < 0.6:
            k = t / 0.6
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.6) / 0.4
            c = tuple(int(mid[i] + (bot[i] - mid[i]) * k ** 1.4) for i in range(3))
        d.line([(0, y), (W, y)], fill=c + (255,))
    # a few stars
    for i, (x, y, r) in enumerate([(40, 30, 1.4), (120, 70, 1), (560, 40, 1.6), (600, 110, 1), (500, 18, 1),
                                   (300, 22, 1), (210, 120, 0.8), (420, 92, 0.9), (80, 150, 0.8), (590, 175, 0.8)]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 244, 220, 200))
    # faint desktop windows behind the scene
    win = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(win)
    for (x0, y0, x1, y1) in [(330, 200, 610, 380), (28, 214, 230, 330)]:
        wd.rounded_rectangle((x0, y0, x1, y1), 8, fill=(255, 255, 255, 22), outline=(255, 255, 255, 40))
        wd.rounded_rectangle((x0, y0, x1, y0 + 18), 8, fill=(255, 255, 255, 30))
        for k, c in enumerate([(240, 110, 100), (240, 200, 100), (120, 210, 130)]):
            cx = x1 - 14 - k * 14
            wd.ellipse((cx - 4, y0 + 5, cx + 4, y0 + 13), fill=c + (90,))
        for row in range(4):
            yy = y0 + 32 + row * 16
            if yy < y1 - 10:
                wd.rounded_rectangle((x0 + 14, yy, x0 + 14 + (x1 - x0 - 28) * (0.9 - 0.18 * (row % 3)), yy + 6), 3,
                                     fill=(255, 255, 255, 26))
    img.alpha_composite(win)
    # taskbar
    d = ImageDraw.Draw(img)
    d.rectangle((0, GROUND, W, H), fill=(26, 28, 38))
    d.line([(0, GROUND), (W, GROUND)], fill=(70, 74, 92), width=1)
    icons = 5
    x0 = W / 2 - (icons * 30 - 6) / 2
    for i in range(icons):
        x = x0 + i * 30
        d.rounded_rectangle((x, GROUND + 9, x + 24, GROUND + 31), 5, fill=(62, 66, 84) if i else (88, 132, 200))
    d.text((W - 14, GROUND + 20), "11:20 PM", font=font("body", 12), anchor="rm", fill=(200, 204, 220))
    return img


def main(out):
    img = background()

    # title
    outlined_text(img, (W / 2, 62), "Desktop Pests", font("title", 66), (255, 238, 205), (40, 24, 40), 5)
    outlined_text(img, (W / 2, 118), "trash goblins that live on your taskbar", font("body", 19),
                  (236, 226, 255), (34, 26, 52), 3, shadow_off=(0, 3))

    # birds overhead: a magpie and a seagull further off, a crow swooping in from the right
    img.alpha_composite(frame("magpie", "fly_1", "r", 3), (6, 132))
    img.alpha_composite(frame("seagull", "fly_2", "r", 2), (250, 150))
    img.alpha_composite(frame("crow", "fly_0", "l"), (468, 150))

    # scene, back to front
    dump = frame("raccoon", "dumpster_dig_1")                  # big dumpster with the raccoon rummaging
    shadow(img, 10, 240)
    put(img, dump, -12)

    possum = frame("possum", "idle_0", "l")
    shadow(img, 492, 112)
    put(img, possum, 470)

    cat = frame("cat", "idle_0", "l")
    shadow(img, 372, 110)
    put(img, cat, 362)

    jim = frame("jimothy", "idle_0", "r", 6)                   # Jimothy, front and centre, a bit closer to us
    shadow(img, 214, 170, GROUND + 2)
    put(img, jim, 186, GROUND + 4, sc=6)

    rat = frame("rat", "idle_0", "l")
    shadow(img, 160, 60, GROUND + 3)
    put(img, rat, 112, GROUND + 6)

    bubble(img, "Jimothy has arrived.", 300, GROUND - 160)

    img.convert("RGB").save(out)
    print("wrote", out, img.size)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "cover-630x500.png"))

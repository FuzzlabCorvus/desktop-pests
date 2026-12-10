"""Composite captured app scenes onto invented 1920x1080 desktops.
usage: make_screens.py <shots dir> <repo> <out dir>"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SHOTS, REPO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
W, H, TB = 1920, 1080, 48
WORK = H - TB
F = "/usr/share/fonts/opentype/inter/"


def font(name, size):
    return ImageFont.truetype(name if name.startswith("/") else F + name, size)


UI = lambda s: font("Inter-Regular.otf", s)
UIM = lambda s: font("Inter-Medium.otf", s)
UIB = lambda s: font("Inter-SemiBold.otf", s)
MONO = lambda s: font("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", s)


# ---------------------------------------------------------------- wallpapers

def lerp(a, b, t):
    return a + (b - a) * t


def vgrad(stops, h=H, w=W):
    ys = np.linspace(0, 1, h)[:, None]
    out = np.zeros((h, w, 3), np.float32)
    for i in range(len(stops) - 1):
        (t0, c0), (t1, c1) = stops[i], stops[i + 1]
        m = (ys >= t0) & (ys <= t1)
        k = np.clip((ys - t0) / max(t1 - t0, 1e-6), 0, 1)
        k = k * k * (3 - 2 * k)
        col = np.array(c0, np.float32) * (1 - k[..., None]) + np.array(c1, np.float32) * k[..., None]
        out = np.where(m[..., None], np.broadcast_to(col, (h, w, 3)), out)
    return out


def ridge(img, base_y, amp, freqs, color, seed, soft=0):
    """Fill everything below a wavy ridge line."""
    rng = np.random.default_rng(seed)
    xs = np.arange(W)
    y = np.full(W, float(base_y))
    for f, a in zip(freqs, amp):
        y += a * np.sin(xs / W * math.pi * 2 * f + rng.uniform(0, 6.28))
    ys = np.arange(H)[:, None]
    m = (ys >= y[None, :]).astype(np.float32)
    if soft:
        m = np.array(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(soft))) / 255.0
    c = np.array(color, np.float32)
    # slight darkening towards the bottom of each layer for depth
    shade = np.clip((ys - y[None, :]) / 500, 0, 1)[..., None] * 0.12
    layer = c * (1 - shade)
    img[:] = img * (1 - m[..., None]) + layer * m[..., None]


def wall_day():
    img = vgrad([(0, (168, 206, 224)), (0.45, (232, 222, 214)), (0.62, (246, 206, 176)), (1, (240, 190, 160))])
    # sun glow
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - 1420) ** 2 + (yy - 520) ** 2)
    img += (np.clip(1 - d / 520, 0, 1) ** 2)[..., None] * np.array([40, 30, 10], np.float32)
    ridge(img, 600, (40, 18, 8), (1.2, 3.1, 7), (150, 182, 170), 1, soft=1)
    ridge(img, 690, (34, 16, 6), (1.6, 3.7, 9), (110, 156, 146), 2, soft=1)
    ridge(img, 790, (30, 12, 5), (1.1, 4.3, 8), (76, 126, 120), 3, soft=1)
    ridge(img, 900, (26, 10, 4), (1.8, 5.1, 11), (52, 98, 98), 4, soft=1)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")


def wall_night():
    img = vgrad([(0, (8, 12, 30)), (0.55, (24, 30, 66)), (0.85, (58, 44, 86)), (1, (90, 58, 92))])
    rng = np.random.default_rng(7)
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(out)
    for _ in range(260):
        x, y = rng.uniform(0, W), rng.uniform(0, 620) ** 1.0
        r = rng.choice([0.6, 0.8, 1.0, 1.4])
        a = int(rng.uniform(90, 230))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 246, 225, a))
    # moon with glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((1530 - 140, 170 - 140, 1530 + 140, 170 + 140), fill=(200, 210, 255, 50))
    out.alpha_composite(glow.filter(ImageFilter.GaussianBlur(50)))
    m = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(m)
    md.ellipse((1490, 130, 1570, 210), fill=255)
    md.ellipse((1514, 120, 1598, 204), fill=0)
    out.paste(Image.new("RGBA", (W, H), (246, 240, 222, 255)), (0, 0), m.filter(ImageFilter.GaussianBlur(0.8)))
    # skyline, two layers
    for layer, (col, base, hmin, hmax, lit) in enumerate([((34, 34, 64), 740, 100, 260, 0.06),
                                                          ((16, 16, 34), 800, 60, 200, 0.12)]):
        x = -20
        while x < W:
            bw = int(rng.uniform(60, 150))
            bh = int(rng.uniform(hmin, hmax))
            top = base - bh + (layer * 60)
            d.rectangle((x, top, x + bw, H), fill=col)
            if rng.random() < 0.3:
                d.rectangle((x + bw // 2 - 3, top - 30, x + bw // 2 + 1, top), fill=col)
            for wy in range(top + 14, WORK - 10, 22):
                for wx in range(x + 10, x + bw - 12, 18):
                    if rng.random() < lit:
                        c = (255, 214, 140, 200) if rng.random() < 0.8 else (170, 210, 255, 180)
                        d.rectangle((wx, wy, wx + 7, wy + 10), fill=c)
            x += bw + int(rng.uniform(0, 14))
    return out


def wall_dusk():
    img = vgrad([(0, (54, 40, 92)), (0.35, (150, 82, 128)), (0.58, (238, 136, 108)), (0.72, (252, 196, 132)),
                 (1, (252, 206, 150))])
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - 700) ** 2 + (yy - 700) ** 2)
    img += (np.clip(1 - d / 600, 0, 1) ** 2)[..., None] * np.array([30, 20, 0], np.float32)
    ridge(img, 560, (70, 40, 14), (1.3, 3.3, 9), (150, 96, 136), 11)
    ridge(img, 660, (60, 30, 12), (1.0, 2.6, 8), (108, 70, 118), 12)
    ridge(img, 770, (50, 24, 10), (1.7, 3.9, 10), (72, 48, 96), 13)
    ridge(img, 880, (40, 18, 8), (1.2, 4.6, 12), (44, 32, 70), 14)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")


def wall_winter():
    img = vgrad([(0, (44, 56, 88)), (0.5, (82, 100, 136)), (0.75, (112, 128, 160)), (1, (126, 140, 170))])
    ridge(img, 560, (50, 20, 8), (1.1, 3.4, 9), (104, 120, 152), 21, soft=1)
    ridge(img, 650, (40, 18, 6), (1.5, 3.9, 10), (124, 140, 170), 22, soft=1)
    ridge(img, 760, (34, 14, 6), (1.2, 4.4, 11), (146, 160, 188), 23, soft=1)
    ridge(img, 880, (26, 10, 4), (1.7, 5.2, 12), (164, 176, 202), 24, soft=1)
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(out)
    rng = np.random.default_rng(3)
    for _ in range(40):                 # a few dark pines on the far hills
        x, y = rng.uniform(0, W), rng.uniform(600, 700)
        h = rng.uniform(26, 60)
        d.polygon([(x, y - h), (x - h * 0.32, y), (x + h * 0.32, y)], fill=(52, 70, 82))
    return out


# ---------------------------------------------------------------- windows and taskbar

def shadow(img, box, r=10, blur=22, alpha=110, dy=10):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + dy, x1, y1 + dy), r, fill=(0, 0, 0, alpha))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


def window(img, box, title, dark=False, icon=(90, 140, 220), body=None, bar=36):
    """Generic app window. Returns the client area box."""
    x0, y0, x1, y1 = box
    shadow(img, box)
    d = ImageDraw.Draw(img)
    frame = (32, 33, 40) if dark else (243, 243, 246)
    d.rounded_rectangle(box, 10, fill=frame, outline=(70, 72, 84) if dark else (200, 202, 210))
    fg = (220, 222, 230) if dark else (40, 42, 50)
    d.rounded_rectangle((x0 + 14, y0 + 11, x0 + 28, y0 + 25), 4, fill=icon)
    d.text((x0 + 38, y0 + bar / 2), title, font=UIM(14), fill=fg, anchor="lm")
    cy = y0 + bar / 2
    for i, kind in enumerate(("close", "max", "min")):
        cx = x1 - 26 - i * 46
        if kind == "close":
            d.line((cx - 6, cy - 6, cx + 6, cy + 6), fill=fg, width=1)
            d.line((cx - 6, cy + 6, cx + 6, cy - 6), fill=fg, width=1)
        elif kind == "max":
            d.rectangle((cx - 6, cy - 6, cx + 6, cy + 6), outline=fg, width=1)
        else:
            d.line((cx - 6, cy, cx + 6, cy), fill=fg, width=1)
    client = (x0 + 1, y0 + bar, x1 - 1, y1 - 1)
    if body:
        d.rectangle(client, fill=body)
        # keep bottom corners rounded
        d.rounded_rectangle((x0, y1 - 12, x1, y1), 10, fill=body, outline=(70, 72, 84) if dark else (200, 202, 210))
        d.rectangle((x0 + 1, y1 - 14, x1 - 1, y1 - 8), fill=body)
    return client


def glyph(d, kind, cx, cy, col):
    if kind == "folder":
        d.rounded_rectangle((cx - 12, cy - 8, cx + 12, cy + 10), 3, fill=(240, 190, 80))
        d.rounded_rectangle((cx - 12, cy - 11, cx - 2, cy - 5), 2, fill=(240, 190, 80))
    elif kind == "globe":
        d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(70, 150, 230))
        d.ellipse((cx - 5, cy - 11, cx + 5, cy + 11), outline=(220, 236, 255), width=2)
        d.line((cx - 11, cy, cx + 11, cy), fill=(220, 236, 255), width=2)
    elif kind == "code":
        d.rounded_rectangle((cx - 12, cy - 12, cx + 12, cy + 12), 5, fill=(64, 96, 200))
        d.text((cx, cy), "</>", font=UIB(11), fill="white", anchor="mm")
    elif kind == "notes":
        d.rounded_rectangle((cx - 10, cy - 12, cx + 10, cy + 12), 3, fill=(250, 214, 92))
        for k in range(3):
            d.line((cx - 6, cy - 5 + k * 6, cx + 6, cy - 5 + k * 6), fill=(150, 110, 30), width=2)
    elif kind == "sheet":
        d.rounded_rectangle((cx - 12, cy - 12, cx + 12, cy + 12), 4, fill=(52, 160, 96))
        for k in (-4, 4):
            d.line((cx + k, cy - 8, cx + k, cy + 8), fill="white", width=2)
            d.line((cx - 8, cy + k, cx + 8, cy + k), fill="white", width=2)
    elif kind == "term":
        d.rounded_rectangle((cx - 12, cy - 11, cx + 12, cy + 11), 4, fill=(36, 38, 46))
        d.text((cx - 7, cy), ">_", font=UIB(11), fill=(140, 230, 140), anchor="lm")
    elif kind == "music":
        d.rounded_rectangle((cx - 12, cy - 12, cx + 12, cy + 12), 6, fill=(232, 84, 120))
        d.ellipse((cx - 7, cy + 1, cx - 1, cy + 7), fill="white")
        d.line((cx - 2, cy + 4, cx - 2, cy - 7), fill="white", width=2)
        d.line((cx - 2, cy - 7, cx + 6, cy - 5), fill="white", width=2)


def taskbar(img, apps, active, clock, date):
    bar = img.crop((0, WORK, W, H)).filter(ImageFilter.GaussianBlur(18))
    img.paste(bar, (0, WORK))
    ov = Image.new("RGBA", (W, TB), (24, 26, 34, 205))
    img.alpha_composite(ov, (0, WORK))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.line((0, WORK, W, WORK), fill=(255, 255, 255, 40))
    n = len(apps) + 1
    x = W / 2 - n * 44 / 2 + 22
    cy = WORK + TB / 2
    # launcher: generic circle of dots
    d.rounded_rectangle((x - 18, cy - 18, x + 18, cy + 18), 6, fill=(255, 255, 255, 18))
    for k in range(6):
        a = k / 6 * math.tau
        d.ellipse((x + 8 * math.cos(a) - 2.5, cy + 8 * math.sin(a) - 2.5, x + 8 * math.cos(a) + 2.5,
                   cy + 8 * math.sin(a) + 2.5), fill=(150, 200, 255))
    for i, a in enumerate(apps):
        x += 44
        if i == active:
            d.rounded_rectangle((x - 19, cy - 19, x + 19, cy + 19), 6, fill=(255, 255, 255, 30))
            d.rounded_rectangle((x - 8, WORK + TB - 5, x + 8, WORK + TB - 2), 2, fill=(130, 190, 255))
        elif i in (0, 1):
            d.rounded_rectangle((x - 3, WORK + TB - 5, x + 3, WORK + TB - 2), 2, fill=(170, 170, 180))
        glyph(d, a, x, cy, None)
    # tray: chevron, Desktop Pests icon, wifi, volume, clock
    rx = W - 16
    d.text((rx, cy - 9), clock, font=UI(12), fill=(232, 234, 240), anchor="rm")
    d.text((rx, cy + 9), date, font=UI(12), fill=(232, 234, 240), anchor="rm")
    rx -= 92
    # volume
    d.polygon([(rx - 8, cy - 3), (rx - 4, cy - 3), (rx + 1, cy - 8), (rx + 1, cy + 8), (rx - 4, cy + 3), (rx - 8, cy + 3)],
              fill=(232, 234, 240))
    d.arc((rx - 2, cy - 6, rx + 8, cy + 6), -50, 50, fill=(232, 234, 240), width=2)
    rx -= 32
    for k, r in enumerate((10, 6.5, 3)):
        d.arc((rx - r, cy - r + 4, rx + r, cy + r + 4), 225, 315, fill=(232, 234, 240), width=2)
    rx -= 36
    ico = Image.open(os.path.join(REPO, "pets", "_trashcan", "app.ico"))
    ico.size = (32, 32) if (32, 32) in ico.info.get("sizes", {(32, 32)}) else ico.size
    ico = ico.convert("RGBA").resize((22, 22), Image.LANCZOS)
    layer.alpha_composite(ico, (int(rx - 11), int(cy - 11)))
    rx -= 30
    d.line((rx - 5, cy + 3, rx, cy - 3), fill=(232, 234, 240), width=2)
    d.line((rx, cy - 3, rx + 5, cy + 3), fill=(232, 234, 240), width=2)
    img.alpha_composite(layer)


# ---------------------------------------------------------------- app layers from the captures

def app_layers(img, scene, after_sprites=None):
    info = json.load(open(os.path.join(SHOTS, f"{scene}.json")))
    if "todo" in info:            # the real to-do window, given a title bar
        x, y, w, h = info["todo"]
        window(img, (x - 1, y - 36, x + w + 1, y + h + 1), "Pest To-Do", icon=(200, 120, 70), body=(255, 253, 246))
    for path, x, y in info["sprites"]:
        img.alpha_composite(Image.open(path).convert("RGBA"), (x, y))
    grab = Image.open(os.path.join(SHOTS, f"{scene}.png")).convert("RGB")
    a = np.array(grab)
    key = (a[..., 0] == 255) & (a[..., 1] == 0) & (a[..., 2] == 255)
    rgba = np.dstack([a, np.where(key, 0, 255).astype(np.uint8)])
    img.alpha_composite(Image.fromarray(rgba, "RGBA"), (0, 0))


# ---------------------------------------------------------------- scenes

CODE = open(os.path.join(REPO, "pestkit", "critter.py"), encoding="utf-8").read().splitlines()
KW = {"def", "class", "return", "if", "elif", "else", "for", "in", "not", "and", "or", "import", "from", "self",
      "True", "False", "None", "while", "try", "except", "with", "as", "lambda", "pass"}


def code_view(img, box, start):
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    d.rectangle((x0, y0, x0 + 230, y1), fill=(30, 31, 38))      # file tree
    for i, (name, ind, sel) in enumerate([("desktop-pests", 0, 0), ("pets", 1, 0), ("tools", 1, 0),
                                          ("make_painted.py", 2, 0), ("make_pests.py", 2, 0),
                                          ("desktop_pests.pyw", 1, 1), ("README.md", 1, 0),
                                          ("CHANGELOG.md", 1, 0), ("ART_GUIDE.md", 1, 0)]):
        yy = y0 + 18 + i * 26
        if sel:
            d.rectangle((x0, yy - 11, x0 + 230, yy + 13), fill=(52, 56, 76))
        d.text((x0 + 18 + ind * 16, yy), name, font=UI(13), fill=(200, 204, 214), anchor="lm")
    tx = x0 + 230
    d.rectangle((tx, y0, x1, y0 + 34), fill=(26, 27, 33))
    d.rectangle((tx, y0, tx + 190, y0 + 34), fill=(36, 37, 46))
    d.text((tx + 16, y0 + 17), "desktop_pests.pyw", font=UI(13), fill=(230, 232, 240), anchor="lm")
    fm = MONO(14)
    lh = 21
    yy = y0 + 46
    i = start
    while yy + lh < y1 - 26 and i < len(CODE):
        line = CODE[i].replace("\t", "    ")
        maxc = int((x1 - tx - 90) / fm.getlength("m"))
        if len(line) > maxc:
            line = line[:maxc - 1] + "\u2026"
        d.text((tx + 52, yy), str(i + 1), font=fm, fill=(92, 96, 112), anchor="ra")
        x = tx + 70
        stripped = line.lstrip()
        if stripped.startswith("#"):
            d.text((x, yy), line, font=fm, fill=(110, 140, 110))
        else:
            in_str = None
            tok = ""
            for ch in line + " ":
                if in_str:
                    tok += ch
                    if ch == in_str:
                        d.text((x, yy), tok, font=fm, fill=(214, 170, 110)); x += fm.getlength(tok); tok = ""; in_str = None
                    continue
                if ch in "\"'":
                    if tok:
                        col = (198, 140, 230) if tok in KW else (220, 222, 230)
                        d.text((x, yy), tok, font=fm, fill=col); x += fm.getlength(tok)
                    tok, in_str = ch, ch
                elif ch.isalnum() or ch == "_":
                    tok += ch
                else:
                    if tok:
                        col = (198, 140, 230) if tok in KW else (130, 200, 255) if tok[:1].isdigit() else (220, 222, 230)
                        d.text((x, yy), tok, font=fm, fill=col); x += fm.getlength(tok); tok = ""
                    d.text((x, yy), ch, font=fm, fill=(170, 176, 190)); x += fm.getlength(ch)
            if tok:
                d.text((x, yy), tok, font=fm, fill=(214, 170, 110))
        yy += lh
        i += 1
    # status bar
    d.rectangle((x0, y1 - 24, x1, y1), fill=(52, 84, 160))
    d.text((x0 + 12, y1 - 12), "main   Python 3.12   Ln 812, Col 9   UTF-8", font=UI(12), fill="white", anchor="lm")


def scene_focus():
    img = wall_day()
    start = next(i for i, l in enumerate(CODE) if "def announce(self, text" in l) - 14
    client = window(img, (110, 70, 1300, 900), "desktop_pests.pyw - Code Editor", dark=True, icon=(64, 96, 200),
                    body=(24, 25, 31))
    code_view(img, client, start)
    taskbar(img, ["folder", "globe", "code", "notes", "music"], 2, "2:47 PM", "12/9/2026")
    app_layers(img, "focus")
    return img


def scene_fire():
    img = wall_night()
    client = window(img, (170, 120, 1080, 680), "incident report.txt - Notes", icon=(250, 214, 92), body=(252, 251, 247))
    d = ImageDraw.Draw(img)
    x, y = client[0] + 40, client[1] + 36
    d.text((x, y), "Incident report", font=UIB(30), fill=(30, 30, 36)); y += 56
    lines = [
        ("11:52 PM", "Clicked \"Start a dumpster fire\". In my defence, it was right there."),
        ("11:52 PM", "Every raccoon, possum, rat and cat left the dumpster immediately."),
        ("11:53 PM", "They are now sprinting for the far end of the taskbar. Loudly."),
        ("11:53 PM", "The possum may or may not be playing dead. Hard to tell."),
        ("11:54 PM", "Jimothy has not said anything. Jimothy does not need to."),
        ("", ""),
        ("Lessons", "1. Use \"Put out the fire\" sooner."),
        ("", "2. Fires go out on their own after a bit. Everyone comes back."),
        ("", "3. Maybe drink some water. The crow keeps saying so."),
    ]
    for t, s in lines:
        if t:
            d.text((x, y), t, font=UIB(17), fill=(170, 90, 60))
        d.text((x + 110, y), s, font=UI(17), fill=(50, 52, 60))
        y += 34
    d.line((x + 110 + UI(17).getlength(lines[-1][1]) + 3, y - 30, x + 110 + UI(17).getlength(lines[-1][1]) + 3, y - 8),
           fill=(30, 30, 36), width=2)
    taskbar(img, ["folder", "globe", "notes", "term", "music"], 2, "11:54 PM", "12/9/2026")
    app_layers(img, "fire")
    return img


def scene_murder():
    img = wall_dusk()
    client = window(img, (620, 90, 1700, 640), "crow census - Spreadsheet", icon=(52, 160, 96), body=(255, 255, 255))
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = client
    d.rectangle((x0, y0, x1, y0 + 34), fill=(244, 246, 244))
    d.text((x0 + 12, y0 + 17), "fx", font=UIB(13), fill=(120, 124, 130), anchor="lm")
    d.text((x0 + 44, y0 + 17), "=COUNTIF(window, \"crow\")", font=MONO(13), fill=(50, 52, 60), anchor="lm")
    gy = y0 + 34
    cols = [50, 150, 120, 120, 300]
    heads = ["", "A", "B", "C", "D"]
    rows = [["Day", "Crows", "Shiny things", "Notes"], ["Monday", "1", "0", "just the one. very polite."],
            ["Tuesday", "1", "3", "a bottle cap, a paperclip, a key"], ["Wednesday", "2", "3", "brought a friend?"],
            ["Thursday", "1", "5", ""], ["Friday", "18", "47", "right-clicked 'Commit Murder'"],
            ["Friday (later)", "1", "47", "they all left. kept the shinies."], ["", "", "", ""], ["", "", "", ""],
            ["", "", "", ""], ["", "", "", ""], ["", "", "", ""], ["", "", "", ""], ["", "", "", ""], ["", "", "", ""]]
    rh = 30
    xs = [x0]
    for c in cols:
        xs.append(xs[-1] + c)
    d.rectangle((x0, gy, x1, gy + rh), fill=(236, 238, 236))
    for i, h in enumerate(heads):
        if h:
            d.text(((xs[i] + xs[i + 1]) / 2, gy + rh / 2), h, font=UIM(13), fill=(90, 94, 100), anchor="mm")
    for r, row in enumerate(rows):
        yy = gy + rh * (r + 1)
        if yy > y1 - 10:
            break
        d.rectangle((x0, yy, x0 + cols[0], yy + rh), fill=(236, 238, 236))
        d.text((x0 + cols[0] / 2, yy + rh / 2), str(r + 1), font=UI(12), fill=(90, 94, 100), anchor="mm")
        for c, val in enumerate(row):
            fnt = UIB(14) if r == 0 else UI(14)
            col = (30, 110, 60) if (r == 5 and c == 1) else (40, 42, 50)
            if c in (1, 2) and r:
                d.text((xs[c + 2] - 10, yy + rh / 2), val, font=fnt, fill=col, anchor="rm")
            else:
                d.text((xs[c + 1] + 10, yy + rh / 2), val, font=fnt, fill=col, anchor="lm")
    for xx in xs:
        d.line((xx, gy, xx, y1), fill=(222, 224, 226))
    for r in range(0, 20):
        yy = gy + rh * r
        if yy < y1:
            d.line((x0, yy, x1, yy), fill=(222, 224, 226))
    d.rectangle((xs[2], gy + rh * 6, xs[3], gy + rh * 7), outline=(40, 140, 80), width=2)
    d.rectangle((xs[5] + 1, gy + rh, x1, y1), fill=(255, 255, 255))
    # little bar chart on its own panel
    d.rounded_rectangle((xs[5] + 16, gy + rh + 12, x1 - 16, gy + rh + 292), 6, fill=(255, 255, 255),
                        outline=(210, 214, 218))
    bx, by = xs[5] + 44, gy + rh + 66
    d.text((bx, by - 30), "Crows per day", font=UIB(14), fill=(40, 42, 50))
    vals = [1, 1, 2, 1, 18, 1]
    for i, v in enumerate(vals):
        h = v / 18 * 200
        d.rectangle((bx + i * 34, by + 210 - h, bx + i * 34 + 22, by + 210), fill=(52, 160, 96) if v < 10 else (220, 80, 70))
    d.line((bx - 6, by + 210, bx + 6 * 34, by + 210), fill=(150, 150, 150))
    for i, lab in enumerate("MTWTFF"):
        d.text((bx + i * 34 + 11, by + 222), lab, font=UI(12), fill=(110, 114, 120), anchor="mm")
    taskbar(img, ["folder", "globe", "sheet", "notes", "music"], 2, "6:12 PM", "12/9/2026")
    app_layers(img, "murder")
    return img


def scene_snow():
    img = wall_winter()
    client = window(img, (1360, 120, 1800, 420), "Weather", icon=(90, 160, 230), body=(250, 251, 254))
    d = ImageDraw.Draw(img)
    x0, y0 = client[0] + 28, client[1] + 24
    d.text((x0, y0), "Seattle, Washington", font=UIM(16), fill=(60, 64, 76))
    d.text((x0, y0 + 34), "-1\u00b0", font=font("Inter-Light.otf", 72), fill=(30, 34, 46))
    d.text((x0 + 120, y0 + 58), "Snow", font=UIB(22), fill=(40, 44, 56))
    d.text((x0 + 120, y0 + 90), "Feels like -5\u00b0  \u00b7  Wind 9 km/h", font=UI(14), fill=(100, 104, 116))
    for i, (day, t) in enumerate((("Thu", "-2\u00b0"), ("Fri", "0\u00b0"), ("Sat", "3\u00b0"), ("Sun", "5\u00b0"))):
        d.text((x0 + i * 98, y0 + 150), day, font=UIM(14), fill=(100, 104, 116))
        d.text((x0 + i * 98, y0 + 176), t, font=UIB(18), fill=(40, 44, 56))
    client = window(img, (140, 110, 980, 640), "winter list.txt - Notes", icon=(250, 214, 92), body=(252, 251, 247))
    x, y = client[0] + 40, client[1] + 36
    d.text((x, y), "Snow day", font=UIB(30), fill=(30, 30, 36))
    y += 60
    for line in ("[x] find the scraper", "[x] shovel the steps (most of them)", "[ ] buy more cocoa",
                 "[ ] work out why there's a snow angel on my taskbar", "[ ] stop feeding the raccoons"):
        d.text((x, y), line, font=UI(18), fill=(50, 52, 60))
        y += 38
    taskbar(img, ["folder", "globe", "notes", "music", "term"], 2, "9:41 AM", "12/9/2026")
    app_layers(img, "snow")
    return img


for name, fn in (("1-focus", scene_focus), ("2-dumpster-fire", scene_fire), ("3-commit-murder", scene_murder),
                 ("4-snow-day", scene_snow)):
    im = fn().convert("RGB")
    p = os.path.join(OUT, f"screenshot-{name}.png")
    im.save(p, optimize=True)
    print(p, im.size)

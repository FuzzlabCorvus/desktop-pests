"""Microsoft Store (MSIX) tile and logo images -> godot/msix/Assets/, painted from the same masters as the app.

    python tools/make_msix_assets.py

Square44x44Logo (taskbar, Start list) and StoreLogo are Jimothy's head on transparent; the 150x150 and 310x150
tiles show him on the app's dusk sky, the wide one with the can and the crow. Scale-200 versions are made too,
since Windows picks the sharpest one for the display."""
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_steam as MS  # noqa: E402

OUT = os.path.join(HERE, "..", "godot", "msix", "Assets")


def fit(img, w, h, pad=0.08):
    """img scaled to fit inside w x h with a margin, centred, on transparent."""
    k = min(w * (1 - 2 * pad) / img.width, h * (1 - 2 * pad) / img.height)
    s = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(s, ((w - s.width) // 2, (h - s.height) // 2))
    return out


def head(px):
    spr, _, _ = MS.sprite("jimothy", "idle_0", px)
    return spr.crop((spr.width * 0.42, 0, spr.width, spr.height * 0.62))     # his face end, facing right


def tile(w, h, wide):
    ground = int(h * 0.8)
    im = MS.backdrop(w, h, ground, taskbar=False, windows=(), stars=True, moon=(w * (0.93 if wide else 0.82), h * 0.2, h * 0.07), seed=5)
    unit = h / 52
    if wide:
        MS.place(im, "jimothy", "idle_0", w * 0.3, ground, unit, anchor="center")
        MS.can_with_crow(im, w * 0.68, ground, unit * 0.9)
    else:
        MS.place(im, "jimothy", "idle_0", w * 0.5, ground, unit * 1.25, anchor="center")
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    for scale in (100, 200):
        k = scale / 100
        sfx = f".scale-{scale}.png"
        fit(head(24), round(44 * k), round(44 * k), 0.02).save(os.path.join(OUT, "Square44x44Logo" + sfx))
        fit(head(24), round(50 * k), round(50 * k), 0.04).save(os.path.join(OUT, "StoreLogo" + sfx))
        tile(round(150 * k), round(150 * k), False).save(os.path.join(OUT, "Square150x150Logo" + sfx))
        tile(round(310 * k), round(150 * k), True).save(os.path.join(OUT, "Wide310x150Logo" + sfx))
    # the unplated taskbar icon (no tile colour behind it)
    for size in (16, 24, 32, 48, 256):
        fit(head(24), size, size, 0.02).save(os.path.join(OUT, f"Square44x44Logo.targetsize-{size}_altform-unplated.png"))
    print("wrote", len(os.listdir(OUT)), "images to", OUT)


if __name__ == "__main__":
    main()

"""The spider -> pets/spider/ (pixel frames + painted style), drawn from shapes like the snacks.

    python tools/make_spider.py            (needs Pillow and numpy)

A small, friendly house spider: a round fuzzy abdomen, a little head with two big eyes, eight jointed legs.
Frames are 40x32 logical pixels, feet on row 29 like everyone else. Besides the usual ground poses it has the
poses for climbing up a screen edge (head up, feet to the wall), walking along the top edge upside down, and
hanging from a thread or sitting in its web (head down). Those are the same spider drawn in a turned frame, so
it never has to be rotated in the app.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import render  # noqa: E402
from make_items import circle, ellipse, capsule, painted_outline  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "spider")
SCALES = [2, 3, 4]
LW, LH = 40, 32
GROUND = 29.6
CX, CY = 20.0, 16.0                 # what the turned poses turn around

BODY = (58, 44, 52)                 # warm near-black brown
BODY_HI = (104, 82, 88)
STRIPE = (196, 150, 104)            # a pale tan chevron on the abdomen
LEG = (40, 30, 36)
LEG_FAR = (78, 62, 68)
EYE = (250, 248, 240)
PUPIL = (24, 20, 26)


def shade(cov, col, x, y, cx, cy, r, amt=0.28):
    """Light from the top-left: brighter towards (cx-r/2, cy-r/2)."""
    d = np.hypot(x - (cx - r * 0.45), y - (cy - r * 0.5)) / max(r * 1.6, 1e-3)
    k = np.clip(1.18 - amt * d * 2, 0.75, 1.22)
    return np.asarray(col, float) * k[..., None], cov


st_pixel = [False]


def legs(x, y, pose, far):
    """Four legs on one side: (hip, knee, foot) for each, shifted by the walk phase. far: the other side's four,
    drawn lighter and a touch behind."""
    out = np.zeros(x.shape)
    hips = [(17.4, 22.4), (18.8, 22.8), (20.4, 23.0), (21.8, 22.6)]
    base_feet = [(7.4, GROUND), (12.8, GROUND), (26.4, GROUND), (32.6, GROUND)]
    knees_up = [(10.4, 14.2), (14.6, 13.2), (25.6, 13.4), (30.0, 14.6)]
    for i, ((hx, hy), (fx, fy), (kx, ky)) in enumerate(zip(hips, base_feet, knees_up)):
        ph = pose.get("phase", 0)
        lift = pose.get("lift", 0)
        step = math.sin(ph * math.pi / 2 + i * math.pi / 2 + (math.pi if far else 0))
        dx = step * 1.6
        up = max(0.0, step) * 1.4 + (lift if i == 0 and pose.get("wave") else 0)
        if pose.get("tuck"):
            fx, fy, kx, ky = hx + (fx - hx) * 0.45, GROUND - 0.4, hx + (kx - hx) * 0.55, ky + 4.0
        if pose.get("raise") and i == 0:
            fx, fy, kx, ky = 6.5, 12.0, 9.0, 13.0
        if pose.get("raise2") and i == 0:
            fx, fy, kx, ky = 7.5, 10.5, 10.5, 12.0
        if pose.get("type") is not None and i == 0:
            tap = pose["type"]
            fx, fy, kx, ky = 7.0, 21.5 + tap * 1.2, 10.0, 17.0
        if pose.get("splay"):
            fx, fy = hx + (fx - hx) * 1.1, fy - 4.0 + abs(i - 1.5)
        if far:
            hx, hy, kx, ky, fx, fy = hx + 1.0, hy - 0.6, kx + 1.2, ky - 0.6, fx + 1.4, fy - 0.2
        fx += dx
        fy -= up
        ky -= up * 0.6
        w = (0.5 if not far else 0.42) if not st_pixel[0] else 0.36
        out = np.maximum(out, capsule(x, y, hx, hy, kx, ky, w))
        out = np.maximum(out, capsule(x, y, kx, ky, fx, fy, w * 0.85))
    return out


def spider(x, y, st, pose):
    bob = pose.get("bob", 0)
    tuck = pose.get("tuck", False)
    st_pixel[0] = st == "pixel"
    ay = 19.4 + bob + (2.0 if tuck else 0)
    abdomen = ellipse(x, y, 24.2, ay, 5.4, 4.4)
    head = circle(x, y, 16.6, 21.4 + bob + (1.6 if tuck else 0), 3.5)
    stripe = abdomen * np.clip(1 - np.abs((y - ay + 0.6) + np.abs(x - 24.4) * 0.55 - 1.4) * 1.8, 0, 1) * (np.abs(x - 24.4) < 3.2) * (st != "pixel")
    fuzz = abdomen * (np.sin(x * 9.1 + y * 3.3) * np.sin(y * 8.3 - x * 2.1) > 0.6) * (st != "pixel")
    far = legs(x, y, pose, True)
    near = legs(x, y, pose, False)
    ey = 20.4 + bob + (1.6 if tuck else 0)
    eyes_open = not pose.get("closed")
    er = 1.8 if st == "pixel" else 1.35
    eye_l = circle(x, y, 13.9, ey, er)
    eye_r = circle(x, y, 16.6, ey - 0.4, er + 0.1)
    pup_l = circle(x, y, 13.6 + pose.get("look", 0), ey + 0.2, er * 0.5)
    pup_r = circle(x, y, 16.3 + pose.get("look", 0), ey - 0.2, er * 0.5)
    lid = np.clip(1 - np.abs(y - (ey + 0.2)) * 2.2, 0, 1) * ((np.abs(x - 13.9) < 1.3) | (np.abs(x - 16.6) < 1.4))
    layers = []
    if st == "pixel":       # pixel style: legs stay one pixel thin, so only the body gets the dark outline
        ring = np.clip(ellipse(x, y, 24.2, ay, 6.4, 5.4) + circle(x, y, 16.6, 21.4 + bob + (1.6 if tuck else 0), 4.5), 0, 1)
        layers.append((ring, (34, 28, 38), None))
    layers += [
        (far, LEG_FAR, None),
        (abdomen, BODY, (24.4, ay, 6.2)),
        (stripe * 0.9, STRIPE, None),
        (fuzz * 0.35, BODY_HI, None),
        (head, BODY, (16.6, 21.4, 3.5)),
        (near, LEG, None),
    ]
    if eyes_open:
        layers += [(eye_l, EYE, None), (eye_r, EYE, None), (pup_l, PUPIL, None), (pup_r, PUPIL, None),
                   (circle(x, y, 13.0, ey - 0.45, 0.28) * (st != "pixel"), EYE, None)]
    else:
        layers += [(lid * head, (200, 190, 180), None)]
    if pose.get("blush"):
        layers += [(circle(x, y, 18.6, 23.0 + bob, 0.8) * 0.8, (232, 120, 120), None)]
    rgb = np.zeros(x.shape + (3,))
    cov = np.zeros(x.shape)
    for c, col, sh in layers:
        if sh is not None:
            colour, _ = shade(c, col, x, y, *sh)
        else:
            colour = np.broadcast_to(np.asarray(col, float), x.shape + (3,))
        rgb = rgb * (1 - c[..., None]) + colour * c[..., None]
        cov = np.maximum(cov, c)
    return np.clip(rgb, 0, 255), cov


def upright(pose):
    return lambda x, y, st: spider(x, y, st, pose)


FRAMES = {
    "idle_0": upright({}), "idle_1": upright({"bob": 0.3, "phase": 0.3}), "idle_blink": upright({"closed": True}),
    "walk_0": upright({"phase": 0}), "walk_1": upright({"phase": 1, "bob": -0.3}), "walk_2": upright({"phase": 2}), "walk_3": upright({"phase": 3, "bob": -0.3}),
    "happy_0": upright({"bob": -1.4, "splay": True, "blush": True}), "happy_1": upright({"bob": 0.2, "blush": True}),
    "alert_0": upright({"raise": True, "bob": -0.5}), "stand_0": upright({"raise2": True, "look": -0.3}),
    "hold_0": upright({"splay": True}), "hold_1": upright({"splay": True, "phase": 1}),
    "dangle_0": upright({"splay": True, "bob": -0.4}), "dangle_1": upright({"splay": True, "phase": 2}),
    "sleep_0": upright({"tuck": True, "closed": True}), "sleep_1": upright({"tuck": True, "closed": True, "bob": 0.3}),
    "type_0": upright({"type": 0}), "type_1": upright({"type": 1}),
    "dead_0": upright({"tuck": True, "closed": True, "bob": 1.0}),
}
# turned poses: (upright pose, quarter turns clockwise, where it sits in the frame)
TURNED = {}
for i in range(4):
    TURNED[f"climb_{i}"] = ({"phase": i}, 1, "left")        # feet to a wall on its left, head up (_l: a wall on its right)
    TURNED[f"ceiling_{i}"] = ({"phase": i}, 2, "top")       # feet up against the top edge
for i in range(2):
    TURNED[f"hang_{i}"] = ({"splay": i == 1, "phase": i}, 3, "hang")      # head down, back to the thread

ANIMS = {
    "idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
    "walk": {"fps": 10, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 16, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "happy": {"fps": 5, "frames": ["happy_0", "happy_1"]},
    "alert": {"fps": 1, "frames": ["alert_0"]},
    "stand": {"fps": 1, "frames": ["stand_0"]},
    "hold": {"fps": 3, "frames": ["hold_0", "hold_1"]},
    "dangle": {"fps": 4, "frames": ["dangle_0", "dangle_1"]},
    "sleep": {"fps": 1, "frames": ["sleep_0", "sleep_1"]},
    "type": {"fps": 6, "frames": ["type_0", "type_1"]},
    "dead": {"fps": 1, "frames": ["dead_0"]},
    "climb": {"fps": 10, "frames": [f"climb_{i}" for i in range(4)]},
    "ceiling": {"fps": 10, "frames": [f"ceiling_{i}" for i in range(4)]},
    "hang": {"fps": 2, "frames": ["hang_0", "hang_0", "hang_1"]},
    "spin": {"fps": 6, "frames": ["hang_0", "hang_1"]},
}

META = dict(
    name="Spider", kind="ground", spook="hide", can="none", nocturnal=True, climber=True,
    grab=[0.55, 0.5], top_row=13, peek_cols=14, speeds={"walk": 45, "run": 160, "climb": 90},
    typing={"frames": ["type_1", "type_0"], "laptop": [7, 29]},
    lines={
        "hello": ["*tippy-taps in*", "hi. eight legs, zero bad intentions", "a spider! (the friendly kind)"],
        "pet": ["*happy leg wiggle*", "♥", "eight legs of joy", "hehe that tickles"],
        "spook": ["!"], "grabbed": ["put me down please", "I have SO many legs to flail", "wheee"],
        "land": ["*boing*", "eight-point landing", "ok"], "wake": ["...mm", "*stretches all eight legs*"],
        "back": ["*peeks from a corner*", "still here", "did you miss me?"], "bye": ["*scuttles off*"],
        "water": ["spider says: drink some water. I'll guard the corner.", "hydration check!"],
        "move": ["stretch time! count your legs. I'll wait.", "get up and scuttle around a bit"],
        "web": ["building a little home up here", "*spin spin spin*", "nice corner. mine now", "don't mind me, just decorating"],
        "web_done": ["there. cozy.", "finished! what do you think?", "*admires web*"],
        "descend": ["coming down!", "*rappels*", "hi from up here"],
        "fire": ["warm!"],
    },
    animations=ANIMS, frame_size=[LW, LH],
)


def frame(name, style, scale):
    k = 1 if style == "pixel" else scale
    if name in TURNED:
        pose, quarters, where = TURNED[name]
        up = render(upright(pose), LW, LH, style, scale)
        up = up if style == "pixel" else painted_outline(up, k)
        im = up.rotate(-90 * quarters, expand=True)
        box = im.getbbox()
        im = im.crop(box)
        out = Image.new("RGBA", (LW * k, LH * k), (0, 0, 0, 0))
        if where == "left":
            out.alpha_composite(im, (0, (out.height - im.height) // 2))
        elif where == "top":
            out.alpha_composite(im, ((out.width - im.width) // 2, 0))
        else:                                   # hang: centred, the abdomen's end at the top
            out.alpha_composite(im, ((out.width - im.width) // 2, 0))
        return out
    im = render(FRAMES[name], LW, LH, style, scale)
    return im if style == "pixel" else painted_outline(im, k)


def main():
    os.makedirs(os.path.join(ROOT, "frames"), exist_ok=True)
    for name in list(FRAMES) + list(TURNED):
        im = frame(name, "pixel", 1)
        im.save(os.path.join(ROOT, "frames", f"{name}_r.png"))
        im.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(ROOT, "frames", f"{name}_l.png"))
        for sc in SCALES:
            d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
            os.makedirs(d, exist_ok=True)
            pim = frame(name, "painted", sc)
            pim.save(os.path.join(d, f"{name}_r.png"), optimize=True)
            pim.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, f"{name}_l.png"), optimize=True)
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(META, f, indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES}, f, indent=2)
    print(f"wrote {len(FRAMES) + len(TURNED)} spider frames")


if __name__ == "__main__":
    main()

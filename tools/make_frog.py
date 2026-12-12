"""The DJ frog -> pets/frog/ (pixel frames + painted style), drawn from shapes like the snacks.

    python tools/make_frog.py            (needs Pillow and numpy)

A round little frog who never takes its headphones off. Besides the usual poses it has a groove loop (bobbing
on the beat; the app sets its speed from the music's tempo) and four frames behind a tiny turntable for its
special, Drop the beat. 40x32 frames, feet on row 29, facing right.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import render  # noqa: E402
from make_items import circle, ellipse, capsule, poly, painted_outline  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "frog")
SCALES = [2, 3, 4]
LW, LH = 40, 32

SKIN = (104, 170, 84)
SKIN_DK = (70, 128, 66)
BELLY = (226, 222, 160)
SPOT = (78, 138, 70)
EYE = (250, 248, 236)
PUPIL = (26, 24, 30)
BAND = (46, 42, 54)
CUP = (232, 96, 120)            # hot pink ear cups
CUP_HI = (250, 160, 176)
MOUTH = (60, 40, 50)
BLUSH = (236, 128, 120)
DECK = (54, 52, 62)
DECK_TOP = (92, 90, 104)
VINYL = (24, 22, 28)
LABEL = (240, 186, 70)


def shaded(col, x, y, cx, cy, r, amt=0.26):
    d = np.hypot(x - (cx - r * 0.4), y - (cy - r * 0.55)) / max(r * 1.6, 1e-3)
    k = np.clip(1.16 - amt * d * 2, 0.74, 1.2)
    return np.asarray(col, float) * k[..., None]


def frog(x, y, st, pose):
    lift = pose.get("lift", 0.0)          # hop height
    sq = pose.get("squash", 0.0)          # + squashes down (bob / landing), - stretches up
    blink = pose.get("closed", False)
    look = pose.get("look", 0.0)
    by = 22.4 + sq * 0.8 - lift
    rx, ry = 10.2 + sq * 0.7, 7.0 - sq * 0.8
    feet_y = 28.6 - lift * (0.6 if pose.get("legs_out") else 1)
    layers = []
    # back legs (haunches) and feet
    if pose.get("legs_out"):                                   # mid-hop or dangling: legs hang down
        layers += [(capsule(x, y, 13.5, by + 3, 11.5, by + 9, 1.6), SKIN_DK, None),
                   (capsule(x, y, 26.5, by + 3, 28.5, by + 9, 1.6), SKIN_DK, None),
                   (ellipse(x, y, 11.0, by + 9.6, 2.6, 1.0), SKIN_DK, None),
                   (ellipse(x, y, 29.0, by + 9.6, 2.6, 1.0), SKIN_DK, None)]
    elif not pose.get("tuck"):
        layers += [(ellipse(x, y, 11.6, by + 3.6, 4.0, 3.2), SKIN_DK, None),
                   (ellipse(x, y, 29.0, by + 3.6, 4.0, 3.2), SKIN_DK, None),
                   (ellipse(x, y, 9.6, feet_y + 0.4, 3.4, 1.1), SKIN_DK, None),
                   (ellipse(x, y, 31.0, feet_y + 0.4, 3.4, 1.1), SKIN_DK, None)]
    body = ellipse(x, y, 20.4, by, rx, ry)
    layers.append((body, None, ("body", 20.4, by, rx)))
    spots = body * (circle(x, y, 13.2, by - 1.5, 1.3) + circle(x, y, 27.6, by + 0.5, 1.1) + circle(x, y, 15.6, by + 2.4, 0.9)) * (st != "pixel")
    layers.append((np.clip(spots, 0, 1) * 0.7, SPOT, None))
    belly = ellipse(x, y, 21.2, by + 2.6, 6.2, 3.8) * body
    layers.append((belly, BELLY, None))
    # front feet / arms
    arm = pose.get("arm")
    if arm is not None:                                        # a hand up: waving, or on the record
        ax, ay = arm
        layers.append((capsule(x, y, 25.5, by + 1.5, ax, ay, 1.3), SKIN, None))
        layers.append((circle(x, y, ax, ay, 1.6), SKIN, None))
    else:
        layers.append((ellipse(x, y, 24.6, feet_y + 0.2, 2.2, 1.1), SKIN, None))
    layers.append((ellipse(x, y, 17.0, feet_y + 0.2, 2.2, 1.1), SKIN_DK if arm is None else SKIN, None))
    # eye bumps on top of the head
    ey = by - ry + 0.8 - pose.get("eyes_up", 0)
    for ex in (16.4, 25.0):
        layers.append((circle(x, y, ex, ey, 3.3), None, ("body", ex, ey, 3.3)))
    for ex in (16.4, 25.0):
        if blink:
            lid = np.clip(1 - np.abs(y - (ey + 0.3)) * 2.4, 0, 1) * (np.abs(x - ex) < 1.9)
            layers.append((lid * circle(x, y, ex, ey, 3.0), MOUTH, None))
        else:
            layers.append((circle(x, y, ex + 0.2, ey + 0.1, 2.3), EYE, None))
            layers.append((circle(x, y, ex + 0.8 + look, ey + 0.3, 1.15 if st == "pixel" else 1.0), PUPIL, None))
            if st != "pixel":
                layers.append((circle(x, y, ex - 0.4, ey - 0.7, 0.45), EYE, None))
    # headphones: band over the eye bumps, cups at the sides of the head
    band_y = ey - 3.6
    band = np.clip(1 - np.abs(np.hypot((x - 20.7) / 11.0, (y - (band_y + 6.5)) / 9.2) - 1) * 9.0, 0, 1) * (y < band_y + 5.5)
    layers.append((band * 0.95, BAND, None))
    for cx in (9.6, 31.8):
        layers.append((ellipse(x, y, cx, ey + 2.6, 2.4, 3.2), CUP, None))
        if st != "pixel":
            layers.append((ellipse(x, y, cx - 0.5, ey + 1.6, 0.9, 1.4) * 0.8, CUP_HI, None))
    # mouth and cheeks
    m = pose.get("mouth", "smile")
    mx, my = 21.4, by - 1.2
    if m == "open":
        layers.append((ellipse(x, y, mx, my + 0.6, 2.4, 1.4), MOUTH, None))
    elif m == "o":
        layers.append((circle(x, y, mx, my + 0.6, 1.0), MOUTH, None))
    else:
        arc = np.clip(1 - np.abs(np.hypot((x - mx) / 4.2, (y - (my - 1.8)) / 2.6) - 1) * 6, 0, 1) * (y > my - 0.6)
        layers.append((arc, MOUTH, None))
    if pose.get("blush", True) and st != "pixel":
        layers += [(circle(x, y, 15.2, by - 0.6, 1.2) * 0.55, BLUSH, None), (circle(x, y, 27.4, by - 0.6, 1.2) * 0.55, BLUSH, None)]
    if pose.get("notes"):
        n = pose["notes"]
        layers.append((np.clip(circle(x, y, 34.5, 11.0 - n, 1.2) + capsule(x, y, 35.6, 11.1 - n, 35.6, 6.9 - n, 0.35), 0, 1), PUPIL, None))
    # the turntable in front
    if pose.get("deck") is not None:
        k = pose["deck"]
        top = 23.4
        layers.append((poly(x, y, [(4, top), (36, top), (36, 31.2), (4, 31.2)]), DECK, None))
        layers.append((poly(x, y, [(4, top), (36, top), (36, top + 1.6), (4, top + 1.6)]), DECK_TOP, None))
        layers.append((ellipse(x, y, 13.5, top + 0.2, 7.2, 2.3), VINYL, None))
        layers.append((ellipse(x, y, 13.5, top + 0.2, 2.0, 0.7), LABEL, None))
        ang = k * np.pi / 2
        gx, gy = 13.5 + np.cos(ang) * 4.8, top + 0.2 + np.sin(ang) * 1.5
        layers.append((ellipse(x, y, gx, gy, 1.2, 0.45) * 0.8, DECK_TOP, None))           # the glint going round
        for i, kx in enumerate((26, 29.5, 33)):                                               # faders and knobs
            layers.append((circle(x, y, kx, top + 3.8, 0.9), LABEL if i == k % 3 else DECK_TOP, None))
        layers.append((capsule(x, y, 26, top + 6.2, 33, top + 6.2, 0.35), DECK_TOP, None))
        if arm is not None:                                                                    # the hand back on top
            ax, ay = arm
            layers.append((circle(x, y, ax, ay, 1.6), SKIN, None))
    rgb = np.zeros(x.shape + (3,))
    cov = np.zeros(x.shape)
    for c, col, sh in layers:
        if sh is not None:
            _, cx, cy, r = sh
            colour = shaded(SKIN, x, y, cx, cy, r)
        else:
            colour = np.broadcast_to(np.asarray(col, float), x.shape + (3,))
        rgb = rgb * (1 - c[..., None]) + colour * c[..., None]
        cov = np.maximum(cov, c)
    return np.clip(rgb, 0, 255), cov


def F(**pose):
    return lambda x, y, st: frog(x, y, st, pose)


FRAMES = {
    "idle_0": F(), "idle_1": F(squash=0.4), "idle_blink": F(closed=True),
    "walk_0": F(squash=1.2), "walk_1": F(squash=-1.0, lift=3.0, legs_out=True), "walk_2": F(squash=-0.4, lift=4.5, legs_out=True), "walk_3": F(squash=0.9, lift=0.5),
    "groove_0": F(look=0.3), "groove_1": F(squash=1.3, closed=True, mouth="open", notes=0), "groove_2": F(look=-0.3, eyes_up=0.4), "groove_3": F(squash=1.3, mouth="open", notes=2),
    "happy_0": F(squash=-1.2, lift=2.5, legs_out=True, mouth="open", arm=(30.5, 12.5)), "happy_1": F(squash=0.6, mouth="open"),
    "alert_0": F(squash=-1.4, eyes_up=1.2, mouth="o"), "stand_0": F(squash=-0.6, arm=(30, 13), mouth="smile"),
    "hold_0": F(arm=(30, 14.5)), "hold_1": F(arm=(30.5, 12.5), mouth="open"),
    "dangle_0": F(squash=-1.6, legs_out=True, lift=1.5, mouth="o"), "dangle_1": F(squash=-1.8, legs_out=True, lift=2.0, mouth="o", look=0.4),
    "sleep_0": F(squash=1.6, closed=True, tuck=True, mouth="smile"), "sleep_1": F(squash=1.9, closed=True, tuck=True, mouth="o"),
    "type_0": F(arm=(29.5, 24.5)), "type_1": F(arm=(29.5, 23.0), squash=0.3),
    "dead_0": F(squash=2.2, closed=True, tuck=True, mouth="o", blush=False),
    "dj_0": F(deck=0, arm=(16.5, 22.8), mouth="smile"), "dj_1": F(deck=1, arm=(13.0, 23.2), squash=1.0, closed=True, mouth="open", notes=0),
    "dj_2": F(deck=2, arm=(16.5, 22.8), look=0.3), "dj_3": F(deck=3, arm=(12.5, 23.6), squash=1.0, mouth="open", notes=2),
}

ANIMS = {
    "idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
    "walk": {"fps": 7, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 11, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "groove": {"fps": 4, "frames": ["groove_0", "groove_1", "groove_2", "groove_3"]},
    "dj": {"fps": 4, "frames": ["dj_0", "dj_1", "dj_2", "dj_3"]},
    "happy": {"fps": 5, "frames": ["happy_0", "happy_1"]},
    "alert": {"fps": 1, "frames": ["alert_0"]},
    "stand": {"fps": 1, "frames": ["stand_0"]},
    "hold": {"fps": 3, "frames": ["hold_0", "hold_1"]},
    "dangle": {"fps": 4, "frames": ["dangle_0", "dangle_1"]},
    "sleep": {"fps": 1, "frames": ["sleep_0", "sleep_1"]},
    "type": {"fps": 6, "frames": ["type_0", "type_1"]},
    "dead": {"fps": 1, "frames": ["dead_0"]},
}

META = dict(
    name="DJ Frog", kind="ground", spook="hide", can="none", nocturnal=True, grooves=True,
    grab=[0.5, 0.3], top_row=9, peek_cols=14, speeds={"walk": 70, "run": 190},
    typing={"frames": ["type_1", "type_0"], "laptop": [33, 29]},
    lines={
        "hello": ["yo! is this thing on?", "*taps headphones* we're live", "DJ Frog in the house"],
        "pet": ["*bobs happily*", "♥", "ribbit (affectionate)", "you've got good taste"],
        "spook": ["!", "record scratch!"], "grabbed": ["careful with the headphones!", "whoa whoa, mind the cans", "*dangles to the beat*"],
        "land": ["*splat*", "nailed it", "ribbit."], "wake": ["...mm, one more track", "*adjusts headphones*"],
        "back": ["*hops back in*", "did I miss the drop?"], "bye": ["peace out", "*hops off*"],
        "water": ["frog tip: hydrate. I'm basically 90% water.", "water break! trust the frog"],
        "move": ["stretch it out! hop around a bit", "get up and dance a little"],
        "groove": ["this one slaps", "*nods to the beat*", "oh this part's nice", "vibing", "turn it up (a little)"],
        "quiet": ["it's quiet... *hums*", "*beatboxes softly*", "boots and cats and boots and cats"],
        "drop": ["let's DROP the BEAT", "this one's for the trash can", "hands up, pests!", "*wikka wikka*"],
        "fire": ["hot track! no wait, actual fire"],
    },
    animations=ANIMS, frame_size=[LW, LH],
)


def frame(name, style, scale):
    im = render(FRAMES[name], LW, LH, style, scale)
    return painted_outline(im, 1 if style == "pixel" else scale)


def main():
    os.makedirs(os.path.join(ROOT, "frames"), exist_ok=True)
    for name in FRAMES:
        im = frame(name, "pixel", 1)
        im.save(os.path.join(ROOT, "frames", f"{name}_r.png"))
        im.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(ROOT, "frames", f"{name}_l.png"))
        for sc in SCALES:
            d = os.path.join(ROOT, "styles", "painted", "frames", str(sc))
            os.makedirs(d, exist_ok=True)
            pim = frame(name, "painted", sc)
            pim.save(os.path.join(d, f"{name}_r.png"))
            pim.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, f"{name}_l.png"))
    with open(os.path.join(ROOT, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(META, f, indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, "styles", "painted", "style.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Painted", "smooth": True, "scales": SCALES}, f, indent=2)
    print(f"wrote {len(FRAMES)} frog frames")


if __name__ == "__main__":
    main()

"""The DJ dog -> pets/dog/ (pixel frames + painted style), drawn from shapes like the snacks.

    python tools/make_dog.py            (needs Pillow and numpy)

A scruffy little stray in a bandana who never takes its headphones off. Besides the usual poses it has a groove
loop (bobbing on the beat; the app sets its speed from the music's tempo) and four frames behind a tiny
turntable for its special, Drop the beat. 40x32 frames, feet on row 29, facing right.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_weather import render  # noqa: E402
from make_items import circle, ellipse, capsule, poly, painted_outline  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets", "dog")
SCALES = [2, 3, 4]
LW, LH = 40, 32
GROUND = 29.4

FUR = (196, 150, 100)
FUR_DK = (146, 104, 70)
PATCH = (112, 78, 56)
BELLY = (236, 216, 180)
NOSE = (40, 30, 34)
EYE = (34, 26, 30)
GLINT = (250, 246, 236)
TONGUE = (232, 112, 120)
BANDANA = (52, 150, 150)
BAND = (46, 42, 54)
CUP = (232, 96, 120)
CUP_HI = (250, 160, 176)
NOTE = (40, 34, 44)
DECK = (54, 52, 62)
DECK_TOP = (92, 90, 104)
VINYL = (24, 22, 28)
LABEL = (240, 186, 70)


def shaded(col, x, y, cx, cy, r, amt=0.24):
    d = np.hypot(x - (cx - r * 0.4), y - (cy - r * 0.6)) / max(r * 1.6, 1e-3)
    k = np.clip(1.15 - amt * d * 2, 0.76, 1.18)
    return np.asarray(col, float) * k[..., None]


def dog(x, y, st, pose):
    bob = pose.get("bob", 0.0)            # + lower (a bob on the beat), - higher
    lift = pose.get("lift", 0.0)          # off the ground (dangling, jumping)
    head_dy = pose.get("head", 0.0)       # the head alone: + down, - up
    phase = pose.get("phase")             # walk cycle 0..3, or None standing
    wag = pose.get("wag", 0.0)
    closed = pose.get("closed", False)
    by = 20.6 + bob - lift
    hx, hy = 28.6, 14.2 + bob * 0.6 + head_dy - lift
    if pose.get("curl"):
        by, hx, hy = 22.6, 27.4, 20.4
    L = []
    # tail
    tb = (10.6, by - 2.0)
    tip = (6.6 - wag * 0.6, by - 7.0 + abs(wag) * 0.8) if not pose.get("curl") else (9.0, by + 2.0)
    L.append((capsule(x, y, tb[0], tb[1], tip[0], tip[1], 1.25), FUR_DK, None))
    L.append((circle(x, y, tip[0], tip[1], 1.4), FUR, None))
    # legs: far pair first (darker), near pair after the body
    legs_far, legs_near = [], []
    if not pose.get("curl"):
        for i, lx in enumerate((12.8, 23.4)):
            for near, dx in ((False, 1.6), (True, 0.0)):
                swing = 0.0
                if phase is not None:
                    swing = [1.6, 0.4, -1.6, -0.4][(phase + i * 2 + (0 if near else 1)) % 4]
                top = (lx + dx, by + 2.4)
                foot_y = GROUND - lift + (2.0 if pose.get("dangle") else 0) - (0.6 if (phase is not None and swing > 0.5) else 0)
                foot = (lx + dx + swing, foot_y)
                if pose.get("paw") is not None and near and i == 1:
                    foot = pose["paw"]
                seg = capsule(x, y, top[0], top[1], foot[0], foot[1], 1.35)
                pawc = ellipse(x, y, foot[0] + 0.5, foot[1] - 0.2, 1.6, 0.9)
                (legs_near if near else legs_far).append(np.clip(seg + pawc, 0, 1))
    for c in legs_far:
        L.append((c, FUR_DK, None))
    # body
    body = ellipse(x, y, 18.4, by, 9.4, 5.6)
    L.append((body, None, ("fur", 18.4, by, 9.4)))
    L.append((body * ellipse(x, y, 15.2, by - 2.4, 4.0, 2.6) * 0.9, PATCH, None))                  # a patch on its back
    L.append((body * ellipse(x, y, 21.0, by + 3.0, 6.0, 2.4) * 0.9, BELLY, None))
    if st != "pixel":                                                                                 # scruffy tufts along the back
        tufts = sum(poly(x, y, [(tx - 1.0, by - 5.0), (tx + 0.2, by - 7.0), (tx + 1.0, by - 4.8)]) for tx in (14.0, 17.4, 20.8))
        L.append((np.clip(tufts, 0, 1) * 0.9, FUR, None))
    for c in legs_near:
        L.append((c, FUR, None))
    # bandana at the neck
    nx, ny = (hx + 18.4) / 2 + 2.2, (hy + by) / 2 + 1.2
    L.append((capsule(x, y, nx - 1.6, ny - 2.0, nx + 1.2, ny + 1.4, 1.5), BANDANA, None))
    L.append((poly(x, y, [(nx - 0.6, ny + 0.6), (nx + 2.6, ny + 1.0), (nx + 0.8, ny + 3.6)]), BANDANA, None))
    # head
    head = circle(x, y, hx, hy, 5.0)
    L.append((head, None, ("fur", hx, hy, 5.0)))
    sx, sy = hx + 4.4, hy + 1.8
    L.append((ellipse(x, y, sx, sy, 3.2, 2.2), BELLY, None))
    L.append((circle(x, y, sx + 2.8, sy - 0.9, 1.1), NOSE, None))
    m = pose.get("mouth", "smile")
    if m == "open":
        L.append((ellipse(x, y, sx + 0.6, sy + 2.0, 1.4, 1.5), TONGUE, None))
    elif m == "o":
        L.append((circle(x, y, sx + 1.2, sy + 1.4, 0.7), NOSE, None))
    else:
        arc = np.clip(1 - np.abs(np.hypot((x - (sx + 0.6)) / 2.0, (y - (sy - 0.2)) / 1.6) - 1) * 5, 0, 1) * (y > sy + 0.6)
        L.append((arc * 0.9, NOSE, None))
    ex, ey = hx + 1.8, hy - 1.4 - pose.get("brows", 0)
    if closed:
        lid = np.clip(1 - np.abs(y - (ey + 0.3)) * 2.6, 0, 1) * (np.abs(x - ex) < 1.4)
        L.append((lid, EYE, None))
    else:
        L.append((circle(x, y, ex, ey, 1.25 if st == "pixel" else 1.15), EYE, None))
        if st != "pixel":
            L.append((circle(x, y, ex - 0.35, ey - 0.45, 0.4), GLINT, None))
    # headphones: the band over the top of the head, one cup over the (floppy) ear
    ring = np.hypot(x - hx, y - hy)
    band = np.clip(1 - np.abs(ring - 5.9) * 1.3, 0, 1) * (y < hy - 0.6) * (x > hx - 5.2)
    L.append((band, BAND, None))
    ear_up = pose.get("ear_up", 0)
    cx, cy = hx - 2.2, hy + 0.4 - ear_up
    L.append((capsule(x, y, cx, cy + 1.2, cx - 1.2, cy + 5.4 - ear_up * 2, 1.4), PATCH, None))      # the floppy ear under the cup
    L.append((ellipse(x, y, cx, cy, 2.4, 3.0), CUP, None))
    if st != "pixel":
        L.append((ellipse(x, y, cx - 0.6, cy - 1.0, 0.8, 1.2) * 0.8, CUP_HI, None))
    if pose.get("notes") is not None:
        n = pose["notes"]
        L.append((np.clip(circle(x, y, 36.0, 9.0 - n, 1.1) + capsule(x, y, 37.0, 9.1 - n, 37.0, 5.0 - n, 0.33), 0, 1), NOTE, None))
    # the turntable in front
    if pose.get("deck") is not None:
        k = pose["deck"]
        top = 22.6
        L.append((poly(x, y, [(2, top), (34, top), (34, 31.2), (2, 31.2)]), DECK, None))
        L.append((poly(x, y, [(2, top), (34, top), (34, top + 1.6), (2, top + 1.6)]), DECK_TOP, None))
        L.append((ellipse(x, y, 22.0, top + 0.2, 7.0, 2.2), VINYL, None))
        L.append((ellipse(x, y, 22.0, top + 0.2, 2.0, 0.7), LABEL, None))
        ang = k * np.pi / 2
        L.append((ellipse(x, y, 22.0 + np.cos(ang) * 4.6, top + 0.2 + np.sin(ang) * 1.4, 1.2, 0.45) * 0.8, DECK_TOP, None))
        for i, kx in enumerate((5.5, 9.0, 12.5)):
            L.append((circle(x, y, kx, top + 3.8, 0.9), LABEL if i == k % 3 else DECK_TOP, None))
        L.append((capsule(x, y, 5.5, top + 6.2, 12.5, top + 6.2, 0.35), DECK_TOP, None))
        px, py = pose.get("deck_paw", (24.0, top))
        L.append((ellipse(x, y, px, py, 1.8, 1.1), FUR, None))                                       # a paw on the record
    rgb = np.zeros(x.shape + (3,))
    cov = np.zeros(x.shape)
    for c, col, sh in L:
        if sh is not None:
            _, cx_, cy_, r = sh
            colour = shaded(FUR, x, y, cx_, cy_, r)
        else:
            colour = np.broadcast_to(np.asarray(col, float), x.shape + (3,))
        rgb = rgb * (1 - c[..., None]) + colour * c[..., None]
        cov = np.maximum(cov, c)
    return np.clip(rgb, 0, 255), cov


def F(**pose):
    return lambda x, y, st: dog(x, y, st, pose)


FRAMES = {
    "idle_0": F(), "idle_1": F(bob=0.3, wag=1), "idle_blink": F(closed=True),
    "walk_0": F(phase=0, wag=1), "walk_1": F(phase=1, bob=-0.3, wag=-1), "walk_2": F(phase=2, wag=1), "walk_3": F(phase=3, bob=-0.3, wag=-1),
    "groove_0": F(wag=2, head=-0.3), "groove_1": F(bob=0.8, head=1.4, closed=True, mouth="open", wag=-2, notes=0),
    "groove_2": F(wag=2, head=-0.3, brows=0.2), "groove_3": F(bob=0.8, head=1.4, mouth="open", wag=-2, notes=2),
    "happy_0": F(lift=2.2, mouth="open", wag=2, ear_up=0.8, phase=1), "happy_1": F(mouth="open", wag=-2),
    "alert_0": F(head=-1.2, ear_up=1.0, mouth="o", brows=0.4), "stand_0": F(head=-0.6, wag=0.5),
    "hold_0": F(mouth="smile", wag=1), "hold_1": F(mouth="open", wag=-1),
    "dangle_0": F(lift=1.6, dangle=True, mouth="o", ear_up=0.6), "dangle_1": F(lift=2.0, dangle=True, mouth="o", wag=1),
    "sleep_0": F(curl=True, closed=True), "sleep_1": F(curl=True, closed=True, bob=0.3),
    "type_0": F(paw=(33.0, 25.4)), "type_1": F(paw=(32.6, 24.0), bob=0.3),
    "dead_0": F(curl=True, closed=True, mouth="o"),
    "dj_0": F(deck=0, deck_paw=(25.0, 22.4), wag=2), "dj_1": F(deck=1, deck_paw=(21.0, 22.8), bob=0.8, head=1.2, closed=True, mouth="open", notes=0, wag=-2),
    "dj_2": F(deck=2, deck_paw=(25.0, 22.4), wag=2), "dj_3": F(deck=3, deck_paw=(20.4, 23.0), bob=0.8, head=1.2, mouth="open", notes=2, wag=-2),
}

ANIMS = {
    "idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
    "walk": {"fps": 9, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 14, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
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
    name="DJ Scruffy", kind="ground", spook="hide", can="none", nocturnal=True, grooves=True,
    grab=[0.45, 0.3], top_row=7, peek_cols=14, speeds={"walk": 80, "run": 220},
    typing={"frames": ["type_1", "type_0"], "laptop": [35, 29]},
    lines={
        "hello": ["yo! is this thing on?", "*taps headphones* we're live", "DJ Scruffy in the house"],
        "pet": ["*tail goes wild*", "♥", "good human. GOOD human.", "*leans into it*"],
        "spook": ["!", "record scratch!"], "grabbed": ["careful with the headphones!", "whoa whoa, mind the cans", "*paddles in the air*"],
        "land": ["*thump*", "nailed it", "woof."], "wake": ["...mm, one more track", "*big stretch*", "*adjusts headphones*"],
        "back": ["*trots back in*", "did I miss the drop?"], "bye": ["peace out", "*trots off*"],
        "dig": ["*sniff sniff*", "ooh, leftovers", "a bone! (it's a fork)"],
        "water": ["*laps loudly* your turn. water!", "hydration break! trust the dog"],
        "move": ["walkies! stretch your legs", "get up and dance a little"],
        "groove": ["this one slaps", "*nods to the beat*", "oh this part's nice", "vibing", "*tail keeps time*"],
        "quiet": ["it's quiet... *hums*", "*beatboxes softly*", "boots and cats and boots and cats"],
        "drop": ["let's DROP the BEAT", "this one's for the trash can", "paws up, pests!", "*wikka wikka*"],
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
    print(f"wrote {len(FRAMES)} dog frames")


if __name__ == "__main__":
    main()

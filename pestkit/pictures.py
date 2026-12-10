"""Pets made from a single picture.

Pick any PNG (a drawing, a sticker, your own pixel art) and it becomes a pest: the picture is cut out, sized like
the other pests, and given idle, walk, run, hop, sleep, startle and drag animations by squashing, stretching,
tilting and bobbing it. Birds also get flying and pecking. Everything here is plain Python + Tkinter (PNGs are
read with Tk and written with zlib), so it works in the packaged app with no extra libraries.

Small pictures (64 px or less) are treated as pixel art: kept crisp, one picture pixel per pest pixel, and zoomed
by the app like the built-in pixel pests. Bigger pictures are resampled smoothly at every size the app uses.
"""

import json
import math
import os
import re
import struct
import time
import tkinter as tk
import zlib
from tkinter import filedialog, messagebox

from .core import log_error, user_pets_dir
from .theme import Pill, Segmented, Toggle, card, center, dialog, entry, label, round_rect

SCALES = [2, 3, 4]
OUTLINE = (34, 28, 38)
PIXEL_ART_MAX = 64            # pictures this small (after trimming) stay pixel art
TARGET_H = 26                 # logical height of a smooth picture pet (the raccoons are about 25)
MAX_W = 46
READ_MAX = 512                # bigger pictures are shrunk to this first (the pest is at most ~180 px anyway)
LINES = {
    "hello": ["hi!", "*happy noises*", "hello hello", "I live here now"],
    "pet": ["♥", "hehe", "*wiggle*", "again!"],
    "spook": ["!", "eep"], "grabbed": ["whoa!", "put me down!", "wheee"], "land": ["oof"],
    "wake": ["...five more minutes", "*yawn*"], "back": ["is it safe?", "*peeks*"], "bye": ["bye bye!"],
    "water": ["drink some water! I'll wait.", "hydration check!"], "move": ["stretch break! up you get"],
}


# ---------------------------------------------------------------- reading and writing pictures

def read_rgba(root, path):
    """-> (w, h, [r, g, b, a, ...] floats). Alpha is recovered exactly by drawing the picture on black and on
    white and comparing the two."""
    src = tk.PhotoImage(master=root, file=path)
    w, h = src.width(), src.height()
    k = max(1, math.ceil(max(w, h) / READ_MAX))
    if k > 1:
        src = src.subsample(k)
        w, h = src.width(), src.height()
    layers = []
    for colour in ("#000000", "#ffffff"):
        img = tk.PhotoImage(master=root, width=w, height=h)
        img.put(colour, to=(0, 0, w, h))
        img.tk.call(img, "copy", src)
        rows = root.tk.splitlist(img.tk.call(img, "data"))
        layers.append([root.tk.splitlist(r) for r in rows])
    out = []
    for y in range(h):
        rb, rw = layers[0][y], layers[1][y]
        for x in range(w):
            b, wh = rb[x], rw[x]
            br, bg, bb = int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16)
            wr = int(wh[1:3], 16)
            a = max(0.0, min(255.0, 255.0 - (wr - br)))
            if a > 0:
                f = 255.0 / a
                out += [min(255.0, br * f), min(255.0, bg * f), min(255.0, bb * f), a]
            else:
                out += [0.0, 0.0, 0.0, 0.0]
    return w, h, out


def write_png(path, w, h, px):
    """px: flat RGBA ints 0-255."""
    data = bytes(int(v) for v in px)
    raw = b"".join(b"\x00" + data[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- clean-up

def remove_flat_background(w, h, px, tol=40):
    """A picture with no transparency but a plain background (a white or green screen): flood-fill the
    background from the edges and make it see-through. Returns True if it did anything."""
    if sum(1 for i in range(3, len(px), 4) if px[i] < 128) > 0.01 * w * h:
        return False
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    cols = [tuple(px[(y * w + x) * 4:(y * w + x) * 4 + 3]) for x, y in corners]
    bg = max(set(cols), key=cols.count)
    if cols.count(bg) < 2:
        return False

    def close(i):
        return abs(px[i] - bg[0]) + abs(px[i + 1] - bg[1]) + abs(px[i + 2] - bg[2]) <= tol
    seen = bytearray(w * h)
    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    cleared = 0
    while stack:
        x, y = stack.pop()
        j = y * w + x
        if seen[j]:
            continue
        seen[j] = 1
        if not close(j * 4):
            continue
        px[j * 4 + 3] = 0.0
        cleared += 1
        if x > 0:
            stack.append((x - 1, y))
        if x < w - 1:
            stack.append((x + 1, y))
        if y > 0:
            stack.append((x, y - 1))
        if y < h - 1:
            stack.append((x, y + 1))
    return cleared > 0.02 * w * h


def trim(w, h, px):
    xs = [i % w for i in range(w * h) if px[i * 4 + 3] >= 128]
    if not xs:
        raise ValueError("The picture is completely see-through.")
    ys = [i // w for i in range(w * h) if px[i * 4 + 3] >= 128]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    out = []
    for y in range(y0, y1):
        out += px[(y * w + x0) * 4:(y * w + x1) * 4]
    return x1 - x0, y1 - y0, out


def flip(w, h, px):
    out = []
    for y in range(h):
        row = px[y * w * 4:(y + 1) * w * 4]
        for x in range(w - 1, -1, -1):
            out += row[x * 4:x * 4 + 4]
    return out


def box_resize(w, h, px, nw, nh):
    """Area-average resize with premultiplied alpha (good for shrinking)."""
    out = []
    fx, fy = w / nw, h / nh
    for oy in range(nh):
        y0, y1 = oy * fy, (oy + 1) * fy
        for ox in range(nw):
            x0, x1 = ox * fx, (ox + 1) * fx
            r = g = b = a = wt = 0.0
            for sy in range(int(y0), min(h, math.ceil(y1))):
                wy = min(y1, sy + 1) - max(y0, sy)
                base = sy * w
                for sx in range(int(x0), min(w, math.ceil(x1))):
                    k = wy * (min(x1, sx + 1) - max(x0, sx))
                    i = (base + sx) * 4
                    al = px[i + 3] * k
                    r += px[i] * al
                    g += px[i + 1] * al
                    b += px[i + 2] * al
                    a += al
                    wt += k
            if a > 0:
                out += [r / a, g / a, b / a, a / wt]
            else:
                out += [0.0, 0.0, 0.0, 0.0]
    return out


# ---------------------------------------------------------------- animation by transformation

class Pose:
    def __init__(self, sx=1.0, sy=1.0, rot=0.0, dx=0.0, dy=0.0, pivot="feet"):
        self.sx, self.sy, self.rot, self.dx, self.dy, self.pivot = sx, sy, rot, dx, dy, pivot


GROUND_POSES = {
    "idle_0": Pose(), "idle_1": Pose(1.02, 0.97), "idle_blink": Pose(1.01, 0.985),
    "walk_0": Pose(1.0, 1.0, 3), "walk_1": Pose(1.0, 1.0, 0, 0, -1), "walk_2": Pose(1.0, 1.0, -3),
    "walk_3": Pose(1.0, 1.0, 0, 0, -1),
    "happy_0": Pose(1.07, 0.92), "happy_1": Pose(0.96, 1.06, 0, 0, -2.5),
    "alert": Pose(0.96, 1.06), "stand_0": Pose(), "stand_1": Pose(0.99, 1.0, -2),
    "hold_0": Pose(), "hold_1": Pose(1.02, 0.97, 0, 0, 0.3),
    "sleep_0": Pose(1.1, 0.82), "sleep_1": Pose(1.11, 0.8),
    "dangle_0": Pose(1.0, 1.02, 8, 0, 0, "top"), "dangle_1": Pose(1.0, 1.02, -8, 0, 0, "top"),
}
BIRD_POSES = dict(GROUND_POSES, **{
    "fly_0": Pose(1.04, 0.95, -6, 0, -1), "fly_1": Pose(0.98, 1.03, -2, 0, -2),
    "peck_0": Pose(1.0, 1.0, 14), "peck_1": Pose(1.0, 0.98, 24),
})
ANIMS = {
    "idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
    "walk": {"fps": 8, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "run": {"fps": 14, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
    "happy": {"fps": 4, "frames": ["happy_0", "happy_1"]},
    "alert": {"fps": 1, "frames": ["alert"]},
    "stand": {"fps": 1.2, "frames": ["stand_0", "stand_0", "stand_1", "stand_0"]},
    "hold": {"fps": 2, "frames": ["hold_0", "hold_0", "hold_1"]},
    "dangle": {"fps": 4, "frames": ["dangle_0", "dangle_1"]},
    "sleep": {"fps": 0.8, "frames": ["sleep_0", "sleep_1"]},
}
BIRD_ANIMS = dict(ANIMS, fly={"fps": 6, "frames": ["fly_0", "fly_1"]},
                  peck={"fps": 5, "frames": ["idle_0", "peck_0", "peck_1", "peck_0", "peck_1", "idle_0"]})


class Layout:
    """Where the picture sits in its frame (logical pixels): 2 px behind, room for the laptop in front, headroom
    for hops."""

    def __init__(self, cw, ch):
        self.cw, self.ch = cw, ch
        self.back = 2
        self.fw = cw + self.back + 9
        self.fh = ch + 4
        self.ax = self.back + cw / 2            # bottom-centre of the picture

    def pivot(self, kind):
        return (self.ax, self.fh) if kind == "feet" else (self.ax, self.fh - self.ch)


def render(master, mw, mh, lay, pose, s, smooth):
    """One frame at s px per logical pixel -> flat RGBA ints, alpha 0 or 255."""
    W, H = lay.fw * s, lay.fh * s
    px0, py0 = lay.pivot(pose.pivot)
    cr, sr = math.cos(math.radians(-pose.rot)), math.sin(math.radians(-pose.rot))
    left, top = lay.ax - lay.cw / 2, lay.fh - lay.ch
    k = mw / lay.cw                          # master pixels per logical pixel
    out = [0] * (W * H * 4)
    for oy in range(H):
        v = (oy + 0.5) / s - pose.dy
        for ox in range(W):
            u = (ox + 0.5) / s - pose.dx
            ru = px0 + (u - px0) * cr - (v - py0) * sr          # undo the rotation...
            rv = py0 + (u - px0) * sr + (v - py0) * cr
            x = lay.ax + (ru - lay.ax) / pose.sx                # ...and the squash/stretch (about the feet)
            y = lay.fh + (rv - lay.fh) / pose.sy
            mx, my = (x - left) * k, (y - top) * k
            if not (0 <= mx < mw and 0 <= my < mh):
                continue
            if smooth:
                fx, fy = mx - 0.5, my - 0.5
                x0, y0 = int(math.floor(fx)), int(math.floor(fy))
                tx, ty = fx - x0, fy - y0
                acc = [0.0, 0.0, 0.0, 0.0]
                for (sx, sy, wgt) in ((x0, y0, (1 - tx) * (1 - ty)), (x0 + 1, y0, tx * (1 - ty)),
                                      (x0, y0 + 1, (1 - tx) * ty), (x0 + 1, y0 + 1, tx * ty)):
                    if 0 <= sx < mw and 0 <= sy < mh and wgt > 0:
                        i = (sy * mw + sx) * 4
                        al = master[i + 3] * wgt
                        acc[0] += master[i] * al
                        acc[1] += master[i + 1] * al
                        acc[2] += master[i + 2] * al
                        acc[3] += al
                if acc[3] < 128:
                    continue
                j = (oy * W + ox) * 4
                out[j:j + 4] = [int(acc[0] / acc[3]), int(acc[1] / acc[3]), int(acc[2] / acc[3]), 255]
            else:
                i = (int(my) * mw + int(mx)) * 4
                if master[i + 3] < 128:
                    continue
                j = (oy * W + ox) * 4
                out[j:j + 4] = [int(master[i]), int(master[i + 1]), int(master[i + 2]), 255]
    return W, H, out


def add_outline(W, H, px, width):
    on = [px[i * 4 + 3] > 0 for i in range(W * H)]
    grown = on[:]
    for _ in range(width):
        nxt = grown[:]
        for i in range(W * H):
            if not grown[i]:
                x, y = i % W, i // W
                if (x > 0 and grown[i - 1]) or (x < W - 1 and grown[i + 1]) or \
                        (y > 0 and grown[i - W]) or (y < H - 1 and grown[i + W]):
                    nxt[i] = True
        grown = nxt
    for i in range(W * H):
        if grown[i] and not on[i]:
            px[i * 4:i * 4 + 4] = [*OUTLINE, 255]
    return px


def mirror(W, H, px):
    out = []
    for y in range(H):
        row = px[y * W * 4:(y + 1) * W * 4]
        for x in range(W - 1, -1, -1):
            out += row[x * 4:x * 4 + 4]
    return out


# ---------------------------------------------------------------- building a pest folder

def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24] or "pet"
    return "custom_" + s


def build(root, path, name, kind="ground", faces="right", outline=True, progress=None):
    """Make a pest from the picture at path. Returns its id (folder name in the user's pets folder)."""
    w, h, px = read_rgba(root, path)
    remove_flat_background(w, h, px)
    w, h, px = trim(w, h, px)
    if faces == "left":
        px = flip(w, h, px)
    pixel_art = max(w, h) <= PIXEL_ART_MAX
    if pixel_art:
        cw, ch = w, h
    else:
        ch = TARGET_H
        cw = max(6, round(w * ch / h))
        if cw > MAX_W:
            cw, ch = MAX_W, max(8, round(h * MAX_W / w))
    lay = Layout(cw, ch)
    pid = slug(name)
    folder = os.path.join(user_pets_dir(), pid)
    n = 2
    while os.path.exists(folder):
        folder = os.path.join(user_pets_dir(), f"{pid}_{n}")
        n += 1
    pid = os.path.basename(folder)
    poses = BIRD_POSES if kind == "bird" else GROUND_POSES
    tmp = folder + ".part"
    os.makedirs(os.path.join(tmp, "frames"), exist_ok=True)
    jobs = [(None, 1)] + ([] if pixel_art else [(s, s) for s in SCALES])
    total, done = len(jobs) * len(poses), 0
    for sdir, s in jobs:
        if pixel_art:
            master, mw, mh = px, w, h
        else:
            mw, mh = cw * s, ch * s
            master = box_resize(w, h, px, mw, mh)
        out_dir = os.path.join(tmp, "frames") if sdir is None else \
            os.path.join(tmp, "styles", "_all", "frames", str(s))
        os.makedirs(out_dir, exist_ok=True)
        for fname, pose in poses.items():
            W, H, img = render(master, mw, mh, lay, pose, s, smooth=not pixel_art)
            if outline and (pixel_art or sdir is not None):
                img = add_outline(W, H, img, 1 if pixel_art else max(1, round(s * 0.45)))
            write_png(os.path.join(out_dir, f"{fname}_r.png"), W, H, img)
            write_png(os.path.join(out_dir, f"{fname}_l.png"), W, H, mirror(W, H, img))
            done += 1
            if progress:
                progress(done / total)
    if not pixel_art:
        with open(os.path.join(tmp, "styles", "_all", "style.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "Picture", "scales": SCALES}, f)
    meta = {
        "name": name, "kind": kind, "spook": "fly_away" if kind == "bird" else "hide", "can": "none",
        "nocturnal": False, "picture": True, "frame_size": [lay.fw, lay.fh],
        "grab": [round(lay.ax / lay.fw, 3), round(2 / lay.fh, 3)], "top_row": 4,
        "peek_cols": max(4, round(cw * 0.6)), "speeds": {"walk": 50, "run": 200, "fly": 300},
        "animations": BIRD_ANIMS if kind == "bird" else ANIMS, "lines": LINES,
        "typing": {"frames": ["hold_0", "hold_1"], "laptop": [lay.back + cw - 4, lay.fh - 1]},
        "created": time.strftime("%Y-%m-%d"), "source": os.path.basename(path),
    }
    with open(os.path.join(tmp, "pet.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
    os.replace(tmp, folder)
    return pid


# ---------------------------------------------------------------- the window

class PictureWizard:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.path = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.lift()
            return
        path = filedialog.askopenfilename(parent=self.app.den.win or self.app.root, title="Choose a picture",
                                          filetypes=[("Pictures", "*.png *.gif"), ("PNG", "*.png"),
                                                     ("All files", "*.*")])
        if path:
            self.show(path)

    def show(self, path):
        self.path = path
        app = self.app
        w = self.win = dialog(app, "New pet from a picture")
        T = w.T
        label(w, T, "New pet from a picture", 16, "bold").pack(anchor="w")
        label(w, T, os.path.basename(path), 9, muted=True).pack(anchor="w", pady=(0, 10))
        body = tk.Frame(w, bg=T["bg"])
        body.pack(fill="x")
        prev = card(body, T, padx=10, pady=10)
        prev.pack(side="left", anchor="n")
        self.preview = tk.Canvas(prev, width=200, height=170, bg=T["card2"], highlightthickness=0)
        self.preview.pack()
        try:
            self.src_img = tk.PhotoImage(master=app.root, file=path)
            k = max(1, math.ceil(max(self.src_img.width() / 180, self.src_img.height() / 150)))
            z = max(1, min(4, 150 // max(1, self.src_img.height())))
            shown = self.src_img.subsample(k) if k > 1 else self.src_img.zoom(z) if z > 1 else self.src_img
            self.shown = shown
            self.preview.create_image(100, 160, image=shown, anchor="s")
        except tk.TclError:
            messagebox.showerror("Can't open that picture", "Desktop Pests can read PNG and GIF pictures.",
                                 parent=w)
            w.destroy()
            return
        form = card(body, T, padx=16, pady=12)
        form.pack(side="left", fill="both", expand=True, padx=(12, 0))
        label(form, T, "Name", 9, muted=True, bg=T["card"]).pack(anchor="w")
        box, self.name = entry(form, T, 24)
        box.pack(fill="x", pady=(2, 10))
        base = os.path.splitext(os.path.basename(path))[0].replace("_", " ").replace("-", " ").strip().title()
        self.name.insert(0, base[:24] or "My Pet")
        label(form, T, "It...", 9, muted=True, bg=T["card"]).pack(anchor="w")
        self.kind = tk.StringVar(value="ground")
        Segmented(form, T, [("ground", "Walks"), ("bird", "Flies")], self.kind).pack(anchor="w", pady=(2, 10))
        label(form, T, "In the picture it faces", 9, muted=True, bg=T["card"]).pack(anchor="w")
        self.faces = tk.StringVar(value="right")
        Segmented(form, T, [("left", "Left"), ("right", "Right")], self.faces).pack(anchor="w", pady=(2, 10))
        self.outline = tk.BooleanVar(value=True)
        Toggle(form, T, "Dark outline", self.outline, sub="Helps it stand out on any wallpaper.").pack(fill="x")
        label(w, T, "Tip: use a picture with a see-through background. A plain white or green background is "
                    "removed automatically.", 8, muted=True, wraplength=460, justify="left").pack(anchor="w",
                                                                                         pady=(10, 0))
        foot = tk.Frame(w, bg=T["bg"])
        foot.pack(fill="x", pady=(12, 0))
        self.status = label(foot, T, "", 9, muted=True)
        self.status.pack(side="left")
        self.go_btn = Pill(foot, T, "Make my pet", command=self.create, kind="primary", bg=T["bg"])
        self.go_btn.pack(side="right")
        Pill(foot, T, "Cancel", command=w.destroy, kind="ghost", bg=T["bg"]).pack(side="right", padx=8)
        center(w)

    def create(self):
        name = self.name.get().strip()[:24] or "My Pet"
        self.go_btn.set_enabled(False)
        self.status.configure(text="Making frames...")
        self.win.update()

        def progress(f):
            self.status.configure(text=f"Making frames... {int(f * 100)}%")
            self.win.update()
        try:
            pid = build(self.app.root, self.path, name, self.kind.get(), self.faces.get(), self.outline.get(),
                        progress)
        except Exception as e:
            log_error(f"picture pet: {e!r}")
            self.status.configure(text="")
            self.go_btn.set_enabled(True)
            messagebox.showerror("Couldn't make a pet from that", str(e) or "Something went wrong.", parent=self.win)
            return
        self.win.destroy()
        self.app.pest_added(pid)
        return pid


def delete_picture_pet(app, pid, parent=None):
    """Remove a picture pet (only ones made here, in the user's pets folder)."""
    folder = os.path.join(user_pets_dir(), pid)
    if not os.path.isdir(folder):
        return False
    name = app.names.get(pid, pid)
    if not messagebox.askyesno("Delete pet", f"Delete {name}? This removes its frames from your settings folder "
                                             "and can't be undone.", parent=parent):
        return False
    app.pest_removed(pid)
    import shutil
    shutil.rmtree(folder, ignore_errors=True)
    return True

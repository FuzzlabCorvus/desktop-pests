"""Needs, snacks and the Pest Den."""

import os
import time
import tkinter as tk

from .core import (IS_WIN, KEY, click_through, make_overlay, pets_dir, save_settings, ui_font, work_area_at)
from .sprites import (SpriteWindow, Sprites)


PERSONALITIES = {
    "easygoing": ("Easygoing", "content with whatever comes along"),
    "greedy": ("Greedy", "gets hungry sooner and runs for snacks"),
    "sleepy": ("Sleepy", "tires quickly and naps a lot"),
    "chatty": ("Chatty", "has a lot to say"),
    "quiet": ("Quiet", "keeps to themself"),
    "adventurous": ("Adventurous", "wanders, explores, sleeps less"),
}
PERS_MULT = {"greedy": {"hunger": 1.4}, "sleepy": {"energy": 1.5, "sleep": 1.6},
             "chatty": {"talk": 1.8}, "quiet": {"talk": 0.4},
             "adventurous": {"wander": 1.5, "travel": 1.6, "sleep": 0.7}}
DEFAULT_PERSONALITY = {"jimothy": "greedy", "raccoon": "adventurous", "possum": "sleepy", "rat": "chatty",
                       "cat": "quiet", "crow": "chatty", "magpie": "adventurous", "seagull": "greedy"}
DISLIKES = {"cat": {"apple", "berries", "bread", "juice"}}
STARTER_SNACKS = {"pizza": 2, "cookie": 2, "fish": 1, "peanut": 3, "water": 2, "apple": 1, "cheese": 1,
                  "fries": 1, "bread": 2, "berries": 1, "juice": 1}
SNACK_CAP = 20
# how fast needs build up, per second (hunger and thirst go up; energy goes down while awake)
HUNGER_RATE, THIRST_RATE, TIRE_RATE, REST_RATE = 1 / 14400, 1 / 10800, 1 / 10800, 1 / 1500
NEED_LINES = {
    "hungry": ["I'm peckish...", "*stomach rumbles*", "is it snack time? it feels like snack time.",
               "the trash is looking tasty", "I could eat. I can always eat."],
    "starving": ["I'm STARVING.", "food. please. anything.", "*stares at you meaningfully*", "feed meeee"],
    "thirsty": ["so thirsty...", "is there a puddle anywhere?", "*licks lips*"],
    "tired": ["*yawns*", "so sleepy...", "nap. need nap."],
    "food": ["FOOD!", "snack!!", "ooh, is that for me?", "mine!", "*sniff sniff* ...!"],
    "nom": ["nom nom", "*munch munch*", "nom", "*crunch*", "*slurp*"],
    "fav": ["MY FAVOURITE!", "you remembered!!", "best. day. ever.", "*happy wiggle*"],
    "full": ["*satisfied burp*", "that hit the spot", "thank you!", "*content sigh*"],
    "refuse": ["*sniffs* ...no.", "absolutely not.", "I don't eat that.", "*turns up nose*"],
    "found": ["found a {item} in the trash! stashing it in the Den.", "ooh, a {item}! saving it for later."],
}


class Snack:
    """A snack dropped on the desktop: falls to the taskbar, waits to be eaten (three bites), then is gone."""

    def __init__(self, app, item, x_root, y_root):
        self.app, self.item = app, item
        self.s = app.item_sprites
        self.win = SpriteWindow(app.root, self.s.w, self.s.h)
        self.area = work_area_at(app.root, x_root, y_root)
        self.w, self.h = self.s.w, self.s.h
        self.x = min(max(x_root - self.w / 2, self.area[0]), self.area[2] - self.w)
        self.y = min(y_root - self.h / 2, self.ground())
        self.vy = 0.0
        self.bites = 0
        self.claimed = None
        self.claimed_at = 0.0
        self.born = time.monotonic()
        self.gone = False
        self.win.show(self.s.get(f"{item}_0", "r"))
        self.win.move(self.x, self.y)
        click_through(self.win.win)

    def ground(self):
        return self.area[3] - self.h + self.s.scale

    def landed(self):
        return self.y >= self.ground() - 0.5

    def cx(self):
        return self.x + self.w / 2

    def update(self, dt):
        if self.gone:
            return
        if not self.landed():
            self.vy += 2600 * dt
            self.y = min(self.y + self.vy * dt, self.ground())
        if self.claimed is not None:
            c = self.claimed
            if c.departing or c.hidden or c not in self.app.critters.values() or \
                    (c.state not in ("walk", "fly", "eat") and time.monotonic() - self.claimed_at > 2):
                self.claimed = None
        if time.monotonic() - self.born > 30 * 60 and self.claimed is None:
            self.remove()                         # nobody wanted it; it quietly goes off
            return
        self.win.move(self.x, self.y)

    def bite(self):
        self.bites += 1
        if self.bites >= 3:
            self.remove()
            return True
        self.win.show(self.s.get(f"{self.item}_{self.bites}", "r"))
        return False

    def remove(self):
        self.gone = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self in self.app.snacks:
            self.app.snacks.remove(self)

    def rescale(self):
        self.s = self.app.item_sprites
        self.w, self.h = self.s.w, self.s.h
        self.win.resize(self.w, self.h)
        self.win.show(self.s.get(f"{self.item}_{min(self.bites, 2)}", "r"))
        self.y = self.ground()


class PestDen:
    """The Pest Den: every pest's needs, name and personality, plus the snack stash. Drag a snack out of the
    window onto your desktop and someone hungry will run for it."""

    def __init__(self, app):
        self.app = app
        self.win = None
        self.rows = {}
        self.tiles = {}
        self.imgs = []
        self.ghost = None

    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            return
        app = self.app
        bg, card = "#fffaf0", "#f4ead8"
        w = self.win = tk.Toplevel(app.root)
        w.title("Pest Den")
        w.configure(bg=bg, padx=12, pady=10)
        w.resizable(False, False)
        try:
            if IS_WIN:
                w.iconbitmap(os.path.join(pets_dir(), "_trashcan", "app.ico"))
        except tk.TclError:
            pass
        self.imgs, self.rows, self.tiles = [], {}, {}
        tk.Label(w, text="Pest Den", font=ui_font(14, True), bg=bg).pack(anchor="w")
        sub = "Keep your pests fed, watered and rested." if app.settings["needs"] else \
            "Needs are switched off (Settings), but they still love a snack."
        tk.Label(w, text=sub, font=ui_font(9), bg=bg, fg="#7a6f66").pack(anchor="w", pady=(0, 6))
        body = tk.Frame(w, bg=bg)
        body.pack(fill="both")
        left = tk.Frame(body, bg=bg)
        left.pack(side="left", fill="y", anchor="n")
        for i, pid in enumerate(app.available):        # two columns of pests, so it fits on a laptop screen
            self.make_row(left, pid, card, i)
        right = tk.Frame(body, bg=card, padx=10, pady=8)
        right.pack(side="left", fill="y", anchor="n", padx=(12, 0))
        tk.Label(right, text="Snacks", font=ui_font(11, True), bg=card).pack(anchor="w")
        tk.Label(right, text="Drag one onto your desktop.", font=ui_font(8), bg=card, fg="#7a6f66").pack(anchor="w")
        grid = tk.Frame(right, bg=card)
        grid.pack(anchor="w", pady=6)
        for i, item in enumerate(app.item_meta):
            self.make_tile(grid, item, i, card)
        tk.Label(right, text="Earn more by finishing to-dos and\nPomodoros, and drinking water when\n"
                             "reminded. Pests find some in the trash.",
                 font=ui_font(8), bg=card, fg="#7a6f66", justify="left").pack(anchor="w", pady=(6, 0))
        self.refresh()

    def portrait(self, pid):
        style = self.app.settings["style"]
        sd = os.path.join(pets_dir(), pid, "styles", style, "frames", "2", "idle_0_r.png")
        try:
            if style != "pixel" and os.path.exists(sd):
                img = tk.PhotoImage(file=sd)
            else:
                img = tk.PhotoImage(file=os.path.join(pets_dir(), pid, "frames", "idle_0_r.png")).zoom(2)
        except tk.TclError:
            return None
        self.imgs.append(img)
        return img

    def make_row(self, parent, pid, card, i=0):
        app = self.app
        stt = app.pest_state(pid)
        row = tk.Frame(parent, bg=card, padx=8, pady=5)
        row.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
        img = self.portrait(pid)
        tk.Label(row, image=img, bg=card).grid(row=0, column=0, rowspan=3, padx=(0, 8))
        species = Sprites.species_name(pid)
        name = tk.StringVar(value=stt.get("nick") or species)
        ent = tk.Entry(row, textvariable=name, width=14, font=ui_font(10, True), relief="flat", bg=card)
        ent.grid(row=0, column=1, sticky="w")
        ent.bind("<Return>", lambda e: self.rename(pid, name))
        ent.bind("<FocusOut>", lambda e: self.rename(pid, name))
        pers = tk.StringVar(value=PERSONALITIES[stt["pers"]][0])
        om = tk.OptionMenu(row, pers, *[v[0] for v in PERSONALITIES.values()],
                           command=lambda lab, p=pid: self.set_pers(p, lab))
        om.configure(font=ui_font(8), bg=card, relief="flat", highlightthickness=0, width=10, anchor="w")
        om.grid(row=0, column=2, sticky="e", padx=4)
        bars = tk.Canvas(row, width=210, height=44, bg=card, highlightthickness=0)
        bars.grid(row=1, column=1, columnspan=2, sticky="w")
        status = tk.Label(row, text="", font=ui_font(8), bg=card, fg="#7a6f66")
        status.grid(row=2, column=1, sticky="w")
        btns = tk.Frame(row, bg=card)
        btns.grid(row=0, column=3, rowspan=3, padx=(8, 0))
        out = tk.Button(btns, text="", width=9, font=ui_font(8), command=lambda p=pid: self.toggle_out(p))
        out.pack(pady=1)
        tk.Button(btns, text="Pet", width=9, font=ui_font(8), command=lambda p=pid: self.pet(p)).pack(pady=1)
        self.rows[pid] = {"bars": bars, "status": status, "out": out}

    def make_tile(self, parent, item, i, card):
        app = self.app
        try:
            img = app.item_sprites.get(f"{item}_0", "r")
        except KeyError:
            return
        if app.item_sprites.scale > 3:
            img = img.subsample(2)
        f = tk.Frame(parent, bg="#fffaf0", padx=4, pady=3, cursor="hand2")
        f.grid(row=i // 3, column=i % 3, padx=3, pady=3)
        lab = tk.Label(f, image=img, bg="#fffaf0")
        lab.pack()
        cnt = tk.Label(f, text="0", font=ui_font(8, True), bg="#fffaf0")
        cnt.pack()
        name = app.item_meta[item]["label"]
        for wdg in (f, lab, cnt):
            wdg.bind("<ButtonPress-1>", lambda e, it=item: self.drag_start(e, it))
            wdg.bind("<B1-Motion>", self.drag_move)
            wdg.bind("<ButtonRelease-1>", self.drag_end)
            wdg.bind("<Enter>", lambda e, n=name, c=cnt, it=item: c.configure(text=n))
            wdg.bind("<Leave>", lambda e, c=cnt, it=item: c.configure(text=str(app.inventory().get(it, 0))))
        self.tiles[item] = cnt

    # ---- dragging a snack out onto the desktop
    def drag_start(self, e, item):
        if self.app.inventory().get(item, 0) <= 0:
            return
        self.drag_item = item
        g = self.ghost = make_overlay(self.app.root)
        try:
            g.attributes("-topmost", True)
        except tk.TclError:
            pass
        img = self.app.item_sprites.get(f"{item}_0", "r")
        tk.Label(g, image=img, bg=KEY, bd=0).pack()
        self.ghost_size = (img.width(), img.height())
        self.drag_move(e)

    def drag_move(self, e):
        if self.ghost is not None:
            w, h = self.ghost_size
            self.ghost.geometry(f"{w}x{h}+{e.x_root - w // 2}+{e.y_root - h // 2}")
            self.ghost.lift()

    def drag_end(self, e):
        if self.ghost is None:
            return
        try:
            self.ghost.destroy()
        except tk.TclError:
            pass
        self.ghost = None
        w = self.win
        inside = w.winfo_rootx() <= e.x_root <= w.winfo_rootx() + w.winfo_width() and \
            w.winfo_rooty() <= e.y_root <= w.winfo_rooty() + w.winfo_height()
        if not inside:
            self.app.drop_snack(self.drag_item, e.x_root, e.y_root)
            self.refresh()

    # ---- row actions
    def rename(self, pid, var):
        nick = var.get().strip()[:24]
        species = Sprites.species_name(pid)
        stt = self.app.pest_state(pid)
        stt["nick"] = "" if nick in ("", species) else nick
        c = self.app.critters.get(pid)
        if c is not None:
            c.name = stt["nick"] or species
        save_settings(self.app.settings)

    def set_pers(self, pid, label):
        for k, (lab, _) in PERSONALITIES.items():
            if lab == label:
                self.app.pest_state(pid)["pers"] = k
        save_settings(self.app.settings)

    def toggle_out(self, pid):
        c = self.app.critters.get(pid)
        on = c is None or c.departing is not None
        self.app.vars["pest_" + pid].set(on)
        self.app.toggle_pest(pid, on)
        self.refresh()

    def pet(self, pid):
        c = self.app.critters.get(pid)
        if c is not None and not c.departing:
            c.petted()

    def refresh(self):
        if self.win is None or not self.win.winfo_exists():
            return
        app = self.app
        for pid, r in self.rows.items():
            stt = app.pest_state(pid)
            c = app.critters.get(pid)
            out = c is not None and not c.departing
            r["out"].configure(text="Send home" if out else "Bring out")
            cv = r["bars"]
            cv.delete("all")
            vals = [("Food", 1 - stt["hunger"], "#e8a33c"), ("Water", 1 - stt["thirst"], "#4f9be0"),
                    ("Energy", stt["energy"], "#69c26b")] if app.settings["needs"] else []
            for i, (lab, v, col) in enumerate(vals):
                x = i * 70
                cv.create_text(x, 2, text=lab, anchor="nw", font=ui_font(7), fill="#7a6f66")
                cv.create_rectangle(x, 16, x + 62, 24, outline="#d8ccb8", fill="#ece2d0")
                cv.create_rectangle(x, 16, x + 62 * max(0.0, min(1.0, v)), 24, outline="", fill=col)
            hearts = int(round(stt["fond"] * 5))
            cv.create_text(0, 44, text="\u2665" * hearts + "\u2661" * (5 - hearts), anchor="sw",
                           font=ui_font(9), fill="#d0506a")
            r["status"].configure(text=app.pest_mood(pid, c))
        inv = app.inventory()
        for item, lab in self.tiles.items():
            if lab.cget("text").isdigit() or lab.cget("text") == "0":
                lab.configure(text=str(inv.get(item, 0)))
        self.win.after(1000, self.refresh)

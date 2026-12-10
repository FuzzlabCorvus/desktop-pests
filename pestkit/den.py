"""The Pest Den: the app's one home window. Tabs for your pests, the snack stash, tools (note, to-do, focus
timer), activity stats and settings. Its look follows the art style (see theme.py)."""

import os
import time
import tkinter as tk

from .core import DEFAULTS, KEY, PREFS, make_overlay, pest_dir, save_settings, user_pets_dir
from .theme import (Pill, ScrollArea, Segmented, Slider, Tabs, Toggle, bar, card, font, label, round_rect,
                    style_window, theme_for, title_font)
from .weather import WEATHER_MODES
from .needs import PERSONALITIES
from .sprites import Sprites

TABS = [("pests", "Pests"), ("snacks", "Snacks"), ("tools", "Tools"), ("weather", "Weather"), ("stats", "Stats"),
        ("settings", "Settings")]
EARN = [("✓", "Finish a to-do", "+1 snack"),
        ("◷", "Finish a Pomodoro focus session", "+2 snacks"),
        ("≈", "Click the hydration reminder after a drink", "+1 water"),
        ("★", "Every half hour you're active at the computer", "+1 snack"),
        ("⌂", "Pests sometimes find one in the trash", "surprise")]


def mins(m):
    m = int(round(m))
    return f"{m // 60} h {m % 60:02d} m" if m >= 60 else f"{m} m"


class PestDen:
    W, H = 1000, 680

    def __init__(self, app):
        self.app = app
        self.win = None
        self.rows, self.tiles, self.imgs = {}, {}, []
        self.pages = {}
        self.ghost = None
        self.tab = "pests"
        self.settings_page = None
        self.note_win = None
        self.T = theme_for(app.settings["style"])

    # ---------------------------------------------------------------- window
    def open(self, tab=None):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            if tab:
                self.tabs.select(tab)
            return
        app = self.app
        T = self.T = theme_for(app.settings["style"])
        w = self.win = tk.Toplevel(app.root)
        style_window(w, T, "Pest Den")
        w.geometry(f"{self.W}x{self.H}")
        w.minsize(860, 560)
        self.rows, self.tiles, self.imgs, self.pages = {}, {}, [], {}
        self.settings_page = None
        head = tk.Frame(w, bg=T["bg"], padx=24, pady=16)
        head.pack(fill="x")
        badge = tk.Canvas(head, width=78, height=62, bg=T["bg"], highlightthickness=0)
        badge.pack(side="left", padx=(0, 14))
        round_rect(badge, 0, 0, 78, 62, 18, fill=T["soft"], outline="")
        logo = self.portrait("jimothy", 2)
        if logo is not None:
            badge.create_image(39, 64, image=logo, anchor="s")
        titles = tk.Frame(head, bg=T["bg"])
        titles.pack(side="left")
        tk.Label(titles, text="Pest Den", font=title_font(18), bg=T["bg"], fg=T["ink"]).pack(anchor="w")
        self.summary = label(titles, T, "", 9, muted=True)
        self.summary.pack(anchor="w")
        self.tabs = Tabs(w, T, TABS, self.show)
        self.tabs.pack(fill="x", padx=24)
        tk.Frame(w, bg=T["line"], height=1).pack(fill="x", padx=24)
        self.body = tk.Frame(w, bg=T["bg"])
        self.body.pack(fill="both", expand=True, padx=24, pady=(14, 18))
        self.tabs.select(tab or self.tab)
        self.refresh()

    def close(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def rebuild(self, tab=None):
        """Pests were added or removed: rebuild the window (if it's open), on the same tab."""
        if self.win is not None and self.win.winfo_exists():
            geo = self.win.geometry()
            keep = tab or self.tab
            self.close()
            self.open(keep)
            self.win.geometry(geo)

    def restyle(self):
        """The art style changed: rebuild in the new look, on the same tab."""
        if self.win is not None and self.win.winfo_exists():
            geo = self.win.geometry()
            tab = self.tab
            self.close()
            self.open(tab)
            self.win.geometry(geo)
        else:
            self.T = theme_for(self.app.settings["style"])

    def show(self, key):
        self.tab = key
        for k, p in self.pages.items():
            if k != key:
                p.pack_forget()
        if key not in self.pages:
            self.pages[key] = getattr(self, "page_" + key)(self.body)
        self.pages[key].pack(fill="both", expand=True)
        self.refresh(once=True)

    def portrait(self, pid, zoom=2):
        style = self.app.settings["style"]
        base = pest_dir(pid)
        for st in (style, "_all"):
            sd = os.path.join(base, "styles", st, "frames", str(zoom), "idle_0_r.png")
            if (st == "_all" or style != "pixel") and os.path.exists(sd):
                try:
                    img = tk.PhotoImage(file=sd)
                    self.imgs.append(img)
                    return img
                except tk.TclError:
                    pass
        try:
            img = tk.PhotoImage(file=os.path.join(base, "frames", "idle_0_r.png")).zoom(zoom)
        except tk.TclError:
            return None
        self.imgs.append(img)
        return img

    # ---------------------------------------------------------------- Pests
    def page_pests(self, parent):
        T, app = self.T, self.app
        page = tk.Frame(parent, bg=T["bg"])
        bar = tk.Frame(page, bg=T["bg"])
        bar.pack(fill="x", padx=6, pady=(0, 8))
        self.snooze_bar = card(bar, T, padx=14, pady=8, bg=T["soft"])
        self.snooze_text = label(self.snooze_bar, T, "", 10, "bold", bg=T["soft"])
        self.snooze_text.pack(side="left")
        Pill(self.snooze_bar, T, "Wake them up", command=app.unsnooze, kind="primary", small=True,
             bg=T["soft"]).pack(side="right")
        self.crew_btn = Pill(bar, T, "Send everyone home", command=self.toggle_everyone, kind="ghost", bg=T["bg"])
        self.crew_btn.pack(side="right")
        sa = ScrollArea(page, T)
        sa.pack(fill="both", expand=True)
        grid = sa.inner
        for c in range(2):
            grid.grid_columnconfigure(c, weight=1, uniform="pests")
        pids = list(app.available)
        for i, pid in enumerate(pids):
            self.make_row(grid, pid, i)
        add = card(grid, T, bg=T["bg"])
        add.configure(highlightbackground=T["line"])
        add.grid(row=len(pids) // 2, column=len(pids) % 2, sticky="nsew", padx=6, pady=6)
        label(add, T, "+  Make a pet from a picture", 11, "bold").pack(anchor="w")
        label(add, T, "Any PNG with a see-through background: a drawing, a sticker, your own pixel art. "
                      "It gets idle, walk, hop, sleep and drag animations automatically.", 9, muted=True,
              justify="left", wraplength=380, anchor="w").pack(anchor="w", fill="x", pady=(2, 8))
        Pill(add, T, "Choose a picture...", command=self.add_pet, kind="primary", bg=T["bg"]).pack(anchor="w")
        return page

    def toggle_everyone(self):
        if self.app.everyone_home():
            self.app.bring_all_back()
        else:
            self.app.send_all_home()
        self.refresh(once=True)

    def make_row(self, parent, pid, i):
        T, app = self.T, self.app
        stt = app.pest_state(pid)
        row = card(parent, T)
        row.grid(row=i // 2, column=i % 2, sticky="nsew", padx=6, pady=6)
        pic = tk.Canvas(row, width=92, height=76, bg=T["card"], highlightthickness=0)
        pic.grid(row=0, column=0, rowspan=4, padx=(0, 12), sticky="n")
        round_rect(pic, 0, 0, 92, 76, 14, fill=T["card2"], outline="")
        img = self.portrait(pid)
        if img is not None:
            pic.create_image(46, 74, image=img, anchor="s")
        top = tk.Frame(row, bg=T["card"])
        top.grid(row=0, column=1, sticky="ew")
        row.grid_columnconfigure(1, weight=1)
        species = app.names.get(pid) or Sprites.species_name(pid)
        name = tk.StringVar(value=stt.get("nick") or species)
        ent = tk.Entry(top, textvariable=name, width=16, font=font(12, "bold"), relief="flat", bg=T["card"],
                       fg=T["ink"], insertbackground=T["ink"], highlightthickness=0, bd=0)
        ent.pack(side="left")
        ent.bind("<Return>", lambda e: (self.rename(pid, name), self.win.focus_set()))
        ent.bind("<FocusOut>", lambda e: self.rename(pid, name))
        pers = tk.StringVar(value=PERSONALITIES[stt["pers"]][0])
        mb = tk.Menubutton(top, textvariable=pers, font=font(9), bg=T["soft"], fg=T["ink"], relief="flat",
                           activebackground=T["line"], padx=8, pady=1, cursor="hand2", indicatoron=False)
        menu = tk.Menu(mb, tearoff=0, bg=T["card"], fg=T["ink"], activebackground=T["accent"],
                       activeforeground=T["accent_ink"], font=font(9))
        for key, (lab, desc) in PERSONALITIES.items():
            menu.add_command(label=f"{lab}  –  {desc}",
                             command=lambda l=lab, p=pid, v=pers: (v.set(l), self.set_pers(p, l)))
        mb.configure(menu=menu)
        mb.pack(side="right")
        sub = label(row, T, species if (stt.get("nick") and stt["nick"] != species) else "", 8, muted=True)
        sub.grid(row=1, column=1, sticky="w")
        bars = tk.Canvas(row, width=300, height=48, bg=T["card"], highlightthickness=0)
        bars.grid(row=2, column=1, sticky="w", pady=(4, 2))
        foot = tk.Frame(row, bg=T["card"])
        foot.grid(row=3, column=1, sticky="ew", pady=(4, 0))
        status = label(foot, T, "", 9, muted=True)
        status.pack(side="left")
        out = Pill(foot, T, "Send home", command=lambda p=pid: self.toggle_out(p), small=True, width=92)
        out.pack(side="right")
        if os.path.dirname(pest_dir(pid)) == user_pets_dir():           # one you made: it can be deleted
            Pill(foot, T, "Delete", command=lambda p=pid: self.delete_pet(p), small=True,
                 kind="ghost").pack(side="right")
        Pill(foot, T, "Pet", command=lambda p=pid: self.pet(p), small=True, kind="ghost").pack(side="right", padx=6)
        self.rows[pid] = {"bars": bars, "status": status, "out": out, "sub": sub}

    def draw_bars(self, pid):
        T, app = self.T, self.app
        r = self.rows[pid]
        stt = app.pest_state(pid)
        cv = r["bars"]
        cv.delete("all")
        if app.settings["needs"]:
            vals = [("Food", 1 - stt["hunger"], T["food"]), ("Water", 1 - stt["thirst"], T["water"]),
                    ("Energy", stt["energy"], T["energy"])]
            for i, (lab, v, col) in enumerate(vals):
                x = i * 96
                cv.create_text(x, 0, text=lab, anchor="nw", font=font(8), fill=T["muted"])
                bar(cv, x, 16, 84, 8, v, col, T["track"])
        hearts = int(round(stt["fond"] * 5))
        cv.create_text(0, 48, anchor="sw", font=font(10),
                       text="♥" * hearts + "♡" * (5 - hearts), fill=T["heart"])

    def rename(self, pid, var):
        nick = var.get().strip()[:24]
        species = self.app.names.get(pid) or Sprites.species_name(pid)
        stt = self.app.pest_state(pid)
        stt["nick"] = "" if nick in ("", species) else nick
        c = self.app.critters.get(pid)
        if c is not None:
            c.name = stt["nick"] or species
        if pid in self.rows:
            self.rows[pid]["sub"].configure(text=species if stt["nick"] else "")
        save_settings(self.app.settings)

    def set_pers(self, pid, label_):
        for k, (lab, _) in PERSONALITIES.items():
            if lab == label_:
                self.app.pest_state(pid)["pers"] = k
        save_settings(self.app.settings)

    def toggle_out(self, pid):
        c = self.app.critters.get(pid)
        on = c is None or c.departing is not None
        self.app.vars["pest_" + pid].set(on)
        self.app.toggle_pest(pid, on)
        self.refresh(once=True)

    def pet(self, pid):
        c = self.app.critters.get(pid)
        if c is not None and not c.departing:
            c.petted()

    def delete_pet(self, pid):
        from .pictures import delete_picture_pet
        delete_picture_pet(self.app, pid, parent=self.win)

    def add_pet(self):
        wiz = getattr(self.app, "picture_wizard", None)
        if wiz is not None:
            wiz.open()

    # ---------------------------------------------------------------- Snacks
    def page_snacks(self, parent):
        T, app = self.T, self.app
        page = tk.Frame(parent, bg=T["bg"])
        left = card(page, T, padx=16, pady=14)
        left.pack(side="left", fill="both", expand=True)
        label(left, T, "Your stash", 13, "bold").pack(anchor="w")
        label(left, T, "Drag a snack onto your desktop. Whoever wants it most comes running.", 9,
              muted=True).pack(anchor="w", pady=(0, 10))
        grid = tk.Frame(left, bg=T["card"])
        grid.pack(anchor="w")
        for i, item in enumerate(app.item_meta):
            self.make_tile(grid, item, i)
        right = tk.Frame(page, bg=T["bg"])
        right.pack(side="left", fill="y", padx=(14, 0))
        earn = card(right, T, padx=16, pady=14)
        earn.pack(fill="x")
        label(earn, T, "How to earn more", 11, "bold").pack(anchor="w", pady=(0, 6))
        for icon, what, gets in EARN:
            r = tk.Frame(earn, bg=T["card"])
            r.pack(fill="x", pady=3)
            tk.Label(r, text=icon, width=2, font=font(11, "bold"), bg=T["card"], fg=T["accent"]).pack(side="left")
            label(r, T, what, 9, wraplength=200, justify="left").pack(side="left", padx=(4, 8))
            label(r, T, gets, 9, "bold", muted=True).pack(side="right")
        self.earn_bar = tk.Canvas(earn, width=300, height=30, bg=T["card"], highlightthickness=0)
        self.earn_bar.pack(fill="x", pady=(8, 0))
        favs = card(right, T, padx=16, pady=14)
        favs.pack(fill="x", pady=(14, 0))
        label(favs, T, "Favourites", 11, "bold").pack(anchor="w", pady=(0, 6))
        fg = tk.Frame(favs, bg=T["card"])
        fg.pack(fill="x")
        n = 0
        for item, meta in app.item_meta.items():
            for pid in meta.get("favourite_of", []):
                if pid in app.available:
                    nm = app.pest_state(pid).get("nick") or app.names.get(pid, pid.title())
                    tk.Label(fg, text=f"{nm.split()[-1]} ♥ {meta['label'].split()[0].lower()}", font=font(9),
                             bg=T["card"], fg=T["ink"], anchor="w").grid(row=n // 2, column=n % 2, sticky="w",
                                                                          padx=(0, 16), pady=1)
                    n += 1
        label(favs, T, "The cat won't touch fruit or bread.", 8, muted=True).pack(anchor="w", pady=(6, 0))
        return page

    def make_tile(self, parent, item, i):
        T, app = self.T, self.app
        try:
            img = app.item_sprites.get(f"{item}_0", "r")
        except KeyError:
            return
        if img.width() < 40:
            img = img.zoom(2)
        elif img.width() > 70:
            img = img.subsample(2)
        self.imgs.append(img)
        f = tk.Frame(parent, bg=T["card2"], padx=8, pady=6, cursor="hand2", width=100, height=126)
        f.grid(row=i // 4, column=i % 4, padx=5, pady=5)
        f.grid_propagate(False)
        f.pack_propagate(False)
        lab = tk.Label(f, image=img, bg=T["card2"], cursor="hand2")
        lab.pack(pady=(4, 0))
        name = tk.Label(f, text=app.item_meta[item]["label"], font=font(8), bg=T["card2"], fg=T["muted"])
        name.pack()
        cnt = tk.Label(f, text="0", font=font(11, "bold"), bg=T["card2"], fg=T["ink"])
        cnt.pack()
        for wdg in (f, lab, name, cnt):
            wdg.bind("<ButtonPress-1>", lambda e, it=item: self.drag_start(e, it))
            wdg.bind("<B1-Motion>", self.drag_move)
            wdg.bind("<ButtonRelease-1>", self.drag_end)
        self.tiles[item] = cnt

    # dragging a snack out onto the desktop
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
            self.refresh(once=True)

    # ---------------------------------------------------------------- Tools
    def page_tools(self, parent):
        T, app = self.T, self.app
        page = tk.Frame(parent, bg=T["bg"])
        page.grid_columnconfigure(0, weight=1, uniform="t")
        page.grid_columnconfigure(1, weight=1, uniform="t")
        page.grid_rowconfigure(0, weight=1)
        # to-do
        todo = card(page, T, padx=16, pady=14)
        todo.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 7))
        hdr = tk.Frame(todo, bg=T["card"])
        hdr.pack(fill="x")
        label(hdr, T, "To-do", 13, "bold").pack(side="left")
        self.todo_count = label(hdr, T, "", 9, muted=True)
        self.todo_count.pack(side="right")
        add = tk.Frame(todo, bg=T["card"])
        add.pack(fill="x", pady=(10, 8))
        box = tk.Frame(add, bg=T["card2"], padx=10, pady=6)
        box.pack(side="left", fill="x", expand=True)
        self.todo_entry = tk.Entry(box, font=font(10), relief="flat", bg=T["card2"], fg=T["ink"],
                                   insertbackground=T["ink"], highlightthickness=0, bd=0)
        self.todo_entry.pack(fill="x")
        self.todo_entry.bind("<Return>", lambda e: self.todo_add())
        Pill(add, T, "Add", command=self.todo_add, kind="primary").pack(side="left", padx=(8, 0))
        self.todo_area = ScrollArea(todo, T, bg=T["card"])
        self.todo_area.pack(fill="both", expand=True)
        foot = tk.Frame(todo, bg=T["card"])
        foot.pack(fill="x", pady=(8, 0))
        Pill(foot, T, "Clear done", command=self.todo_clear, small=True, kind="ghost").pack(side="right")
        # note
        note = card(page, T, padx=16, pady=14)
        note.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        hdr = tk.Frame(note, bg=T["card"])
        hdr.pack(fill="x")
        label(hdr, T, "Sticky note", 13, "bold").pack(side="left")
        Pill(hdr, T, "Pop out", command=self.pop_note, small=True, kind="ghost").pack(side="right")
        self.note = tk.Text(note, height=8, wrap="word", font=font(10), relief="flat", bg=T["soft"], fg=T["ink"],
                            insertbackground=T["ink"], padx=10, pady=8, highlightthickness=0, bd=0)
        self.note.pack(fill="both", expand=True, pady=(10, 0))
        self.note.insert("1.0", app.settings.get("notes", ""))
        self.note.bind("<KeyRelease>", lambda e: self.save_note(self.note))
        # focus timer
        tm = card(page, T, padx=16, pady=14)
        tm.grid(row=1, column=1, sticky="nsew", padx=(7, 0), pady=(14, 0))
        label(tm, T, "Focus timer", 13, "bold").pack(anchor="w")
        self.timer_big = tk.Label(tm, text="", font=title_font(26), bg=T["card"], fg=T["ink"])
        self.timer_big.pack(anchor="w")
        self.timer_sub = label(tm, T, "", 9, muted=True)
        self.timer_sub.pack(anchor="w")
        self.timer_btns = tk.Frame(tm, bg=T["card"])
        self.timer_btns.pack(anchor="w", pady=(10, 0))
        self.timer_state = None
        return page

    def todo_add(self):
        text = self.todo_entry.get().strip()
        if text:
            self.app.todo.items.append({"text": text, "done": False, "created": time.strftime("%Y-%m-%d %H:%M")})
            self.todo_entry.delete(0, "end")
            self.app.todo.save()
            self.refresh_todo()

    def todo_clear(self):
        self.app.todo.clear_done()

    def refresh_todo(self):
        if "tools" not in self.pages or self.win is None or not self.win.winfo_exists():
            return
        T, items = self.T, self.app.todo.items
        inner = self.todo_area.inner
        for ch in inner.winfo_children():
            ch.destroy()
        for idx, it in enumerate(items):
            r = tk.Frame(inner, bg=T["card"])
            r.pack(fill="x", pady=2)
            box = tk.Canvas(r, width=22, height=22, bg=T["card"], highlightthickness=0, cursor="hand2")
            box.pack(side="left", anchor="n", pady=1)
            if it["done"]:
                round_rect(box, 2, 2, 20, 20, 6, fill=T["accent2"], outline="")
                box.create_line(6, 11, 10, 15, 16, 7, fill="#ffffff", width=2)
            else:
                round_rect(box, 2, 2, 20, 20, 6, fill=T["card"], outline=T["muted"], width=1.5)
            box.bind("<ButtonRelease-1>", lambda e, i=idx, d=it["done"]: self.app.todo.set_done(i, not d))
            f = font(10) + (("overstrike",) if it["done"] else ())
            tk.Label(r, text=it["text"], font=f, bg=T["card"], fg=T["muted"] if it["done"] else T["ink"],
                     anchor="w", justify="left", wraplength=330).pack(side="left", fill="x", expand=True, padx=8)
            x = tk.Label(r, text="✕", font=font(9), bg=T["card"], fg=T["muted"], cursor="hand2")
            x.pack(side="right")
            x.bind("<ButtonRelease-1>", lambda e, i=idx: self.app.todo.delete(i))
        if not items:
            label(inner, T, "Nothing yet. Add something above;\na pest celebrates when you tick it off.", 9,
                  muted=True, justify="left", bg=T["card"]).pack(anchor="w", pady=8)
        left = sum(1 for i in items if not i["done"])
        self.todo_count.configure(text=f"{left} left" if items else "")

    def save_note(self, widget):
        self.app.settings["notes"] = widget.get("1.0", "end-1c")
        for other in (getattr(self, "note", None), getattr(self.note_win, "text", None)):
            if other is not None and other is not widget:
                try:
                    if other.winfo_exists() and other.get("1.0", "end-1c") != self.app.settings["notes"]:
                        other.delete("1.0", "end")
                        other.insert("1.0", self.app.settings["notes"])
                except tk.TclError:
                    pass
        if not getattr(self, "note_save_pending", False):
            self.note_save_pending = True

            def later():
                self.note_save_pending = False
                save_settings(self.app.settings)
            self.app.root.after(1500, later)

    def pop_note(self):
        """A small sticky note that stays on top of your windows."""
        if self.note_win is not None and self.note_win.winfo_exists():
            self.note_win.lift()
            return
        T = self.T
        w = self.note_win = tk.Toplevel(self.app.root)
        style_window(w, T, "Note")
        w.geometry("280x240")
        w.attributes("-topmost", True)
        w.text = tk.Text(w, wrap="word", font=font(10), relief="flat", bg=T["soft"], fg=T["ink"],
                         insertbackground=T["ink"], padx=10, pady=8, highlightthickness=0, bd=0)
        w.text.pack(fill="both", expand=True)
        w.text.insert("1.0", self.app.settings.get("notes", ""))
        w.text.bind("<KeyRelease>", lambda e: self.save_note(w.text))

    def refresh_timer(self):
        if "tools" not in self.pages:
            return
        T, P = self.T, self.app.pomo
        if not self.app.settings["pomodoro_enabled"]:
            big, sub, state = "--:--", "The Pomodoro timer is off (Settings).", "off"
        elif P.phase == "idle":
            big, sub = f"{P.minutes('focus')}:00", f"{P.count} done today" if P.count else "Ready when you are."
            state = "idle"
        else:
            secs = int(P.remaining())
            big = f"{secs // 60}:{secs % 60:02d}"
            sub = P.LABELS[P.phase].title() + (" (paused)" if P.paused else "")
            state = "paused" if P.paused else "running"
        self.timer_big.configure(text=big, fg=T["accent"] if state == "running" else T["ink"])
        self.timer_sub.configure(text=sub)
        if state != self.timer_state:
            self.timer_state = state
            for ch in self.timer_btns.winfo_children():
                ch.destroy()
            b = self.timer_btns
            if state == "idle":
                Pill(b, T, "Start focus", command=lambda: P.start("focus"), kind="primary").pack(side="left")
                Pill(b, T, "Short break", command=lambda: P.start("short"), kind="ghost").pack(side="left", padx=6)
                Pill(b, T, "Long break", command=lambda: P.start("long"), kind="ghost").pack(side="left")
            elif state in ("running", "paused"):
                Pill(b, T, "Resume" if state == "paused" else "Pause", command=P.toggle,
                     kind="primary").pack(side="left")
                Pill(b, T, "Skip", command=P.skip, kind="ghost").pack(side="left", padx=6)
                Pill(b, T, "Stop", command=P.stop, kind="ghost").pack(side="left")

    # ---------------------------------------------------------------- Stats
    def page_stats(self, parent):
        T = self.T
        page = tk.Frame(parent, bg=T["bg"])
        tiles = tk.Frame(page, bg=T["bg"])
        tiles.pack(fill="x")
        self.stat_labels = {}
        for i, (key, title) in enumerate((("active", "Active today"), ("typing", "Typing today"),
                                          ("keys", "Keystrokes (about)"), ("clicks", "Clicks"))):
            tiles.grid_columnconfigure(i, weight=1, uniform="s")
            c = card(tiles, T, padx=16, pady=12)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 3 else 6))
            label(c, T, title, 9, muted=True).pack(anchor="w")
            v = tk.Label(c, text="0", font=title_font(22), bg=T["card"], fg=T["ink"])
            v.pack(anchor="w")
            self.stat_labels[key] = v
        chart = card(page, T, padx=16, pady=14)
        chart.pack(fill="both", expand=True, pady=(14, 0))
        hdr = tk.Frame(chart, bg=T["card"])
        hdr.pack(fill="x")
        label(hdr, T, "This week", 13, "bold").pack(side="left")
        legend = tk.Frame(hdr, bg=T["card"])
        legend.pack(side="right")
        for col, txt in ((T["accent"], "typing"), (T["track"], "active")):
            sw = tk.Canvas(legend, width=12, height=12, bg=T["card"], highlightthickness=0)
            round_rect(sw, 0, 0, 12, 12, 4, fill=col, outline="")
            sw.pack(side="left", padx=(10, 4))
            label(legend, T, txt, 9, muted=True).pack(side="left")
        self.chart = tk.Canvas(chart, height=260, bg=T["card"], highlightthickness=0)
        self.chart.pack(fill="both", expand=True, pady=(8, 0))
        self.chart.bind("<Configure>", lambda e: self.draw_chart())
        label(chart, T, "Counts only. Desktop Pests notices that you type or click, never what -- nothing about "
                        "your keys, windows or files is read or stored.", 8, muted=True).pack(anchor="w", pady=(6, 0))
        return page

    def draw_chart(self):
        if "stats" not in self.pages:
            return
        T, cv = self.T, self.chart
        cv.delete("all")
        week = self.app.stats.week()
        W, H = max(cv.winfo_width(), 300), max(cv.winfo_height(), 160)
        top_m = max(60, max(a for _, a, _, _, _ in week))
        n = len(week)
        slot = W / n
        bw = min(46, slot * 0.5)
        base = H - 26
        for frac in (0.5, 1.0):
            y = base - (base - 18) * frac
            cv.create_line(0, y, W, y, fill=T["line"], dash=(2, 4))
            cv.create_text(W, y - 2, text=mins(top_m * frac), anchor="se", font=font(8), fill=T["muted"])
        for i, (day, active, typing, keys, clicks) in enumerate(week):
            x = slot * i + slot / 2
            ha = (base - 18) * active / top_m
            ht = (base - 18) * typing / top_m
            if ha > 1:
                round_rect(cv, x - bw / 2, base - ha, x + bw / 2, base, min(10, bw / 2), fill=T["track"], outline="")
            if ht > 1:
                round_rect(cv, x - bw / 2, base - ht, x + bw / 2, base, min(10, bw / 2), fill=T["accent"],
                           outline="")
            today = i == n - 1
            cv.create_text(x, base + 14, text="Today" if today else day, font=font(9, "bold" if today else "normal"),
                           fill=T["ink"] if today else T["muted"])
            if active >= 1:
                cv.create_text(x, base - ha - 9, text=mins(active), font=font(8), fill=T["muted"])

    def refresh_stats(self):
        if "stats" not in self.pages:
            return
        d = self.app.stats.today()
        self.stat_labels["active"].configure(text=mins(d["active"] / 60))
        self.stat_labels["typing"].configure(text=mins(d["typing"] / 60))
        self.stat_labels["keys"].configure(text=f"{int(d['keys']):,}")
        self.stat_labels["clicks"].configure(text=f"{int(d['clicks']):,}")
        self.draw_chart()

    # ---------------------------------------------------------------- Weather
    def page_weather(self, parent):
        self.weather_page = WeatherPage(self, parent)
        return self.weather_page.frame

    # ---------------------------------------------------------------- Settings
    def page_settings(self, parent):
        self.settings_page = SettingsPage(self, parent)
        return self.settings_page.frame

    # ---------------------------------------------------------------- refresh
    def refresh(self, once=False):
        if self.win is None or not self.win.winfo_exists():
            return
        app, T = self.app, self.T
        out = [c for c in app.critters.values() if not c.departing]
        inv = app.inventory()
        d = app.stats.today()
        bits = ["snoozing" if app.snoozed() else f"{len(out)} pest{'s' if len(out) != 1 else ''} out",
                f"{sum(inv.values())} snacks",
                f"{mins(d['active'] / 60)} active today"]
        self.summary.configure(text="  ·  ".join(bits))
        if self.tab == "pests" and hasattr(self, "crew_btn"):
            home = app.everyone_home()
            self.crew_btn.set_text("Bring everyone back" if home else "Send everyone home")
            self.crew_btn.kind = "primary" if home else "ghost"
            self.crew_btn.draw()
            if app.snoozed():
                left = int((app.snooze_until - time.time()) / 60) + 1
                self.snooze_text.configure(text=f"zzz  Everyone's snoozing ({left} min left)")
                if not self.snooze_bar.winfo_ismapped():
                    self.snooze_bar.pack(side="left", fill="x", expand=True, padx=(0, 10))
            elif self.snooze_bar.winfo_ismapped():
                self.snooze_bar.pack_forget()
        if self.tab == "pests":
            for pid, r in self.rows.items():
                c = app.critters.get(pid)
                is_out = c is not None and not c.departing
                r["out"].set_text("Send home" if is_out else "Bring out")
                r["out"].kind = "ghost" if is_out else "primary"
                r["out"].draw()
                self.draw_bars(pid)
                r["status"].configure(text=app.pest_mood(pid, c))
        if self.tab == "snacks":
            for item, lab in self.tiles.items():
                lab.configure(text=str(inv.get(item, 0)), fg=T["ink"] if inv.get(item, 0) else T["muted"])
            if hasattr(self, "earn_bar"):
                cv = self.earn_bar
                cv.delete("all")
                prog = app.stats.data().get("earn", 0.0) / 1800
                cv.create_text(0, 0, anchor="nw", font=font(8), fill=T["muted"],
                               text=f"Next active-time snack in {max(1, int(30 - prog * 30))} min")
                bar(cv, 0, 18, 300, 8, prog, T["accent2"], T["track"])
        if self.tab == "tools":
            self.refresh_timer()
            if once:
                self.refresh_todo()
        if self.tab == "weather" and hasattr(self, "weather_page"):
            self.weather_page.refresh()
        if self.tab == "stats" and (once or int(time.time()) % 5 == 0):
            self.refresh_stats()
        if not once:
            self.win.after(1000, self.refresh)


class SettingsPage:
    """Every setting, applied as soon as you change it."""

    def __init__(self, den, parent):
        self.den, self.app = den, den.app
        T, s = den.T, self.app.settings
        self.T = T
        self.v = {}
        sa = self.frame = ScrollArea(parent, T)
        cols = tk.Frame(sa.inner, bg=T["bg"])
        cols.pack(fill="both", expand=True)
        cols.grid_columnconfigure(0, weight=1, uniform="c")
        cols.grid_columnconfigure(1, weight=1, uniform="c")
        left = tk.Frame(cols, bg=T["bg"])
        right = tk.Frame(cols, bg=T["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        self.col = left

        sec = self.section("Look")
        label(sec, T, "Appearance", 9, muted=True).pack(anchor="w", pady=(0, 2))
        self.v["appearance"] = tk.StringVar(value=s["appearance"])
        Segmented(sec, T, [("auto", "Match Windows"), ("light", "Light"), ("dark", "Dark")], self.v["appearance"],
                  lambda v: self.app.root.after_idle(lambda: self.app.set_appearance(v))).pack(anchor="w")
        if s["style"] == "cyber":
            label(sec, T, "The Cyberpunk style is always dark.", 8, muted=True).pack(anchor="w", pady=(2, 0))
        label(sec, T, "Art style (the whole app follows it)", 9, muted=True).pack(anchor="w", pady=(10, 2))
        self.v["style"] = tk.StringVar(value=s["style"])
        Segmented(sec, T, self.app.styles, self.v["style"], self.set_style).pack(anchor="w")
        label(sec, T, "Size", 9, muted=True).pack(anchor="w", pady=(10, 2))
        self.v["size"] = tk.StringVar(value=s["size"])
        sizes = [(k, k.title()) for k in ("small", "medium", "large")]
        Segmented(sec, T, sizes, self.v["size"], lambda v: self.app.set_size(v)).pack(anchor="w")

        sec = self.section("Your pests")
        self.toggle(sec, "chatty", "Speech bubbles")
        self.toggle(sec, "calm", "Calm mode", "They move less and only talk when you poke them.")
        self.toggle(sec, "react_input", "React to typing and clicks",
                    "They type along and glance at clicks. Only notices that you type -- never what.")
        self.toggle(sec, "needs", "Needs", "Hunger, thirst and energy. Feed them from the Snacks tab.")
        self.toggle(sec, "real_trash", "Recycle Bin jokes", "Reads deleted file names only; nothing is opened.")

        sec = self.section("Where they live")
        self.v["topmost"] = tk.StringVar(value="front" if s["topmost"] else "behind")
        Segmented(sec, T, [("behind", "Behind my windows"), ("front", "In front of everything")], self.v["topmost"],
                  lambda v: self.set("topmost", v == "front")).pack(anchor="w", pady=(0, 6))
        self.toggle(sec, "clear_of_icons", "Keep the weather off my desktop icons",
                    "Rain, snow, fog and clouds pass behind them.")
        self.toggle(sec, "ground", "Mossy taskbar")
        self.v["monitors"] = tk.StringVar(value=s["monitors"])
        n = len(self.app.monitors)
        label(sec, T, f"Monitors ({n} found)", 9, muted=True).pack(anchor="w", pady=(8, 2))
        Segmented(sec, T, [("primary", "Main monitor"), ("all", "All monitors")], self.v["monitors"],
                  lambda v: self.set("monitors", v)).pack(anchor="w")

        self.col = right
        sec = self.section("Pomodoro timer")
        self.toggle(sec, "pomodoro_enabled", "Enabled")
        self.number(sec, "pomo_work", "Focus for", "minutes")
        self.number(sec, "pomo_short", "Short break", "minutes")
        self.number(sec, "pomo_long", "Long break", "minutes")
        self.number(sec, "pomo_long_every", "Long break after every", "pomodoros", 1, 12)
        self.toggle(sec, "pomo_auto_breaks", "Start breaks automatically")
        self.toggle(sec, "pomo_auto_focus", "Start the next focus automatically")
        self.toggle(sec, "pomo_quiet", "Pests stay quiet while you focus")
        self.toggle(sec, "pomo_badge", "Show the timer badge")

        sec = self.section("Reminders")
        self.toggle(sec, "hydration_enabled", "Hydration reminder")
        self.number(sec, "hydration_minutes", "Every", "minutes")
        self.toggle(sec, "hydration_on_clock", "Line up with the clock", "60 = the top of every hour.")
        self.toggle(sec, "movement_enabled", "Movement reminder")
        self.number(sec, "movement_minutes", "Every", "minutes")
        self.toggle(sec, "movement_on_clock", "Line up with the clock", "30 = on the hour and half hour.")
        self.toggle(sec, "todo_enabled", "To-do list")
        self.number(sec, "todo_nag_minutes", "Nudge me about open tasks every", "min (0 = never)", 0, 480)

        sec = self.section("Startup")
        if hasattr(self.app, "startup_enabled"):
            self.v["startup"] = tk.BooleanVar(value=bool(self.app.startup_enabled()))
            Toggle(sec, T, "Start with Windows", self.v["startup"],
                   lambda on: self.app.set_startup(on) if hasattr(self.app, "set_startup") else None).pack(
                fill="x", pady=4)
        self.toggle(sec, "hide_fullscreen", "Duck out of fullscreen apps", "Games, videos and slideshows.")
        self.toggle(sec, "splash", "Splash screen at startup", "The logo, with Release the Pests and Cancel.")

    def section(self, title):
        T = self.T
        c = card(self.col, T, padx=16, pady=12)
        c.pack(fill="x", pady=(0, 14))
        label(c, T, title, 12, "bold").pack(anchor="w", pady=(0, 6))
        return c

    def toggle(self, parent, key, text, sub=None):
        if key not in self.app.settings:
            return
        self.v[key] = tk.BooleanVar(value=bool(self.app.settings[key]))
        Toggle(parent, self.T, text, self.v[key], lambda on, k=key: self.set(k, on), sub=sub).pack(fill="x", pady=4)

    def number(self, parent, key, before, after, lo=1, hi=480):
        T = self.T
        row = tk.Frame(parent, bg=T["card"])
        row.pack(fill="x", pady=3, padx=(48, 0))
        label(row, T, before, 9).pack(side="left")
        self.v[key] = tk.StringVar(value=str(self.app.settings[key]))
        sp = tk.Spinbox(row, from_=lo, to=hi, width=4, textvariable=self.v[key], font=font(9), relief="flat",
                        bg=T["card2"], fg=T["ink"], buttonbackground=T["card2"], insertbackground=T["ink"],
                        highlightthickness=0, command=lambda k=key: self.set_number(k, lo, hi))
        sp.pack(side="left", padx=6)
        sp.bind("<FocusOut>", lambda e, k=key: self.set_number(k, lo, hi))
        sp.bind("<Return>", lambda e, k=key: self.set_number(k, lo, hi))
        label(row, T, after, 9, muted=True).pack(side="left")

    def set(self, key, value):
        self.app.settings[key] = value
        self.app.settings_changed()

    def set_number(self, key, lo, hi):
        try:
            val = max(lo, min(hi, int(float(self.v[key].get()))))
        except ValueError:
            val = self.app.settings[key]
        self.v[key].set(str(val))
        if val != self.app.settings[key]:
            self.set(key, val)

    def set_style(self, style):
        self.app.settings["style"] = style
        self.app.settings_changed()              # rebuilds this window in the new look

    def save(self):
        """Apply everything in self.v at once (used by older callers and tests)."""
        s = self.app.settings
        for key, var in self.v.items():
            if key in ("style", "size", "startup", "appearance"):
                continue
            val = var.get()
            if key == "topmost":
                val = val == "front" if isinstance(val, str) else bool(val)
            elif isinstance(DEFAULTS.get(key), bool):
                val = bool(val)
            elif isinstance(DEFAULTS.get(key), int):
                try:
                    val = max(0, min(480, int(float(val))))
                except ValueError:
                    val = s[key]
            s[key] = val
        self.app.settings_changed()


WEATHER_LOOK_DEFAULTS = {k: DEFAULTS[k] for k in (
    "weather_rain_look", "weather_amount", "weather_speed", "weather_wind_mode", "weather_wind", "weather_depth",
    "weather_clouds", "weather_splashes", "weather_glass", "weather_pile", "weather_rays", "weather_rainbow", "weather_night",
    "mix_fog", "mix_wind", "mix_leaves", "mix_petals", "weather_frost", "weather_near", "weather_shelter")}


class WeatherPage:
    """Where the weather comes from and how it looks: amount, speed, wind, depth, things to mix in, and which
    extras to show. Changes apply as soon as you let go."""

    def __init__(self, den, parent):
        self.den, self.app = den, den.app
        T, s = den.T, self.app.settings
        self.T = T
        self.v = {}
        sa = self.frame = ScrollArea(parent, T)
        cols = tk.Frame(sa.inner, bg=T["bg"])
        cols.pack(fill="both", expand=True)
        cols.grid_columnconfigure(0, weight=1, uniform="c")
        cols.grid_columnconfigure(1, weight=1, uniform="c")
        left = tk.Frame(cols, bg=T["bg"])
        right = tk.Frame(cols, bg=T["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        # where it comes from
        sec = self.section(left, "Weather")
        self.choices = [("off", "Off"), ("local", "Live, for my location")] + WEATHER_MODES
        self.src = tk.StringVar(value=dict(self.choices).get(s["weather"], "Off"))
        row = tk.Frame(sec, bg=T["card"])
        row.pack(fill="x", pady=(0, 6))
        mb = tk.Menubutton(row, textvariable=self.src, font=font(10), bg=T["card2"], fg=T["ink"], relief="flat",
                           padx=12, pady=5, cursor="hand2", activebackground=T["line"], indicatoron=False, width=22,
                           anchor="w")
        m = tk.Menu(mb, tearoff=0, bg=T["card"], fg=T["ink"], activebackground=T["accent"],
                    activeforeground=T["accent_ink"], font=font(9))
        for k, lab in self.choices:
            m.add_command(label=lab, command=lambda l=lab: (self.src.set(l), self.apply_source()))
            if k == "local":
                m.add_separator()
        mb.configure(menu=m)
        mb.pack(side="left")
        Pill(row, T, "Set my location...", command=self.app.place_win.open, small=True, kind="ghost").pack(
            side="left", padx=8)
        self.place = label(sec, T, "", 9, muted=True)
        self.place.pack(anchor="w")
        self.now = label(sec, T, "", 10, "bold")
        self.now.pack(anchor="w", pady=(4, 0))
        self.toggle(sec, "weather_sky", "Show weather effects", "Rain, snow and the rest, across the screen.")

        # how it looks
        sec = self.section(left, "How it looks")
        label(sec, T, "Rain looks like", 10).pack(anchor="w", pady=(0, 2))
        self.v["weather_rain_look"] = tk.StringVar(value=s["weather_rain_look"])
        Segmented(sec, T, [("streaks", "Soft streaks"), ("drops", "Drops")], self.v["weather_rain_look"],
                  lambda v: self.set("weather_rain_look", v)).pack(anchor="w", pady=(0, 6))
        self.slider(sec, "weather_amount", "Amount", 0.25, 2.0, lambda v: f"{v * 100:.0f}%", 0.05,
                    ("a sprinkle", "a downpour"))
        self.slider(sec, "weather_speed", "Falling speed", 0.5, 1.5, lambda v: f"{v * 100:.0f}%", 0.05,
                    ("gentle", "fast"))
        label(sec, T, "Depth", 10).pack(anchor="w", pady=(10, 2))
        self.v["weather_depth"] = tk.StringVar(value=s["weather_depth"])
        Segmented(sec, T, [("flat", "Flat"), ("normal", "Normal"), ("deep", "Deep")], self.v["weather_depth"],
                  lambda v: self.set("weather_depth", v)).pack(anchor="w")
        label(sec, T, "Deep adds lots of small, far-away drops and flakes.", 8, muted=True).pack(anchor="w")
        label(sec, T, "Wind", 10).pack(anchor="w", pady=(10, 2))
        self.v["weather_wind_mode"] = tk.StringVar(value=s["weather_wind_mode"])
        Segmented(sec, T, [("auto", "Follow the forecast"), ("manual", "My own")], self.v["weather_wind_mode"],
                  self.set_wind_mode).pack(anchor="w", pady=(0, 6))
        self.wind = self.slider(sec, "weather_wind", "Direction and strength", -1.0, 1.0, self.wind_text, 0.05,
                                ("\u2190 blowing left", "blowing right \u2192"))
        self.wind.set_enabled(s["weather_wind_mode"] == "manual")

        sec = self.section(left, "Mix in")
        label(sec, T, "Add these to whatever the weather is doing.", 8, muted=True).pack(anchor="w", pady=(0, 4))
        grid = tk.Frame(sec, bg=T["card"])
        grid.pack(fill="x")
        for i, (key, text) in enumerate((("mix_fog", "Fog"), ("mix_wind", "Wind"), ("mix_leaves", "Blowing leaves"),
                                         ("mix_petals", "Blossom petals"))):
            self.v[key] = tk.BooleanVar(value=bool(s[key]))
            Toggle(grid, T, text, self.v[key], lambda on, k=key: self.set(k, on)).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, 20), pady=3)

        # effects and extras
        sec = self.section(right, "Effects")
        self.toggle(sec, "weather_clouds", "Clouds", "A few, along the top of the screen.")
        self.toggle(sec, "weather_splashes", "Splashes and spray", "Where rain and hail land.")
        self.toggle(sec, "weather_glass", "Drops running down the screen")
        self.toggle(sec, "weather_pile", "Snow piles up on the taskbar")
        self.toggle(sec, "weather_windows", "Lands on my windows", "Rain drips, snow settles, leaves gather.")
        self.toggle(sec, "weather_shelter", "Pests take shelter under open windows",
                    "When it rains or snows, they go and stand under a window that hovers above the taskbar.")
        self.toggle(sec, "weather_front", "Over my windows", "Only when pests live in front of everything.")

        self.toggle(sec, "weather_frost", "Frost on freezing days", "Ice ferns creep in from the screen corners.")

        sec = self.section(right, "Extras")
        label(sec, T, "Off unless you want them.", 8, muted=True).pack(anchor="w", pady=(0, 4))
        self.toggle(sec, "weather_near", "Near-camera particles",
                    "A few big drops, flakes or leaves drift past in front of your windows -- never over a "
                    "maximised or full-screen app.")
        self.toggle(sec, "weather_rays", "Sun rays on clear days")
        self.toggle(sec, "weather_rainbow", "A rainbow after the rain")
        self.toggle(sec, "weather_night", "Night sky", "Twinkling stars, the moon in its real phase, shooting stars "
                    "and fireflies.")

        sec = self.section(right, "Performance")
        self.toggle(sec, "weather_battery", "Lighter on battery or Energy Saver")
        self.toggle(sec, "clear_of_icons", "Keep the weather off my desktop icons",
                    "Rain, snow, fog and clouds pass behind them.")
        self.embed = label(sec, T, "", 8, muted=True, wraplength=360, justify="left")
        self.embed.pack(anchor="w", pady=(4, 0))
        foot = tk.Frame(right, bg=T["bg"])
        foot.pack(fill="x")
        Pill(foot, T, "Reset how the weather looks", command=self.reset, kind="ghost", bg=T["bg"]).pack(side="right")
        self.refresh()

    def section(self, col, title):
        T = self.T
        c = card(col, T, padx=16, pady=12)
        c.pack(fill="x", pady=(0, 14))
        label(c, T, title, 12, "bold").pack(anchor="w", pady=(0, 6))
        return c

    def toggle(self, parent, key, text, sub=None):
        self.v[key] = tk.BooleanVar(value=bool(self.app.settings[key]))
        Toggle(parent, self.T, text, self.v[key], lambda on, k=key: self.set(k, on), sub=sub).pack(fill="x", pady=4)

    def slider(self, parent, key, text, lo, hi, fmt, step, ends):
        sl = Slider(parent, self.T, text, lo, hi, float(self.app.settings[key]), fmt=fmt, step=step, ends=ends,
                    on_change=lambda v, k=key: self.set(k, round(v, 2)))
        sl.pack(fill="x", pady=(6, 0))
        return sl

    @staticmethod
    def wind_text(v):
        if abs(v) < 0.05:
            return "still"
        return f"{abs(v) * 100:.0f}% {'right' if v > 0 else 'left'}"

    def set(self, key, value):
        self.app.settings[key] = value
        self.app.settings_changed()

    def set_wind_mode(self, mode):
        self.wind.set_enabled(mode == "manual")
        self.set("weather_wind_mode", mode)

    def apply_source(self):
        s = self.app.settings
        want = {lab: k for k, lab in self.choices}.get(self.src.get(), "off")
        if want == "local" and s["weather_lat"] is None:
            self.app.root.after(100, self.app.place_win.open)
            return
        if want != s["weather"]:
            self.app.weather.refresh_now()
        s["weather"] = want
        if want != "off":
            s["weather_sky"] = True
        self.app.settings_changed()

    def reset(self):
        self.app.settings.update(WEATHER_LOOK_DEFAULTS)
        self.app.settings_changed()
        self.den.rebuild("weather")

    def refresh(self):
        s, app = self.app.settings, self.app
        self.place.configure(text=f"Location: {s['weather_place'] or 'not set'}")
        wx = app.weather.now()
        if s["weather"] == "off":
            text = "Weather is off."
        elif wx is None:
            text = app.weather.status() or "Looking up the weather..."
        else:
            text = app.weather.status() if s["weather"] == "local" else f"Now: {dict(self.choices)[s['weather']]}"
            if wx.wind_x is not None and s["weather"] == "local" and abs(wx.wind_x) > 0.05:
                arrow = "\u2192" if wx.wind_x > 0 else "\u2190"
                text += f"  \u00b7  wind {arrow}"
        self.now.configure(text=text or "")
        rects = app.icon_rects
        if not s["clear_of_icons"] or not app.sky.strips:
            text = ""
        elif PREFS["topmost"] and s["weather_front"]:
            text = "While the weather is over your windows, it can cover icons too."
        elif rects:
            text = f"Keeping clear of {len(rects)} desktop icon{'s' if len(rects) != 1 else ''}."
        elif rects == []:
            text = "No desktop icons showing."
        else:
            text = ""
        self.embed.configure(text=text)

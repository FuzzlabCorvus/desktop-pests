"""
Desktop Pests -- Jimothy the short-spined raccoon, a regular raccoon, a possum, a rat, a stray cat,
a crow, a magpie and a seagull living on your taskbar.

  raccoons  wander, nap, dig through the trash can, hide in it or off the edge of the screen
  possum    the same, but plays dead when startled (and faints if you drop it)
  rat       small, fast, nocturnal; hides when startled
  stray cat naps, grooms, and stalks the birds and the rat (then pounces)
  birds     crow, magpie, seagull: strut, peck, fly around, raid the can from the lid, fly off when startled

On Windows, whatever they dig out of the trash is named after real items in your Recycle Bin
(names only; nothing is opened, restored or deleted -- switch it off in the menu).

Run:     pythonw desktop_pests.pyw
Needs:   Python 3.8+ with tkinter (the standard python.org installer has it). Nothing else.

Controls
  left-click        pet (or wake / poke a "dead" possum)
  drag              pick up (crows glide back down; others fall -- fling them if you like)
  drop on the can   raccoons and possums dive in
  fast mouse swipe  startles whoever is nearby
  right-click       menu: orders, which pests are out, settings, quit
  drag the can      move the shared trash can
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # so pestkit is found however this is started

from pestkit import *            # noqa: F401,F403  (re-exported for tools and tests)
from pestkit.app import App

def selftest(out):
    """Used by the release build: the packaged app can import every module and find its art."""
    import json
    import pestkit
    mods = sorted(m for m in sys.modules if m.startswith("pestkit."))
    pests = pestkit.available_pests()
    styles = [s for s, _ in pestkit.available_styles()]
    ok = len(mods) >= 12 and "jimothy" in pests and "cyber" in styles and \
        os.path.exists(os.path.join(pestkit.pets_dir(), "_items", "pet.json"))
    report = {"ok": ok, "version": pestkit.VERSION, "modules": mods, "pests": pests, "styles": styles}
    try:
        report["behind_icons"] = behind_icons_probe(pestkit)
    except Exception as e:                       # informational only; never fails the self-test
        report["behind_icons"] = {"error": repr(e)}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f)


def behind_icons_probe(pk):
    """Windows only: can an overlay be tucked behind the desktop icons here, and where does it end up?"""
    if not pk.IS_WIN:
        return {"skipped": "not Windows"}
    import ctypes
    import platform
    import tkinter as tk
    u = ctypes.windll.user32

    def cls(h):
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, buf, 64) if h else None
        return buf.value if h else None
    root = tk.Tk()
    root.withdraw()
    win = pk.make_overlay(root)
    win.geometry("50x50+10+10")
    root.update()
    host, below = pk.wallpaper_layer()
    ok = pk.embed_behind_icons(win)
    h = pk.overlay_hwnd(win)
    info = {"windows": platform.version(), "host": cls(host), "below": cls(below), "embedded": ok,
            "parent": cls(u.GetParent(h)) if h else None,
            "next_sibling_after_icons": cls(u.GetWindow(below, 2)) if below else None,
            "we_are_below_icons": bool(below and u.GetWindow(below, 2) == h)}
    root.destroy()
    return info


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
    else:
        App().run()

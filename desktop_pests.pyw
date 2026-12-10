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
        report["icons"] = len(pestkit.desktop_icon_rects() or [])       # informational only
    except Exception as e:
        report["icons"] = repr(e)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
    else:
        from pestkit.ui import already_running
        if not already_running():          # started again while running: the running copy wakes up instead
            App().run()

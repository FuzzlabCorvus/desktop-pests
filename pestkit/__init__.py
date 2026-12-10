"""pestkit: the engine behind Desktop Pests.

Modules, from the bottom up (each only imports from the ones above it):
  core     paths, settings, screen geometry, Win32 overlay plumbing
  theme    the look of every window: palettes per art style, rounded buttons, toggles, tabs
  activity notices that you type or click (never what) and keeps daily activity stats
  sprites  sprite sheets, animation, sprite windows, speech bubbles
  can      the shared trash can
  weather  forecast, sky overlay, mossy taskbar
  needs    needs, personalities, snacks on the desktop
  critter  a pest's behaviour
  tools    reminders, Pomodoro, to-do list
  den      the Pest Den: the home window (pests, snacks, tools, stats, settings)
  pictures pets made from a single picture
  ui       tray, About, first run
  app      ties it all together and runs the main loop
"""
from .core import *       # noqa: F401,F403
from .theme import *      # noqa: F401,F403
from .activity import *   # noqa: F401,F403
from .sprites import *    # noqa: F401,F403
from .can import *        # noqa: F401,F403
from .weather import *    # noqa: F401,F403
from .needs import *      # noqa: F401,F403
from .critter import *    # noqa: F401,F403
from .tools import *      # noqa: F401,F403
from .den import *        # noqa: F401,F403
from .pictures import *   # noqa: F401,F403
from .ui import *         # noqa: F401,F403
from .app import *        # noqa: F401,F403

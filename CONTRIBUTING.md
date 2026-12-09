# Contributing to Desktop Pests

Thanks for helping! Artists, coders, writers and testers are all welcome.

## Ways to help

- **Art**: redraw a pest, add a new pest, or create a whole new art style. Start with [ART_GUIDE.md](ART_GUIDE.md).
- **Writing**: what the pests say lives in `lines` in each `pets/<pest>/pet.json`. More jokes, better jokes.
- **Code**: behaviours, features and bug fixes, all in `desktop_pests.pyw`.
- **Testing**: try it on your Windows setup (multiple monitors, display scaling, taskbar in odd places) and report
  what breaks. Attach `%APPDATA%\DesktopPests\error.log` if there is one.

Not sure where to start? Look for issues labelled **good first issue** or **art wanted**, or open an issue to say hi.

## Running it

```
git clone https://github.com/FuzzlabCorvus/desktop-pests.git
cd desktop-pests
pythonw desktop_pests.pyw        # Windows (or double-click run.bat)
python3 desktop_pests.pyw        # macOS / Linux: works, but without see-through windows
```

The app needs only Python 3.8+ with Tkinter. The art tools need `pip install pillow numpy`.

## How changes get in

1. Open an issue first for anything bigger than a small fix, so we can agree on the direction (and nobody draws the
   same pest twice).
2. Make a branch (or fork the repo if you're not a collaborator yet): `art/possum-redraw`, `feature/tray-icon`,
   `fix/multi-monitor`, ...
3. Before pushing:
   - `python tools/check_assets.py` (art)
   - `python -m py_compile desktop_pests.pyw` (code)
4. Open a pull request and fill in the template. Screenshots or GIFs are very welcome for anything visual.

GitHub automatically checks every pull request: the code must compile and all art must pass `check_assets.py`.

## Ground rules

- **The app stays dependency-free**: standard library + Tkinter only, so it runs from a plain Python install.
  Tools in `tools/` may use Pillow and numpy.
- **Keep it kind.** Pests are cheeky, never mean. No content you wouldn't want on a coworker's screen.
- **Jimothy is a real raccoon.** He's portrayed affectionately, his shape is never mocked, and nobody is encouraged to
  seek him out or feed wildlife.
- **Only contribute work you have the rights to.** No traced or copied art, no characters from other games or shows.
- **Say if you used AI.** The project discloses AI-generated content on its store page. Mention in your pull request
  if any of your contribution (code, art or text) was AI-generated, so the disclosure stays accurate.

## Licensing

By contributing, you agree that your contribution is released under the project's license (see [LICENSE](LICENSE)),
and you'll be credited in [CREDITS.md](CREDITS.md) (add yourself in your pull request).

## Code of conduct

Everyone taking part agrees to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

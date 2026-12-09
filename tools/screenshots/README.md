# Store-page screenshots

`docs/screenshots/screenshot-*.png` are 1920x1080 composites: the real app runs each scene, and its sprites,
speech bubbles, Pomodoro badge and to-do window are placed onto an invented desktop (wallpaper, app windows and a
generic taskbar drawn by `make_screens.py`).

Rebuild them on Linux (needs Xvfb, ImageMagick's `import`, Python with Tk, Pillow and numpy):

```sh
mkdir -p /tmp/shots
for s in focus fire murder; do
  xvfb-run -a -s "-screen 0 1920x1032x24" python3 tools/screenshots/shot_scene.py . $s /tmp/shots
done
python3 tools/screenshots/make_screens.py /tmp/shots . docs/screenshots
```

The capture screen is 1032 px tall so the pests stand on the 48 px taskbar that's added afterwards.
`shot_scene.py` overwrites `~/.config/DesktopPests/settings.json`, so run it with a throwaway `HOME`.

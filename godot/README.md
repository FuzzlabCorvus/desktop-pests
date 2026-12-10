# Desktop Pests: Godot version

The next major version of Desktop Pests, built on **Godot 4 (C#)**. The Python/Tkinter app in the repo root stays
the shipping version until this one catches up.

Why Godot: real per-pixel transparency (soft edges, glows, faint rain), GPU rendering for weather with thousands of
particles, and C# for both the Windows calls the app needs and the music engine.

## How it works

- One borderless, transparent window covers the main monitor's work area (everything but the taskbar). Pests,
  the can and the weather all draw into it.
- Clicks pass through it to your windows (`WS_EX_LAYERED | WS_EX_TRANSPARENT`), except while the cursor is on a
  pest's visible pixels or one is being carried: then the overlay takes the click. That switch happens every frame.
  (Godot's own "mouse passthrough" can't do this on Windows: it only passes clicks within the app, or clips drawing.)
- The rain is simulated in C# and drawn as one instanced mesh, so 10,000 drops cost well under a millisecond.
  Every frame the app reads where the windows are (positions only, never titles or contents) and builds a "roof
  map", so rain lands on a window's top edge, even while you drag it.
- Default renderer: Compatibility (OpenGL, falling back to ANGLE/Direct3D). It's the lightest for an always-on
  app. D3D12 (Mobile / Forward+) also works.

## Open it in the Godot editor

1. Use **Godot 4.7.2 .NET** (the download labelled ".NET" / "C#"; the standard edition can't run C# projects), and
   install the **.NET 8 SDK** from Microsoft.
2. In the Project Manager choose **Import**, then pick `godot/project.godot` in this repo (not the repo's root).
3. Press Play. In the editor's Game tab it runs as a preview with a pretend window for the rain. To see the real
   thing (a see-through layer over your desktop), turn off **Embed Game on Next Play** in the Game tab, or run it
   from the command line below. Quit it from Jimothy's right-click menu, or the editor's Stop button.

## Build and run

    dotnet build godot/DesktopPests.csproj
    Godot_v4.7.2-stable_mono_win64.exe --path godot                 # run
    Godot_v4.7.2-stable_mono_win64.exe --path godot -- --rain=2     # a downpour

Test switches (after `--`): `--status=file.json` (writes state twice a second), `--quit-after=SECONDS`,
`--fake-window=x,y,w,h` (a pretend window for runs without Windows), `--shot=file.png`, `--pest-x=X`,
`--no-layered`.

Art comes from the shared `pets/` folder: `python godot/tools/sync_art.py`.

The **Godot probe** workflow builds it and checks it on Windows 11 / Server 2025 and Server 2022 under four
renderers: transparency, click-through, rain on windows, the pest menu, dragging.

## Porting plan

- [x] **1. Foundation:** transparent click-through overlay, Jimothy walking/dragging/falling, GPU rain on windows,
  Windows CI with screenshots.
- [ ] **2. Pests and the can:** all pests and art styles, the full behaviour set (dig, hide, nap, peek, birds
  flying and perching, typing along, needs, snacks), speech bubbles, the trash can and containers, multi-monitor,
  behind-windows mode, full-screen ducking.
- [ ] **3. Shell:** tray icon (Godot `StatusIndicator`), single instance, start with Windows, splash, the
  right-click menu, settings storage (reads the Python version's settings.json so nothing is lost).
- [ ] **4. Pest Den:** the window with Pests, Snacks, Tools, Weather, Stats and Settings, in Godot UI with the same
  light and dark themes.
- [ ] **5. Weather:** live forecast, all moods, snow, fog, wind, frost, night sky, near-camera layer, window water,
  shelter, now with real transparency and shaders.
- [ ] **6. Music:** the Ambient Machine engine ported to C# (`AudioStreamGenerator`), driven by weather, time of day
  and activity, checked sample-for-sample against the JavaScript engine.
- [ ] **7. Ship:** export to a single .exe in CI, MSIX package for the Microsoft Store, migration from the Python
  version.

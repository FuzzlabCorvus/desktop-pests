# Desktop Pests: Godot version

The next major version of Desktop Pests, built on **Godot 4 (C#)**. The Python/Tkinter app in the repo root stays
the shipping version until this one catches up.

Why Godot: real per-pixel transparency (soft edges, glows, faint rain), GPU rendering for weather with thousands of
particles, and C# for both the Windows calls the app needs and the music engine.

## How it works

- **One overlay window per monitor**, covering its work area (everything but the taskbar): pests, the can, snacks,
  speech bubbles, the timer badge and the mossy taskbar draw into it. The main Godot window is only an anchor
  (1x1, off screen, out of the taskbar).
- Clicks pass through the overlays to your windows (`WS_EX_LAYERED | WS_EX_TRANSPARENT`), except while the cursor
  is on something of ours (a pest's visible pixels, the can, a bubble, the badge) or a drag is under way. That
  switch happens every frame. (Godot's own "mouse passthrough" can't do this on Windows.)
- **Weather has windows of its own** (one per monitor, always click-through), so it can sit over your windows
  ("In front of everything" with the weather in front) or only on the desktop, behind the pests, with holes
  over the desktop icons (a window region). The optional near-camera layer is a third, always-on-top window.
  Particles are simulated in C# and drawn with one instanced mesh per texture. Rain, snow, leaves and petals
  land on window tops (positions are read every frame, never titles or contents).
- Everything works in Windows' own screen coordinates, like the Python version (Godot measures its window
  positions from a different corner, which is only used to place our own windows).
- **Settings** live in the same `%APPDATA%\DesktopPests\settings.json` (and `todo.json`, and picture pets in
  `pets\`) as the Python version, so switching keeps your pests, snacks, notes and preferences. Both versions use
  the same single-instance lock and tray window class: starting one while the other runs wakes the running one.
- Default renderer: Compatibility (OpenGL via ANGLE/Direct3D), the lightest for an always-on app. D3D12 works too.

## Code map

| Folder | What's there |
| --- | --- |
| `src/App.cs` | the main loop, monitors, snooze, snacks and needs, murder, layering, toggles, quitting |
| `src/Core` | settings (shared JSON), Windows calls |
| `src/Gfx` | art loading (pixel and painted), overlays and click routing, speech bubbles, palettes |
| `src/Pests` | a pest's whole behaviour (`Critter`), the can, needs and snacks, pets from a picture |
| `src/Weather` | the forecast (Open-Meteo), the weather effects, the sprite batcher |
| `src/Shell` | tray icon and single instance, input watcher and stats, Recycle Bin names, desktop icon positions, reminders, focus timer, to-do |
| `src/Ui` | the right-click menu, the Pest Den, splash, setup, about, location, the UI kit |
| `src/Music` | the music: AMELIA's engine (`native/`, the AmbientAMY firmware on the AMY synth, called through `Amelia.cs`), the Ambient Machine engine in C# as the fallback, how the desktop drives them, and the sound effects (`Sfx.cs`, synthesized, in the music's key) |
| `native` | AMELIA's engine as a library: firmware sources, AMY build script, prebuilt `amelia.dll` / `libamelia.so` (see `native/README.md`) |

## Open it in the Godot editor

1. Use **Godot 4.7.2 .NET** (the download labelled ".NET" / "C#"; the standard edition can't run C# projects), and
   install the **.NET 8 SDK** from Microsoft.
2. In the Project Manager choose **Import**, then pick `godot/project.godot` in this repo (not the repo's root).
3. Press Play. In the editor's Game tab it runs as a preview with a pretend window for the rain. To see the real
   thing (a see-through layer over your desktop), turn off **Embed Game on Next Play** in the Game tab, or run it
   from the command line below. Quit it from Jimothy's right-click menu, or the editor's Stop button.

## Build and run

    python godot/tools/sync_art.py                                  # copy the art from pets/ (pixel + painted)
    dotnet build godot/DesktopPests.csproj
    Godot_v4.7.2-stable_mono_win64.exe --path godot                 # run

Test switches (after `--`): `--status=file.json` (a JSON report twice a second), `--quit-after=SECONDS`,
`--no-splash`, `--no-intro`, `--weather=rain|snow|blizzard|fog|...`, `--pests=jimothy,crow`,
`--fake-window=x,y,w,h` (a pretend window for the weather, on machines without real ones),
`--open=den:TAB|menu|about|place`, `--shot=file.png` with `--shot-at=SECONDS` (saves every window).
Point `APPDATA` somewhere else to run with a separate settings folder.

The **Godot probe** workflow checks it on a real Windows desktop: click-through, rain stopping on a window, the
pest menu, dragging, the tray icon, music, a second copy waking the first, behind-windows snow with the Den open,
and the D3D12 renderer. **Godot build** exports `DesktopPests.exe` and uploads a zip.

## Porting plan

- [x] **1. Foundation:** transparent click-through overlay, GPU particles, Windows CI with screenshots.
- [x] **2. Pests and the can:** all eight pests in pixel and painted art, the full behaviour set (dig, hide, nap,
  peek, play dead, hunt, birds flying and perching, typing along, needs, snacks, shelter from the rain, fire),
  speech bubbles, the can / dumpster / wheelie bin, Commit Murder, multi-monitor travel, behind-windows mode,
  full-screen ducking, pets from a picture.
- [x] **3. Shell:** tray icon with notifications, single instance, start with Windows, splash, first-run setup,
  the right-click menu, snooze, reminders, focus timer and badge, to-do, sticky note, activity stats, shared
  settings.
- [x] **4. Pest Den:** Pests, Snacks (drag one onto the desktop), Tools, Weather, Stats and Settings, in Cozy /
  Warm palettes, light and dark.
- [x] **5. Weather:** live forecast and every mood; rain (streaks or drops, four depths, curtains, splashes,
  ripples, drops on the glass), hail, snow (piles on the taskbar and windows, shaken off when you move one), fog,
  clouds, wind, leaves, petals, frost, the near-camera layer, water and drips on windows, pests sheltering under
  windows, the mossy taskbar. (Sky extras such as rainbows, stars and the moon are left out for now.)
- [x] **6. Music:** the Ambient Machine engine in C#, driven by weather, time of day and activity.
- [x] **6b. AMELIA:** AMELIA's engine (AmbientAMY 0.7.9 on AMY 1.2.210) plays the music: the weather picks the palette and
  air sound, temperature and humidity go in as its room inputs, typing drives the energy. A Music tab in the Den
  (style, parts, tempo, space, following, sound effects). Sound effects for the pests, bubbles and reminders. The
  build puts `amelia.dll` next to the exe; without it the Ambient Machine engine plays.
- [x] **6c. Weather sounds, touch:** rain and wind sounds that follow the weather on screen. Touch screens: an invisible
  layer shaped to the pests over each overlay takes taps, press-and-hold (the menu) and drags (`src/Gfx/TouchCatcher.cs`,
  checked with injected Windows touch input by `tools/probe_touch.py`). Each part of the frame runs on its own, so
  one failing part can't stop the music or the settings.
- [ ] **7. Ship:** Cyberpunk art (being redesigned), MSIX package for the Microsoft Store.

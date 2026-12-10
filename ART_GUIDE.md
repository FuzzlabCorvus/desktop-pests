# Art guide

Everything an artist needs to draw a pest, redraw an existing one, or create a new art style.

## The basics

- Every frame is a **40 x 32 grid**, facing **right**. Pests stand with their feet on **row 29** (counting rows
  from 0 at the top), so they all sit on the taskbar at the same height.
- Every frame comes in two files: `<frame>_r.png` (facing right) and `<frame>_l.png` (facing left).
  Draw the `_r` frames, then run `python tools/mirror_frames.py <folder>` to make the `_l` ones.
- **Pixels must be fully opaque or fully transparent.** The desktop window can't show partial transparency.
  Soft edges, glows or shadows that fade out into nothing will show up as a solid blob or vanish.
  Keep glows *inside* the creature, and give soft art a dark outline (that's what the Painted style does).
- **Never use pure magenta `#FF00FF`.** That exact colour is the "see-through" key, so it becomes a hole.
  `#FE00FF` is fine.
- Save as PNG (RGBA).

Run `python tools/check_assets.py` before you open a pull request. GitHub runs it too and tells you
exactly which file needs fixing.

## Where files go

```
pets/<pest>/pet.json                      behaviour, speech lines, animation list (frame names + speed)
pets/<pest>/frames/<frame>_r.png          pixel art, 40x32 (the app scales it up with crisp pixels)
pets/<pest>/styles/<style>/style.json     {"name": "Painted", "scales": [2, 3, 4, 6]}
pets/<pest>/styles/<style>/frames/<scale>/<frame>_r.png
                                          other styles, drawn at full size: 40*scale x 32*scale
pets/_trashcan/                           the shared trash can (same layout)
```

**Pixel art** is drawn at 40x32 and scaled up by the app. **Other styles** (like Painted) are drawn at their final size,
because smooth art can't be scaled up cleanly. Provide each size listed in `style.json`:

| scale | frame size | used for |
|---|---|---|
| 2 | 80 x 64 | Small |
| 3 | 120 x 96 | Medium |
| 4 | 160 x 128 | Large, or Medium on high-DPI screens |
| 6 | 240 x 192 | Large on high-DPI screens |

Keep the feet on the same ground line as the pixel art: the lowest opaque pixel (including outline) should be on
row `31 * scale - 1`, i.e. the bottom edge of row 30 of the 40x32 grid. `tools/make_painted.py` does this
automatically for generated art.

Tip: paint big (e.g. 640 x 512) and scale down. Missing a size or frame is OK while you work: the app uses the nearest
size it has, and falls back to the pixel-art frame for anything missing.

**A new style** is just a new folder name under `styles/` (e.g. `styles/watercolour/`) for any pests you've drawn.
It appears in the app's *Art style* menu automatically, named after `style.json`'s `"name"`.

## The frames each pest needs

Frame names must match the pest's `pet.json`. These are the standard sets:

**Ground pests** (Jimothy, raccoon, possum, rat, cat)

| frames | what it is |
|---|---|
| `idle_0`, `idle_1`, `idle_blink` | standing still; `_1` is a small tail move, `_blink` has eyes closed |
| `walk_0` ... `walk_3` | walk cycle (also used, faster, for running) |
| `happy_0`, `happy_1` | petted: eyes closed, a little bounce (the app adds a hop) |
| `alert` | startled: eyes wide (possum/cat: hissing; cat: arched back) |
| `stand_0`, `stand_1`, `stand_blink` | looking around (raccoons stand on hind legs, possum/rat sniff, cat sits) |
| `hold_0`, `hold_1` | showing off something found in the trash |
| `dangle_0`, `dangle_1` | picked up by the mouse (scruff, or by the tail for possum/rat) |
| `sleep_0`, `sleep_1` | curled up, breathing |
| `can_dig_0` ... `can_dig_3` | **includes the trash can**: lid off, rump and legs sticking out, trash flying |
| `can_peek_0`, `_1`, `_2`, `_blink` | **includes the trash can**: lid propped up, eyes in the dark (centre, left, right, closed) |
| `dumpster_dig_*`, `dumpster_peek_*`, `bin_dig_*`, `bin_peek_*` | the same, in the dumpster and the wheelie bin |
| possum only: `dead_0`, `dead_1` | playing dead |
| cat only: `groom_0` | licking a paw |

**Birds** (crow, magpie, seagull)

| frames | what it is |
|---|---|
| `idle_0`, `idle_1`, `idle_blink`, `walk_0` ... `walk_3` | as above |
| `hop_0`, `hop_1` | crouch / airborne hop |
| `fly_0`, `fly_1`, `fly_2` | wings up / level / down |
| `peck_0`, `peck_1` | pecking (also used while perched on the can lid) |
| `stand_0`, `stand_1` | looking back / looking around |
| `happy_0`, `happy_1`, `alert`, `hold_0`, `hold_1` | as above (`hold` = something shiny in the beak) |
| `dangle_0`, `dangle_1` | flapping while picked up |
| `sleep_0`, `sleep_1` | fluffed up, head tucked |

**Trash containers** (`pets/_trashcan/`): for each of `can`, `dumpster` and `bin`, an `<kind>_idle` frame and
`<kind>_rattle_0` / `_1`; the dumpster also has `dumpster_fire_0`..`3` and `dumpster_smoke_0`..`2`. The
`"containers"` section of `pets/_trashcan/pet.json` lists them, with each one's menu name and `perch_row` (the row a
perching bird's feet land on). A container can set its own `frame_size`: the dumpster is drawn 1.75x bigger
on a **70x56** frame and the wheelie bin 2x bigger on an **80x64** frame (bottom row on the ground line, as always),
so every `dumpster_*` / `bin_*` frame, including pests' dig / peek frames, has that size with the pest at its normal
size inside. In the pixel frames a normal-size pest sits (15, 10) when digging and (15, 12) when peeking from where it
sits in a 40x32 can frame for the dumpster, and (20, 12) / (20, 10) for the bin. Container frames (including pests' dig / peek frames) are only ever shown facing
right, so styles other than pixel art don't need `_l` versions of them.

`pet.json` also sets `top_row` (where speech bubbles appear), `peek_cols` (how far the head pokes out when peeking
from a screen edge) and `grab` (where the mouse holds the pest).

## Generated art vs hand-made art

The current art is generated by scripts (`tools/make_pests.py` for pixel art, `tools/make_painted.py` for Painted).
**Running a generator overwrites the files it makes.** To replace a pest with hand-made art:

1. Say so in an issue, so nobody regenerates over it.
2. Commit your frames.
3. From then on, regenerate only the other pests: `python tools/make_pests.py raccoon possum` or
   `python tools/make_painted.py crow magpie`.

## Adding a new pest

1. Copy the closest existing pest folder (a ground pest or a bird), rename it, and give it a lowercase id.
2. Edit `pet.json`: `name`, `kind` (`ground` / `bird`), `spook` (`hide` / `play_dead` / `fly_away`),
   `can` (`dig` / `perch`), `nocturnal`, `speeds`, and its speech `lines`. Optional: `"hunts": ["bird", "rat"]`.
3. Replace the frames, then run `tools/check_assets.py`.
4. Add the id to the `order` list in `available_pests()` in `desktop_pests.pyw`, so it's listed in a sensible place.

## Mossy taskbar (`pets/_ground/`)

One seamless tile, `moss`, **128x8** logical px: the bottom row sits on the taskbar's top edge, like the bottom row of
every other frame. The app repeats it along the whole taskbar, so its left and right edges must join up (the
generators draw three copies side by side and keep the middle one). Painted versions go in
`styles/painted/frames/<scale>/moss_r.png` at each scale in that style's `style.json`.

Weather variants of the same tile, all optional (the plain `moss` is used if one is missing): `moss_night`
(brighter glowing mushrooms, fireflies), `moss_wet` (darker, puddles, droplets), `moss_snow` and `moss_leaves`
(autumn leaves, shown when it's windy).

## Art styles

Each style is a folder `pets/<pest>/styles/<style>/` with a `style.json` (`name`, `scales`) and
`frames/<scale>/` PNGs named like the pixel frames. Styles are found automatically, so a new folder shows up in
Settings > Art style. Painted and Cyberpunk ship at scales 2, 3 and 4; the app zooms scale 3 by 2 for the
largest size. A style missing for some pest falls back to that pest's pixel art.

**Cyberpunk** is made from the painted art by `tools/make_cyber.py` (run it after changing any painted art;
`python tools/make_cyber.py crow` does one folder). It regrades the colours to night-time, turns the outline
into a neon tube (cyan on left-facing edges, magenta on right-facing), adds scanlines and a dithered glow, and
keeps bright, saturated pixels (fire, eyes, screens) lit. Hand-made cyberpunk frames are welcome: commit them
and stop running the script on that pest.

## Typing along

Each `pet.json` may have `"typing": {"frames": [a, b], "laptop": [x, bottom]}`: the two frames the pest swaps
between on each keystroke, and where the tiny laptop goes (left edge and bottom row, in logical pixels, for
the right-facing frames; the app mirrors it). The laptop itself is the `laptop` prop in `pets/_items/`. The
raccoons have their own `type_0`/`type_1` poses; the others reuse existing frames.

## Picture pets

Made in the app (`pestkit/pictures.py`) and saved in the user's settings folder, not here. Their smooth frames
live in `styles/_all/` (used for every art style); small pixel-art pictures use plain `frames/`. They have
`"can": "none"`, so they never go in the trash.

## Snacks (`pets/_items/`)

Made by `tools/make_items.py`. Each snack is a 12x12 logical-px sprite in three frames: `<item>_0` whole,
`<item>_1` half eaten, `<item>_2` crumbs (the third bite removes it). Pixel frames go in `frames/`, painted ones
in `styles/painted/frames/<scale>/`, and cyberpunk is generated from those as usual. `pet.json` lists each item
under `"items"` with its `label`, what it `fixes` (`hunger`, `thirst`, `fond`, 0-1) and `favourite_of` (pest
ids). To add a snack, add it to `ITEMS` in `make_items.py`, draw it in `draw_item()`, and re-run both scripts.

## Weather sprites (`pets/_weather/`)

Made by `tools/make_weather.py`, never by hand-editing (change the generator and re-run it). Each sprite is drawn
from the same shapes twice: `frames/<name>.png` is the pixel-style version at 1 px per logical pixel (the app
zooms it like the pests' pixel art), and `styles/painted/frames/<scale>/<name>.png` is the painted version.
Small solid sprites come at painted scales 2, 3, 4 and 6; the big see-through ones listed under `"big"` in
`pet.json` (clouds, fog, sun shafts, rainbow) only at 2 and 3, and the app zooms them 2x for 4 and 6.

As everywhere else, pixels are fully opaque or fully transparent. Translucency is faked with dithering: a
4x4 Bayer pattern on the logical pixel grid in the pixel style, and a tileable blue-noise pattern at full
resolution in the painted style.

Raindrops are `rain_<depth>_<slant>_<length>`: four depths (0 far ... 3 near), nine slants from leaning left to
leaning right (`"slants"` in `pet.json`) and two lengths. Right-leaning drops are anchored at their bottom-right
corner (the head of the drop) and left-leaning ones at the bottom-left. Splashes are a four-frame crown
(`splash_0`-`splash_3`) plus `spray` droplets (and `ice` for hail). Snow is `snow_0` (far specks) to `snow_2`,
`snow_4` (big soft clumps) and `flake_0`-`flake_2`, a crystal turned a little more in each frame so near flakes
tumble.

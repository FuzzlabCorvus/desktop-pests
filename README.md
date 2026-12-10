# Desktop Pests

![All eight pests in Pixel and Painted styles](docs/lineup.png)

![The pests in action](docs/painted-demo.gif)

Little pixel critters that live on your taskbar and help you get through the day:

- **Jimothy**, an unofficial fan tribute to the short-spined, perfectly round raccoon of Ballard, Seattle
- **Regular Raccoon**, a classic trash panda with a long ringed tail
- **Possum**: plays dead when startled, hangs upside-down by its tail when you pick it up, faints if you drop it
- **Rat**: small, quick and nocturnal; scurries off to hide when startled
- **Stray Cat**: a scruffy ginger tabby with a notched ear. Naps, grooms, and stalks the birds and the rat
  before pouncing
- **Crow**, **Magpie** and **Seagull**: strut, peck, fly around the screen, raid the trash can from the lid,
  and fly away when startled. The magpie steals shiny things; the seagull says MINE. The crow can also
  **Commit Murder**: right-click it to flood the screen with a flock that lands, wanders, and slowly drifts away

They wander, nap (on their own schedules: raccoons and possums are night owls, the crow keeps day hours),
hide, and dig through a shared trash can. They also deliver your reminders.

## Run it (Windows)

- **Release download:** unzip `DesktopPests-<version>-windows.zip` anywhere and run `DesktopPests.exe`.
  Keep the `_internal` folder next to it. If Windows SmartScreen says "Windows protected your PC",
  click *More info → Run anyway*. The app isn't code-signed.
- **From source:** install Python 3.8+ from python.org (the standard installer includes Tkinter; no other
  packages needed), then double-click **run.bat** or run `pythonw desktop_pests.pyw`.

The first launch opens a short setup screen: choose your pests, your helpers, and whether to allow the Recycle Bin jokes.

To build the release yourself, double-click **build_exe.bat** (see `RELEASE_CHECKLIST.md`).

## Playing with them

| Do this | They do this |
|---|---|
| Left-click a pest | Happy hop. Wakes a sleeper. A "dead" possum stays very dead |
| Drag a pest | Picked up. Crows glide back down, the others fall (fling them if you like) |
| Drop a raccoon or possum on the can | It dives in and hides |
| Swipe the mouse fast near one | Startled: raccoons hide, the possum plays dead, the crow flies off |
| Drag the trash can | Moves it (whoever's inside complains; a crow on the lid rides along) |
| Right-click anything, or click the tray icon | The menu |
| Drag a snack out of the Pest Den onto the desktop | Whoever wants it most runs over and eats it |
| Type for a while | A pest or two pull out a tiny laptop and type along, tapping in time with your keys |
| Click a lot | Nearby pests glance over (and someone may comment) |
| Come back after a break | "welcome back!" |

### Pets from a picture

Pest Den > Pests > **Make a pet from a picture**. Pick a PNG (a see-through background works best; a plain
white or green one is removed for you), name it, say whether it walks or flies and which way it faces. It gets
idle, walk, run, hop, sleep, startle and drag animations (flying and pecking for birds) by squashing, stretching
and tilting the picture, and it can type along too. Small pictures (64 px or less) stay crisp pixel art. Your
pets are saved in `%APPDATA%\DesktopPests\pets\`, so updates never touch them; delete one from its card.

## The Pest Den

Right-click > **Pest Den** (or the tray menu). It's the app's home window, and its look follows your art style
(cozy cream for pixel art, warm for painted, neon for cyberpunk). Tabs:

- **Pests**: a card per pest (below), plus **Make a pet from a picture**.
- **Snacks**: your stash, how to earn more, and everyone's favourite.
- **Tools**: the to-do list, a sticky note (pop it out to keep it on top) and the focus timer.
- **Stats**: active time, typing time, about how many keystrokes and clicks today, and a chart of the week.
- **Settings**: everything, applied as you change it.

Every pest gets a card: rename them, give them a personality
(Easygoing, Greedy, Sleepy, Chatty, Quiet or Adventurous), see their food, water and energy, and how fond of you
they are. *Pet* and *Bring out / Send home* work from there too.

Pests slowly get hungry, thirsty and tired. Tired pests nap, hungry ones raid the trash more and drop hints, and
rain is a free drink. Nothing bad ever happens if you forget them: nobody gets ill or runs away, and time away
from your computer never empties their bars. Turn needs off under Settings > General if you'd rather not.

The right side of the Den is your **snack stash**. Drag a snack onto the desktop: it drops onto the taskbar,
and the pest who wants it most (their favourite first, then the hungriest) comes and eats it in three bites.
Everyone has a favourite; the cat won't touch fruit or bread. You earn snacks by finishing to-dos (1 each) and
Pomodoro focus sessions (2), by clicking the hydration reminder once you've had a drink (a bottle of water for
them, too), and slowly just by having the pests around. Sometimes they find one in the trash.

## Features (each one can be switched off)

All of these are in the right-click menu under **Features**, with intervals under **Settings...**

- **To-do list**: right-click → *To-do list...*. Add tasks, tick them off, and a pest celebrates.
  Every 45 minutes (adjustable; 0 = never) a pest nudges you about something still open.
  Tasks are saved between sessions.
- **Pomodoro timer**: a small timer badge (drag it anywhere; click to start or pause).
  25 min focus / 5 min break / 15 min long break every 4 rounds, all adjustable.
  A pest announces each focus and break, and by default the pests stop chattering while you focus.
- **Hydration reminder**: at the top of every hour by default. Change the interval, and choose whether
  it lines up with the clock (60 = top of every hour, 30 = :00 and :30) or just counts from now.
- **Movement reminder**: every 30 minutes by default, same options.

Reminders are delivered by whichever pest is nearest your mouse, and stay up until you click the
speech bubble (or the pest) or about 25 seconds pass. A reminder that comes due while you're in a
fullscreen app waits until you're back.

## Other settings

- **Tray icon**: click the Desktop Pests icon in the notification area for the full menu, even when every pest
  is hidden or snoozed.
- **Calm mode**: pests mostly sit around, never get startled, and only talk when you poke them.
  Reminders still come through.
- **Snooze**: everyone disappears for 15 minutes, 1 hour or 4 hours (reminders pause too). The Pomodoro timer keeps
  running. Changed your mind? Click the little *zzz* tag at the bottom-right of your screen, click the Desktop Pests
  tray icon, click the notification, use *Wake them up* in the Pest Den, or just start Desktop Pests again.
- **Send everyone home** (right-click menu, tray menu, or the Pest Den): every pest heads off at once; the same
  spot then says *Bring everyone back*, which brings back exactly who was out.
- **Starting it twice** doesn't make a second set of pests: the running copy wakes up and opens the Pest Den.
- **Monitors**: *Roam across all monitors* (the default) lets the pests walk off one screen and onto the next,
  while the crow flies across. *Stay on my main monitor* keeps everyone on your primary display.
  Plugging or unplugging monitors is picked up automatically.
- **Always on top**: on by default. Turn it off and the pests live on the desktop behind your windows.
- **Hide during fullscreen apps**: on by default. Games, videos, slideshows and F11 browsers make the
  pests duck out and freeze in place until you leave them (only on that monitor).
- **Pests**: choose which critters are out. Run them all at once if you like.
- **Recycle Bin jokes** (off unless you opt in): what they pull out of the trash is named after real files in
  your Recycle Bin ("why would you throw out "budget_v3_FINAL.xlsx"??"). Only the names are read, from the
  Recycle Bin's own index files: nothing is opened, restored or deleted, and nothing leaves your computer.
  With it off, they find burritos and bottle caps instead.
- **Trash container**: a *Classic can*, a *Dumpster* or a *Wheelie bin*. The dumpster has one extra option:
  **Start a dumpster fire**, which sends every critter on that screen fleeing to the far edge until it burns out.
- **Mossy taskbar**: moss, grass, toadstools and glowing mushrooms along the top of the taskbar, for the pests to
  stand in. Clicks go straight through it.
- **Weather** (off by default): the pests react to the weather where you live, or to a mood you pick:
  sunny, cloudy, drizzly, rainy, stormy, hailing, snowy, a blizzard, foggy, windy, a heatwave, cherry blossom
  season or a starry night. Rain sends ground pests into the trash and keeps birds grounded; snow and heat slow
  everyone down; they all have opinions about it. The effects fill the whole screen, click-through and behind the
  pests. Rain falls as soft, thin streaks (or chunkier drops, if you prefer) in up to four depths in curtains that
  drift across the screen, slanted by the real wind, with crown splashes, spray and ripples where it lands and
  drops running down the glass. Snow falls in four depths too, carried by gusts, big flakes tumbling, and piles
  up along the taskbar. Hail bounces and shatters. No lightning flashes, ever. Calm mode halves everything, and
  it lightens itself automatically on slower PCs and on battery. The weather also lands on your windows: rain
  beads and drips down their sides, a sheet of water sits along their tops, snow settles on them and everything
  stays stuck to a window while you drag it, and leaves and petals gather on ledges (it only looks at where
  windows are, never at their titles or contents). Under a window is a dry spot, so the rain stops there -- and
  pests caught out in the rain or snow go and shelter under it. On freezing days frost creeps in from the screen
  corners. The mossy taskbar turns
  wet, snowy, leafy or glows at night to match. The weather passes behind your desktop icons, wherever you've
  put them (it asks the desktop where each icon sits -- positions only, never names).

  **Pest Den > Weather** has the controls: the amount (a sprinkle to a downpour), falling speed, depth (flat,
  normal or deep), wind (follow the forecast, or set your own direction and strength), things to mix in (fog,
  wind, blowing leaves, blossom petals), and which effects to show. Extras you can turn on: sun rays, a rainbow
  after the rain, a night sky (twinkling stars, the moon in its real phase crossing the sky, shooting stars and
  fireflies), and near-camera particles -- a few big drops, flakes or leaves drifting past *in front of* your
  windows, which hide whenever the window you're using is maximised or full-screen.
- **Art style**: *Pixel art* or *Painted*, a detailed, moonlit fantasy look for every pest and the trash can.
- **Light or dark**: follows Windows' own light/dark setting, or pick one (Pest Den > Settings > Look).
- **Splash screen**: the logo with *Release the Pests* and *Cancel* at startup; turn it off on the splash itself.
- Also: size (small / medium / large), speech bubbles on or off, start with Windows (a per-user registry
  entry; untick it before uninstalling).

## Privacy

Desktop Pests collects nothing. To type along with you and count active time, it notices *that* you
pressed a key or clicked (Windows' "time of last input" and whether a mouse button is down) -- never which key,
and it installs no keyboard hooks. (To tell typing from mouse use it also listens to the mouse itself.) Activity stats are counts only and stay on your computer. For the weather to land on your windows it looks at where windows are on the
screen -- never their titles, contents or screenshots. It only goes online if you set **Weather** to *My location*: then it asks
[Open-Meteo](https://open-meteo.com) for the current weather at the town you picked, about every 30 minutes.
Only that town's rough coordinates are sent (rounded to about 1 km). The fixed weather moods (*Always rainy*
and so on) work offline. Settings, notes, to-dos, stats, pets you made from pictures and an error log are stored in
`%APPDATA%\DesktopPests\`.

Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Uninstalling

Untick *Start with Windows* if you turned it on, quit, delete the app folder, and delete
`%APPDATA%\DesktopPests\` (the About box has a button that opens it).

## Files

```
desktop_pests.pyw        starts the app (pure Python + Tkinter, nothing to install)
pestkit/                 the app itself, split by job: core (settings, Win32 windows), theme (the look),
                         activity, sprites, can, weather, needs, critter, tools, den (the Pest Den), pictures,
                         ui, app. VERSION / AUTHOR / ITCH_URL are at the top of pestkit/core.py
pets/<pest>/pet.json     name, behaviour, speeds, speech lines, animation list
pets/<pest>/frames/      one PNG per frame: <name>_r.png and mirrored <name>_l.png
pets/_trashcan/          the shared trash can, plus the app icon
tools/make_pests.py      procedural pixel-art generator for every frame (needs Pillow)
tools/make_painted.py    painted-style generator (needs numpy + Pillow): birds and the can, plus
                         tools/painted_mammals.py for the ground pests; tools/paintkit.py is the brush kit
pets/<pest>/styles/painted/frames/<size>/   painted frames, pre-rendered at sizes 2, 3, 4 and 6
tools/package.py         release zips + Windows version info (used by build_exe.bat)
LICENSE, THIRD_PARTY_NOTICES.md, CHANGELOG.md, RELEASE_CHECKLIST.md
```

## Customising

- **Change what they say**: edit the `lines` section in each `pet.json`. Keys include `hello`, `pet`, `dig`,
  `loot_real`, `loot_junk`, `water`, `move`, `focus_start`, `break_start` and `todo_nag`.
  `{f}` is a Recycle Bin file name, `{n}` minutes, `{task}` a to-do item.
- **Change the art**: edit `tools/make_pests.py` and run `python tools/make_pests.py` (`pip install pillow`),
  or paint over the PNGs in Aseprite, Piskel or similar. Keep pixels fully opaque or fully transparent, never use
  pure magenta `#FF00FF` (it's the see-through colour), and keep feet on row 29 of the 40x32 frame.
- **Add a pest**: copy a pest folder to `pets/<name>`, swap the frames, and set its behaviour in `pet.json`:
  `kind` is `ground` or `bird`, `spook` is `hide`, `play_dead` or `fly_away`, and `can` is `dig` or `perch`.
  It then shows up under *Pests* in the menu.

## Notes

- Built for Windows 10/11 (see `RELEASE_CHECKLIST.md` for the test pass to do before publishing). It also runs on macOS and Linux, but without see-through windows,
  fullscreen detection or the Recycle Bin trick.
- Code, pixel art and dialogue were created with AI assistance (Claude).
- Please treat the real ones the way Jimothy's neighbours do: admire from afar, and don't feed the wildlife.

## Contributing

Artists, coders, writers and testers welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) to get started and
[ART_GUIDE.md](ART_GUIDE.md) for drawing pests (frame sizes, names, and how to add a new art style).
Every pull request is checked automatically, and tagged versions (`v1.0.0`) build the Windows release on GitHub.

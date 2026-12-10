# Changelog

## 1.0.0-rc22

- **A splash screen at startup** with the Desktop Pests logo (a little scene in your art style) and two buttons:
  *Release the Pests* or *Cancel*. Nothing else appears until you choose. Enter and Esc work too, and a switch on
  the splash (or Settings > Startup) turns it off.
- **A proper entrance.** The pests no longer flash up in the top-left corner and then jump to the taskbar: the trash
  can rattles and the ground pests hop out of it one by one, and birds fly in from the sky.
- **Dark mode.** Pest Den > Settings > Look > Appearance: *Match Windows* (the default; it follows Windows' own
  light/dark setting, live), *Light* or *Dark*. The Den, dialogs, menus and speech bubbles all switch. The Cyberpunk
  style is always dark.
- **A new right-click menu.** The old grey Windows menu with 25 items is now a themed menu, short and grouped: what
  you can ask of this pest at the top (with its name and mood), then Pests, Weather, Trash & taskbar, Look & feel,
  Where they live and Helpers as submenus. It works with the keyboard (arrows, Enter, Esc) and closes when you click
  anywhere else. Checked on real Windows 11 and Server 2022 desktops.
- Slim, themed scrollbars in the Pest Den instead of the grey Windows ones.
- Settings has a new *Look* section: appearance, art style and size together.

## 1.0.0-rc21

- **Softer rain.** Rain now falls as long, thin, faint streaks by default, closer to a real downpour seen through
  glass. The chunkier drops are still there: Pest Den > Weather > *Rain looks like*.
- **Weather sticks to your windows.** Rain beads, drips, settled snow and the new sheet of water along a window's top
  edge now follow a window every frame while you drag it, instead of floating behind and catching up. Rain still stops
  at a window -- nothing drips through it.
- **Pests take shelter.** When it's raining, hailing or snowing, pests out in the open head for the dry spot under an
  open window (spread out, not piled at one edge) and wait it out there, grumbling. Turn it off in Pest Den >
  Weather.
- **Frost** creeps in from the screen corners on freezing days, growing over a minute or so.
- **The night sky** extra now has twinkling stars and the moon, drawn in tonight's real phase, crossing the sky
  through the night (no moon at new moon).
- **Near-camera particles** (an extra, off by default): a few big drops, flakes or leaves drift past *in front of*
  your windows. They hide whenever the window you're using is maximised or full-screen.

## 1.0.0-rc20

- **Typing along is tidier.** Each keystroke is now one quick tap (paw or beak down, then back up) instead of a
  flicker on every key press *and* release, and pests put the laptop away about a second and a half after you stop.
- **No more typing along with your mouse.** Tiny mouse movements (a hand resting on it), scrolling, and moving the
  mouse against the edge of the screen were being mistaken for typing, which kept pests typing long after you'd
  stopped. Desktop Pests now also listens to the mouse directly (mouse only), so anything the mouse did never counts
  as a keystroke. Still no keyboard hooks, and it still never knows which keys you press. Checked on real Windows
  desktops with simulated mouse jiggling, scrolling and typing.

## 1.0.0-rc19

- **Send everyone home** in one click, from the right-click menu, the tray menu or the Pest Den. The same spot then
  offers **Bring everyone back**, which brings back exactly the pests who were out.
- **Waking up from a snooze is easy to find now.** While snoozing there's a small "zzz ... click to wake them" tag at
  the bottom-right of the main screen; a left-click on the tray icon wakes them; the notification you get when you
  snooze says how (and clicking it wakes them too); the right-click and tray menus put *Wake the pests up* first;
  and the Pest Den shows a banner with a *Wake them up* button.
- **Fixed: clicking the tray icon could crash Desktop Pests.** The icon's click handler talked to the window toolkit
  from inside Windows' own message callback, which isn't allowed and took the whole app down -- so the tray menu
  (the main way back from a snooze, or when every pest is home) didn't work. Clicks are now handled by the app's
  normal loop. Checked on real Windows 11 24H2 and Server 2022 desktops.
- **Only one copy runs.** Starting Desktop Pests while it's already running (say, to get the pests back) no longer
  launches a second set: the running copy ends any snooze, brings everyone back if they'd all gone home, and opens
  the Pest Den.

## 1.0.0-rc18

- **The weather now passes behind your desktop icons, wherever they are.** rc17 guessed where the icons were from
  their number, assuming Windows' default column on the left, so with icons on the right or dragged into the middle
  clouds and fog still covered them (and the setting seemed to do nothing). Now Desktop Pests asks the desktop where
  each icon actually sits (the documented, read-only way: positions only, never names), re-checking every 15
  seconds, and leaves a see-through gap over each one, so rain, snow, fog and clouds all look like they go behind
  the icons instead of vanishing. Checked on real Windows 11 24H2 and Server 2022 desktops with an icon moved to
  the middle of the screen, including switching the setting off and on.

## 1.0.0-rc17

- **Better rain, snow and hail.** Rain now falls in four depths (far drops short, dim and slow; near ones long and
  bright), in curtains of heavier and lighter rain drifting across the screen, with crown splashes, flying spray
  and ripples where it lands, and drops on the glass that leave little trails as they run. It slants with the
  *real* wind (speed and direction from the forecast), either way. Snow falls in four depths too, from tiny far
  specks to big soft clumps and tumbling crystals, carried by gusts with a bit of inertia so flurries build and
  fade naturally. Hail bounces twice and throws off shards. Pixel and painted (and cyberpunk) art for all of it.
- **Calmer by default:** sun rays, sparkles, the rainbow and fireflies are now off (turn them on under Extras);
  clouds are fewer and hug the very top of the screen; blowing litter is sparser.
- **Pest Den > Weather**, a new tab: where the weather comes from, amount, falling speed, depth (flat, normal,
  deep), wind (follow the forecast, or your own direction and strength), mix-ins (fog, wind, blowing leaves,
  blossom petals) on top of any weather, effect toggles (clouds, splashes, drops on the glass, snow piling up,
  lands on windows) and a reset button.
- **Clouds no longer cover your desktop icons.** The old "behind the desktop icons" option turned out never to
  draw anything on any Windows version (checked on real Windows 11 24H2 and Windows Server 2022 desktops), so
  the weather, can and moss were silently falling back to sitting over the icons. It's been replaced: Desktop Pests
  works out roughly where your icons are and clouds and fog slip out of sight there (Settings > *Keep clouds and fog
  off my desktop icons*, on by default). It only asks the desktop how many icons there are and how they're
  spaced -- nothing about what they are.
- A desktop-probe workflow runs the app on real Windows desktops and checks the above.

## 1.0.0-rc16

- **Pests type along with you.** Type for a moment and a pest or two pull out a tiny laptop (the raccoons rest it
  on their laps; birds peck at the keys) and tap in time with your keystrokes. Lots of clicking makes nearby
  pests glance over, a long break makes them drowsy, and coming back gets a "welcome back!". Only *that* you type
  is noticed, never what: no keyboard hooks, no key is ever identified. Switch it off in Settings.
- **Activity stats:** active time, typing time, about how many keystrokes and clicks, per day, with a chart of
  the week. Counts only, kept on your computer. Snacks are now earned for every half hour you're active (instead
  of just for having pests out).
- **The Pest Den is now the app's home window**, with tabs for Pests, Snacks, Tools (to-do list, a sticky note
  you can pop out on top, the focus timer), Stats and Settings. Settings apply as you change them.
- **UI glow-up:** every window was redesigned: rounded buttons, toggle switches, tabs, cards and rounded bars.
  The look follows the art style: cozy cream for pixel art, warm sage and clay for painted, and dark neon for
  cyberpunk (with a dark title bar on Windows). Speech bubbles and the timer badge match too.
- **Make a pet from a picture:** pick a PNG, name it, choose walks or flies. It's cut out (plain backgrounds are
  removed), sized like the other pests, and animated automatically. Small pictures stay pixel art. Saved in your
  settings folder, so updates never touch them.
- Under the hood: the single 5,600-line file is now the `pestkit` package (core, theme, activity, sprites, can,
  weather, needs, critter, tools, den, pictures, ui, app), with `desktop_pests.pyw` as the launcher.

## 1.0.0-rc15

- **New art style: Cyberpunk.** Night-city colours, neon-tube outlines (cyan on one side, magenta on the
  other), scanlines and a soft glow, with fires, eyes and screens kept lit. It's generated from the painted
  art by `tools/make_cyber.py`, so every pest, container, moss variant, weather sprite and snack has it.
  Pick it in Settings > Art style.
- **The Pest Den** (right-click > *Pest Den*, or the tray menu): a card for every pest with an editable
  nickname, a personality (Easygoing, Greedy, Sleepy, Chatty, Quiet, Adventurous), food, water and energy
  bars, fondness hearts, and *Pet* and *Bring out / Send home* buttons.
- **Needs:** pests slowly get hungry, thirsty and tired. Tired pests nap more and refill their energy while
  asleep; hungry ones dig in the trash more (and nibble scraps there); rain tops up their water; hot weather
  makes them thirstier. When they're really peckish they'll mention it. It's cozy, with no penalties: nobody
  gets sick or leaves, and time away from the computer never drops them into the red. Pests at home look
  after themselves. Turn it off in Settings > General > *Needs*.
- **Snacks and feeding:** the Den holds a stash of eleven snacks (pizza, cookie, apple, cheese, fish,
  peanuts, berries, fries, bread, water and juice). Drag one out of the Den onto your desktop: it drops onto
  the taskbar and whoever wants it most comes running (or flying) and eats it in three bites. Everyone has a
  favourite worth extra, and the cat refuses fruit and bread. Earn more by finishing a to-do (1), finishing
  a Pomodoro focus session (2), clicking the hydration reminder once you've had a drink (a water), and just
  by having pests around (one every half hour or so). Pests sometimes find one in the trash, too.
- Petting raises fondness. Names and personalities show in menus and are saved with your settings.
- Painted and cyberpunk art ships at sizes 2-4 and the largest size is zoomed from size 3, which keeps the
  download small.

## 1.0.0-rc14

- **Weather drawn to match each art style.** Every raindrop, splash, bead, drip, glass drop, hailstone,
  snowflake, leaf, petal, scrap of paper, glint, firefly, shooting star, cloud, fog bank, sun shaft and rainbow is
  now a proper sprite (`pets/_weather`), made by `tools/make_weather.py` in both styles:
  - **Pixel:** crisp pixel art at the pests' scale, outlined leaves and petals, and chunky checkerboard
    dithering for anything see-through, like classic pixel-art games.
  - **Painted:** shaded and anti-aliased, with a fine blue-noise grain for clouds, fog, light and glows, so they
    read as soft and painterly instead of patterned.
- Rain slants with the wind and gusts (five angles per depth), splashes animate, snow comes in four sizes
  including a six-armed crystal, and leaves, petals and paper tumble through rotation frames. Settled snow is
  stepped to the pixel grid in the pixel style and smooth in the painted one.
- Lighter than before: clouds and fog banks are one sprite each instead of a dozen shapes. The big
  see-through sprites ship at two painted sizes and are zoomed for larger ones (the whole set is about 2 MB).

## 1.0.0-rc13

- **Behind your windows by default.** *Always on top* now starts off, and off means the pests live on the
  desktop: every overlay is kept just above the desktop icons and below every app window (re-checked every
  second and a half, and whenever a new window appears), and clicking a pest no longer brings it forward.
  Right-click > *Where pests live* switches between *Behind my windows* and *In front of everything*.
- In behind mode the **trash can, moss and weather sit behind the desktop icons** (on the wallpaper layer), so
  they never cover an icon. They can't be clicked there -- use the tray icon, or switch it off under
  *Where pests live*. They're rebuilt automatically if Explorer restarts.
- **Weather lands on your windows:** rain splashes on window tops, beads along the edges and drips down the
  sides; snow settles into drifts that move with the window (shove it hard and some falls off); hail bounces off;
  leaves and petals gather on ledges and along the taskbar, and a strong gust lifts them off. Snowflakes and
  petals swirl away from the mouse pointer. Only window positions are read -- never titles or contents.
- Lighter weather automatically on battery or Energy Saver.

## 1.0.0-rc12

- Every pest can be sent home, including the last one. Desktop Pests keeps running in the tray: click the tray
  icon (or right-click the trash can) to bring them back or quit. The first time everyone leaves, a quiet
  notification says where the app went, and it remembers an empty line-up next time it starts.
- With no pests out, reminders and Pomodoro messages arrive as quiet tray notifications instead of being lost.

## 1.0.0-rc11

- Weather effects now fill the whole screen (each monitor, down to the taskbar), still click-through and behind
  the pests, with a much wider range:
  - Rain in three depths with splashes, ripples and drops that sit on the glass and then run down.
  - Hail that bounces, snow in three depths that slowly piles up along the taskbar, and blizzard gusts.
  - Soft, dithered clouds and fog banks; sun shafts and twinkling glints on sunny days.
  - Blowing leaves and litter when it's windy; cherry blossom petals; fireflies and shooting stars at night.
  - A rainbow when the rain stops in the daytime.
- New weather moods: cloudy, drizzly, hailing, a blizzard, cherry blossom season and a starry night (13 in all).
  Real weather also picks up hail and cloud cover.
- *Weather over my windows* (with *Always on top*), or keep it on the desktop only.
- If a PC can't keep up, the weather switches itself to a lighter mode (half the particles, fewer frames).
- New remarks for hail, petals and rainbows.

## 1.0.0-rc10

- **Weather** (right-click > *Weather*, or Settings > Weather; off by default):
  - *My location*: type your town, pick it from the matches, and the pests react to the real weather there
    (from Open-Meteo.com, checked about every 30 minutes; only the town's rough coordinates are sent).
  - Or pick a fixed mood that works offline: *Always sunny / rainy / stormy / snowy / foggy / windy / a heatwave*.
  - Pests react: in rain the ground pests shelter in the trash and birds stay grounded; snow and heat slow
    everyone down and bring on naps; fog brings lots of peering about; day pests get sleepy at night. And they
    remark on it, with a few species-specific complaints.
  - Rain (with splashes), snow, fog and blowing leaves in a click-through band just above the taskbar.
    Calm mode halves them; *Show rain, snow, fog and wind* turns them off. No lightning flashes.
  - The mossy taskbar turns wet (puddles), snowy, leafy (when windy) or night-glowy, in both art styles.
- Speech bubbles are re-lifted above the pests, moss and weather with *Always on top* on.
- A fourth store screenshot (snow day).

## 1.0.0-rc9

- **Mossy taskbar** (right-click menu, or Settings > General): moss, grass, toadstools and glowing mushrooms along
  the top edge of the taskbar on every monitor the pests use, in both art styles. Pests stand in it; clicks pass
  straight through; it ducks out for fullscreen apps and snoozes with everyone else.
- The Wheelie bin is now twice as big, in both art styles. Pests stay their normal size inside it.
- Fixed: with *Always on top* off, speech bubbles (and pests coming back into view, and the timer badge) no longer
  pop up above your other windows. Turning *Always on top* on or off now also covers Commit Murder crows.

## 1.0.0-rc8

- The Dumpster is now 75% bigger, so it's properly dumpster-sized next to the pests (in both art styles). Pests stay
  their normal size when they dig or hide in it, and birds perch along its wider lid. Switching containers keeps the
  container centred where it was.

## 1.0.0-rc7

- Three trash containers to choose from (right-click > *Trash container*): the **Classic can**, a **Dumpster** and a
  **Wheelie bin**, in both art styles, with every ground pest's dig and hide animations for each.
- **Start a dumpster fire** (Dumpster only): flames and embers, then smoke. Every critter on that screen drops what it's
  doing and flees to the far edge, cowers facing the fire (with suitably panicked remarks), and returns once it's out.
  *Put out the fire* ends it early; hiding the container or switching to another one puts it out too.
- Painted containers no longer jump by a pixel when a pest starts digging in them.
- Smaller download: painted container frames are stored facing right only (they're never shown mirrored).

## 1.0.0-rc6

- Pests sent home now say goodbye and walk off the nearest edge of the screen (birds fly away) instead of vanishing.
  Pests hiding in the trash can climb out first. Tick them back on before they're gone and they turn around and stay.
- Quitting: everyone heads off screen at once (about 3 seconds), then the app closes. Quit again to close immediately.
- A crow's murder flies off with it when the crow is sent home.

## 1.0.0-rc5

- Fixed: during Commit Murder, a crow that reached the trash can lid after another crow had taken it would stay at
  lid height and walk off into thin air. It now flutters down beside the can instead.
- Safety net: any pest that somehow ends up standing or walking above the ground now drops (or flies) back down.

## 1.0.0-rc4

- **Commit Murder** (crow only, in its right-click menu): a flock of crows floods the screen, lands on the taskbar,
  wanders, pecks and raids the can, then drifts away a few at a time until only your crow is left. Swipe the mouse to
  scatter them, or choose *Disperse the murder*. The stray cat may go after them.
- Painted pests now stand exactly on the taskbar, on the same ground line as the pixel art (they were floating
  1-1.5 pixels-of-art too high). The painted generator now lines this up automatically for every pest.

## 1.0.0-rc3

- Four new pests: **Rat**, **Stray Cat** (a scruffy ginger tabby with a notched ear), **Magpie** and **Seagull**,
  in both art styles. The cat stalks the birds and the rat, then pounces; they flee.
- The **Painted** style now covers every pest, including their dig and hide animations inside the painted trash can.
- Painted frames are rendered at sizes 2, 3, 4 and 6 (the app uses the nearest), which keeps the download smaller.

## 1.0.0-rc2

- New **Art style** setting (right-click menu, or Settings): *Pixel art* (unchanged) or *Painted (test)*.
- Painted style, first pieces: a detailed, moonlit fantasy crow (layered feathers, glowing amber eye,
  a stolen gold ring) and a fantasy trash can (aged pewter, brass bands, glowing rune, potion bottle,
  ivy, moss and glowing mushrooms). Pests without painted art yet keep their pixel art.
- Painted frames are pre-rendered at every size the app uses, so they stay sharp at any size and display scaling.

## 1.0.0-rc1

First release candidate.

**Pests**
- Jimothy (unofficial fan tribute), Regular Raccoon, Possum and Crow, each with their own behaviour:
  digging, hiding, playing dead, flying, perching on the trash can, raiding it for loot.
- Run any combination at once. Small / medium / large sizes.

**Helpers** (each can be switched off)
- To-do list with nudges about open tasks, and a cheer when you finish one.
- Pomodoro timer with a draggable badge, adjustable lengths, auto-start options, and quiet-while-focusing.
- Hydration reminder (top of every hour by default) and movement reminder (every 30 minutes by default),
  both adjustable, and they can line up with the clock.

**Desktop**
- Multi-monitor support: roam across all monitors, or stay on the main one.
- Hide automatically during fullscreen apps. Always-on-top setting.
- System-tray icon with the full menu.
- Calm mode (less motion, only talks when you interact) and snooze for 15 min / 1 h / 4 h.
- First-run setup. About box with privacy note and uninstall steps.

**Privacy and safety**
- No network access, no analytics. Settings and to-dos are stored in `%APPDATA%\DesktopPests`.
- Recycle Bin jokes are opt-in. Item names are read directly from the Recycle Bin index files;
  nothing is opened or changed.
- No PowerShell or other helper processes. "Start with Windows" uses a per-user registry entry.

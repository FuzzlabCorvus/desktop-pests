# Release checklist (itch.io)

## Before you build
- [ ] Once your itch page exists, set `ITCH_URL` in `desktop_pests.pyw` (adds a button to the About box).
- [ ] Bump `VERSION` in `desktop_pests.pyw` for each upload and add a `CHANGELOG.md` entry.

## Build
- [ ] **On GitHub:** push a version tag (`git tag v1.0.0-rc3 && git push --tags`). The *Build Windows release*
      workflow builds both zips and attaches them to a draft GitHub Release. You can also run it from the
      Actions tab. Download the zips from there.
- [ ] **Or on your own Windows PC:** double-click `build_exe.bat`. It produces:
  - `dist\DesktopPests\DesktopPests.exe` (the app folder; the .exe needs the `_internal` folder next to it)
  - `release\DesktopPests-<version>-windows.zip` and `release\DesktopPests-<version>-source.zip`
- [ ] Upload the Windows zip to https://www.virustotal.com and keep the link for the itch page.
- [ ] If Microsoft Defender flags it, submit the file as a false positive at
      https://www.microsoft.com/wdsi/filesubmission.

## Test on a real Windows machine
- [ ] Windows 11, and Windows 10 if you can.
- [ ] A PC without Python installed, using the zip as a user would.
- [ ] First run: the setup window appears and the choices stick after a restart.
- [ ] Tray icon: left- and right-click open the menu, the menu closes when you click elsewhere,
      and the icon disappears on Quit.
- [ ] Display scaling at 100 / 125 / 150 / 200%.
- [ ] Two monitors, including different scaling on each, and the taskbar on the second monitor.
- [ ] Taskbar on the top or side of the screen, and auto-hide.
- [ ] Fullscreen YouTube, a fullscreen game, and a PowerPoint slideshow: pests duck out and come back.
- [ ] Sleep and wake the PC. Unplug and replug a monitor.
- [ ] Start with Windows: on, reboot, off.
- [ ] Splash: shows on start with focus (Enter releases, Esc cancels and nothing else ever appears); the switch on
      it turns it off for next time; nothing flashes in the top-left corner; pests hop out of the can one by one.
- [ ] Dark mode: Windows Settings > Colours > Dark: the Den, menus and bubbles follow within ~5 seconds; Light and
      Dark in Settings > Look pin it.
- [ ] Right-click menu: opens by a pest, keyboard works, submenus open on hover, a click elsewhere closes it, and
      it never goes off the edge of a monitor. Same from the tray icon.
- [ ] Recycle Bin jokes: turn them on with a few deleted files and check the names come through.
- [ ] Weather > Set my location: search a town, pick it, and check *Now: ...* appears in the Weather menu within
      a few seconds. Unplug the network: the menu says it couldn't reach the service and the pests carry on.
- [ ] Each fixed weather mood fills the screen, clicks still go through to the windows behind, and CPU stays
      reasonable with *Always stormy*, *Always hailing* and *Always a blizzard* (check Task Manager; if it's
      heavy, `error.log` should say it switched to the lighter mode).
- [ ] Send every pest home: a tray notification appears once, reminders keep arriving as notifications, the
      tray icon's menu brings pests back, and restarting the app starts with no pests.
- [ ] With *Always on top* off (the default): open, click and drag other apps over the pests for a few
      minutes; no pest, bubble, moss or weather should ever pop up in front of them, even while talking.
- [ ] "Always foggy" and "Always snowy", with icons in the default column *and* some dragged elsewhere (right side,
      middle): nothing is ever drawn over an icon; move an icon and within ~15 s the weather avoids its new spot.
      Settings > *Keep the weather off my desktop icons* off: the weather crosses them again. The desktop-probe
      workflow checks all of this automatically on Windows 11 24H2 and Server 2022.
- [ ] Pest Den > Weather: every slider and toggle changes the weather within a second or so; wind *My own* at
      full left slants the rain left; *Reset* puts everything back.
- [ ] Snooze for 15 minutes, then wake them each way: the zzz tag, a left-click on the tray icon, clicking the
      notification, the Pest Den's *Wake them up*, and starting Desktop Pests again from its shortcut (no second
      copy appears; the Den opens).
- [ ] *Send everyone home*, then *Bring everyone back*: the same pests return.
- [ ] Live weather on a windy day: the rain slants the way the wind is actually blowing.
- [ ] Rain on, then drag a window around quickly: the water along its top, the beads and the drips stay stuck to it
      (no floating or lag); nothing falls through the window. Pests out in the rain wander under the window.
- [ ] Snowy or freezing mood: frost grows in from all four corners over a minute or so.
- [ ] Night sky extra on a clear night: stars twinkle; the moon is the right phase (check a moon-phase site).
- [ ] Near-camera particles on: a few big drops pass over a normal window, and vanish the moment you maximise it
      or go full-screen.
      Restart Explorer (Task Manager > Windows Explorer > Restart): they come back within a few seconds.
- [ ] Weather on windows: *Always snowy* -- drifts build on window tops and move when you drag the window; a hard
      shove knocks some off. *Always rainy* -- beads on the tops, drips down the sides. *Always cherry blossom
      season* -- petals gather on window ledges. Snow swirls away from the mouse.
- [ ] Unplug a laptop's charger: the weather gets lighter within ~20 seconds.
- [ ] *Weather over my windows* off: effects only show on the desktop, behind your windows.
- [ ] Switch *Always rainy* to *Always sunny* in the daytime: a rainbow appears for about a minute and a half.
- [ ] Mossy taskbar on: it turns wet, snowy and leafy with the weather, and glows at night.
- [ ] Always on top off: speech bubbles, the moss and the weather band stay behind your other windows.
- [ ] Windows Firewall / antivirus: the first weather check doesn't trigger a scary prompt. (If it does, mention
      it on the page.)
- [ ] All four pests running for an hour: CPU use stays low in Task Manager.
- [ ] Pest Den: open it from the right-click menu and from the tray. Drag a snack onto the desktop over another
      app's window: it drops onto the taskbar (behind the window in behind mode), and a pest comes to eat it.
      Drag one back onto the Den: nothing is used up.
- [ ] Finish a to-do and a Pomodoro, and click a hydration reminder: the snack counts go up.
- [ ] Rename a pest and change their personality; restart the app: both stick, and the bars carry on where
      they were. Quit with a snack lying on the taskbar: it's back in the stash next time.
- [ ] Type in Notepad for 20 seconds: a pest starts typing on its laptop, tapping roughly in time; it stops a few
      seconds after you do. Antivirus shows no warning. Settings > *React to typing and clicks* off: they don't.
- [ ] Stats tab: active and typing time go up while you work; clicks count.
- [ ] Pest Den in each art style: tabs, toggles and buttons look right; cyberpunk gets a dark title bar.
- [ ] Make a pet from a picture (a PNG with transparency, one with a white background, and a tiny pixel-art one):
      it appears, walks, hops, sleeps, can be dragged, types along. Restart: it's still there. Delete it.
- [ ] Art style Cyberpunk at every size, including the largest (zoomed from size 3): edges look clean.

## itch.io page
- [ ] Kind of project: Downloadable. Classification: Tool. Pricing: free, or "No payment / donate"
      ($0 minimum) if you want tips.
- [ ] Upload both zips and mark the Windows one as Windows.
- [ ] **AI disclosure:** answer Yes, then tick Graphics, Text & Dialog, and Code.
- [ ] Screenshots and GIFs. A screen recording on a real desktop sells it best.
- [ ] Tags, e.g. desktop-pet, cute, pixel-art, productivity, pomodoro, raccoon.

### Draft page text
> **Desktop Pests** puts a little gang of pixel critters on your taskbar: **Jimothy** (an unofficial
> tribute to Seattle's famously round raccoon), a regular trash panda, a possum that plays dead,
> and a crow with a taste for shiny things. They wander, nap, dig through their trash can, hide from your
> mouse, and remind you to drink water, stretch, and finish your to-do list.
>
> **Features:** 4 pests with their own personalities · to-do list · Pomodoro timer ·
> hydration & movement reminders · multi-monitor roaming · hides during fullscreen apps ·
> calm mode & snooze · tray icon
>
> **Privacy:** no tracking, no accounts. The only time it goes online is if you turn on weather for your
> location: then it checks open-meteo.com for that town's weather about every 30 minutes. Everything else stays
> on your PC. The optional Recycle Bin jokes only read file names.
>
> **"Windows protected your PC"?** The app is free and unsigned, so Windows SmartScreen may warn you on
> first launch. Click *More info → Run anyway*. VirusTotal scan: [link]. Prefer not to? The source download
> runs with Python 3.8+ (`run.bat`).
>
> *Jimothy is a real wild raccoon. This is an unofficial fan tribute, not affiliated with him, his fans'
> pages or any licensed merchandise. Please admire wildlife from afar.*
>
> Made with AI assistance (code, pixel art and dialogue).

## After release
- [ ] Watch the comments for antivirus reports and "it does X on my setup" bugs. The error log is in
      `%APPDATA%\DesktopPests\error.log`; ask people to attach it.

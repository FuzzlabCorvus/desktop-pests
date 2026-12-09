# Release checklist (itch.io)

## Before you build
- [ ] Put your name in `LICENSE` (replace `[YOUR NAME]`).
- [ ] In `desktop_pests.pyw`, set `AUTHOR` (shown in About). Once your itch page exists, also set `ITCH_URL`.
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
- [ ] Recycle Bin jokes: turn them on with a few deleted files and check the names come through.
- [ ] All four pests running for an hour: CPU use stays low in Task Manager.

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
> **Privacy:** no internet connection, no tracking. Everything stays on your PC. The optional Recycle Bin
> jokes only read file names.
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

# Third-party notices

Desktop Pests uses only the Python standard library. The Windows build (`DesktopPests.exe`) bundles
these components with it:

| Component | License | Notes |
|---|---|---|
| Python runtime | Python Software Foundation License v2 | Full text in `licenses/Python-LICENSE.txt` |
| Tcl/Tk (via Tkinter) | BSD-style Tcl/Tk license | Full text in `licenses/Tcl-license.terms` and `licenses/Tk-license.terms` |
| PyInstaller bootloader | GPL-2.0 with the PyInstaller bootloader exception | The exception allows apps built with PyInstaller to be distributed under any license. See https://pyinstaller.org/en/stable/license.html |

## Weather data

When weather is set to *My location*, current conditions and place search come from
[Open-Meteo.com](https://open-meteo.com/) (free API for non-commercial use). The data is licensed under
[Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/); Desktop Pests credits it in
the About box, the location window and the README.

`tools/package.py` copies the Python and Tcl/Tk license files from the Python install used for the
build into `licenses/` in the Windows zip. If it reports that one is missing, add that file by hand.

The source release has no bundled third-party code.

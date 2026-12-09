# Third-party notices

Desktop Pests uses only the Python standard library. The Windows build (`DesktopPests.exe`) bundles
these components with it:

| Component | License | Notes |
|---|---|---|
| Python runtime | Python Software Foundation License v2 | Full text in `licenses/Python-LICENSE.txt` |
| Tcl/Tk (via Tkinter) | BSD-style Tcl/Tk license | Full text in `licenses/Tcl-license.terms` and `licenses/Tk-license.terms` |
| PyInstaller bootloader | GPL-2.0 with the PyInstaller bootloader exception | The exception allows apps built with PyInstaller to be distributed under any license. See https://pyinstaller.org/en/stable/license.html |

`tools/package.py` copies the Python and Tcl/Tk license files from the Python install used for the
build into `licenses/` in the Windows zip. If it reports that one is missing, add that file by hand.

The source release has no bundled third-party code.

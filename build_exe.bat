@echo off
rem Builds the Windows release of Desktop Pests:
rem   dist\DesktopPests\DesktopPests.exe      (folder build -- fewer antivirus false alarms than a single .exe)
rem   release\DesktopPests-<version>-windows.zip and -source.zip   (ready to upload to itch.io)
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m pip install --upgrade pyinstaller || goto :fail
%PY% tools\package.py version-file || goto :fail
%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --name DesktopPests ^
    --icon pets\_trashcan\app.ico ^
    --version-file build\version_info.txt ^
    --add-data "pets;pets" ^
    --paths . --collect-submodules pestkit ^
    desktop_pests.pyw || goto :fail
%PY% tools\package.py zip || goto :fail
echo.
echo Done. Test dist\DesktopPests\DesktopPests.exe, then upload the zips in the release folder.
pause
exit /b 0
:fail
echo.
echo Build failed -- see the messages above.
pause
exit /b 1

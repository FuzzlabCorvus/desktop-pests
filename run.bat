@echo off
rem Launch Desktop Pests without a console window.
cd /d "%~dp0"
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw desktop_pests.pyw
) else (
    start "" pythonw desktop_pests.pyw
)

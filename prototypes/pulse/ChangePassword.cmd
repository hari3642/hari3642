@echo off
setlocal
cd /d "%~dp0" || exit /b 1
py -3.12 -E -s launcher.py password
if errorlevel 1 (
    echo Pulse could not finish. Check the message above.
    pause
    exit /b 1
)

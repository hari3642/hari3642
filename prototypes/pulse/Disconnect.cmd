@echo off
cd /d "%~dp0"
py -3.12 publish.py --disconnect
pause

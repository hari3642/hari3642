@echo off
setlocal
cd /d "%~dp0"
echo Pulse will publish aggregate jobs and tokens to github.com/hari3642/hari3642.
echo Commit times and changes to these totals will be public. No prompts are published.
py -3.12 --version
if errorlevel 1 goto fail
set "PATH=%PATH%;%ProgramFiles%\GitHub CLI;%LOCALAPPDATA%\Programs\GitHub CLI"
where gh.exe >nul 2>nul
if errorlevel 1 (
    echo Installing GitHub CLI with Windows Package Manager...
    winget install --id GitHub.cli --exact --source winget
)
where gh.exe >nul 2>nul
if errorlevel 1 (
    echo Install GitHub CLI from https://cli.github.com/ and reopen Connect.cmd.
    goto fail
)
gh auth status --hostname github.com >nul 2>nul
if errorlevel 1 (
    gh auth login --hostname github.com --web --git-protocol https
    if errorlevel 1 goto fail
)
py -3.12 publish.py --connect
if errorlevel 1 goto fail
call Start.cmd
exit /b
:fail
echo Setup did not finish. See the message above.
pause
exit /b 1

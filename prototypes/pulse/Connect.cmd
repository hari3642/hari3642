@echo off
setlocal
cd /d "%~dp0"
echo Pulse will publish aggregate jobs and tokens to github.com/hari3642/hari3642.
echo Commit times and changes to these totals will be public. No prompts are published.
py -3.12 --version
if errorlevel 1 goto fail
set "PATH=%PATH%;%ProgramFiles%\GitHub CLI;%LOCALAPPDATA%\Programs\GitHub CLI"
if /I not "%~1"=="--link-only" echo Starting the private dashboard in a separate window. Set the passphrase there.
if /I not "%~1"=="--link-only" start "Pulse local server" "%ComSpec%" /d /c Start.cmd
echo This window handles GitHub only. The local server can run without it.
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
echo You can close this setup window. Keep the Pulse local server window open.
pause
exit /b 0
:fail
echo GitHub setup did not finish. You can retry with LinkGitHub.cmd.
pause
exit /b 1

@echo off
rem One-time setup for running Bubbl from source: makes the Python environment, installs what it needs,
rem then starts Bubbl. Needs Python 3.12 (python.org). Run it again any time; it only installs what is missing.
cd /d "%~dp0"
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.12 was not found. Install it from https://www.python.org/downloads/windows/ and run this again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Making the Python environment...
  py -3.12 -m venv .venv || goto :failed
)
echo Installing what Bubbl needs. The first time takes a few minutes...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :failed
set "BUBBL_AGENT="
for %%A in (claude codex opencode gemini) do where %%A >nul 2>&1 && set "BUBBL_AGENT=1"
if not defined BUBBL_AGENT echo Note: no coding tool found. Bubbl can still improve itself with a local model or your AI key. Or install one, such as Claude Code from https://claude.com/claude-code, and sign in.
taskkill /F /IM Bubbl.exe >nul 2>&1
echo Starting Bubbl from source. Say: Hey Bubbl.
start "" ".venv\Scripts\pythonw.exe" "freefall.py"
timeout /t 4 >nul
exit /b 0
:failed
echo Something went wrong above. Nothing was changed outside this folder.
pause
exit /b 1

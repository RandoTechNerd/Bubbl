@echo off
rem FreeFall from source, for working on it: reloads itself when the code changes and
rem keeps a before/after screenshot of every request in the sessions folder.
taskkill /F /IM FreeFall.exe >nul 2>&1
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0freefall.py" --dev

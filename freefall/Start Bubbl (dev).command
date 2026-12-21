#!/bin/bash
# Bubbl from source on a Mac, for working on it: reloads itself when the code changes and keeps a before/after
# screenshot of every request in the sessions folder. Double-click it in Finder, or run it in Terminal.
#
# The first time, macOS asks for permissions for the app this runs in (Terminal, or whatever started it):
#   Accessibility (to read windows and to click and type), Screen Recording (window titles, screen pictures),
#   Input Monitoring (the Ctrl taps), Microphone (to hear you). System Settings > Privacy & Security.
# Extra words after the script's name go to Bubbl: --text to type commands instead of speaking, --no-llm, --dry-run...
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Bubbl isn't set up here yet: double-click 'Set up from source.command' first."; read -r -p "Press Return to close."; exit 1
fi
pkill -f "$PWD/freefall.py" 2>/dev/null               # one Bubbl at a time (an earlier copy started from here)
pkill -f "$(dirname "$PWD")/magnifier.py --tray" 2>/dev/null   # and its lens, so the new copy starts one with today's code
echo "Starting Bubbl from source. Say: Hey Bubbl. (Ctrl+C here stops it.)"
exec .venv/bin/python "$PWD/freefall.py" --dev "$@"

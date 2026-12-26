#!/bin/bash
# Starts Bubbl from source on a Mac, for everyday use: no pictures of your screen are kept. Double-click it in Finder,
# or run it in Terminal. ("Start Bubbl (dev).command" is the one for working on Bubbl's own code.)
#
# The first time, macOS asks for permissions for the app this runs in (Terminal, or whatever started it):
#   Accessibility, Screen Recording, Input Monitoring and Microphone. System Settings > Privacy & Security.
# Extra words after the script's name go to Bubbl: --text to type commands instead of speaking, --no-llm, --dry-run...
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Bubbl isn't set up here yet: double-click 'Set up from source.command' first."; read -r -p "Press Return to close."; exit 1
fi
pkill -f "$PWD/freefall.py" 2>/dev/null               # one Bubbl at a time (an earlier copy started from here)
pkill -f "$(dirname "$PWD")/magnifier.py --tray" 2>/dev/null   # and its lens, so the new copy starts its own
echo "Starting Bubbl. Say: Hey Bubbl. (Ctrl+C here stops it.)"
exec .venv/bin/python "$PWD/freefall.py" "$@"

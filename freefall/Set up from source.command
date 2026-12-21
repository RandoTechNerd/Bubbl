#!/bin/bash
# One-time setup for running Bubbl from source on a Mac: makes the Python environment, installs what it needs, then
# starts Bubbl. Double-click it in Finder. Run it again any time; it only installs what is missing.
cd "$(dirname "$0")" || exit 1
fail() { echo; echo "Something went wrong above. Nothing was changed outside this folder."; read -r -p "Press Return to close."; exit 1; }
if [ ! -x .venv/bin/python ]; then
  echo "Making the Python environment..."
  if command -v uv >/dev/null 2>&1; then uv venv --python 3.12 .venv || fail
  elif command -v python3.12 >/dev/null 2>&1; then python3.12 -m venv .venv || fail
  else
    echo "Python 3.12 was not found. Install it from https://www.python.org/downloads/macos/ (or install uv), and run this again."
    read -r -p "Press Return to close."; exit 1
  fi
fi
echo "Installing what Bubbl needs. The first time takes a few minutes..."
if command -v uv >/dev/null 2>&1; then uv pip install --python .venv/bin/python -q -r requirements.txt || fail
else .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || fail; fi
command -v claude >/dev/null 2>&1 || echo "Note: no coding agent found. To let Bubbl improve itself, install Claude Code from https://claude.com/claude-code and sign in."
exec ./"Start Bubbl (dev).command"

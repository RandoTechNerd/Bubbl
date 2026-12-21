"""Bubbl's one door to the operating system: `from platforms import P`.

P is the platform Bubbl is running on (see base.py for what it can do):
    win    Windows (the real thing)
    mac    macOS (see mac/__init__.py for what is there and what is not yet)
    fake   a pretend computer for tests (fake.py)

BUBBL_PLATFORM picks one by name; otherwise it follows the operating system.

(The folder is "platforms", not "platform": freefall/ is first on the import path, so a "platform" folder here would
hide Python's own platform module from every library that uses it, the Anthropic one among them.)
"""
import os
import sys

NAME = os.environ.get("BUBBL_PLATFORM") or {"win32": "win", "darwin": "mac"}.get(sys.platform, "")

if NAME == "win":
    from platforms.win import WinPlatform as _Platform
elif NAME == "mac":
    from platforms.mac import MacPlatform as _Platform
elif NAME == "fake":
    from platforms.fake import FakePlatform as _Platform
else:
    raise ImportError(f"Bubbl has no platform for {sys.platform!r} (BUBBL_PLATFORM={NAME!r}); set BUBBL_PLATFORM=fake to run the tests")

P = _Platform()

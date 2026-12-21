"""Windows DLLs for code that still calls Windows directly and has not moved behind platforms/base.py yet.

    from platforms.winapi import user32, kernel32

On Windows these are exactly ctypes.windll.user32 and so on. Anywhere else the module still imports, so the rest of
Bubbl loads and its logic can be tested, but the first call into one says what was asked for:
NotImplementedError("user32.GetForegroundWindow is Windows-only ..."). Every import of this module marks code that still
has to be ported: `grep -rn "platforms.winapi"` lists it.

WINFUNCTYPE is here for the same reason: ctypes has it only on Windows, and a callback type is often declared at import.
"""
import ctypes
import sys

ON_WINDOWS = sys.platform == "win32"


class _NotHere:
    def __init__(self, dll):
        self._dll = dll

    def __getattr__(self, name):
        dll = self._dll

        def missing(*a, **k):
            raise NotImplementedError(f"{dll}.{name} is Windows-only and has not been ported to this platform yet")
        return missing

    def __bool__(self):
        return False


def __getattr__(name):
    """user32, kernel32, gdi32...: loaded the first time a module asks for it, as ctypes.windll does."""
    if name.startswith("__"):
        raise AttributeError(name)
    return getattr(ctypes.windll, name) if ON_WINDOWS else _NotHere(name)


WINFUNCTYPE = ctypes.WINFUNCTYPE if ON_WINDOWS else ctypes.CFUNCTYPE

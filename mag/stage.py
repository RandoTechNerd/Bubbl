"""Is this copy of Bubbl a beta?  A beta installs and runs beside the Bubbl a person already has: its own name, folder, settings,
lens port and one-copy lock, so trying it changes nothing of theirs. This file loads nothing else of Bubbl's, because the
settings folder and the port are read the moment the other files load."""
import os
import sys

BUBBL_STAGE = " beta"      # "" for a full release. The name becomes "Bubbl beta", the version "0.4.3 beta".
BETA_INSTANCE, BETA_PORT = "beta", "47810"
MAIN_LOCK = "FreeFall.Steerer.Running"        # what a running Bubbl (or FreeFall) that is not a beta holds


def live_beside():
    """The installed Windows beta: its own places, unless a test has already chosen some. (The Mac beta shares Bubbl's folder.)"""
    if not (BUBBL_STAGE and sys.platform == "win32" and getattr(sys, "frozen", False)):
        return
    root = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    os.environ.setdefault("BUBBL_DATA", os.path.join(root, "Bubbl beta"))
    if "FREEFALL_PORT" not in os.environ:
        os.environ["FREEFALL_PORT"] = BETA_PORT
        os.environ.setdefault("FREEFALL_INSTANCE", BETA_INSTANCE)


def other_running():
    """Is the person's other Bubbl listening right now? (Windows; only looks, never holds its lock.)"""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenMutexW.restype = wintypes.HANDLE; k.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    h = k.OpenMutexW(0x00100000, False, MAIN_LOCK)                # SYNCHRONIZE
    if h:
        k.CloseHandle.argtypes = [wintypes.HANDLE]; k.CloseHandle(h)
    return bool(h) or ctypes.get_last_error() == 5                 # 5: it is there, but started as administrator


def wait_for_turn(ask=None):
    """Two Bubbls would both answer "Hey Bubbl" and both move the mouse, so the beta asks for the other one to be quit first.
    True when it may start, False when the person chose Cancel. `ask` stands in for the message box in the tests."""
    if os.environ.get("FREEFALL_INSTANCE") != BETA_INSTANCE or sys.platform != "win32":
        return True
    while other_running():
        if ask is None:
            import ctypes
            again = ctypes.windll.user32.MessageBoxW(None, "Your other Bubbl (it may still be called FreeFall) is running, and both would answer to \"Hey Bubbl\".\n\n"
                                                     "Right-click its bubble and choose Quit, then press Retry here.\n\nThis beta has its own settings. It never changes the other one's.",
                                                     "Bubbl beta", 0x5 | 0x40 | 0x40000) == 4        # Retry/Cancel, information, on top; 4 = Retry
        else:
            again = ask()
        if not again:
            return False
    return True

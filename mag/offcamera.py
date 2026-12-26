"""Keeps a window of Bubbl's out of recordings and streams while it stays on the person's own screen.

Windows 10 (2004) and later do this properly: the window is simply missing from any capture, OBS included. A Mac has a setting for
it too, but since macOS 15.4 screen recorders are allowed to ignore it (Apple says there is no sure way), so there it is a
request and sure() is False: the prompter belongs on a screen that isn't recorded, or OBS is set to record one window.
"""
import ctypes
import sys


def sure():
    """Can it be relied on here?"""
    if sys.platform == "win32": return sys.getwindowsversion().build >= 19041
    if sys.platform == "darwin":
        import platform
        try: return tuple(int(x) for x in platform.mac_ver()[0].split(".")[:2]) < (15, 0)
        except ValueError: return False
    return False


def hide(widget, on=True):
    """Ask for it. True if the system took it."""
    try:
        if sys.platform == "win32":
            u = ctypes.WinDLL("user32"); u.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            return bool(u.SetWindowDisplayAffinity(int(widget.winId()), 0x11 if on else 0))
        if sys.platform == "darwin":
            from PyQt6.QtGui import QGuiApplication
            if QGuiApplication.platformName() != "cocoa": return False       # no real window (a test, off screen): its number is not a view, and asking it crashes
            import objc
            view = objc.objc_object(c_void_p=int(widget.winId())); view.window().setSharingType_(0 if on else 1)          # none, or read-only (the usual)
            return True
    except Exception as e:
        print(f"   (off camera: {type(e).__name__}: {e})")
    return False

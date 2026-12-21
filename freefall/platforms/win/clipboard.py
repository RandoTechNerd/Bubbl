"""The Windows clipboard through pywin32 (moved here from hands.py). Formats are Windows' own numbers (see base.py)."""
import struct
import time


def text():
    import win32clipboard as wc
    try:
        wc.OpenClipboard()
        try: return wc.GetClipboardData(wc.CF_UNICODETEXT) if wc.IsClipboardFormatAvailable(wc.CF_UNICODETEXT) else None
        finally: wc.CloseClipboard()
    except Exception:
        return None


def _private(wc):
    """Mark what Bubbl puts on the clipboard for a moment as private: it stays out of Win+V history, the cloud clipboard
    and clipboard managers that honour the flags. (A copy you made yourself is never marked.)"""
    for name, value in (("ExcludeClipboardContentFromMonitorProcessing", b"\0"), ("CanIncludeInClipboardHistory", struct.pack("<I", 0)),
                        ("CanUploadToCloudClipboard", struct.pack("<I", 0))):
        try: wc.SetClipboardData(wc.RegisterClipboardFormat(name), value)
        except Exception: pass


def _hdrop(paths):
    """Copied files, the way Explorer puts them on the clipboard (a DROPFILES header, then the names in UTF-16)."""
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le")


def put(fmt, data, private=True):
    import win32clipboard as wc
    if fmt == wc.CF_HDROP and not isinstance(data, (bytes, bytearray)):
        data = _hdrop(list(data))                 # a list of paths
    for _ in range(6):                       # another program may hold the clipboard for a moment
        try:
            wc.OpenClipboard()
            try:
                wc.EmptyClipboard(); wc.SetClipboardData(fmt, data)
                if private: _private(wc)
                return True
            finally: wc.CloseClipboard()
        except Exception:
            time.sleep(0.05)
    return False


def snapshot():
    """What is on the Windows clipboard now (text, picture, copied files), so it can be put back after Bubbl borrows it."""
    import win32clipboard as wc
    snap = {}
    for _ in range(6):
        try:
            wc.OpenClipboard()
            try:
                for fmt in (wc.CF_UNICODETEXT, wc.CF_DIB, wc.CF_HDROP):
                    if wc.IsClipboardFormatAvailable(fmt):
                        try: snap[fmt] = wc.GetClipboardData(fmt)
                        except Exception: pass
            finally:
                wc.CloseClipboard()
            return snap
        except Exception:
            time.sleep(0.05)
    return snap


def restore(snap):
    """Put back what snapshot saw. Nothing saved means an empty clipboard stays empty."""
    import win32clipboard as wc
    for _ in range(6):
        try:
            wc.OpenClipboard()
            try:
                wc.EmptyClipboard()
                for fmt, data in (snap or {}).items():
                    try:
                        if fmt == wc.CF_HDROP: wc.SetClipboardData(fmt, _hdrop(list(data)))
                        elif fmt == wc.CF_UNICODETEXT: wc.SetClipboardData(fmt, data)
                        else: wc.SetClipboardData(fmt, data)
                    except Exception:
                        pass
                _private(wc)                 # it is already in your history from when you copied it: no second entry
            finally:
                wc.CloseClipboard()
            return True
        except Exception:
            time.sleep(0.05)
    return False

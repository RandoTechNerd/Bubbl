"""Secrets kept with Windows DPAPI: only this Windows account on this PC can read them back. (Before, four copies of
this lived in mag/base.py, freefall.py, images.py and turbo.py.)"""
import ctypes
from ctypes import wintypes


class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(raw):
    return _BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))


def protect(text):
    """Encrypt a secret. Returns hex, or "" if Windows refused."""
    src, out = _blob(text.encode("utf-8")), _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        return ""
    data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData)
    return data.hex()


def unprotect(hexed):
    """Read back a protect() result. "" if it cannot be read."""
    try:
        src, out = _blob(bytes.fromhex(hexed)), _BLOB()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            return ""
        data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData)
        return data.decode("utf-8")
    except (ValueError, OSError, AttributeError):
        return ""

"""Windows' own Bluetooth API (bthprops.cpl) through ctypes (moved here from bluetooth.py).

devices(): the paired (remembered) devices. switch(dev, on): for audio devices, the device's audio services (A2DP sink,
Hands-Free, Headset) on or off with BluetoothSetServiceState; Windows then connects or drops the device, which takes a
few seconds. Pairing is never undone.
"""
import ctypes
from ctypes import wintypes

_AUDIO = ("0000110b-0000-1000-8000-00805f9b34fb",   # A2DP audio sink (music)
          "0000111e-0000-1000-8000-00805f9b34fb",   # Hands-Free (calls, the microphone)
          "00001108-0000-1000-8000-00805f9b34fb")   # Headset


class _ST(ctypes.Structure):
    _fields_ = [(n, wintypes.WORD) for n in ("y", "mo", "dw", "d", "h", "mi", "s", "ms")]


class _INFO(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("Address", ctypes.c_ulonglong), ("ulClassofDevice", wintypes.ULONG), ("fConnected", wintypes.BOOL),
                ("fRemembered", wintypes.BOOL), ("fAuthenticated", wintypes.BOOL), ("stLastSeen", _ST), ("stLastUsed", _ST), ("szName", wintypes.WCHAR * 248)]


class _SEARCH(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("fReturnAuthenticated", wintypes.BOOL), ("fReturnRemembered", wintypes.BOOL), ("fReturnUnknown", wintypes.BOOL),
                ("fReturnConnected", wintypes.BOOL), ("fIssueInquiry", wintypes.BOOL), ("cTimeoutMultiplier", ctypes.c_ubyte), ("hRadio", wintypes.HANDLE)]


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, s):
        h = s.replace("-", ""); g = cls(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16))
        for i in range(8):
            g.Data4[i] = int(h[16 + i * 2:18 + i * 2], 16)
        return g


def _api():
    bt = ctypes.WinDLL("bthprops.cpl")
    bt.BluetoothFindFirstDevice.restype = wintypes.HANDLE
    bt.BluetoothFindFirstDevice.argtypes = [ctypes.POINTER(_SEARCH), ctypes.POINTER(_INFO)]
    bt.BluetoothFindNextDevice.argtypes = [wintypes.HANDLE, ctypes.POINTER(_INFO)]
    bt.BluetoothFindDeviceClose.argtypes = [wintypes.HANDLE]
    bt.BluetoothSetServiceState.argtypes = [wintypes.HANDLE, ctypes.POINTER(_INFO), ctypes.POINTER(_GUID), wintypes.DWORD]
    bt.BluetoothSetServiceState.restype = wintypes.DWORD
    return bt


def devices():
    try:
        bt = _api()
    except OSError:
        return []
    sp = _SEARCH(ctypes.sizeof(_SEARCH), True, True, False, True, False, 0, None)
    info = _INFO(); info.dwSize = ctypes.sizeof(_INFO)
    h = bt.BluetoothFindFirstDevice(ctypes.byref(sp), ctypes.byref(info))
    out = []
    if not h:
        return out
    try:
        while True:
            if info.fRemembered or info.fAuthenticated:
                keep = _INFO(); ctypes.memmove(ctypes.byref(keep), ctypes.byref(info), ctypes.sizeof(_INFO))
                out.append({"name": info.szName or "Unnamed device", "connected": bool(info.fConnected), "cod": info.ulClassofDevice,
                            "address": f"{info.Address:012X}", "_dev": keep})
            info = _INFO(); info.dwSize = ctypes.sizeof(_INFO)
            if not bt.BluetoothFindNextDevice(h, ctypes.byref(info)):
                break
    finally:
        bt.BluetoothFindDeviceClose(h)
    return out


def switch(dev, on):
    """Audio services on (connect) or off (disconnect). (worked, error code)."""
    bt = _api(); errs = []
    for g in _AUDIO:
        guid = _GUID.of(g)
        r = bt.BluetoothSetServiceState(None, ctypes.byref(dev["_dev"]), ctypes.byref(guid), 1 if on else 0)
        if r not in (0, 87, 1168):          # 87: that service is not on this device; 1168: already in that state
            errs.append(r)
    return (not errs), (errs[0] if errs else 0)

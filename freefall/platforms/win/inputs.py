"""Keyboard and mouse through SendInput (moved here from hands.py)."""
import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _to_input(ev):
    kind = ev[0]
    i = INPUT(type=INPUT_KEYBOARD if kind == "key" else INPUT_MOUSE)
    if kind == "key":
        _, vk, scan, flags = ev
        i.u.ki = KEYBDINPUT(vk, scan, flags, 0, None)
    elif kind == "mouse":
        _, flags, data = ev
        i.u.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, None)
    elif kind == "move":
        # A real mouse move, as input Windows counts: absolute over the whole desktop, 0..65535 each way.
        _, x, y = ev
        vx, vy, vw, vh = (_user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
        i.u.mi = MOUSEINPUT(int((x - vx) * 65535 / max(1, vw - 1)), int((y - vy) * 65535 / max(1, vh - 1)), 0, 0x0001 | 0x8000 | 0x4000, 0, None)   # move, absolute, whole desktop
    else:
        raise ValueError(f"unknown input event {ev!r}")
    return i


def send(events):
    arr = (INPUT * len(events))(*[_to_input(e) for e in events])
    _user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def cursor():
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def set_cursor(x, y):
    _user32.SetCursorPos(int(x), int(y))


def key_down(vk):
    return bool(_user32.GetAsyncKeyState(int(vk)) & 0x8000)


def key_down_or_pressed(vk):
    return bool(_user32.GetAsyncKeyState(int(vk)) & 0x8001)


def key_for_char(ch):
    hit = _user32.VkKeyScanW(ctypes.c_wchar(ch)) & 0xFFFF
    vk, mods = hit & 0xFF, (hit >> 8) & 0xFF
    if hit != 0xFFFF and vk and mods in (0, 1):
        return vk, bool(mods)
    return None

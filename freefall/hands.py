"""Mouse and keyboard output through SendInput."""
import ctypes
import time
from ctypes import wintypes

_user32 = ctypes.windll.user32

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_WHEEL = 0x0002, 0x0004, 0x0800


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


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    _user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags, data=0):
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, None)
    return i


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, None)
    return i


def cursor():
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def glide_to(x, y, seconds=0.18):
    """Move the pointer in a short ease-out so the person can follow it."""
    sx, sy = cursor()
    steps = max(1, int(seconds / 0.012))
    for n in range(1, steps + 1):
        t = 1 - (1 - n / steps) ** 3
        _user32.SetCursorPos(int(sx + (x - sx) * t), int(sy + (y - sy) * t))
        time.sleep(0.012)
    _user32.SetCursorPos(int(x), int(y))


def click():
    _send(_mouse(MOUSEEVENTF_LEFTDOWN), _mouse(MOUSEEVENTF_LEFTUP))


def right_click():
    _send(_mouse(0x0008), _mouse(0x0010))            # right button down, up


def double_click():
    click(); time.sleep(0.06); click()


def drag(x0, y0, x1, y1, seconds=0.5):
    """Press at one point, travel to another, let go: moving things, drawing a line, selecting."""
    glide_to(x0, y0, 0.15)
    _send(_mouse(MOUSEEVENTF_LEFTDOWN)); time.sleep(0.08)
    glide_to(x1, y1, seconds)
    time.sleep(0.08); _send(_mouse(MOUSEEVENTF_LEFTUP))


def scroll(notches):
    _send(_mouse(MOUSEEVENTF_WHEEL, int(notches) * 120))


def type_text(text):
    """Types as fast as Windows will take it: whole runs of characters go in as one batch."""
    batch = []

    def flush():
        if batch:
            _send(*batch)
            batch.clear()
            time.sleep(0.002)
    for ch in text:
        if ch == "\n":
            flush(); press("enter")
            continue
        code = ord(ch)
        if code > 0xFFFF:
            continue
        batch.append(_key(scan=code, flags=KEYEVENTF_UNICODE)); batch.append(_key(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        if len(batch) >= 48:
            flush()
    flush()


VK = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
}
VK.update({f"f{n}": 0x6F + n for n in range(1, 13)})


def parse_combo(combo):
    """'ctrl+s', 'control s', 'alt f4', 'enter' -> list of virtual key codes, or None."""
    parts = [p for p in combo.lower().replace("+", " ").replace("-", " ").split() if p]
    keys = []
    for p in parts:
        if p in VK:
            keys.append(VK[p])
        elif len(p) == 1 and p.isalnum():
            keys.append(ord(p.upper()))
        else:
            return None
    return keys or None


def press(combo):
    keys = parse_combo(combo)
    if not keys:
        return False
    _send(*[_key(vk=k) for k in keys])
    _send(*[_key(vk=k, flags=KEYEVENTF_KEYUP) for k in reversed(keys)])
    return True


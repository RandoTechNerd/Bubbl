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


SLOW_READERS = ("Notepad", "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow", "WordPadClass", "OpusApp")   # window classes that need about 80 characters a second


def _clip_text():
    import win32clipboard as wc
    try:
        wc.OpenClipboard()
        try: return wc.GetClipboardData(wc.CF_UNICODETEXT) if wc.IsClipboardFormatAvailable(wc.CF_UNICODETEXT) else None
        finally: wc.CloseClipboard()
    except Exception:
        return None


def _clip_set(fmt, data):
    import win32clipboard as wc
    for _ in range(6):                       # another program may hold the clipboard for a moment
        try:
            wc.OpenClipboard()
            try: wc.EmptyClipboard(); wc.SetClipboardData(fmt, data); return True
            finally: wc.CloseClipboard()
        except Exception:
            time.sleep(0.05)
    return False


def paste_text(text):
    """Put text in with one paste, so a block of several lines arrives whole. (Typed line by line, each Enter would send a
    chat message on its own.) Whatever text was on the clipboard before is put back afterwards."""
    import win32clipboard as wc
    before = _clip_text()
    if not _clip_set(wc.CF_UNICODETEXT, text.replace("\r\n", "\n").replace("\n", "\r\n")):
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.45)
    if before is not None:
        _clip_set(wc.CF_UNICODETEXT, before)
    return True


def paste_image(image):
    """Paste a picture (a PIL image) into whatever has the keyboard: a chat box, a document, an email."""
    import io as _io
    import win32clipboard as wc
    buf = _io.BytesIO(); image.convert("RGB").save(buf, "BMP")
    if not _clip_set(wc.CF_DIB, buf.getvalue()[14:]):       # a clipboard picture is a BMP without its 14-byte file header
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.8)
    return True


def type_text(text):
    """Types the way a keyboard does: each character as the real key for it, with Shift where it needs it, about 300 a second.
    (Sending characters as "packets" is quicker, but several apps, the Windows 11 Notepad among them, scramble them at speed.)
    Characters with no key on this keyboard layout still go as packets, slowly enough to arrive intact."""
    text = text.replace("\r\n", "\n")
    if "\n" in text.strip("\n") and paste_text(text):        # several lines: one paste, never a string of Enters
        return
    scan = ctypes.windll.user32.VkKeyScanW
    # Most apps take keys as fast as they come. A few are slow readers and drop letters unless given time.
    name = ctypes.create_unicode_buffer(64); ctypes.windll.user32.GetClassNameW(ctypes.windll.user32.GetForegroundWindow(), name, 64)
    gap = 0.012 if name.value in SLOW_READERS else 0.007 if name.value.startswith("Chrome_") else 0.004      # browsers and web-based apps drop letters at full speed
    for ch in text:
        if ch == "\n":
            press("enter"); time.sleep(0.004)
            continue
        code = ord(ch)
        if code > 0xFFFF:
            continue
        hit = scan(ctypes.c_wchar(ch)) & 0xFFFF
        vk, mods = hit & 0xFF, (hit >> 8) & 0xFF
        if hit != 0xFFFF and vk and mods in (0, 1):
            keys = ([_key(vk=0x10)] if mods else []) + [_key(vk=vk), _key(vk=vk, flags=KEYEVENTF_KEYUP)] + ([_key(vk=0x10, flags=KEYEVENTF_KEYUP)] if mods else [])
            _send(*keys); time.sleep(gap)
        else:
            _send(_key(scan=code, flags=KEYEVENTF_UNICODE), _key(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)); time.sleep(0.012)


VK = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
}
VK.update({f"f{n}": 0x6F + n for n in range(1, 13)})
VK.update({"volumeup": 0xAF, "volumedown": 0xAE, "volumemute": 0xAD, "playpause": 0xB3, "nexttrack": 0xB0, "prevtrack": 0xB1,
           "plus": 0xBB, "minus": 0xBD, "printscreen": 0x2C, "insert": 0x2D})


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


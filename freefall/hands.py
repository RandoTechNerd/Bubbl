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


ACTS = [0]          # goes up with every key, click and scroll Bubbl sends: anything read before that may have changed

ACTED_AT = [0.0]     # when Bubbl last pressed, clicked, typed or moved the pointer (for the timing line)


DRY = [False]        # practice mode (a dry run): nothing is ever pressed, clicked, scrolled or moved, whatever asks


def _send(*inputs):
    if DRY[0]:
        return
    ACTS[0] += 1; ACTED_AT[0] = time.monotonic()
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
    if DRY[0]:
        return
    sx, sy = cursor()
    # Timed by the clock, not by counting steps: a Windows sleep of 12 ms really lasts about 16, so 15 counted steps took
    # 0.24 s instead of 0.18. seconds=0 jumps straight there (nobody is watching: presence 0 and 1).
    t0 = time.perf_counter()
    while seconds > 0:
        f = (time.perf_counter() - t0) / seconds
        if f >= 1:
            break
        t = 1 - (1 - f) ** 3
        _user32.SetCursorPos(int(sx + (x - sx) * t), int(sy + (y - sy) * t))
        time.sleep(0.012)
    _user32.SetCursorPos(int(x), int(y))


def move_like_a_hand(x, y):
    """Put the pointer at x, y the way a real mouse does it, as input Windows counts: unlike a plain jump of the pointer,
    this tells Windows (and Slack, Teams and the screen saver) that someone is here."""
    vx, vy, vw, vh = (_user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(int((x - vx) * 65535 / max(1, vw - 1)), int((y - vy) * 65535 / max(1, vh - 1)), 0, 0x0001 | 0x8000 | 0x4000, 0, None)   # move, absolute, whole desktop
    _send(i)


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


def over(hwnd, fn):
    """Run fn (a wheel turn) with the pointer over the window hwnd. The wheel goes to whatever is under the pointer, not to
    the window in front, so when the pointer is somewhere else it slips to the middle of hwnd for that moment and back."""
    if not hwnd or DRY[0]:
        return fn()
    r = ctypes.wintypes.RECT(); _user32.GetWindowRect(hwnd, ctypes.byref(r)); x, y = cursor()
    if r.left <= x < r.right and r.top <= y < r.bottom and _user32.WindowFromPoint(ctypes.wintypes.POINT(x, y)) and \
            _user32.GetAncestor(_user32.WindowFromPoint(ctypes.wintypes.POINT(x, y)), 2) == hwnd:
        return fn()
    _user32.SetCursorPos((r.left + r.right) // 2, (r.top + r.bottom) // 2)
    try:
        return fn()
    finally:
        time.sleep(0.04); _user32.SetCursorPos(x, y)


def wheel(units):
    """A part of a notch (120 units is one notch): browsers and Word move smoothly by it, for steady reading-pace scrolling."""
    _send(_mouse(MOUSEEVENTF_WHEEL, int(units)))


SLOW_READERS = ("Notepad", "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow", "WordPadClass", "OpusApp")   # window classes that need about 80 characters a second


def _clip_text():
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
    import struct
    for name, value in (("ExcludeClipboardContentFromMonitorProcessing", b"\0"), ("CanIncludeInClipboardHistory", struct.pack("<I", 0)),
                        ("CanUploadToCloudClipboard", struct.pack("<I", 0))):
        try: wc.SetClipboardData(wc.RegisterClipboardFormat(name), value)
        except Exception: pass


def _clip_set(fmt, data, private=True):
    import win32clipboard as wc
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


def paste_text(text):
    """Put text in with one paste, so a block of several lines arrives whole. (Typed line by line, each Enter would send a
    chat message on its own.) Whatever text was on the clipboard before is put back afterwards."""
    import win32clipboard as wc
    before = clip_snapshot()                 # text, a picture or copied files: all of it comes back
    if not _clip_set(wc.CF_UNICODETEXT, text.replace("\r\n", "\n").replace("\n", "\r\n")):
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.45)
    if before:
        clip_restore(before)
    return True


def clip_snapshot():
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


def _hdrop(paths):
    """Copied files, the way Explorer puts them on the clipboard (a DROPFILES header, then the names in UTF-16)."""
    import struct
    return struct.pack("<IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le")


def clip_restore(snap):
    """Put back what clip_snapshot saw. Nothing saved means an empty clipboard stays empty."""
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


def set_files(paths, private=True):
    """Put files on the Windows clipboard, as if copied in Explorer: they paste into folders, chats and email."""
    import win32clipboard as wc
    return _clip_set(wc.CF_HDROP, _hdrop(paths), private)


def paste_image(image, keep=True):
    """Paste a picture (a PIL image) into whatever has the keyboard: a chat box, a document, an email.
    With keep, whatever was on the clipboard before is put back afterwards."""
    import io as _io
    import win32clipboard as wc
    before = clip_snapshot() if keep else None
    buf = _io.BytesIO(); image.convert("RGB").save(buf, "BMP")
    if not _clip_set(wc.CF_DIB, buf.getvalue()[14:]):       # a clipboard picture is a BMP without its 14-byte file header
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.8)
    if before:
        clip_restore(before)
    return True


def paste_files(paths):
    """Paste files (an attachment into a chat or email, a copy into a folder). The clipboard is put back afterwards."""
    before = clip_snapshot()
    if not set_files(paths):
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.8)
    if before:
        clip_restore(before)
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
            if mods:
                # Shift goes down on its own and is given a moment before the letter: sent in one burst, a busy app (Notepad
                # among them) now and then reads the letter before the Shift, or drops it, and a capital I or A goes missing.
                _send(_key(vk=0x10)); time.sleep(0.004)
                _send(_key(vk=vk), _key(vk=vk, flags=KEYEVENTF_KEYUP)); time.sleep(0.004)
                _send(_key(vk=0x10, flags=KEYEVENTF_KEYUP)); time.sleep(gap)
            else:
                _send(_key(vk=vk), _key(vk=vk, flags=KEYEVENTF_KEYUP)); time.sleep(gap)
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
           "plus": 0xBB, "minus": 0xBD, "printscreen": 0x2C, "insert": 0x2D,
           "add": 0x6B, "subtract": 0x6D,          # the number pad's + and -: a PowerPoint slide show zooms with them
           "comma": 0xBC, "period": 0xBE, "semicolon": 0xBA, "slash": 0xBF})          # the real punctuation keys, by name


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


# Live tests set BUBBL_TEST_SYSTEM_OFF=1: everything is carried out for real except what changes the PC's own settings
# (sound, media, brightness keys here; sysctl and brightness do the same), which is printed instead of sent.
SYSTEM_OFF = __import__("os").environ.get("BUBBL_TEST_SYSTEM_OFF") == "1"
_SYSTEM_KEYS = ("volumeup", "volumedown", "volumemute", "nexttrack", "prevtrack", "playpause", "mediastop", "brightnessup", "brightnessdown")


def press(combo):
    if SYSTEM_OFF and any(k in str(combo).lower() for k in _SYSTEM_KEYS):
        print(f"   (test: {combo} not sent, it changes the PC's own settings)"); return True
    keys = parse_combo(combo)
    if not keys:
        return False
    # Arrows, Home/End, Page Up/Down, Insert and Delete are "extended" keys. Sent without that flag, Windows reads them as
    # the number pad, and with Shift held the number pad does not select: Ctrl+Shift+Down in Word then selects nothing.
    ext = lambda k: 0x0001 if k in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E) else 0
    _send(*[_key(vk=k, flags=ext(k)) for k in keys])
    _send(*[_key(vk=k, flags=KEYEVENTF_KEYUP | ext(k)) for k in reversed(keys)])
    return True


def middle_click():
    _send(_mouse(0x0020), _mouse(0x0040))            # middle button down, up


def hwheel(units):
    """Sideways: positive scrolls right, negative left (120 units is one notch)."""
    _send(_mouse(0x01000, int(units)))


def _move_abs(x, y):
    """A real mouse move (SendInput), which apps see as the mouse moving; SetCursorPos only puts the pointer there."""
    vl, vt = _user32.GetSystemMetrics(76), _user32.GetSystemMetrics(77)
    vw, vh = _user32.GetSystemMetrics(78), _user32.GetSystemMetrics(79)
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(int((x - vl) * 65535 / max(1, vw - 1)), int((y - vt) * 65535 / max(1, vh - 1)), 0, 0x0001 | 0x8000 | 0x4000, 0, None)
    _send(i)


def drag_real(x0, y0, x1, y1, seconds=0.8, hold=0.45):
    """Drag that apps accept as a drag-and-drop: real moves with the button down, a small start, and a pause over the target."""
    glide_to(x0, y0, 0.15); time.sleep(0.1)
    _move_abs(x0, y0); time.sleep(0.05)
    _send(_mouse(MOUSEEVENTF_LEFTDOWN)); time.sleep(0.2)
    for d in range(1, 8):
        _move_abs(x0 + d * 3, y0 + d * 2); time.sleep(0.02)
    t0 = time.perf_counter(); sx, sy = x0 + 21, y0 + 14
    while True:
        f = min(1.0, (time.perf_counter() - t0) / seconds); t = 1 - (1 - f) ** 3
        _move_abs(sx + (x1 - sx) * t, sy + (y1 - sy) * t); time.sleep(0.015)
        if f >= 1:
            break
    for d in (2, -2, 0):
        _move_abs(x1 + d, y1); time.sleep(hold / 3)                      # hover a moment so the target shows where it will land
    _send(_mouse(MOUSEEVENTF_LEFTUP))

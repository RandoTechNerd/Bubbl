"""Mouse, keyboard and clipboard: how Bubbl acts. The platform (platforms/) does the sending; the timing, practice mode
and the putting back of the clipboard are decided here, the same on every platform."""
import time

from platforms import P
from platforms.base import CF_DIB, CF_HDROP, CF_TEXT

KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_WHEEL = 0x0002, 0x0004, 0x0800


ACTS = [0]          # goes up with every key, click and scroll Bubbl sends: anything read before that may have changed

ACTED_AT = [0.0]     # when Bubbl last pressed, clicked, typed or moved the pointer (for the timing line)


DRY = [False]        # practice mode (a dry run): nothing is ever pressed, clicked, scrolled or moved, whatever asks


def _send(*inputs):
    """Every key, click, scroll and real pointer move goes out through here (practice mode stops it here)."""
    if DRY[0]:
        return
    ACTS[0] += 1; ACTED_AT[0] = time.monotonic()
    P.send_input(inputs)


def _set_cursor(x, y):
    """Every jump of the pointer goes through here."""
    P.set_cursor_pos(int(x), int(y))


def _mouse(flags, data=0):
    return ("mouse", flags, data)


def _key(vk=0, scan=0, flags=0):
    return ("key", vk, scan, flags)


def _move(x, y):
    return ("move", x, y)


def cursor():
    return P.cursor_pos()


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
        _set_cursor(sx + (x - sx) * t, sy + (y - sy) * t)
        time.sleep(0.012)
    _set_cursor(x, y)


def move_like_a_hand(x, y):
    """Put the pointer at x, y the way a real mouse does it, as input Windows counts: unlike a plain jump of the pointer,
    this tells Windows (and Slack, Teams and the screen saver) that someone is here."""
    _send(_move(x, y))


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
    left, top, right, bottom = P.window_rect(hwnd); x, y = cursor()
    if left <= x < right and top <= y < bottom and P.window_at(x, y) == hwnd:
        return fn()
    _set_cursor((left + right) // 2, (top + bottom) // 2)
    try:
        return fn()
    finally:
        time.sleep(0.04); _set_cursor(x, y)


def wheel(units):
    """A part of a notch (120 units is one notch): browsers and Word move smoothly by it, for steady reading-pace scrolling."""
    _send(_mouse(MOUSEEVENTF_WHEEL, int(units)))


SLOW_READERS = ("Notepad", "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow", "WordPadClass", "OpusApp")   # window classes that need about 80 characters a second


def _clip_text():
    return P.clipboard_text()


def _clip_set(fmt, data, private=True):
    """Every write to the clipboard goes through here. fmt is CF_TEXT, CF_DIB (a BMP without its 14-byte file header) or
    CF_HDROP (a list of file paths). private keeps it out of clipboard history and cloud sync."""
    return P.clipboard_set(fmt, data, private)


def set_clip_text(text, private=True):
    """Put text on the clipboard, as it is."""
    return _clip_set(CF_TEXT, text, private)


def paste_text(text):
    """Put text in with one paste, so a block of several lines arrives whole. (Typed line by line, each Enter would send a
    chat message on its own.) Whatever text was on the clipboard before is put back afterwards."""
    before = clip_snapshot()                 # text, a picture or copied files: all of it comes back
    if not _clip_set(CF_TEXT, text.replace("\r\n", "\n").replace("\n", "\r\n")):
        return False
    time.sleep(0.05); press("ctrl+v"); time.sleep(0.45)
    if before:
        clip_restore(before)
    return True


def clip_snapshot():
    """What is on the clipboard now (text, picture, copied files), so it can be put back after Bubbl borrows it."""
    return P.clipboard_snapshot()


def clip_restore(snap):
    """Put back what clip_snapshot saw. Nothing saved means an empty clipboard stays empty."""
    return P.clipboard_restore(snap)


def set_files(paths, private=True):
    """Put files on the clipboard, as if copied in Explorer: they paste into folders, chats and email."""
    return _clip_set(CF_HDROP, list(paths), private)


def paste_image(image, keep=True):
    """Paste a picture (a PIL image) into whatever has the keyboard: a chat box, a document, an email.
    With keep, whatever was on the clipboard before is put back afterwards."""
    import io as _io
    before = clip_snapshot() if keep else None
    buf = _io.BytesIO(); image.convert("RGB").save(buf, "BMP")
    if not _clip_set(CF_DIB, buf.getvalue()[14:]):       # a clipboard picture is a BMP without its 14-byte file header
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
    # Most apps take keys as fast as they come. A few are slow readers and drop letters unless given time.
    fg = P.foreground_window(); kind = P.window_class(fg) if fg else ""
    gap = 0.012 if kind in SLOW_READERS else 0.007 if kind.startswith("Chrome_") else 0.004      # browsers and web-based apps drop letters at full speed
    for ch in text:
        if ch == "\n":
            press("enter"); time.sleep(0.004)
            continue
        code = ord(ch)
        if code > 0xFFFF:
            continue
        hit = P.key_for_char(ch)
        if hit:
            vk, shift = hit
            if shift:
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
    """A real mouse move, which apps see as the mouse moving; _set_cursor only puts the pointer there."""
    _send(_move(x, y))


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

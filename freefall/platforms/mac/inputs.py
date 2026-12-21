"""Keyboard and mouse on macOS through Quartz events (CGEventPost). Needs the Accessibility permission for the app that
runs Bubbl (System Settings > Privacy & Security > Accessibility); without it macOS drops the events silently.

Bubbl sends Windows-style batches (base.py). Here they become what a Mac person would press:
- Modifiers are held as Bubbl says, but a shortcut is sent with the Mac's own modifier: Ctrl+C is Cmd+C, Ctrl+Left and
  Ctrl+Backspace (a word) are Option+Left and Option+Delete, Ctrl+Home/End are Cmd+Up/Down, Ctrl+Tab stays Ctrl+Tab;
  Alt+Tab is Cmd+Tab and Alt+F4 is Cmd+W; the Windows key is Cmd; Alt otherwise is Option.
- So a modifier on its own sends nothing: it goes down with the first key that needs it, and up when Bubbl lets go.
- Characters (flag 4) are typed as Unicode, whatever the keyboard layout.
- Volume and play/pause are the media keys' own system events.
- Events come from a private event source, so they are told apart from the person's own keys (the Ctrl-tap watch
  ignores them, as Windows' LLKHF_INJECTED does).
"""
import time

import Quartz as Q

from platforms.mac import keys as K

_src = Q.CGEventSourceCreate(Q.kCGEventSourceStatePrivate)

_held = set()          # Windows modifier groups Bubbl holds: "ctrl", "shift", "alt", "win"
_posted = set()        # Mac modifier key codes this module has pressed and not yet released
_down_code = {}        # vk -> the Mac key code its key-down was sent as (so the key-up matches)
_buttons = set()       # mouse buttons Bubbl holds: "left", "right", "middle"
_last_click = [0.0, (0, 0), 0]     # when, where, and how many: for double and triple clicks
_surrogate = [None]

_GROUP = {0x10: "shift", 0xA0: "shift", 0xA1: "shift", 0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
          0x12: "alt", 0xA4: "alt", 0xA5: "alt", 0x5B: "win", 0x5C: "win"}
_MOD_KEY = {K.SHIFT: 0x38, K.CONTROL: 0x3B, K.OPTION: 0x3A, K.COMMAND: 0x37}
_FLAG_OF = {0x38: K.SHIFT, 0x3B: K.CONTROL, 0x3A: K.OPTION, 0x37: K.COMMAND}

VK_LEFT, VK_RIGHT, VK_UP, VK_DOWN, VK_HOME, VK_END, VK_BACK, VK_DELETE, VK_TAB, VK_F4 = 0x25, 0x27, 0x26, 0x28, 0x24, 0x23, 0x08, 0x2E, 0x09, 0x73


def translate(vk, held):
    """(Mac key code, Mac modifier flags) for a key pressed while Bubbl holds these modifier groups. None: no such key."""
    code = K.VK_TO_MAC.get(vk)
    if code is None:
        return None
    flags = K.SHIFT if "shift" in held else 0
    if "ctrl" in held:
        if vk == VK_TAB:
            flags |= K.CONTROL                                  # Ctrl+Tab: the next tab, as on Windows
        elif vk in (VK_LEFT, VK_RIGHT, VK_BACK, VK_DELETE):
            flags |= K.OPTION                                   # a word at a time
        elif vk in (VK_HOME, VK_END):
            flags |= K.COMMAND; code = K.VK_TO_MAC[VK_UP if vk == VK_HOME else VK_DOWN]   # the top or end of the document
        else:
            flags |= K.COMMAND                                  # Ctrl+C, Ctrl+S, Ctrl+plus...
    if "alt" in held:
        if vk == VK_F4:
            flags |= K.COMMAND; code = K.VK_TO_MAC[ord("W")]    # Alt+F4: close the window
        elif vk == VK_TAB:
            flags |= K.COMMAND                                  # Alt+Tab: the app switcher
        else:
            flags |= K.OPTION
    if "win" in held:
        flags |= K.COMMAND
    return code, flags


def _post(ev):
    # The session tap: events from a private source posted at the HID tap are dropped on macOS 15 (tried on 2026-12-20:
    # nothing typed), while at the session tap they arrive, still marked as not from the hardware.
    Q.CGEventPost(Q.kCGSessionEventTap, ev)


def _key_event(code, down, flags):
    ev = Q.CGEventCreateKeyboardEvent(_src, code, down)
    Q.CGEventSetFlags(ev, flags)
    _post(ev)


def _flags_now():
    f = 0
    for code in _posted:
        f |= _FLAG_OF[code]
    return f


def _sync_mods(want):
    """Press and release the Mac modifier keys so exactly `want` is held."""
    for flag, code in _MOD_KEY.items():
        if want & flag and code not in _posted:
            _posted.add(code); _key_event(code, True, _flags_now())
        elif not want & flag and code in _posted:
            _posted.discard(code); _key_event(code, False, _flags_now())


def _mouse_flags():
    """Modifiers for a click: Ctrl+click and Shift+click as a Mac does them (Cmd+click adds to a selection)."""
    f = K.SHIFT if "shift" in _held else 0
    if "ctrl" in _held or "win" in _held:
        f |= K.COMMAND
    if "alt" in _held:
        f |= K.OPTION
    return f


def _media(kind, down):
    from AppKit import NSEvent
    ev = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        14, (0, 0), 0xA00 if down else 0xB00, 0, 0, None, 8, (kind << 16) | ((0xA if down else 0xB) << 8), -1)   # NSEventTypeSystemDefined, NX_SUBTYPE_AUX_CONTROL_BUTTONS
    _post(ev.CGEvent())


def _type_unit(unit, down):
    """One UTF-16 code unit of a typed character (a pair of them for characters beyond the BMP)."""
    if 0xD800 <= unit < 0xDC00:
        _surrogate[0] = unit if down else _surrogate[0]
        return
    text = chr(unit)
    if 0xDC00 <= unit < 0xE000:
        hi = _surrogate[0]
        if hi is None:
            return
        text = (bytes([hi & 0xFF, hi >> 8, unit & 0xFF, unit >> 8])).decode("utf-16-le", "replace")
        if not down:
            _surrogate[0] = None
    ev = Q.CGEventCreateKeyboardEvent(_src, 0, down)
    Q.CGEventKeyboardSetUnicodeString(ev, len(text.encode("utf-16-le")) // 2, text)
    Q.CGEventSetFlags(ev, 0)
    _post(ev)


def _key(vk, scan, flags):
    down = not flags & 2
    if flags & 4:
        _type_unit(scan, down); return
    if vk in K.MEDIA:
        _media(K.MEDIA[vk], down); return
    group = _GROUP.get(vk)
    if group:
        if down:
            _held.add(group)                      # pressed with the first key that needs it (see the module notes)
        else:
            _held.discard(group)
            if not _held:
                _sync_mods(0)
        return
    if down:
        got = translate(vk, _held)
        if got is None:
            return
        code, mods = got
        _sync_mods(mods); _down_code[vk] = code
        _key_event(code, True, mods)
    else:
        code = _down_code.pop(vk, None)
        if code is None:
            got = translate(vk, _held)
            if got is None:
                return
            code = got[0]
        _key_event(code, False, _flags_now())


_BUTTON = {2: ("left", True), 4: ("left", False), 8: ("right", True), 16: ("right", False), 32: ("middle", True), 64: ("middle", False)}
_TYPES = {("left", True): Q.kCGEventLeftMouseDown, ("left", False): Q.kCGEventLeftMouseUp,
          ("right", True): Q.kCGEventRightMouseDown, ("right", False): Q.kCGEventRightMouseUp,
          ("middle", True): Q.kCGEventOtherMouseDown, ("middle", False): Q.kCGEventOtherMouseUp}
_CG_BUTTON = {"left": Q.kCGMouseButtonLeft, "right": Q.kCGMouseButtonRight, "middle": Q.kCGMouseButtonCenter}


def _mouse(flags, data):
    at = cursor()
    for bit, (which, down) in _BUTTON.items():
        if not flags & bit:
            continue
        ev = Q.CGEventCreateMouseEvent(_src, _TYPES[(which, down)], at, _CG_BUTTON[which])
        if which == "left":
            if down:
                when, where, n = _last_click
                near = abs(where[0] - at[0]) <= 4 and abs(where[1] - at[1]) <= 4
                n = n + 1 if near and time.monotonic() - when < 0.5 else 1
                _last_click[:] = [time.monotonic(), at, n]
            Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, _last_click[2])
        Q.CGEventSetFlags(ev, _mouse_flags())
        (_buttons.add if down else _buttons.discard)(which)
        _post(ev)
    if flags & 0x800 or flags & 0x1000:
        turn = data - (1 << 32) if data >= (1 << 31) else data          # SendInput's mouseData is a signed DWORD
        lines = int(round(turn / 120 * 3)) or (1 if turn > 0 else -1)   # a Windows notch scrolls three lines
        if flags & 0x800:
            ev = Q.CGEventCreateScrollWheelEvent(_src, Q.kCGScrollEventUnitLine, 1, lines)            # positive: up, away from you
        else:
            ev = Q.CGEventCreateScrollWheelEvent(_src, Q.kCGScrollEventUnitLine, 2, 0, -lines)        # Windows: positive is right; Quartz: left
        Q.CGEventSetFlags(ev, _mouse_flags())
        _post(ev)


def _move(x, y):
    kind, button = Q.kCGEventMouseMoved, Q.kCGMouseButtonLeft
    if "left" in _buttons:
        kind = Q.kCGEventLeftMouseDragged
    elif "right" in _buttons:
        kind, button = Q.kCGEventRightMouseDragged, Q.kCGMouseButtonRight
    elif "middle" in _buttons:
        kind, button = Q.kCGEventOtherMouseDragged, Q.kCGMouseButtonCenter
    ev = Q.CGEventCreateMouseEvent(_src, kind, (float(x), float(y)), button)
    Q.CGEventSetFlags(ev, _mouse_flags())
    _post(ev)


def send(events):
    for ev in events:
        if ev[0] == "key":
            _key(int(ev[1]), int(ev[2]), int(ev[3]))
        elif ev[0] == "mouse":
            _mouse(int(ev[1]), int(ev[2]))
        elif ev[0] == "move":
            _move(ev[1], ev[2])
        else:
            raise ValueError(f"unknown input event {ev!r}")


def cursor():
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return int(round(p.x)), int(round(p.y))


def set_cursor(x, y):
    Q.CGWarpMouseCursorPosition((float(x), float(y)))
    Q.CGAssociateMouseAndMouseCursorPosition(True)      # a warp otherwise freezes the real mouse for a moment


_MOUSE_VK = {0x01: 0, 0x02: 1, 0x04: 2, 0x05: 3, 0x06: 4}     # left, right, middle, back, forward
_EITHER = {0x10: (0x38, 0x3C), 0x11: (0x3B, 0x3E), 0x12: (0x3A, 0x3D), 0x5B: (0x37,), 0x5C: (0x36,)}


def key_down(vk):
    """Is the key or button held on the real keyboard or mouse (Bubbl's own events do not count)?"""
    state = Q.kCGEventSourceStateHIDSystemState
    if vk in _MOUSE_VK:
        return bool(Q.CGEventSourceButtonState(state, _MOUSE_VK[vk]))
    codes = _EITHER.get(vk) or ((K.VK_TO_MAC[vk],) if vk in K.VK_TO_MAC else ())
    return any(Q.CGEventSourceKeyState(state, c) for c in codes)


def vk_from_native(code):
    """A Mac key code as Windows numbers the key. Keys Windows has no name for get a number of their own above 0xFF."""
    return K.MAC_TO_VK.get(code, 0x100 + code)


def idle_seconds():
    return float(Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateHIDSystemState, Q.kCGAnyInputEventType))

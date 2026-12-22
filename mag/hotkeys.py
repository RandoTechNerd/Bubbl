"""Keyboard commands that work whatever app is in front: Bubbl asks the system for a few combinations while they are wanted and
gives them back after. Windows: RegisterHotKey. Mac: Carbon's RegisterEventHotKey, which needs no permission. Needs a running
Qt event loop, so it lives in the lens and in the prompter.

A combination is written "ctrl+alt+h" on both systems; alt is Option on a Mac, and cmd is the Windows key on Windows.

When another app already uses it: the system says so for shortcuts other apps asked for the same way (both systems). Neither can
say which keys an app uses only while it is in front (a menu's Ctrl+S), or that an app reads for itself (some games, overlays
and OBS on Windows). warn() covers the well-known ones of those from a list, and Settings says the rest in words.
"""
import ctypes
import os
import sys

from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
MODS = ("ctrl", "alt", "shift", "cmd")
_LETTERS = "abcdefghijklmnopqrstuvwxyz"
_MAC_LETTERS = dict(zip(_LETTERS, (0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46, 45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6)))
_MAC_DIGITS = dict(zip("0123456789", (29, 18, 19, 20, 21, 23, 22, 26, 28, 25)))
_MAC_F = dict(zip([f"f{n}" for n in range(1, 21)], (122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90)))
KEYS = {k: (ord(k.upper()), _MAC_LETTERS[k], k.upper()) for k in _LETTERS}                         # name: (Windows key, Mac key, how it is said)
KEYS.update({k: (ord(k), _MAC_DIGITS[k], k) for k in "0123456789"})
KEYS.update({f"f{n}": (0x6F + n, _MAC_F.get(f"f{n}"), f"F{n}") for n in range(1, 25)})
KEYS.update({"pageup": (0x21, 116, "Page Up"), "pagedown": (0x22, 121, "Page Down"), "end": (0x23, 119, "End"), "home": (0x24, 115, "Home"), "left": (0x25, 123, "Left"), "up": (0x26, 126, "Up"), "right": (0x27, 124, "Right"), "down": (0x28, 125, "Down"),
             "insert": (0x2D, None, "Insert"), "space": (0x20, 49, "Space"), "pause": (0x13, None, "Pause"), "scrolllock": (0x91, None, "Scroll Lock"),
             "num*": (0x6A, 67, "Numpad *"), "num+": (0x6B, 69, "Numpad +"), "num-": (0x6D, 78, "Numpad -"), "num/": (0x6F, 75, "Numpad /")})
KEYS.update({f"num{n}": (0x60 + n, (82, 83, 84, 85, 86, 87, 88, 89, 91, 92)[n], f"Numpad {n}") for n in range(10)})

# What each one does in Bubbl, in the order Settings shows them, and what it is to begin with. "p" ones work only while the prompter is open.
ACTIONS = (("keep", "Highlight", "ctrl+alt+h"), ("cut", "Cut", "ctrl+alt+x"), ("retake", "Retake", "ctrl+alt+r"), ("chapter", "New chapter", "ctrl+alt+n"), ("note", "Note (a mark to look at)", "ctrl+alt+m"),
           ("notes", "Start or stop video notes", "ctrl+alt+s"), ("p_play", "Prompter: go or wait", "ctrl+alt+p"), ("p_back", "Prompter: back a little", "ctrl+alt+pageup"), ("p_on", "Prompter: on a little", "ctrl+alt+pagedown"))
NAMES = {a: n for a, n, _ in ACTIONS}


def split(combo):
    bits = str(combo or "").lower().replace(" ", "").split("+"); bits = [b for b in bits if b]
    if str(combo or "").endswith("num+"): bits = [b for b in bits if b != "num"] + ["num+"]
    return frozenset(b for b in bits if b in MODS), next((b for b in reversed(bits) if b not in MODS), "")


def join(mods, key): return "+".join([m for m in MODS if m in mods] + [key])


def said(combo, mac=MAC):
    """"ctrl+alt+h" -> "Ctrl+Alt+H", or "Control+Option+H" on a Mac."""
    mods, key = split(combo)
    if not key: return "none"
    names = {"ctrl": "Control", "alt": "Option", "shift": "Shift", "cmd": "Command"} if mac else {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "cmd": "Win"}
    return "+".join([names[m] for m in MODS if m in mods] + [KEYS.get(key, (0, 0, key))[2]])


def chosen(cfg):
    """{action: combo} as set, with the starting ones where nothing was."""
    mine = cfg.get("creator_keys") if isinstance(cfg.get("creator_keys"), dict) else {}
    return {a: str(mine.get(a, first) or "") for a, _, first in ACTIONS}


def refuse(combo, mac=MAC):
    """Why a combination can't be used at all, or ''. These would break typing or something everyone needs."""
    mods, key = split(combo)
    if key not in KEYS or (mac and KEYS[key][1] is None): return "I can't use that key."
    free = key[0] == "f" and key[1:].isdigit() or key in ("pause", "scrolllock", "insert") or key.startswith("num")
    if not mods and not free: return "That key alone is for typing. Hold Ctrl and Alt with it." if not mac else "That key alone is for typing. Hold Control and Option with it."
    if mods == {"shift"} and not free: return "Shift with that key types something. Add Ctrl or Alt." if not mac else "Shift with that key types something. Add Control."
    if mac and mods and not mods & {"ctrl", "cmd"} and not free: return "Newer Macs don't allow Option on its own for this. Add Control."
    if not mac and mods == {"alt"} and len(key) == 1: return "Alt with a letter opens menus. Add Ctrl."
    main = "cmd" if mac else "ctrl"
    if mods in ({main}, {main, "shift"}) and len(key) == 1: return f"{said(combo, mac)} does something in nearly every app, like copy or save. Add {'Option' if mac else 'Alt'}."
    if not mac and "cmd" in mods: return "Windows keeps the Windows key for itself. Use Ctrl and Alt."
    gone = {"ctrl+alt+delete", "alt+f4", "alt+space", "ctrl+f4"} if not mac else {"cmd+space", "ctrl+cmd+q", "ctrl+space", "ctrl+left", "ctrl+right", "ctrl+up", "ctrl+down"}
    return f"{said(combo, mac)} belongs to the system." if join(mods, key) in {join(*split(c)) for c in gone} else ""


_KNOWN = {False: {"ctrl+alt+v": "Bubbl's own clips shelf (and Paste Special in Word)", "ctrl+alt+t": "Word, for \u2122", "ctrl+alt+c": "Word, for \u00a9", "ctrl+alt+f": "Word, for a footnote", "ctrl+alt+k": "Word's AutoFormat", "ctrl+alt+1": "Word's Heading 1", "ctrl+alt+2": "Word's Heading 2", "ctrl+alt+3": "Word's Heading 3",
                  "ctrl+alt+d": "Word, for an endnote", "ctrl+alt+l": "PyCharm and Android Studio", "ctrl+alt+z": "the Steam or NVIDIA overlay on some PCs", "alt+f9": "NVIDIA's recorder", "alt+f10": "NVIDIA's instant replay", "f12": "Steam's screenshot, and Save As in Word", "f5": "refresh in browsers", "f11": "full screen in browsers",
                  "f1": "help in most apps", "ctrl+alt+left": "turning the screen on some PCs", "ctrl+alt+right": "turning the screen on some PCs", "ctrl+alt+up": "turning the screen on some PCs", "ctrl+alt+down": "turning the screen on some PCs"},
          True: {"ctrl+alt+v": "Bubbl's own clips shelf", "cmd+alt+d": "hiding the Dock", "cmd+alt+m": "minimizing every window", "cmd+alt+h": "hiding other apps", "cmd+alt+w": "closing every window", "f11": "showing the desktop", "ctrl+cmd+f": "full screen in most apps", "ctrl+cmd+space": "the emoji picker", "cmd+shift+3": "a screenshot", "cmd+shift+4": "a screenshot", "cmd+shift+5": "a screenshot"}}


_KNOWN = {m: {join(*split(c)): t for c, t in d.items()} for m, d in _KNOWN.items()}


def _mac_system():
    """Shortcuts turned on in System Settings, Keyboard, that were written down there: {combo}."""
    try:
        import plistlib
        with open(os.path.join(os.path.expanduser("~"), "Library", "Preferences", "com.apple.symbolichotkeys.plist"), "rb") as f: got = plistlib.load(f).get("AppleSymbolicHotKeys") or {}
        by = {v[1]: k for k, v in KEYS.items() if v[1] is not None}; out = set()
        for e in got.values():
            p = ((e or {}).get("value") or {}).get("parameters") or []
            if e.get("enabled") and len(p) >= 3 and p[1] in by: out.add(join([m for m, bit in (("shift", 0x20000), ("ctrl", 0x40000), ("alt", 0x80000), ("cmd", 0x100000)) if int(p[2]) & bit], by[p[1]]))
        return out
    except (OSError, ValueError, AttributeError, TypeError, IndexError):
        return set()


def warn(combo, mac=MAC):
    """What else is known to use a combination, or ''. It can still be chosen."""
    combo = join(*split(combo)); use = _KNOWN[mac].get(combo)
    if use: return f"{said(combo, mac)} is also {use}. While video tools are on, Bubbl gets it."
    if mac and combo in _mac_system(): return f"{said(combo, mac)} is set in System Settings, Keyboard Shortcuts. Turn it off there, or pick another."
    return ""


def from_event(e):
    """A key press in Settings -> a combination, or '' while only Ctrl, Alt... are down."""
    k, m = e.key(), e.modifiers(); K, M = Qt.Key, Qt.KeyboardModifier
    if k in (K.Key_Control, K.Key_Shift, K.Key_Alt, K.Key_Meta, K.Key_AltGr, K.Key_CapsLock): return ""
    mods = [n for n, bit in (("ctrl", M.MetaModifier if MAC else M.ControlModifier), ("alt", M.AltModifier), ("shift", M.ShiftModifier), ("cmd", M.ControlModifier if MAC else M.MetaModifier)) if m & bit]        # Qt calls Command "Control" on a Mac
    pad = bool(m & M.KeypadModifier) and not MAC or bool(m & M.KeypadModifier) and K.Key_0 <= k <= K.Key_9
    name = next((n for n, v in KEYS.items() if WIN and e.nativeVirtualKey() == v[0]) , "") or next((n for n, v in KEYS.items() if MAC and v[1] is not None and e.nativeVirtualKey() == v[1] and (n != "a" or k == K.Key_A)), "")
    if not name:
        if K.Key_A <= k <= K.Key_Z: name = chr(k).lower()
        elif K.Key_0 <= k <= K.Key_9: name = ("num" if pad else "") + chr(k)
        elif K.Key_F1 <= k <= K.Key_F24: name = f"f{k - K.Key_F1 + 1}"
        else: name = {K.Key_PageUp: "pageup", K.Key_PageDown: "pagedown", K.Key_Home: "home", K.Key_End: "end", K.Key_Left: "left", K.Key_Right: "right", K.Key_Up: "up", K.Key_Down: "down", K.Key_Insert: "insert", K.Key_Space: "space", K.Key_Pause: "pause", K.Key_ScrollLock: "scrolllock",
                      K.Key_Asterisk: "num*", K.Key_Plus: "num+", K.Key_Minus: "num-", K.Key_Slash: "num/"}.get(k, "") if pad or k not in (K.Key_Asterisk, K.Key_Plus, K.Key_Minus, K.Key_Slash) else ""
    return join(mods, name) if name else join(mods, "?")


# ------------------------------------------------------------------ the two systems
class _WinFilter(QAbstractNativeEventFilter):
    def __init__(self, fire): super().__init__(); self.fire = fire

    def nativeEventFilter(self, kind, message):
        try:
            if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                from ctypes import wintypes
                m = wintypes.MSG.from_address(int(message))
                if m.message == 0x0312 and self.fire(int(m.wParam)): return True, 0
        except Exception: pass
        return False, 0


class _Windows:
    def __init__(self, fire):
        self.u = ctypes.WinDLL("user32", use_last_error=True); self.filter = _WinFilter(fire); QApplication.instance().installNativeEventFilter(self.filter)

    def take(self, n, combo):
        mods, key = split(combo); bits = 0x4000 | sum(b for m, b in (("alt", 1), ("ctrl", 2), ("shift", 4), ("cmd", 8)) if m in mods)          # 0x4000: held down, it counts once
        if self.u.RegisterHotKey(None, n, bits, KEYS[key][0]): return ""
        return "taken" if ctypes.get_last_error() == 1409 else "refused"

    def give(self, n): self.u.UnregisterHotKey(None, n)


class _Mac:
    """Carbon's hot keys: old, still there, and the only way that needs no permission. Qt's own loop hands them on."""

    def __init__(self, fire):
        c = self.c = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon"); vp, u32, i32 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32

        class Spec(ctypes.Structure): _fields_ = [("cls", u32), ("kind", u32)]

        class Id(ctypes.Structure): _fields_ = [("sig", u32), ("n", u32)]
        self.Id = Id; four = lambda s: int.from_bytes(s, "big"); self.sig = four(b"Bubl"); proc = ctypes.CFUNCTYPE(i32, vp, vp, vp)
        c.GetApplicationEventTarget.restype = vp; c.GetApplicationEventTarget.argtypes = []
        c.InstallEventHandler.restype = i32; c.InstallEventHandler.argtypes = [vp, proc, ctypes.c_ulong, ctypes.POINTER(Spec), vp, ctypes.POINTER(vp)]
        c.RegisterEventHotKey.restype = i32; c.RegisterEventHotKey.argtypes = [u32, u32, Id, vp, u32, ctypes.POINTER(vp)]
        c.UnregisterEventHotKey.restype = i32; c.UnregisterEventHotKey.argtypes = [vp]
        c.GetEventParameter.restype = i32; c.GetEventParameter.argtypes = [vp, u32, u32, vp, ctypes.c_ulong, vp, vp]

        def pressed(_, event, __):
            i = Id()
            try:
                if c.GetEventParameter(event, four(b"----"), four(b"hkid"), None, ctypes.sizeof(Id), None, ctypes.byref(i)) == 0 and i.sig == self.sig and fire(int(i.n)): return 0
            except Exception: pass
            return -9874                                           # not ours: let the next one see it
        self.proc = proc(pressed); self.ref = vp(); self.held = {}
        c.InstallEventHandler(c.GetApplicationEventTarget(), self.proc, 1, ctypes.byref(Spec(four(b"keyb"), 5)), None, ctypes.byref(self.ref))

    def take(self, n, combo):
        mods, key = split(combo); bits = sum(b for m, b in (("cmd", 0x100), ("shift", 0x200), ("alt", 0x800), ("ctrl", 0x1000)) if m in mods); ref = ctypes.c_void_p()
        got = self.c.RegisterEventHotKey(KEYS[key][1], bits, self.Id(self.sig, n), self.c.GetApplicationEventTarget(), 1, ctypes.byref(ref))        # 1: for us alone, so a clash is reported
        if got == 0: self.held[n] = ref; return ""
        return "taken" if got == -9878 else "refused"

    def give(self, n):
        ref = self.held.pop(n, None)
        if ref: self.c.UnregisterEventHotKey(ref)


class Pretend:
    """For the tests: other holds what "another app" has, press() is the keyboard."""
    other = set()

    def __init__(self, fire): self.fire = fire; self.mine = {}

    def take(self, n, combo):
        if combo in Pretend.other or combo in self.mine.values(): return "taken"
        self.mine[n] = combo; return ""

    def give(self, n): self.mine.pop(n, None)

    def press(self, combo): return any(self.fire(n) for n, c in list(self.mine.items()) if c == combo)


class Keys(QObject):
    """The combinations held right now. fired(action) as each is pressed."""
    fired = pyqtSignal(str)

    def __init__(self, parent=None, base=0xB100):
        super().__init__(parent); self.base, self.now, self.trouble, self.on = base, {}, {}, {}
        try: self.os = _Windows(self._fire) if WIN else _Mac(self._fire) if MAC else Pretend(self._fire)
        except Exception as e: print(f"   (keys: {type(e).__name__}: {e})"); self.os = None

    def _fire(self, n):
        a = self.on.get(n)
        if a is None: return False
        self.fired.emit(a); return True

    def set(self, wanted):
        """Hold these, {action: combination}, and let go of the rest. trouble says which could not be had, and why."""
        wanted = {a: join(*split(c)) for a, c in wanted.items() if c}
        if wanted == self.now or self.os is None: return self.trouble
        for n in list(self.on): self.os.give(n)
        self.on, self.now, self.trouble, used = {}, wanted, {}, {}
        for i, (a, c) in enumerate(wanted.items()):
            why = refuse(c)
            if not why and c in used: why = f"{said(c)} is also set for {NAMES.get(used[c], used[c])}."
            if not why:
                got = self.os.take(self.base + i, c)
                why = f"Another app already uses {said(c)}. Pick a different one, or change it there." if got == "taken" else f"The system won't let me use {said(c)}." if got else ""
                if not got: self.on[self.base + i] = a; used[c] = a
            if why: self.trouble[a] = why
        return self.trouble

    def retry(self):
        """Ask again for the ones that were taken: the other app may have closed."""
        if self.trouble: w = dict(self.now); self.now = {}; self.set(w)
        return self.trouble

    def probe(self, combo):
        """Could this one be had right now? '' or why not. Asks the system and gives it straight back."""
        combo = join(*split(combo)); why = refuse(combo)
        if why or self.os is None or combo in [self.now.get(a) for a in self.on.values()]: return why
        got = self.os.take(self.base + 90, combo)
        if not got: self.os.give(self.base + 90); return ""
        return f"Another app already uses {said(combo)}. Pick a different one, or change it there." if got == "taken" else f"The system won't let me use {said(combo)}."

    def stop(self): self.set({})

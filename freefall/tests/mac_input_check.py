"""The Mac's keyboard and mouse translation (platforms/mac/inputs.py), with every event captured, never posted: nothing
is pressed. Windows-style batches in, the Mac events they would become out. Skipped on anything but a Mac.
Run: python tests/mac_input_check.py"""
import os, sys
if sys.platform != "darwin":
    print("skipped: not a Mac"); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import Quartz as Q
from platforms.mac import inputs, keys as K

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

posted = []
inputs._post = posted.append
inputs.cursor = lambda: (100, 200)

def keys_of(events):
    """[(down, mac code, modifier flags)] for the key events, [(kind, flags)] for the rest."""
    out = []
    for ev in events:
        kind = Q.CGEventGetType(ev); flags = Q.CGEventGetFlags(ev) & (K.SHIFT | K.CONTROL | K.OPTION | K.COMMAND)
        if kind in (Q.kCGEventKeyDown, Q.kCGEventKeyUp):
            out.append((kind == Q.kCGEventKeyDown, Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode), flags))
        else:
            out.append((kind, flags))
    return out

def send(*evs):
    posted.clear(); inputs.send(list(evs)); return keys_of(posted)

def combo(*vks):
    return [("key", v, 0, 0) for v in vks] + [("key", v, 0, 2) for v in reversed(vks)]

CMD, OPT, CTRL, SHIFT = K.COMMAND, K.OPTION, K.CONTROL, K.SHIFT
C, V, TAB, LEFT, HOME, BACK = 0x08, 0x09, 0x30, 0x7B, 0x7E, 0x33
got = send(*combo(0x11, ord("C")))
FLAGS = Q.kCGEventFlagsChanged                      # a modifier key's own event, as the hardware sends it
check("Ctrl+C is Cmd+C (Cmd down, C with Cmd, C up, Cmd up)", got == [(FLAGS, CMD), (True, C, CMD), (False, C, CMD), (FLAGS, 0)], got)
got = send(*combo(0x11, ord("V")))
check("Ctrl+V is Cmd+V", (True, V, CMD) in got, got)
got = send(*combo(0x11, 0x09))
check("Ctrl+Tab stays Ctrl+Tab (the next browser tab)", (True, TAB, CTRL) in got and not any(f & CMD for *_, f in got), got)
got = send(*combo(0x11, 0x25))
check("Ctrl+Left is Option+Left (a word back)", (True, LEFT, OPT) in got, got)
got = send(*combo(0x11, 0x08))
check("Ctrl+Backspace is Option+Delete (a word)", (True, BACK, OPT) in got, got)
got = send(*combo(0x11, 0x24))
check("Ctrl+Home is Cmd+Up (the top of the document)", (True, HOME, CMD) in got, got)
got = send(*combo(0x11, 0x10, 0x25))
check("Ctrl+Shift+Left is Option+Shift+Left (select a word)", (True, LEFT, OPT | SHIFT) in got, got)
got = send(*combo(0x12, 0x73))
check("Alt+F4 is Cmd+W", (True, 0x0D, CMD) in got, got)
got = send(*combo(0x12, 0x09))
check("Alt+Tab is Cmd+Tab", (True, TAB, CMD) in got, got)
got = send(*combo(0x5B, ord("K")))
check("the Windows key is Cmd", (True, 0x28, CMD) in got, got)
FN = K.CONTROL_FN
for name, vks, front, want in (
        ("Win+L locks the screen (Ctrl+Cmd+Q)", (0x5B, ord("L")), "", (0x0C, CTRL | CMD)), ("F5 is Cmd+R", (0x74,), "", (0x0F, CMD)),
        ("Ctrl+Y, redo, is Cmd+Shift+Z", (0x11, ord("Y")), "", (0x06, SHIFT | CMD)),
        ("Ctrl+H in a browser is Cmd+Y, the history", (0x11, ord("H")), "browser", (0x10, CMD)), ("Ctrl+J in a browser is the downloads", (0x11, ord("J")), "browser", (0x25, OPT | CMD)),
        ("Alt+Left in a browser is Cmd+[, back", (0x12, 0x25), "browser", (0x21, CMD)), ("Alt+Left elsewhere is a word back", (0x12, 0x25), "", (LEFT, OPT)),
        ("Alt+Up in Finder is Cmd+Up", (0x12, 0x26), "finder", (0x7E, CMD)), ("Ctrl+H elsewhere never hides the app", (0x11, ord("H")), "", (0x03, OPT | CMD)),
        ("Delete in Finder is Cmd+Delete, the Trash", (0x2E,), "finder", (BACK, CMD)), ("Delete elsewhere is a plain forward delete", (0x2E,), "", (0x75, 0))):
    inputs._front_kind = lambda f=front: f
    got = send(*combo(*vks)); check(name, (True, *want) in got, got)
got = send(*combo(0x5B, ord("D")))
check("Win+D shows the desktop (F11)", any(d is True and c == 0x67 for d, c, *_ in got if c is not None), got)
got = send(("key", 0x10, 0, 0), ("key", ord("A"), 0, 0), ("key", ord("A"), 0, 2), ("key", 0x10, 0, 2))
check("Shift, A: a capital A (Shift down with A, up after)", got == [(FLAGS, SHIFT), (True, 0x00, SHIFT), (False, 0x00, SHIFT), (FLAGS, 0)], got)
got = send(("key", 0x11, 0, 0), ("key", 0x11, 0, 2))
check("Ctrl alone sends nothing", got == [], got)
got = send(*combo(0x0D))
check("Enter is Return, no modifiers", got == [(True, 0x24, 0), (False, 0x24, 0)], got)
posted.clear(); inputs.send([("key", 0, 0xE9, 4), ("key", 0, 0xE9, 6)])
s = Q.CGEventKeyboardGetUnicodeString(posted[0], 4, None, None)
check("a typed character goes as Unicode (é)", len(posted) == 2 and s[1] == "é", s)
posted.clear(); inputs.send([("key", 0, 0xD83D, 4), ("key", 0, 0xDE00, 4), ("key", 0, 0xD83D, 6), ("key", 0, 0xDE00, 6)])
s = Q.CGEventKeyboardGetUnicodeString(posted[0], 4, None, None) if posted else (0, "")
check("a character beyond the BMP (😀) is put back together from its two halves", len(posted) == 2 and s[1] == "😀", s)
check("key_for_char: letters, capitals, US punctuation", K.key_for_char("a") == (0x41, False) and K.key_for_char("A") == (0x41, True)
      and K.key_for_char("?") == (0xBF, True) and K.key_for_char("@") == (0x32, True) and K.key_for_char("é") is None)

got = send(("mouse", 2, 0), ("mouse", 4, 0))
check("a click: left down, left up", [k for k, _ in got] == [Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp], got)
posted.clear(); inputs._last_click[:] = [0.0, (0, 0), 0]
inputs.send([("mouse", 2, 0), ("mouse", 4, 0), ("mouse", 2, 0), ("mouse", 4, 0)])
clicks = [Q.CGEventGetIntegerValueField(e, Q.kCGMouseEventClickState) for e in posted]
check("a double click counts 1, 1, 2, 2", clicks == [1, 1, 2, 2], clicks)
got = send(("key", 0x11, 0, 0), ("mouse", 2, 0), ("mouse", 4, 0), ("key", 0x11, 0, 2))
check("Ctrl+click is Cmd+click (adds to a selection)", got and all(f == CMD for _, f in got), got)
got = send(("mouse", 2, 0), ("move", 300, 300), ("mouse", 4, 0))
check("a move with the button held is a drag", got[1][0] == Q.kCGEventLeftMouseDragged, got)
posted.clear(); inputs.send([("mouse", 0x800, 120)])
check("one notch of the wheel up is three lines up", Q.CGEventGetIntegerValueField(posted[0], Q.kCGScrollWheelEventDeltaAxis1) == 3)
posted.clear(); inputs.send([("mouse", 0x800, (-240) & 0xFFFFFFFF)])
check("two notches down (as SendInput's unsigned mouseData) is six lines down", Q.CGEventGetIntegerValueField(posted[0], Q.kCGScrollWheelEventDeltaAxis1) == -6)

check("the Mac key codes read back as the keys Bubbl knows (Left Ctrl, Right Shift, A, F12)",
      inputs.vk_from_native(0x3B) == 0xA2 and inputs.vk_from_native(0x3C) == 0xA1 and inputs.vk_from_native(0x00) == 0x41 and inputs.vk_from_native(0x6F) == 0x7B)
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

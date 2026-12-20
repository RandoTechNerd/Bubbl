"""Ctrl twice = pause, three times = mute (2026-12-20). Fed with made-up key events: no real key is ever sent."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from mag import ctrltap
from mag.ctrltap import Taps, VK_LCONTROL as L, VK_RCONTROL as R

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

def play(events, side="both"):
    side = ctrltap.tap_vks(side) if isinstance(side, str) else side
    """events: (time, what, key). what: down, up, mouse, inj-down, inj-up. Returns what fired, read as the hook does."""
    t = Taps(side); fired = []
    for at, what, vk in events:
        a = t.due(at)
        if a: fired.append(a)
        if what == "down": t.key_down(vk, at)
        elif what == "up": t.key_up(vk, at)
        elif what == "inj-down": t.key_down(vk, at, injected=True)
        elif what == "inj-up": t.key_up(vk, at, injected=True)
        elif what == "mouse": t.mouse()
    end = events[-1][0]
    for i in range(1, 200):                       # the hook looks again every 10 ms after the last event
        a = t.due(end + i * 0.01)
        if a: fired.append(a)
    return fired

def taps(n, vk=L, start=0.0, hold=0.08, gap=0.15):
    ev = []; t = start
    for _ in range(n):
        ev += [(t, "down", vk), (t + hold, "up", vk)]; t += hold + gap
    return ev

check("Ctrl twice: pause", play(taps(2)) == ["pause"])
check("Ctrl three times: mute", play(taps(3)) == ["mute"])
check("Right Ctrl twice works too", play(taps(2, R)) == ["pause"])
check("one tap: nothing", play(taps(1)) == [])
check("four taps: nothing", play(taps(4)) == [])
check("Ctrl+C: nothing", play([(0, "down", L), (0.05, "down", 0x43), (0.08, "up", 0x43), (0.1, "up", L), (0.25, "down", L), (0.3, "down", 0x43), (0.33, "up", 0x43), (0.36, "up", L)]) == [])
check("a tap, then Ctrl+V: nothing", play(taps(1) + [(0.3, "down", L), (0.33, "down", 0x56), (0.35, "up", 0x56), (0.4, "up", L)]) == [])
check("held Ctrl (key repeat): nothing", play([(0, "down", L)] + [(0.3 + i * 0.03, "down", L) for i in range(10)] + [(0.7, "up", L), (0.8, "down", L), (0.85, "up", L)]) == [])
check("Ctrl held 0.4 s twice: nothing", play(taps(2, hold=0.4)) == [])
check("Ctrl, then a click (Ctrl+click): nothing", play([(0, "down", L), (0.05, "mouse", 0), (0.1, "up", L), (0.25, "down", L), (0.3, "up", L)]) == [])
check("a click between the taps: nothing", play([(0, "down", L), (0.08, "up", L), (0.15, "mouse", 0), (0.25, "down", L), (0.3, "up", L)]) == [])
check("slow taps (0.6 s apart): nothing", play(taps(2, gap=0.6)) == [])
check("taps typed by another program: nothing", play([(0, "inj-down", L), (0.05, "inj-up", L), (0.2, "inj-down", L), (0.25, "inj-up", L)]) == [])
check("double tap, then typing right away: nothing", play(taps(2) + [(0.5, "down", 0x41), (0.52, "up", 0x41)]) == [])
check("Left then Right Ctrl: counts as two taps of Ctrl", play([(0, "down", L), (0.08, "up", L), (0.2, "down", R), (0.28, "up", R)]) == ["pause"])
check("Right Ctrl only: Left taps do nothing", play(taps(2, L), "right") == [])
check("Right Ctrl only: Right taps pause", play(taps(2, R), "right") == ["pause"])
check("Left Ctrl only: Right taps do nothing", play(taps(3, R), "left") == [])
check("double then triple later: pause, then mute", play(taps(2) + taps(3, start=2.0)) == ["pause", "mute"])

# Every key choice, fed made-up events of its own key
for choice, (vks, label) in ctrltap.TAP_KEYS.items():
    k = vks[-1]
    check(f"{label}: twice pauses, three times mutes", play(taps(2, k), choice) == ["pause"] and play(taps(3, k), choice) == ["mute"])
    other = 0x91 if k != 0x91 else 0xA1
    check(f"{label}: another key tapped does nothing", play(taps(2, other), choice) == [])
check("a pressed key (F12) works", play(taps(2, 0x7B), "vk:7B") == ["pause"])
check("Right Shift: Shift+A (a capital) does nothing", play([(0, "down", 0xA1), (0.05, "down", 0x41), (0.08, "up", 0x41), (0.1, "up", 0xA1), (0.25, "down", 0xA1), (0.3, "up", 0xA1)], "rshift") == [])
check("Right Alt: AltGr's own Left Ctrl doesn't break the count", play([(0, "down", L), (0.01, "down", 0xA5), (0.08, "up", 0xA5), (0.09, "up", L),
                                                                      (0.25, "down", L), (0.26, "down", 0xA5), (0.33, "up", 0xA5), (0.34, "up", L)], "ralt") == ["pause"])
check("Off watches nothing", ctrltap.tap_vks("off") == ())

for vk, why in ((0x1B, "Escape"), (0x20, "Space"), (0x0D, "Enter"), (0x09, "Tab"), (0x41, "A"), (0x35, "5"), (0x65, "numpad 5")):
    check(f"{why} is refused, with a reason", bool(ctrltap.refused(vk)) and ctrltap.tap_vks(f"vk:{vk:02X}") == (), ctrltap.refused(vk))
check("F12 and Scroll Lock are allowed", not ctrltap.refused(0x7B) and not ctrltap.refused(0x91))

w = ctrltap.watched
check("default: either Ctrl", w({})[0] == (L, R))
check("push to talk on Either Ctrl (the default): taps still pause, and says hold to talk", w({"mode": "ptt"}) == ((L, R), "Hold Ctrl to talk. Tap it twice to pause, three times to mute."))
check("push to talk: Left Ctrl taps still pause (one key, two jobs)", play(taps(2, L), w({"mode": "ptt"})[0]) == ["pause"])
check("push to talk on Right Shift: no shared-key note", w({"mode": "ptt", "ptt_key": "rshift"}) == ((L, R), ""))
check("push to talk key: Either Ctrl by default", ctrltap.ptt_key({}) == ((L, R), "Ctrl"))
check("push to talk key: a pressed key", ctrltap.ptt_key({"ptt_key": "vk:7B", "ptt_key_name": "F12"}) == ((0x7B,), "F12"))

# Holding the key to talk (the listener's gate), fed which keys are down
sys.path.insert(0, os.path.dirname(HERE)); import voice
def hold(events, vks=(L, R), wheel=None, step=0.03, until=None):
    """events: (time, set of keys down). Returns (talking at each step, cancelled at any point)."""
    g = voice.HoldGate(vks); out = []; cancelled = False; t = 0.0; end = until or (events[-1][0] + 0.3); k = 0; down = set()
    while t <= end:
        while k < len(events) and events[k][0] <= t: down = events[k][1]; k += 1
        out.append((round(t, 2), g.update(t, down, wheel if (wheel and t >= wheel) else 0.0)))
        if g.cancelled: cancelled = True; g.cancelled = False
        t += step
    return out, cancelled
talk = lambda out: [t for t, on in out if on]
o, c = hold([(0, {L, 0x11}), (0.8, set())])
check("held 0.8 s by itself: talks from 0.3 s until let go", talk(o) and 0.29 <= talk(o)[0] <= 0.33 and talk(o)[-1] < 0.8 and not c, talk(o)[:1])
o, c = hold([(0, {L, 0x11}), (0.12, set())])
check("a quick tap never talks", not talk(o) and not c)
o, c = hold([(0, {L, 0x11}), (0.5, {L, 0x11, 0x43}), (0.6, {L, 0x11}), (0.9, set())])
check("Ctrl+C in the middle of a hold: stops, and what was heard is dropped", talk(o) and max(talk(o)) < 0.5 and c)
o, c = hold([(0, {L, 0x11}), (0.1, {L, 0x11, 0x56}), (0.15, {L, 0x11}), (0.9, set())])
check("Ctrl+V early: never talks for that hold", not talk(o))
o, c = hold([(0, {L, 0x11}), (0.2, {L, 0x11, 0x01}), (0.3, {L, 0x11}), (0.9, set())])
check("Ctrl+click: never talks", not talk(o))
o, c = hold([(0, {L, 0x11}), (0.9, set())], wheel=0.5)
check("Ctrl+scroll: stops and drops", talk(o) and max(talk(o)) < 0.5 and c)
o, c = hold([(0, {0x10, 0xA0}), (0.05, {0x10, 0xA0, L, 0x11}), (0.9, set())])
check("Shift held first, then Ctrl (a shortcut): never talks", not talk(o))
o, c = hold([(0, {L, 0x11}), (0.6, set()), (0.8, {L, 0x11}), (1.4, set())])
check("let go and held again: talks again", any(0.6 > t for t in talk(o)) and any(t > 1.05 for t in talk(o)))
o, c = hold([(0, {R, 0x11}), (0.8, set())], vks=(L,))
check("Left Ctrl push to talk: Right Ctrl held does nothing", not talk(o))

no = lambda p: False
check("no other app: no note", ctrltap.conflicts(set(), exists=no) == [])
check("JetBrains running: named", ctrltap.conflicts({"pycharm64.exe"}, exists=no) == ["JetBrains IDEs (Run Anything)"])
check("JetBrains installed: named", ctrltap.conflicts(set(), exists=lambda p: p.endswith("JetBrains")) == ["JetBrains IDEs (Run Anything)"])
check("Listary running: named", ctrltap.conflicts({"listary.exe"}, exists=no) == ["Listary"])
n1 = ctrltap.conflict_note({}, ["Listary"])
check("note names the app and suggests other keys", n1.startswith("Listary also reacts to Ctrl twice") and "Right Shift or Scroll Lock" in n1, n1)
check("PowerToys alone: Right Ctrl is suggested too", "Right Ctrl, Right Shift or Scroll Lock" in ctrltap.conflict_note({}, ["PowerToys Find My Mouse"]))
check("no note when the key isn't a Ctrl", ctrltap.conflict_note({"ctrl_taps": "scroll"}, ["Listary"]) == "")
check("the choice is never changed for you", ctrltap.watched({})[0] == (L, R))
check("PowerToys check runs (not installed here)", ctrltap.powertoys_find_my_mouse() in (True, False))
import ast, re as _re
src = open(os.path.join(os.path.dirname(HERE), "freefall.py"), encoding="utf-8").read()
lit = _re.search(r"^PTT_KEYS = (\{.*?\})\n", src, _re.S | _re.M)
check("push to talk keys match freefall.py's", lit is not None and ast.literal_eval(lit.group(1)) == ctrltap.PTT_KEYS)
import time
h = ctrltap.Hook((L, R), lambda act: None); h.start(); time.sleep(0.5)
installed = h.ok; h.stop(); h.thread.join(2.0)
check("the real hook installs (watch only) and comes out cleanly", installed and not h.thread.is_alive())
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

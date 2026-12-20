"""'Hey Bubbl or hold Ctrl' (2026-12-20), the default way of listening: the wake phrase works as always, and anything said with
the push to talk key held is for Bubbl too. Wake phrase only and push to talk only are unchanged."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(1, os.path.dirname(ROOT)); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, voice
from mag import ctrltap
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
def keyed(t):
    h = voice.Heard(t); h.keyed = True; return h
a = freefall.addressed
check("held key, no name: for Bubbl", a(keyed("what's three plus three"))[1] and a(keyed("what's three plus three"))[0].startswith("what's three"))
check("held key, with the name: the name is taken off", a(keyed("Hey Bubbl, what time is it"))[0].lower().startswith("what time"))
check("no key, no name: not for Bubbl (only the hint may show)", not a("what's three plus three")[1])
check("no key, the wake phrase: works as always", a("Hey Bubbl, what time is it") == ("what time is it", True) or a("Hey Bubbl, what time is it")[1])
check("push to talk only: everything heard is for Bubbl", a("what's three plus three", ptt=True)[1])
check("default mode is Hey Bubbl or hold Ctrl", freefall.listen_mode({}) == "both" and ctrltap.listen_mode({}) == "both")
check("saved modes are kept", [freefall.listen_mode({"mode": m}) for m in ("wake", "ptt", "both")] == ["wake", "ptt", "both"])
check("label", freefall.listen_label({}) == "Hey Bubbl or hold Ctrl" and freefall.listen_label({"mode": "ptt"}) == "Push to talk (hold Ctrl)", freefall.listen_label({}))
for q in ["both mode", "hey bubble or control mode", "use both", "bubbl or ctrl mode", "switch to wake word or push to talk"]:
    check(f"'{q}' switches to Hey Bubbl or hold Ctrl", bool(freefall.OUR_BOTHMODE.match(q)))
for q in ["both of them", "use both hands", "control the volume"]:
    check(f"'{q}' does not", not freefall.OUR_BOTHMODE.match(q))
check("in both modes holding Ctrl talks, so taps say hold to talk", ctrltap.watched({})[1].startswith("Hold Ctrl to talk"))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

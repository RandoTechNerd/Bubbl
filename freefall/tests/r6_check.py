"""Round 6 rules with no app: calendar events from speech, call app keys, radio and mic phrases, spoken system keys.
Nothing is switched. Run: python tests\\r6_check.py"""
import os, sys, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import keyspeak as k
fails = total = 0
def check(name, ok, got=""):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"   got {got!r}")); fails += 0 if ok else 1
now = dt.datetime(2026, 12, 18, 2, 30)          # a Friday
for said, title, start, mins in [("tomorrow at 3 pm called dentist", "Dentist", dt.datetime(2026, 12, 19, 15), 60),
                                 ("lunch with Sam tomorrow at 1", "Lunch with Sam", dt.datetime(2026, 12, 19, 13), 60),
                                 ("next monday at 9:30 am titled standup for 15 minutes", "Standup", dt.datetime(2026, 12, 21, 9, 30), 15),
                                 ("december 24 at noon called family lunch", "Family lunch", dt.datetime(2026, 12, 24, 12), 60),
                                 ("team call on Friday at 10 for 30 minutes", "Team call", dt.datetime(2026, 12, 25, 10), 30)]:
    e = k.parse_event(said, now)
    check(f"event: {said}", e and e["title"] == title and e["start"] == start and e["minutes"] == mins, e)
check("no day and no time is not an event", k.parse_event("with the team", now) is None)
for t, app in [("Meeting with Sam | Microsoft Teams", "teams"), ("Zoom Meeting", "zoom"), ("Meet - abc-defg-hij - Google Chrome", "meet"), ("Untitled - Notepad", "")]:
    check(f"call app from title: {t}", k.call_app(t) == app, k.call_app(t))
check("Teams leave key", k.CALL_APPS["teams"]["leave"] == "ctrl+shift+h")
for said, kind, on in [("turn off wifi", "wifi", False), ("turn on wi-fi", "wi-fi", True), ("turn bluetooth off", "bluetooth", False), ("disable bluetooth", "bluetooth", False)]:
    m = k.RADIO.match(said); got_on = m and (m.group("a") or m.group("b") or ("on" if (m.group("c") or "").lower() == "enable" else "off")).lower() == "on"
    check(f"radio: {said}", m is not None and got_on == on)
check("'turn on the lights' is not a radio", k.RADIO.match("turn on the lights") is None)
check("mic: mute my mic / turn the microphone on", k.MIC.match("mute my mic") and k.MIC.match("turn the microphone on"))
check("press the windows key = win", k.spoken_combo("press the windows key") == "win")
check("press volume mute = volumemute", k.spoken_combo("press volume mute") == "volumemute")
check("'I'm going to sleep' is not a key", k.spoken_keys("I'm going to sleep") is None)
check("turn it up a notch", k.VOL_NOTCH.match("turn it up a notch") is not None)
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)

"""Timers without the face process: the card commands are collected instead of sent, and the chime is silent.
Checks starting, the on-screen messages, ringing and speaking when time is up, hushing, pause and resume, adding time,
time left, cancelling and a click on the card dismissing it. Run: python tests\\timers_check.py"""
import os, sys, time, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import timers, zoomer
sent = []; dismissed = []
def fake(msg, timeout=0.3):
    sent.append(msg)
    if msg.get("op") == "list":
        d = list(dismissed); dismissed.clear(); return {"ok": True, "dismissed": d}
    return {"ok": True}
zoomer._send = fake; zoomer.bubble = lambda *a, **k: None
timers._chime = lambda: None
said = []; timers.say = lambda text, mood="happy": said.append(text)
class St:
    args = types.SimpleNamespace(dry_run=False)
    def say(self, text, mood="heard"): said.append(text)
st = St()
fails = total = 0
def check(name, ok):
    global fails, total
    total += 1; print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

check("start", timers.cmd(st, "set a pasta timer for 12 minutes", "x") and said[-1] == "Pasta timer set for 12 minutes."
      and any(m.get("op") == "start" and m.get("label") == "pasta" and m.get("total") == 720 for m in sent))
timers.cmd(st, "set a timer for 1 second", "x")
time.sleep(2.2)
check(f"rings and says so ({said[-1]})", timers.ringing() and "Time's up" in said[-1] and any(m.get("op") == "done" for m in sent))
check("'stop' hushes it", timers.wanted("stop") and timers.cmd(st, "stop", "x") and not timers.ringing())
check("pasta still running", len(timers.TIMERS) == 1)
timers.cmd(st, "pause the pasta timer", "x"); t = next(iter(timers.TIMERS.values()))
left = t["paused_left"]; time.sleep(1.1)
check("pause holds the time", left is not None and timers._left(t) == left)
timers.cmd(st, "resume the timer", "x"); check("resume", t["paused_left"] is None and 715 < timers._left(t) <= 720)
timers.cmd(st, "add 5 minutes to the timer", "x"); check("add 5 minutes", 1015 < timers._left(t) <= 1020 and t["total"] == 1020)
timers.cmd(st, "how much time is left", "x"); check(f"time left ({said[-1]})", said[-1].startswith("16 minutes"))
timers.cmd(st, "set a laundry timer for an hour and a half", "x")
timers.cmd(st, "how much time is left", "x"); check(f"two timers ({said[-1]})", "Pasta:" in said[-1] and "Laundry: 1 hour and 30 minutes left." in said[-1])
timers.cmd(st, "cancel the laundry timer", "x"); check("cancel by name", len(timers.TIMERS) == 1 and next(iter(timers.TIMERS.values()))["label"] == "pasta")
dismissed.append(next(iter(timers.TIMERS))); timers.start(1, ""); time.sleep(1.4)
check("a click on the card dismisses it", all(t["label"] != "pasta" for t in timers.TIMERS.values()))
timers.cmd(st, "cancel all timers", "x"); check("cancel all", not timers.TIMERS)
check("'stop' alone is not a timer command when nothing rings", not timers.wanted("stop"))
print(f"\n{total - fails} of {total} passed"); sys.exit(1 if fails else 0)

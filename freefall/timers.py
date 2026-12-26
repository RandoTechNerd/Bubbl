"""Timers you can see from across the room.

"Set a timer for 10 minutes", "pasta timer for 12 minutes", "timer for an hour and a half called laundry", "remind me in 20
minutes to call Dana". Each one is a big countdown card on screen (the face process draws it; this module keeps time,
rings and speaks). Several can run at once. "How much time is left", "pause the timer", "resume the pasta timer", "add 5
minutes to the timer", "cancel the laundry timer", "cancel all timers", "make the timer bigger". Alarms are timers that end at
a time of day ("set an alarm for 7 am", "wake me up at 6:30"); "cancel the alarm" leaves the other timers alone. A stopwatch
counts up with no card ("start a stopwatch", "how long has the stopwatch been running", "stop the stopwatch"). When one is up it chimes
and says so, and keeps chiming every few seconds for a minute, until "stop", "OK" or a click on the card (no wake phrase
needed while it rings).
"""
import datetime
import re
import threading
import time

import zoomer

WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50,
         "sixty": 60, "ninety": 90, "a couple of": 2, "a couple": 2, "couple of": 2, "a few": 3, "few": 3}
_NUM = r"(?:\d+(?:\.\d+)?|" + "|".join(sorted((re.escape(w) for w in WORDS), key=len, reverse=True)) + r")"
_UNIT = r"(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)"
_PART = _NUM + r"(?:\s+and\s+a\s+half)?\s*-?\s*" + _UNIT + r"(?:\s+and\s+a\s+half)?"
DUR = r"(?:" + _PART + r"(?:\s*(?:,|and)?\s*" + _PART + r")*|half an hour|an hour and a half|a half hour|quarter of an hour|a quarter hour)"

_LABEL = r"(?:\s+(?:called|named|labelled|labeled|for(?: the)?|to)\s+(?P<label>.+))?"
START = re.compile(r"^(?:please\s+)?(?:set|start|put on|give me|make|create|run)(?: me)?(?: an?| the)?\s+(?:(?P<pre>[a-z][a-z ]{0,20}?)\s+)?timer(?: for| of)?\s+(?P<dur>" + DUR + r")" + _LABEL + r"$"
                   r"|^(?:please\s+)?(?:set|start|put on|give me|make|run)(?: me)?(?: an?)?\s+(?P<dur2>" + DUR + r")\s+(?:(?P<pre2>[a-z][a-z ]{0,20}?)\s+)?timer" + _LABEL.replace("label", "label2") + r"$"
                   r"|^(?P<dur3>" + DUR + r")\s+(?:(?P<pre3>[a-z][a-z ]{0,20}?)\s+)?timer" + _LABEL.replace("label", "label3") + r"$"
                   r"|^(?:(?P<pre4>[a-z][a-z ]{0,20}?)\s+)?timer(?: for)?\s+(?P<dur4>" + DUR + r")" + _LABEL.replace("label", "label4") + r"$"
                   r"|^(?:remind me|tell me|alert me|ping me) in\s+(?P<dur5>" + DUR + r")(?:\s+(?:to|that|about)\s+(?P<label5>.+))?$", re.I)
def _W(n=""):
    """Which timer: "the timer", "the pasta timer", "all timers", "the alarm". Each use needs its own group name (which, which2...)."""
    return (r"(?:(?:the|my|all(?: the)?|all of the|all my)\s+)?(?:(?P<which" + n + r">[a-z][a-z ]{0,20}?)\s+)?"
            r"(?P<kind" + n + r">timers?|alarms?|reminders?|countdowns?)")
_WHICH = _W()
LEFT = re.compile(r"^(?:how (?:much|long) (?:time )?(?:is |have i got |do i have )?(?:left|remaining|to go)(?: on " + _W() + r")?|how long (?:until|till|before) " + _W("2") + r"(?: is done| goes off| rings)?"
                  r"|(?:what(?:'s| is) (?:on )?|check )" + _W("3") + r"|(?:what|which) (?:timers|alarms|reminders) (?:do i have|have i got|are)(?: there)?(?: (?:set|on|going|running|active))?(?: right now| now)?"
                  r"|(?:list|show|show me|read me|tell me) (?:all )?(?:of )?(?:my|the) (?:timers|alarms|reminders)|do i have (?:any )?(?:timers|alarms|reminders)(?: (?:set|on|going|running))?)$", re.I)
CANCEL = re.compile(r"^(?:cancel|delete|clear|end|kill|remove|stop|turn off|get rid of) " + _WHICH + r"$", re.I)
PAUSE = re.compile(r"^(?:pause|hold|freeze) " + _WHICH + r"$", re.I)
RESUME = re.compile(r"^(?:resume|continue|unpause|restart|start) " + _WHICH + r"(?: again)?$", re.I)
ADD = re.compile(r"^(?:add|put) (?P<dur>" + DUR + r") (?:to|on|onto|on to) " + _W() + r"$|^(?:give|add) " + _W("2") + r" (?:another |an extra )?(?P<dur2>" + DUR + r")$", re.I)
SIZE = re.compile(r"^make (?:the |my )?timers? (?P<s>bigger|larger|huge|giant|smaller|normal|regular|small)$", re.I)
# Alarms: a time of day. "7", "7 am", "6:30 a.m.", "8:15 tonight", "noon".
_AT = r"(?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s*(?P<ap>am|pm|a\.m\.?|p\.m\.?|in the morning|tonight|in the evening|at night|in the afternoon|tomorrow morning)?|(?P<named>noon|midnight)"
ALARM = re.compile(r"^(?:(?:set|make|create|start|put on|give me)(?: me)?(?: an?| the| my)? alarm|alarm|wake me(?: up)?|get me up)(?: for| at)? (?:" + _AT + r")"
                   r"(?:\s+(?:called|named|labelled|labeled|for|to)\s+(?P<label>.+))?$", re.I)
WATCH_START = re.compile(r"^(?:(?:start|begin|run|set|give me|open)(?: me)?(?: a| the| my)? )?stop ?watch$", re.I)
WATCH_STOP = re.compile(r"^(?:stop|end|pause|finish) (?:the |my )?stop ?watch$", re.I)
WATCH_LEFT = re.compile(r"^(?:how long has (?:the |my )?stop ?watch been (?:running|going|on)|(?:check|what(?:'s| is) on|what does) (?:the |my )?stop ?watch(?: say)?|lap|split)$", re.I)
WATCH = {"start": None}

HUSH = re.compile(r"^(?:stop|ok|okay|thanks|thank you|got it|dismiss|enough|quiet|shut up|stop (?:the )?(?:alarm|ringing|chime|beeping|timer)|turn (?:it|that) off|i(?:'m| am) (?:here|up|coming))$", re.I)

TIMERS = {}           # id -> {"end", "total", "label", "paused_left", "ringing", "rang_at"}
_LOCK = threading.Lock()
_SEQ = [0]
say = lambda text, mood="happy": None     # set by freefall to Steerer.say
CURRENT = {"size": "big"}
SIZE_SAVE = lambda size: None
ELSEWHERE = lambda msg: False              # set by pages.py: True when a window of its own shows this timer, so the card is not needed


def seconds(text):
    """'1 hour 30 minutes' -> 5400.0; 'an hour and a half' -> 5400.0; None if no duration."""
    t = " " + (text or "").lower().replace("-", " ") + " "
    fixed = {"half an hour": 1800, "a half hour": 1800, "an hour and a half": 5400, "quarter of an hour": 900, "a quarter hour": 900}
    for k, v in fixed.items():
        if k in t:
            return float(v)
    total, found = 0.0, False
    for m in re.finditer(r"(" + _NUM + r")(\s+and\s+a\s+half)?\s*(" + _UNIT + r")\b(\s+and\s+a\s+half)?", t, re.I):
        n = m.group(1).lower(); v = float(n) if re.match(r"\d", n) else float(WORDS.get(n, 0))
        if m.group(2) or m.group(4):
            v += 0.5
        u = m.group(3).lower()
        total += v * (3600 if u.startswith("h") else 1 if u.startswith("s") else 60); found = True
    return total if found and total > 0 else None


def words(secs):
    secs = int(round(secs)); h, rem = divmod(secs, 3600); m, s = divmod(rem, 60)
    out = []
    if h: out.append(f"{h} hour{'s' if h != 1 else ''}")
    if m: out.append(f"{m} minute{'s' if m != 1 else ''}")
    if s and not h: out.append(f"{s} second{'s' if s != 1 else ''}")
    return " and ".join(out) if out else "no time"


def _label(raw):
    raw = (raw or "").strip(" .")
    raw = re.sub(r"^(?:the|a|an|my)\s+", "", raw, flags=re.I)
    return "" if raw.lower() in ("", "a", "an", "the", "new", "quick", "me") else raw[:40]


def _send(**msg):
    if ELSEWHERE(msg):
        return {"ok": True}
    return zoomer._send(dict(cmd="timer", **msg), timeout=0.5)


def _left(t):
    return t["paused_left"] if t["paused_left"] is not None else max(0.0, t["end"] - time.time())


def _which(m):
    return next((v for k, v in m.groupdict().items() if k.startswith("which") and v), None)


def _kind(m):
    return next((v for k, v in m.groupdict().items() if k.startswith("kind") and v), "")


def alarm_time(m, now=None):
    """The next moment (a datetime) for an ALARM match: "7 am" is tomorrow if 7 am has gone; a bare "7" is the next 7 o'clock."""
    now = now or datetime.datetime.now()
    if m.group("named"):
        h, mi, ap = (12 if m.group("named").lower() == "noon" else 0), 0, "set"
    else:
        h, mi, ap = int(m.group("h")), int(m.group("mi") or 0), (m.group("ap") or "").lower().replace(".", "")
    if h > 23 or mi > 59:
        return None
    if re.match(r"pm|tonight|in the evening|at night|in the afternoon", ap) and h < 12:
        h += 12
    if re.match(r"am|in the morning|tomorrow morning", ap) and h == 12:
        h = 0
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if not ap and h <= 12:                               # "wake me at 7": the next 7 o'clock, morning or evening
        while t <= now:
            t += datetime.timedelta(hours=12)
    while t <= now:
        t += datetime.timedelta(days=1)
    return t


def _find(which, kind=""):
    """The timers a name points at: one by label, else all (when there is only one, or "all" was said). Saying alarm or
    reminder keeps to those, so "cancel the alarm" leaves the pasta timer running."""
    with _LOCK:
        items = list(TIMERS.items())
    k = (kind or "").lower()
    if k.startswith("alarm"):
        items = [(tid, t) for tid, t in items if t.get("alarm")]
    elif k.startswith("reminder"):
        items = [(tid, t) for tid, t in items if t.get("remind")]
    w = (which or "").strip().lower()
    if w and w not in ("all", "all the", "the", "my", "every"):
        hit = [(k, t) for k, t in items if t["label"] and (w in t["label"].lower() or t["label"].lower() in w)]
        if hit:
            return hit
    return items


def start(secs, label=""):
    with _LOCK:
        _SEQ[0] += 1; tid = f"t{_SEQ[0]}"
        TIMERS[tid] = {"end": time.time() + secs, "total": float(secs), "label": label, "paused_left": None, "ringing": False, "rang_at": 0.0}
    _send(op="start", id=tid, end=TIMERS[tid]["end"], total=secs, label=label)
    _ensure_ringer()
    return tid


def _update(tid):
    t = TIMERS[tid]
    _send(op="update", id=tid, end=t["end"], total=t["total"], paused_left=t["paused_left"])


def cancel(tid):
    with _LOCK:
        TIMERS.pop(tid, None)
    _send(op="cancel", id=tid)


def ringing():
    return any(t["ringing"] for t in TIMERS.values())


def hush():
    for tid in [k for k, t in TIMERS.items() if t["ringing"]]:
        cancel(tid)


_RINGER = {"thread": None}


def _chime():
    from platforms import P
    try:
        for f in (880, 1175, 1568):
            P.beep(f, 140)
    except Exception:
        pass


def _ensure_ringer():
    if _RINGER["thread"] and _RINGER["thread"].is_alive():
        return
    def loop():
        while TIMERS:
            now = time.time()
            try:
                got = _send(op="list") or {}
                for tid in got.get("dismissed") or []:
                    if tid in TIMERS:
                        with _LOCK:
                            TIMERS.pop(tid, None)
            except Exception:
                pass
            for tid, t in list(TIMERS.items()):
                if t["paused_left"] is not None:
                    continue
                if not t["ringing"] and now >= t["end"]:
                    t["ringing"] = True; t["rang_at"] = now
                    _send(op="done", id=tid)
                    _chime()
                    if t.get("alarm"):
                        say(f"It's {t['alarm']}. Your alarm" + (f" for {t['label']}" if t["label"] and not t["label"].startswith("Alarm ") else "") + " is going off.", "happy")
                    elif t.get("remind") and t["label"]:
                        say(f"Time to {t['label']}.", "happy")
                    else:
                        name = f"{t['label']} timer" if t["label"] else f"{words(t['total'])} timer"
                        say(f"Time's up: your {name} is done.", "happy")
                elif t["ringing"]:
                    if now - t["rang_at"] > 60:
                        cancel(tid)                      # a minute of chiming is enough; the card goes with it
                    elif int(now - t["rang_at"]) % 4 == 0:
                        _chime()
            time.sleep(0.5)
    _RINGER["thread"] = threading.Thread(target=loop, daemon=True); _RINGER["thread"].start()


def wanted(plain, ring_open=False):
    p = plain.strip(" .!?")
    if ringing() and HUSH.match(p):
        return True
    return any(rx.match(p) for rx in (START, LEFT, PAUSE, RESUME, ADD, SIZE, ALARM, WATCH_START, WATCH_STOP, WATCH_LEFT)) \
        or (bool(CANCEL.match(p)) and not re.match(r"^stop$", p, re.I))


def cmd(st, plain, command):
    """True when this was a timer request."""
    p = plain.strip(" .!?")
    dry = st.args.dry_run
    if ringing() and HUSH.match(p):
        print(f"\n> {command}   (timer: hushed)")
        if not dry:
            hush()
        zoomer.bubble("", "happy", ttl=4); return True
    m = START.match(p)
    if m:
        g = m.groupdict()
        dur = next(g[k] for k in ("dur", "dur2", "dur3", "dur4", "dur5") if g.get(k))
        secs = seconds(dur)
        if not secs:
            return False
        label = _label(next((g[k] for k in ("label", "label2", "label3", "label4", "label5") if g.get(k)), "") or next((g[k] for k in ("pre", "pre2", "pre3", "pre4") if g.get(k)), ""))
        print(f"\n> {command}   (timer: {words(secs)}{', ' + label if label else ''})")
        remind = bool(g.get("dur5"))
        if not dry:
            tid = start(secs, label); TIMERS[tid]["remind"] = remind
        if remind and label:
            st.say(f"I'll remind you to {label} in {words(secs)}.", "happy"); return True
        st.say(f"{label[:1].upper() + label[1:] + ' timer' if label else 'Timer'} set for {words(secs)}.", "happy"); return True
    m = ALARM.match(p)
    if m:
        now = datetime.datetime.now(); at = alarm_time(m, now)
        if not at:
            return False
        when = f"{at:%I:%M %p}".lstrip("0"); secs = (at - now).total_seconds()
        day = "" if at.date() == now.date() else " tomorrow"
        label = _label(m.group("label") or "")
        print(f"\n> {command}   (alarm: {when}{day}, {words(secs)} from now)")
        if not dry:
            tid = start(secs, label or f"Alarm {when}"); TIMERS[tid]["alarm"] = when
        st.say(f"Alarm set for {when}{day}, {words(secs)} from now.", "happy"); return True
    if WATCH_START.match(p):
        print(f"\n> {command}   (stopwatch: start)")
        WATCH["start"] = time.time()
        st.say("Stopwatch started. Say stop the stopwatch when you're done.", "happy"); return True
    for rx, what in ((WATCH_STOP, "stop"), (WATCH_LEFT, "check")):
        if rx.match(p):
            print(f"\n> {command}   (stopwatch: {what})")
            if WATCH["start"] is None:
                st.say("There's no stopwatch running. Say start a stopwatch.", "heard"); return True
            took = time.time() - WATCH["start"]
            if what == "stop":
                WATCH["start"] = None
            st.say(("Stopped at " if what == "stop" else "") + (words(took) if took >= 1 else "less than a second") + ("." if what == "stop" else " so far."), "happy"); return True
    m = ADD.match(p)
    if m:
        secs = seconds(m.group("dur") or m.group("dur2") or ""); hits = _find(_which(m), _kind(m))
        print(f"\n> {command}   (timer: add {secs})")
        if not hits:
            st.say("There's no timer running.", "heard"); return True
        if not dry and secs:
            for tid, t in hits[:1]:
                if t["paused_left"] is not None: t["paused_left"] += secs
                else: t["end"] = max(t["end"], time.time()) + secs; t["ringing"] = False
                t["total"] += secs; _update(tid)
        st.say(f"Added {words(secs or 0)}.", "happy"); return True
    for rx, what in ((PAUSE, "pause"), (RESUME, "resume")):
        m = rx.match(p)
        if m:
            hits = _find(_which(m), _kind(m))
            print(f"\n> {command}   (timer: {what})")
            if not hits:
                st.say("There's no timer running.", "heard"); return True
            if not dry:
                for tid, t in hits:
                    if what == "pause" and t["paused_left"] is None:
                        t["paused_left"] = max(0.0, t["end"] - time.time())
                    elif what == "resume" and t["paused_left"] is not None:
                        t["end"] = time.time() + t["paused_left"]; t["paused_left"] = None
                    _update(tid)
            st.say("Paused." if what == "pause" else "Running again.", "happy"); return True
    m = CANCEL.match(p)
    if m and not re.match(r"^stop$", p, re.I):
        kind = _kind(m).lower(); noun = "alarm" if kind.startswith("alarm") else "reminder" if kind.startswith("reminder") else "timer"
        hits = _find(_which(m), kind)
        print(f"\n> {command}   (timer: cancel {len(hits)})")
        if not hits:
            st.say(f"There's no {noun} {'set' if noun != 'timer' else 'running'}.", "heard"); return True
        if not dry:
            for tid, _ in hits:
                cancel(tid)
        st.say(f"{noun.capitalize()} cancelled." if len(hits) == 1 else f"All {len(hits)} {noun}s cancelled.", "happy"); return True
    m = LEFT.match(p)
    if m:
        hits = _find(_which(m), _kind(m))
        print(f"\n> {command}   (timer: time left)")
        if not hits:
            st.say("There's no timer running.", "heard"); return True
        def one(t, named):
            head = (t["label"][:1].upper() + t["label"][1:] + ": ") if named and t["label"] else ""
            body = f"{words(_left(t))} left" + (", paused" if t["paused_left"] is not None else "")
            return head + (body if head else body[:1].upper() + body[1:]) + "."
        st.say(" ".join(one(t, len(hits) > 1) for _, t in hits), "heard"); return True
    m = SIZE.match(p)
    if m:
        s = m.group("s").lower(); now = CURRENT["size"]
        if s in ("huge", "giant"): size = "huge"
        elif s in ("normal", "regular"): size = "normal"
        elif s in ("bigger", "larger"): size = "huge" if now == "big" else "big" if now == "normal" else "huge"
        else: size = "big" if now == "huge" else "normal"
        CURRENT["size"] = size
        print(f"\n> {command}   (timer size: {size})")
        if not dry:
            _send(op="size", size=size); SIZE_SAVE(size)
        st.say("Done.", "happy"); return True
    return False

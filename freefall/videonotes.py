"""Video notes, kept as they happen: every highlight, cut, retake, chapter and note while someone records or streams.

One folder per video in Documents\\Bubbl\\Videos, with a journal in it (journal.jsonl): one line per thing that happened, added
to the end and never rewritten. So a tag is on disk the moment it is made, a crash can lose at most the line being written, and
the two programs that make tags (Bubbl itself by voice, the lens by keyboard) each write a file of their own, never waiting.

Times are the computer's clock. resolve() turns them into places in the video, from when the recording started, paused and
stopped. No Qt, no AI and no window here. The words people say are in creator_words.py, the files editors read in creator_files.py.

Never written down: what is said on camera. Only when someone was talking (from, to), what was said to Bubbl, and the first
words of a line that was said twice, so an editor can tell which line it was.
"""
import json
import os
import secrets
import threading
import time

import appdir

CLOCK = [time.time]
KINDS = ("keep", "cut", "retake", "chapter", "note")           # what a person can tag
NAMES = {"keep": "Highlight", "cut": "Cut", "retake": "Retake", "chapter": "Chapter", "note": "Note", "again": "Said twice", "did": "Asked Bubbl"}
IDLE = 4 * 3600                 # nothing at all for this long: the notes were left on by mistake
LATE = 12.0                     # a tag this soon after the end still belongs to the video that just ended
UNSAVED = []                    # lines the disk refused (full, or gone): tried again with every new one
FILE = ["journal.jsonl"]        # each of the two programs has a file of its own (the lens: keys.jsonl), so they can never write over each other
FILES = ("journal.jsonl", "keys.jsonl")
LOCK = threading.Lock()
_seen = [None, {}]


def home():
    """Where the video folders go. BUBBL_NOTES_DIR moves it, as it does quick notes (the tests use it)."""
    return os.path.join(os.environ.get("BUBBL_NOTES_DIR") or os.path.join(os.path.expanduser("~"), "Documents", "Bubbl"), "Videos")


def _state_file():
    return os.path.join(appdir.DIR, "videonotes.json")


def state():
    """{"on": bool, "dir": folder, "began": time, "src": who started it, "last": {"dir", "ended"}, "due": [folders to write up]}. Cheap: it is asked many times a second."""
    try:
        s = os.stat(_state_file()); stamp = (s.st_mtime_ns, s.st_size)
    except OSError:
        return {}
    if _seen[0] != stamp:
        try:
            with open(_state_file(), encoding="utf-8") as f: got = json.load(f)
            _seen[1] = got if isinstance(got, dict) else {}; _seen[0] = stamp
        except (OSError, ValueError):
            return _seen[1]                                 # being replaced this very moment: what it was
    return _seen[1]


def _set_state(**changes):
    now = dict(state(), **changes); path = _state_file(); tmp = f"{path}.{os.getpid()}.{threading.get_ident()}"
    for wait in (0, .02, .05, .1, .2, .4):
        time.sleep(wait)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f: json.dump(now, f)
            os.replace(tmp, path); _seen[0] = None; return True
        except OSError:                                     # Windows: the other program has it open for an instant
            continue
    try: os.remove(tmp)
    except OSError: pass
    return False


def on():
    return bool(state().get("on"))


def folder():
    return state().get("dir") or ""


def _write(where, event):
    """One line at the end, in one go. It starts with a line break, so half a line left by a crash never spoils the next."""
    data = ("\n" + json.dumps(event, ensure_ascii=False)).encode("utf-8")
    fd = os.open(os.path.join(where, FILE[0]), os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o644)
    try:
        if os.write(fd, data) != len(data): raise OSError("the disk is full")
        if event["k"] in KINDS: os.fsync(fd)                # a tag survives a power cut too
    finally:
        os.close(fd)


def _put(where, event):
    with LOCK:
        UNSAVED.append((where, event))
        while UNSAVED:
            try: _write(*UNSAVED[0])
            except OSError as e:
                print(f"   (video notes: could not save: {e})")
                return False
            UNSAVED.pop(0)
    return True


def start(src="you", at=None):
    """Begin notes for a video, or carry on with the ones already on. Returns the folder, or '' when nothing can be written."""
    if on(): return folder()
    at = CLOCK[0]() if at is None else at; stem = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(at))
    for n in range(1, 20):
        where = os.path.join(home(), stem + (f" ({n})" if n > 1 else ""))
        try: os.makedirs(where)
        except FileExistsError: continue
        except OSError as e:
            print(f"   (video notes: no folder: {e})"); return ""
        break
    if not _put(where, {"k": "start", "t": at, "id": "start", "src": src}): return ""
    return where if _set_state(on=True, dir=where, began=at, src=src) else ""


def stop(at=None):
    """End them. The files for the editor are written by creator.tick, in Bubbl itself, whoever ended them."""
    s = state()
    if not s.get("on"): return ""
    at = CLOCK[0]() if at is None else at; where = s.get("dir") or ""
    _put(where, {"k": "stop", "t": at, "id": "stop"})
    _set_state(on=False, last={"dir": where, "ended": at}, due=[d for d in s.get("due") or [] if d != where] + [where])
    return where


def add(kind, at=None, auto=True, **more):
    """Write down one thing. With no notes running it goes to the video that ended a moment ago ("cut that", just after pressing
    stop), or starts some, so a tag is never lost. Returns the event, or None when it could not be kept."""
    now = CLOCK[0](); at = now if at is None else at; s = state(); where = s.get("dir") if s.get("on") else ""
    if not where:
        last = s.get("last") or {}
        if last.get("dir") and now - float(last.get("ended") or 0) < LATE and os.path.isdir(last["dir"]):
            where = last["dir"]; at = min(at, float(last["ended"]))
            _set_state(due=[d for d in s.get("due") or [] if d != where] + [where])
        elif auto: where = start("tag", at)
    if not where: return None
    event = dict({"k": kind, "t": round(at, 3), "id": secrets.token_hex(3)}, **{k: round(v, 3) if isinstance(v, float) else v for k, v in more.items() if v not in (None, "")})
    return event if _put(where, event) else None


def add_to(where, kind, at, **more):
    """Write into notes that have already ended: the video they belong to, a tag taken back, a chapter named."""
    e = dict({"k": kind, "t": round(at, 3), "id": secrets.token_hex(3)}, **{k: v for k, v in more.items() if v not in (None, "")}); return e if _put(where, e) else None


def read(where):
    """Everything in a journal, in order. A line cut short by a crash is left out."""
    out = []
    for name in FILES:
        try:
            with open(os.path.join(where, name), encoding="utf-8", errors="replace") as f:
                for line in f:
                    try: e = json.loads(line)
                    except ValueError: continue
                    if isinstance(e, dict) and isinstance(e.get("t"), (int, float)) and e.get("k"): out.append(e)
        except OSError: continue
    return sorted(out, key=lambda e: e["t"])


def live_tags(events):
    """The tags that stand: taken-back ones gone, names given later put in."""
    gone = {e.get("of") for e in events if e["k"] == "undo"}; fixes = [f for f in events if f["k"] == "fix"]; out = []
    for e in events:
        if e["k"] in KINDS + ("again", "did") and e.get("id") not in gone:
            e = dict(e)
            for f in fixes:
                if f.get("of") == e.get("id"): e.update({k: v for k, v in f.items() if k not in ("k", "t", "id", "of")})
            out.append(e)
    return out


def open_recs(events):
    """What is recording or streaming as far as the journal knows: {"record", "stream", "screen"}."""
    out = set()
    for e in events:
        if e["k"] == "rec": (out.add if e.get("what") == "start" else out.discard if e.get("what") == "stop" else lambda x: None)(e.get("out", "record"))
    return out


def last_active(where):
    e = read(where)
    return max((max(x["t"], float(x.get("b") or 0)) for x in e), default=0.0)


# ------------------------------------------------------------------ from the clock to places in the video
CUT_MOST, CUT_PLAIN = 45.0, 10.0            # a cut goes back to where the talking began, this far at most; with nobody heard talking, this far
KEEP_BEFORE, KEEP_AFTER = 15.0, 5.0


def runs(events, gap=0.35):
    """When someone was talking: [[from, to]], joined where the recogniser only split one long stretch."""
    out = []
    for a, b in sorted((float(e["a"]), float(e["b"])) for e in events if e["k"] == "say" and e.get("b", 0) > e.get("a", 0)):
        if out and a - out[-1][1] < gap: out[-1][1] = max(b, out[-1][1])
        else: out.append([a, b])
    return out


def _back(at, phrase_from, talk, floor):
    """Where the bad bit began: the start of what was being said, or of the last thing said when the tag came after a pause."""
    before = [r for r in talk if r[0] < phrase_from - 0.4]
    began = before[-1][0] if before else at - CUT_PLAIN
    if before and at - before[-1][1] > CUT_MOST: began = at - CUT_PLAIN
    return max(began, at - CUT_MOST, floor)


def spans(events):
    """Each tag with the stretch it means, in clock time: a cut and a retake reach back over what was just said, a highlight
    takes in the moments round it, the rest are points. What was tagged before a cut is never inside it."""
    talk = runs(events); tags = live_tags(events); out = []; floor = min((e["t"] for e in events), default=0.0); mark = floor
    for e in tags:
        t = float(e["t"]); p0, p1 = float(e.get("a") or t), float(e.get("b") or t); a = b = t
        if e["k"] in ("cut", "retake"): a, b = float(e["since"]) if e.get("since") else _back(p1, p0, talk, mark), p1
        elif e["k"] == "keep":
            a, b = max(floor, p0 - KEEP_BEFORE), p1 + KEEP_AFTER
            a = next((r[0] for r in talk if a - 5 <= r[0] <= a or (r[0] <= a <= r[1] and a - r[0] < 5)), a); b = next((r[1] for r in talk if r[0] <= b <= r[1] and r[1] - b < 10), b)
        elif e["k"] == "again": a, b = p0, p1
        if e["k"] in KINDS and e["k"] != "note": mark = max(mark, p1)
        out.append(dict(e, a=a, b=max(a, b)))
    return out


def recordings(events):
    """The videos these notes belong to: [{"out", "from", "to", "pauses": [[from, to]], "path", "loose"}]. A screen or camera
    recording comes before a stream. With none known, one made of the notes' own start and end."""
    out = []; open_ = {}; end = max((max(e["t"], float(e.get("b") or 0)) for e in events), default=0.0)
    for e in events:
        if e["k"] != "rec": continue
        o, what = e.get("out", "record"), e.get("what")
        if what == "start":
            if o in open_: open_.pop(o)["to"] = e["t"]
            open_[o] = r = {"out": o, "from": e["t"], "to": None, "pauses": [], "path": e.get("path") or "", "loose": bool(e.get("loose"))}; out.append(r)
        elif what == "pause" and o in open_: open_[o]["pauses"].append([e["t"], None])
        elif what == "resume" and o in open_ and open_[o]["pauses"] and open_[o]["pauses"][-1][1] is None: open_[o]["pauses"][-1][1] = e["t"]
        elif what == "stop" and o in open_:
            r = open_.pop(o); r["to"] = e["t"]; r["path"] = e.get("path") or r["path"]; r["from"] = float(e.get("began") or r["from"])       # began: from the file itself, when the start was only worked out
    found = [e for e in events if e["k"] == "found"]
    if found and not any(r["out"] != "stream" for r in out):
        f = found[-1]; out.append({"out": "file", "from": float(f["a"]), "to": float(f["b"]), "pauses": [], "path": f.get("path") or "", "loose": bool(f.get("loose"))})
    if not out:
        out = [{"out": "none", "from": min((e["t"] for e in events), default=0.0), "to": None, "pauses": [], "path": ""}]
    for r in out:
        if r["to"] is None: r["to"] = end
        for p in r["pauses"]:
            if p[1] is None: p[1] = r["to"]
    return sorted(out, key=lambda r: (r["out"] == "stream", r["from"]))


def place(rec, at):
    """Seconds into this recording at a moment on the clock. Paused time isn't in the video, so it doesn't count."""
    at = min(max(at, rec["from"]), rec["to"]); skipped = sum(max(0.0, min(at, b) - a) for a, b in rec["pauses"] if a < at)
    return max(0.0, at - rec["from"] - skipped)


def resolve(events):
    """[(recording, [tags with "at", "from", "to" in seconds into it], [talking, the same way])], one for each video."""
    all_ = spans(events); out = []; shift = sum(float(e.get("by") or 0) for e in events if e["k"] == "shift"); talk = runs(events); recs = recordings(events)
    fits = lambda r, t: r["from"] - 1.0 <= t <= r["to"] + (LATE if r is recs[-1] else 0.5)
    near = lambda t: min(recs, key=lambda r: max(r["from"] - t, t - r["to"], 0.0))          # made while nothing was recording: kept, at the nearest end
    for r in recs:
        sec = lambda x, r=r: round(max(0.0, place(r, x) + shift), 3)
        items = [dict({k: v for k, v in e.items() if k in ("id", "text", "by", "n")}, kind=e["k"], at=sec(e["t"]), **{"from": sec(e["a"]), "to": sec(e["b"])})
                 for e in all_ if fits(r, e["t"]) or (not any(fits(x, e["t"]) for x in recs) and near(e["t"]) is r)]
        whole = {e.get("id"): e for e in all_}
        for i in items:
            e = whole.get(i.get("id")) or {}
            if e.get("said"): i["said"] = [sec(e["said"][0]), sec(e["said"][1])]        # words meant for the editor, not for the video
        out.append((r, items, [[sec(a), sec(b)] for a, b in talk if b > r["from"] and a < r["to"]]))
    return out


def clock(sec, tenths=False):
    """75.4 -> "1:15". Hours only when there are some."""
    sec = max(0.0, float(sec)); sec = round(sec, 1) if tenths else int(sec); h, m, s = int(sec // 3600), int(sec % 3600 // 60), sec % 60
    tail = f"{s:04.1f}" if tenths else f"{int(s):02d}"
    return f"{h}:{m:02d}:{tail}" if h else f"{m}:{tail}"


def now_in(events, at=None):
    """Seconds into the video right now, for "Highlight, 3:12"."""
    r = [x for x in recordings(events)][0]; at = CLOCK[0]() if at is None else at; r = dict(r, to=max(r["to"], at))
    if r["pauses"] and r["pauses"][-1][1] and not any(e["k"] == "rec" and e.get("what") == "resume" and e["t"] >= r["pauses"][-1][0] for e in events): r["pauses"][-1] = [r["pauses"][-1][0], at]
    return place(r, at)

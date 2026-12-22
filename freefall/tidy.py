"""The desktop, tidied by voice where it can be watched: minimize every window one by one, put everything on the desktop
into a folder, take it all back out, do that again, and record it. No AI: rules and plain file moves.

    "clean up my desktop and put everything into a folder"        "take it all back out"
    "start recording, minimize all the windows, bring everything out of the desktop cleanup folder, then put it back in"
    "do that again and record it"

What keeps the files safe:
- Only things lying on the desktop move, and only between the desktop and one folder on it. They are renamed in place by
  the system (P.move_item), never copied, deleted or written over: when a name is taken, both are kept ("photo (2).png").
- Hidden and system files stay, and so do Bubbl's own folder, a download still coming in and a document that is open.
- tidy.json in Bubbl's data folder is written before and after every single move: what went where, and what it was called.
  Taking things out goes by that list, so it is exact, also after a stop halfway, a crash or a restart.
- The mouse moving, a click, or "stop" ends it after the item being moved. What moved stays moved, and it says how many.

It shows its work: Bubbl goes to each file, carries it over and sets it down (`_Show`, drawn by mag/carrier.py in the lens).
That is only a picture of what happens. Each file still moves by one P.move_item: as the bubble takes it off the desktop, or as
it sets it down there. The pointer is never touched. Where the icons can't be seen, or Bubbl is kept quiet, only the count shows.

`plan()` reads the words, `handle()` does them. `python tidy.py --snapshot FILE`, then `--compare FILE`, says whether every
file is still there and the same; those two only look.
"""
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata

import hands
import screen
import screenrec
import zoomer
from platforms import P

FOLDER = "Desktop cleanup"
DIR = os.path.join(P.data_root(), "Bubbl")
STATE = os.path.join(DIR, "tidy.json")
SPEED = 1.0                                        # every wait is multiplied by this (the tests make it small)
PACES = {"slow": (20.0, 0.15, 1.4), "normal": (10.0, 0.06, 0.7), "fast": (3.0, 0.02, 0.25)}   # seconds for the lot, least and most for one
CARRY = {"slow": (2.2, 1.0, 30.0, 0.3), "normal": (1.4, 0.55, 16.0, 0.14), "fast": (0.55, 0.3, 8.0, 0.1)}   # carried by the bubble: seconds for the first two, then quicker down to this, less when there are many (this long shared out), never under
SETTLE = 5.0                                       # the longest to wait for the desktop to show what has already moved
WINDOW_PAUSE = {"slow": 1.2, "normal": 0.6, "fast": 0.25}
MOUSE = 14                                         # how far the pointer may drift before it counts as the person taking it


class Stopped(Exception):
    """The person said stop ("voice") or took the mouse ("mouse")."""


class CannotGo(Exception):
    """It cannot be done, said in words for the person."""


# ------------------------------------------------------------------ the words
_DESK = r"(?:(?:the|my|this|your) )?(?:(?:whole|entire) )?(?:(?:mac|computer|pc)(?:'?s)? )?desk ?top"
_THINGS = r"(?:files?|things?|stuff|items?|icons?|folders?|screenshots?|recordings?|files and folders)"
_ALL = (r"(?:everything|every(?: single)? (?:thing|file|item|icon)|it(?: all)?|them(?: all)?|all|all (?:of )?(?:it|that|this|them)|"
        rf"(?:all )?(?:of )?(?:the|my|those|these|that) (?:\w+ )?{_THINGS})")
_ON = rf"(?: (?:(?:that(?:'?s| is| are)|which is) )?(?:on|from|off(?: of)?) {_DESK})"
_NEW = r"(?P<new>(?:a |one |another )?(?:(?:new|single) )?)folder"
_TO = (rf"(?:{_NEW}|(?:(?:the|that|its|my|their) )?(?:same )?folder|(?:(?:the|my|that) )?(?P<named>[\w][\w' -]{{1,40}}?)(?: folder)?)"
       rf"(?: (?:called|named) (?P<called>\x01\d+\x01))?(?: on {_DESK})?")
_FROM = rf"(?:(?:there|it|(?:the|that) folder)|(?:(?:the|my|that) )?(?P<named>[\w][\w' -]{{1,40}}?)(?: folder)?|(?:the |that )?folder (?:called|named) (?P<called>\x01\d+\x01))(?: on {_DESK})?"
_BACK_ON = rf"(?: (?:back )?(?:on|onto|to|on to) {_DESK})"
_WINS = (r"(?:everything|all|(?:all|every)(?: (?:of|the|my|these|those|open|single))* windows?|(?:the|my|these|those)(?: open)? windows)")

_STEPS = [(re.compile(rf"^(?:{p})$", re.I), do) for p, do in [
    (rf"(?:clean|tidy|clear|neaten|straighten) (?:up|off|out) (?:everything on )?{_DESK}(?: (?:into|in|to) {_TO})?", "in"),
    (rf"(?:clean|tidy|declutter|neaten) {_DESK}(?: up)?(?: (?:into|in|to) {_TO})?", "in"),
    (rf"(?:put|move|place|throw|tuck|sweep|stick|drop|gather|get|collect) {_ALL}{_ON}?(?: away| up)?(?: (?:in|into|inside|to) {_TO})", "in"),
    (rf"(?:put|tuck|sweep) {_ALL}{_ON} away", "in"),
    (rf"(?:put|move|tuck|bring|get|throw) {_ALL} (?:right |all )?back(?: away)? (?:in|into|inside|to)(?: {_FROM})?(?: again)?|(?:put|tuck) {_ALL} (?:back )?away(?: again)?", "backin"),
    (rf"(?:put|move|tuck) {_ALL} (?:in|into|inside) (?:there|it)(?: again)?", "backin"),
    (rf"(?:bring|take|pull|get|move|put|dump|empty|spill) {_ALL} (?:right )?(?:back )?out(?: again)?(?: of {_FROM})?{_BACK_ON}?", "out"),
    (rf"(?:bring|take|pull|get|move|put|dump) {_ALL} (?:right )?(?:back )?(?:out )?(?:of|from) {_FROM}{_BACK_ON}?", "out"),
    (rf"(?:bring|take|pull|get|move|put|dump) {_ALL}{_BACK_ON}(?: again)?(?: (?:from|out of) {_FROM})?", "out"),
    (rf"(?:put|get|bring|make|set) (?:{_ALL}|{_DESK}) (?:back )?(?:to )?(?:the way|how|where|like|as) (?:it|they|everything|things) (?:was|were)(?: before)?", "undo"),
    (rf"(?:put|get|bring) {_DESK} back|restore {_DESK}|undo (?:the |that |my )?(?:desktop )?(?:clean ?up|clean ?ing(?: up)?|tidy(?:ing)?(?: up)?)", "undo"),
    (rf"(?:empty|dump) (?:out )?{_FROM}{_BACK_ON}", "out"),
    (rf"(?:minimi[sz]e|hide|lower) {_WINS}|(?:show|see|go to)(?: me)? {_DESK}|(?:clear|move|put) (?:away )?all (?:of )?(?:the |my )?(?:open )?windows(?: away| down| out of the way)?", "min"),
    (r"(?:bring|put|get|open|pull) (?:all )?(?:of )?(?:the |my |those )?windows (?:back(?: up| again)?|up again)|(?:bring|put|get) back (?:all )?(?:the |my )?windows|"
     r"(?:restore|un-?minimi[sz]e) (?:all )?(?:of )?(?:the |my )?windows|(?:restore|un-?minimi[sz]e) everything", "winback"),
    (rf"(?:start|begin|make|take|do|turn on) (?:a |the |your |my )?(?:new )?(?:screen |video )?record(?:ing)?(?: (?:of )?(?:the |my |your )?(?:whole |entire )?(?:screen|{_DESK}))?(?: now)?|"
     rf"(?:screen[- ]?record|record|recording|film)(?: (?:the |my |your )?(?:whole |entire )?(?:screen|{_DESK}))?", "rec"),
    (r"(?:screen[- ]?record|record|recording|film|capture|get) (?:a video of |video of |a recording of )?(?:it|this|that|all of it|everything|yourself|the whole thing)(?: (?:on|as a|in a) (?:video|screen recording))?"
     r"(?: (?:while|as) you(?:'?re| are)? (?:do|doing) (?:it|that|this|so))?|(?:while |with )?(?:the )?(?:screen )?recording(?: it| this| that)|make (?:a |me a )?(?:video|recording) of (?:it|this|that)", "recwhole"),
    (r"(?:stop|end|finish|save)(?: the| your| my| that| this)?(?: screen)?(?: video)? ?recording(?: (?:the |my )?screen| it| now)?|stop filming", "stoprec"),
    (r"(?:keep|carry on|continue) recording|leave (?:it|the recording) (?:on|running|recording)", "keeprec"),
    (r"(?:do|run|play|show(?: me)?|try) (?:it|that|this|(?:the|that|this) (?:clean ?up|tidy(?:ing)?(?: up)?|whole thing|desktop clean ?up)|all (?:of )?(?:it|that))(?: all)?(?: over)?(?: again| once more| one more time)|"
     r"(?:redo|repeat) (?:it|that|this|(?:the|that|this) (?:clean ?up|tidy(?:ing)?(?: up)?|whole thing|desktop clean ?up|desktop thing))(?: all)?(?: again)?|(?:once|one time|one) more(?: time)?|again", "again"),
    (rf"(?:finish|continue|carry on|keep|go on|resume)(?: with)?(?: (?:cleaning|tidying|clearing)(?: up| off)?(?: {_DESK})?| (?:the )?rest| going| it| that| (?:the )?(?:clean ?up|tidying))?|finish up", "more"),
]]
_FILLER = re.compile(r"\b(?:like|basically|maybe|perhaps|just|please|really quick(?:ly)?|real quick|um+|uh+|you know|kind of|sort of|go ahead and|try to|for (?:me|us|the (?:video|camera|recording|promo))|on camera|so (?:that )?(?:i|we|you|people|everyone|they) can (?:actually )?(?:see|watch)(?: (?:it|that|them|you))?)\b", re.I)
_LEAD = re.compile(r"^(?:(?:can|could|would|will|do) you (?:want to |mind )?|"
                   r"(?:so|ok|okay|hey|well|alright|all right|great|now|and|but|then|also|first|next|finally|actually|this time|after that|can|could|would|will) (?=\S)|"
                   r"(?:i(?:'?d| would)? (?:want|like|need) (?:you )?to |i want you to |let'?s |let us |you (?:can|should|could) |we (?:can|should) |to ))+", re.I)
_NOISE = re.compile(r"^(?:so|ok|okay|hey|well|alright|all right|great|cool|yes|yeah|sure|now|and|but|then|also|first|next|finally|actually|this time|(?:make|do|take|have) (?:it|them|that|this)|go)?$", re.I)
_NOT_FOLDERS = re.compile(r"^(?:(?:the |my )?(?:desk ?top|same|new|a|the|there|it|here|this|that|(?:trash|rubbish|recycle|recycling|garbage)?(?: ?(?:can|bin))?|trash|bold|italics?|order|full screen|front|back))$", re.I)
_SLOW = re.compile(r"\b(?:(?:nice and |more |a (?:bit|little) (?:more )?|really |very )?(?:slowly|slower)|slow enough|nice and slow|one (?:at a time|by one)|bit by bit)\b", re.I)
_FAST = re.compile(r"\b(?:quickly|quicker|faster|as fast as you can|really fast|fast)\b", re.I)
_SPLIT = re.compile(r"\s*(?:[,;]|[.!?]+(?=\s|$)|\b(?:and then|and also|then|and|but|after that|followed by|while(?= recording))\b)\s*", re.I)
_CALLED = re.compile(r"\b(called|named)\s+(\"[^\"]+\"|\u201c[^\u201d]+\u201d|'[^']+'|.+?)(?=\s*$|\s*[,;.!?](?:\s|$)|\s+on (?:the|my) desk ?top\b|\s+(?:and then|then|and (?:then )?(?:also )?(?:record|put|bring|take|minimi|start|stop|save|hide|do|show|film|make)\w*)\b)", re.I)


def _bare(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _usual(name):
    """Is this the folder Bubbl uses, however it was said: "desktop cleanup", "the desktop clean up", "cleanup"."""
    return _bare(name) in ("desktopcleanup", "cleanup", "desktopcleaning", "cleanupdesktop", "desktopcleanedup")


def plan(text):
    """What was asked, as steps to do in order, or None when any part of it is not about this. Each step is a dict with "do"
    (in, backin, out, min, winback, rec, recwhole, stoprec, keeprec, again, more). `pace` and `sure` are on the first."""
    t = re.sub(r"\s+", " ", (text or "").replace("\u2019", "'")).strip()
    if not t or len(t) > 400 or not re.search(r"desk ?top|window|record|again|redo|repeat|once more|one more|back|out|folder|film|finish|carry on|keep going|the rest|minimi[sz]e|un-?minimi|files", t, re.I):
        return None
    names = []

    def held(m):
        names.append(m.group(2).strip("\"'\u201c\u201d ")); return f"{m.group(1)} \x01{len(names) - 1}\x01"
    t = _CALLED.sub(held, t)
    pace = "slow" if _SLOW.search(t) else "fast" if _FAST.search(t) else "normal"
    t = _FAST.sub(" ", _SLOW.sub(" ", _FILLER.sub(" ", t)))
    t = re.sub(r"\bfiles and folders\b", "files", t, flags=re.I)
    steps = []; desk = bool(re.search(r"desk ?top", t, re.I))
    for bit in _SPLIT.split(t):
        bit = _LEAD.sub("", re.sub(r"\s+", " ", bit).strip()).strip()
        if _NOISE.match(bit):
            continue
        hit = next(((m, do) for m, do in ((rx.match(bit), do) for rx, do in _STEPS) if m), None)
        if not hit:
            return None
        m, do = hit; g = m.groupdict(); step = {"do": do}
        if do == "undo":                                                 # "the way it was": only what Bubbl itself put away
            do = "out"; step = {"do": "out", "exact": True}
        if g.get("called"):
            step["folder"] = names[int(g["called"].strip("\x01"))]
        elif g.get("named"):
            step["folder"] = g["named"].strip(); step["loose"] = True      # a name said without "called": it must be a folder that is there
            if _usual(step["folder"]):
                step["folder"] = FOLDER; step.pop("loose")
            elif _NOT_FOLDERS.match(step["folder"]):
                return None
        if (g.get("new") or "").strip().endswith("new"):
            step["new"] = True
        step["weak"] = do in ("backin", "again", "more", "rec", "recwhole", "stoprec", "keeprec", "winback") and not re.search(r"desk ?top|clean ?up", bit, re.I) \
            or do in ("in", "out") and not (desk or step.get("folder") == FOLDER)
        if steps and steps[-1]["do"] == do and do in ("in", "out", "backin", "min", "rec", "recwhole"):     # "clean up my desktop and put everything into a folder": one step
            steps[-1].update({k: v for k, v in step.items() if k != "weak"}); steps[-1]["weak"] = steps[-1]["weak"] and step["weak"]
            continue
        steps.append(step)
    if not steps:
        return None
    steps[0]["pace"] = pace
    steps[0]["sure"] = any(not s["weak"] for s in steps)
    return steps


def sure(text):
    """Is this plainly a request about the desktop? Words only: for telling a request from chatter."""
    steps = plan(text)
    return bool(steps) and steps[0]["sure"]


# ------------------------------------------------------------------ the record
def _blank():
    return {"v": 1, "desktop": desktop(), "folders": {}, "current": "", "moving": None, "run": 0, "last": None, "unfinished": None,
            "windows": [], "bubble_was": None}


def desktop():
    return P.home_folder("desktop")


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
        if not isinstance(st, dict) or st.get("v") != 1 or st.get("desktop") != desktop():
            raise ValueError("another desktop")
    except FileNotFoundError:
        return _blank()
    except (OSError, ValueError):
        try:
            os.replace(STATE, STATE + f".{int(time.time())}.old")       # unreadable, or for another desktop: put aside, never thrown away
        except OSError:
            pass
        return _blank()
    full = _blank(); full.update(st)
    return _settle(full)


def save(st):
    """On the disk before this returns: the next thing that happens may be a file moving."""
    os.makedirs(DIR, exist_ok=True)
    tmp = STATE + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=0); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, STATE)


def _book(st, folder):
    return st["folders"].setdefault(folder, {"in": {}, "out": {}})


def _settle(st):
    """A move was under way when Bubbl last stopped: look at the disk to see whether it happened."""
    mv = st.get("moving")
    if mv:
        if os.path.lexists(mv["dst"]) and not os.path.lexists(mv["src"]):
            _note(st, mv)
        st["moving"] = None
    return st


def _note(st, mv):
    """Write down a move that happened."""
    b = _book(st, mv["folder"]); src, dst = os.path.basename(mv["src"]), os.path.basename(mv["dst"])
    if mv["way"] == "in":
        b["out"].pop(src, None)
        b["in"][dst] = {"name": mv["name"], "run": mv["run"], **({"spot": mv["spot"]} if mv.get("spot") else {})}      # spot: where it lay on the desktop
    else:
        b["in"].pop(src, None)
        b["out"][dst] = {"as": src, "name": mv["name"], "run": mv["run"]}


# ------------------------------------------------------------------ what may move
_PARTIAL = (".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp")


def _hidden(entry):
    if entry.name.startswith(".") or entry.name in ("Icon\r", "desktop.ini", "Thumbs.db", "$RECYCLE.BIN"):
        return True
    try:
        s = entry.stat(follow_symlinks=False)
    except OSError:
        return False
    return bool(getattr(s, "st_file_attributes", 0) & 0x6 or getattr(s, "st_flags", 0) & 0x8000)        # Windows hidden or system; a Mac's hidden flag


def _own_paths():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = [here, sys.executable, os.path.realpath(sys.executable), DIR, os.getcwd()]
    rec = screenrec.current()
    if rec:
        paths.append(rec.get("path") or "")
    return [os.path.normcase(os.path.realpath(p)) for p in paths if p] + [os.path.normcase(os.path.abspath(p)) for p in paths if p]


def _open_docs(names):
    """Documents that are open now, going by the lock file their app keeps beside them (~$report.docx, .~lock.report.odt#)."""
    out = set()
    for n in names:
        if n.startswith("~$"):
            out |= {d for d in names if not d.startswith("~$") and (d == n[2:] or (len(d) > 8 and d[2:] == n[2:]) or d[1:] == n[2:])}
        m = re.match(r"^\.~lock\.(.+)#$", n)
        if m:
            out.add(m.group(1))
    return out


def _listing(folder):
    """[(name, why it stays or "")] for everything a person sees in a folder, in the order they would read it."""
    try:
        with os.scandir(folder) as it:
            entries = list(it)
    except PermissionError:
        app = next((p.get("app") for p in P.permissions() if p.get("app")), "")
        raise CannotGo(f"{P.os_label} isn't letting me look at your desktop." + (f" Allow the Desktop folder for {app} in System Settings, under Privacy and Security, Files and Folders." if app else "")) from None
    except OSError as e:
        raise CannotGo(f"I couldn't open {os.path.basename(folder)}: {e.strerror or e}.") from None
    own, busy, out = _own_paths(), _open_docs([e.name for e in entries]), []
    for e in entries:
        if _hidden(e):
            continue
        real = os.path.normcase(os.path.abspath(e.path)); why = ""
        if any(p == real or p.startswith(real + os.sep) for p in own):
            why = "part of me"
        elif e.name.startswith("~$"):
            continue
        elif e.name.lower().endswith(_PARTIAL):
            why = "still downloading"
        elif e.name in busy:
            why = "open"
        elif e.is_symlink() and not os.path.isabs(os.readlink(e.path)):
            why = "a link that only works from there"
        out.append((e.name, why))
    return sorted(out, key=lambda x: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", x[0].lower())] if x[0][:1].isalpha() else ["", 0, x[0].lower()])


def _free(folder, name):
    """The name, or "name (2)" when something there has it already."""
    if not os.path.lexists(os.path.join(folder, name)):
        return name
    base, ext = os.path.splitext(name)
    if os.path.isdir(os.path.join(folder, name)) and " " in ext:
        base, ext = name, ""
    n = 2
    while os.path.lexists(os.path.join(folder, f"{base} ({n}){ext}")):
        n += 1
    return f"{base} ({n}){ext}"


def _clean_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", name or "").strip(" .")[:80].strip(" .")
    if re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)", name, re.I):
        name += " folder"
    return name[:1].upper() + name[1:] if name else ""


def _real_folder(path):
    """A true folder lying on the desktop: not a link or junction that would send the files somewhere else."""
    desk = desktop()
    return os.path.isdir(path) and not os.path.islink(path) and \
        os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.join(os.path.realpath(desk), os.path.basename(path)))


def _named(name):
    """The folder on the desktop somebody means by a name, or ""."""
    want = _bare(name)
    try:
        hits = [e.name for e in os.scandir(desktop()) if e.is_dir() and not e.name.startswith(".") and _bare(e.name) == want]
    except OSError:
        return ""
    return sorted(hits, key=lambda n: n.lower() != name.lower())[0] if hits else ""


def _folder_in(st, step):
    """Where "everything into a folder" goes (its path; it may not be there yet)."""
    name = _clean_name(step.get("folder") or "") or FOLDER
    there = _named(name)
    if step.get("loose") and not there:
        raise CannotGo(f"There's no folder called {name} on your desktop. Say put everything into a folder called {name}, and I'll make it.")
    if step.get("new") and not step.get("folder") and there and _listing(os.path.join(desktop(), there)):
        there = ""
    path = os.path.join(desktop(), there or name)
    if os.path.lexists(path) and not (there and _real_folder(path)):
        path = os.path.join(desktop(), _free(desktop(), name))          # a file, a link or a full folder has that name: a new one beside it
    return path


def _folder_out(st, step):
    """The folder "take it all back out" means: the one named, else the one used last."""
    if step.get("folder"):
        there = _named(step["folder"])
        if not there:
            raise CannotGo(f"There's no folder called {_clean_name(step['folder'])} on your desktop.")
        path = os.path.join(desktop(), there)
    else:
        path = st.get("current") or ""
        if not path or not os.path.isdir(path):
            path = os.path.join(desktop(), _named(FOLDER) or FOLDER)
        if not os.path.isdir(path):
            raise CannotGo("I haven't put anything away yet. Say clean up my desktop first.")
    if not _real_folder(path):
        raise CannotGo(f"{os.path.basename(path)} is a link to another place, so I left it alone.")
    return path


def _batch(st, step):
    """(folder, way, [(name now, the name it should get)], what stays where it is [(name, why)], gone [names]) for one step. Only looks."""
    do = step["do"]
    if do == "in":
        folder = _folder_in(st, step); book = _book(st, folder)
        others = {p for p, b in st["folders"].items() if b["in"]}                    # another folder things were tidied into: it stays put
        here = [(n, w) for n, w in _listing(desktop()) if os.path.join(desktop(), n) != folder and os.path.join(desktop(), n) not in others]
        return folder, "in", [(n, book["out"].get(n, {}).get("as", n)) for n, w in here if not w], [x for x in here if x[1]], []
    folder = _folder_out(st, step); book = _book(st, folder)
    if do == "backin":
        there = dict(_listing(desktop())); want = [(n, r["as"]) for n, r in book["out"].items() if step.get("run") in (None, r["run"])]
        return folder, "in", [x for x in want if there.get(x[0]) == ""], [(n, there[n]) for n, _ in want if there.get(n)], [n for n, _ in want if n not in there]
    there = dict(_listing(folder)); mine = {n: r for n, r in book["in"].items() if step.get("run") in (None, r["run"])}
    if step.get("exact") and not book["in"]:
        raise CannotGo("I haven't put anything away, so there's nothing to put back." + (f" Say bring everything out of {os.path.basename(folder)} to take it all out." if there else ""))
    if step.get("folder") or not book["in"]:                                          # "everything out of the folder", or a folder somebody else filled
        want = [(n, book["in"].get(n, {}).get("name", n)) for n in there]
        gone = []
    else:
        want = [(n, r["name"]) for n, r in mine.items()]; gone = [n for n in mine if n not in there]
    order = list(there)
    want.sort(key=lambda x: order.index(x[0]) if x[0] in there else 0)
    return folder, "out", [x for x in want if there.get(x[0]) == ""], [(n, there[n]) for n, _ in want if there.get(n)], gone


# ------------------------------------------------------------------ doing it, where it can be watched
class _Watch:
    """Is the person still happy for this to go on? Asked every few hundredths of a second."""

    def __init__(self, s):
        self.s = s; self.at = hands.cursor()

    def check(self):
        if self.s.stopped():
            raise Stopped("voice")
        x, y = hands.cursor()
        if math.hypot(x - self.at[0], y - self.at[1]) > MOUSE or P.is_key_down(0x01) or P.is_key_down(0x02):
            raise Stopped("mouse")

    def wait(self, seconds):
        end = time.monotonic() + seconds * SPEED
        while True:
            self.check()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(0.03, left))


def _why_not(e):
    if getattr(e, "winerror", 0) in (32, 33):
        return "in use"
    if isinstance(e, PermissionError):
        return "locked"
    return (e.strerror or "it wouldn't move").lower()


def _move_one(src, folder, name):
    """Move src into folder under this name, or the next free one. Returns the path it got. A file busy for a moment (a
    virus checker, a preview being drawn) gets a second and third try."""
    tries = 0
    while True:
        dst = os.path.join(folder, _free(folder, name))
        yield dst                                                        # written down by the caller before it happens
        try:
            P.move_item(src, dst)
            return
        except FileExistsError:
            tries += 1
            if tries > 5:
                raise
        except PermissionError as e:
            tries += 1
            if tries > 2 or getattr(e, "winerror", 32) not in (32, 33):
                raise
            time.sleep(0.25 * SPEED)


# ------------------------------------------------------------------ showing it: Bubbl goes to each file, carries it, sets it down
def _same(label, name):
    """Does an icon's label belong to this file? Its ending may be hidden, and a Mac shows ":" in a name as "/"."""
    a, b = (unicodedata.normalize("NFC", x).replace("/", ":").strip().lower() for x in (label, name))
    return 2 if a == b else 1 if a and a == os.path.splitext(b)[0] else 0


class _Eyes(threading.Thread):
    """Keeps looking at where the desktop's icons are, on its own thread: a desktop that is slow to answer never holds up a "stop".
    What it sees is what the person sees, which on a Mac is up to four seconds behind the disk. It tells the lens as each change shows."""

    def __init__(self):
        super().__init__(daemon=True)
        self.icons = []; self.looks = 0; self.due = {}; self.end = None; self.lock = threading.Lock()

    def run(self):
        P.thread_init()
        while self.end is None or (self.due and time.monotonic() < self.end):
            try:
                got = P.desktop_icons()
            except Exception as e:
                print(f"   (desktop icons: {type(e).__name__}: {e})"); got = []
            if got or self.looks < 1 or not self.icons:
                self.icons = got
            self.looks += 1
            with self.lock:
                due = list(self.due.items())
            for name, there in due if got else []:
                at = self.find(name)
                if bool(at) == there:
                    with self.lock:
                        self.due.pop(name, None)
                    zoomer.carry("seen", name=name, at=at)
            time.sleep(0.05 * min(1.0, SPEED * 5))

    def find(self, name):
        """Where a file's picture is on the desktop now (l, t, r, b), or None."""
        best = max(((_same(n, name), r) for n, r in self.icons), key=lambda x: x[0], default=(0, None))
        return tuple(best[1]) if best[0] else None

    def expect(self, name, there):
        with self.lock:
            self.due[name] = there

    def finish(self):
        self.end = time.monotonic() + SETTLE + 1.0


_eyes = None                                       # the one that is looking now
_clean = None                                      # the screen before things came out: (picture, its rectangle, icons on it then, the bubble's box)


def _looker():
    global _eyes
    if _eyes is None or not _eyes.is_alive():
        _eyes = _Eyes(); _eyes.start()
    _eyes.end = None
    return _eyes


def _near(a, b, by=0):
    return a[0] - by < b[2] and b[0] - by < a[2] and a[1] - by < b[3] and b[1] - by < a[3]


def _alike(a, b, rect, skip):
    """Are two pictures of one place the same, leaving out what is known to lie on top? Half of the points have to be close."""
    off = []
    for i in range(40):
        for j in range(24):
            x, y = int((i + 0.5) * a.width / 40), int((j + 0.5) * a.height / 24); at = (rect[0] + x, rect[1] + y, rect[0] + x + 1, rect[1] + y + 1)
            if not any(_near(at, r) for r in skip):
                off.append(max(abs(p - q) for p, q in zip(a.getpixel((x, y)), b.getpixel((x, y)))))
    return bool(off) and sorted(off)[len(off) // 2] <= 16


class _Show:
    """The bubble that carries things, for one batch. `on` is False when it can't be shown: then only the count is."""

    def __init__(self, watch, way, folder, items, pace):
        self.watch = watch; self.way = way; self.folder = os.path.basename(folder); self.on = False; self.wall = None; self.lying = {}; self.screen = None
        if not items or zoomer.presence <= 1 or "carry" not in (zoomer.ping() or {}):
            return
        try:
            self._look(way, folder, items, pace)
        except Stopped:
            raise
        except Exception as e:                                           # showing it is an extra: the files move all the same
            print(f"   (showing it: {type(e).__name__}: {e})"); self.on = False

    def _look(self, way, folder, items, pace):
        watch = self.watch; self.eyes = _looker(); looks = self.eyes.looks; names = [n for n, _ in items]
        end = time.monotonic() + SETTLE * SPEED
        while time.monotonic() < end:                                    # the desktop may still be showing how things were a few seconds ago
            watch.wait(0.05)
            if self.eyes.looks > looks + 1 and not self.eyes.icons and os.path.isdir(folder) and time.monotonic() > end - SETTLE * SPEED * 0.6:
                break
            if self.eyes.looks > looks + 1 and self.eyes.find(self.folder) and (way == "out" or all(self.eyes.find(n) for n in names[:200])):
                break
        self.box = self.eyes.find(self.folder)
        if not self.box or (way == "in" and not any(self.eyes.find(n) for n in names)):
            print("   (desktop: I can't see where the icons are, so only the count shows)"); self.eyes.finish(); return
        first, least, share, never = CARRY[pace]; least = min(least, max(never, share / len(items)))
        self.secs = [least + (first - least) * 0.8 ** max(0, i - 1) for i in range(len(items))]
        self.on = True
        self._backdrop()

    def _backdrop(self):
        """A picture of the desktop with nothing on it, to lay over an icon whose file has gone while the desktop still shows it."""
        global _clean
        if not P.slow_desktop:
            return
        done = threading.Event()

        def look():
            global _clean
            try:
                mid = ((self.box[0] + self.box[2]) // 2, (self.box[1] + self.box[3]) // 2); rect = tuple(P.monitor_rect(P.monitor_at(*mid)))
                ours = ((zoomer.ping() or {}).get("bubble_card") or {}).get("card"); now = P.screen_grab(rect, all_screens=True)
                on = [(r[0] - 28, r[1] - 4, r[2] + 28, r[3] + 42) for _, r in self.eyes.icons] + ([ours] if ours else [])
                if self.way == "out":
                    _clean = (now, rect, on)
                else:
                    pic = P.wallpaper(rect)
                    if pic is not None and pic.size == now.size and _alike(pic, now, rect, on):
                        self.wall = (pic, rect, [])
                    elif _clean and _clean[1] == rect and _alike(_clean[0], now, rect, on + _clean[2]):
                        self.wall = _clean
            except Exception as e:
                print(f"   (backdrop: {type(e).__name__}: {e})")
            done.set()
        threading.Thread(target=look, daemon=True).start(); end = time.monotonic() + 6
        while not done.is_set() and time.monotonic() < end:
            self.watch.wait(0.05)
        if self.wall and done.is_set():
            path = os.path.join(DIR, "backdrop.png")
            try:
                os.makedirs(DIR, exist_ok=True); self.wall[0].save(path); zoomer.carry("open", wall=path, at=self.wall[1])
            except OSError as e:
                print(f"   (backdrop: {e})"); self.wall = None
            finally:
                try: os.remove(path)                                     # a picture of the screen: never left lying about
                except OSError: pass

    def fly(self, where, secs):
        """Go there. `where` is asked again on the way, because a desktop that keeps itself sorted moves its icons as others leave."""
        at = where(); end = time.monotonic() + secs * SPEED; zoomer.carry("go", to=at, secs=secs * SPEED)
        while True:
            left = end - time.monotonic()
            if left <= 0:
                self.watch.check(); return at
            self.watch.wait(min(0.06 / max(SPEED, 0.01), left / max(SPEED, 0.01)))
            new = where()
            if max(abs(a - b) for a, b in zip(new, at)) > 6 and end - time.monotonic() > 0.05:
                at = new; zoomer.carry("go", to=at, secs=max(0.03, end - time.monotonic()))

    def home_box(self):
        self.box = self.eyes.find(self.folder) or self.box
        return self.box

    def covered(self, box):
        """Is a window over that place? Then nothing may be painted there."""
        for h in P.top_windows():
            if screen.window_title(h) in screen.OURS or P.window_class(h) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                continue
            r = P.window_rect(h)
            if r and _near(box, r):
                return True
        return False

    def patch(self, name, box):
        try:
            return self._patch(name, box)
        except Exception as e:
            print(f"   (backdrop: {type(e).__name__}: {e})"); return None

    def _patch(self, name, box):
        """The place to lay the bare desktop over, now that this file has gone: its picture and its name. None when that would hide
        anything else that is there."""
        if not self.wall:
            return None
        wide = max(box[2] - box[0] + 56, 124) // 2; mid = (box[0] + box[2]) // 2; lies = (mid - wide, box[1] - 5, mid + wide, box[3] + 42)
        with self.eyes.lock:
            going = {n for n, there in self.eyes.due.items() if not there} | {name}
        others = [r for label, r in self.eyes.icons if not any(_same(label, n) for n in going)]
        return None if any(_near(lies, r) for r in others + self.wall[2]) or self.covered(lies) else lies

    def place(self, name, spot):
        try:
            return self._place(spot)
        except Exception as e:                                           # under the folder, then: the picture slides to its true place once that shows
            print(f"   (a place for it: {type(e).__name__}: {e})"); l, t, r, b = self.box; return l, b + 40, r, b + 40 + (b - t)

    def _place(self, spot):
        """Where a file coming out will most likely lie: where it lay before, else the next free place the way the desktop fills up."""
        self.lying = {n: r for n, r in self.lying.items() if not self.eyes.find(n)}          # the rest have been given their real places
        icons = [r for _, r in self.eyes.icons] or [self.box]; taken = icons + list(self.lying.values()); side = self.box[2] - self.box[0]
        if spot and len(spot) == 4 and any(_near(spot, area) for area in P.monitors()):
            return tuple(spot)
        mid = lambda r: ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2); xs = sorted({round(mid(r)[0]) for r in icons}); ys = sorted({round(mid(r)[1]) for r in icons})

        def step(v, usual):                                              # how far apart the desktop puts them, going by the ones that are there
            gaps = sorted(q - p for p, q in zip(v, v[1:]) if side * 1.05 < q - p < side * 2.6)
            return gaps[len(gaps) // 2] if gaps else usual
        dx, dy = step(xs, side * 1.92), step(ys, side * 1.75)
        l, t, r, b = P.work_area(P.monitor_at(*(int(v) for v in mid(self.box)))); left = P.name == "win"
        x, top = (xs[0] if left else xs[-1]), ys[0]; y = top
        for _ in range(3000):
            if not any(abs(mid(k)[0] - x) < dx * 0.5 and abs(mid(k)[1] - y) < dy * 0.5 for k in taken):
                break
            y += dy
            if y + side / 2 + 30 > b:
                y = top; x += dx if left else -dx
                if not l + side / 2 < x < r - side / 2:
                    break
        return int(x - side / 2), int(y - side / 2), int(x + side / 2), int(y + side / 2)

    def peek(self, paths):
        zoomer.carry("peek", paths=paths)

    def close(self):
        if self.on:
            zoomer.carry("home"); self.eyes.finish(); self.on = False


def _move(s, st, batch, watch, pace, run):
    """Move one batch. Returns what happened: {"n", "both", "left", "gone", "folder", "way"}; the same is in Stopped.args[1] when stopped."""
    folder, way, items, stays, gone = batch
    got = {"n": 0, "of": len(items), "both": [], "left": [(n, w) for n, w in stays], "gone": gone, "folder": folder, "way": way}
    book = _book(st, folder)
    for n in gone:                                                       # moved or renamed by the person since: no longer ours to put back
        (book["in"] if way == "out" else book["out"]).pop(n, None)
    st["current"] = folder
    if way == "in" and not os.path.isdir(folder):
        os.mkdir(folder)
    total, least, most = PACES[pace]; each = max(least, min(most, total / max(1, len(items))))
    here, there = (desktop(), folder) if way == "in" else (folder, desktop())
    show = None
    try:
        show = _Show(watch, way, folder, items, pace)
        for i, (name, want) in enumerate(items, 1):
            src = os.path.join(here, name); spot = None; shown = False
            if show.on:                                                  # to the file first: on the desktop, or in the folder
                secs = show.secs[i - 1]; show.peek([os.path.join(here, n) for n, _ in items[i - 1:i + 3]])
                spot = show.eyes.find(name) if way == "in" else book["in"].get(name, {}).get("spot")
                shown = way == "out" or bool(spot)
                if shown:
                    if way == "in":
                        spot = show.fly(lambda n=name, at=spot: show.eyes.find(n) or at, secs * 0.44)
                    else:
                        show.fly(show.home_box, secs * 0.42)
                else:                                                    # its icon can't be seen (it lies under others): the count goes on
                    watch.wait(each)
            else:
                watch.wait(each)
            if not os.path.lexists(src):
                got["gone"].append(name); (book["out"] if way == "in" else book["in"]).pop(name, None); continue
            zoomer.bubble(f"{'Putting away' if way == 'in' else 'Taking out'} {i} of {len(items)}", "working", ttl=20)
            if shown and way == "out":                                   # taken out of the folder, carried to its place; it moves as it is set down
                small = show.box; zoomer.carry("take", path=src, name=name, at=small); spot = show.place(want, spot)
                show.fly(lambda at=spot: at, secs * 0.5)
            first = (book["out"] if way == "in" else book["in"]).get(name, {}).get("name", name)          # what it was called before Bubbl ever touched it
            mv = None
            try:
                for dst in _move_one(src, there, want):
                    mv = {"way": way, "folder": folder, "src": src, "dst": dst, "name": first, "run": run}
                    if shown and way == "in":
                        mv["spot"] = list(spot)
                    st["moving"] = mv; save(st)
            except OSError as e:
                st["moving"] = None
                if shown:
                    zoomer.carry("no")
                    if way == "out":
                        show.fly(show.home_box, 0.35); zoomer.carry("set", at=show.box, name=name, into=True)          # it stays in the folder
                if not os.path.lexists(src):                             # taken away by somebody else in that very moment
                    got["gone"].append(name); (book["out"] if way == "in" else book["in"]).pop(name, None)
                else:
                    got["left"].append((name, _why_not(e)))
                continue
            _note(st, mv); st["moving"] = None; got["n"] += 1; s.acted = True
            now = os.path.basename(mv["dst"])
            if now != want:
                got["both"].append(name)
            if shown:
                P.desktop_changed(here, there)
                if way == "in":                                          # it is in the folder already: now carry it there where it can be seen
                    zoomer.carry("take", path=src, name=name, at=spot, patch=show.patch(name, spot)); show.eyes.expect(name, False)
                    show.fly(show.home_box, secs * 0.5); zoomer.carry("set", at=show.box, name=name, into=True)
                else:
                    zoomer.carry("set", at=spot, name=now, into=False); show.eyes.expect(now, True); show.lying[now] = spot
        if show.on:
            watch.wait(0.35)
    except Stopped as e:
        raise Stopped(e.args[0], got) from None
    finally:
        if show:
            show.close()
        save(st)
    return got


def _windows():
    """Every window a person sees, front first: each of five Finder windows with one title, and windows with none."""
    out = []
    for h in P.top_windows():
        t, app = screen.window_title(h), P.window_app(h)
        if (not t and not app) or t in screen.OURS or P.window_class(h) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            continue
        out.append(h)
    return out


def _gone_down(h):
    return P.is_minimised(h) or h not in P.top_windows()


def _minimize(s, st, watch, pace):
    """One window at a time, front first, so each can be seen going. Returns {"n", "left": how many would not}."""
    wins = [h for h in _windows() if P.can_minimise(h)]; fixed = len(_windows()) - len(wins)
    st["windows"] = [w for w in st["windows"] if P.is_window(w[0]) and P.is_minimised(w[0]) and w[0] not in wins]
    n = 0
    try:
        for i, h in enumerate(wins, 1):
            watch.check()
            if _gone_down(h):                                            # it went with the window it belongs to
                continue
            zoomer.bubble(f"Minimizing {i} of {len(wins)}", "working", ttl=20)
            st["windows"].insert(0, [h, screen.window_title(h) or P.window_app(h)])
            P.show_window(h, "minimize"); s.acted = True; n += 1
            watch.wait(WINDOW_PAUSE[pace])
        watch.wait(0.4)
    except Stopped as e:
        raise Stopped(e.args[0], {"n": n, "of": len(wins), "way": "min"}) from None
    finally:
        save(st)
    left = [h for h in wins if not _gone_down(h)]
    st["windows"] = [w for w in st["windows"] if w[0] not in left]; save(st)
    return {"n": n - len(left), "left": len(left) + fixed, "way": "min"}


def _windows_back(s, st, watch, pace):
    """The windows Bubbl minimized, back in the order they were (the front one last, so it is in front again)."""
    back = [w for w in st["windows"] if P.is_window(w[0]) and P.is_minimised(w[0]) and (screen.window_title(w[0]) or P.window_app(w[0])) == w[1]]
    for i, (h, _) in enumerate(back, 1):
        watch.check()
        zoomer.bubble(f"Bringing back window {i} of {len(back)}", "working", ttl=20)
        P.show_window(h, "restore"); s.acted = True
        watch.wait(WINDOW_PAUSE[pace] / 2)
    if back:
        P.activate(back[-1][0])
    st["windows"] = []; save(st)
    return {"n": len(back), "way": "winback"}


# ------------------------------------------------------------------ Bubbl itself, big enough to read in a video
def _bubble_big(st):
    """Bubbl itself at its biggest while it is being recorded, so its words can be read in the video."""
    import freefall as ff
    try:
        now = int(round(float(ff.load_settings().get("bubble_size", 100))))
    except (TypeError, ValueError):
        now = 100
    if now < 200:
        if not st.get("bubble_was"):
            st["bubble_was"] = now; save(st)
        ff.save_settings({"bubble_size": 200})


def _bubble_back(st):
    """After a recording: the size the person had."""
    if st.get("bubble_was"):
        import freefall as ff
        ff.save_settings({"bubble_size": st["bubble_was"]}); st["bubble_was"] = None; save(st)


# ------------------------------------------------------------------ what it says
def _things(n):
    return f"{n} thing{'s' if n != 1 else ''}"


def _list(names):
    return names[0] if len(names) == 1 else f"{names[0]} and {names[1]}" if len(names) == 2 else f"{names[0]} and {len(names) - 1} more"


def _asides(gots):
    out = []
    both = [n for g in gots for n in g.get("both", [])]
    if both:
        out.append(f"{_list(both)} had the same name as something already there, so I kept both.")
    left = {}
    for g in gots:
        for n, w in (g.get("left") if isinstance(g.get("left"), list) else []):
            left.setdefault(w, []); n in left[w] or left[w].append(n)
    for w, names in left.items():
        out.append(f"I left {_list(names)}: {w}.")
    gone = [n for g in gots for n in g.get("gone", [])]
    if gone:
        out.append(f"{_list(gone)} {'was' if len(gone) == 1 else 'were'} no longer there.")
    return " ".join(out)


def _where(g):
    return os.path.basename(g["folder"])


def _sum_up(gots):
    moves = [g for g in gots if g["way"] in ("in", "out")]; words = []
    m = next((g for g in gots if g["way"] == "min"), None)
    if m and (not moves or len(gots) == 1):
        words.append(f"Minimized {m['n']} window{'s' if m['n'] != 1 else ''}." if m["n"] else "There were no windows to minimize.")
        if m.get("left"):
            words.append(f"{m['left']} stayed: {'it' if m['left'] == 1 else 'they'} can't be minimized.")
    w = next((g for g in gots if g["way"] == "winback"), None)
    if w and not moves:
        words.append(f"Brought back {w['n']} window{'s' if w['n'] != 1 else ''}." if w["n"] else "I have no windows to bring back.")
    if len(moves) == 1:
        g = moves[0]
        words.append(f"Put {_things(g['n'])} in {_where(g)}." if g["way"] == "in" else f"Took {_things(g['n'])} out of {_where(g)}, back onto your desktop.")
    elif moves:
        a, z = moves[0], moves[-1]
        whole = "all " if a["n"] == z["n"] else ""
        words.append(f"{_things(a['n'])} came out, and {whole}{z['n']} {'is' if z['n'] == 1 else 'are'} back in {_where(z)}." if a["way"] == "out"
                     else f"{_things(a['n'])} went into {_where(a)}, and {whole}{z['n']} {'is' if z['n'] == 1 else 'are'} back on your desktop.")
    aside = _asides(moves)
    return " ".join(words + ([aside] if aside else []))


OFFER = "And even if you missed a part, don't worry: I can redo it and record it for you."


# ------------------------------------------------------------------ the whole request
def _recent(st, seconds=1800):
    return bool(st.get("last")) and time.time() - st["last"].get("at", 0) < seconds


def _ours(s, st, steps):
    """Is this request for here? A clear one is; "do that again" and "put it back in" are only right after some tidying."""
    kinds = [x["do"] for x in steps]
    if not set(kinds) - {"rec", "recwhole", "stoprec", "keeprec"}:
        return False                                                     # only about recording: everyday.py has those
    if kinds == ["min"] and P.name != "mac" and steps[0]["pace"] == "normal":
        return False                                                     # Windows has a key for that (everyday.py). A Mac has not
    if "again" in kinds or "more" in kinds:
        if not st.get("last") or ("more" in kinds and not st.get("unfinished")):
            return False
        just = getattr(s, "last_command", None) == st["last"].get("command")
        return steps[0]["sure"] or (just and _recent(st)) or (_recent(st) and bool({"rec", "recwhole"} & set(kinds)))
    if kinds == ["winback"]:
        return bool(st.get("windows"))
    return steps[0]["sure"] or _recent(st)


def handle(s, plain, command, heard=""):
    """Do it, if this is about the desktop. True when it was (done, or said why not)."""
    steps = plan(heard) or plan(command) or plan(plain)
    if not steps:
        return False
    st = load()
    if not _ours(s, st, steps):
        return False
    kinds = [x["do"] for x in steps]
    print(f"\n> {command}   (desktop: {', '.join(kinds)})")
    if s.args.dry_run:
        for x in steps:
            if x["do"] in ("in", "out", "backin"):
                try:
                    folder, way, items, stays, gone = _batch(st, x)
                    print(f"   (practice: would move {len(items)} {'into' if way == 'in' else 'out of'} {os.path.basename(folder)}; {len(stays)} would stay)")
                except CannotGo as e:
                    print(f"   (practice: {e})")
                break                                                    # what the next step finds depends on this one
        return True
    if hasattr(s, "history"):
        s.turn = [plain, []]; s.history.append(s.turn)
    s.last_command = command
    try:
        _run(s, st, steps, command)
    except CannotGo as e:
        s.say(str(e), "heard")
    except OSError as e:
        print(f"   (desktop: {type(e).__name__}: {e})")
        s.say(f"I stopped: {(e.strerror or 'something went wrong').lower()}. Nothing is lost, and I wrote down what I moved.", "sad")
    return True


def _run(s, st, steps, command):
    pace = steps[0]["pace"]; redo = False; before = None
    if any(x["do"] == "more" for x in steps):
        i = next(i for i, x in enumerate(steps) if x["do"] == "more"); steps[i:i + 1] = [dict(x) for x in st["unfinished"]]
    if any(x["do"] == "again" for x in steps):
        redo = True; i = next(i for i, x in enumerate(steps) if x["do"] == "again"); before = st["last"]
        steps[i:i + 1] = [dict(x) for x in before["steps"]]
        pace = pace if pace != "normal" else before.get("pace", "normal")
    kinds = [x["do"] for x in steps]
    todo = [x for x in steps if x["do"] not in ("rec", "recwhole", "stoprec", "keeprec")]
    moves = [x for x in todo if x["do"] in ("in", "out", "backin")]
    want_rec = "rec" in kinds or "recwhole" in kinds
    # "start recording" goes where it was said; "record it" is about all of it, and so is one said last
    rec_at = 0 if not want_rec or "recwhole" in kinds else kinds.index("rec")
    rec_at = 0 if rec_at >= len(todo) else rec_at
    for _ in range(40):                                                  # a hand still on the mouse from asking: let it come to rest
        if not s.user_busy():
            break
    else:
        s.say("You're using the mouse, so I left everything where it is. Ask me again when you're done.", "heard"); return
    watch = _Watch(s); run = st["run"] = st["run"] + 1; gots = []; mine = False; stopped = None; path = ""; done = 0
    try:
        if redo:
            _set_the_scene(s, st, todo, moves, watch, before, run)
        if moves:                                                        # is there anything to do? Asked before the recorder starts
            folder, way, items, stays, gone = _batch(st, moves[0])
            if not items:
                name = os.path.basename(folder)
                why = _asides([{"left": stays, "gone": gone}])
                raise CannotGo((f"{name} is empty, so there's nothing to take out." if way == "out" else "Your desktop is already clear." if moves[0]["do"] == "in"
                                else "There's nothing of yours out to put back. Say clean up my desktop to put everything away.") + (f" {why}" if why else ""))
        if want_rec:
            _bubble_big(st); watch.wait(0.5)
        for at, x in enumerate(todo):
            if want_rec and at == rec_at and not screenrec.current():
                state, words = screenrec.start()
                if state == "permission":
                    zoomer.permissions()
                if state != "started":
                    raise CannotGo("I need OpenCV to record the screen by myself here, so I haven't started." if state == "snip" else words)
                mine = True
                watch.wait(1.5)
            do = x["do"]
            s.narrate({"in": "Putting everything away.", "backin": "Putting everything back.", "out": "Taking everything out.", "min": "Minimizing the windows.", "winback": "Bringing the windows back."}.get(do, ""))
            if do in ("in", "out", "backin"):
                gots.append(_move(s, st, _batch(st, x), watch, pace, run))
            elif do == "min":
                gots.append(_minimize(s, st, watch, pace))
            elif do == "winback":
                gots.append(_windows_back(s, st, watch, pace))
            done = at + 1
            if done < len(todo):
                watch.wait(1.0 if pace != "fast" else 0.3)
        st["unfinished"] = None
    except Stopped as e:
        stopped = e.args; st["unfinished"] = todo[done:] or None
    finally:
        clean = [{k: v for k, v in x.items() if k not in ("run", "weak", "pace", "sure")} for x in steps]
        if gots or stopped:
            st["last"] = {"steps": clean, "command": command, "at": time.time(), "run": run, "pace": pace}
        if st.get("unfinished"):
            st["unfinished"] = [{k: v for k, v in x.items() if k not in ("run", "weak", "pace", "sure")} for x in st["unfinished"]]
        save(st)
        failed = sys.exc_info()[0] is not None
        if (stopped or failed) and mine:
            path = screenrec.stop()[1]
        if (stopped or failed) and want_rec:
            _bubble_back(st)
    globals()["_clean"] = None                                           # a picture of the screen: kept no longer than the job
    if stopped:
        zoomer.release()
        how = "You took the mouse, so I stopped" if stopped[0] == "mouse" else "Stopped"
        s.yielded = stopped[0] == "mouse"
        s.say(" ".join(x for x in (_stop_words(how, stopped[1] if len(stopped) > 1 else None, gots), path) if x), "yield" if s.yielded else "heard")
        return
    words = _sum_up(gots)
    offer = len([g for g in gots if g["way"] in ("in", "out")]) > 1 and not redo
    if not mine:
        if want_rec: _bubble_back(st)                                     # it was already recording: that one is left running
        s.say(words + (f" {OFFER}" if offer else ""), "happy"); return
    s.say(words + (f" {OFFER}" if offer else ""), "happy")               # said while it still records: it is the end of the video
    try:
        watch.wait(6.0 if offer else 3.5)
    except Stopped:
        pass                                                             # everything is done: only the last few seconds are cut short
    if "keeprec" in kinds:
        _bubble_back(st); return
    ok, saved, path = screenrec.stop()
    _bubble_back(st)
    if path:
        print(f"   (saved: {path})")
    s.say(saved, "happy" if ok else "sad")


def _set_the_scene(s, st, todo, moves, watch, before, run):
    """Before doing it again: things go back to where that request found them, or there would be nothing to see."""
    if any(x["do"] == "min" for x in todo) and st["windows"]:
        _windows_back(s, st, watch, "fast")
    first = moves[0]["do"] if moves else ""
    if first:
        back = {"do": "out" if first in ("in", "backin") else "backin", "run": before.get("run")}
        try:
            batch = _batch(st, back)
        except CannotGo:
            return
        ran = {n for n, r in _book(st, batch[0])["in" if back["do"] == "out" else "out"].items() if r["run"] == before.get("run")}
        batch = (*batch[:2], [x for x in batch[2] if x[0] in ran], [], [])                 # only what that request moved
        if batch[2]:
            zoomer.bubble("Setting it up again", "working", ttl=20)
            _move(s, st, batch, watch, "fast", run)
            watch.wait(1.0)


def _stop_words(how, got, before):
    if not got:                                                          # between two steps, or before the first
        return f"{how}. {_sum_up(before)} Say finish the rest to go on." if before else f"{how}. Nothing had moved yet."
    if got["way"] == "min":
        return f"{how}, with {got['n']} of {got['of']} windows minimized."
    where = f"in {_where(got)}" if got["way"] == "in" else "back on your desktop"
    return f"{how}. {got['n']} of {got['of']} {'is' if got['n'] == 1 else 'are'} {where}, and the rest {'is' if got['of'] - got['n'] == 1 else 'are'} where {'it was' if got['of'] - got['n'] == 1 else 'they were'}. " \
           f"Say finish the rest, or {'take it all back out' if got['way'] == 'in' else 'put it all back in'}."


# ------------------------------------------------------------------ is every file still there? (looks only)
def _measure(path):
    """(how many files, how many bytes, newest change) of a file or a whole folder."""
    if os.path.islink(path) or not os.path.isdir(path):
        s = os.lstat(path); return [1, s.st_size, int(s.st_mtime)]
    n = size = new = 0
    for root, _, files in os.walk(path):
        for f in files:
            s = os.lstat(os.path.join(root, f)); n += 1; size += s.st_size; new = max(new, int(s.st_mtime))
    return [n, size, new]


def snapshot():
    """Everything seen on the desktop and in the tidy folder: {"desktop": {name: measure}, "folder": {name: measure}}."""
    st = load(); folder = st.get("current") or ""
    if not os.path.isdir(folder):
        folder = os.path.join(desktop(), _named(FOLDER) or FOLDER)
    out = {"where": folder, "desktop": {}, "folder": {}}
    for n, _ in _listing(desktop()):
        if os.path.join(desktop(), n) != folder:
            out["desktop"][n] = _measure(os.path.join(desktop(), n))
    if os.path.isdir(folder):
        out["folder"] = {n: _measure(os.path.join(folder, n)) for n, _ in _listing(folder)}
    return out


def compare(a, b):
    """(all the same and in the same place, words)."""
    flat = lambda s: sorted((tuple(m), n) for part in ("desktop", "folder") for n, m in s[part].items())
    same = [m for m, _ in flat(a)] == [m for m, _ in flat(b)]
    placed = all(a[p] == b[p] for p in ("desktop", "folder"))
    words = (f"Before: {len(a['folder'])} in the folder, {len(a['desktop'])} on the desktop. Now: {len(b['folder'])} in the folder, {len(b['desktop'])} on the desktop. "
             + ("Every item is there, the same size and date." if same else "NOT THE SAME: something is missing, new or changed.")
             + (" All in the same place, under the same names." if placed else ""))
    if not placed:
        for p in ("desktop", "folder"):
            for n in sorted(set(a[p]) - set(b[p])): words += f"\n   no longer in the {p}: {n}"
            for n in sorted(set(b[p]) - set(a[p])): words += f"\n   new in the {p}: {n}"
            for n in sorted(k for k in a[p] if k in b[p] and a[p][k] != b[p][k]): words += f"\n   changed in the {p}: {n}"
    return same and placed, words


def main(argv):
    if len(argv) == 2 and argv[0] == "--snapshot":
        got = snapshot()
        with open(argv[1], "w", encoding="utf-8") as f:
            json.dump(got, f)
        print(f"{len(got['folder'])} in {os.path.basename(got['where'])}, {len(got['desktop'])} on the desktop. Written to {argv[1]}."); return 0
    if len(argv) == 2 and argv[0] == "--compare":
        with open(argv[1], encoding="utf-8") as f:
            ok, words = compare(json.load(f), snapshot())
        print(words); return 0 if ok else 1
    if argv == ["--icons"]:                                              # what Bubbl can see of the desktop; moves nothing
        t = time.time(); got = P.desktop_icons(); names = [n for n, w in _listing(desktop())]
        found = [n for n in names if any(_same(label, n) for label, _ in got)]
        print(f"{len(got)} icons seen in {time.time() - t:.2f} s, {len(names)} things on the desktop, {len(found)} of them matched.")
        for label, r in got[:40]:
            print(f"   {r[0]:5d},{r[1]:5d}  {r[2] - r[0]} x {r[3] - r[1]}  {label[:40]}")
        if P.slow_desktop and got:
            r = got[0][1]; rect = tuple(P.monitor_rect(P.monitor_at((r[0] + r[2]) // 2, (r[1] + r[3]) // 2))); pic = P.wallpaper(rect)
            same = pic is not None and _alike(pic, P.screen_grab(rect), rect, [(k[0] - 28, k[1] - 4, k[2] + 28, k[3] + 42) for _, k in got])
            print("The bare desktop can be photographed: " + ("yes." if same else "no picture came." if pic is None else "a picture came, but not like what is on the screen (windows over it?)."))
        return 0 if found or not names else 1
    print("python tidy.py --snapshot FILE    or    --compare FILE    or    --icons"); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

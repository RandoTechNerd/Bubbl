"""The desktop, tidied (tidy.py): with a throwaway desktop, never the real one. Real files are moved, by the real code; the
screen, the windows and the mouse are the pretend computer's (platforms/fake.py). Checks that nothing is ever
lost, renamed over or left unrecorded: names that clash, a stop halfway, a crash at any moment, a file in use, a big file,
twice in a row, a missing folder. Run: python tests/tidy_check.py"""
import argparse, contextlib, errno, hashlib, io, json, os, shutil, subprocess, sys, tempfile, time
os.environ["BUBBL_PLATFORM"] = "fake"                  # on Windows and a Mac too: this never touches the real desktop
if "--crash" not in sys.argv: os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_tidy_")
os.environ.setdefault("FREEFALL_PORT", "47841")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
BASE = os.environ.get("TIDY_HOME") or tempfile.mkdtemp(prefix="bubbl_desk_")
P.home_folder = lambda kind: os.path.join(BASE, kind.title())
import freefall, tidy, zoomer, screenrec, screen, hands
bubbles = []
for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
zoomer.bubble = lambda text="", *a, **k: (bubbles.append(text), on_bubble(text))[1]
hook = {"f": None}
def on_bubble(text):
    if hook["f"]: hook["f"](text)
    return {"ok": True}
tidy.SPEED = 0.01
DESK = os.path.join(BASE, "Desktop"); IN = os.path.join(DESK, "Desktop cleanup")
os.makedirs(DESK, exist_ok=True)

if "--crash" in sys.argv:                              # a run of its own that is killed in the middle of a move (see "a crash" below)
    when, after = int(sys.argv[2]), sys.argv[3] == "after"; real = P.move_item; seen = [0]
    def dies(src, dst):
        seen[0] += 1
        if seen[0] == when and not after: os._exit(9)
        real(src, dst)
        if seen[0] == when: os._exit(9)
    P.move_item = dies

bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else ""))
    ok or bad.append(name)

class Listener:
    def __init__(self):
        import threading
        self.stop = threading.Event(); self.busy = threading.Event()

def steerer(voice=False):
    s = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                            brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
    s.said = []; s.say = lambda t, mood="heard": s.said.append(t)
    s.user_busy = lambda: False
    if voice: s.listener = Listener()
    return s

def ask(s, words, show=False):
    s.said.clear(); bubbles.clear(); s.yielded = False
    if s.listener: s.listener.stop.clear()
    P.cursor = (500, 500); P.held.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): s.handle(words)
    s.out = buf.getvalue()
    if show: print(s.out)
    return " ".join(s.said)

def fresh(files=(), inside=()):
    """An empty desktop with these files on it, each holding words of its own, and no memory of earlier tidying."""
    shutil.rmtree(DESK); os.makedirs(DESK); hook["f"] = None; P.reset(empty=True)
    for f in os.listdir(tidy.DIR) if os.path.isdir(tidy.DIR) else []:
        if f.startswith("tidy.json"): os.remove(os.path.join(tidy.DIR, f))
    for n in files: put(os.path.join(DESK, n))
    for n in inside: os.makedirs(IN, exist_ok=True); put(os.path.join(IN, n), "inside ")

def put(path, start=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(start + os.path.basename(path) * 3)

def look(folder=None):
    """{path from the desktop: what is in it} for every file, hidden ones too."""
    out = {}
    for root, dirs, files in os.walk(folder or DESK):
        for f in files:
            p = os.path.join(root, f)
            out[os.path.relpath(p, folder or DESK)] = "link " + os.readlink(p) if os.path.islink(p) else hashlib.sha1(open(p, "rb").read()).hexdigest() if os.path.getsize(p) < 10**7 else os.path.getsize(p)
    return out

contents = lambda d: sorted(d.values(), key=str)
MANY = [f"Screenshot 2026-12-{i:02d} at 9.41.00 AM.png" for i in range(1, 17)] + [f"Screen Recording {i}.mov" for i in range(1, 12)]        # 27, as on the Mac mini
VOICE = "Well, maybe you can like start recording, minimize all the windows, bring everything out of the desktop cleanup, and then like put it back in"

if "--crash" in sys.argv:
    ask(steerer(), sys.argv[4]); os._exit(0)

# ------------------------------------------------------------------ in, out, exact
fresh([*MANY, ".DS_Store", ".hidden", "Taxes/2025.pdf", "Taxes/deep/er/note.txt"]); before = look(); s = steerer()
said = ask(s, "clean up my desktop and put everything into a folder")
check("everything goes into one folder, a folder with its contents too", sorted(os.listdir(DESK)) == [".DS_Store", ".hidden", "Desktop cleanup"] and len(os.listdir(IN)) == 28, os.listdir(DESK))
check("it says how many moved, and where", "28 things" in said and "Desktop cleanup" in said, said)
check("not one file changed", contents(look()) == contents(before))
check("it can be watched: the bubble counts them", [b for b in bubbles if b.startswith("Putting away")][-1] == "Putting away 28 of 28", bubbles[-3:])
check("asked again, there is nothing left to do, and it says so", "already clear" in ask(s, "clean up my desktop") and len(os.listdir(IN)) == 28)
said = ask(s, "take it all back out")
check("taken back out, the desktop is exactly as it was", look() == before and "28 things" in said, said)
said = ask(s, "put it all back in")
check("and back in", len(os.listdir(IN)) == 28 and "28 things" in said, said)
check("a new Bubbl (after a restart) still knows", "28 things" in ask(steerer(), "put my desktop back the way it was") and look() == before)

# ------------------------------------------------------------------ a folder somebody else filled, as on the Mac mini
fresh(inside=MANY); before = look(); s = steerer(); put(os.path.join(DESK, "mine.txt")); before = look()
said = ask(s, "bring everything out of the desktop cleanup folder, then put it back in")
check("out of a folder Bubbl did not fill, and back in: the same as before", look() == before, said)
check("only what came out went back in", os.path.exists(os.path.join(DESK, "mine.txt")) and "27 things came out, and all 27 are back in Desktop cleanup" in said, said)
check("it offers to do it again", "I can redo it and record it for you" in said, said)

# ------------------------------------------------------------------ names that clash
fresh(["a.png", "b.png", "Taxes/x.txt"], inside=["a.png", "a (2).png"]); put(os.path.join(IN, "Taxes", "y.txt"), "inside "); before = look(); s = steerer()
said = ask(s, "put everything on my desktop into the desktop cleanup folder")
check("a name that is taken: both are kept, and it says so", contents(look()) == contents(before) and os.path.exists(os.path.join(IN, "a (3).png")) and os.path.isdir(os.path.join(IN, "Taxes (2)")) and "kept both" in said, said)
said = ask(s, "take it all back out")
check("back out, they have their own names again, and what was in the folder before stays", look() == before and "3 things" in said, said)
ask(s, "put it all back in"); put(os.path.join(DESK, "b.png"), "newer "); mid = look()
said = ask(s, "take it all back out")
check("a new file took the name on the desktop meanwhile: both are kept there", contents(look()) == contents(mid) and open(os.path.join(DESK, "b.png")).read().startswith("newer") and os.path.exists(os.path.join(DESK, "b (2).png")), said)

# the name is taken in the very moment between looking and moving
fresh(["a.png"]); before = look(); s = steerer(); real = P.move_item; tries = []
def squeezed(src, dst):
    if not tries: tries.append(1); put(dst, "just now ")
    return real(src, dst)
P.move_item = squeezed; said = ask(s, "clean up my desktop"); P.move_item = real
check("somebody takes the name at the last moment: nothing is written over", sorted(os.listdir(IN)) == ["a (2).png", "a.png"] and open(os.path.join(IN, "a.png")).read().startswith("just now"), os.listdir(IN))

# ------------------------------------------------------------------ stopping halfway
for how in ("mouse", "click", "voice"):
    fresh(MANY); before = look(); s = steerer(voice=True)
    def stop(text, how=how):
        if text.startswith("Putting away 11 "):
            if how == "mouse": P.cursor = (560, 500)
            elif how == "click": P.held.add(1)
            else: s.listener.stop.set()
    hook["f"] = stop; said = ask(s, "clean up my desktop"); hook["f"] = None; n = len(os.listdir(IN))
    check(f"stopped by {how}: it stops at once, and says how far it got", n == 11 and "11 of 27" in said and s.yielded == (how != "voice"), (n, said))
    if how == "mouse":
        said = ask(s, "finish the rest"); check("finish the rest: the others follow", len(os.listdir(IN)) == 27 and "16 things" in said, said)
    ask(s, "take it all back out"); check(f"stopped by {how}: back out, the desktop is exactly as it was", look() == before)
fresh(MANY); s = steerer(); ask(s, "clean up my desktop"); before = look()
hook["f"] = lambda t: t.startswith("Taking out 5 ") and setattr(P, "cursor", (900, 900)); said = ask(s, "take it all back out"); hook["f"] = None
check("stopped on the way out", "5 of 27" in said and len(os.listdir(IN)) == 22, said)
ask(s, "put it all back in"); check("...and put back in: as before", look() == before)
fresh(inside=MANY); before = look(); s = steerer(); real_move = tidy._move
def then_mouse(*a):
    got = real_move(*a); P.cursor = (900, 900); return got
tidy._move = then_mouse; said = ask(s, "bring everything out of the desktop cleanup folder, then put it back in"); tidy._move = real_move
check("stopped between two steps: it says what was done, not that nothing was", "Took 27 things out" in said and "Nothing" not in said and "finish the rest" in said, said)
said = ask(s, "finish the rest"); check("...and the rest is only the step that was left", look() == before and "Put 27 things in" in said, said)
fresh(MANY[:3]); s = steerer(); s.user_busy = lambda: True; before = look(); said = ask(s, "clean up my desktop")
check("a hand on the mouse when asked: nothing moves", look() == before and "using the mouse" in said, said)

# ------------------------------------------------------------------ a crash: the program is gone in the middle of a move
for when, side, words in ((1, "before", "clean up my desktop"), (9, "after", "clean up my desktop"), (9, "before", "clean up my desktop"), (27, "after", "clean up my desktop"),
                          (6, "after", "take it all back out"), (6, "before", "take it all back out")):
    fresh([*MANY, "a.png"], inside=["a.png"]); start = look(); s = steerer()
    if words.startswith("take"): ask(s, "clean up my desktop")
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "--crash", str(when), side, words], env=dict(os.environ, TIDY_HOME=BASE), capture_output=True, text=True, timeout=60)
    after = look(); s = steerer(); said = ask(s, "put my desktop back the way it was")
    check(f"killed {side} move {when} of '{words}': nothing lost, and the way back is exact", p.returncode == 9 and contents(after) == contents(start) and look() == start, (p.returncode, said, p.stderr[-300:]))

# ------------------------------------------------------------------ files that will not move, or must not
fresh([*MANY[:4], "busy.xlsx", "locked.txt"]); before = look(); s = steerer(); real = P.move_item
def held(src, dst):
    if src.endswith("busy.xlsx"): e = PermissionError(errno.EACCES, "The process cannot access the file because it is being used by another process"); e.winerror = 32; raise e
    if src.endswith("locked.txt"): e = PermissionError(errno.EPERM, "Operation not permitted"); e.winerror = 5; raise e
    return real(src, dst)
P.move_item = held; said = ask(s, "clean up my desktop"); P.move_item = real
check("a file in use stays, is named, and the rest go", os.path.exists(os.path.join(DESK, "busy.xlsx")) and "4 things" in said and "busy.xlsx: in use" in said and "locked.txt: locked" in said, said)
ask(s, "take it all back out"); check("...and the way back is exact", look() == before)

fresh(["report.docx", "~$report.docx", "other.docx", "film.mov.crdownload", "photo.png"]); s = steerer(); said = ask(s, "clean up my desktop")
check("an open document and a download still coming in stay", sorted(os.listdir(IN)) == ["other.docx", "photo.png"] and "report.docx: open" in said and "still downloading" in said, said)
fresh(["a.txt"]); s = steerer(); own = tidy._own_paths; tidy._own_paths = lambda: [os.path.normcase(os.path.realpath(os.path.join(DESK, "Bubbl", "freefall")))]; put(os.path.join(DESK, "Bubbl", "freefall", "x.py")); said = ask(s, "clean up my desktop"); tidy._own_paths = own
check("Bubbl's own folder on the desktop stays", os.path.isdir(os.path.join(DESK, "Bubbl")) and "part of me" in said, said)

if hasattr(os, "symlink") and sys.platform != "win32":
    far = tempfile.mkdtemp(); fresh(["a.txt"]); os.symlink(far, IN); s = steerer(); said = ask(s, "clean up my desktop")
    check("the folder is a link to another place: nothing goes there", os.listdir(far) == [] and os.path.isdir(os.path.join(DESK, "Desktop cleanup (2)")), said)
    fresh(["a.txt"]); put(IN); s = steerer(); said = ask(s, "clean up my desktop"); check("a file has the folder's name: it stays a file", os.path.isfile(os.path.join(DESK, "Desktop cleanup (2)", "Desktop cleanup")), os.listdir(DESK))
    fresh(["a.txt"]); os.symlink("a.txt", os.path.join(DESK, "near")); os.symlink(far, os.path.join(DESK, "far")); before = look(); s = steerer(); said = ask(s, "clean up my desktop")
    check("a link that works only from the desktop stays; one with a full address goes", os.path.islink(os.path.join(DESK, "near")) and os.path.islink(os.path.join(IN, "far")) and os.path.isdir(far), said)
    ask(s, "take it all back out"); check("...and back", look() == before)

odd = ["\u00e9t\u00e9 \u2603 \U0001f600.png", "-rf", "no ext", "two  spaces.txt", "it's \"quoted\".txt" if sys.platform != "win32" else "it's quoted.txt", "x" * 200 + ".txt", "archive.tar.gz", "UPPER.PNG"]
fresh(odd); before = look(); s = steerer(); ask(s, "clean up my desktop"); n = len(os.listdir(IN)); ask(s, "take it all back out")
check("odd names go and come back", n == len(odd) and look() == before, n)

fresh(["small.txt"]); big = os.path.join(DESK, "Screen Recording big.mov")
with open(big, "wb") as f: f.truncate(3 * 1024**3)
ino = os.stat(big).st_ino; s = steerer(); t = time.monotonic(); ask(s, "clean up my desktop"); took = time.monotonic() - t; there = os.path.join(IN, os.path.basename(big))
check("a 3 GB recording is renamed in place, not copied", os.stat(there).st_size == 3 * 1024**3 and os.stat(there).st_ino == ino and took < 3, took)

# ------------------------------------------------------------------ nothing there, no folder, no record
fresh([]); s = steerer(); said = ask(s, "clean up my desktop"); check("an empty desktop: says so, and makes no folder", "already clear" in said and os.listdir(DESK) == [], said)
said = ask(s, "bring everything out of the desktop cleanup folder"); check("no such folder: says so", "no folder called Desktop cleanup" in said, said)
said = ask(s, "put my desktop back the way it was"); check("nothing was ever put away: says so", "haven't put anything away" in said, said)
fresh(["a.txt"], inside=["theirs.txt"]); before = look(); s = steerer(); said = ask(s, "put my desktop back the way it was"); check("...and leaves what somebody else put in the folder", look() == before and "bring everything out of Desktop cleanup" in said, said)
fresh(["a.txt", "b.txt"]); s = steerer(); ask(s, "clean up my desktop"); shutil.move(os.path.join(IN, "a.txt"), os.path.join(BASE, "elsewhere.txt")); said = ask(s, "take it all back out")
check("a file the person took away since: the rest come out, and it is named", os.listdir(IN) == [] and "a.txt was no longer there" in said and os.path.exists(os.path.join(DESK, "b.txt")), said)
fresh(["a.txt"]); s = steerer(); keep = tidy.save
def full(st): raise OSError(errno.ENOSPC, "No space left on device")
tidy.save = full; said = ask(s, "clean up my desktop"); tidy.save = keep
check("the record cannot be written: nothing moves", os.path.exists(os.path.join(DESK, "a.txt")), said)
fresh(["a.txt"]); s = steerer(); ls = os.scandir
def shut(p): raise PermissionError(errno.EPERM, "Operation not permitted")
os.scandir = shut; said = ask(s, "clean up my desktop"); os.scandir = ls
check("the system will not let it look at the desktop: says so", "isn't letting me look at your desktop" in said, said)
fresh(["a.txt"]); open(tidy.STATE, "w").write("{broken"); s = steerer(); ask(s, "clean up my desktop"); check("a broken record is put aside, not thrown away", os.path.exists(os.path.join(IN, "a.txt")) and any(f.endswith(".old") for f in os.listdir(tidy.DIR)))
fresh(["a.txt", "b.txt"]); s = steerer(); said = ask(s, "put everything on my desktop into a new folder called ../Old: stuff"); check("a folder of their own naming stays on the desktop", len(os.listdir(os.path.join(DESK, "Old stuff"))) == 2, os.listdir(DESK))
said = ask(s, "take it all back out"); check("...and comes back out of that one", os.path.exists(os.path.join(DESK, "a.txt")) and "Old stuff" in said, said)

# ------------------------------------------------------------------ the windows
def windows():
    P.reset(empty=True); made = [P.add_window("General", (0, 0, 700, 600), klass="com.apple.systempreferences", pid=50)]
    P.windows[made[0]]["app"] = "System Settings"
    made += [P.add_window("Desktop", (10 * i, 10, 800, 600), klass="com.apple.finder", pid=60) for i in range(5)]
    for h in made[1:]: P.windows[h]["app"] = "Finder"
    made.append(P.add_window("", (5, 5, 500, 500), klass="com.example.notitle", pid=70)); P.windows[made[-1]]["app"] = "Notes"
    P.add_window("Program Manager", (0, 0, 1920, 1080), klass="Progman", pid=80, front=False); P.add_window("Bubbl Bubble", (0, 0, 60, 60), pid=81)
    return made
fresh(); s = steerer(); made = windows(); order = [h for h in P.order]; went = []
real_show = P.show_window; P.show_window = lambda h, how: (went.append((h, how)), real_show(h, how))[1]
said = ask(s, "minimize all my windows one at a time")
check("every window goes down by itself, front first: five with one title, System Settings, one with no title", [h for h, _ in went] == [h for h in order if h in made] and all(P.is_minimised(h) for h in made) and "7 windows" in said, (said, went))
check("Bubbl's own and the desktop stay", sum(w["minimised"] for w in P.windows.values()) == 7)
went.clear(); said = ask(s, "bring my windows back")
check("back they come, the front one last", [h for h, how in went] == [h for h in reversed(order) if h in made] and P.foreground_window() == [h for h in order if h in made][0] and "7 windows" in said, said)
made = windows(); P.windows[made[2]]["fixed"] = True; said = ask(s, "minimize all my windows slowly"); check("one that cannot be minimized is counted", "6 windows" in said and "1 stayed" in said, said)
made = windows(); hook["f"] = lambda t: t.startswith("Minimizing 3 ") and setattr(P, "cursor", (900, 1)); said = ask(s, "minimize all my windows slowly"); hook["f"] = None
check("the mouse stops it there", "3 of 7" in said and sum(w["minimised"] for w in P.windows.values()) == 3, said)
P.show_window = real_show
made = windows(); check("a Mac window is found by its app: System Settings", screen.match_window("system settings") == made[0])
said = ask(s, "minimize all the Finder windows"); check("all the windows of one app, same title or not", all(P.is_minimised(h) for h in made[1:6]) and not P.is_minimised(made[0]) and "5 Finder windows" in said, said)

# ------------------------------------------------------------------ the whole thing, recorded, and again
events = []; rec = {"on": False}
def r_start(): events.append("record"); rec["on"] = True; return "started", "Recording the screen."
def r_stop(): events.append("saved"); rec["on"] = False; return True, "Saved the screen recording (40 seconds) in Movies.", "/x.mov"
real_rec = screenrec.start, screenrec.stop, screenrec.current
screenrec.start, screenrec.stop, screenrec.current = r_start, r_stop, lambda: {"path": "/x.mov", "started": 0} if rec["on"] else None
def watch_events(text):
    w = text.split(" ")[0] + " " + text.split(" ")[1] if text else ""
    if w and (not events or events[-1] != w): events.append(w)
fresh(inside=MANY); before = look(); made = windows(); s = steerer(); hook["f"] = watch_events; events.clear()
freefall.save_settings({"bubble_size": 120}); real_save = freefall.save_settings
freefall.save_settings = lambda ch: (events.append(f"bubble {ch['bubble_size']}") if "bubble_size" in ch else None, real_save(ch))[1]
said = ask(s, VOICE)
check("in their own words: Bubbl big, record, windows, out, in, save, its own size back", [e for e in events if not e.startswith("Minimizing") or e == "Minimizing 1"] ==
      ["bubble 200", "record", "Minimizing 1", "Taking out", "Putting away", "saved", "bubble 120"], events)
check("...and everything is where it was, with the windows down", look() == before and all(P.is_minimised(h) for h in made))
check("the offer is made while it still records, then where it was saved", len(s.said) == 2 and "redo it and record it" in s.said[0] and s.said[1].startswith("Saved"), s.said)
events.clear(); said = ask(s, "do that again and record it")
check("again: the windows come back first, before the recording, then the same show", events[0] == "Bringing back" and events.index("record") > 0 and [e for e in events if e in ("record", "Taking out", "Putting away", "saved")] == ["record", "Taking out", "Putting away", "saved"], events)
check("...and everything is where it was again", look() == before and all(P.is_minimised(h) for h in made))
events.clear(); hook["f"] = lambda t: (watch_events(t), t.startswith("Putting away 7 ") and setattr(P, "cursor", (900, 1))); said = ask(s, "redo it and record it"); hook["f"] = watch_events
check("stopped while recording: the recording is saved, Bubbl gets its own size back", events[-2:] == ["saved", "bubble 120"] and "7 of 27" in said and "Saved" in said, (events, said))
events.clear(); said = ask(s, "do that again and record it"); check("again after a stop halfway: set up again, then the whole of it", look() == before and "27 things came out, and all 27" in said, said)

fresh(MANY[:5]); before = look(); s = steerer(); ask(s, "clean up my desktop"); hook["f"] = watch_events; events.clear(); said = ask(s, "do that again and record it")
check("a tidy done again: first back out, unrecorded, then recorded going in", events.index("Setting it") < events.index("Taking out") < events.index("record") < events.index("Putting away") and len(os.listdir(IN)) == 5, events)
fresh(MANY[:5]); s = steerer(); ask(s, "clean up my desktop"); put(os.path.join(DESK, "new.txt")); ask(s, "clean up my desktop"); hook["f"] = watch_events; events.clear(); ask(s, "do it again")
check("...only what that request moved comes out for it", events.count("Taking out") == 1 and "Taking out 1 of 1" not in bubbles[:1] and [b for b in bubbles if b.startswith("Taking")] == ["Taking out 1 of 1"], bubbles)

fresh(MANY[:3]); before = look(); s = steerer(); screenrec.start = lambda: ("permission", "To record the screen, macOS needs Screen Recording turned on."); said = ask(s, "start recording and clean up my desktop")
check("it may not record: nothing moves, and it says why", look() == before and "Screen Recording" in said and freefall.load_settings()["bubble_size"] == 120, said); screenrec.start = r_start
rec["on"] = True; events.clear(); ask(s, "record it and clean up my desktop"); check("already recording: that one is left running", "saved" not in events and "record" not in events); rec["on"] = False
fresh([]); events.clear(); s = steerer(); said = ask(s, "start recording and clean up my desktop"); check("nothing to tidy: no recording is started", "record" not in events, events)

freefall.save_settings = real_save; freefall.save_settings({"bubble_size": 200}); fresh(MANY[:3]); s = steerer(); ask(s, "start recording and clean up my desktop"); check("already at its biggest: it stays that way after", freefall.load_settings()["bubble_size"] == 200)
screenrec.start, screenrec.stop, screenrec.current = real_rec; hook["f"] = None

try:
    import cv2
    fresh(inside=MANY[:6]); before = look(); s = steerer(); tidy.SPEED = 0.3; said = ask(s, VOICE); tidy.SPEED = 0.01; p = screenrec.last_path()
    c = cv2.VideoCapture(p); frames = int(c.get(cv2.CAP_PROP_FRAME_COUNT)); c.release()
    check("with Bubbl's own recorder: a real video file of the whole thing", look() == before and p.endswith(".mp4") and frames > 20 and screenrec.current() is None, (p, frames, said))
except ImportError:
    print("SKIP a real recording: OpenCV is not installed here")

# ------------------------------------------------------------------ how long it takes to watch
waits = []; real_wait = tidy._Watch.wait; tidy._Watch.wait = lambda self, sec: (waits.append(sec), self.check())[0]
fresh(MANY); s = steerer(); ask(s, "clean up my desktop"); normal = sum(waits); waits.clear(); ask(s, "take it all back out, slowly"); slow = sum(waits); tidy._Watch.wait = real_wait
check("27 files take about ten seconds, and twenty said slowly", 9 < normal < 12 and 18 < slow < 22, (normal, slow))

# ------------------------------------------------------------------ what is not for it, and practice mode
fresh(MANY[:3]); before = look(); s = steerer()
for w in ("minimize everything", "put it back", "do that again", "take it all back out", "put everything into a folder", "stop recording", "record my screen"):
    check(f"not taken without a reason to: {w}", tidy._ours(s, tidy.load(), tidy.plan(w)) is False if tidy.plan(w) else True)
check("nor are these", not any(tidy.plan(w) for w in ("delete everything on my desktop", "move everything to the trash", "clean up my inbox", "clean up my desktop and delete the old files", "save it to my desktop", "close all the windows", "put everything in bold")))
s.args.dry_run = True; ask(s, "clean up my desktop"); check("practice mode moves nothing and writes nothing", look() == before and "would move 3" in s.out and not os.path.exists(tidy.STATE), s.out)
check("a request like this is one, even without the name; chatter is not", freefall.heard_as_request("clean up my desktop") and not freefall.heard_as_request("my desktop is such a mess"))

# ------------------------------------------------------------------ the check they can run themselves
fresh(MANY, inside=["old.txt"]); s = steerer(); ask(s, "clean up my desktop"); snap = os.path.join(BASE, "snap.json"); tidy.main(["--snapshot", snap])
ask(s, "take it all back out"); half = tidy.main(["--compare", snap]); ask(s, "put it all back in"); check("--compare: says when all is back, and when it is not", half == 1 and tidy.main(["--compare", snap]) == 0)
os.remove(os.path.join(IN, "old.txt")); check("...and when one is missing", tidy.main(["--compare", snap]) == 1)

# ------------------------------------------------------------------ the Mac's own move, with macOS played by a stand-in
from platforms.mac import desktop as md
fresh(["a.txt"]); a, b = os.path.join(DESK, "a.txt"), os.path.join(DESK, "b.txt"); real_x = md._renamex
for err, exc in ((errno.EEXIST, FileExistsError), (errno.EPERM, PermissionError), (errno.EXDEV, OSError)):
    md._renamex = lambda s_, d_, err=err: err
    try: md.move(a, b); got = None
    except OSError as e: got = e
    check(f"Mac: {errno.errorcode[err]} arrives as {exc.__name__}, and nothing moved", isinstance(got, exc) and os.path.exists(a))
md._renamex = lambda s_, d_: errno.ENOTSUP; put(b)
try: md.move(a, b); got = None
except FileExistsError as e: got = e
check("Mac: a disk without the safe rename is looked at first", got is not None and os.path.exists(a)); os.remove(b); md.move(a, b); check("...then moved", os.path.exists(b) and not os.path.exists(a)); md._renamex = real_x
shutil.rmtree(BASE, ignore_errors=True)
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}")
sys.exit(1 if bad else 0)

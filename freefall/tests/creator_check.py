"""Video notes: what is said on camera, magic words, where a tag lands in the video, the editors' files, the keyboard commands,
a crash, a full disk, and a long day of filming. No microphone, no window and no other app: times come from a stand-in clock, and
the videos are small files made here. (About 20 s.)

    python tests/creator_check.py            all of it
"""
import json, os, struct, subprocess, sys, tempfile, threading, time
import xml.etree.ElementTree as ET
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); REPO = os.path.dirname(ROOT)
for d in (REPO, ROOT): sys.path.insert(0, d)
A = tempfile.mkdtemp(prefix="bubbl_creator_"); os.makedirs(os.path.join(A, "Bubbl")); VID = os.path.join(A, "Videos"); os.makedirs(VID)
os.environ.update(APPDATA=A, BUBBL_NOTES_DIR=os.path.join(A, "notes"), BUBBL_VIDEO_DIR=VID, BUBBL_OBS_DIR=os.path.join(A, "no obs"), QT_QPA_PLATFORM="offscreen", HOME=A, USERPROFILE=A); os.environ.pop("ANTHROPIC_API_KEY", None)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import appdir                                                                    # noqa: E402
appdir.DIR = os.path.join(A, "Bubbl")
import creator, creator_files as F, creator_words as W, prompter, videonotes as V, zoomer            # noqa: E402
CFG = {}; creator.load = prompter.load = lambda: dict(CFG); creator.save = prompter.save = lambda c: CFG.update(c)
shown = []; zoomer.bubble = lambda text, mood="", **k: shown.append(text); zoomer.panel = lambda *a, **k: shown.append(("panel",) + a)
results = []; T = [1_766_400_000.0]; V.CLOCK[0] = lambda: T[0]
creator._wall = lambda mono: mono                                                # the stand-in clock is used for both
FAST = "--fast" in sys.argv


def check(name, ok, extra=""):
    results.append(bool(ok)); print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"   {extra}"))


class St:
    """What a request needs of the Steerer."""
    class args: dry_run = False; yes = False; quiet = True
    def __init__(self): self.said = []; self.acted = False; self.asked_until = 0
    def say(self, t, mood="heard"): self.said.append(t)
    def confirm(self, what): self.said.append(what); return True
    def roots(self): return [os.path.join(A, "docs")]


def ask(text): s = St(); got = creator.handle(s, text, text); return got, (s.said or [""])[-1]
def say(at, text, secs=None): creator.hear(text, (at, at + (secs or max(.8, len(text) / 15)), at))


def mp4(path, secs, fps=30, w=1920, h=1080, begun=None, whole=True):
    """The least of an MP4 that still says what it is: a header, a second of nothing, and the index. begun: its clock."""
    box = lambda k, b: struct.pack(">I", 8 + len(b)) + k + b; full = lambda k, b, v=0: box(k, struct.pack(">I", v << 24) + b); ts = 15360; n = int(round(secs * fps)); m = b"\0" * 36
    mv = full(b"mvhd", struct.pack(">IIII", 0, 0, 1000, int(secs * 1000)) + b"\0" * 80)
    tk = full(b"tkhd", struct.pack(">IIIII", 0, 0, 1, 0, int(secs * 1000)) + b"\0" * 16 + m + struct.pack(">II", w << 16, h << 16), 0)
    st = box(b"stbl", full(b"stsd", struct.pack(">I", 0)) + full(b"stts", struct.pack(">III", 1, n, ts // fps)) + full(b"stsz", struct.pack(">II", 1, n)))
    md = box(b"mdia", full(b"mdhd", struct.pack(">IIII", 0, 0, ts, int(secs * ts)) + b"\0" * 4) + full(b"hdlr", b"\0" * 4 + b"vide" + b"\0" * 13) + box(b"minf", st))
    with open(path, "wb") as f: f.write(box(b"ftyp", b"isom\0\0\0\1isom") + box(b"mdat", b"\0" * 1000) + (box(b"moov", mv + box(b"trak", tk + md)) if whole else b""))
    if begun is not None: os.utime(path, (begun + secs, begun + secs))
    return path


# ------------------------------------------------------------------ the words
said = lambda text, words=None: [(t["k"], t["text"]) for t in W.in_talk(text, words)]
for text, want in (("Cut that.", [("cut", "")]), ("Oh wait, sorry, cut that please.", [("cut", "")]), ("And that's the whole thing, cut that.", [("cut", "")]), ("Take that again.", [("retake", "")]), ("Let me do that again.", [("retake", "")]), ("That's a highlight.", [("keep", "")]),
                   ("New chapter, unboxing.", [("chapter", "Unboxing")]), ("New chapter. The first print.", [("chapter", "The first print")]), ("Note, zoom in here.", [("note", "Zoom in here")]), ("Edit note: cut that whole bit.", [("cut", "Cut that whole bit")]),
                   ("We cut that piece to size with a saw.", []), ("Highlight that you can turn this off.", []), ("The next chapter of my life is about printers.", []), ("Note that the bed is hot.", []), ("I had to take that again to the shop.", []), ("You want to cut the fabric here.", []),
                   ("So today we are looking at a new printer.", []), ("", [])):
    check(f"said on camera: {text!r}", said(text) == want, said(text))
mine = {"banana split": "keep", "pineapple": "cut"}
check("a magic word counts anywhere in a sentence, and is heard as two words", said("well that went well banana split and now", mine)[:1] == [("keep", "")] and said("pine apple", mine) == [("cut", "")] and said("I like bananas", mine) == [], said("pine apple", mine))
got, a = ask("when I say banana split, save a highlight"); b = ask("when i say pineapple make it the cutout"); c = ask("what are my magic words")
check("teaching magic words by voice", got and CFG["creator_words"] == {"banana split": "keep", "pineapple": "cut"} and "banana split" in c[1], (CFG, a, b, c))
check("a word everybody says is turned down, with why", "half your video" in ask("when I say okay, mark a cut")[1] and "okay" not in CFG["creator_words"])
check("and forgetting one", ask("forget the magic word pineapple")[0] and list(CFG["creator_words"]) == ["banana split"], CFG["creator_words"])
check("a line started again is one line twice; the next step in a list is not", W.again("So today we're going to look at the, uh", "So today we're going to look at the new printer") and not W.again("Now add the flour to the bowl", "Now add the sugar to the bowl"))
for text in ("start the car video", "open my notes", "take a note buy milk", "what's the highlight of the day", "stop the music", "cut that", "make a chapter book", "export this as a pdf", "highlight that paragraph", "copy that", "undo that", "close the window", "read my notes", "what time is it", "record a macro"):
    check(f"left for the rest of Bubbl with no notes on: {text!r}", not ask(text)[0], ask(text))

# ------------------------------------------------------------------ a recording, start to finish
t0 = T[0]; creator.tell("record", "start", t0, ""); check("notes start with the recording", V.on() and any("Taking video notes" in str(x) for x in shown), shown[-2:])
say(t0 + 2, "Hey everybody, welcome back to the channel.", 3); say(t0 + 10, "So today we're going to look at the, uh", 2.5); say(t0 + 14, "So today we're going to look at the new printer.", 3); T[0] = t0 + 20
say(t0 + 20, "It costs four hundred dollars.", 2); say(t0 + 23, "Take that again.", 1); say(t0 + 25, "It costs four hundred and fifty dollars.", 3)
say(t0 + 40, "New chapter, unboxing.", 1.5); say(t0 + 60, "And this bit is completely wrong and nobody needs it.", 4); say(t0 + 65, "Cut that.", .8); creator.tell("record", "pause", t0 + 70); creator.tell("record", "resume", t0 + 100)
say(t0 + 130, "Look at that, it's perfect.", 2); say(t0 + 133, "banana split", .8); say(t0 + 150, "Note, zoom in on the nozzle.", 2); T[0] = t0 + 160; V.add("keep", t0 + 160, by="key")
creator.hear("Hey Bubbl, open the browser", (t0 + 170, t0 + 172, t0 + 170), None, True); T[0] = t0 + 173; creator.asked("open the browser")
T[0] = t0 + 180; path = mp4(os.path.join(VID, "2025 printer.mp4"), 150, begun=t0); creator.tell("record", "stop", t0 + 180, path)
check("and stop with it", not V.on() and V.state().get("due"), V.state()); creator.tick(); beside = F.beside(path); names = sorted(os.listdir(beside)) if os.path.isdir(beside) else []
check("every file is next to the video", {"Notes.md", "notes.csv", "notes.json", "Markers for Resolve.edl", "Premiere and Resolve.xml", "Final Cut Pro.fcpxml", "Notes as captions.srt", "VidHelm.json", "VidHelm first cut.json"} <= set(names), names); check("nothing is left waiting", not V.state().get("due"))
n = json.load(open(os.path.join(beside, "notes.json"), encoding="utf-8")); at = {(i["kind"], i.get("by", "")): i for i in n["items"]}; kinds = [i["kind"] for i in n["items"]]
check("what was tagged", sorted(kinds) == sorted(["again", "retake", "chapter", "cut", "keep", "note", "keep", "did"]), kinds)
check("the first go of a line is marked from where it began", abs(at[("again", "")]["from"] - 10) < .1 and abs(at[("again", "")]["to"] - 14) < .1, at[("again", "")])
check("a retake reaches back over the bad take", abs(at[("retake", "voice")]["from"] - 20) < .1 and abs(at[("retake", "voice")]["to"] - 24) < .1, at[("retake", "voice")])
check("a cut reaches back to where the talking began", abs(at[("cut", "voice")]["from"] - 60) < .1 and abs(at[("cut", "voice")]["to"] - 65.8) < .1, at[("cut", "voice")])
check("time spent paused is not in the video", abs(at[("keep", "word")]["at"] - 103.8) < .1 and abs(at[("keep", "key")]["at"] - 130) < .1, (at[("keep", "word")], at[("keep", "key")]))
check("a request to Bubbl marks its moment", abs(at[("did", "")]["at"] - 140) < .1 and "browser" in at[("did", "")]["text"], at[("did", "")])
check("the first cut leaves out the bad bits", all(not (a < 62 < b or a < 22 < b) for a, b in n["first_cut"]) and any(a < 5 < b for a, b in n["first_cut"]), n["first_cut"])
for f in ("Premiere and Resolve.xml", "Final Cut Pro.fcpxml"):
    try: ET.parse(os.path.join(beside, f)); ok = True
    except ET.ParseError as e: ok = e
    check(f"{f} is well formed", ok is True, ok)
v = json.load(open(os.path.join(beside, "VidHelm first cut.json"), encoding="utf-8")); check("VidHelm's clips run on from each other", all(abs(x["start"] + x["duration"] - y["start"]) < .002 for x, y in zip(v["clips"], v["clips"][1:])) and v["mediaBin"][0]["path"] == path)
check("asked afterwards", "2 highlights" in ask("read my video notes")[1], ask("read my video notes")); check("a chapter can be renamed after", ask("call that chapter What's in the box")[0] and "What's in the box" in open(os.path.join(beside, "Notes.md"), encoding="utf-8").read())
check("one tag taken back", ask("undo that last highlight")[0] and json.load(open(os.path.join(beside, "notes.json"), encoding="utf-8"))["highlights"] != n["highlights"])
check("one chapter is not enough for YouTube, and it says so", "three" in ask("copy my chapters")[1], ask("copy my chapters"))
check("no words of the talk are kept, only of a line said twice", "nobody needs it" not in "".join(open(os.path.join(beside, f), encoding="utf-8", errors="replace").read() for f in os.listdir(beside)) + open(os.path.join(V.state()["last"]["dir"], "journal.jsonl"), encoding="utf-8").read())

# ------------------------------------------------------------------ chapters
items = [{"kind": "chapter", "at": a, "from": a, "to": a, "text": t} for a, t in ((0.4, "Hello"), (65, "Unboxing"), (70, "Too close"), (200, "First print"), (3700, "The end"))]; text = F.chapter_text(F.chapters(items, 4000))
check("YouTube's rules: starts at 0:00, in order, ten seconds each, hours when needed", text.splitlines()[0].startswith("0:00:00 Hello") and "Unboxing" not in text and "0:01:05 Too close" in text and "1:01:40 The end" in text, text)

# ------------------------------------------------------------------ no recorder connected: the file is found afterwards
T[0] = t0 + 5000; check("notes by voice, with nothing connected", ask("start video notes")[0] and V.on()); s0 = T[0] + 4; say(s0 + 30, "That's a highlight.", 1); T[0] = s0 + 60; p2 = mp4(os.path.join(VID, "Screen Recording 1.mp4"), 55, begun=s0)
ask("stop video notes"); creator.tick(); d = F.beside(p2); hit = json.load(open(os.path.join(d, "notes.json"), encoding="utf-8"))["items"] if os.path.isdir(d) else []
check("the recording made meanwhile is found, and the times fit it", hit and abs(hit[0]["at"] - 31) < 1.2, hit)
T[0] += 1000; ask("start video notes"); say(T[0] + 10, "That's a highlight.", 1); T[0] += 20; ask("stop video notes"); T[0] += 40; creator.tick(); where = V.state()["last"]["dir"]
check("no video at all: the notes are kept, and it says so", os.path.isfile(os.path.join(where, "Notes.md")), os.listdir(where)); g = ask("my first highlight is at one minute twelve"); it = json.load(open(os.path.join(where, "notes.json"), encoding="utf-8"))["items"][0]
check("filmed on a camera: one time given lines up the rest", g[0] and abs(it["at"] - 72) < .1, (g, it))
T[0] += 1000; creator.tell("record", "start", T[0]); T[0] += 30; p3 = mp4(os.path.join(VID, "untagged.mp4"), 30, begun=T[0] - 30); creator.tell("record", "stop", T[0], p3); w3 = V.state()["last"]["dir"]; creator.tick()
check("a recording nobody tagged leaves nothing behind", not os.path.isdir(F.beside(p3)) and not os.path.isdir(w3))
T[0] += 1000; g = ask("start a screen recording"); on_ = V.on(); V.add("keep", T[0] + 20, by="key"); T[0] += 40; p7 = mp4(os.path.join(VID, "system recorder.mp4"), 30, begun=T[0] - 34); T[0] += 6; creator.tick(); creator.tick()
check("the system's own recorder: notes start when it is asked for, end with its file, and Bubbl still starts it", not g[0] and on_ and not V.on() and os.path.isdir(F.beside(p7)), (g, on_, V.state()))
T[0] += 1000; creator.tell("record", "start", T[0]); V.add("cut", T[0] + 5, by="key"); T[0] += 30; p4 = mp4(os.path.join(VID, "slow.mp4"), 30, whole=False, begun=T[0] - 30); creator.tell("record", "stop", T[0], p4); creator.tick(); early = os.path.isdir(F.beside(p4)); mp4(p4, 30, begun=T[0] - 30); creator.tick()
check("a file still being finished is waited for", not early and os.path.isdir(F.beside(p4)))
creator.recording_started("", T[0] + 100); T[0] += 110; V.add("keep", T[0], by="key"); T[0] += 10; p5 = mp4(os.path.join(VID, "bubbl's own.mp4"), 20, begun=T[0] - 20); creator.recording_stopped(p5, T[0]); creator.tick(); check("Bubbl's own recorder only has to say when", os.path.isdir(F.beside(p5)))
T[0] += 100; creator.recording_started("", T[0]); T[0] += 30; V.add("keep", T[0], by="key"); T[0] += 9; p8 = mp4(os.path.join(VID, "a mac's own.mov"), 40, begun=T[0] - 40); creator.recording_stopped(p8, T[0]); creator.tick()
got = json.load(open(os.path.join(F.beside(p8), "notes.json"), encoding="utf-8"))["items"] if os.path.isdir(F.beside(p8)) else []; check("a recorder that began a second before it said so: the highlight is where it is in the video", got and abs(got[0]["at"] - 31) < .15, got)

# ------------------------------------------------------------------ things going wrong
T[0] += 1000; ask("start video notes"); w = V.folder(); V.add("keep", T[0] + 1, by="key")
with open(os.path.join(w, "journal.jsonl"), "ab") as f: f.write(b'\n{"k": "cut", "t": 17664')
V.add("cut", T[0] + 9, by="key"); check("a line cut off by a crash spoils neither the one before nor the one after", [e["k"] for e in V.live_tags(V.read(w))] == ["keep", "cut"], V.read(w))
code = f"import os,sys,time;sys.path.insert(0,{ROOT!r});import appdir;appdir.DIR={appdir.DIR!r};import videonotes as V\nfor i in range(100000): V.add('note', {T[0]}+20+i*.001, text='n%d'%i); print(i, flush=True)"
pr = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, env=os.environ); last = -1; end = time.time() + 2
while time.time() < end: last = int(pr.stdout.readline() or last)
pr.kill(); pr.wait(); kept = [e for e in V.read(w) if e["k"] == "note"]; check(f"killed in the middle of writing: all {last + 1} tags it had made are there", len(kept) >= last + 1, (len(kept), last))
real = V._write
def full(*a): raise OSError(28, "No space left on device")
V._write = full; ok = V.add("keep", T[0] + 30, by="key"); V._write = real; V.add("cut", T[0] + 31, by="key"); k = [e["t"] for e in V.read(w) if e.get("by") == "key"]
check("disk full: it says no, and the tag is written once there is room", ok is None and round(T[0] + 30, 3) in k, k)
T[0] += 7200; creator.after_a_crash(); check("found on after hours of nothing: ended as of the last thing heard", not V.on() and V.state()["last"]["ended"] < T[0] - 7000)
ask("start video notes"); w = V.folder(); T[0] += 60; creator.after_a_crash(); check("found on after a minute: carries on", V.on() and V.folder() == w); ask("stop video notes")
lock = os.path.join(A, "a file"); open(lock, "w").close(); was = os.environ["BUBBL_NOTES_DIR"]; os.environ["BUBBL_NOTES_DIR"] = lock; g = ask("start video notes"); os.environ["BUBBL_NOTES_DIR"] = was; check("a folder it can't write in: says so, and notes stay off", "can't write" in g[1] and not V.on(), g)

# ------------------------------------------------------------------ a long day: 10 hours of talk
T[0] += 9000; creator.tell("record", "start", T[0]); a = T[0]; hours = 2 if FAST else 10; worst = 0
import random; r = random.Random(4); W_ = "the printer bed was warm and then we moved a small part over there because nobody liked how it looked when light came from behind".split()
for i in range(int(hours * 3600 / 8)):
    T[0] = a + i * 8; t = time.perf_counter(); say(T[0], " ".join(r.choice(W_) for _ in range(18)), 6)
    if i % 40 == 0: V.add("keep", T[0] + 6, by="key")
    worst = max(worst, time.perf_counter() - t)
T[0] += 8; w = V.folder(); size = os.path.getsize(os.path.join(w, "journal.jsonl")); t = time.perf_counter(); creator.when(); now_ = time.perf_counter() - t; p6 = mp4(os.path.join(VID, "long.mp4"), T[0] - a, begun=a); creator.tell("record", "stop", T[0], p6); t = time.perf_counter(); creator.tick(); wrote = time.perf_counter() - t
check(f"{hours} hours of filming: slowest line {worst * 1000:.0f} ms, the time so far in {now_ * 1000:.0f} ms, written up in {wrote:.1f} s, journal {size / 1e6:.1f} MB", worst < .5 and now_ < .5 and wrote < 20 and size < 4e6 and os.path.isdir(F.beside(p6)))

# ------------------------------------------------------------------ the keyboard
from PyQt6.QtWidgets import QApplication                                         # noqa: E402
app = QApplication.instance() or QApplication([])
from mag import hotkeys as H                                                     # noqa: E402
H.MAC = H.WIN = False
class Owner:
    class home: said = []; set = staticmethod(lambda t, m, s: Owner.home.said.append(t))
    panel = None
import mag.base, mag.creator_lens as L                                           # noqa: E402
L.ff_load = lambda: dict(CFG); L.ff_dir = lambda: appdir.DIR; CFG.update(creator_ready=False); lens = L.CreatorLens.__new__(L.CreatorLens); L.QObject.__init__(lens); lens.owner = Owner; lens.keys = None; lens._hid = None; lens._cfg = dict(CFG); lens.done.connect(lens._show); V.FILE[0] = "journal.jsonl"
if sys.platform not in ("win32", "darwin"):
    lens.apply(); check("until it is switched on, no shortcut is taken from other apps", lens.keys is None)
    H.Pretend.other = {"ctrl+alt+x"}; CFG.update(creator_ready=True); lens._cfg = dict(CFG); lens.apply(); check("one that another app has is reported, the rest work", list(lens.keys.trouble) == ["cut"] and "Another app" in lens.keys.trouble["cut"] and len(lens.keys.os.mine) == 5, lens.keys.trouble)
    H.Pretend.other = set(); lens.keys.retry(); check("and taken when that app lets go", not lens.keys.trouble)
    CFG["creator_keys"] = {"keep": "f9", "cut": ""}; lens._cfg = dict(CFG); lens.apply(); check("changed in Settings: the new key works, the old one is free, and one can be off", "f9" in lens.keys.os.mine.values() and "ctrl+alt+h" not in lens.keys.os.mine.values() and "cut" not in lens.keys.now)
    T[0] += 1000; creator.tell("record", "start", T[0]); T[0] += 42; t = time.perf_counter(); lens.keys.os.press("f9"); took = time.perf_counter() - t; end = time.time() + 3
    while time.time() < end and not Owner.home.said: app.processEvents(); time.sleep(.01)
    e = [x for x in V.read(V.folder()) if x["k"] == "keep"]; check(f"a press tags that very moment ({took * 1000:.1f} ms) and shows it", e and abs(e[0]["t"] - T[0]) < .01 and took < .05 and Owner.home.said == ["Highlight at 0:42"], (e, Owner.home.said)); V.stop()
for c, bad in (("ctrl+s", 1), ("ctrl+shift+t", 1), ("h", 1), ("shift+h", 1), ("alt+f", 1), ("cmd+l", 1), ("ctrl+alt+h", 0), ("f9", 0), ("ctrl+f9", 0), ("ctrl+alt+shift+h", 0), ("num+", 0)): check(f"Windows, {H.said(c, False)}: {'turned down' if bad else 'fine'}", bool(H.refuse(c, False)) == bool(bad), H.refuse(c, False))
for c, bad in (("cmd+s", 1), ("alt+h", 1), ("ctrl+alt+h", 0), ("cmd+alt+j", 0), ("f9", 0), ("insert", 1), ("cmd+space", 1)): check(f"Mac, {H.said(c, True)}: {'turned down' if bad else 'fine'}", bool(H.refuse(c, True)) == bool(bad), H.refuse(c, True))
check("known clashes are named", "shelf" in H.warn("ctrl+alt+v", False) and "Dock" in H.warn("cmd+alt+d", True) and not H.warn("ctrl+alt+h", False))

print(f"\n{sum(results)} of {len(results)} passed"); sys.stdout.flush(); os._exit(0 if all(results) else 1)

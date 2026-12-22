"""The prompter, with its real window (off screen, on two pretend screens): a Word document found by the name said and put up, the
words followed as they are read, waiting off script, going back for a retake, moving to the other screen, and what happens when that window hangs, is killed or is closed by hand. No microphone. (About 20 s.)"""
import json, os, sys, tempfile, time, zipfile
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); REPO = os.path.dirname(ROOT)
for d in (REPO, ROOT): sys.path.insert(0, d)
A = tempfile.mkdtemp(prefix="bubbl_prompter_"); DOCS = os.path.join(A, "Documents"); os.makedirs(DOCS); os.makedirs(os.path.join(A, "Bubbl"))
json.dump({"synchronousWindowSystemEvents": True, "screens": [{"name": "Main", "x": 0, "y": 0, "width": 1920, "height": 1080, "logicalDpi": 96, "dpr": 1}, {"name": "Second", "x": 1920, "y": 0, "width": 1280, "height": 720, "logicalDpi": 96, "dpr": 1}]}, open(os.path.join(A, "screens.json"), "w"))
TWO = os.path.splitdrive(A)[0].lower() == os.path.splitdrive(ROOT)[0].lower()            # Qt takes no drive letter here, so with Bubbl on another drive than the temp folder there is one screen
os.environ.update(APPDATA=A, HOME=A, USERPROFILE=A, BUBBL_NOTES_DIR=os.path.join(A, "notes"), QT_QPA_PLATFORM="offscreen:configfile=" + os.path.splitdrive(os.path.join(A, "screens.json"))[1] if TWO else "offscreen")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import appdir                                                                    # noqa: E402
appdir.DIR = os.path.join(A, "Bubbl")
import creator, prompter as P, prompter_text as T, zoomer                         # noqa: E402
CFG = {}; creator.load = P.load = lambda: dict(CFG); creator.save = P.save = lambda c: CFG.update(c); zoomer.bubble = lambda *a, **k: None; zoomer.panel = lambda *a, **k: None
results = []


def check(name, ok, extra=""):
    results.append(bool(ok)); print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"   {extra}"), flush=True)


class St:
    class args: dry_run = False; yes = False; quiet = True
    yes = True
    def __init__(self): self.said = []; self.asked = ""; self.asked_until = 0; self.acted = False
    def say(self, t, mood="heard"): self.said.append(t)
    def confirm(self, what): self.said.append("?" + what); return St.yes
    def roots(self): return [DOCS]


def ask(t): s = St(); got = creator.handle(s, t, t); return got, s.said
def until(ok, secs=3.0):
    end = time.monotonic() + secs
    while time.monotonic() < end and not ok(): time.sleep(.02)
    return bool(ok())


LINES = ["Hey everybody, welcome back to the channel. Today we are looking at a brand new printer.", "[hold up the box]", "Let's open it up and see what comes in the box. First you get the spool holder, then a small bag of tools.",
         "The first thing I noticed is how quiet it is. My old one sounded like a robot falling down the stairs.", "If you like this kind of thing, tell me in the comments what I should print first."]
def docx(path, lines):
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;"); W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>"); z.writestr("word/document.xml", f"<w:document {W}><w:body>" + "".join(f"<w:p><w:r><w:t xml:space='preserve'>{esc(x)}</w:t></w:r><w:del><w:r><w:delText>gone</w:delText></w:r></w:del></w:p>" for x in lines) + "</w:body></w:document>")
docx(os.path.join(DOCS, "Printer Review.docx"), LINES); open(os.path.join(DOCS, "Broken.docx"), "wb").write(b"not a zip at all"); docx(os.path.join(DOCS, "Empty.docx"), [""])

# ---- asking for it
CFG["creator_pull_up"] = "word"; check("someone who chose Word for this still gets Word", not ask("pull up the Word document printer review")[0]); CFG.pop("creator_pull_up")
St.yes = False; g = ask("pull up the Word document printer review"); check("the first time, it asks: prompter or Word", not g[0] and CFG.get("creator_pull_up") == "word" and g[1][:1] == ["?Put it in the prompter, to read from"], g); CFG.clear(); CFG["creator_ready"] = True
g = ask("hey, pull up this Word document, printer review"); check("a Word document by name, up in the prompter", g[0] and P.up() and "Printer Review" in g[1][-1], g)
f = P.FOLLOW_[0]; check("its words, without what was deleted in Word", "gone" not in P.SCRIPT["text"] and P.SCRIPT["text"].startswith("Hey everybody") and len(f.w) > 60)

# ---- reading it
said = lambda t: P.hear(t, True); said("hey everybody welcome back to the"); a = f.at; said("hey everybody welcome back to the channel today we are looking"); check("it follows as the words come", a == 6 and f.at == 11, (a, f.at))
said("so my cat just walked in and knocked over the tripod sorry about that"); check("off script: it waits", f.at == 11, f.at); said("today we are looking at a brand new printer"); said("let's open it up and see what comes in the box"); at = f.at; check("back on script, and the note in brackets is skipped", f.w[at] == "first" , f.w[at - 2:at + 2])
said("today we are looking at a brand new printer"); check("said again from further back: it goes back", f.at < at, f.at); said("the first thing I noticed is how quiet it is"); check("a part skipped: it jumps ahead", f.w[f.at:f.at + 2] == ["my", "old"], f.w[f.at:f.at + 2])
check("reading isn't taken for a request", P.in_script("my old one sounded like") and not P.in_script("cut that"))

# ---- moving it about
g = ask("put it on the other screen"); check("on the other screen", g[0] and (CFG.get("prompter_screen") == "Second" if TWO else "one screen" in g[1][-1]), (g, CFG)); g = ask("put the prompter on screen 3"); check("a screen that isn't there: says so", ("isn't one of them" if TWO else "one screen") in g[1][-1], g)
for t, k, want in (("make it bigger", "prompter_size", 56), ("mirror it", "prompter_mirror", True), ("make it scroll at 120 words a minute", "prompter_wpm", 120), ("faster", "prompter_wpm", 140), ("follow my voice", "prompter_follow", True)): ask(t); check(f"'{t}'", until(lambda: CFG.get(k) == want), CFG)
ask("back to the top"); check("'back to the top'", f.at == 0); ask("go to the part about the robot"); check("'go to the part about the robot'", f.w[f.at] == "robot", f.w[f.at]); at = f.at; ask("go back a bit"); check("'go back a bit', and following carries on from there", until(lambda: f.at < at), f.at)
ask("pause the prompter"); at = f.at; until(lambda: P.WINDOW.state.get("playing") is False); said("the first thing I noticed is how quiet it is"); check("paused: it stays put", f.at == at); ask("resume the prompter")
CFG["creator_keys"] = {"p_play": "f8"}; P.tick(); check("its own keys change while it is open", P.WINDOW.ask(op="ping")[0] and not P.WINDOW.trouble, P.WINDOW.trouble)

# ---- when it goes wrong
p = P.WINDOW.proc; P.WINDOW.tell(op="hang", **{"for": 6}); t = time.monotonic(); [said("let's open it up and see what comes in the box " + str(i)) for i in range(3000)]; took = time.monotonic() - t; check(f"its window hangs: 3000 lines heard in {took:.1f} s, nothing waits for it", took < 6)
t = time.monotonic(); g = ask("make it smaller"); check("asking a hung one: an answer within 5 s, and what to do", time.monotonic() - t < 5 and "isn't answering" in g[1][-1], g); t = time.monotonic(); ask("close the prompter"); check("closing a hung one: gone for sure", time.monotonic() - t < 8 and p.poll() is not None and not P.up(), p.poll())
g = ask("open the prompter"); check("opened again: the same script", P.up() and "Printer Review" in g[1][-1], g); P.WINDOW.proc.kill(); until(lambda: not P.up()); check("killed: noticed, and hearing carries on", not P.up() and P.hear("anything at all", True) is False and not creator.on_camera())
g = ask("put broken in the prompter"); check("a damaged document: says so", "won't open" in g[1][-1], g); g = ask("put empty in the prompter"); check("an empty one: says so", "no words" in g[1][-1], g)
g = ask("put quarterly taxes in the prompter"); w = P.waiting(); h = ask("printer review"); check("not found: says so, and the next thing said is taken as the name", "can't find" in g[1][-1] and w and P.up() and "Printer Review" in h[1][-1], (g, h))
P.WINDOW.stop(); long = os.path.join(DOCS, "Long.txt"); open(long, "w", encoding="utf-8").write("\n".join(" ".join(f"word{(i * 7 + j) % 900}" for j in range(12)) for i in range(4000))); t = time.monotonic(); g = ask("put long in the prompter"); took = time.monotonic() - t; f = P.FOLLOW_[0]; t = time.monotonic(); [f.hear(" ".join(f.w[i:i + 9])) for i in range(0, 4000, 10)]; each = (time.monotonic() - t) / 400 * 1000
check(f"a 48,000 word script: up in {took:.1f} s, {each:.0f} ms a line", P.up() and took < 8 and each < 40, g); P.WINDOW.stop(); check("and nothing left running", P.WINDOW.proc is None)
print(f"\n{sum(results)} of {len(results)} passed"); sys.stdout.flush(); os._exit(0 if all(results) else 1)

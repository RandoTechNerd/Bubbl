"""Bubbl shows its work: it goes to each file on the desktop, carries it and sets it down (tidy._Show, mag/carrier.py).
A throwaway desktop and a pretend one on the screen that, like a Mac's, shows changes late. Checks that showing it changes
nothing about the moves: the same safe rename, the exact way back, and a stop by mouse, click or voice in the middle of a carry.
Run: python tests/tidy_show_check.py"""
import argparse, contextlib, io, os, shutil, sys, tempfile, threading, time, types
os.environ["BUBBL_PLATFORM"] = "fake"; os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_show_"); os.environ.setdefault("FREEFALL_PORT", "47843"); os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [ROOT, os.path.dirname(ROOT)]; os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
BASE = tempfile.mkdtemp(prefix="bubbl_showdesk_"); P.home_folder = lambda kind: os.path.join(BASE, kind.title())
import freefall, tidy, zoomer
DESK = os.path.join(BASE, "Desktop"); IN = os.path.join(DESK, "Desktop cleanup"); os.makedirs(DESK); tidy.SPEED = 0.05
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)

sent = []; hook = {"f": None}
def carry(op, **w):
    if zoomer.presence <= 1 and op not in ("home", "clear", "seen"): return None
    sent.append((op, w, sorted(os.listdir(DESK)), sorted(os.listdir(IN)) if os.path.isdir(IN) else []))
    if hook["f"]: hook["f"](op, w)
    return {"ok": True}
for n in dir(zoomer):
    if not n.startswith("_") and callable(getattr(zoomer, n)): setattr(zoomer, n, lambda *a, **k: {"ok": True})
LENS = {"ok": True, "carry": None, "bubble_card": None}
zoomer.carry = carry; zoomer.ping = lambda: LENS

class Screen:
    """What the desktop shows, `late` seconds behind the disk. sort: it keeps itself in rows, so icons shift as others leave."""
    def __init__(s, late=0.0, sort=False, names=lambda n: n): s.late, s.sort, s.names, s.t, s.mem, s.shown, s.wait = late, sort, names, 0, {}, [], 0
    def spot(s, i): return (1858 - 124 * (i // 8), 70 + 111 * (i % 8))
    def __call__(s):
        if s.wait: time.sleep(s.wait)
        if time.monotonic() - s.t >= s.late or not s.shown:
            s.t = time.monotonic(); have = sorted(n for n in os.listdir(DESK) if not n.startswith("."))
            if s.sort: at = {n: s.spot(i) for i, n in enumerate(have)}
            else:
                for n in have: s.mem.setdefault(n, next(s.spot(i) for i in range(400) if s.spot(i) not in s.mem.values()))
                at = s.mem
            s.shown = [(s.names(n), (at[n][0] - 32, at[n][1] - 32, at[n][0] + 32, at[n][1] + 32)) for n in have]
        return list(s.shown)
    def at(s, n): return next((r for k, r in s.shown if k == n), None)

class Listener:
    def __init__(self): self.stop = threading.Event(); self.busy = threading.Event()
def steerer():
    s = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None, brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
    s.said = []; s.say = lambda t, mood="heard": s.said.append(t); s.user_busy = lambda: False; s.listener = Listener(); return s
def ask(s, words):
    s.said.clear(); sent.clear(); s.yielded = False; s.listener.stop.clear(); P.cursor = (500, 500); P.held.clear(); P.sent.clear(); s.out = io.StringIO()
    with contextlib.redirect_stdout(s.out): s.handle(words)
    return " ".join(s.said)
def rest():
    """Until the looking has ended."""
    e = tidy._eyes
    for _ in range(300):
        if e is None or not e.is_alive(): return True
        if not e.due: e.end = 0
        time.sleep(0.02)
    return False
def fresh(files, inside=(), **k):
    hook["f"] = None
    if tidy._eyes is not None: tidy._eyes.end = 0; tidy._eyes.join(3)
    tidy._eyes = None
    shutil.rmtree(DESK); os.makedirs(DESK); P.reset(empty=True); shutil.rmtree(tidy.DIR, ignore_errors=True); zoomer.presence = 2
    for d, names in ((DESK, files), (IN, inside)):
        for n in names: os.makedirs(d, exist_ok=True); open(os.path.join(d, n), "w").write(n * 3)
    P.icons_seen = Screen(**k); P.slow_desktop = False; P.wall = None; return P.icons_seen
def look(): return {os.path.relpath(os.path.join(r, f), DESK): open(os.path.join(r, f)).read() for r, _, fs in os.walk(DESK) for f in fs}
ops = lambda *w: [x for x in sent if x[0] in w]
FILES = [f"Shot {i}.png" for i in range(1, 10)] + ["Taxes.pdf", "movie.mov"]

# ------------------------------------------------------------------ every file, there and back
for name in ("fake", "mac", "win"):
    P.name = name
    sc = fresh(FILES, late=0.12); before = look(); s = steerer(); said = ask(s, "clean up my desktop and put everything into a folder")
    took, put = ops("take"), ops("set")
    check(f"{name}: into the folder: each file is gone to, taken and set down, in turn", [w["name"] for _, w, _, _ in took] == [w["name"] for _, w, _, _ in put] and sorted(w["name"] for _, w, _, _ in took) == sorted(FILES), (len(took), said, s.out.getvalue()[-300:]))
    check(f"{name}: it goes to where the file's icon is", all(sc.mem[w["name"]][0] - 32 == w["at"][0] and sc.mem[w["name"]][1] - 32 == w["at"][1] for _, w, _, _ in took))
    check(f"{name}: the file has really moved by the time it is shown leaving", all(w["name"] in inside and w["name"] not in desk for _, w, desk, inside in took))
    check(f"{name}: it is set down in the folder", all(w["into"] and w["at"][0] == sc.mem["Desktop cleanup"][0] - 32 for _, w, _, _ in put))
    check(f"{name}: said as before, and the pointer was never touched", "11 things" in said and P.cursor == (500, 500) and not P.sent, said)
    rest(); check(f"{name}: the lens hears when the desktop has caught up, once for each", sorted(w["name"] for _, w, _, _ in ops("seen")) == sorted(FILES), ops("seen"))
    said = ask(s, "take it all back out"); took, put = ops("take"), ops("set")
    check(f"{name}: back out: taken from the folder, set down where each lay before", len(took) == 11 and all(tuple(w["at"][:2]) == (sc.mem[w["name"]][0] - 32, sc.mem[w["name"]][1] - 32) and not w["into"] for _, w, _, _ in put), said)
    check(f"{name}: a file is still in the folder until it is set down", all(w["name"] in inside for _, w, _, inside in took) and all(w["name"] in desk for _, w, desk, _ in put))
    check(f"{name}: the desktop is exactly as it was", look() == before and "11 things" in said, said)
P.name = "fake"

# ------------------------------------------------------------------ out of a folder somebody else filled, then back in (the video)
sc = fresh(["mine.txt"], inside=FILES, late=0.2); before = look(); s = steerer(); said = ask(s, "bring everything out of the desktop cleanup folder, then put it back in")
check("out and back in again: all shown, nothing changed", look() == before and len(ops("take")) == 22 and len(ops("set")) == 22 and "all 11 are back" in said, (len(ops("take")), said))
outs = [tuple(w["at"]) for _, w, _, _ in ops("set") if not w["into"]]
check("with no place remembered, each is set down in a free place on the screen, never half over another", len(set(outs)) >= 9 and all(0 <= r[0] and r[2] <= 1920 and 0 <= r[1] and r[3] <= 1040 for r in outs) and not any(tidy._near(a, b) for i, a in enumerate(outs) for b in outs[:i] if b != a), outs)

# ------------------------------------------------------------------ stopping, at every point of a carry
for way in ("in", "out"):
    for how in ("mouse", "click", "voice"):
        for when in ("go", "take", "set"):
            fresh(FILES, late=0.05) if way == "in" else fresh([], inside=FILES, late=0.05); before = look(); s = steerer(); seen = [0]
            def stop(op, w):
                if op != when: return
                seen[0] += 1
                if seen[0] == 5:
                    if how == "mouse": P.cursor = (560, 500)
                    elif how == "click": P.held.add(1)
                    else: s.listener.stop.set()
            hook["f"] = stop; said = ask(s, "clean up my desktop" if way == "in" else "bring everything out of the desktop cleanup folder"); hook["f"] = None
            moved = len(os.listdir(IN)) if way == "in" else len(os.listdir(DESK)) - 1; n = len(ops(when))
            fine = f"{moved} of 11" in said and 0 < moved < 11 and n == 5 and sent[-1][0] in ("home", "seen") and s.yielded == (how != "voice")
            ask(s, "take it all back out" if way == "in" else "put it all back in")
            check(f"stopped by {how} at \"{when}\" on the way {way}: at once, the count is right, the bubble goes home, and the way back is exact", fine and look() == before, (said, moved, n, sorted(look()) == sorted(before)))
sc = fresh(FILES, late=0.05); s = steerer(); before = look(); hook["f"] = lambda op, w: op == "take" and len(ops("take")) == 4 and setattr(P, "cursor", (900, 900)); ask(s, "clean up my desktop"); hook["f"] = None
said = ask(s, "finish the rest"); check("finish the rest: carried too", len(os.listdir(IN)) == 11 and len(ops("take")) == 7, (said, len(ops("take"))))

# ------------------------------------------------------------------ when things are not so simple
sc = fresh(["a.png", "b.png", "c.png"], late=0); s = steerer(); real = P.move_item
def locked(src, dst):
    if os.path.basename(src) == "b.png": raise PermissionError(13, "Permission denied")
    return real(src, dst)
P.move_item = locked; said = ask(s, "clean up my desktop"); check("a file that is locked: never shown as moved, and it says so", [w["name"] for _, w, _, _ in ops("take")] == ["a.png", "c.png"] and len(ops("no")) == 1 and "b.png" in said, said)
P.move_item = real; ask(s, "take it all back out"); ask(s, "clean up my desktop"); P.move_item = locked; said = ask(s, "take it all back out"); P.move_item = real
b = [w for _, w, _, _ in ops("set") if w["name"] == "b.png"]; check("locked on the way out: it is carried back into the folder", len(b) == 1 and b[0]["into"] and os.path.exists(os.path.join(IN, "b.png")), said)
sc = fresh(["a.png"], inside=["a.png"], late=0); before = look(); s = steerer(); said = ask(s, "put everything on my desktop into the desktop cleanup folder"); check("a name that is taken: carried, and both kept", "kept both" in said and len(os.listdir(IN)) == 2 and len(ops("take")) == 1, said)
sc = fresh(FILES, late=0, sort=True); s = steerer(); said = ask(s, "clean up my desktop"); check("a desktop that keeps itself sorted: each is found where it is by then", len(ops("take")) == 11 and "11 things" in said and len({tuple(w["at"]) for _, w, _, _ in ops("take")}) < 11, said)
sc = fresh(FILES + ["notes: one.txt"], late=0, names=lambda n: n.replace(":", "/") if ":" in n else os.path.splitext(n)[0]); s = steerer(); ask(s, "clean up my desktop"); check("names shown without their ending, or with a Mac's slash, are still found", len(ops("take")) == 12, len(ops("take")))
sc = fresh(["a.png", "a.mov"], late=0); check("the whole name counts before a hidden ending does", (tidy._same("a.mov", "a.mov"), tidy._same("a", "a.mov"), tidy._same("b", "a.mov"), tidy._same("", ".mov")) == (2, 1, 0, 0))

# not shown at all: as before, only the count
for why, setup in (("the icons can't be read", lambda: setattr(P, "icons_seen", None)), ("Bubbl is kept quiet", lambda: setattr(zoomer, "presence", 1)), ("an older lens that can't", lambda: LENS.pop("carry")),
                   ("no lens at all", lambda: setattr(zoomer, "ping", lambda: None))):
    keep = zoomer.ping; fresh(FILES); before = look(); setup(); s = steerer(); said = ask(s, "clean up my desktop"); shown = [x for x in sent if x[0] != "home"]
    ask(s, "take it all back out"); check(f"{why}: the files move as before, with the count alone", "11 things" in said and not shown and look() == before, (said, shown[:2])); LENS["carry"] = None; zoomer.ping = keep
sc = fresh(FILES, late=0); sc.wait = 1.0; s = steerer(); hook["f"] = lambda op, w: op == "take" and s.listener.stop.set(); t0 = time.monotonic(); done = [0]
def quick(): ask(s, "clean up my desktop"); done[0] = time.monotonic()
tidy.SPEED = 1.0; th = threading.Thread(target=quick); th.start()
for _ in range(600):
    if s.listener.stop.is_set(): break
    time.sleep(0.02)
t1 = time.monotonic(); th.join(5); check("a desktop that takes a second to answer never holds up a stop", s.listener.stop.is_set() and done[0] - t1 < 0.3, done[0] - t1); tidy.SPEED = 0.05

# ------------------------------------------------------------------ the bare desktop laid over an icon whose file has gone
from PIL import Image
paper = Image.new("RGB", (1920, 1040)); paper.putdata([((x * 7) % 251, (y * 3) % 241, 90) for y in range(1040) for x in range(1920)])
def grab(box=None, all_screens=True): return paper.crop(box) if box else paper
P.screen_grab = grab; P.monitor_rect = lambda m: (0, 0, 1920, 1040)
def with_wall(files=FILES, wall=lambda r: paper.crop(r), **k):
    got = fresh(files, late=0.3, **k); P.slow_desktop = True; P.wall = wall; return got
with_wall(); s = steerer(); opened = []; hook["f"] = lambda op, w: op == "open" and opened.append(os.path.exists(w["wall"])); ask(s, "clean up my desktop"); hook["f"] = None
check("a slow desktop: the bare desktop is laid over each icon that has gone", opened == [True] and sum(bool(w.get("patch")) for _, w, _, _ in ops("take")) == 11, (opened, [w.get("patch") for _, w, _, _ in ops("take")]))
check("...and the picture of it is not left lying about", not os.path.exists(os.path.join(tidy.DIR, "backdrop.png")) and tidy._clean is None)
with_wall(wall=lambda r: Image.new("RGB", (r[2] - r[0], r[3] - r[1]), "white")); s = steerer(); ask(s, "clean up my desktop"); check("a picture that isn't this desktop's is not used", not any(w.get("patch") for _, w, _, _ in ops("take")) and len(ops("take")) == 11)
with_wall(); s = steerer(); P.add_window("Letter", (1500, 0, 1920, 1040), pid=9); ask(s, "clean up my desktop"); check("nothing is laid over a window that lies on top of the icons", not any(w.get("patch") for _, w, _, _ in ops("take")) and len(ops("take")) == 11)
sc = with_wall(["a.png", "b.png"]); sc.mem = {"a.png": (1858, 84), "Desktop cleanup": (1858, 70), "b.png": (1858, 400)}; s = steerer(); ask(s, "clean up my desktop")
check("nor over the folder, when a file lies on top of it", [bool(w.get("patch")) for _, w, _, _ in ops("take")] == [False, True], [w.get("patch") for _, w, _, _ in ops("take")])
fresh([], inside=FILES, late=0.3); P.slow_desktop = True; s = steerer(); ask(s, "bring everything out of the desktop cleanup folder, then put it back in")
check("where the wallpaper can't be photographed, the screen from before they came out serves", sum(bool(w.get("patch")) for _, w, _, _ in ops("take")) == 11 and len(ops("open")) == 1, sum(bool(w.get("patch")) for _, w, _, _ in ops("take")))
P.slow_desktop = False

# ------------------------------------------------------------------ how long it takes
def lasts(n, pace):
    first, least, share, never = tidy.CARRY[pace]; least = min(least, max(never, share / n)); return sum(least + (first - least) * 0.8 ** max(0, i - 1) for i in range(n))
check("27 files: about 20 seconds each way, slower when asked, and quicker", 17 < lasts(27, "normal") < 24 and 30 < lasts(27, "slow") < 42 and lasts(27, "fast") < 11, [round(lasts(27, p), 1) for p in tidy.CARRY])
check("300 files do not take all day", lasts(300, "normal") < 60, lasts(300, "normal"))

# ------------------------------------------------------------------ the drawing itself
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QGuiApplication, QImage
app = QApplication.instance() or QApplication([])
from mag.carrier import Carrier
import mag.carrier as mc
class Home:
    k = 2.0; bridging = False; told = []
    def socket_global(self): return QPointF(400, 500)
    def set_traveller(self, p, r): self.told.append(p)
    def raise_(self): pass
own = types.SimpleNamespace(home=Home(), _screen_for_phys=lambda x, y: None); c = Carrier(own); scr = QGuiApplication.primaryScreen().availableGeometry()
def play(secs, each=None):
    end = time.monotonic() + secs
    while time.monotonic() < end: app.processEvents(); each and each(); time.sleep(0.004)
pic = os.path.join(BASE, "p.png"); im = QImage(300, 200, QImage.Format.Format_RGB32); im.fill(Qt.GlobalColor.red); im.save(pic); note = os.path.join(BASE, "n.docx"); open(note, "w").write("x")
f = c.windowFlags(); check("it is click-through, and never takes the keyboard", bool(f & Qt.WindowType.WindowTransparentForInput) and c.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
out_of = []; corner = [scr.right() - 40, scr.top() - 10, scr.right() + 24, scr.top() + 54]
def inside():
    if c.pos_ is not None and c._leg and c._leg["b"].x() > 450 and time.monotonic() - c._leg["t"] > c._leg["secs"] * 0.3:
        r = c._radius()
        if c.pos_.x() + r > scr.right() + 1 or c.pos_.y() - r < scr.top(): out_of.append((c.pos_.x(), c.pos_.y(), r))
c.handle({"op": "go", "to": corner, "secs": 0.25}); play(0.45, inside)
check("near a corner no part of it leaves the screen, the top above all", not out_of and c.pos_.y() - c._radius() >= scr.top(), out_of[:3])
c.handle({"op": "take", "path": pic, "name": "p.png", "at": corner}); play(0.3); check("it holds the file", c.state()["holds"] == "p.png" and pic in c._pics)
c.handle({"op": "go", "to": [100, 100, 164, 164], "secs": 0.2}); play(0.3); c.handle({"op": "set", "at": [100, 100, 164, 164], "name": "p.png", "into": False}); play(0.4)
shot = c.grab().toImage(); check("set down, its picture stays there until the desktop shows the file", c.state()["down"] == ["p.png"] and shot.pixelColor(132, 132).red() > 200 and c.state()["holds"] == "", c.state())
c.handle({"op": "seen", "name": "p.png", "at": [140, 100, 204, 164]}); play(0.8); check("...and goes once it does, sliding to its true place first", c.state()["down"] == [], c.state())
wallp = os.path.join(BASE, "w.png"); im = QImage(scr.width(), scr.height(), QImage.Format.Format_RGB32); im.fill(Qt.GlobalColor.blue); im.save(wallp)
c.handle({"op": "open", "wall": wallp, "at": [0, 0, scr.width(), scr.height()]}); c.handle({"op": "go", "to": [300, 300, 364, 364], "secs": 0.1}); play(0.2)
c.handle({"op": "take", "path": note, "name": "n.docx", "at": [300, 300, 364, 364], "patch": [272, 295, 392, 406]}); c.handle({"op": "go", "to": [100, 100, 164, 164], "secs": 0.1}); play(0.5)
check("the bare desktop lies over the icon that has gone", c.state()["patches"] == ["n.docx"] and c.grab().toImage().pixelColor(330, 330).blue() > 200)
c.handle({"op": "seen", "name": "n.docx"}); play(0.3); check("...until the desktop has caught up", c.state()["patches"] == [])
c.handle({"op": "set", "at": [100, 100, 164, 164], "name": "n.docx", "into": True}); c.handle({"op": "home"}); play(1.4); check("home: it goes back, and nothing is left on the screen", not c.isVisible() and c.pos_ is None and own.home.told[-1] is None, c.state())
mc.QUIET = 0.4; mc.KEEP = 0.9; c.handle({"op": "go", "to": [300, 300, 364, 364], "secs": 0.1}); play(0.2); c.handle({"op": "take", "path": note, "name": "n.docx", "at": [300, 300, 364, 364], "patch": [272, 295, 392, 406]}); play(0.1); c.handle({"op": "set", "at": [300, 300, 364, 364], "name": "n.docx", "into": False})
play(2.2); check("Bubbl killed in the middle: it all clears itself away", not c.isVisible(), c.state()); mc.QUIET = 6.0; mc.KEEP = 7.0
c.handle({"op": "seen", "name": "nobody"}); check("late news about something that has gone brings nothing back", not c.isVisible())
c.handle({"op": "set", "at": [1, 1, 9, 9], "name": "x"}); check("told to set down what it isn't holding, it does nothing", c.handle({"op": "dance"})["ok"] is False and not c._down)
c.handle({"op": "take", "path": os.path.join(BASE, "never.xyz"), "name": "never.xyz", "at": [300, 300, 364, 364]}); c.handle({"op": "go", "to": [300, 300, 364, 364], "secs": 0.1}); play(0.3); check("a file it can't read still has a picture: a plain sheet", c.isVisible()); c.clear()

# ------------------------------------------------------------------ the parts for a Mac, as far as they go without one
import importlib.util
spec = importlib.util.spec_from_file_location("mac_desktop", os.path.join(ROOT, "platforms", "mac", "desktop.py")); md = importlib.util.module_from_spec(spec); spec.loader.exec_module(md)
check("the picture's part of an icon's box: the picture alone, or with its name under it", md.picture_part(100, 50, 164, 114) == (100, 50, 164, 114) and md.picture_part(100, 50, 164, 150) == (100, 50, 164, 114) and md.picture_part(80, 50, 200, 150) == (108, 50, 172, 114), (md.picture_part(100, 50, 164, 150), md.picture_part(80, 50, 200, 150)))
class El:
    def __init__(s, role, name="", box=None, kids=(), url=None): s.a = {"AXRole": role, "AXTitle": name or None, "AXFilename": None, "AXDescription": None, "AXURL": url, "AXPosition": box, "AXSize": box, "AXChildren": list(kids)}
class Url:
    def __init__(s, n): s.n = n
    def lastPathComponent(s): return s.n
finder = El("AXApplication", kids=[El("AXWindow", "Downloads", (0, 0, 900, 600), [El("AXImage", "not on the desktop.png", (10, 10, 74, 74))]), El("AXMenuBar", kids=[El("AXMenuBarItem", "File", (0, 0, 40, 22))]),
                                   El("AXScrollArea", "", (0, 0, 1920, 1080), [El("AXGroup", "desktop", (0, 0, 1920, 1080), [El("AXImage", "Desktop cleanup", (1826, 38, 1890, 102)), El("AXImage", "Shot", (1826, 149, 1890, 213), url=Url("Shot 1.png")), El("AXStaticText", "Shot", (1800, 215, 1916, 240))])])])
AX = types.ModuleType("ApplicationServices"); AX.kAXValueAXErrorType = 5; AX.AXValueGetType = lambda v: 0; AX.AXUIElementCreateApplication = lambda p: finder; AX.AXUIElementSetMessagingTimeout = lambda e, t: 0
AX.AXUIElementCopyAttributeValue = lambda e, n, _: (0, e.a.get(n)); AX.AXUIElementCopyMultipleAttributeValues = lambda e, names, o, _: (0, [e.a.get(n) for n in names])
kit = types.ModuleType("AppKit"); kit.NSRunningApplication = types.SimpleNamespace(runningApplicationsWithBundleIdentifier_=lambda b: [types.SimpleNamespace(processIdentifier=lambda: 1)] if b == "com.apple.finder" else [])
axm = types.ModuleType("platforms.mac.ax"); axm._rect = lambda a: a["AXPosition"]; mac = types.ModuleType("platforms.mac"); mac.ax = axm; mac.__path__ = []
old = {k: sys.modules.get(k) for k in ("ApplicationServices", "AppKit", "platforms.mac", "platforms.mac.ax")}; sys.modules.update({"ApplicationServices": AX, "AppKit": kit, "platforms.mac": mac, "platforms.mac.ax": axm}); got = md.icons()
for k, v in old.items(): sys.modules.pop(k) if v is None else sys.modules.__setitem__(k, v)
check("a Finder made of stand-ins: only what is on the desktop, by its full name", got == [("Desktop cleanup", (1826, 38, 1890, 102)), ("Shot 1.png", (1826, 149, 1890, 213))], got)

shutil.rmtree(BASE, ignore_errors=True); shutil.rmtree(os.environ["APPDATA"], ignore_errors=True)
print(f"\n{'all passed' if not bad else 'FAILED: ' + '; '.join(bad)}"); sys.stdout.flush(); os._exit(1 if bad else 0)

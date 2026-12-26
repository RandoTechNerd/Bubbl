"""BREPcode models in the bubble, off screen: held and turned with the mouse, changed by voice, kept and pulled back up,
restyled with the Shine materials, and never stuck: a build that hangs, no Node, no BREPcode folder, a broken saved model,
the model closed mid-drag or mid-build. Needs no BREPcode here (a stand-in builds boxes); with a BREPcode source folder
(BREPCODE_SRC, or beside Bubbl) and Node it also builds real models. (2026-12-21: "make the model right in the Bubbl
environment, show it, and even rotate it" ... "make sure it doesn't get stuck anywhere".)

Run: python tests\\brep_bubble_check.py [OUTDIR]       pictures of the materials and the bubble go to OUTDIR
"""
import json, math, os, shutil, sys, tempfile, threading, time, types
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_brep_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["FREEFALL_PORT"] = "47923"
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
if sys.platform == "win32": os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np
import brepbubble as B, brepedit as E, brepshelf as S, brepshine as L
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QWheelEvent
app = QApplication(sys.argv[:1]); fails = []; n_checks = [0]
B.DIR = os.path.join(OUT, "appdata", "Bubbl"); B.CACHE = os.path.join(B.DIR, "brep"); shutil.rmtree(B.CACHE, ignore_errors=True); os.makedirs(B.CACHE, exist_ok=True)      # its own folder on every platform


def check(name, ok, extra=""):
    n_checks[0] += 1; print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else "")); ok or fails.append(name)


# ---------------------------------------------------------------- a stand-in for BREPcode: Python in Node's place, building boxes
STUB = os.path.join(OUT, "stub_build.py")
with open(STUB, "w", encoding="utf-8") as f:
    f.write(r'''
import json, os, re, sys, time
root, what, *rest = sys.argv[1:]; mode = os.environ.get("STUB", "")
if mode == "hang": time.sleep(120)
if mode == "slow": time.sleep(3)
if mode == "noise": print("not json at all"); print("x" * 200000, file=sys.stderr); sys.exit(3)
if mode == "silent": sys.exit(0)
if mode == "flood": sys.stderr.write("warning\n" * 200000)
out = rest[1]; src = open(rest[0], encoding="utf-8").read() if what == "code" else "const width = 40;   // [10:100] box width, mm\nconst height = 20;   // [5:60] box height, mm\nreturn cube([width, 30, height]);\n"
if "BROKEN" in src: print(json.dumps({"ok": False, "error": "BROKEN is not defined"})); sys.exit(0)
num = lambda n, d: float((re.search(r"const " + n + r" = ([\d.]+)", src) or [0, d])[1])
k = 1.0
for s in re.findall(r"return scale\(([\d.]+),", src): k *= float(s)
x, y, z = num("width", 40) * k, 30.0 * k, num("height", 20) * k; v = [(a, b, c) for a in (0, x) for b in (0, y) for c in (0, z)]
q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]; t = [f for a, b, c, d in q for f in ((a, b, c), (a, c, d))]
with open(out, "w") as f:
    f.write("solid model\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join("vertex %g %g %g\n" % v[i] for i in tri) + "endloop\nendfacet\n" for tri in t) + "endsolid model\n")
if what == "family": open(out[:-4] + ".js", "w").write(src)
print(json.dumps({"ok": True, "ms": 1, "triangles": 12, "size": [x, y, z], "params": [], "title": "Box", "dials": [{"name": "width", "label": "box width", "say": ["wide"], "more": ["wider"], "less": ["narrower"]}, {"name": "height", "label": "box height", "say": ["tall"], "more": ["taller"], "less": ["shorter"]}] if what == "family" else []}))
''')
real = (B.source_root, B.node, B.BUILD, dict(B._fence))


def stub(on=True, mode=""):
    os.environ["STUB"] = mode
    if on: B.source_root, B.node, B.BUILD = (lambda: OUT), (lambda: sys.executable), STUB; B._fence.clear(); B._fence["flags"] = ""
    else: B.source_root, B.node, B.BUILD = real[:3]; B._fence.clear()


class Lens:
    """Stands in for freefall/zoomer.py: messages go straight to a Spotlight here, no lens process and no port."""
    def __init__(self, spot): self.spot = spot; self.sent = []; self.words = []
    def _send(self, msg, timeout=0.3):
        self.sent.append(msg)
        if msg.get("cmd") != "model": return {"ok": True}
        if msg.get("turn"): return {"ok": self.spot.turn(msg)}
        self.spot.show_model(app.primaryScreen(), dict(json.loads(json.dumps(msg))), msg["ttl"]); return {"ok": True}
    def ping(self): on = self.spot.active() and self.spot._is_mesh(); return {"ok": True, "showing": "model" if on else "", "model": {"id": self.spot._model.get("id"), **self.spot.table.state()} if on else None}
    def showing(self): return self.ping()["showing"]
    def spot_clear(self): self.spot.clear()
    def bubble(self, text="", *a, **k): self.words.append(text)


from mag.overlays import Spotlight
from mag import shine, turntable
spot = Spotlight(); lens = Lens(spot); said = []
st = types.SimpleNamespace(args=types.SimpleNamespace(dry_run=False), last_brep=None, listener=types.SimpleNamespace(stop=threading.Event()), acted=False, say=lambda w, *a, **k: said.append(w))


def pump(sec=0.3, until=None):
    t = time.time(); worst = 0.0; last = t
    while time.time() - t < sec and not (until and until()):
        app.processEvents(); spot.grab() if spot.isVisible() else None; now = time.time(); worst = max(worst, now - last); last = now; time.sleep(0.004)
    return worst


def ask(words, write=None):
    """A request, as freefall.py routes it: the model on screen first, then the catalogue. (answered here?, what was said)"""
    said.clear(); print_ = sys.stdout; sys.stdout = open(os.devnull, "w", encoding="utf-8")
    try: mine = B.quick(st, words, words, lens, write=write) or B.handle(st, words, words, lens)
    finally: sys.stdout.close(); sys.stdout = print_
    return mine, " ".join(said)


def mouse(kind, x, y, buttons=Qt.MouseButton.LeftButton):
    t = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove, "release": QEvent.Type.MouseButtonRelease, "double": QEvent.Type.MouseButtonDblClick}[kind]; p = QPointF(x, y)
    app.sendEvent(spot.pad, QMouseEvent(t, p, QPointF(spot.pad.mapToGlobal(QPoint(0, 0))) + p, Qt.MouseButton.NoButton if kind == "move" else Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton if kind == "release" else buttons, Qt.KeyboardModifier.NoModifier))


# ---------------------------------------------------------------- held in the hand
stub(); B._cat = [{"id": "box", "category": "test", "title": "Plain box", "names": ["plain box"], "examples": []}]
mine, w = ask("make me a plain box")
check("a model is built and goes up in the bubble", mine and lens.showing() == "model" and "Plain box" in w, w)
pump(2.0, until=lambda: spot.artist.image is not None); check("it is drawn", spot.artist.image is not None, spot.artist.error)
check("it turns by itself at first", spot.table.spin); y0 = spot.table.yaw; pump(0.3); check("and really moves", abs(spot.table.yaw - y0) > 2)
pad = spot.pad; mid = pad.width() / 2; check("the pad is over the model, round, and only there", pad.isVisible() and pad.width() < spot._box.width() and not pad.mask().contains(QPoint(3, 3)) and pad.mask().contains(QPoint(int(mid), int(mid))))
check("the card itself still lets the mouse through", bool(spot.windowFlags() & Qt.WindowType.WindowTransparentForInput) and not pad.windowFlags() & Qt.WindowType.WindowTransparentForInput)
mouse("press", mid, mid); y0 = spot.table.yaw; pump(0.25); check("held: the automatic turning stops", spot.table.held and not spot.table.spin and spot.table.yaw == y0)
for i in range(10): mouse("move", mid + 5 * (i + 1), mid); time.sleep(0.01)
check("dragged right: its near side comes right", 15 < (spot.table.yaw - y0) % 360 < 40, f"{y0} -> {spot.table.yaw}")
time.sleep(0.15); mouse("release", mid + 50, mid); y1 = spot.table.yaw; pump(0.3); check("let go after a pause: it stays where it was put", spot.table.yaw == y1 and not spot.table.held)
mouse("press", mid, mid)
for i in range(6): mouse("move", mid + 14 * (i + 1), mid); time.sleep(0.008)
mouse("release", mid + 84, mid); y1 = spot.table.yaw; pump(0.3); moved = abs(spot.table.yaw - y1); pump(3.5, until=lambda: not spot.table.moving()); check("let go mid-swing: it coasts, and comes to rest", moved > 1 and not spot.table.moving(), f"{moved:.1f}")
z = spot.table.zoom; app.sendEvent(pad, QWheelEvent(QPointF(mid, mid), QPointF(pad.mapToGlobal(QPoint(int(mid), int(mid)))), QPoint(0, 0), QPoint(0, 240), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)); check("the wheel zooms", spot.table.zoom > z * 1.2)
mouse("press", mid, mid); mouse("release", mid, mid); mouse("double", mid, mid); check("a double-click sets it turning again", spot.table.spin and not spot.table.held)
mouse("press", mid, mid); spot._until = time.monotonic() - 1; pump(0.4); check("it never fades out while it is held", spot.active()); mouse("release", mid, mid)
mouse("press", mid, mid); spot.clear(); pump(0.5); check("closed mid-drag: gone, the pad with it, and nothing left held", not spot.active() and not pad.isVisible() and not spot.table.held)
ask("bring back the plain box"); pump(0.3); check("the X closes it", spot.closer is not None and (spot._close_frame(), pump(0.5), not spot.active() and not pad.isVisible())[2])

# ---------------------------------------------------------------- by voice
t = turntable.Turntable()
for v, axis, sign in (("front", 1, -1), ("back", 1, 1), ("left", 0, -1), ("right", 0, 1), ("top", 2, 1), ("bottom", 2, -1)):
    t.go(v); t.yaw, t.pitch, t.zoom = t.goal; p = [0, 0, 0]; p[axis] = sign; check(f"the {v} view faces the viewer", (t.matrix() @ np.array(p))[2] > 0.999)
for words, want in (("turn it left", "yaw"), ("rotate it 90 degrees to the right", 90.0), ("flip it over", "pitch"), ("show me the back", "back"), ("let me see the bottom", "bottom"), ("turn it around", 180.0), ("spin it", True), ("stop spinning", False), ("zoom in", "zoom"), ("bring it closer", "zoom"), ("turn it a little to the left", -20.0)):
    got = E.turn_said(words); check(f"heard: {words}", bool(got) and (want in got or want in got.values()), str(got))
for words in ("turn off the lights", "turn the volume up", "go back", "show me the weather", "turn on dark mode", "zoom", "rotate the picture"): check(f"not the model's: {words}", E.turn_said(words) is None, str(E.turn_said(words)))
check("with nothing up, 'turn it left' and 'undo' and 'make it wider' belong to the rest of Bubbl", not any(B.quick(st, w, w, lens) for w in ("turn it left", "undo", "make it wider", "make it red", "close it", "zoom in")))
ask("bring back the plain box"); pump(0.2); spot.table.spin = False; y0 = spot.table.yaw; mine, _ = ask("turn it left"); pump(1.5, until=lambda: spot.table.goal is None); check("said and done: turned left 45", mine and abs((spot.table.yaw - y0) % 360 - 315) < 2, f"{y0} -> {spot.table.yaw}")

# ---------------------------------------------------------------- changed, undone, kept
yaw = spot.table.yaw; mine, w = ask("make it 60 mm wide"); m = S.everything()[0]
check("a size by voice, with no AI", mine and m["size"][0] == 60 and "60" in w, w); check("changed, it still faces the way it was turned", spot.table.yaw == yaw)
mine, w = ask("make it taller"); m = S.everything()[0]; check("taller finds the height", m["size"][2] == 24, str(m["size"]))
mine, w = ask("make it 500 wide"); check("past what the design allows: goes as far as it can, and says so", "as far as" in w and S.everything()[0]["size"][0] == 100, w)
mine, w = ask("make it twice as big"); check("the whole thing twice the size", S.everything()[0]["size"] == [200, 60, 48], str(S.everything()[0]["size"]))
mine, w = ask("make it 150 mm wide"); check("then a size means millimeters as it is now", S.everything()[0]["size"][0] == 150, str(S.everything()[0]["size"]))
for _ in range(5): mine, w = ask("undo")
check("undo, step by step, back to the start", mine and S.everything()[0]["size"] == [40, 30, 20] and not S.everything()[0]["changes"], str(S.everything()[0]["size"])); check("and says when there is nothing left", "nothing to undo" in ask("undo")[1])
ask("make it wider"); ask("make it taller"); ask("go back to the original"); check("straight back to the original", S.everything()[0]["size"] == [40, 30, 20])
code = "const width = 40;   // [10:100] box width, mm\nreturn cube([width, 30, 20]);"; box = ((0, 0, 0), (40, 30, 20))
h = E.simple_add("add a 6 mm hole through the front", code, box); check("a hole, with no AI", bool(h) and "r: 3" in h["code"] and "rotate([90" in h["code"], str(h)); check("a hole wider than the model is refused in words", "say" in E.simple_add("add a 40 mm hole", code, box))
check("a base, with no AI", "union(" in (E.simple_add("put it on a round base", code, box) or E.simple_add("add a round base", code, box) or {}).get("code", ""))
check("its sizes are still found after that", E.pick("width", h["code"])["name"] == "width" and "const width = 55;" in E.set_dial(h["code"], "width", 55))
for words, want in (("add a handle", True), ("round the edges", True), ("make the walls thicker near the bottom", True), ("put a slot in the side", True), ("add milk to my shopping list", False), ("make me a coat hook", False), ("move the window left", False), ("add that to my calendar", False), ("take a screenshot", False), ("write an email to Sam", False), ("give me directions home", False), ("change the volume", False), ("make a picture of a cat", False)):
    check(f"{'a change for the AI' if want else 'not a change to the model'}: {words}", E.needs_ai(words) == want)
seen = []; mine, w = ask("add a handle", write=lambda: (lambda wanted, err, prev: (seen.append((wanted, err)), "BROKEN" if len(seen) == 1 else "const width = 70;   // [10:100] w, mm\nreturn cube([width, 30, 20]);")[1]))
check("an AI change: gets the code as it is, one repair, then shows", mine and len(seen) == 2 and "const width = 40" in seen[0][0] and "BROKEN" in seen[1][1] and S.everything()[0]["size"][0] == 70, w)
mine, w = ask("add a lid", write=lambda: (lambda *a: "BROKEN")); check("a change that never builds leaves it as it was", "as it was" in w and S.everything()[0]["size"][0] == 70, w)
mine, w = ask("add a lid", write=lambda: None); check("with no AI it says so, and what it can do", mine and "needs an AI" in w)

# ---------------------------------------------------------------- the look
ask("make it red"); m = S.everything()[0]; check("a color", m["mat"]["color"] == list(L.COLOURS["red"])); ask("add a hexagon hologram"); m = S.everything()[0]
check("a hologram over it, the color kept", m["mat"]["holo"] == 1 and m["mat"]["pattern"] == "hex" and m["mat"]["color"] == list(L.COLOURS["red"]), str(m["mat"])); s0 = L.shininess(m["mat"]); ask("less shiny"); check("less shiny", L.shininess(S.everything()[0]["mat"]) < s0)
ask("make it brushed steel"); m = S.everything()[0]; check("a material by name", m["look"] == "brushed steel" and m["mat"]["metal"] == 1 and "holo" not in m["mat"]); ask("no hologram"); ask("set the shine to 80 percent"); check("shine by number", abs(L.shininess(S.everything()[0]["mat"]) - 0.8) < 0.03)
ask("make it ruby red"); check("ruby red is the look, not just the color", S.everything()[0]["look"] == "ruby red"); check("not about looks", all(L.change(w, {}) is None for w in ("make it wider", "make a note", "change the channel", "make me a sandwich", "turn it left")))
bad = [n for n in B.LOOKS if not isinstance(L.mat_for(n).get("color"), list)]; check(f"all {len(B.LOOKS)} looks have a material", not bad, str(bad))
mine, _ = ask("open the shine lab"); pump(0.6); lab = spot.lab; check("the Shine panel opens beside it", mine and lab is not None and lab.isVisible())
lab._pick("gold"); lab.sliders["holo"].setValue(70); m = S.load(S.everything()[0]["id"]); check("what is picked there shows at once and is remembered", spot._model["mat"]["metal"] == 1 and abs(m["mat"]["holo"] - 0.7) < 0.01 and m["look"] == "gold", str(m["mat"]))
pump(1.2, until=lambda: not lab._todo); check("every swatch is drawn", not lab._todo and all(not b.icon().isNull() for b in lab.swatches.values())); lab.grab().save(os.path.join(OUT, "shine_panel.png")); spot.clear(); pump(0.5); check("the panel goes with the model", not lab.isVisible())

# ---------------------------------------------------------------- pulled back up
st.last_brep = None; st.brep_model = None                          # as after a restart
mine, w = ask("bring back the plain box"); check("pulled back up after a restart, with its look and its changes", mine and lens.showing() == "model" and spot._model["mat"]["metal"] == 1 and "change" in w, w)
ask("call it lunch box"); check("renamed", S.everything()[0]["title"] == "Lunch box"); spot.clear(); pump(0.4)
for words in ("show me my lunch box again", "pull up the lunch box you made", "show me the last model", "open the model from today", "bring back the box"): spot.clear(); pump(0.35); mine, w = ask(words); check(f"found: {words}", mine and lens.showing() == "model" and "Lunch box" in w, w)
ask("make me a plain box"); check("asked for new, a fresh one is made and the changed one is left alone", len(S.everything()) == 2 and S.everything()[0]["size"] == [40, 30, 20]); ask("make me a plain box"); check("asked again unchanged: the same one, not a third", len(S.everything()) == 2)
mine, w = ask("show me my models"); check("the list", mine and "2 models" in w and "Lunch box" in w, w); mine, w = ask("show me number 2"); check("and one from it by number", "Lunch box" in w, w)
for words in ("open my last email", "bring back the window", "show me the weather again", "go back", "open my files", "show me the time"): check(f"not a model: {words}", not B.quick(st, words, words, lens))

# ---------------------------------------------------------------- never stuck
def timed(fn): t0 = time.time(); r = fn(); return time.time() - t0, r


stub(mode="hang"); sec, r = timed(lambda: B._run("code", "a", "b", timeout=1.0)); check("a build that hangs is ended at its time limit", sec < 3 and not r["ok"] and "still not done" in r["error"], f"{sec:.1f} s {r}")
threading.Timer(0.6, st.listener.stop.set).start(); size = S.everything()[0]["size"]; sec, (mine, w) = timed(lambda: ask("make it wider")); check("'stop' ends a build at once, and the model is as it was", sec < 3 and w.startswith("Stopped") and S.everything()[0]["size"] == size, f"{sec:.1f} s {w}"); st.listener.stop.clear()
threading.Timer(0.5, st.listener.stop.set).start(); sec, (mine, w) = timed(lambda: ask("undo") if S.everything()[0]["changes"] else ask("make me a plain box 2 in the bubble")); check("'stop' while an old one is put back or made", sec < 3, f"{sec:.1f} s {w}"); st.listener.stop.clear()
stub(mode="noise"); sec, r = timed(lambda: B._run("code", "a", "b", timeout=20)); check("nonsense and a flood of errors from the builder: an answer, not a crash", not r["ok"] and sec < 15)
stub(mode="silent"); r = B._run("code", "a", "b", timeout=20); check("a builder that says nothing", not r["ok"] and r["error"] == "no answer", str(r)); src = os.path.join(OUT, "f.js"); open(src, "w").write("return 1;"); stub(mode="flood"); r = B._run("code", src, os.path.join(OUT, "f.stl"), timeout=30); check("a flood of warnings does not block it", r["ok"], str(r)[:200])
stub(); B.node = lambda: None; r = B._run("code", "a", "b"); check("no Node: says so at once", not r["ok"] and "Node" in r["error"]); mine, w = ask("make me a plain box in the bubble"); check("and in words, when asked for it in the bubble", "Node" in w, w); mine, _ = ask("make me a plain box"); check("otherwise the BREPcode app or site takes it, as before", not mine)
B.node = lambda: os.path.join(OUT, "no-such-node"); r = B._run("code", "a", "b"); check("a Node that will not start", not r["ok"], str(r)); stub(); B.source_root = lambda: None; r = B._run("code", "a", "b"); check("no BREPcode folder: says so", "BREPcode" in r["error"], str(r)); stub()
m = S.everything()[0]; d = S.folder(m)
open(S.stl_path(m), "w").write("solid broken"); os.remove(os.path.join(d, "model.shine.npz")); spot.clear(); pump(0.4); mine, w = ask("bring back the " + m["title"].lower()); check("a broken shape is built again from its code", mine and lens.showing() == "model" and "Here's" in w, w)
open(os.path.join(d, "model.shine.npz"), "wb").write(b"PK\x03\x04 cut short"); os.utime(os.path.join(d, "model.shine.npz")); spot.clear(); pump(0.4); mine, w = ask("bring back the " + m["title"].lower()); pump(1.0, until=lambda: spot.artist.image is not None); check("a broken bubble mesh is made again", spot.artist.image is not None and not spot.artist.error, spot.artist.error)
open(S.stl_path(m), "w").write("solid broken"); os.remove(os.path.join(d, "model.shine.npz")); open(S.code_path(m), "w").write("BROKEN"); mine, w = ask("bring back the " + m["title"].lower()); check("shape and code both broken: said in words", mine and "can't be shown" in w, w)
open(os.path.join(d, "model.json"), "w").write('{"title": "Half a fi'); check("a broken record is skipped, the rest still list", len(S.everything()) == 1 and "1 model." in ask("show me my models")[1]); os.makedirs(os.path.join(S.root(), "empty"), exist_ok=True); open(os.path.join(S.root(), "stray.txt"), "w").close(); check("so are an empty folder and a stray file", len(S.everything()) == 1)
open(os.path.join(B.CACHE, "last.json"), "w").write("{"); st.last_brep = None; spot.clear(); pump(0.4); B.handle(st, "make it gold", "make it gold", lens); open(os.path.join(B.CACHE, "catalog.json"), "w").write("[{"); c = B._cat; B._cat = None
try: B.catalog(); ok = True
except Exception as e: ok = False; print(e)
B._cat = c; check("broken leftovers (the last model, the catalogue) are passed over", ok); ask("make me a plain box"); m = S.everything()[0]; spot.show_model(app.primaryScreen(), {"kind": "mesh", "mesh": os.path.join(OUT, "nowhere.npz"), "label": "x", "id": "gone"}, 30); pump(0.5); check("a mesh that is not there: a message in the bubble, no crash", spot.artist.error != "" and spot.active())
rng = np.random.default_rng(1); a, b = np.meshgrid(np.linspace(0, math.pi, 260), np.linspace(0, 2 * math.pi, 520), indexing="ij"); r = 30 + 2 * np.sin(9 * a) * np.sin(9 * b); P = np.stack([r * np.sin(a) * np.cos(b), r * np.sin(a) * np.sin(b), r * np.cos(a)], -1)
q = np.concatenate([np.stack([P[:-1, :-1], P[1:, :-1], P[1:, 1:]], 2).reshape(-1, 3, 3), np.stack([P[:-1, :-1], P[1:, 1:], P[:-1, 1:]], 2).reshape(-1, 3, 3)]); sec, got = timed(lambda: L.shade_mesh(q)); check(f"a heavy model ({len(q):,} triangles) is made light in reasonable time", sec < 12 and 2000 < len(got["v"]) <= 9000, f"{sec:.1f} s, {len(got['v'])}")
np.savez(os.path.join(OUT, "heavy.npz"), **got); spot.show_model(app.primaryScreen(), {"kind": "mesh", "mesh": os.path.join(OUT, "heavy.npz"), "label": "Heavy", "id": "heavy", "mat": L.mat_for("rainbow glitter")}, 30); pump(0.6); n0 = spot.artist.made; worst = pump(1.5); check("while it turns, the bubble keeps up and never freezes", worst < 0.35 and spot.artist.made - n0 >= 8, f"longest pause {worst * 1000:.0f} ms, {spot.artist.made - n0} pictures in 1.5 s"); print(f"     ({spot.artist.made - n0} pictures in 1.5 s, {spot.artist.px} px, {spot.artist.ms:.0f} ms each; longest pause {worst * 1000:.0f} ms)")
spot.clear(); pump(0.4)

# ---------------------------------------------------------------- the materials, as pictures
ball = turntable._ball(); R = turntable.Turntable().matrix(); pics = {}; names = list(L.PANEL); S_ = 200; sheet = QImage(S_ * 7, S_ * ((len(names) + 6) // 7), QImage.Format.Format_ARGB32); sheet.fill(QColor(22, 28, 38)); p = QPainter(sheet)
for i, n in enumerate(names): pic = shine.render(ball, R, 1.0, L.mat_for(n), S_); pics[n] = pic; p.drawImage((i % 7) * S_, (i // 7) * S_, QImage(pic.tobytes(), S_, S_, S_ * 4, QImage.Format.Format_RGBA8888_Premultiplied).copy()); p.setPen(QColor(210, 225, 240)); p.drawText((i % 7) * S_ + 10, (i // 7) * S_ + S_ - 8, n)
p.end(); sheet.save(os.path.join(OUT, "materials.png")); mean = lambda n: pics[n][..., :3][pics[n][..., 3] > 200].mean(0); lum = lambda pic: pic[..., :3][pic[..., 3] > 200].mean(1)
check("every material draws, and no two look the same", all(pic[..., 3].any() for pic in pics.values()) and all(np.abs(pics[a].astype(int) - pics[b].astype(int)).mean() > 0.4 for i, a in enumerate(names) for b in names[i + 1:]))
check("metal has sharp highlights, matte does not", lum(pics["chrome"]).std() > 1.3 * lum(pics["plain"]).std(), f"{lum(pics['chrome']).std():.0f} {lum(pics['plain']).std():.0f}"); check("clear plastic lets the back show", 40 < pics["crystal clear"][S_ // 2, S_ // 2, 3] < 235, str(pics["crystal clear"][S_ // 2, S_ // 2]))
hue = lambda n: (lambda c: (c.max(1) - c.min(1)).mean())(pics[n][..., :3][pics[n][..., 3] > 200].astype(int)); check("holograms are full of color", all(hue(n) > 60 for n in ("rainbow foil", "hex mosaic", "shattered", "starburst", "guilloche")), str([round(hue(n)) for n in ("rainbow foil", "hex mosaic", "shattered", "starburst", "guilloche")]))
t2 = turntable.Turntable(); t2.yaw += 12; turned = shine.render(ball, t2.matrix(), 1.0, L.mat_for("hex mosaic"), S_); check("and their colors run as it turns", np.abs(turned.astype(int) - pics["hex mosaic"].astype(int)).mean() > 8)
check("the same view twice is the same picture (nothing flickers)", (shine.render(ball, R, 1.0, L.mat_for("galaxy"), S_) == pics["galaxy"]).all())

# ---------------------------------------------------------------- real BREPcode, when it is here
stub(False); B._cat = None
if B.available():
    for name in ("make me a phone stand", "make me a coat hook"):
        sec, (mine, w) = timed(lambda: ask(name)); pump(1.0, until=lambda: spot.artist.image is not None); check(f"real BREPcode: {name} ({sec:.1f} s)", mine and spot.artist.image is not None and "millimetres" in w, w)
    w0 = S.everything()[0]["size"]; mine, w = ask("make it wider"); check("real BREPcode: wider", S.everything()[0]["size"] != w0, w); mine, w = ask("add a 5 mm hole"); check("real BREPcode: a hole", "hole" in w and "didn't build" not in w, w); mine, w = ask("add a base"); check("real BREPcode: a base", "base" in w and "didn't build" not in w, w); mine, w = ask("undo"); check("real BREPcode: undo", "Undone" in w, w)
    outside = os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "win.ini") if sys.platform == "win32" else "/etc/hosts"     # never inside Bubbl's own folder, as a Python kept there would be
    trap = os.path.join(OUT, "trap.txt"); r = B.build_code(f"const fs = process.getBuiltinModule('fs'); fs.writeFileSync({json.dumps(trap)}, 'x'); return cube(5);", "trap")
    check("a model's code cannot write outside Bubbl's model folder", not B._fence.get("flags") or (not r["ok"] and not os.path.exists(trap)), str(r)); r = B.build_code(f"const fs = process.getBuiltinModule('fs'); const s = fs.readFileSync({json.dumps(outside)}); return cube(5);", "trap2"); check("or read anything else on the computer", not B._fence.get("flags") or not r["ok"], str(r)[:200])
    pump(0.5); spot.table.spin = False; spot.table.go("corner"); pump(2.0, until=lambda: not spot.table.moving()); pump(0.6); bg = QImage(spot.size(), QImage.Format.Format_ARGB32); bg.fill(QColor(70, 90, 115)); p = QPainter(bg); p.drawPixmap(0, 0, spot.grab()); p.end(); bg.save(os.path.join(OUT, "bubble.png"))
else: print(f"(no real BREPcode here: I would need {B.missing()})")
spot.artist.stop()
print(f"\n{n_checks[0] - len(fails)} of {n_checks[0]} passed" + ("" if not fails else "; failed: " + "; ".join(fails)) + f"\npictures: {OUT}")
sys.stdout.flush(); os._exit(1 if fails else 0)

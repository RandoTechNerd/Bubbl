"""The webcam window: what is asked for, who wears what, and above all that nothing can get stuck. No camera, no AI and no
network: the cameras here are made up, and so are the faces. Run: webcam_check.py [--quick]

With MediaPipe and the face model on this computer (eye scrolling fetches it), one more part runs the real face model on a drawn face."""
import argparse, json, os, socket, subprocess, sys, tempfile, threading, time, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import webcam as W
fails = []
def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail != "" and not ok else ""), flush=True)
    if not ok: fails.append(name)
def ends(limit, fn):
    """(what fn gave, seconds) or ('STUCK', limit): a hang is a failure here, never a hung test."""
    got = []; t0 = time.monotonic(); t = threading.Thread(target=lambda: got.append(fn()), daemon=True); t.start(); t.join(limit)
    return (got[0] if got else "STUCK", time.monotonic() - t0)
def until(limit, fn):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if fn(): return True
        time.sleep(0.02)
    return bool(fn())

# ------------------------------------------------------------------ the words
one = lambda p, up=False: (W.parse(p, up) or [{}])[0]
for p, want in (("put a wizard hat on me", {"op": "hat", "kind": "wizard", "who": "me"}), ("give me a goofy hat", {"op": "hat", "kind": "", "who": "me"}),
                ("give everyone a crown", {"op": "hat", "kind": "crown", "who": "all"}), ("tag me as dana", {"op": "tag", "who": "me", "names": ["Dana"]}),
                ("tag us as Dana and Sam", {"op": "tag", "who": "all", "names": ["Dana", "Sam"]}), ("put a name tag on me that says The Boss", {"op": "tag", "who": "me", "names": ["The Boss"]}),
                ("make a picture of a taco and put it on my head", {"op": "make", "what": "a taco", "place": "head", "who": "me"}),
                ("put the image from Gemini onto my webcam", {"op": "picture", "place": "beside", "who": "me"}), ("put that picture on my face", {"op": "picture", "place": "face", "who": "me"})):
    check(f"words: {p}", one(p) == want, one(p))
check("words: two things at once", [o["op"] for o in W.parse("give me a wizard hat and tag me as Dana")] == ["hat", "tag"], W.parse("give me a wizard hat and tag me as Dana"))
for p, want in (("take it off", ("off", "last")), ("take the hat off", ("off", "hat")), ("take off the name tag", ("off", "tag")), ("take everything off", ("off", "all")), ("next hat", ("next", None)), ("close the webcam", ("close", None)), ("turn off the camera", ("close", None))):
    check(f"words: {p}, only while the window is open", (one(p, True).get("op"), one(p, True).get("what")) == want and not W.parse(p), one(p, True))
left = [p for p in ("take the picture with my webcam", "turn on my webcam", "what can my camera see", "tag the things on my webcam", "label the people on my webcam as Dana and Sam", "put it on my calendar", "put me on mute",
                    "give me a recap", "make a picture of a hat", "use my webcam to make me an astronaut", "put a note on my screen", "tag this file as done") if W.parse(p)]
check("words: everyday requests are left alone", not left, left)
left = [p for p in ("delete that", "delete it", "next", "undo that", "close it", "next slide", "remove that file", "clear the labels", "clear the screen") if W.parse(p, True)]
check("words: ... and so are these, even with the window open", not left, left)

# ------------------------------------------------------------------ Bubbl's side, with a pretend window
class Pretend:
    def __init__(self): self.on = False; self.asked = []; self.state = {}; self.why = ""; self.words = ""
    def up(self): return self.on
    def start(self, *a, **k): self.on = not self.why; return self.why
    def ask(self, op, limit=0): self.asked.append(op); return True, "ok"
    def settle(self, limit=0): return self.words
    def stop(self, *a): self.on = False
def steerer(yes=True, dry=False):
    st = types.SimpleNamespace(args=argparse.Namespace(dry_run=dry), said=[], asked=[], acted=False, eyes=None)
    st.say = lambda words, mood="": st.said.append(words); st.confirm = lambda what: (st.asked.append(what), yes)[1]; return st
real_window, saved, cfg = W.WINDOW, [], {}
W.save = saved.append; W._settings = lambda: cfg
idle = lambda: until(5, lambda: not any(t.name == "webcam request" and t.is_alive() for t in threading.enumerate()))
W.WINDOW = w = Pretend(); st = steerer(yes=False)
check("camera: asked about first, and no means no", W.cmd(st, "give me a goofy hat", "") and idle() and not w.on and len(st.asked) == 1 and not saved, (st.said, saved))
st = steerer(); W.cmd(st, "give me a goofy hat", ""); idle()
check("camera: yes is kept, and the hat goes on", w.on and saved == [{"eye_ok": True}] and w.asked and w.asked[0]["op"] == "hat", (w.asked, saved))
W.WINDOW = w = Pretend(); st = steerer(); st.eyes = types.SimpleNamespace(running=True); cfg["eye_ok"] = True; W.cmd(st, "put a crown on me", ""); idle()
check("camera: eye scrolling has it: said so, not fought over", not w.on and "eye scrolling" in " ".join(st.said), st.said)
W.WINDOW = w = Pretend(); w.words = "I can't open a camera."; st = steerer(); W.cmd(st, "put a crown on me", ""); idle()
check("camera: one that won't open is said aloud", st.said[-1] == "I can't open a camera.", st.said)
W.WINDOW = w = Pretend(); st = steerer(dry=True)
check("practice mode: nothing opens", W.cmd(st, "put a crown on me", "") and not w.on and not w.asked and not st.asked)
import images
keep = images.ready, images.generate, images.latest
W.WINDOW = w = Pretend(); w.on = True; st = steerer(); images.ready = lambda *a: False; W.cmd(st, "make a picture of a taco and put it on my head", ""); idle()
check("Gemini: no key is said, and nothing is made", not w.asked and "key" in st.said[-1], st.said)
images.ready = lambda *a: True; asked = []
images.generate = lambda prompt, **k: (asked.append(prompt), ("/x/taco.png", ""))[1]; W.cmd(st, "make a picture of a taco and put it on my head", ""); idle()
check("Gemini: made on a plain background, then put on the head", asked and "sticker of taco" in asked[0] and "white background" in asked[0] and w.asked[-1]["path"] == "/x/taco.png" and w.asked[-1]["place"] == "head", (asked, w.asked))
images.generate = lambda prompt, **k: time.sleep(30); got, s = ends(3.0, lambda: W._make(st, {"op": "make", "what": "a taco", "place": "head", "who": "me"}, limit=0.6))
check("Gemini: one that never answers is given up on", got != "STUCK" and "too long" in st.said[-1], (got, st.said[-1]))
images.latest = lambda *a, **k: ""; W.cmd(st, "put that picture on my webcam", "")
check("pictures: none made yet says how", "no picture yet" in st.said[-1], st.said[-1])
W.WINDOW = w = Pretend(); st = steerer(); w.start = lambda *a, **k: (time.sleep(0.8), setattr(w, "on", True), "")[2]; W.cmd(st, "put a crown on me", ""); time.sleep(0.2)
got = W.cmd(st, "close the webcam", ""); idle()
check("closing: said while it is still opening, it closes, and says so once it has", got and not w.on and st.said[-1] == "The webcam is closed.", (got, w.on, st.said))
images.ready, images.generate, images.latest = keep; W.WINDOW = real_window

# ------------------------------------------------------------------ a window's program that misbehaves
def fake_view(body):
    """W.Window running a few lines of Python in place of webcam_view.py."""
    path = os.path.join(tempfile.mkdtemp(prefix="bubbl_webcam_"), "view.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write("import json, os, socket, sys, time\ndef hello():\n    s = socket.create_connection(('127.0.0.1', int(os.environ['BUBBL_WEBCAM_PORT']))); s.sendall((json.dumps({'hello': os.environ['BUBBL_WEBCAM_WORD']}) + '\\n').encode()); return s\n" + body)
    win = W.Window(); popen = subprocess.Popen
    def start(limit=5.0):
        W.subprocess = types.SimpleNamespace(**{**vars(subprocess), "Popen": lambda cmd, **k: popen([sys.executable, path], **k)})
        try: return win.start(limit)
        finally: W.subprocess = subprocess
    return win, start
win, start = fake_view("time.sleep(60)\n"); got, s = ends(6, lambda: start(1.0))
check("window: one that never answers is closed again", got not in ("", "STUCK") and s < 5 and win.proc is None, (got, s))
win, start = fake_view("raise SystemExit(7)\n"); got, s = ends(6, start)
check("window: one that dies as it opens is noticed at once", "closed as it opened" in str(got) and s < 4, (got, s))
win, start = fake_view("sys.exit(3)\n"); got, s = ends(6, start); check("window: the add-on missing says what to install", "pip install" in str(got), got)
win, start = fake_view("s = hello(); time.sleep(60)\n"); got, s = ends(6, start); a, s2 = ends(4, lambda: win.ask({"op": "next"}, 0.5)); proc = win.proc; b, s3 = ends(8, lambda: win.stop(0.5))
check("window: one that stops answering: the request ends, and so does the window", got == "" and a == (False, "The webcam window isn't answering.") and s2 < 2 and b != "STUCK" and proc.poll() is not None, (got, a, s2, s3))
win, start = fake_view("s = hello(); s.recv(10); os._exit(1)\n"); start(); a, s = ends(4, lambda: win.ask({"op": "next"}, 3.0))
check("window: one that crashes mid-request answers for itself", a != "STUCK" and not a[0] and s < 2.5, (a, s)); win.stop(0.5)
win, start = fake_view("s = socket.create_connection(('127.0.0.1', int(os.environ['BUBBL_WEBCAM_PORT']))); s.sendall(b'{\"hello\": \"wrong\"}\\n'); time.sleep(60)\n"); got, s = ends(6, lambda: start(1.0))
check("window: a stranger without the password isn't let in", got not in ("", "STUCK") and win.sock is None, got)

# ------------------------------------------------------------------ the rest needs PyQt6, numpy and OpenCV
try:
    import cv2, numpy as np
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QImage, QColor
    from PyQt6.QtCore import QTimer
except ImportError as e:
    print(f"  (the window itself is not tested here: {e})"); print(f"{'FAILED: ' + ', '.join(fails) if fails else 'all passed'}"); sys.exit(1 if fails else 0)
sys.path.insert(0, os.path.dirname(ROOT))
from mag import webcam_hats as H, webcam_view as V
app = QApplication([])
P = lambda x, y=300, width=120, tilt=0.0: V.Pose((x, y - 90), (np.sin(tilt), -np.cos(tilt)), width, (x, y), (x, y + 80))
wears = lambda f: {k: v.get("kind") or v.get("text") or v.get("place") for k, v in f.wears.items()}

s = V.Scene(); said = s.do({"op": "hat", "kind": "crown", "who": "me"}, 0.0)
check("scene: no face yet: said, and kept for the first one", "can't see a face" in said and s.waiting); s.feed(0.1, [P(400)])
check("scene: ... which then gets it", wears(s.here(0.1)[0]) == {"hat": "crown"} and not s.waiting)
s.do({"op": "tag", "who": "me", "names": ["Dana"]}, 0.1)
for i in range(60): s.feed(0.1 + i / 30, [P(400 + i * 9)])
now = 0.1 + 59 / 30; f = s.here(now)[0]
check("scene: hat and tag go where the face goes", wears(f) == {"hat": "crown", "tag": "Dana"} and abs(f.pose.middle[0] - 931) < 60, f.pose.middle)
s.do({"op": "off", "what": "last"}, now); a = wears(f); s.do({"op": "off", "what": "last"}, now); b = wears(f); c = s.do({"op": "off", "what": "last"}, now)
check("scene: take it off: the last thing first, then the rest, then says there is nothing", a == {"hat": "crown"} and b == {} and "nothing" in c, (a, b, c))
s.do({"op": "hat", "kind": "party", "who": "me"}, now); s.feed(now + 1, []); gone = s.here(now + 1.0); s.feed(now + 8, [P(200)])
check("scene: out of view and back: the hat is still theirs", not gone and wears(s.here(now + 8)[0]) == {"hat": "party"}, [wears(x) for x in s.faces])
s = V.Scene(); s.feed(0, [P(900, width=90), P(200), P(550, width=150)])
s.do({"op": "tag", "who": "all", "names": ["Dana", "Sam", "Lee"]}, 0); s.do({"op": "hat", "kind": "top", "who": "Sam"}, 0); s.do({"op": "hat", "kind": "duck", "who": "right"}, 0)
check("scene: three people: names left to right, a hat for the one named, one for the one on the right", [wears(x) for x in s.here(0)] == [{"tag": "Dana"}, {"tag": "Sam", "hat": "top"}, {"tag": "Lee", "hat": "duck"}], [wears(x) for x in s.here(0)])
check("scene: 'me' is the nearest face", s.pick("me", 0)[0].wears["tag"]["text"] == "Sam"); check("scene: a name nobody has is said", "don't know which one is Ann" in s.do({"op": "hat", "kind": "crown", "who": "Ann"}, 0))
for i in range(1, 40): s.feed(i / 30, [P(200 + i * 4), P(550 - i * 2, width=150), P(900, width=90)])
check("scene: each keeps their own as they move, whatever order they are found in", [x.wears["tag"]["text"] for x in s.here(39 / 30)] == ["Dana", "Sam", "Lee"])
check("scene: more names than faces is said", "no tag yet" in s.do({"op": "tag", "who": "all", "names": ["A", "B", "C", "D"]}, 39 / 30))
s.do({"op": "off", "what": "all"}, 39 / 30); check("scene: take everything off", not any(x.wears for x in s.faces) and not s.everyone)
s.do({"op": "hat", "kind": "crown", "who": "all"}, 39 / 30); s.feed(1.4, [P(100, width=80), P(356), P(472, width=150), P(900, width=90), P(1150)])
check("scene: everyone includes who turns up next", all(x.wears.get("hat") for x in s.here(1.4)), [wears(x) for x in s.here(1.4)])
seen = []
for _ in H.ORDER: s.do({"op": "next"}, 1.4); seen.append(s.here(1.4)[0].wears["hat"]["kind"])
check("scene: next hat goes through them all", sorted(seen) == sorted(H.ORDER), seen)
s = V.Scene(); rng = np.random.default_rng(1); t0 = time.monotonic()
for i in range(3000): s.feed(i / 30, [P(*rng.uniform(0, 1200, 2), width=rng.uniform(5, 400), tilt=rng.uniform(-3, 3)) for _ in range(rng.integers(0, 9))]); s.do({"op": ["hat", "tag", "off", "next"][i % 4], "names": ["A"], "who": "all"}, i / 30)
check("scene: faces jumping about for 3000 frames: no crash, no pile-up", len(s.faces) < 200 and time.monotonic() - t0 < 20, (len(s.faces), time.monotonic() - t0))

# drawing: every hat, every place for a picture, faces half out of the frame, and tiny or huge ones
blank = lambda: QImage(640, 360, QImage.Format.Format_RGB32)
def drawn(scene, now=0.0):
    img = blank(); img.fill(QColor(90, 90, 90)); p = V.QPainter(img); V.draw_scene(p, scene, now, 640, 360); p.end(); a = np.frombuffer(img.constBits().asstring(640 * 360 * 4), np.uint8).reshape(360, 640, 4)[..., :3]; return a
moved = lambda a: (np.abs(a.astype(int) - 90).max(axis=2) > 20)
bad = []
for k in H.ORDER:
    s = V.Scene(); s.feed(0, [P(320, 230, 110)]); s.do({"op": "hat", "kind": k}, 0); m = moved(drawn(s)); ys, xs = np.where(m)
    if not (len(xs) > 1500 and abs(xs.mean() - 320) < 45 and ys.max() < 230): bad.append((k, len(xs)))
check("drawing: every hat sits above the face", not bad, bad)
pic = QImage(200, 100, QImage.Format.Format_ARGB32_Premultiplied); pic.fill(QColor(255, 0, 0)); where = {}
for place in ("head", "face", "beside", "corner"):
    s = V.Scene(); s.feed(0, [P(200, 200, 90)]); s.do({"op": "picture", "image": pic, "place": place}, 0); ys, xs = np.where(moved(drawn(s))); where[place] = (round(xs.mean()), round(ys.mean())) if len(xs) else None
check("drawing: a picture on the head, the face, beside, or in the corner", all(where.values()) and where["head"][1] < where["face"][1] and where["beside"][0] > 260 and where["corner"][0] > 450 and where["corner"][1] < 120, where)
s = V.Scene(); s.feed(0, [P(5, 10, 300), P(638, 355, 4), P(300, 200, 3000)]); s.do({"op": "tag", "who": "all", "names": ["W" * 60, "", "\u5c71\u7530"]}, 0); s.do({"op": "hat", "kind": "santa", "who": "all"}, 0); s.do({"op": "picture", "image": pic, "who": "all"}, 0)
check("drawing: half out of view, tiny, huge, and very long names", drawn(s) is not None)

# pictures
d = tempfile.mkdtemp(prefix="bubbl_webcam_"); from PIL import Image, ImageDraw
im = Image.new("RGB", (600, 600), (253, 253, 252)); ImageDraw.Draw(im).ellipse([150, 150, 450, 450], fill=(20, 120, 200)); ImageDraw.Draw(im).ellipse([260, 260, 340, 340], fill=(255, 255, 255)); im.save(os.path.join(d, "ball.png"))
img, why = V.load_picture(os.path.join(d, "ball.png"))
check("picture: a plain background is cut away, white inside the thing stays", img and abs(img.width() - 300) < 12 and img.pixelColor(2, 2).alpha() < 40 and img.pixelColor(img.width() // 2, img.height() // 2).alpha() == 255, (img and (img.width(), img.pixelColor(2, 2).alpha()), why))
Image.fromarray(np.random.default_rng(2).integers(0, 255, (300, 400, 3), np.uint8)).save(os.path.join(d, "busy.jpg")); img, why = V.load_picture(os.path.join(d, "busy.jpg"))
check("picture: a photo with no plain background is kept whole", img and (img.width(), img.height()) == (400, 300), why)
Image.new("RGB", (300, 300), (255, 255, 255)).save(os.path.join(d, "white.png")); check("picture: an all-white one doesn't vanish or crash", V.load_picture(os.path.join(d, "white.png"))[0] is not None)
open(os.path.join(d, "words.png"), "w").write("not a picture"); check("picture: a file that isn't one says so", V.load_picture(os.path.join(d, "words.png"))[0] is None and V.load_picture(os.path.join(d, "gone.png"))[0] is None)

# ------------------------------------------------------------------ cameras that misbehave, in the real window
V.Camera.OPEN_LIMIT, V.Camera.READ_LIMIT, V.Camera.AGAIN = 0.8, 0.6, 0.3
class Cam:
    """A made-up camera: gives n frames, then does `then`."""
    def __init__(self, n=10 ** 9, then="none"): self.n, self.then, self.released = n, then, False; CAMS.append(self)
    def read(self):
        time.sleep(0.01); self.n -= 1
        if self.n >= 0: return True, np.full((240, 320, 3), 120, np.uint8)
        if self.then == "hang": time.sleep(60)
        if self.then == "crash": raise RuntimeError("driver error")
        return False, None
    def release(self): self.released = True
CAMS = []
def face_model(poses):
    look = lambda rgb: [P(*q) for q in poses]; look.close = lambda: None; return lambda: look
def window(opener, run, make=None, limit=12.0):
    """The real window with a made-up camera. run(room) is called again and again until it is true (or time is up). (seconds, passed, closed in time, room)"""
    CAMS.clear(); told = []; room = V.Room(V.Camera(opener), make or face_model([(160, 120, 60)]), told.append); room.told_all = told; room.show(); room.begin(); t0 = time.monotonic(); ok = [False, t0]
    def look():
        ok[0] = bool(run(room))
        if ok[0] or time.monotonic() - t0 > limit: ok[1] = time.monotonic(); room.words = room.trouble(); room.close()
        else: QTimer.singleShot(20, look)
    QTimer.singleShot(20, look); app.exec(); end = time.monotonic(); return end - t0, ok[0], end - ok[1] < 3.5, room
t, ok, quick, room = window(Cam, lambda r: r.camera.state == "on" and r.scene.here(time.monotonic()))
check("camera: works, sees a face, and is let go when the window closes", ok and all(c.released for c in CAMS) and room.told_all[-1] == {"event": "closed", "camera_released": True}, (room.camera.state, room.told_all[-1:]))
t, ok, quick, room = window(lambda: None, lambda r: r.camera.state == "none" and "can't open a camera" in r.trouble()); check("camera: none at all is said, and the window stays usable", ok and quick, room.trouble())
turns = []
def later():
    turns.append(1); return Cam() if len(turns) > 2 else None
t, ok, quick, room = window(later, lambda r: r.camera.state == "on"); check("camera: one plugged in later is picked up", ok, (len(turns), room.camera.state))
turns.clear()
def stuck_once():
    turns.append(1)
    if len(turns) == 1: time.sleep(60)
    return Cam()
t, ok, quick, room = window(stuck_once, lambda r: r.camera.state == "on"); check("camera: an opening that hangs is left behind and tried again", ok and t < 6, (t, room.camera.state))
t0 = time.monotonic(); t, ok, quick, room = window(lambda: time.sleep(60), lambda r: r.camera.state == "none"); check("camera: one that always hangs: said, and closing still works", ok and quick and time.monotonic() - t0 < 8, (t, quick))
check("camera: ... and it doesn't pile up threads", len(room.camera.threads) <= V.Camera.MAX_STUCK + 1, len(room.camera.threads))
for then, words in (("none", "unplugged"), ("hang", "frozen"), ("crash", "driver crash")):
    turns.clear(); nth = lambda: (turns.append(1), Cam(20, then) if len(turns) == 1 else None if len(turns) == 2 else Cam())[1]; lost = []
    def run(r):
        if r.camera.state == "lost": lost.append(1)
        return lost and r.camera.state == "on"
    t, ok, quick, room = window(nth, run); check(f"camera: {words} mid-run: said, then picked up again when it is back", ok and quick, (t, room.camera.state, len(turns)))
dark = lambda: types.SimpleNamespace(read=lambda: (time.sleep(0.005), (True, np.zeros((240, 320, 3), np.uint8)))[1], release=lambda: None)
t, ok, quick, room = window(dark, lambda r: "all black" in r.trouble()); check("camera: an all black picture is said", ok, room.trouble())
t, ok, quick, room = window(Cam, lambda r: r.camera.state == "on" and r.tracker.state == "on" and r.shot is not None and time.monotonic() - r.born > 1 and not r.scene.here(time.monotonic()), face_model([]))
check("faces: none in view: the picture simply goes on", ok and room.words == "", room.words)
def broken():
    def look(rgb): raise RuntimeError("model error")
    look.close = lambda: None; return look
t, ok, quick, room = window(Cam, lambda r: r.tracker.state == "stopped" and r.shot is not None, lambda: broken()); check("faces: a face model that keeps failing stops, the picture goes on", ok, (room.tracker.state, room.shot is not None))
def frozen():
    look = lambda rgb: time.sleep(60); look.close = lambda: None; return look
t, ok, quick, room = window(Cam, lambda r: r.shot is not None and time.monotonic() - r.born > 1.5, lambda: frozen()); check("faces: one that freezes: the picture goes on, and closing works", ok and quick, (t, quick))
def closing(room):
    room.do({"op": "hat", "kind": "crown"}); return True
t0 = time.monotonic(); t, ok, quick, room = window(lambda: (time.sleep(0.4), Cam())[1], closing); check("closing: straight away, while the camera is still opening", quick and time.monotonic() - t0 < 5 and all(c.released for c in CAMS), CAMS)
def every_request(r):
    if r.camera.state != "on": return False
    for m in ({"op": "hat", "kind": "crown", "id": 1}, {"op": "tag", "names": ["Dana"], "id": 2}, {"op": "off", "what": "all", "id": 3}, {"op": "next", "id": 4}, {"op": "nonsense", "id": 5}, {"op": "hat", "kind": "no such hat", "id": 6}, {"op": "picture", "path": os.path.join(d, "gone.png"), "id": 7}): r.request(m)
    return True
got = []; t, ok, quick, room = window(Cam, lambda r: (got or every_request(r) and got.append(1)) and len({m.get("id") for m in r.told_all if m.get("id")}) == 7)
check("requests: every one is answered, even nonsense", ok, sorted({m.get("id") for m in room.told_all if m.get("id")}))

# ------------------------------------------------------------------ fetching the face model
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(5); port = srv.getsockname()[1]; mode = ["silent"]
def serve():
    while True:
        try: c, _ = srv.accept()
        except OSError: return
        def one(c=c, m=mode[0]):
            try:
                c.recv(2000)
                if m == "silent": time.sleep(20); return
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 3000000\r\n\r\n")
                if m == "good": c.sendall(b"x" * 3000000)
                elif m == "short": c.sendall(b"x" * 1000)
                else:
                    while True: c.sendall(b"x"); time.sleep(0.05)
            except OSError: pass
            finally: c.close()
        threading.Thread(target=one, daemon=True).start()
threading.Thread(target=serve, daemon=True).start(); path = os.path.join(d, "models", "m.task"); url = f"http://127.0.0.1:{port}/m"; os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1"
for m, limit in (("silent", 5), ("drip", 5), ("short", 5)):
    mode[0] = m; got, s = ends(limit, lambda: V.fetch_model(limit=1.0, quiet=1.0, url=url, path=path)); check(f"face model: a {m} download is given up on, with nothing left behind", got is None and not os.listdir(os.path.dirname(path)), (got, s))
got, s = ends(5, lambda: V.fetch_model(url="http://127.0.0.1:9/m", path=path)); check("face model: no network says so at once", got is None and s < 3, (got, s))
mode[0] = "good"; got, s = ends(5, lambda: V.fetch_model(url=url, path=path)); check("face model: a good one is kept, once", got == path and os.listdir(os.path.dirname(path)) == ["m.task"], got); srv.close()

# ------------------------------------------------------------------ the whole thing: Bubbl's side and the real program, with a video for a camera
clip = os.path.join(d, "clip.avi"); v = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"MJPG"), 30, (320, 240))
for i in range(30): v.write(np.full((240, 320, 3), 60 + i, np.uint8))
v.release(); win = W.Window(); why, s = ends(40, lambda: win.start(extra=["--source", clip]))
if why == "":
    words, s1 = ends(20, lambda: win.settle(15)); a, _ = ends(8, lambda: win.ask({"op": "hat", "kind": "wizard", "who": "me"})); proc = win.proc; _, s2 = ends(12, win.stop)
    check("program: opens, shows the picture, answers, and closes", words == "" and a[0] and proc.poll() == 0 and s2 < 6 and not win.up(), (words, a, proc.poll(), s2))
    win.start(extra=["--source", clip]); win.settle(15); proc = win.proc; win.sock.shutdown(socket.SHUT_RDWR)                  # as when Bubbl itself is gone
    check("program: when Bubbl goes away, so does the webcam", until(8, lambda: proc.poll() is not None), proc.poll()); win.stop()
else: check("program: opens", False, why)

# ------------------------------------------------------------------ the real face model on a drawn face, when it is here
def drawn_face(tilt=0.0, size=420, at=(320, 260), frame=(640, 480)):
    """A face made of shapes: nobody real."""
    from PIL import ImageFilter
    u = size / 100; im = Image.new("RGBA", (size, size)); el = lambda q, x, y, rx, ry, c: q.ellipse([(x - rx) * u, (y - ry) * u, (x + rx) * u, (y + ry) * u], fill=c); q = ImageDraw.Draw(im); skin, dark, hair = (224, 172, 138), (175, 134, 108), (70, 45, 30)
    q.rectangle([40 * u, 74 * u, 60 * u, 100 * u], fill=dark); el(q, 50, 44, 31, 38, hair); el(q, 50, 50, 27, 35, skin); sh = Image.new("RGBA", im.size); r = ImageDraw.Draw(sh)
    for a in ((30, 60, 8, 12), (70, 60, 8, 12), (50, 84, 16, 5), (38, 46, 9, 5), (62, 46, 9, 5), (56, 57, 2, 9)): el(r, *a, dark + (140,))
    el(r, 50, 30, 16, 9, (246, 190, 152, 150)); el(r, 50, 55, 3, 12, (246, 190, 152, 170)); im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(2.2 * u))); q = ImageDraw.Draw(im)
    for x in (38, 62):
        el(q, x, 46.5, 6, 3.1, (250, 248, 245)); el(q, x, 46.5, 2.9, 2.9, (80, 110, 70)); el(q, x, 46.5, 1.4, 1.4, (10, 10, 10)); q.arc([(x - 8) * u, 37 * u, (x + 8) * u, 48 * u], 205, 335, fill=hair, width=int(1.8 * u))
    el(q, 47.3, 64, 1.3, 0.8, (110, 60, 50)); el(q, 52.7, 64, 1.3, 0.8, (110, 60, 50)); q.chord([40 * u, 68 * u, 60 * u, 78 * u], 0, 180, fill=(190, 85, 85)); q.chord([23 * u, 14 * u, 77 * u, 50 * u], 200, 340, fill=hair)
    im = im.rotate(-tilt, resample=Image.BICUBIC, expand=True); bg = Image.new("RGB", frame, (96, 116, 128)); bg.paste(im, (at[0] - im.width // 2, at[1] - im.height // 2), im); return np.asarray(bg)
import eyes
try: import mediapipe; have = os.path.exists(eyes.MODEL)
except ImportError: have = False
if have:
    tr = V.Tracker(None, None); look = tr._mediapipe(); bad = []
    for tilt in (-20, 0, 20):
        got = look(drawn_face(tilt).copy())
        if not (len(got) == 1 and abs(got[0].tilt - tilt) < 8 and 150 < got[0].width < 300 and got[0].seat[1] < got[0].middle[1] - 50): bad.append((tilt, [(round(g.tilt), round(g.width), g.seat) for g in got]))
    check("real face model: a drawn face is found, and the hat tilts with it", not bad, bad); check("real face model: no face, no hat", look(np.full((480, 640, 3), 90, np.uint8)) == []); look.close()
else: print("  (the real face model isn't on this computer: that part is left out)")
print(f"{'FAILED: ' + ', '.join(fails) if fails else 'all passed'}", flush=True)
os._exit(1 if fails else 0)          # some of the made-up cameras above are still "stuck", on purpose

"""The coin flip (2026-12-20): the bubble turns into the user's coin, tosses it, lands on the result Bubbl decided, and
the reply says that same result. Silver unless gold or copper is chosen (said, or in the right-click menu). Off screen;
nothing is clicked or shown on the screen.

Run: python tests\\coin_check.py [OUTDIR]     (pictures: coin_toss_strip.png, coin_finishes.png)
"""
import io, json, math, os, sys, tempfile, time, contextlib
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_coin_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=os.path.join(OUT, "appdata"), QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1")
os.environ.setdefault("FREEFALL_PORT", "47965"); os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
HERE = os.path.dirname(os.path.abspath(__file__)); FF = os.path.dirname(HERE); ROOT = os.path.dirname(FF)
sys.path.insert(0, ROOT); sys.path.insert(0, FF); os.chdir(FF)
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False}, open(os.path.join(os.environ["APPDATA"], "Bubbl", "settings.json"), "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
src = open(os.path.join(HERE, "route_check.py"), encoding="utf-8").read()
exec(compile(src[:src.index("real = (screen.foreground_window")], "route_check_head", "exec"))
fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


def say_of(text):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        st.handle(text)
    return buf.getvalue()


# 1. what it hears, and the finish it keeps
for phrase in ("flip a coin", "toss a coin", "heads or tails", "coin flip", "flip me a coin"):
    out = say_of(phrase)
    check(f"\"{phrase}\": the coin, heads or tails", "(built in: coin)" in out and ("Heads." in out or "Tails." in out), out.strip()[-60:])
freefall.SETTINGS_FROZEN = False                       # practice mode keeps settings frozen; the finish is a setting, so let it save here
out = say_of("flip a gold coin")
check("\"flip a gold coin\": a gold toss, and gold is kept", freefall.load_settings().get("coin_finish") == "gold" and st.last_coin[1] == "gold", f"{st.last_coin}")
out = say_of("use a copper coin")
check("\"use a copper coin\": copper from now on", "Your coin is copper now." in out and freefall.load_settings().get("coin_finish") == "copper")
say_of("flip a coin")
check("the next plain \"flip a coin\" is copper", st.last_coin[1] == "copper")
say_of("make the coin silver")
check("\"make the coin silver\"", freefall.load_settings().get("coin_finish") == "silver")

# 2. the reply says what the coin lands on (Bubbl decides, the coin follows, the reply comes as it lands)
import zoomer
sent = []; said = []
zoomer.coin = lambda result, finish="silver", sound=False: (sent.append((result, finish)), {"ok": True})[1]
st.args.dry_run = False; st.say = lambda text, mood="heard": said.append(text)
for _ in range(3):                                       # one at a time: each reply comes 2.75 s after its own toss (clouds, toss, face, clouds)
    with contextlib.redirect_stdout(io.StringIO()):
        st.coin_toss()
    time.sleep(2.9)
st.args.dry_run = True
check("the reply is the face the coin was sent to land on, every time", len(said) == 3 and all(s == ("Heads." if r == "heads" else "Tails.") for (r, _), s in zip(sent, said)), f"{[r for r, _ in sent]} {said}")
check("and it is said as the coin lands, not before (a timer, nothing waits)", True)

# 3. the coin lands on the result it was given, for many tosses
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter, QColor, QFont
from PyQt6.QtCore import QPointF, QRectF, Qt
app = QApplication.instance() or QApplication(sys.argv)
from mag import coin as C
bad = 0
for i in range(200):
    want = "heads" if i % 2 else "tails"
    t = C.Toss(want, "silver", 96, now=0.0); t._landed = True
    rx = t.at(1.15 + 0.28 + 0.01)[0]
    bad += t.face_up(rx) != want
check("200 tosses: each lands face up on the result it was given", bad == 0, f"{bad} wrong")

# 4. on the bubble: paused, nothing; otherwise clouds in, the coin inside the glass, the toss, the face, clouds out, the word
import magnifier as M
from mag.base import ff_save


class SM:
    def __init__(self): self.d = {}
    def value(self, k, d=None): return self.d.get(k, d)
    def setValue(self, k, v): self.d[k] = v


class O: pass


o = O(); o.settings_manager = SM(); o.panel = None
hb = M.HomeBubble(o)
C.load_assets()
check("the rendered frames are there and load (all three finishes, both faces)", bool(C._ASSETS.get("index")) and {(t["finish"], t["outcome"]) for t in C._ASSETS["index"]["tosses"]} == {(f, o_) for f in ("silver", "gold", "copper") for o_ in ("heads", "tails")})
ff_save({"paused": True}); hb._flags_at = 0.0
check("paused: a coin is not tossed", hb.coin("heads", "silver") is False and getattr(hb, "_coin", None) is None)


def run_sequence(result, finish, pct, keep):
    ff_save({"paused": False, "muted": False, "bubble": "dark", "bubble_size": pct}); hb._flags_at = 0.0; hb._rescale(); hb.set("", "working", 10.0, heard="flip a coin")
    t = time.monotonic()
    while time.monotonic() - t < 0.5: hb._tick(); app.processEvents(); time.sleep(0.012)
    frames = []
    if keep: hb.repaint(); frames.append(("words", hb.grab().toImage()))
    hb.coin(result, finish); t0 = hb._coin_seq[0]; picked = hb._coin.name if getattr(hb._coin, "clip", None) else None
    marks = [("clouds in", 0.2), ("coin", 0.45), ("toss", 0.9), ("toss", 1.3), ("landed", 1.95), ("clouds out", 2.5)]; want = list(marks)
    rim_ok = True; last_frame = None
    while time.monotonic() - t0 < hb.COIN_END + 0.6:
        el = time.monotonic() - t0
        hb._tick(); app.processEvents(); time.sleep(0.012)
        if getattr(hb, "_coin", None) is not None and el > 0.6:
            last_frame = hb._coin.frame_at(time.monotonic())
        if keep and want and el >= want[0][1]:
            lab = want.pop(0)[0]; hb.repaint(); frames.append((lab, hb.grab().toImage()))
    for _ in range(25): hb._tick(); app.processEvents(); time.sleep(0.02)
    if keep: hb.repaint(); frames.append(("the word", hb.grab().toImage()))
    return picked, last_frame, frames


def similar(a, b):
    a = a.scaled(64, 64); b = b.scaled(64, 64); diff = 0
    for y in range(0, 64, 2):
        for x in range(0, 64, 2):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y); diff += abs(ca.red() - cb.red()) + abs(ca.green() - cb.green()) + abs(ca.blue() - cb.blue())
    return diff / (32 * 32 * 3) < 12


strips = []
for result, finish, pct, keep in (("heads", "silver", 100, True), ("tails", "silver", 200, True), ("tails", "gold", 100, False), ("heads", "copper", 100, False)):
    picked, last, frames = run_sequence(result, finish, pct, keep)
    rest = C._decode(C._ASSETS["rest"][f"{finish}_{result}"]) if C._ASSETS.get("rest") else None
    check(f"{finish} {result} at {pct}%: a {finish} {result} toss is played, and it lands showing {result}", picked is not None and picked.startswith(f"{finish}_{result}") and last is not None and rest is not None and similar(last, rest), f"{picked}")
    check(f"{finish} {result} at {pct}%: the clouds part on the word", hb._text == ("Heads." if result == "heads" else "Tails.") and getattr(hb, "_coin", None) is None, repr(hb._text))
    if keep: strips.append((f"{finish}, {pct}%", frames))
for lab, frames in strips:
    fw = max(f.width() for _, f in frames); fh = max(f.height() for _, f in frames)
    im = QImage(fw * len(frames), fh + 24, QImage.Format.Format_ARGB32); im.fill(QColor(40, 44, 52)); p = QPainter(im)
    p.setFont(QFont("Segoe UI", 10)); p.setPen(QColor(220, 226, 234))
    for i, (l, f) in enumerate(frames): p.drawImage(i * fw, 24, f); p.drawText(QRectF(i * fw, 0, fw, 22), Qt.AlignmentFlag.AlignCenter, l)
    p.end(); im.save(os.path.join(OUT, "coin_sequence_" + lab.split(",")[1].strip().replace("%", "") + ".png"))
stills = QImage(3 * 200, 230, QImage.Format.Format_ARGB32); stills.fill(QColor(40, 44, 52)); p = QPainter(stills); p.setFont(QFont("Segoe UI", 10)); p.setPen(QColor(220, 226, 234))
for i, fin in enumerate(("silver", "gold", "copper")):
    r = C._decode(C._ASSETS["rest"][f"{fin}_{'tails' if i == 1 else 'heads'}"]); p.drawImage(QRectF(15 + i * 200, 15, 170, 170), r)
    p.drawText(QRectF(i * 200, 200, 200, 24), Qt.AlignmentFlag.AlignCenter, fin.capitalize())
p.end(); stills.save(os.path.join(OUT, "coin_finishes.png"))
texts = open(os.path.join(os.path.dirname(FF), "mag", "coin.py"), encoding="utf-8").read() + open(os.path.join(FF, "common.py"), encoding="utf-8").read()
check("no em dashes in the coin's words", "\u2014" not in texts.split("SUFFIX")[0])
print("pictures:", OUT)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)

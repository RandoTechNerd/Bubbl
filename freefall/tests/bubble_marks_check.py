"""Paused and muted, as the bubble shows them (off screen, no lens needed): one short word ("Paused", "Muted") in a small
pill that turns into the small bubble with its sign within 1.2 s: two amber pause bars, or the microphone crossed out in
red. Carrying on shows a short "Listening" pill. Checked dark and clear, at 60, 100 and 200 percent, plus a frame strip
of the morph. (2026-12-18: "just say Pause and quickly have the pause text transform into the ||".)

Run: python tests\\bubble_marks_check.py [OUTDIR]       pictures of each go to OUTDIR (a temp folder if none)
"""
import os, sys, tempfile, time
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else tempfile.mkdtemp(prefix="bubbl_marks_")
os.makedirs(os.path.join(OUT, "appdata", "Bubbl"), exist_ok=True)
os.environ["APPDATA"] = os.path.join(OUT, "appdata"); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ.setdefault("FREEFALL_PORT", "47921")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import magnifier as M
from mag.base import ff_save
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv); fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


class SM:
    def __init__(self): self.d = {}
    def value(self, k, d=None): return self.d.get(k, d)
    def setValue(self, k, v): self.d[k] = v


class O: pass


o = O(); o.settings_manager = SM(); o.panel = None
hb = M.HomeBubble(o)


def settle(sec):
    t = time.time()
    while time.time() - t < sec: hb._tick(); app.processEvents(); time.sleep(0.012)


def colour_count(img, test):
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            if test(img.pixelColor(x, y)): n += 1
    return n


amber = lambda c: c.alpha() > 150 and c.red() > 220 and 150 < c.green() < 215 and c.blue() < 150
red = lambda c: c.alpha() > 150 and c.red() > 220 and c.green() < 140 and c.blue() < 150
from PyQt6.QtGui import QImage, QPainter, QColor
STRIP_T = (0.1, 0.4, 0.65, 0.8, 0.9, 1.0, 1.2)


def run(text, state, mark, keep=None):
    """Show one short word and follow it for 1.6 s: (widest it got, was it a pill early on, frames at STRIP_T)."""
    hb.set(text, state, 20.0, mark=mark); t0 = time.time(); widest = 0.0; pill = False; frames = []; want = list(STRIP_T)
    while time.time() - t0 < 1.6:
        hb._tick(); app.processEvents(); time.sleep(0.012); el = time.time() - t0
        widest = max(widest, hb._w)
        if 0.25 < el < 0.6 and hb._text and hb._w > hb.R * 2 + 10: pill = True
        if keep is not None and want and el >= want[0]:
            want.pop(0); hb.repaint(); frames.append(hb.grab().toImage())
    return widest, pill, frames


def strip(rows, path):
    """The morph, frame by frame: one row per change, left to right in time."""
    fw = max(f.width() for r in rows for f in r); fh = max(f.height() for r in rows for f in r)
    out = QImage(fw * len(STRIP_T), fh * len(rows), QImage.Format.Format_ARGB32); out.fill(QColor(40, 44, 52))
    p = QPainter(out)
    for i, r in enumerate(rows):
        for j, f in enumerate(r): p.drawImage(j * fw, i * fh, f)
    p.end(); out.save(path)


rows = []
for theme in ("dark", "clear"):
    for pct in (60, 100, 200):
        ff_save({"bubble": theme, "bubble_size": pct}); film = theme == "dark" and pct == 100
        for mark, word, look in (("paused", "Paused", amber), ("muted", "Muted", red)):
            widest, pill, frames = run(word, "muted", mark, keep=film)
            small = hb._w <= hb.R * 2 + 6 and not hb._text
            hb.repaint(); img = hb.grab().toImage(); found = colour_count(img, look)
            if film: rows.append(frames)
            if theme == "dark" and pct in (100, 200):
                hb.grab().save(os.path.join(OUT, f"small_{mark}_{pct}.png"))
            short = widest < hb.R * 2 + 170 * hb.k                     # a short pill, never the wide card with a sentence
            check(f"{theme} {pct}%: {mark}: a short \"{word}\" pill, then by 1.2 s the small bubble with its sign", pill and short and small and found > 3 and hb._mark == mark,
                  f"pill={pill} short={short} (widest {widest:.0f}) small={small} sign pixels={found} tip={hb.toolTip()[:24]!r}")
            check(f"{theme} {pct}%: {mark}: how to undo it is on hover", ("unpause" in hb.toolTip()) if mark == "paused" else ("unmute" in hb.toolTip() or "turn me back on" in hb.toolTip()))
        widest, pill, frames = run("Listening", "happy", None, keep=film)
        if film: rows.append(frames)
        check(f"{theme} {pct}%: carrying on: the sign goes, a short \"Listening\" pill, then the plain small bubble",
              hb._mark is None and hb.toolTip() == "" and pill and not hb._text and hb._w <= hb.R * 2 + 6, f"pill={pill} w={hb._w:.0f}")
strip(rows, os.path.join(OUT, "morph_strip.png")); print("frame strip:", os.path.join(OUT, "morph_strip.png"), "(rows: paused, muted, listening; at", ", ".join(f"{t}s" for t in STRIP_T) + ")")
print("pictures:", OUT)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)

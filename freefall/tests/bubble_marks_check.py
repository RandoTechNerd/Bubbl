"""Paused and muted, as the bubble shows them (off screen, no lens needed): the sentence shows for a moment, then the
bubble goes small again and keeps its sign until it is over: two amber pause bars, or the microphone crossed out in red.
Checked dark and clear, at 60, 100 and 200 percent. (2026-12-18: "Paused..." stayed a full card for good.)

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
for theme in ("dark", "clear"):
    for pct in (60, 100, 200):
        ff_save({"bubble": theme, "bubble_size": pct})
        for mark, sentence, look in (("paused", "Paused. Click me the same way to carry on.", amber), ("muted", "Muted. Double-click me, or say Hey Bubbl, unmute.", red)):
            hb.set(sentence, "muted", 20.0, mark=mark); settle(0.8)
            card = hb._w > hb.R * 2 + 20
            settle(2.6)
            small = hb._w <= hb.R * 2 + 6 and not hb._text
            hb.repaint(); img = hb.grab().toImage(); found = colour_count(img, look)
            if theme == "dark" and pct in (100, 200):
                hb.grab().save(os.path.join(OUT, f"small_{mark}_{pct}.png"))
            check(f"{theme} {pct}%: {mark}: the sentence shows, then the bubble is small again with its sign", card and small and found > 3 and hb._mark == mark,
                  f"card={card} small={small} sign pixels={found} tip={hb.toolTip()[:20]!r}")
        hb.set("Listening again.", "happy", 6.0); settle(0.5)
        check(f"{theme} {pct}%: carrying on takes the sign away at once", hb._mark is None and hb.toolTip() == "")
print("pictures:", OUT)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)

"""Clicks beside the bubble reach what is under it (2026-12-23, on a Mac: the bubble's big, mostly see-through window caught
clicks on the browser and the Claude app under it, and a double-click there muted Bubbl):
  * the bubble takes a click over what it has drawn (the small bubble, an open reply), and not out in the empty window;
  * while it is dragged, it keeps the pointer;
  * on a Mac, the window really is told to let the clicks through, and to take them again (a real, see-through window).
Run: python tests/click_through_check.py"""
import os, sys, tempfile, time, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if len(sys.argv) > 1 and sys.argv[1] == "--mac-window":
    # A real window on screen (no offscreen platform): a see-through, frameless one, as the bubble's.
    import ctypes, objc
    from PyQt6.QtWidgets import QApplication, QWidget
    from PyQt6.QtCore import Qt
    app = QApplication(sys.argv); w = QWidget()
    w.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    w.setGeometry(0, 0, 20, 20); w.show(); app.processEvents()
    nsw = objc.objc_object(c_void_p=ctypes.c_void_p(int(w.winId()))).window()
    nsw.setIgnoresMouseEvents_(True); app.processEvents(); a = bool(nsw.ignoresMouseEvents())
    nsw.setIgnoresMouseEvents_(False); app.processEvents(); b = bool(nsw.ignoresMouseEvents())
    w.close(); print("OK" if (a and not b) else f"BAD {a} {b}"); sys.exit(0)

os.environ["APPDATA"] = tempfile.mkdtemp(); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"))
sys.path.insert(0, ROOT)
import magnifier as M
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPoint
app = QApplication(sys.argv); fails = []
def check(n, ok): print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)
class SM:
    def value(self, k, d=None): return d
class O: pass
o = O(); o.settings_manager = SM(); o.picture = M.PicturePanel(o); o.video = M.VideoPanel(o); o.shelf = None
M.ff_save({"muted": False, "paused": False})
hb = M.HomeBubble(o); o.home = hb; o.panel = M.BubblePanel(o); hb.show()
def ticks(n=60):
    for _ in range(n): hb._tick(); hb.repaint(); app.processEvents(); time.sleep(0.005)
ticks()
at = lambda x, y: hb._takes_click_at(hb.mapToGlobal(QPoint(int(x), int(y))))
c = hb._c
check("a click on the small bubble is the bubble's", at(c.x(), c.y()))
check("a click in the empty window beside it is not (far left)", not at(10, c.y()))
check("nor far right", not at(hb.width() - 10, c.y()))
check("nor high above it", not at(c.x(), 10))
check("nor just past its edge (two radii out)", not at(c.x() + hb.R * 2.2, c.y()))
hb.set("Right now it is 34 degrees and cloudy. Today: high 36, low 32, and a small chance of rain later on.", "happy", 30.0); ticks()
card = hb._card.translated(-hb.x(), -hb.y())
check("an open reply takes a click on its words", at(card.center().x(), card.center().y()))
check("and near its corner", at(card.left() + 3, card.top() + 3))
check("but not well above the reply", card.top() < 40 or not at(card.center().x(), card.top() - 40))
check("nor well to its side", card.left() < 60 or not at(card.left() - 60, card.center().y()))
hb._drag = QPoint(0, 0)
check("while dragged, the bubble keeps the pointer anywhere", at(10, 10))
hb._drag = None
if sys.platform == "darwin":
    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    r = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), "--mac-window"], capture_output=True, text=True, env=env, timeout=60)
    check("a real Mac window is told to let clicks through, then to take them again", r.stdout.strip().endswith("OK"))
    if not r.stdout.strip().endswith("OK"): print(r.stdout[-400:], r.stderr[-800:])
else: print("SKIP the real-window part: not a Mac")
print("ALL PASS" if not fails else f"FAILED: {fails}"); sys.exit(1 if fails else 0)

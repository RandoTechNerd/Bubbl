"""Clicks on the bubble's words, offscreen with a throwaway settings file (2026-12-23: a reply sat over a "Continue" button
in a Google sign-in, and every try at the button muted or unmuted Bubbl):
  * a click on the words puts them away, so the next click reaches what they covered; nothing is muted;
  * a double-click on the words does the same, never mute;
  * once the bubble is small again, a double-click mutes and unmutes as before, and so it does on the short "Listening" pill.
Run: python tests/card_click_check.py"""
import os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"))
sys.path.insert(0, ROOT)
import magnifier as M
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPointF, Qt, QEvent
from PyQt6.QtGui import QMouseEvent
app = QApplication(sys.argv); fails = []
def check(n, ok): print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)
class SM:
    def value(self, k, d=None): return d
class O: pass
o = O(); o.settings_manager = SM(); o.picture = M.PicturePanel(o); o.video = M.VideoPanel(o); o.shelf = None
M.ff_save({"muted": False, "paused": False})
hb = M.HomeBubble(o); o.home = hb; o.panel = M.BubblePanel(o)
def ticks(n=60):
    for _ in range(n): hb._tick(); app.processEvents(); time.sleep(0.005)
def ev(kind, pos):
    return QMouseEvent(kind, pos, hb.mapToGlobal(pos), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
def click(pos): hb.mousePressEvent(ev(QEvent.Type.MouseButtonPress, pos)); hb.mouseReleaseEvent(ev(QEvent.Type.MouseButtonRelease, pos))
def dbl(pos):
    click(pos); hb.mouseDoubleClickEvent(ev(QEvent.Type.MouseButtonDblClick, pos)); hb.mouseReleaseEvent(ev(QEvent.Type.MouseButtonRelease, pos)); hb._dbl_at = 0.0
def reply(): hb.set("Right now it is 34 degrees and cloudy. Today: high 36, low 32, and a small chance of rain later on.", "happy", 30.0); ticks()
reply(); check(f"a reply opens the bubble into words ({hb._w:.0f} wide)", hb._words_open())
click(hb._c); ticks()
check("one click on the words puts them away", not hb._text and not hb._words_open())
check("and nothing was muted or paused", not M.ff_load().get("muted") and not M.ff_load().get("paused"))
reply(); dbl(hb._c); ticks()
check("a double-click on the words puts them away too, and does not mute", not hb._text and not M.ff_load().get("muted"))
time.sleep(QApplication.doubleClickInterval() / 1000.0 + 0.2); ticks()
dbl(hb._c); ticks()
check("the small bubble: a double-click mutes, as before", M.ff_load().get("muted") is True)
time.sleep(QApplication.doubleClickInterval() / 1000.0 + 0.1)
dbl(hb._c)
check(f"double-click again unmutes ({hb._text!r} shows)", M.ff_load().get("muted") is False)
ticks(5); time.sleep(QApplication.doubleClickInterval() / 1000.0 + 0.1)
dbl(hb._c)
check("a double-click while 'Listening' still shows mutes (that pill is the bubble's own)", M.ff_load().get("muted") is True)
print("ALL PASS" if not fails else "FAILED " + ", ".join(fails)); os._exit(1 if fails else 0)

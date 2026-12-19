"""Bubble clicks and the Settings wheel, offscreen with a throwaway settings file:
  * the mouse wheel over a drop-down or slider in Settings scrolls the page and changes nothing (it once turned double- and
    triple-click to Nothing while scrolling);
  * a double-click set to "Pause, or carry on" pauses, and the next double-click carries on, on the plain bubble and while
    a picture is showing in it (the picture steps aside so "Paused" can be seen), and it never fires the picture's icons.
Run: python tests\\clicks_check.py"""
import os, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(); os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.makedirs(os.path.join(os.environ["APPDATA"], "Bubbl"))
sys.path.insert(0, ROOT)
import magnifier as M
from PIL import Image
from PyQt6.QtWidgets import QApplication, QComboBox, QSlider
from PyQt6.QtCore import QPointF, QPoint, Qt, QEvent
from PyQt6.QtGui import QWheelEvent, QMouseEvent
app = QApplication(sys.argv); fails = []
def check(n, ok): print(("PASS " if ok else "FAIL ") + n); ok or fails.append(n)
class SM:
    def value(self, k, d=None): return d
class O: pass
o = O(); o.settings_manager = SM(); o.picture = M.PicturePanel(o); o.video = M.VideoPanel(o); o.home = type("H", (), {"isVisible": lambda s: False})(); o.shelf = None
M.ff_save({"click_double": "pause", "click_triple": "mute", "click_middle": "notes"})
bp = M.BubblePanel(o); o.panel = bp; bp.open("settings"); bp._t0 = 0
for _ in range(5): app.processEvents()
cb = bp.c_clicks["click_double"]; bar = bp._scroll_area().verticalScrollBar(); bar.setValue(0)
def wheel(w, dy=-120):
    ev = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, dy), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(w, ev)
for _ in range(6): wheel(cb)
check(f"wheel over the Double-click box: unchanged ({M.ff_load().get('click_double')}), page scrolled ({bar.value()})", M.ff_load().get("click_double") == "pause" and cb.currentData() == "pause" and bar.value() > 0)
v0 = bp.s_speed.value(); [wheel(bp.s_speed, 120) for _ in range(4)]
check("wheel over a slider: unchanged", bp.s_speed.value() == v0)
cb.setFocus(); app.processEvents(); wheel(cb)
check("clicked into, the box does take the wheel (on purpose)", M.ff_load().get("click_double") != "pause" or not cb.hasFocus())
M.ff_save({"click_double": "pause"}); bp._load()
# double-click on the bubble
hb = M.HomeBubble(o); o.home = hb
def dbl():
    hb.mouseDoubleClickEvent(None); hb._dbl_at = 0.0          # each double-click on its own (no third click straight after)
dbl(); check(f"double-click pauses: straight to the pause bars, no word ({hb._text!r})", M.ff_load().get("paused") is True and hb._mark == "paused" and not hb._text)
dbl(); check("double-click again carries on", M.ff_load().get("paused") is False and hb._text.startswith("Listening"))
pic = os.path.join(os.environ["APPDATA"], "p.png"); Image.new("RGB", (400, 300), (200, 120, 40)).save(pic)
hb.show_media("picture", pic, "a cactus planter", "Made in 9 s")
for _ in range(40): hb._tick(); app.processEvents(); time.sleep(0.01)
clip_before = QApplication.clipboard().image().isNull()
r = hb._mhits[1][0].center() if getattr(hb, "_mhits", None) else QPointF(0, 0)
dbl()
check("with a picture in the bubble: double-click pauses, the picture steps aside, the pause bars show", M.ff_load().get("paused") is True and hb._media is None and hb._mark == "paused")
check("and no picture icon fired (nothing copied)", QApplication.clipboard().image().isNull() == clip_before)
dbl(); check("double-click again carries on", M.ff_load().get("paused") is False)
print("ALL PASS" if not fails else "FAILED " + ", ".join(fails)); os._exit(1 if fails else 0)

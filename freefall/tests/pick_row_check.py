"""The buttons beside a question of Bubbl's: they show above the bubble, a click says its words to Bubbl, and they go away by
themselves, when answered aloud, and when paused. And the two settings that go with them. The real windows, off screen, on a
test port. Run: python tests/pick_row_check.py"""
import os, sys, tempfile, time
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_picks_"); os.environ.setdefault("FREEFALL_PORT", "47859"); os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.environ.setdefault("FREEFALL_INSTANCE", ".picks")
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.dirname(ROOT), ROOT]; os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
app = QApplication([])
import magnifier
from mag.base import ff_load, ff_save
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else ""), flush=True); ok or bad.append(name)
def go(s):
    end = time.time() + s
    while time.time() < end: app.processEvents(); time.sleep(0.01)
m = magnifier.Magnifier(); go(0.3); tell = m._remote_handle
ITEMS = [["Do it", "do it"], ["Show me how", "show me how"], ["Just answer", "just answer"]]
tell({"cmd": "picks", "items": []}); check("putting them away before there are any is harmless", getattr(m, "_picks", None) is None)
m.home.set("Should I do it, show you how, or just answer?", "heard", 30); tell({"cmd": "picks", "items": ITEMS, "ttl": 30}); go(1.2); row = m._picks
left, top = m.home._box(m.home._w, max(m.home._h, m.home.R * 2), m.home.R, m.home._c); words_top = m.home.y() + top
check("three buttons, wholly on screen, clear of the words", row.isVisible() and len(row.boxes) == 3 and app.primaryScreen().availableGeometry().contains(row.geometry()) and (row.geometry().bottom() < words_top or row.y() > words_top + m.home._h), row.geometry())
QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=row.boxes[1].center().toPoint()); req = ff_load().get("ui_request") or {}
check("a click says its words, once, and the row goes", req.get("text") == "show me how" and time.time() - req.get("t", 0) < 5 and not row.isVisible(), req)
tell({"cmd": "picks", "items": ITEMS, "ttl": 30}); go(0.2); tell({"cmd": "picks", "items": []}); check("answered aloud: they go", not row.isVisible())
tell({"cmd": "picks", "items": ITEMS, "ttl": 3}); go(0.3); up = row.isVisible(); row.until = 0; go(0.3); check("no answer: they go by themselves", up and not row.isVisible())
tell({"cmd": "picks", "items": ITEMS, "ttl": 30}); ff_save({"paused": True}); m.home.set("Paused", "muted", 5); go(0.4); check("paused: they go", not row.isVisible()); ff_save({"paused": False}); m.home.set("", "idle", 5)
ff_save({"unclear_help": "show"}); m.panel.open("settings"); go(0.3); c = m.panel.c_unclear
check("Settings shows what was said aloud", c.currentText() == "Show me how" and m.panel.c_city.isChecked(), c.currentText())
c.setCurrentIndex(0); c.activated.emit(0); check("and 'Ask me' brings the question back", ff_load().get("unclear_help") == "", ff_load())
m.panel.c_city.click(); check("the city box turns the look-up off", ff_load().get("guess_city") is False, ff_load())
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}", flush=True); os._exit(1 if bad else 0)

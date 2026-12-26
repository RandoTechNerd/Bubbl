"""The permissions page (mag/permissions.py) with pretend switches: nothing real is asked for or turned on.
Run: python tests/permissions_check.py [folder for pictures]"""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.dirname(ROOT), ROOT]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("BUBBL_PLATFORM", "fake"); os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
app = QApplication([])
from mag import permissions as pg
from platforms import P
import freefall, zoomer

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra and not ok else "")); ok or fails.append(name)

NAMES = {"microphone": ("Microphone", "to hear you"), "accessibility": ("Accessibility", "to read windows, click, type and move windows"),
         "screen": ("Screen Recording", "to see window names and take pictures of the screen"), "input": ("Input Monitoring", "for the Ctrl taps (pause, mute) and push to talk")}
here = dict.fromkeys(NAMES, False); here["microphone"] = None; new = dict(here); asked, reopened, quits = [], [], []; name = ["Bubbl"]
P.permissions = lambda: [{"key": k, "name": n, "why": w, "ok": here[k], "app": name[0]} for k, (n, w) in NAMES.items()]
P.fresh_permissions = lambda: dict(new)
P.request_permission = asked.append
P.reopen_app = lambda: reopened.append(1) or True
P.later_permissions = lambda: "macOS asks for the rest the first time you use them."
class Owner:
    def quit_bubbl(self): quits.append(1)

def spin(s):
    end = time.time() + s
    while time.time() < end: app.processEvents(); time.sleep(0.01)
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None
def shot(n):
    if OUT: os.makedirs(OUT, exist_ok=True); spin(0.1); card.grab().save(os.path.join(OUT, n + ".png"))

check("nothing to ask for (Windows): no page", (lambda keep: (setattr(P, "permissions", lambda: []), pg.show_card(), setattr(P, "permissions", keep))[1] is False)(P.permissions))
check("the page opens, and says so when asked", pg.show_card(Owner()) and pg.is_open())
card = pg._CARD[0]; spin(0.3); shot("1_start")
check("it says up front how many there are", "4 switches" in card.title.text() and "all 4" in card.intro.text() and card.b_go.text() == "Start", card.title.text())
check("every one has its reason and a button", len(card.rows) == 4 and all(NAMES[k][1] in t.text() and not b.isHidden() for k, (_, t, b) in card.rows.items()))
card.b_go.click(); check("Start asks for the first", asked == ["microphone"], asked)
here["microphone"] = new["microphone"] = True; card.refresh(); spin(1.2)
check("turned on: ticked, and on to the next by itself", asked == ["microphone", "accessibility"] and card.rows["microphone"][2].isHidden() and "1 of 4" in card.title.text(), f"{asked} {card.title.text()}")
here["accessibility"] = new["accessibility"] = True; card.refresh(); spin(1.2); shot("2_half")
new["screen"] = True; card.refresh(); spin(0.3); card.refresh(); spin(1.2)
check("a switch only a fresh copy sees counts as on, and says it needs a reopen", card.states["screen"] == pg.LATER and "opened again" in card.rows["screen"][1].text() and asked[-1] == "input", f"{card.states} {asked}")
new["input"] = True; card.refresh(); spin(0.3); card.refresh(); shot("3_last")
check("all on: one last step, nothing more asked", "last step" in card.title.text() and card.b_go.text() == "Reopen Bubbl" and len(asked) == 4, card.title.text())
card.b_go.click(); check("Reopen closes Bubbl and opens it again, once", reopened == [1] and quits == [1])
here.update(new); pg._CARD.clear(); pg.show_card(Owner()); card = pg._CARD[0]; spin(0.2); shot("4_all_set")
check("all on from the start: nothing to do, no reopen", card.title.text() == "All set" and card.b_go.isHidden() and card.b_close.text() == "Close")
here["screen"] = new["screen"] = False; name[0] = "Terminal"; card.refresh(); spin(0.1)
check("one turned off again is shown, by the name of the app that has it", "3 of 4" in card.title.text() and "Terminal" in card.intro.text())
card.b_go.click(); n = len(asked); spin(0.2); card.b_close.click(); spin(1.8); check("Later closes it and it stops asking", not pg.is_open() and len(asked) == n and not card.timer.isActive())
import magnifier, inspect
from PyQt6.QtWidgets import QMenu, QWidget
src = inspect.getsource(magnifier); line = next(l for l in src.splitlines() if 'addAction("Bubbl settings"' in l); opened = []
class Lens:                                       # the icon's own menu line, run on a stand-in lens
    tray_dummy = QWidget(); tray = type("Tray", (), {"setContextMenu": lambda s, m: None, "show": lambda s: None})()
    panel = type("Panel", (), {"open": lambda s, page: opened.append("bubbl " + page)})()
    show_settings = lambda s, *a: opened.append("lens"); emergency_exit = lambda s, *a: opened.append("exit")
    def _permissions_item(s): next(f for n, f in inspect.getmembers(magnifier, inspect.isclass) if hasattr(f, "_permissions_item"))._permissions_item(s)
lens = Lens(); exec(line.strip(), {"QMenu": QMenu, "self": lens})
names = [a.text() for a in lens.menu.actions() if a.text()]; [a.trigger() for a in lens.menu.actions() if a.text() in ("Bubbl settings", "OK Zoomer settings", "Exit")]
check("the menu bar icon leads to Bubbl's settings and to OK Zoomer's", names == ["Bubbl settings", "OK Zoomer settings", "Mac permissions", "Exit"] and opened == ["bubbl settings", "lens", "exit"], f"{names} {opened}")
said = freefall.OUR_PERMISSIONS
check("the words that open it", all(said.match(t) for t in ("permissions", "show permissions", "check my permissions", "open the mac permissions", "fix permissions", "show me bubbl's permissions", "what permissions do you need")))
check("and not other people's", not any(said.match(t) for t in ("change the permissions on this file", "open chrome permissions", "who has permissions")))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(bool(fails))

"""The permissions page (a Mac asks for these; Windows does not): shown first thing on a new Mac, before the setup chat, and
again whenever one is off. It says up front how many switches there are and why, counts them, and walks through them: press the
one button, turn on the switch in the page of System Settings that opens, and it goes on to the next by itself.

macOS tells a program that is already running nothing about some switches (Screen Recording, Input Monitoring) until it is
opened again. So the page also asks a fresh copy (P.fresh_permissions), and a switch that is on but not counting yet says so,
with a button at the end that closes Bubbl and opens it again."""
import threading
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCursor, QGuiApplication
from mag.base import PANEL_QSS, P, log_msg

ON, LATER, OFF = "on", "later", "off"          # allowed; allowed, once Bubbl is opened again; not allowed yet
MARKS = {ON: ("✓", "#5EE6A8"), LATER: ("✓", "#7DD3FC"), OFF: ("•", "#F6C35B")}
GO = "QPushButton { background:#7DD3FC; color:#0B1420; border:none; font-weight:700; padding:9px 24px; border-radius:13px; } QPushButton:hover { background:#A5E2FF; }"


class PermissionsCard(QWidget):
    def __init__(self, owner=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.owner = owner; self.fresh = {}; self._asking = False; self.walking = False; self.waiting_for = None; self.was_off = False
        self.setWindowTitle("Set up Bubbl on this Mac"); self.setObjectName("permcard"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(PANEL_QSS + "QWidget#permcard { background:#0F1724; } QPushButton { border-radius:12px; }")
        v = QVBoxLayout(self); v.setContentsMargins(26, 20, 26, 20); v.setSpacing(10)
        top = QHBoxLayout(); self.title = QLabel(""); self.title.setObjectName("title"); top.addWidget(self.title); top.addStretch()
        x = QPushButton("Later"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top); self.b_close = x
        self.intro = QLabel(""); self.intro.setWordWrap(True); self.intro.setTextFormat(Qt.TextFormat.RichText); self.intro.setStyleSheet("color:#C9D4E3;"); v.addWidget(self.intro)
        self.rows = {}
        for p in P.permissions():
            row = QHBoxLayout(); row.setSpacing(10)
            mark = QLabel(""); mark.setFixedWidth(24); mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text = QLabel(""); text.setTextFormat(Qt.TextFormat.RichText); text.setWordWrap(True)
            b = QPushButton("Turn on"); b.clicked.connect(lambda _, k=p["key"]: self._ask(k))
            row.addWidget(mark); row.addWidget(text, 1); row.addWidget(b); v.addLayout(row); self.rows[p["key"]] = (mark, text, b)
        self.b_go = QPushButton(""); self.b_go.setStyleSheet(GO); self.b_go.clicked.connect(self._go)
        line = QHBoxLayout(); line.addStretch(); line.addWidget(self.b_go); line.addStretch(); v.addSpacing(4); v.addLayout(line)
        self.note = QLabel(""); self.note.setWordWrap(True); self.note.setTextFormat(Qt.TextFormat.RichText); self.note.setStyleSheet("color:#8D9BB0; font-size:9pt;"); v.addWidget(self.note)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh)
        self.setFixedWidth(580)

    # ---- what is on
    def _states(self, perms):
        return {p["key"]: ON if p["ok"] is True else LATER if self.fresh.get(p["key"]) is True else OFF for p in perms}

    def _look_fresh(self):
        """Ask a fresh copy of Bubbl what it is allowed, away from the window's own thread, one question at a time."""
        if self._asking: return
        self._asking = True
        def ask():
            try: self.fresh = P.fresh_permissions() or {}
            except Exception as e: log_msg(f"PERMISSIONS: fresh look: {type(e).__name__}: {e}")
            finally: self._asking = False
        threading.Thread(target=ask, daemon=True).start()

    # ---- the buttons
    def _ask(self, key):
        self.waiting_for = key; self._aside()
        try: P.request_permission(key)
        except Exception as e: log_msg(f"PERMISSIONS: {key}: {e}")

    def _go(self):
        """The one button: the next switch that is off, or, with all of them on, close Bubbl and open it again."""
        off = [k for k, s in self.states.items() if s == OFF]
        if off: self.walking = True; self._ask(off[0]); return
        if self.reopen and P.reopen_app():
            self.b_go.setEnabled(False); self.b_go.setText("Opening again...")
            quit_ = getattr(self.owner, "quit_bubbl", None)
            if quit_: quit_()
            return
        self.hide()

    def _aside(self):
        """Out of the way of System Settings, which opens in the middle: over to the right, still in sight."""
        scr = self.screen() or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
        self.move(a.right() - self.width() - 24, a.top() + 40)

    # ---- the words
    def refresh(self):
        try: perms = P.permissions()
        except Exception as e: log_msg(f"PERMISSIONS: {e}"); return
        app = perms[0]["app"] if perms else "this app"; own = app.startswith("Bubbl")      # Bubbl.app itself; run from source it is Terminal or whatever started it
        self.states = st = self._states(perms); off = [k for k, s in st.items() if s == OFF]; n = len(st); on = n - len(off)
        if any(p["ok"] is not True for p in perms): self.was_off = True; self._look_fresh()
        for p in perms:
            if p["key"] not in self.rows: continue
            mark, text, b = self.rows[p["key"]]; s = st[p["key"]]
            mark.setText(MARKS[s][0]); mark.setStyleSheet(f"color:{MARKS[s][1]}; font-size:15pt; font-weight:700;")
            why = p["why"] + (". <span style='color:#7DD3FC'>On, once Bubbl is opened again.</span>" if s == LATER else "")
            text.setText(f"<b>{p['name']}</b><br><span style='color:#8D9BB0'>{why}</span>"); b.setVisible(s == OFF)
        if self.waiting_for and st.get(self.waiting_for) != OFF:                  # that one is done: on to the next by itself
            self.waiting_for = None
            if self.walking and off: QTimer.singleShot(900, self._go)
        self.reopen = own and self.was_off and not off; self.b_close.setText("Later" if off or self.reopen else "Close")
        if off:
            self.title.setText(f"{n} switches to turn on" if not on else f"{on} of {n} on")
            self.intro.setText(f"A Mac asks before an app can hear you, see the screen or press keys, so Bubbl needs all {n} of these. It takes about a minute, once. "
                               + ("For each one, turn on <b>" + app + "</b> in the page that opens. I'll go on to the next." if own else
                                  f"Bubbl runs inside <b>{app}</b> here, so <b>{app}</b> is the name to turn on."))
            self.b_go.setText("Start" if not on else "Turn on the next one"); self.b_go.setVisible(True)
            self.note.setText("Bubbl's switch is already on, but it still says off here? That happens after an update: turn it off and on again.<br>"
                              "If macOS offers to quit and reopen, choose Later until all of them are on." if own else
                              f"Some only count after {app} is quit and opened again.")
        elif self.reopen or LATER in st.values():
            self.title.setText("All on. One last step")
            self.intro.setText("Bubbl has to be opened again for the switches to count." if own else f"Quit {app} and open it again for the switches to count, then start Bubbl.")
            self.b_go.setText("Reopen Bubbl" if own else "Got it"); self.b_go.setVisible(True); self.note.setText("")
        else:
            self.title.setText("All set"); self.intro.setText(f"All {n} switches are on."); self.b_go.setVisible(False); self.note.setText("")
        if self.states and not off:
            self.note.setText(P.later_permissions())
        lay = self.layout(); lay.activate(); self.setFixedHeight(lay.heightForWidth(self.width()) if lay.hasHeightForWidth() else lay.sizeHint().height())

    def show_centered(self):
        self.walking = False; self.waiting_for = None; self.refresh()
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
        self.move(a.center().x() - self.width() // 2, a.center().y() - self.height() // 2)
        self.show(); self.raise_(); self.timer.start(1500)

    def hideEvent(self, e):
        self.timer.stop(); super().hideEvent(e)


_CARD = []


def show_card(owner=None):
    """Show the page (one, made once). False when the system asks for nothing (Windows)."""
    if not P.permissions(): return False
    if not _CARD: _CARD.append(PermissionsCard(owner))
    _CARD[0].show_centered(); return True


def is_open():
    return bool(_CARD) and _CARD[0].isVisible()

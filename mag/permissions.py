"""The permissions card (a Mac asks for these; Windows does not): what Bubbl needs the system to allow, which are on,
a button for each that is not, and the app they are given to. It checks again every second and a half, so a switch
turned on in System Settings shows here at once; when everything is on it says so and goes."""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCursor, QGuiApplication
from mag.base import PANEL_QSS, P, log_msg


class PermissionsCard(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Bubbl needs your OK"); self.setObjectName("permcard"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(PANEL_QSS + "QWidget#permcard { background:#0F1724; border-radius:18px; }")
        v = QVBoxLayout(self); v.setContentsMargins(24, 18, 24, 18); v.setSpacing(8)
        top = QHBoxLayout(); self.title = QLabel("A few permissions"); self.title.setObjectName("title"); top.addWidget(self.title); top.addStretch()
        x = QPushButton("Close"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        self.intro = QLabel(""); self.intro.setWordWrap(True); self.intro.setStyleSheet("color:#C9D4E3;"); v.addWidget(self.intro)
        self.rows = {}
        for p in P.permissions():
            row = QHBoxLayout(); row.setSpacing(10)
            mark = QLabel(""); mark.setFixedWidth(22); mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text = QLabel(f"<b>{p['name']}</b><br><span style='color:#8D9BB0'>{p['why']}</span>"); text.setTextFormat(Qt.TextFormat.RichText); text.setWordWrap(True)
            b = QPushButton("Allow"); b.clicked.connect(lambda _, k=p["key"]: self._ask(k))
            row.addWidget(mark); row.addWidget(text, 1); row.addWidget(b); v.addLayout(row); self.rows[p["key"]] = (mark, b)
        self.note = QLabel(""); self.note.setWordWrap(True); self.note.setStyleSheet("color:#8D9BB0; font-size:9pt;"); v.addWidget(self.note)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self._done_at = None
        self.setMinimumWidth(520); self.resize(560, 120 + 62 * len(self.rows))

    def _ask(self, key):
        try: P.request_permission(key)
        except Exception as e: log_msg(f"PERMISSIONS: {key}: {e}")

    def refresh(self):
        try: perms = P.permissions()
        except Exception as e: log_msg(f"PERMISSIONS: {e}"); return
        app = perms[0]["app"] if perms else "this app"
        missing = [p for p in perms if p["ok"] is not True]
        for p in perms:
            mark, b = self.rows.get(p["key"], (None, None))
            if mark is None: continue
            ok = p["ok"] is True
            mark.setText("✓" if ok else "•"); mark.setStyleSheet(f"color:{'#5EE6A8' if ok else '#F6C35B'}; font-size:15pt; font-weight:700;")
            b.setVisible(not ok); b.setText("Allow" if p["ok"] is None else "Open Settings")
        if missing:
            self.title.setText("A few permissions"); self._done_at = None
            self.intro.setText(f"macOS asks before an app can hear you, see the screen or press keys. Bubbl runs inside <b>{app}</b>, "
                               f"so that is the name to switch on in System Settings > Privacy & Security.")
            self.intro.setTextFormat(Qt.TextFormat.RichText)
            self.note.setText(f"Press Allow, then turn on {app} in the page that opens. Some only count after {app} is quit and "
                              f"opened again: if a switch is on here but Bubbl still cannot do it, restart {app} and Bubbl.")
        else:
            self.title.setText("All set"); self.intro.setText("Everything Bubbl needs is allowed."); self.note.setText("")
            if self._done_at is None: self._done_at = 0
            self._done_at += 1
            if self._done_at >= 2: self.timer.stop(); QTimer.singleShot(1500, self.hide)

    def show_centered(self):
        self.refresh()
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
        self.move(a.center().x() - self.width() // 2, a.center().y() - self.height() // 2)
        self.show(); self.raise_(); self.timer.start(1500)


_CARD = []


def show_card():
    """Show the card (one, made once). False when the system asks for nothing (Windows)."""
    if not P.permissions(): return False
    if not _CARD: _CARD.append(PermissionsCard())
    _CARD[0].show_centered(); return True

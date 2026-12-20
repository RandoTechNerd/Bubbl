"""The short card at the end of setup (and the same words in Settings > Privacy): what Bubbl listens for, what it keeps,
what it sends, and where to find more. Four lines and three links."""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QCursor, QGuiApplication
from mag.base import PANEL_QSS, READY_LINES, SITE_URL, CONTACT_URL, BUBBL_VERSION


def fill(layout, owner, on_any=None):
    """The lines and the FAQ · bubbl.my · Contact row, added to a layout (the card, or the Settings page)."""
    for line in READY_LINES:
        l = QLabel(line); l.setWordWrap(True); layout.addWidget(l)
    row = QHBoxLayout(); row.setSpacing(8)
    for label, act in (("FAQ", lambda: owner.panel.open("faq") if getattr(owner, "panel", None) else None),
                       ("bubbl.my", lambda: QDesktopServices.openUrl(QUrl(SITE_URL))),
                       ("Contact", lambda: QDesktopServices.openUrl(QUrl(CONTACT_URL)))):
        b = QPushButton(label); b.clicked.connect(lambda _, a=act: (a(), on_any() if on_any else None)); row.addWidget(b)
    row.addStretch(); layout.addLayout(row)


class ReadyCard(QWidget):
    def __init__(self, owner):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(f"Bubbl {BUBBL_VERSION} is set up"); self.setObjectName("readycard"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(PANEL_QSS + "QWidget#readycard { background:#0F1724; }")
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(7)
        top = QHBoxLayout(); t = QLabel("All set"); t.setObjectName("title"); top.addWidget(t)
        ver = QLabel(f"Bubbl {BUBBL_VERSION}"); ver.setStyleSheet("color:#8D9BB0; font-size:9pt; padding-top:8px;"); top.addWidget(ver); top.addStretch()
        x = QPushButton("Close"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        fill(v, owner)
        self.resize(520, 250)

    def show_near_cursor(self):
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
        self.move(a.center().x() - self.width() // 2, a.center().y() - self.height() // 2); self.show(); self.raise_()


_CARD = []


def show_card(owner):
    if not _CARD: _CARD.append(ReadyCard(owner))
    _CARD[0].show_near_cursor(); return _CARD[0]

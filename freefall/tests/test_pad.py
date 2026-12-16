"""A small window with named controls, for testing FreeFall without touching real apps.
Every click and text change is appended to the log file given as the first argument."""
import sys
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QApplication, QCheckBox, QGridLayout, QLabel, QLineEdit, QPushButton, QWidget)

log_path = sys.argv[1] if len(sys.argv) > 1 else "test_pad.log"


def log(msg):
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")


STYLE = """
QWidget { background:#06080C; color:#EEF3F9; font-family:'Segoe UI'; font-size:10.5pt; }
QLabel#status { color:#8D9BB0; }
QPushButton { background:#0D1118; border:1px solid #2A3550; border-radius:14px; padding:6px 14px; }
QPushButton:hover { border-color:#7DD3FC; background:#121A26; }
QPushButton:pressed { background:#1A2434; }
QLineEdit { background:#0D1118; border:1px solid #2A3550; border-radius:12px; padding:8px 12px; selection-background-color:#7DD3FC; selection-color:#06080C; }
QLineEdit:focus { border-color:#7DD3FC; }
QCheckBox { spacing:9px; }
QCheckBox::indicator { width:15px; height:15px; border-radius:5px; border:1.5px solid #7DD3FC; background:transparent; }
QCheckBox::indicator:checked { background:#7DD3FC; }
"""

app = QApplication(sys.argv)
app.setStyleSheet(STYLE)
import os
from PyQt6.QtGui import QIcon
_icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bubble.png")
if os.path.exists(_icon):
    app.setWindowIcon(QIcon(_icon))
w = QWidget()
w.setWindowTitle("FreeFall Test Pad")
w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
grid = QGridLayout(w)
grid.setContentsMargins(24, 24, 24, 24)
grid.setSpacing(14)
status = QLabel("Nothing clicked yet")
status.setObjectName("status")
grid.addWidget(status, 0, 0, 1, 3)
for i, name in enumerate(["Save", "Save As", "Cancel", "Export", "Delete", "Settings"]):
    b = QPushButton(name)
    b.setMinimumSize(130, 44)
    b.clicked.connect(lambda _, n=name: (log(f"CLICK {n}"), status.setText(f"Clicked: {n}")))
    grid.addWidget(b, 1 + i // 3, i % 3)
class Sketch(QPushButton):
    """A button that reports the mouse gestures done on it, so those can be tested."""
    def __init__(self):
        super().__init__("Sketch"); self.setMinimumHeight(54); self.moves = 0
    def mousePressEvent(self, e):
        self.moves = 0
        if e.button() == Qt.MouseButton.RightButton: log("RIGHT Sketch"); status.setText("Right-clicked: Sketch")
        super().mousePressEvent(e)
    def mouseMoveEvent(self, e):
        self.moves += 1; super().mouseMoveEvent(e)
    def mouseReleaseEvent(self, e):
        if self.moves > 4 and not self.rect().contains(e.position().toPoint()): log("DRAG Sketch"); status.setText("Dragged from Sketch")
        super().mouseReleaseEvent(e)
    def mouseDoubleClickEvent(self, e):
        log("DOUBLE Sketch"); status.setText("Double-clicked: Sketch"); super().mouseDoubleClickEvent(e)


sketch = Sketch()
grid.addWidget(sketch, 5, 0, 1, 3)
edit = QLineEdit()
edit.setAccessibleName("Notes")
edit.setPlaceholderText("Notes")
edit.textChanged.connect(lambda t: log(f"TEXT {t}"))
grid.addWidget(edit, 3, 0, 1, 3)
cb = QCheckBox("Dark mode")
cb.toggled.connect(lambda v: log(f"CHECK Dark mode {v}"))
grid.addWidget(cb, 4, 0)
w.resize(520, 370)
w.move(300, 250)
w.show()
try:
    # Title bar in FreeFall's near-black too (Windows 11; older versions just ignore the colour and go dark).
    import ctypes
    hwnd = int(w.winId()); dwm = ctypes.windll.dwmapi
    for attr, value in ((20, 1), (35, 0x000C0806), (36, 0x00F9F3EE)):     # dark mode, caption colour, caption text (colours are BGR)
        dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(value)), 4)
except Exception:
    pass
log("READY")
sys.exit(app.exec())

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


app = QApplication(sys.argv)
w = QWidget()
w.setWindowTitle("FreeFall Test Pad")
w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
grid = QGridLayout(w)
grid.setContentsMargins(24, 24, 24, 24)
grid.setSpacing(14)
status = QLabel("Nothing clicked yet")
grid.addWidget(status, 0, 0, 1, 3)
for i, name in enumerate(["Save", "Save As", "Cancel", "Export", "Delete", "Settings"]):
    b = QPushButton(name)
    b.setMinimumSize(130, 44)
    b.clicked.connect(lambda _, n=name: (log(f"CLICK {n}"), status.setText(f"Clicked: {n}")))
    grid.addWidget(b, 1 + i // 3, i % 3)
edit = QLineEdit()
edit.setAccessibleName("Notes")
edit.setPlaceholderText("Notes")
edit.textChanged.connect(lambda t: log(f"TEXT {t}"))
grid.addWidget(edit, 3, 0, 1, 3)
cb = QCheckBox("Dark mode")
cb.toggled.connect(lambda v: log(f"CHECK Dark mode {v}"))
grid.addWidget(cb, 4, 0)
w.resize(520, 300)
w.move(300, 250)
w.show()
log("READY")
sys.exit(app.exec())

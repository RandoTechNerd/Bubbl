"""A stand-in app with a pop-up in the way, for testing that FreeFall puts pop-ups aside and says so."""
import sys
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

log_path = sys.argv[1] if len(sys.argv) > 1 else None
def log(text):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f: f.write(text + "\n")

app = QApplication(sys.argv); QSS = "QWidget{background:#0B0E14;color:#EEF3F9;font-family:'Segoe UI';font-size:11pt} QPushButton{background:#141a26;border:1px solid #2a3550;border-radius:10px;padding:8px 16px}"
w = QWidget(); w.setWindowTitle("FreeFall Popup Pad"); w.setStyleSheet(QSS); lay = QVBoxLayout(w)
save = QPushButton("Save"); save.clicked.connect(lambda: log("CLICK Save")); lay.addWidget(QLabel("A window with something in the way")); lay.addWidget(save)
w.resize(520, 300); w.move(340, 320); w.show()
d = QDialog(w); d.setWindowTitle("What's new"); d.setStyleSheet(QSS); d.setModal(True); dl = QVBoxLayout(d); dl.addWidget(QLabel("Version 9 is here. Install it now?"))
row = QHBoxLayout(); a = QPushButton("Install update"); b = QPushButton("Not now"); row.addWidget(a); row.addWidget(b); dl.addLayout(row)
a.clicked.connect(lambda: (log("POPUP Install update"), d.accept())); b.clicked.connect(lambda: (log("POPUP Not now"), d.reject()))
QTimer.singleShot(400, d.show); log("READY"); sys.exit(app.exec())

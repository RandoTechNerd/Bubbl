"""Bubbl Edit Pad: a plain text window for the live tests, so they never type into the person's own Notepad.
A File and Edit menu, a long text to scroll, and a state file (JSON, rewritten on every change) the tests read:
the text, the selection, how far it is scrolled, and whether a menu is open.

    python tests\\edit_pad.py state.json
"""
import json, os, sys
from PyQt6.QtWidgets import QApplication, QMainWindow, QPlainTextEdit
from PyQt6.QtCore import QTimer

STATE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ.get("TEMP", "."), "bubbl_edit_pad.json")
TEXT = "hello world. this is the edit pad.\n" + "\n".join(f"Line {n}: the quick brown fox jumps over the lazy dog." for n in range(1, 121))
if os.environ.get("BUBBL_EDIT_PAD_TEXT"):                  # a test's own text (numbers, paragraphs), from a file
    TEXT = open(os.environ["BUBBL_EDIT_PAD_TEXT"], encoding="utf-8").read()

app = QApplication(sys.argv)
w = QMainWindow(); w.setWindowTitle("Bubbl Edit Pad"); w.resize(900, 640)
ed = QPlainTextEdit(); ed.setPlainText(TEXT); ed.setAccessibleName("Text"); w.setCentralWidget(ed)
state = {"menu": ""}


def dump(*_):
    c = ed.textCursor()
    data = {"text": ed.toPlainText(), "sel": c.selectedText(), "scroll": ed.verticalScrollBar().value(), "menu": state["menu"],
            "x": w.x(), "y": w.y(), "w": w.width(), "h": w.height()}
    tmp = STATE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, STATE)
    except OSError:
        QTimer.singleShot(60, dump)          # the test was reading it at that moment: write it again a moment later


for title, items in (("File", ("New", "Open...", "Save", "Close")), ("Edit", ("Undo", "Cut", "Copy", "Paste", "Select All"))):
    m = w.menuBar().addMenu(title)
    for it in items:
        m.addAction(it)
    m.aboutToShow.connect(lambda t=title: (state.update(menu=t), dump()))
    m.aboutToHide.connect(lambda: (state.update(menu=""), dump()))
ed.textChanged.connect(dump); ed.selectionChanged.connect(dump); ed.verticalScrollBar().valueChanged.connect(dump)
t = QTimer(); t.timeout.connect(dump); t.start(400)        # moves and resizes too
w.show(); dump()
sys.exit(app.exec())

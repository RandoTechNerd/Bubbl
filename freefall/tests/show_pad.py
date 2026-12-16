"""A stand-in for a slide show, for testing presentation commands: it shows a slide number and logs what it is told."""
import sys
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel

log_path = sys.argv[1] if len(sys.argv) > 1 else None
def log(text):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f: f.write(text + "\n")

class Show(QLabel):
    def __init__(self):
        super().__init__(); self.n = 1; self.total = 12; self.typed = ""; self.running = False
        self.setWindowTitle("Quarterly Deck - PowerPoint"); self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background:#0B0E14;color:#EEF3F9;font-family:'Segoe UI';font-size:34pt;font-weight:800"); self.resize(760, 430); self.move(330, 300); self.paint()
    def paint(self): self.setText(("Slide show: " if self.running else "") + f"slide {self.n} of {self.total}")
    def keyPressEvent(self, e):
        k = e.key(); K = Qt.Key
        if k in (K.Key_Right, K.Key_Down, K.Key_Space, K.Key_PageDown): self.n = min(self.total, self.n + 1); log(f"NEXT {self.n}")
        elif k in (K.Key_Left, K.Key_Up, K.Key_PageUp): self.n = max(1, self.n - 1); log(f"BACK {self.n}")
        elif k == K.Key_Home: self.n = 1; log("FIRST")
        elif k == K.Key_End: self.n = self.total; log("LAST")
        elif k == K.Key_F5: self.running = True; log("START" + (" HERE" if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else ""))
        elif k == K.Key_Escape: self.running = False; log("END")
        elif k == K.Key_B: log("BLACK")
        elif K.Key_0 <= k <= K.Key_9: self.typed += chr(k)
        elif k in (K.Key_Return, K.Key_Enter) and self.typed: self.n = max(1, min(self.total, int(self.typed))); log(f"GOTO {self.n}"); self.typed = ""
        self.paint()

app = QApplication(sys.argv); w = Show(); w.show(); log("READY"); sys.exit(app.exec())

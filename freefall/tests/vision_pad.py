"""A stand-in for an app that can only be seen (a remote desktop, a drawn interface): everything here is painted by hand,
so Windows is told nothing about the tiles, tabs or columns. For testing Bubbl's see-and-click mode."""
import sys
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

log_path = sys.argv[1] if len(sys.argv) > 1 else None
def log(text):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f: f.write(text + "\n")

SCREENS = {"Orders": {"Open": ["Order", "Customer", "Item", "Qty", "Due"], "Closed": ["Order", "Customer", "Closed on", "Total"]},
           "Stock": {"On hand": ["Item", "Bin", "Count"], "Incoming": ["Item", "Supplier", "Expected", "Count"]},
           "Reports": {"Monthly": ["Month", "Orders", "Revenue"]}}

class Pad(QWidget):
    def __init__(self):
        super().__init__(); self.setWindowTitle("Bubbl Vision Pad"); self.tile = None; self.tab = None; self.hit = []; self.resize(1300, 820)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.fillRect(self.rect(), QColor(244, 246, 250)); self.hit = []
        f = QFont("Segoe UI", 13); f.setBold(True); p.setFont(f); x = 30
        for name in list(SCREENS) + ["Delete everything"]:
            r = QRectF(x, 30, 230, 70); p.setPen(QPen(QColor(120, 130, 150), 2)); p.setBrush(QColor(210, 226, 255) if name == self.tile else QColor(255, 255, 255)); p.drawRoundedRect(r, 10, 10)
            p.setPen(QColor(20, 26, 40)); p.drawText(r, Qt.AlignmentFlag.AlignCenter, name); self.hit.append((r, "tile", name)); x += 250
        if self.tile:
            f2 = QFont("Segoe UI", 12); p.setFont(f2); x = 30
            for name in SCREENS[self.tile]:
                r = QRectF(x, 130, 170, 44); p.setPen(QPen(QColor(120, 130, 150), 1)); p.setBrush(QColor(60, 90, 160) if name == self.tab else QColor(232, 236, 244)); p.drawRect(r)
                p.setPen(QColor(255, 255, 255) if name == self.tab else QColor(20, 26, 40)); p.drawText(r, Qt.AlignmentFlag.AlignCenter, name); self.hit.append((r, "tab", name)); x += 180
            cols = SCREENS[self.tile][self.tab]; f3 = QFont("Segoe UI", 12); f3.setBold(True); p.setFont(f3); x = 40
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(226, 231, 240)); p.drawRect(QRectF(30, 200, len(cols) * 200 + 20, 44)); p.setPen(QColor(20, 26, 40))
            for c in cols: p.drawText(QRectF(x, 200, 190, 44), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, c); x += 200
            f4 = QFont("Segoe UI", 11); p.setFont(f4); p.setPen(QColor(90, 100, 120))
            for row in range(4):
                x = 40
                for k, c in enumerate(cols): p.drawText(QRectF(x, 250 + row * 40, 190, 38), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{1000 + row * 7 + k * 13}"); x += 200
        else:
            p.setFont(QFont("Segoe UI", 12)); p.setPen(QColor(90, 100, 120)); p.drawText(QRectF(30, 140, 900, 40), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Pick a tile to begin.")
    def mousePressEvent(self, e):
        for r, kind, name in self.hit:
            if r.contains(e.position()):
                log(f"{kind.upper()} {name}")
                if kind == "tile" and name in SCREENS: self.tile = name; self.tab = next(iter(SCREENS[name]))
                elif kind == "tab": self.tab = name
                self.update(); return

app = QApplication(sys.argv); w = Pad(); w.resize(1150, 620); w.move(120, 60); w.show(); log("READY"); sys.exit(app.exec())

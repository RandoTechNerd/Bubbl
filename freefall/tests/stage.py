"""A plain dark backdrop that covers the screen, so demo screenshots show only FreeFall and the test pad."""
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QApplication, QWidget


class Stage(QWidget):
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(6, 8, 12))
        g = QRadialGradient(self.width() * 0.62, self.height() * 0.42, self.width() * 0.6)
        g.setColorAt(0, QColor(24, 30, 52)); g.setColorAt(1, QColor(6, 8, 12))
        p.fillRect(self.rect(), g)


app = QApplication(sys.argv)
w = Stage(); w.setWindowTitle("FreeFall Stage"); w.setWindowFlag(Qt.WindowType.FramelessWindowHint)
w.showFullScreen()
sys.exit(app.exec())

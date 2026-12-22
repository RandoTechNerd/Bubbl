"""The buttons beside a question of Bubbl's ("Do it", "Show me how", "Just answer"). A small row just above the bubble (under it when
there is no room), in a window of its own so it can take a click. A click is said to Bubbl as words, the same as answering aloud."""
import time

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from mag.base import ff_save


class PickRow(QWidget):
    def __init__(self, home):
        super().__init__()
        self.home = home; self.items = []; self.boxes = []; self.hot = -1; self.until = 0.0; self.k = 1.0
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Choices"); self.setMouseTracking(True); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timer = QTimer(self); self.timer.setInterval(120); self.timer.timeout.connect(self._tick)

    def _font(self):
        f = QFont("Segoe UI"); f.setPointSizeF(9.5 * self.k); f.setBold(True); return f

    def open(self, items, ttl):
        """items: [(label, words)]. An empty list puts the row away."""
        self.items = [(str(a)[:28], str(b)[:80]) for a, b in items][:4]
        if not self.items: self.timer.stop(); self.hide(); return
        self.k = max(1.0, min(1.7, float(getattr(self.home, "k", 1.0)))); fm = QFontMetrics(self._font()); h = 30 * self.k; x = 2.0; self.boxes = []
        for label, _ in self.items:
            w = fm.horizontalAdvance(label) + 30 * self.k; self.boxes.append(QRectF(x, 2.0, w, h)); x += w + 8 * self.k
        self.setFixedSize(int(x - 8 * self.k + 3), int(h + 4)); self.setAccessibleName("Bubbl asks: " + ", ".join(a for a, _ in self.items))
        self.hot = -1; self.until = time.monotonic() + max(3.0, min(120.0, float(ttl))); self._settle(); self.show(); self.raise_(); self.timer.start(); self.update()

    def _tick(self):
        flags = getattr(self.home, "_flags", {}) or {}
        if time.monotonic() > self.until or not self.home.isVisible() or flags.get("paused"): self.open([], 0); return
        self._settle()

    def _settle(self):
        """Just above the words, wherever the bubble is and however big it has grown; under them at the top of a screen."""
        b = self.home; big = max(b._h, b.R * 2); left, top = b._box(b._w, big, b.R, b._c); at = b.mapToGlobal(QPoint(int(left + b._w / 2), int(top)))
        scr = QGuiApplication.screenAt(at) or b.screen() or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); gap = int(8 * self.k)
        x = max(a.left() + 6, min(a.right() - self.width() - 6, at.x() - self.width() // 2)); y = at.y() - self.height() - gap
        if y < a.top() + 4: y = min(at.y() + int(big) + gap, a.bottom() - self.height() - 4)
        if self.pos() != QPoint(x, y): self.move(x, y)

    def _at(self, e):
        return next((i for i, r in enumerate(self.boxes) if r.contains(e.position())), -1)

    def mouseMoveEvent(self, e):
        i = self._at(e)
        if i != self.hot: self.hot = i; self.update()

    def leaveEvent(self, e): self.hot = -1; self.update()

    def mousePressEvent(self, e):
        i = self._at(e)
        if e.button() == Qt.MouseButton.LeftButton and 0 <= i < len(self.items):
            words = self.items[i][1]; self.open([], 0); ff_save({"ui_request": {"text": words, "t": time.time(), "pick": True}})

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setFont(self._font())
        for i, (label, _) in enumerate(self.items):
            r = self.boxes[i]; p.setPen(QPen(QColor(150, 235, 255, 170), 1.2)); p.setBrush(QColor(242, 140, 40, 240) if i == self.hot else QColor(24, 30, 42, 238)); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(QColor("#FFFFFF")); p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
        p.end()

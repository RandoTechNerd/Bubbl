"""Click-through overlays: the water splash, the gaze mark, screen annotations and the spotlight that points things out."""
import json
import os
import time
import math
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PyQt6.QtGui import (
    QPolygonF, QPainter, QBrush, QPen, QColor, QFont, QFontMetrics, QConicalGradient, QLinearGradient,
    QRadialGradient, QPainterPath, QCursor, QGuiApplication)
from mag import shine
from mag.paint import (
    card_shadow, card_style, film_conical, film_linear, glass_card, glass_pill, grab_frost, oil_bead, oil_glare,
    paint_oil, pane_glint, pastel_text, shadow_text)
from mag.base import INK, INK_TEXT, log_msg
from mag.panels import FrameClose
from mag.turntable import Artist, GrabPad, ShinePanel, Turntable


class WaterOverlay(QWidget):
    """Full-screen, click-through layer that plays the droplet splash."""
    FALL = 0.0       # no falling drop: the ripple simply starts
    WAKE = 0.6       # seconds the ripple takes to cross the whole screen
    LENGTH = 0.85    # the whole thing

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._t0 = None; self._snap = None; self._c = QPointF(0, 0); self._label = ""; self._frames = 0
        self._bottom = 0
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def _fit(self, screen):
        if self.geometry() != screen.geometry(): self.setGeometry(screen.geometry())
        self._bottom = screen.availableGeometry().bottom() - screen.geometry().y()   # stay above the taskbar

    def _present(self, interval):
        if not self.isVisible(): self.show()
        self.raise_(); self.timer.start(interval); self.update()

    def splash(self, screen, lx, ly, label):
        was_visible = self.isVisible()
        if was_visible: self.hide(); QApplication.processEvents()   # keep our own bubble out of the snapshot
        try: self._snap = screen.grabWindow(0); self._snap.setDevicePixelRatio(1.0)   # refracted inside the wake
        except: self._snap = None
        self._fit(screen); g = screen.geometry(); self._c = QPointF(lx - g.x(), ly - g.y()); self._label = ""   # a quick ripple and nothing else: no title over the screen
        self._t0 = time.monotonic(); self._frames = 0; self._present(8)

    def _tick(self):
        if self._t0 is not None and time.monotonic() - self._t0 > self.LENGTH:
            log_msg(f"SPLASH: {self._frames} frames, {self._frames / self.LENGTH:.0f} fps"); self._t0 = None; self._snap = None
        if self._t0 is None: self.timer.stop(); self.hide(); return
        self.update()

    def paintEvent(self, event):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self._t0 is not None: self._frames += 1; self._paint_splash(p, time.monotonic() - self._t0)
        except Exception as e: log_msg(f"WATER PAINT ERROR: {e}")

    def _paint_splash(self, p, t):
        """A drop lands and a ripple runs out across the screen, bending what is underneath like water. Nothing is
        covered or dimmed: the screen itself is the picture, and it is back to normal in about a second."""
        W, H = float(self.width()), float(self.height()); c = self._c; none = Qt.PenStyle.NoPen; nobrush = Qt.BrushStyle.NoBrush
        phase = time.monotonic() * 0.35
        if t < self.FALL:
            f = (t / self.FALL) ** 2; y = c.y() - H * 0.5 * (1 - f)
            p.save(); p.translate(c.x(), y); p.scale(0.84, 1.24); drop = QPainterPath(); drop.addEllipse(QPointF(0, 0), 13, 13)
            paint_oil(p, drop, QPointF(0, 0), 13, phase, dark=0.0, strength=1.1, smoke=1.0); oil_glare(p, 0, 0, 13, 13, lens=0.0, strength=1.0); p.restore(); return
        ti = t - self.FALL
        rmax = max(math.hypot(c.x() - x, c.y() - y) for x in (0.0, W) for y in (0.0, H)) * 1.05
        K, STEP = 0.082, 5.0                              # ripple spacing (about 77 px crest to crest) and how finely the bend is drawn
        full = QRectF(0, 0, W, H); src = QRectF(self._snap.rect()) if self._snap is not None else None
        # Two sets of rings: the splash, then the smaller one as the surface springs back. (delay, strength, speed)
        for delay, power, speed in ((0.0, 1.0, 1.0),):                      # one set of rings, once
            u = (ti - delay) / (self.WAKE / speed)
            if u <= 0 or u >= 1.3: continue
            front = rmax * (1 - (1 - min(u, 1.0)) ** 2.2) * (1.0 if speed == 1.0 else 0.86)
            life = max(0.0, 1 - u / 1.3) * min(1.0, u * 10); span = 130.0 + 200.0 * min(u, 1.0)     # the train lengthens as it travels
            env = lambda r: (math.sin(math.pi * min(1.0, (front - r) / span)) ** 0.8) * (1 - 0.45 * (front - r) / span)
            if src is not None:
                amp = 5.5 * power * life; r = max(STEP, front - span)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)            # hard-edged bands are far quicker to cut, and the picture hides the joins
                while r < front:
                    mid = r + STEP / 2.0; d = amp * env(mid) * math.sin((front - mid) * K)          # how far the picture is pushed along the radius here
                    if abs(d) > 0.3:
                        band = QPainterPath(); band.addEllipse(c, r + STEP, r + STEP); band.addEllipse(c, r, r)
                        k = mid / max(1.0, mid - d)
                        p.save(); p.setClipPath(band); p.translate(c); p.scale(k, k); p.translate(-c); p.drawPixmap(full, self._snap, src); p.restore()
                    r += STEP
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            # Light on the water, and no drawn lines: each crest carries a soft sheen on the side facing the light
            # (upper left) and a fainter one opposite, the way a real ripple picks up the sky.
            p.setBrush(nobrush)
            for n in range(3):
                r = front - (1.5708 + 6.28318 * n) / K
                if r < 10 or r > front: continue
                a = life * power * env(r); box = QRectF(c.x() - r, c.y() - r, r * 2, r * 2)
                for width, alpha in ((30.0, 13), (17.0, 20), (7.0, 30)):
                    p.setPen(QPen(QColor(255, 255, 255, int(alpha * a)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawArc(box, 80 * 16, 110 * 16)
                    p.setPen(QPen(QColor(235, 244, 255, int(alpha * a * 0.45)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawArc(box, 265 * 16, 100 * 16)
        if self._label and ti > 0.12:
            a = min(1.0, (ti - 0.12) / 0.16) * min(1.0, max(0.0, (self.LENGTH - self.FALL - ti) / 0.28))
            font = QFont("Segoe UI", 34); font.setWeight(QFont.Weight.Black); font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5); fm = QFontMetrics(font)
            text = fm.elidedText(self._label, Qt.TextElideMode.ElideRight, int(W - 200)); tw = fm.horizontalAdvance(text); h = fm.height() + 34
            pill = QRectF(c.x() - (tw + 150) / 2.0, c.y() - h / 2.0, tw + 150, h)
            pill.moveLeft(max(20.0, min(W - pill.width() - 20, pill.x()))); pill.moveTop(max(20.0, min(H - pill.height() - 20, pill.y())))
            p.setOpacity(a); glass_pill(p, pill, phase)
            oil_bead(p, pill.x() + h / 2.0 + 4, pill.center().y(), h * 0.27, phase)
            words = QRectF(pill.x() + h + 2, pill.y(), tw + 8, h)
            p.setFont(font); p.setPen(QPen(QBrush(pastel_text(words.topLeft(), words.topRight())), 1)); p.drawText(words, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text); p.setOpacity(1.0)


class GazeMark(QWidget):
    """Eye-tracking marks, in a small window that moves rather than a full-screen layer. kind "target": a calibration point,
    an oil bead with a ring closing in on it over most of a second and a short caption under it. kind "dot": a faint oil
    ring that glides toward where the eyes are looking. Click-through, always on top, never takes focus."""
    RING_TIME, FADE = 0.9, 0.2

    def __init__(self, kind="dot"):
        super().__init__()
        self.kind = kind
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Eye Target" if kind == "target" else "Bubbl Gaze")
        self.setFixedSize(*((380, 200) if kind == "target" else (72, 72)))
        self._at = QPointF(); self._pos = QPointF(); self._local = QPointF(36, 36); self._below = True
        self.n = 0; self.of = 0; self.text = ""; self._t0 = 0.0; self._seen = 0.0; self._last = 0.0; self._closing = None
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def target(self, pt, n=0, of=0, text=""):
        """Show the calibration point at pt (global logical pixels) and start its ring closing in."""
        self._at = QPointF(pt); self.n, self.of, self.text = int(n), int(of), str(text)
        scr = QGuiApplication.screenAt(pt.toPoint()) or QGuiApplication.primaryScreen(); g = scr.geometry(); W, H = self.width(), self.height()
        self._below = pt.y() + 96 < g.bottom()                                  # the caption goes under the point unless it is near the bottom
        x = max(g.left(), min(g.right() + 1 - W, int(pt.x() - W / 2))); y = int(pt.y() - 64) if self._below else int(pt.y() - H + 64)
        y = max(g.top(), min(g.bottom() + 1 - H, y)); self.move(x, y); self._local = QPointF(pt.x() - x, pt.y() - y)
        self._t0 = time.monotonic(); self._closing = None; self.show(); self.raise_(); self.timer.start(16); self.update()

    def dot(self, pt):
        """Move the gaze marker toward pt (global logical pixels). It glides there; with no news for a while it fades."""
        now = time.monotonic(); self._at = QPointF(pt); self._seen = now
        if not self.isVisible() or self._closing is not None:
            self._pos = QPointF(pt); self._t0 = now; self._closing = None; self._last = now; self._move(); self.show(); self.raise_()
        self.timer.start(16)

    def clear(self):
        if self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def _move(self):
        self.move(int(round(self._pos.x() - self.width() / 2)), int(round(self._pos.y() - self.height() / 2)))

    def _tick(self):
        now = time.monotonic()
        if self._closing is not None and now - self._closing > self.FADE: self.timer.stop(); self.hide(); self._closing = None; return
        if self.kind == "dot":
            if self._closing is None and now - self._seen > 2.5: self._closing = now      # the tracker went quiet
            steps = max(0.25, min(6.0, (now - self._last) * 60.0)); self._last = now; k = 1 - (1 - 0.2) ** steps
            self._pos = QPointF(self._pos.x() + (self._at.x() - self._pos.x()) * k, self._pos.y() + (self._at.y() - self._pos.y()) * k); self._move()
        else:
            self.timer.setInterval(16 if (now - self._t0 < self.RING_TIME + 0.4 or self._closing is not None) else 40)
        self.update()

    def paintEvent(self, e):
        try:
            now = time.monotonic(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); phase = now * 0.08
            a = min(1.0, (now - self._t0) / 0.15)
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p.setOpacity(a)
            if self.kind == "dot":
                c = QPointF(self.width() / 2.0, self.height() / 2.0); r = 14.0
                glow = QRadialGradient(c, r * 2.1); glow.setColorAt(0, QColor(150, 225, 255, 0)); glow.setColorAt(0.55, QColor(150, 225, 255, 34)); glow.setColorAt(1, QColor(150, 225, 255, 0))
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(glow)); p.drawEllipse(c, r * 2.1, r * 2.1)
                p.setBrush(QColor(*INK, 26)); p.setPen(QPen(QColor(*INK, 70), 3.2)); p.drawEllipse(c, r, r)          # a dark edge so it shows on a white page
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(film_conical(c, phase, 190, 2, pastel=0.25)), 2.0)); p.drawEllipse(c, r, r)
                pane_glint(p, c.x() - r * 0.42, c.y() - r * 0.45, r * 0.42, 110)
                return
            c = QPointF(self._local); u = min(1.0, (now - self._t0) / self.RING_TIME); e = 1 - (1 - u) ** 3; bead = 11.0
            if u < 1.0:
                rr = bead + 4 + 54 * (1 - e)                                      # the ring closes in on the bead
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, int(90 * (0.4 + 0.6 * e))), 4.0)); p.drawEllipse(c, rr, rr)
                p.setPen(QPen(QBrush(film_conical(c, phase + u, int(150 + 100 * e), 3, pastel=0.2)), 2.4)); p.drawEllipse(c, rr, rr)
            else:
                k = min(1.0, (now - self._t0 - self.RING_TIME) / 0.35)               # it lands with one soft ripple
                if k < 1.0:
                    rr = bead + 4 + 14 * k; p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(190, 235, 255, int(160 * (1 - k))), 2.0)); p.drawEllipse(c, rr, rr)
            halo = QRadialGradient(c, bead * 2.6); halo.setColorAt(0, QColor(255, 255, 255, 70)); halo.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(halo)); p.drawEllipse(c, bead * 2.6, bead * 2.6)
            pulse = 1.0 + (0.06 * math.sin(now * 4.0) if u >= 1.0 else 0.0)
            oil_bead(p, c.x(), c.y(), bead * pulse, phase)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 240)); p.drawEllipse(c, 1.7, 1.7)        # a pinpoint to look straight at
            words = self.text.strip(); count = f"{self.n} of {self.of}" if self.n and self.of else ""
            if not (words or count): return
            f = QFont("Segoe UI"); f.setPointSizeF(10); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f)
            cf = QFont("Segoe UI"); cf.setPointSizeF(8.5); cf.setWeight(QFont.Weight.Bold); cm = QFontMetrics(cf)
            cwid = (cm.horizontalAdvance(count) + 16) if count else 0; room = self.width() - 16 - cwid - 30
            words = fm.elidedText(words, Qt.TextElideMode.ElideRight, int(room)) if words else ""
            w = (fm.horizontalAdvance(words) if words else 0) + cwid + (26 if words else 12); h = fm.height() + 14
            x = max(8.0, min(self.width() - 8.0 - w, c.x() - w / 2)); y = c.y() + 34 if self._below else c.y() - 34 - h
            pill = QRectF(x, y, w, h); path = QPainterPath(); path.addRoundedRect(pill, h / 2, h / 2)
            card_shadow(p, path, 0.7); paint_oil(p, path, pill.center(), h / 2, phase, dark=0.92)
            if count:
                badge = QRectF(pill.left() + 6, pill.top() + 5, cwid - 4, h - 10); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(125, 211, 252, 60)); p.drawRoundedRect(badge, badge.height() / 2, badge.height() / 2)
                p.setFont(cf); p.setPen(QColor("#CFEFFF")); p.drawText(badge, Qt.AlignmentFlag.AlignCenter, count)
            if words:
                p.setFont(f); p.setPen(QColor(INK_TEXT)); shadow_text(p, QRectF(pill.left() + (cwid + 8 if count else 13), pill.top(), fm.horizontalAdvance(words) + 4, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words, 0.8)
        except Exception as ex: log_msg(f"GAZE PAINT ERROR: {ex}")


class Annotations(QWidget):
    """Words, arrows, boxes and circles laid over one screen, like notes on a picture. Click-through: everything underneath
    still works. Items arrive in this screen's logical pixels."""
    FADE = 0.25

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Annotations"); self.items = []; self.title = ""; self._t0 = 0.0; self._until = 0.0; self._closing = None
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)

    def show_items(self, screen, items, title, ttl):
        self.setGeometry(screen.geometry()); self.items = items; self.title = title; self._t0 = time.monotonic(); self._until = self._t0 + ttl; self._closing = None
        self.show(); self.raise_(); self.timer.start(33); self.update()

    def clear(self):
        if self.isVisible() and self._closing is None: self._closing = time.monotonic()

    def _tick(self):
        now = time.monotonic()
        if self._closing is None and now > self._until: self._closing = now
        if self._closing is not None and now - self._closing > self.FADE: self.timer.stop(); self.hide(); self.items = []; return
        self.timer.setInterval(33 if now - self._t0 < 1.0 or self._closing is not None else 120); self.update()

    def _pill(self, p, text, anchor, placed, n=0, big=False, prefer=(1, -1)):
        """A dark glass label with the words, put near anchor where it overlaps nothing already placed. Returns its rect."""
        f = QFont("Segoe UI"); f.setPointSizeF(13.0 if big else 10.5); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); maxw = 360 if not big else 520
        lines = []
        for para in str(text).split("\n"):
            cur = ""
            for w in para.split():
                t = f"{cur} {w}".strip()
                if fm.horizontalAdvance(t) <= maxw or not cur: cur = t
                else: lines.append(cur); cur = w
            if cur: lines.append(cur)
        lines = lines[:5] or [""]
        tw = max(fm.horizontalAdvance(l) for l in lines); badge = 26 if n else 0
        w = tw + 28 + badge; h = fm.height() * len(lines) + 16; W, H = self.width(), self.height()
        cands = []
        for dx, dy in ((prefer[0] * 40, prefer[1] * 50), (40, 40), (-40 - w, -50), (-40 - w, 40), (40, -50 - h), (-w / 2, 46), (-w / 2, -60 - h)):
            r = QRectF(anchor.x() + dx, anchor.y() + dy, w, h)
            r.moveLeft(max(6, min(W - w - 6, r.left()))); r.moveTop(max(6, min(H - h - 6, r.top())))
            cands.append(r)
        rect = next((r for r in cands if not any(r.adjusted(-6, -6, 6, 6).intersects(o) for o in placed)), cands[0])
        for _ in range(12):                                                    # still on top of another: step down until it is not
            if not any(rect.adjusted(-6, -6, 6, 6).intersects(o) for o in placed): break
            rect.moveTop(min(H - h - 6, rect.top() + h + 8))
        path = QPainterPath(); path.addRoundedRect(rect, 14, 14)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(*INK, 232)); p.drawPath(path)
        p.setPen(QPen(QColor(125, 211, 252, 200), 1.4)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        if n:
            bc = QPointF(rect.left() + 18, rect.top() + h / 2); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#7DD3FC")); p.drawEllipse(bc, 10, 10)
            bf = QFont("Segoe UI", 9); bf.setWeight(QFont.Weight.Bold); p.setFont(bf); p.setPen(QColor(*INK)); p.drawText(QRectF(bc.x() - 10, bc.y() - 10, 20, 20), Qt.AlignmentFlag.AlignCenter, str(n))
        p.setFont(f); p.setPen(QColor(INK_TEXT))
        for i, l in enumerate(lines): p.drawText(QRectF(rect.left() + 14 + badge, rect.top() + 8 + i * fm.height(), tw + 4, fm.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, l)
        placed.append(rect)
        return rect

    def _node(self, p, it, col):
        """A diagram box (rounded) or decision (diamond) with its words inside, the font shrunk until they fit."""
        r = it["rect"]; path = QPainterPath()
        if it.get("shape") == "diamond":
            c = r.center(); path.moveTo(c.x(), r.top() - 12); path.lineTo(r.right() + 14, c.y()); path.lineTo(c.x(), r.bottom() + 12); path.lineTo(r.left() - 14, c.y()); path.closeSubpath()
        else:
            path.addRoundedRect(r, 16, 16)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(*INK, 232)); p.drawPath(path)
        p.setPen(QPen(col, 2.6)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        inner = r.adjusted(14, 8, -14, -8) if it.get("shape") != "diamond" else r.adjusted(30, 14, -30, -14)
        size = 15.0
        while size > 7.0:
            f = QFont("Segoe UI"); f.setPointSizeF(size); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f)
            box = fm.boundingRect(inner.toRect(), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), it.get("text", ""))
            if box.width() <= inner.width() and box.height() <= inner.height(): break
            size -= 1.0
        p.setFont(f); p.setPen(QColor(INK_TEXT)); p.drawText(inner, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, it.get("text", ""))

    def _edge_label(self, p, text, at):
        f = QFont("Segoe UI"); f.setPointSizeF(9.5); f.setWeight(QFont.Weight.Bold); fm = QFontMetrics(f)
        w = fm.horizontalAdvance(text) + 18; h = fm.height() + 8; r = QRectF(at.x() - w / 2, at.y() - h / 2, w, h)
        path = QPainterPath(); path.addRoundedRect(r, h / 2, h / 2); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(*INK, 235)); p.drawPath(path)
        p.setFont(f); p.setPen(QColor(INK_TEXT)); p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _arrow(self, p, a, b, col, w=3.2):
        p.setPen(QPen(QColor(*INK, 150), w + 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(a, b)      # a dark edge so it shows on light pages too
        p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(a, b)
        ang = math.atan2(b.y() - a.y(), b.x() - a.x()); L = 22
        head = QPolygonF([b, QPointF(b.x() - L * math.cos(ang - 0.45), b.y() - L * math.sin(ang - 0.45)), QPointF(b.x() - L * math.cos(ang + 0.45), b.y() - L * math.sin(ang + 0.45))])
        p.setPen(QPen(QColor(*INK, 170), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.setBrush(col); p.drawPolygon(head)

    def paintEvent(self, e):
        try:
            now = time.monotonic(); a = min(1.0, (now - self._t0) / self.FADE)
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setOpacity(a)
            accent = QColor("#7DD3FC"); glow = QColor(125, 211, 252, 70); placed = []
            pulse = 0.5 + 0.5 * math.sin(now * 3.0)
            # outlines first, so no label is drawn under a line
            for it in self.items:
                k = it["kind"]; col = it.get("col") or accent; w = it.get("w", 3.0)
                if k == "box":
                    r = it["rect"]; p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, 140), w + 4)); p.drawRoundedRect(r, 10, 10); p.setPen(QPen(col, w)); p.drawRoundedRect(r, 10, 10)
                    placed.append(r)
                elif k == "circle":
                    c, rr, ry = it["at"], it["r"], it.get("ry", it["r"]); p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, 140), w + 4)); p.drawEllipse(c, rr, ry); p.setPen(QPen(col, w)); p.drawEllipse(c, rr, ry)
                elif k == "highlight":
                    r = it["rect"]; p.setPen(Qt.PenStyle.NoPen); hc = QColor(col); hc.setAlpha(95); p.setBrush(hc); p.drawRoundedRect(r, 6, 6)
                elif k == "line":
                    p.setPen(QPen(QColor(*INK, 140), w + 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(it["from"], it["to"])
                    p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(it["from"], it["to"])
                elif k in ("star", "check", "x"):
                    c, rr = it["at"], it["r"]; pts = []
                    if k == "star":                                            # five points: never the four-point sparkle
                        pts = [QPointF(c.x() + (rr if j % 2 == 0 else rr * 0.42) * math.sin(j * math.pi / 5), c.y() - (rr if j % 2 == 0 else rr * 0.42) * math.cos(j * math.pi / 5)) for j in range(10)]
                        fill = QColor(col); fill.setAlpha(70); p.setBrush(fill); p.setPen(QPen(QColor(*INK, 140), w + 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPolygon(QPolygonF(pts))
                        p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPolygon(QPolygonF(pts))
                    else:
                        segs = [[QPointF(c.x() - rr * 0.62, c.y()), QPointF(c.x() - rr * 0.15, c.y() + rr * 0.48), QPointF(c.x() + rr * 0.68, c.y() - rr * 0.55)]] if k == "check" else \
                               [[QPointF(c.x() - rr * 0.6, c.y() - rr * 0.6), QPointF(c.x() + rr * 0.6, c.y() + rr * 0.6)], [QPointF(c.x() + rr * 0.6, c.y() - rr * 0.6), QPointF(c.x() - rr * 0.6, c.y() + rr * 0.6)]]
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        for seg in segs:
                            p.setPen(QPen(QColor(*INK, 140), w * 2 + 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPolyline(QPolygonF(seg))
                            p.setPen(QPen(col, w * 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPolyline(QPolygonF(seg))
                elif k == "pulse":
                    c, rr = it["at"], it["r"]; pc = QColor(col); pc.setAlpha(int(90 + 120 * pulse)); p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(pc, 3)); p.drawEllipse(c, rr + 10 * pulse, rr + 10 * pulse)
                elif k == "node":
                    self._node(p, it, col)
                    placed.append(it["rect"])
                elif k == "label":
                    c = it["at"]; p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(125, 211, 252, int(60 + 60 * pulse))); p.drawEllipse(c, 13, 13)
                    p.setBrush(QColor(*INK)); p.drawEllipse(c, 7.5, 7.5); p.setBrush(accent); p.drawEllipse(c, 5.0, 5.0); placed.append(QRectF(c.x() - 14, c.y() - 14, 28, 28))
                elif k == "arrow":
                    self._arrow(p, it["from"], it["to"], it.get("col") or accent, it.get("w", 3.2))
            if self.title:
                self._pill(p, self.title, QPointF(self.width() / 2, 10), placed, big=True, prefer=(0, 0))
            for i, it in enumerate(self.items):
                k = it["kind"]; text = it.get("text", ""); n = it.get("n", 0)
                if not text: continue
                if k == "box":
                    r = it["rect"]; self._pill(p, text, QPointF(r.left(), r.top()), placed, n, prefer=(0, -0.85))
                elif k == "circle":
                    c, rr = it["at"], it["r"]; self._pill(p, text, QPointF(c.x() + rr * 0.7, c.y() - rr * 0.7), placed, n)
                elif k == "label":
                    c = it["at"]; side = (1, -1) if i % 2 == 0 else (-1, 1)
                    r = self._pill(p, text, c, placed, n, prefer=side)
                    end = QPointF(max(r.left(), min(r.right(), c.x())), r.top() if r.top() > c.y() else r.bottom())
                    p.setPen(QPen(QColor(*INK, 150), 5.0)); p.drawLine(c, end); p.setPen(QPen(QColor(125, 211, 252, 230), 2.2)); p.drawLine(c, end)        # a leader line from the dot to its words
                elif k == "arrow" and it.get("edge"):
                    mid = QPointF((it["from"].x() + it["to"].x()) / 2, (it["from"].y() + it["to"].y()) / 2); self._edge_label(p, text, mid)
                elif k == "arrow":
                    self._pill(p, text, it["from"], placed, n, prefer=(-0.5, 0.4))
                elif k == "caption":
                    self._pill(p, text, it["at"], placed, n, big=True, prefer=(0, 0))
                elif k == "text":
                    self._pill(p, text, it["at"], placed, n, big=True, prefer=(0.3, 0.3))
        except Exception as ex: log_msg(f"ANNOTATE PAINT ERROR: {ex}")


class Spotlight(QWidget):
    """Full-screen, click-through layer for showing rather than doing. It dims the screen and leaves pools of
    light on the things being pointed out, parks a bubble with a few words beside each one, and can hold an
    explainer diagram. Nothing here takes clicks: what is underneath stays usable. The one exception is a BREPcode
    model: a round pad over it takes the mouse, so it can be turned by hand."""
    FADE = 0.22

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setWindowTitle("Bubbl Spotlight")
        self._items = []; self._diagram = None; self._dim = 0.62; self._t0 = 0.0; self._until = 0.0; self._closing = None
        self._sketch = None; self._new_at = 0.0; self._model = None
        self._cover = None; self._lv = 0.0; self._lvs = 0.0       # a box the bubble is wrapped round (rect, a few words), and the microphone level
        self._frame = None; self.frame_closed = False; self.closer = FrameClose(self._close_frame)      # the outline round a box being dictated into, and its X
        self._box = None                                          # where the card being shown is (a diagram, a solid, a drawing), for its X
        self._zoom = None                                         # a close-up: (where it is on screen, a picture of it, a few words)
        self._glass = True; self._frost = None                    # frosted glass cards, and the blurred picture of the screen they sit on
        self.hover = QTimer(self); self.hover.setInterval(120); self.hover.timeout.connect(self._hover); self.hover.start()
        self._font = QFont("Segoe UI", 11); self._font.setWeight(QFont.Weight.DemiBold)
        self.table = Turntable(); self.artist = Artist(); self.pad = GrabPad(self.table, self._touched); self.lab = None; self._ttl = 60.0; self._lift = True; self._drawn = None      # a model being turned by hand
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def _begin(self, screen, ttl, keep_zoom=False):
        self._ttl = ttl; self._lift = True                         # this layer is about to come to the front: the pad and the X go back above it
        if not self._is_mesh(): self._hands_off()
        if not keep_zoom: self._zoom = None
        if self.geometry() != screen.geometry(): self.setGeometry(screen.geometry())
        fresh = not self.isVisible() or self._closing is not None
        if not self.isVisible():
            # A card is about to show: take a frosted picture of the screen first, while none of this layer is in it.
            self._glass = card_style() == "glass"; card = self._zoom is not None or self._diagram is not None or self._model is not None or self._sketch is not None
            self._frost = grab_frost(screen) if (self._glass and card) else None
        if fresh: self._t0 = time.monotonic()
        self._closing = None; self._until = time.monotonic() + ttl
        if not self.isVisible(): self.show()
        self.raise_(); self.timer.start(16); self.update()

    def show_items(self, screen, items, dim, ttl):
        """items: [(QRectF in this screen's logical pixels, words, number or 0)]."""
        self._items = items; self._diagram = None; self._sketch = None; self._model = None; self._dim = dim; self._begin(screen, ttl)

    def show_zoom(self, screen, rect, pix, label, ttl):
        """A close-up: the part of the screen asked for (a paragraph, a line, a logo), outlined where it is and shown large and sharp in a card."""
        self._zoom = (rect, pix, label); self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._cover = None; self._frame = None
        self._dim = self._dim_for(0.55, 0.16); self._begin(screen, ttl, keep_zoom=True)

    def show_diagram(self, screen, spec, ttl):
        self._diagram = spec; self._items = []; self._sketch = None; self._model = None; self._dim = self._dim_for(0.5, 0.12); self._begin(screen, ttl)

    def show_wrap(self, screen, rect, label, ttl):
        """The bubble wrapped round a box on screen (the one being dictated into): nothing dimmed, nothing covered."""
        self._cover = (rect, label); self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._begin(screen, ttl)

    def show_frame(self, screen, rect, hint, ttl, new=False, below=None):
        """An outline round the box being dictated into, a few words outside it, and an X on its corner. Nothing inside is covered."""
        if new: self.frame_closed = False
        if self.frame_closed: return                                # the X was pressed: stay gone until the next dictation starts
        self._frame = (rect, hint); self._below = below; self._cover = None; self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._begin(screen, ttl)
        g = screen.geometry(); x = g.x() + min(rect.right() - 8, g.width() - 34); y = g.y() + max(rect.top() - 22, 2)
        self.closer.move(int(x), int(y))
        if not self.closer.isVisible(): self.closer.show()
        self.closer.raise_()

    def _close_frame(self):
        if self._frame is None:                                   # the X on a diagram, a solid or a drawing: put it away
            self.clear(); return
        self.frame_closed = True; self._frame_gone()

    def _hover(self):
        """The mouse over a card Bubbl put up: a small X on its corner, so it can always be put away by hand."""
        if self._frame is not None or not self.isVisible() or self._closing is not None or self._box is None or (self._diagram is None and self._model is None and self._sketch is None and self._zoom is None):
            if self._frame is None and self.closer.isVisible(): self.closer.hide()
            return
        c = QCursor.pos(); g = self.geometry(); b = self._box.translated(g.x(), g.y())
        near = self._is_mesh() or b.adjusted(-24, -40, 24, 24).contains(QPointF(c)) or self.closer.geometry().contains(c)      # a model you can hold always has its X
        if near:
            self.closer.setToolTip("Close"); self.closer.move(int(b.right() - 40), int(b.top() + 10))
            if not self.closer.isVisible(): self.closer.show()
            self.closer.raise_()
        elif self.closer.isVisible():
            self.closer.hide()

    def _frame_gone(self):
        self.closer.hide()
        if self._frame is not None and self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def show_model(self, screen, spec, ttl):
        """A simple solid turning slowly in a bubble: what a box or a cylinder of those sizes looks like, before anything is built."""
        same = self._is_mesh() and self.active() and spec.get("id") and spec.get("id") == self._model.get("id")      # the same one, changed: it keeps facing the way it was turned
        if spec.get("kind") == "mesh":
            if not same: self.table.reset(); self.artist.forget()
            self._drawn = None
            if same and self.lab is not None and self.lab.isVisible(): self.lab.load(self._mat(spec), spec.get("look"))
            elif self.lab is not None: self.lab.hide()
        self._model = spec; self._mesh = None; self._items = []; self._diagram = None; self._cover = None; self._sketch = None; self._dim = self._dim_for(0.35, 0.1); self._begin(screen, ttl)

    def show_sketch(self, screen, shapes, ttl):
        """The drawing bubble: simple shapes on a card, added one at a time by voice."""
        fresh = self._sketch is None
        self._sketch = shapes; self._items = []; self._diagram = None; self._cover = None; self._model = None; self._dim = self._dim_for(0.3, 0.08)
        if fresh or not self.isVisible(): self._begin(screen, ttl)
        else: self._until = time.monotonic() + ttl; self._closing = None; self._new_at = time.monotonic(); self.timer.start(16); self.update()

    def level(self, v):
        self._lv = max(0.0, min(1.0, float(v)))

    # ---- a BREPcode model held in the hand
    def _is_mesh(self): return self._model is not None and self._model.get("kind") == "mesh"

    def _touched(self):
        """Someone is turning it: it stays up for as long again as it was first shown for."""
        self._until = max(self._until, time.monotonic() + self._ttl); self.timer.start(16)

    def _hands_off(self):
        self.pad.hide()
        if self.lab is not None: self.lab.hide()

    def _mat(self, spec): return shine.material(spec)

    def turn(self, msg):
        """Turning, zooming and the Shine panel by voice, for the model already showing. False when there is none."""
        if not self._is_mesh() or not self.active(): return False
        t = self.table; num = lambda k: float(msg.get(k) or 0); self._touched()
        if msg.get("view") or msg.get("yaw") or msg.get("pitch"): t.go(str(msg.get("view") or "") or None, max(-720.0, min(720.0, num("yaw"))), max(-360.0, min(360.0, num("pitch"))))
        if msg.get("zoom"): t.go(zoom=max(0.4, min(6.0, (t.goal or (0, 0, t.zoom))[2] * max(0.1, min(10.0, num("zoom"))))))
        if "spin" in msg: t.goal = None; t.spin = bool(msg["spin"]); t.vy = t.vp = 0.0
        if "lab" in msg:
            if msg["lab"]: self.open_lab()
            elif self.lab is not None: self.lab.hide()
        return True

    def open_lab(self):
        if not self._is_mesh(): return
        if self.lab is None: self.lab = ShinePanel(self._restyled, self._touched)
        g = self.geometry(); self._box = self._mesh_card(); self.lab.show_for(self._mat(self._model), self._model.get("look"), self._box.translated(g.x(), g.y()), g)

    def _restyled(self, mat, look):
        """Something was picked in the Shine panel: show it, and leave a note beside the model so it is remembered."""
        if not self._is_mesh(): return
        self._model["mat"] = mat; self._model["look"] = look; self._drawn = None; self._touched(); path = self._model.get("style")
        if path:
            try:
                with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump({"look": look, "mat": mat, "at": time.time()}, f)
                import appdir; appdir.swap_in(path + ".tmp", path)
            except OSError as e: log_msg(f"SHINE SAVE ERROR: {e}")

    @staticmethod
    def _dim_for(solid, glass):
        """How much of the screen a card dims: a lot behind a solid card, just a little behind glass so it still stands out."""
        return glass if card_style() == "glass" else solid

    def _card(self, p, body, centre, phase, strength=1.1):
        """The card under a diagram, a drawing, a solid or a close-up: frosted glass over the screen, or the older solid black."""
        p.setPen(Qt.PenStyle.NoPen)
        if self._glass:
            card_shadow(p, body); glass_card(p, body, centre, 150, phase, self._frost, dark=0.66, strength=strength)
        else:
            p.setBrush(QColor(*INK, 244)); p.drawPath(body); paint_oil(p, body, centre, 150, phase, dark=1.0, strength=strength)

    def _say(self, p, rect, flags, text):
        """Words on a card: with a soft shadow on glass, plain on the solid card."""
        if self._glass: shadow_text(p, rect, flags, text)
        else: p.drawText(rect, flags, text)

    def active(self): return self.isVisible() and self._closing is None

    def clear(self):
        self.closer.hide(); self._hands_off()
        if self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def _tick(self):
        now = time.monotonic()
        if self._closing is None and now > self._until and not self.table.held: self._closing = now
        if self._closing is not None or not self._is_mesh(): self._hands_off()
        if self._closing is not None and now - self._closing > self.FADE:
            self.timer.stop(); self.hide(); self.closer.hide(); self.artist.forget(); self._zoom = None; self._items = []; self._diagram = None; self._cover = None; self._sketch = None; self._model = None; self._frame = None; self._closing = None; self._frost = None; return
        self._lvs += (self._lv - self._lvs) * 0.35; self._lv *= 0.86
        settled = self._closing is None and now - self._t0 > 0.6 and self._cover is None and now - self._new_at > 0.4
        self.timer.setInterval(33 if (self._model is not None or (self._frame is not None and self._closing is None and now - self._t0 > 0.4)) else 50 if settled else 16)     # once it has arrived only the oil film keeps moving (a turning solid stays smooth)
        self.update()

    def _wrap(self, fm, text, max_w, max_lines):
        lines, cur = [], ""
        for word in str(text).split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        if len(lines) > max_lines: lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]

    def paintEvent(self, event):
        try:
            now = time.monotonic(); a = min(1.0, (now - self._t0) / self.FADE)
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self._frame is not None: self._paint_frame(p, a, now)
            elif self._zoom is not None: self._paint_zoom(p, a, now)
            elif self._diagram is not None: self._paint_diagram(p, a, now)
            elif self._model is not None: self._paint_model(p, a, now)
            elif self._sketch is not None: self._paint_sketch(p, a, now)
            elif self._cover is not None: self._paint_wrap(p, a, now)
            elif self._items: self._paint_spot(p, a, now)
        except Exception as e: log_msg(f"SPOTLIGHT PAINT ERROR: {e}")

    # ---- a solid, turning: boxes, cylinders, cones, spheres, tubes
    def _solid(self, spec):
        """Faces of the solid as lists of (x, y, z), z up, scaled to fit a unit ball."""
        kind = str(spec.get("kind", "box")); d = spec.get("dims") or {}; g = lambda k, v: float(d.get(k, v) or v); faces = []
        def ring(r, z, n=36): return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
        def wall(a, b, flip=False):
            n = len(a)
            for i in range(n):
                q = [a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]]; faces.append(q[::-1] if flip else q)
        if kind in ("box", "cube", "block", "plate"):
            x, y, z = g("x", 30) / 2, g("y", 20) / 2, g("z", 10) / 2
            v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
            faces = [[v[i] for i in f] for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
        elif kind in ("octahedron", "pyramid", "tetrahedron"):
            s = g("s", 30) / 2
            if kind == "octahedron":
                v = [(s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)]
                faces = [[v[i] for i in f] for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
            elif kind == "pyramid":
                v = [(-s, -s, -s * 0.7), (s, -s, -s * 0.7), (s, s, -s * 0.7), (-s, s, -s * 0.7), (0, 0, s * 0.9)]
                faces = [[v[i] for i in f] for f in ((0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4))]
            else:
                v = [(s, s, s), (s, -s, -s), (-s, s, -s), (-s, -s, s)]
                faces = [[v[i] for i in f] for f in ((0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 3, 2))]
        elif kind == "sphere":
            r = g("r", 15); la, lo = 12, 24
            P = lambda i, j: (r * math.sin(math.pi * i / la) * math.cos(2 * math.pi * j / lo), r * math.sin(math.pi * i / la) * math.sin(2 * math.pi * j / lo), r * math.cos(math.pi * i / la))
            faces = [[P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)] for i in range(la) for j in range(lo)]
        else:
            h = g("h", 30) / 2; r1 = g("r", 10); r2 = g("r2", r1) if kind == "cone" else r1; inner = g("inner", 0) if kind in ("tube", "ring", "pipe") else 0.0
            lo, hi = ring(r1, -h), ring(max(r2, 0.01), h); wall(lo, hi); faces.append(lo[::-1])
            if inner > 0:
                ilo, ihi = ring(inner, -h), ring(inner, h); wall(ilo, ihi, flip=True); wall(hi, ihi)
            else: faces.append(hi)
        size = max(1e-6, max(math.sqrt(x * x + y * y + z * z) for f in faces for x, y, z in f))
        return [[(x / size, y / size, z / size) for x, y, z in f] for f in faces]

    def _paint_model(self, p, a, now):
        W, H = float(self.width()), float(self.height()); spec = self._model or {}; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        if spec.get("kind") == "mesh": return self._paint_mesh(p, a, now, spec)
        if getattr(self, "_mesh", None) is None: self._mesh = self._solid(spec)
        cw = ch = 560.0; card = QRectF(W / 2 - cw / 2, H / 2 - ch / 2 - 20, cw, ch + 70); body = QPainterPath(); body.addRoundedRect(card, 44, 44); self._box = QRectF(card)
        p.setOpacity(a); self._card(p, body, card.center(), now * 0.05, 1.1)
        ang = now * 0.8; ca, sa = math.cos(ang), math.sin(ang); tilt = math.radians(-62); ct, st = math.cos(tilt), math.sin(tilt); S = 190.0; cx, cy = card.center().x(), card.top() + ch / 2 + 6
        col = spec.get("colour") or [125, 211, 252]; L = (0.35, 0.5, 0.79); drawn = []
        for f in self._mesh:
            pts = []
            for x, y, z in f:
                x, y = x * ca - y * sa, x * sa + y * ca                    # turning about its own upright
                y, z = y * ct - z * st, y * st + z * ct                    # tipped toward the viewer
                pts.append((x, y, z))
            ax, ay, az = (pts[1][i] - pts[0][i] for i in range(3)); bx, by, bz = (pts[2][i] - pts[0][i] for i in range(3))
            nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx; ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            if nz / ln < -0.02: continue                                    # facing away
            lit = max(0.0, (nx * L[0] + ny * L[1] + nz * L[2]) / ln)
            drawn.append((sum(q[2] for q in pts) / len(pts), pts, 0.30 + 0.70 * lit))
        edge = QPen(QColor(8, 12, 20, 110), 1.0)
        for _, pts, k in sorted(drawn, key=lambda d: d[0]):
            poly = QPolygonF([QPointF(cx + q[0] * S, cy - q[1] * S) for q in pts])
            p.setPen(edge if len(self._mesh) < 60 else none); p.setBrush(QColor(int(col[0] * k), int(col[1] * k), int(col[2] * k))); p.drawPolygon(poly)
        f = QFont("Segoe UI", 13); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor(INK_TEXT)); fm = QFontMetrics(f)
        self._say(p, QRectF(card.left() + 20, card.bottom() - 96, cw - 40, 36), Qt.AlignmentFlag.AlignCenter, fm.elidedText(str(spec.get("label", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        hf = QFont("Segoe UI", 9); p.setFont(hf); p.setPen(QColor("#B4C2D4" if self._glass else "#9FB0C6"))
        self._say(p, QRectF(card.left() + 20, card.bottom() - 54, cw - 40, 28), Qt.AlignmentFlag.AlignCenter, QFontMetrics(hf).elidedText(str(spec.get("hint", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        p.setOpacity(1.0)

    # ---- a real BREPcode model, in the hand, in one of its materials (mag/turntable.py turns it, mag/shine.py draws it)
    def _mesh_card(self):
        W, H = float(self.width()), float(self.height()); ch = max(320.0, min(600.0, H - 170.0, W - 40.0)); return QRectF(W / 2 - ch / 2, H / 2 - ch / 2 - 20, ch, ch + 70)

    def _paint_mesh(self, p, a, now, spec):
        card = self._mesh_card(); cw = ch = card.width(); body = QPainterPath(); body.addRoundedRect(card, 44, 44); self._box = QRectF(card)
        p.setOpacity(a); self._card(p, body, card.center(), now * 0.05, 1.1)
        t = self.table; t.step(now); R = ch * 0.36; c = QPointF(card.center().x(), card.top() + ch / 2 - 8); side = ch - 40.0; mat = self._mat(spec); still = not t.moving()
        want = (spec.get("mesh"), round(t.yaw, 2), round(t.pitch, 2), round(t.zoom, 3), str(mat))
        if self._drawn is None or want != self._drawn[0] or (still and not self._drawn[1]):      # moving: the newest view as fast as it comes; at rest: once more, large and sharp
            self.artist.ask(spec.get("mesh"), t.matrix(), t.zoom, mat, side * self.devicePixelRatioF(), still); self._drawn = (want, still)
        if self._closing is None:
            g = self.geometry(); up = self._lift or not self.pad.isVisible(); self._lift = False; self.pad.place(QRectF(g.x() + c.x() - R - 14, g.y() + c.y() - R - 14, 2 * R + 28, 2 * R + 28))
            if up: self.pad.raise_(); self.closer.raise_()
        img = self.artist.image; f = QFont("Segoe UI", 13); f.setWeight(QFont.Weight.DemiBold); hf = QFont("Segoe UI", 9); fm = QFontMetrics(f); hm = QFontMetrics(hf); mid = Qt.AlignmentFlag.AlignCenter
        if img is not None:
            p.save(); clip = QPainterPath(); clip.addRoundedRect(card.adjusted(2, 2, -2, -90), 42, 42); p.setClipPath(clip); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform); p.drawImage(QRectF(c.x() - side / 2, c.y() - side / 2, side, side), img); p.restore()
        elif self.artist.error:
            p.setFont(hf); p.setPen(QColor(INK_TEXT)); self._say(p, QRectF(card.left() + 30, c.y() - 20, cw - 60, 40), mid, "I couldn't draw this one. Ask me to make it again.")
        p.setFont(f); p.setPen(QColor(INK_TEXT)); self._say(p, QRectF(card.left() + 20, card.bottom() - 90, cw - 40, 36), mid, fm.elidedText(str(spec.get("label", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        p.setFont(hf); p.setPen(QColor("#B4C2D4" if self._glass else "#9FB0C6")); self._say(p, QRectF(card.left() + 20, card.bottom() - 54, cw - 40, 28), mid, hm.elidedText(str(spec.get("hint", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        p.setOpacity(1.0)

    # ---- the drawing bubble: simple shapes, drawn by voice
    def _shape(self, kind, c, r):
        """The outline of one shape, centred on c, about r across."""
        path = QPainterPath(); pt = lambda a, k=1.0: QPointF(c.x() + r * k * math.cos(math.radians(a)), c.y() + r * k * math.sin(math.radians(a)))
        poly = lambda pts: (path.moveTo(pts[0]), [path.lineTo(q) for q in pts[1:]], path.closeSubpath())
        if kind == "circle": path.addEllipse(c, r, r)
        elif kind == "oval": path.addEllipse(c, r * 1.25, r * 0.78)
        elif kind == "square": path.addRoundedRect(QRectF(c.x() - r * 0.9, c.y() - r * 0.9, r * 1.8, r * 1.8), r * 0.12, r * 0.12)
        elif kind == "rectangle": path.addRoundedRect(QRectF(c.x() - r * 1.25, c.y() - r * 0.75, r * 2.5, r * 1.5), r * 0.12, r * 0.12)
        elif kind == "triangle": poly([pt(-90, 1.05), pt(30, 1.05), pt(150, 1.05)])
        elif kind == "diamond": poly([pt(-90, 1.1), pt(0, 0.85), pt(90, 1.1), pt(180, 0.85)])
        elif kind == "hexagon": poly([pt(60 * k) for k in range(6)])
        elif kind == "star": poly([pt(-90 + 36 * k, 1.1 if k % 2 == 0 else 0.46) for k in range(10)])
        elif kind == "heart":
            path.moveTo(c.x(), c.y() + r * 0.95); path.cubicTo(c.x() - r * 1.5, c.y() - r * 0.1, c.x() - r * 0.75, c.y() - r * 1.25, c.x(), c.y() - r * 0.42)
            path.cubicTo(c.x() + r * 0.75, c.y() - r * 1.25, c.x() + r * 1.5, c.y() - r * 0.1, c.x(), c.y() + r * 0.95)
        elif kind == "arrow":
            poly([QPointF(c.x() - r * 1.2, c.y() - r * 0.22), QPointF(c.x() + r * 0.4, c.y() - r * 0.22), QPointF(c.x() + r * 0.4, c.y() - r * 0.62), QPointF(c.x() + r * 1.25, c.y()),
                  QPointF(c.x() + r * 0.4, c.y() + r * 0.62), QPointF(c.x() + r * 0.4, c.y() + r * 0.22), QPointF(c.x() - r * 1.2, c.y() + r * 0.22)])
        elif kind == "line": path.addRoundedRect(QRectF(c.x() - r * 1.25, c.y() - r * 0.07, r * 2.5, r * 0.14), r * 0.07, r * 0.07)
        return path

    def _paint_sketch(self, p, a, now):
        W, H = float(self.width()), float(self.height()); shapes = self._sketch or []; phase = now * 0.05; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        n = max(1, len(shapes)); cols = min(6, max(3, int(math.ceil(math.sqrt(n * 1.7))))); rows = int(math.ceil(n / cols)); cell = 210.0
        cw = max(cols * cell + 96.0, 720.0); hint = "Say draw a circle, write hello, undo, or close the drawing"
        hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf); ch = rows * (cell + 34.0) + 120.0 + hm.height()
        k = min(1.0, (W - 60.0) / cw, (H - 80.0) / ch); grow = 0.95 + 0.05 * (1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3)
        p.setOpacity(a); p.translate(W / 2.0, H / 2.0); p.scale(k * grow, k * grow); p.translate(-cw / 2.0, -ch / 2.0); s = k * grow; self._box = QRectF(W / 2 - cw * s / 2, H / 2 - ch * s / 2, cw * s, ch * s)
        card = QPainterPath(); card.addRoundedRect(QRectF(0, 0, cw, ch), 34, 34)
        self._card(p, card, QPointF(cw / 2, ch / 2), phase, 1.1); pane_glint(p, 30, 28, 16, 55)
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); lm = QFontMetrics(lf); ox = (cw - cols * cell) / 2.0
        if not shapes:
            f = QFont("Segoe UI", 15); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor("#C2CEDC" if self._glass else "#9FB0C6")); self._say(p, QRectF(40, 40, cw - 80, ch - 120), Qt.AlignmentFlag.AlignCenter, "An empty page. Say: draw a square.")
        for i, sh in enumerate(shapes):
            cx, cy = ox + (i % cols + 0.5) * cell, 60.0 + (i // cols) * (cell + 34.0) + cell / 2.0
            pop = 1.0 if i < len(shapes) - 1 else min(1.0, 0.4 + (now - max(self._new_at, self._t0)) / 0.22)      # the newest one pops in
            r = 64.0 * max(0.5, min(1.4, float(sh.get("size", 1.0)))) * pop; col = QColor(*[int(v) for v in (sh.get("colour") or (125, 211, 252))[:3]])
            kind = str(sh.get("kind", "square")); c = QPointF(cx, cy)
            if kind == "text":
                f = QFont("Segoe UI", 16); f.setWeight(QFont.Weight.Black); p.setFont(f); p.setPen(col)
                self._say(p, QRectF(cx - cell / 2 + 8, cy - 60, cell - 16, 120), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, QFontMetrics(f).elidedText(str(sh.get("label", "")), Qt.TextElideMode.ElideRight, int((cell - 16) * 2)))
                continue
            path = self._shape(kind, c, r); fill = QColor(col); fill.setAlpha(70)
            p.setBrush(fill); p.setPen(QPen(col, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(path)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(film_linear(QPointF(cx - r, cy - r), QPointF(cx + r, cy + r), phase + i * 0.13, 150)), 1.4)); p.drawPath(path)
            if sh.get("label"):
                p.setFont(lf); p.setPen(QColor(INK_TEXT)); self._say(p, QRectF(cx - cell / 2 + 6, cy + cell / 2 - 6, cell - 12, 30), Qt.AlignmentFlag.AlignCenter, lm.elidedText(str(sh["label"]), Qt.TextElideMode.ElideRight, int(cell - 14)))
        p.setFont(hf); p.setPen(QColor("#AEBBCC" if self._glass else "#8D9BB0")); self._say(p, QRectF(0, ch - hm.height() - 26, cw, hm.height() + 4), Qt.AlignmentFlag.AlignCenter, hint)
        p.resetTransform(); p.setOpacity(1.0)

    # ---- the bubble laid over the box being typed into
    def _paint_wrap(self, p, a, now):
        """The bubble becomes the box: dark glass over the place the words are going (and only that, so the buttons beside it
        stay in view), showing what has been heard so far. The same words are being typed into the real box underneath."""
        rect, label = self._cover; W, H = float(self.width()), float(self.height()); lv = self._lvs; phase = now * 0.09
        grow = 1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3
        pad = 5.0 + 22.0 * (1 - grow); r = rect.adjusted(-pad, -pad, pad, pad).intersected(QRectF(3, 3, W - 6, H - 6)); rad = min(22.0, r.height() / 2.0)
        base = QPainterPath(); base.addRoundedRect(r, rad, rad); body = QPainterPath(); amp = 0.5 + 2.6 * lv
        for i in range(145):                                                          # the skin shivers with your voice
            u = (i % 144) / 144.0; pt = base.pointAtPercent(u); t = math.radians(base.angleAtPercent(u))
            off = amp * (0.6 * math.sin(u * 50.0 - now * 7.0) + 0.4 * math.sin(u * 23.0 + now * 5.0))
            q = QPointF(pt.x() + math.sin(t) * off, pt.y() + math.cos(t) * off)
            if i == 0: body.moveTo(q)
            else: body.lineTo(q)
        body.closeSubpath(); p.setOpacity(a)
        paint_oil(p, body, r.center(), max(rad, 26.0), phase, dark=0.94, strength=1.1 + 0.5 * lv, tint=(150, 235, 255, 0.35 * min(1.0, lv * 2)) if lv > 0.03 else None)
        pane_glint(p, r.left() + 17, r.top() + min(13.0, r.height() * 0.3), 11, 110)
        words, _, hint = label.partition("\x1f")                                      # what has been heard so far, and a short hint
        f = QFont("Segoe UI", 11); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf)
        inner = r.adjusted(38, 4, -16, -4); hw = (hm.horizontalAdvance(hint) + 18.0) if (hint and inner.width() > 420) else 0.0
        if hw:
            p.setFont(hf); p.setPen(QColor("#8D9BB0")); p.drawText(QRectF(inner.right() - hw, inner.top(), hw, inner.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, hint)
        room = inner.adjusted(0, 0, -hw, 0); p.setFont(f)
        if words:
            lines = max(1, int(room.height() // fm.lineSpacing())); shown = words
            if lines == 1: shown = fm.elidedText(words, Qt.TextElideMode.ElideLeft, int(room.width()))      # one line: keep the newest words in view
            else:
                wrapped = self._wrap_lines(fm, words, room.width()); shown = "\n".join(wrapped[-lines:])
            p.setPen(QColor(INK_TEXT)); p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
        else:
            p.setPen(QColor(190, 235, 255, int(150 + 80 * math.sin(now * 3.0)))); p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText("Listening. Just talk.", Qt.TextElideMode.ElideRight, int(room.width())))
        p.setOpacity(1.0)

    def _paint_frame(self, p, a, now):
        """A ring of the bubble's own light round the box the words are going into. It shivers with the voice; the box itself stays clear."""
        rect, hint = self._frame; W, H = float(self.width()), float(self.height()); lv = self._lvs
        grow = 1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3; pad = 5.0 + 18.0 * (1 - grow)
        r = rect.adjusted(-pad, -pad, pad, pad).intersected(QRectF(4, 4, W - 8, H - 8)); rad = min(16.0, r.height() / 2.0)
        base = QPainterPath(); base.addRoundedRect(r, rad, rad); ring = QPainterPath(); amp = 0.3 + 2.4 * lv
        for i in range(181):
            u = (i % 180) / 180.0; pt = base.pointAtPercent(u); t = math.radians(base.angleAtPercent(u))
            off = amp * (0.6 * math.sin(u * 60.0 - now * 7.0) + 0.4 * math.sin(u * 27.0 + now * 5.0))
            q = QPointF(pt.x() + math.sin(t) * off, pt.y() + math.cos(t) * off)
            if i == 0: ring.moveTo(q)
            else: ring.lineTo(q)
        ring.closeSubpath(); p.setOpacity(a); p.setBrush(Qt.BrushStyle.NoBrush)
        glow = int(46 + 90 * min(1.0, lv * 2.5))
        p.setPen(QPen(QColor(120, 215, 255, glow), 9.0)); p.drawPath(ring)
        g = QConicalGradient(r.center(), (now * 40.0) % 360.0)
        for stop, col in ((0.0, QColor(120, 225, 255)), (0.33, QColor(190, 160, 255)), (0.66, QColor(255, 170, 120)), (1.0, QColor(120, 225, 255))): g.setColorAt(stop, col)
        p.setPen(QPen(QBrush(g), 2.6)); p.drawPath(ring)
        if hint:
            f = QFont("Segoe UI", 9); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); tw = fm.horizontalAdvance(hint) + 22.0; th = fm.height() + 8.0
            top = max(r.bottom() + 6, (getattr(self, "_below", None) or 0.0) + 8)     # under the whole window when its own bars sit below the box
            below = top + th < H - 4
            pill = QRectF(min(max(4.0, r.left() + 10), W - tw - 4), top if below else max(4.0, r.top() - th - 6), tw, th)
            p.setPen(QPen(QColor(150, 235, 255, 120), 1.0)); p.setBrush(QColor(10, 13, 20, 235)); p.drawRoundedRect(pill, th / 2.0, th / 2.0)
            p.setFont(f); p.setPen(QColor(INK_TEXT)); p.drawText(pill, Qt.AlignmentFlag.AlignCenter, hint)
            spot = QPoint(int(self.geometry().x() + pill.right() + 8), int(self.geometry().y() + pill.center().y() - 15))
            if self.closer.isVisible() and self.closer.pos() != spot: self.closer.move(spot)      # the X sits with the words under the window, not on the app
        p.setOpacity(1.0)

    def _wrap_lines(self, fm, text, max_w):
        lines, cur = [], ""
        for word in text.split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]

    # ---- pools of light, each with a bubble beside it
    def _paint_spot(self, p, a, now):
        W, H = float(self.width()), float(self.height()); phase = now * 0.06; none = Qt.PenStyle.NoPen
        settle = 1 - (1 - min(1.0, (now - self._t0) / 0.4)) ** 3          # the light closes in on its target as it arrives
        holes = [r.adjusted(-9 - 26 * (1 - settle), -7 - 26 * (1 - settle), 9 + 26 * (1 - settle), 7 + 26 * (1 - settle)).intersected(QRectF(2, 2, W - 4, H - 4)) for r, _, _ in self._items]
        rad = lambda h: min(14.0, h.height() / 2.0, h.width() / 2.0)
        shade = QPainterPath(); shade.setFillRule(Qt.FillRule.OddEvenFill); shade.addRect(QRectF(0, 0, W, H)); lit = QPainterPath(); lit.setFillRule(Qt.FillRule.WindingFill)
        for h in holes: lit.addRoundedRect(h, rad(h), rad(h))
        lit = lit.simplified(); shade = shade.subtracted(lit)
        p.setPen(none); p.setBrush(QColor(*INK, int(255 * self._dim * a))); p.drawPath(shade)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(1, 6):                                              # the dark eases in toward the edge of the light
            p.setPen(QPen(QColor(*INK, int(255 * self._dim * a * (1 - k / 6.0) * 0.55)), 3.0))
            for h in holes: g = h.adjusted(3.0 * k - 1.5, 3.0 * k - 1.5, -(3.0 * k - 1.5), -(3.0 * k - 1.5)); (g.width() > 6 and g.height() > 6) and p.drawRoundedRect(g, max(2.0, rad(h) - 3.0 * k), max(2.0, rad(h) - 3.0 * k))
        for h in holes:
            p.setPen(none); p.setBrush(QColor(255, 255, 255, int(16 * a))); p.drawRoundedRect(h, rad(h), rad(h))                 # a touch brighter than it really is
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, int(46 * a)), 6.0)); p.drawRoundedRect(h.adjusted(-2, -2, 2, 2), rad(h) + 2, rad(h) + 2)
            p.setPen(QPen(QBrush(film_linear(h.topLeft(), h.bottomRight(), phase, int(235 * a))), 1.8)); p.drawRoundedRect(h, rad(h), rad(h))
        fm = QFontMetrics(self._font); taken = list(holes)
        for (r, text, num), h in zip(self._items, holes):
            if not text and not num: continue
            lines = self._wrap(fm, text, 340, 5) if text else []
            bead = 15.0; tw = max([fm.horizontalAdvance(l) for l in lines] or [0]); bh = max(bead * 2 + 8, len(lines) * fm.lineSpacing() + 20.0)
            bw = (tw + bead * 2 + 34) if lines else bh
            spots = [QRectF(h.right() + 22, h.center().y() - bh / 2, bw, bh), QRectF(h.left() - 22 - bw, h.center().y() - bh / 2, bw, bh),
                     QRectF(h.center().x() - bw / 2, h.bottom() + 22, bw, bh), QRectF(h.center().x() - bw / 2, h.top() - 22 - bh, bw, bh)]
            fits = [s for s in spots if s.left() >= 8 and s.top() >= 8 and s.right() <= W - 8 and s.bottom() <= H - 8]
            free = [s for s in fits if not any(s.intersects(t.adjusted(-6, -6, 6, 6)) for t in taken)]
            box = (free or fits or [QRectF(max(8.0, min(W - bw - 8, h.center().x() - bw / 2)), max(8.0, min(H - bh - 8, h.bottom() + 22)), bw, bh)])[0]
            taken.append(box); p.setOpacity(a)
            # a thread of film from the bubble to what it is talking about
            c = box.center(); t = QPointF(max(h.left(), min(h.right(), c.x())), max(h.top(), min(h.bottom(), c.y())))
            s = QPointF(max(box.left(), min(box.right(), t.x())), max(box.top(), min(box.bottom(), t.y())))
            p.setPen(QPen(QBrush(film_linear(s, t, phase, 220)), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(s, t)
            R = min(box.height() / 2.0, 22.0); path = QPainterPath(); path.addRoundedRect(box, R, R)
            paint_oil(p, path, box.center(), R, phase, dark=1.0)
            bc = QPointF(box.left() + bead + 7, box.center().y()) if lines else box.center()
            if not num: oil_bead(p, bc.x(), bc.y(), bead * 0.7, phase)
            else:
                p.setPen(QPen(QBrush(film_conical(bc, phase)), 2.2)); p.setBrush(QColor(22, 28, 40, 255)); p.drawEllipse(bc, bead, bead)
                nf = QFont("Segoe UI", 10); nf.setWeight(QFont.Weight.Black); p.setFont(nf); p.setPen(QColor(INK_TEXT))
                p.drawText(QRectF(bc.x() - bead, bc.y() - bead, bead * 2, bead * 2), Qt.AlignmentFlag.AlignCenter, str(num))
            if lines:
                p.setFont(self._font); p.setPen(QColor(INK_TEXT))
                p.drawText(QRectF(box.left() + bead * 2 + 16, box.top(), tw + 6, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "\n".join(lines))
            p.setOpacity(1.0)

    # ---- an explainer diagram: boxes in rows, arrows between them
    def _layout(self, spec, max_w):
        nodes = spec["nodes"]; links = spec["links"]; ids = [n["id"] for n in nodes]; layer = {i: 0 for i in ids}
        for _ in range(len(ids)):                                         # longest path from the start; a loop simply stops moving things
            moved = False
            for s, t, _ in links:
                if s in layer and t in layer and s != t and layer[t] < layer[s] + 1 and layer[s] + 1 < len(ids): layer[t] = layer[s] + 1; moved = True
            if not moved: break
        rows = {}
        for i in ids: rows.setdefault(layer[i], []).append(i)
        rows = [rows[k] for k in sorted(rows)]
        chain = all(layer[t] - layer[s] == 1 for s, t, _ in links if s in layer and t in layer)
        across = chain and all(len(r) == 1 for r in rows) and len(rows) <= 5   # a short, plain chain of steps reads best left to right
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); nf = QFont("Segoe UI", 9); lm, nm = QFontMetrics(lf), QFontMetrics(nf)
        widest = len(rows) if across else max(len(r) for r in rows)
        bw = max(120.0, min(230.0, (max_w - 30.0 * (widest - 1) - (60.0 * (widest - 1) if across else 0)) / widest)); boxes = {}; sizes = {}
        for n in nodes:
            label = self._wrap(lm, n["label"], bw - 28, 3); note = self._wrap(nm, n.get("note", ""), bw - 28, 3) if n.get("note") else []
            sizes[n["id"]] = (label, note, len(label) * lm.lineSpacing() + (len(note) * nm.lineSpacing() + 6 if note else 0) + 24.0)
        if across:
            hgt = max(sizes[r[0]][2] for r in rows); x = 0.0
            for r in rows: boxes[r[0]] = QRectF(x, 0, bw, hgt); x += bw + 64.0
            size = (x - 64.0, hgt)
        else:
            y = 0.0; full = max(len(r) for r in rows) * (bw + 30.0) - 30.0
            for r in rows:
                hgt = max(sizes[i][2] for i in r); x = (full - (len(r) * (bw + 30.0) - 30.0)) / 2.0
                for i in r: boxes[i] = QRectF(x, y, bw, hgt); x += bw + 30.0
                y += hgt + 54.0
            size = (full, y - 54.0)
        return boxes, sizes, size, across, lf, nf, layer, (0.0 if chain else 78.0)

    def _paint_zoom(self, p, a, now):
        W, H = float(self.width()), float(self.height()); src, pix, label = self._zoom; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a))); p.setOpacity(a)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(QPen(QColor(125, 211, 252, 235), 3)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(src.adjusted(-5, -5, 5, 5), 8, 8)    # where it is
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); lm = QFontMetrics(lf); top = (lm.height() + 14.0) if label else 0.0
        k = max(1.0, min(3.0, (W * 0.84) / max(1.0, src.width()), (H * 0.74 - top) / max(1.0, src.height())))
        grow = 0.92 + 0.08 * (1 - (1 - min(1.0, (now - self._t0) / 0.28)) ** 3); cw, ch = src.width() * k * grow, src.height() * k * grow
        img = QRectF(W / 2 - cw / 2, H / 2 - ch / 2 + top / 2, cw, ch); card = img.adjusted(-22, -22 - top, 22, 22); self._box = QRectF(card)
        body = QPainterPath(); body.addRoundedRect(card, 26, 26); self._card(p, body, card.center(), now * 0.05, 0.9)
        p.drawPixmap(img, pix, QRectF(0, 0, pix.width(), pix.height()))
        p.setPen(QPen(QColor(125, 211, 252, 200), 1.6)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(img.adjusted(-2, -2, 2, 2), 6, 6)
        if label:
            p.setFont(lf); p.setPen(QColor("#DCEBFA")); self._say(p, QRectF(card.left() + 24, card.top() + 10, card.width() - 90, lm.height() + 4), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, lm.elidedText(label, Qt.TextElideMode.ElideRight, int(card.width() - 90)))

    def _paint_diagram(self, p, a, now):
        W, H = float(self.width()), float(self.height()); phase = now * 0.05; spec = self._diagram; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        boxes, sizes, (dw, dh), across, lf, nf, layer, gutter = self._layout(spec, min(1040.0, W - 220.0))
        tf = QFont("Segoe UI", 19); tf.setWeight(QFont.Weight.Black); tm = QFontMetrics(tf); hint = "Say “close the diagram” when you are done"
        hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf); cw = max(dw + gutter * 2, 420.0, float(hm.horizontalAdvance(hint))) + 96.0
        title = tm.elidedText(spec.get("title", ""), Qt.TextElideMode.ElideRight, int(cw - 96)); th = (tm.height() + 18.0) if title else 0.0
        ch = dh + th + 96.0 + hm.height(); k = min(1.0, (W - 60.0) / cw, (H - 80.0) / ch)              # a big diagram is scaled to fit the screen
        grow = 0.94 + 0.06 * (1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3)
        p.setOpacity(a); p.translate(W / 2.0, H / 2.0); p.scale(k * grow, k * grow); p.translate(-cw / 2.0, -ch / 2.0); s = k * grow; self._box = QRectF(W / 2 - cw * s / 2, H / 2 - ch * s / 2, cw * s, ch * s)
        card = QPainterPath(); card.addRoundedRect(QRectF(0, 0, cw, ch), 34, 34)
        self._card(p, card, QPointF(cw / 2, ch / 2), phase, 1.1)
        pane_glint(p, 30, 28, 16, 55)
        if title:
            tr = QRectF(48, 30, cw - 96, tm.height()); p.setFont(tf); p.setPen(QPen(QBrush(pastel_text(tr.topLeft(), tr.topRight())), 1)); self._say(p, tr, Qt.AlignmentFlag.AlignCenter, title)
        ox, oy = (cw - dw) / 2.0, 40.0 + th
        at = {i: b.translated(ox, oy) for i, b in boxes.items()}; sf = QFont("Segoe UI", 8); sm = QFontMetrics(sf)
        for s, t, label in spec["links"]:
            if s not in at or t not in at or s == t: continue
            A, B = at[s], at[t]
            if across and B.left() > A.right(): p0, p1 = QPointF(A.right(), A.center().y()), QPointF(B.left(), B.center().y()); c0, c1 = QPointF((p0.x() + p1.x()) / 2, p0.y()), QPointF((p0.x() + p1.x()) / 2, p1.y())
            elif not across and layer[t] - layer[s] == 1: p0, p1 = QPointF(A.center().x(), A.bottom()), QPointF(B.center().x(), B.top()); c0, c1 = QPointF(p0.x(), (p0.y() + p1.y()) / 2), QPointF(p1.x(), (p0.y() + p1.y()) / 2)
            else:                                                             # skipping a row goes round the right, going back goes round the left
                d = 1.0 if layer[t] > layer[s] else -1.0
                p0 = QPointF(A.right() if d > 0 else A.left(), A.center().y()); p1 = QPointF(B.right() if d > 0 else B.left(), B.center().y())
                edge = (max(b.right() for b in at.values()) if d > 0 else min(b.left() for b in at.values())); bow = min(gutter - 12.0, 40.0 + abs(p0.y() - p1.y()) * 0.08)
                c0, c1 = QPointF(edge + d * bow * 1.3, p0.y()), QPointF(edge + d * bow * 1.3, p1.y())
            path = QPainterPath(p0); path.cubicTo(c0, c1, p1)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(125, 211, 252, 215), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawPath(path)
            ang = math.atan2(p1.y() - c1.y(), p1.x() - c1.x()); head = QPainterPath(p1)
            head.lineTo(p1.x() - 11 * math.cos(ang - 0.42), p1.y() - 11 * math.sin(ang - 0.42)); head.lineTo(p1.x() - 11 * math.cos(ang + 0.42), p1.y() - 11 * math.sin(ang + 0.42)); head.closeSubpath()
            p.setPen(none); p.setBrush(QColor(125, 211, 252, 235)); p.drawPath(head)
            if label:
                mid = path.pointAtPercent(0.5); text = sm.elidedText(str(label), Qt.TextElideMode.ElideRight, 150); lw = sm.horizontalAdvance(text) + 16.0
                tag = QRectF(mid.x() - lw / 2, mid.y() - sm.height() / 2 - 3, lw, sm.height() + 6)
                p.setBrush(QColor(*INK, 250)); p.setPen(QPen(QColor(125, 211, 252, 110), 1.0)); p.drawRoundedRect(tag, tag.height() / 2, tag.height() / 2)
                p.setFont(sf); p.setPen(QColor("#BFE8FF")); p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
        lm, nm = QFontMetrics(lf), QFontMetrics(nf)
        for n in spec["nodes"]:
            b = at[n["id"]]; label, note, _ = sizes[n["id"]]
            g = QLinearGradient(b.topLeft(), b.bottomLeft()); al = (196, 212) if self._glass else (250, 252); g.setColorAt(0, QColor(28, 36, 52, al[0])); g.setColorAt(1, QColor(12, 16, 24, al[1]))
            p.setPen(QPen(QBrush(film_linear(b.topLeft(), b.bottomRight(), phase + 0.07 * len(label), 230)), 1.7)); p.setBrush(QBrush(g)); p.drawRoundedRect(b, 14, 14)
            used = len(label) * lm.lineSpacing() + (len(note) * nm.lineSpacing() + 6 if note else 0); y = b.top() + (b.height() - used) / 2.0
            p.setFont(lf); p.setPen(QColor(INK_TEXT)); self._say(p, QRectF(b.left() + 12, y, b.width() - 24, len(label) * lm.lineSpacing()), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "\n".join(label))
            if note:
                p.setFont(nf); p.setPen(QColor("#B4C2D4" if self._glass else "#9FB0C6")); self._say(p, QRectF(b.left() + 12, y + len(label) * lm.lineSpacing() + 6, b.width() - 24, len(note) * nm.lineSpacing()), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "\n".join(note))
        p.setFont(hf); p.setPen(QColor("#AEBBCC" if self._glass else "#8D9BB0")); self._say(p, QRectF(0, ch - hm.height() - 26, cw, hm.height() + 4), Qt.AlignmentFlag.AlignCenter, hint)
        p.resetTransform(); p.setOpacity(1.0)

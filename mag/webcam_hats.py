"""The hats for the webcam window, drawn here with a few shapes each: no pictures to ship, nothing copied from anywhere.

Each hat is drawn once into a picture and then kept. Its coordinates are heads, not pixels: (0, 0) is where the brim sits on
the forehead, x runs from -1 to 1 across the head (the drawing may go wider), and y runs UP. webcam_view puts the picture
on a face with that point, that width and the tilt of the head.
"""
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from webcam_words import GOOFY, NAMES, ORDER, kind_of  # noqa: F401  (the view asks here for these too)

UNIT = 170                      # pixels for half a head in the kept picture
LEFT, RIGHT, UP, DOWN = 2.1, 2.1, 3.0, 0.7      # how far a hat may reach, in half heads


def _path(points, close=True):
    """A path from points; ('q', cx, cy, x, y) is a curve."""
    p = QPainterPath()
    for i, pt in enumerate(points):
        if pt[0] == "q":
            p.quadTo(pt[1], pt[2], pt[3], pt[4])
        elif i == 0:
            p.moveTo(*pt)
        else:
            p.lineTo(*pt)
    if close:
        p.closeSubpath()
    return p


def _shade(colour, x0=-1.0, x1=1.0):
    """The colour, lit from the left: enough to look round."""
    g = QLinearGradient(x0, 0, x1, 0); c = QColor(*colour)
    g.setColorAt(0.0, c.darker(118)); g.setColorAt(0.32, c.lighter(122)); g.setColorAt(0.7, c); g.setColorAt(1.0, c.darker(145))
    return g


def _star(cx, cy, r):
    return QPolygonF([QPointF(cx + (r if i % 2 == 0 else r * 0.42) * math.sin(i * math.pi / 5), cy + (r if i % 2 == 0 else r * 0.42) * math.cos(i * math.pi / 5)) for i in range(10)])


def _brim(p, colour, w=1.55, h=0.26, y=0.0):
    p.setBrush(_shade(colour, -w, w)); p.drawEllipse(QRectF(-w, y - h, 2 * w, 2 * h))


def _wizard(p):
    _brim(p, (62, 48, 140))
    p.setBrush(_shade((78, 60, 172)))
    p.drawPath(_path([(-1.0, 0.02), ("q", -0.62, 1.2, -0.22, 2.0), ("q", 0.1, 2.75, 0.75, 2.5), ("q", 0.38, 2.35, 0.42, 1.9), ("q", 0.72, 1.0, 1.0, 0.02), ("q", 0.0, -0.3, -1.0, 0.02)]))
    p.setBrush(QColor(250, 204, 21))
    p.drawPath(_path([(-0.99, 0.05), (-0.88, 0.34), ("q", 0.0, 0.06, 0.88, 0.34), (0.99, 0.05), ("q", 0.0, -0.27, -0.99, 0.05)]))
    for x, y, r in ((-0.38, 0.78, 0.17), (0.32, 0.98, 0.13), (-0.05, 1.5, 0.12), (0.18, 0.55, 0.08), (0.12, 2.05, 0.09)):
        p.drawPolygon(_star(x, y, r))


def _party(p):
    cone = _path([(-0.72, 0.02), (0.0, 2.15), (0.72, 0.02), ("q", 0.0, -0.22, -0.72, 0.02)])
    p.setBrush(_shade((236, 72, 153), -0.72, 0.72)); p.drawPath(cone)
    p.save(); p.setClipPath(cone); pen = p.pen(); p.setPen(Qt.PenStyle.NoPen)
    for i, col in enumerate(((250, 204, 21), (34, 211, 238), (250, 204, 21), (34, 211, 238))):
        y = 0.12 + i * 0.5
        p.setBrush(QColor(*col)); p.drawPath(_path([(-1, y), (1, y + 0.32), (1, y + 0.52), (-1, y + 0.2)]))
    p.restore(); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(cone)
    p.setBrush(QColor(255, 255, 255))
    for i in range(12):
        a = i * math.pi / 6; p.drawEllipse(QPointF(0.17 * math.cos(a), 2.18 + 0.17 * math.sin(a)), 0.1, 0.1)
    p.drawEllipse(QPointF(0, 2.18), 0.19, 0.19)


def _crown(p):
    p.setBrush(_shade((176, 128, 16))); p.drawEllipse(QRectF(-0.98, 0.5, 1.96, 0.3))       # the inside of the far rim
    p.setBrush(_shade((250, 196, 28)))
    p.drawPath(_path([(-1.0, 0.0), (-1.14, 1.12), (-0.62, 0.6), (-0.4, 1.34), (0.0, 0.66), (0.4, 1.34), (0.62, 0.6), (1.14, 1.12), (1.0, 0.0), ("q", 0.0, -0.28, -1.0, 0.0)]))
    for x, y in ((-1.14, 1.16), (-0.4, 1.4), (0.4, 1.4), (1.14, 1.16)):
        p.setBrush(QColor(255, 240, 170)); p.drawEllipse(QPointF(x, y), 0.1, 0.1)
    for x, y, col in ((-0.66, 0.2, (59, 130, 246)), (0.0, 0.12, (225, 45, 60)), (0.66, 0.2, (34, 197, 94))):
        p.setBrush(QColor(*col)); p.drawEllipse(QPointF(x, y), 0.14, 0.17)


def _top(p):
    _brim(p, (34, 38, 48), 1.5, 0.24)
    p.setBrush(_shade((44, 49, 62)))
    p.drawPath(_path([(-0.92, 0.0), ("q", -0.8, 1.0, -1.0, 1.95), ("q", 0.0, 2.22, 1.0, 1.95), ("q", 0.8, 1.0, 0.92, 0.0), ("q", 0.0, -0.26, -0.92, 0.0)]))
    p.setBrush(_shade((60, 66, 82))); p.drawEllipse(QRectF(-1.0, 1.8, 2.0, 0.3))
    p.setBrush(_shade((200, 40, 55))); p.drawPath(_path([(-0.92, 0.04), (-0.88, 0.4), ("q", 0.0, 0.16, 0.88, 0.4), (0.92, 0.04), ("q", 0.0, -0.22, -0.92, 0.04)]))


def _propeller(p):
    dome = _path([(-1.02, 0.0), ("q", -1.05, 1.15, 0.0, 1.2), ("q", 1.05, 1.15, 1.02, 0.0), ("q", 0.0, -0.28, -1.02, 0.0)])
    p.setBrush(_shade((239, 68, 68))); p.drawPath(dome)
    p.save(); p.setClipPath(dome)
    for x0, x1, col in ((-0.62, -0.2, (250, 204, 21)), (-0.2, 0.26, (59, 130, 246)), (0.26, 0.68, (34, 197, 94))):
        p.setBrush(_shade(col, -1.0, 1.0)); p.drawPath(_path([(x0 * 1.1, -0.3), ("q", x0 * 1.1, 0.8, 0.0, 1.2), ("q", x1 * 1.1, 0.8, x1 * 1.1, -0.3)]))
    p.restore()
    p.setBrush(_shade((235, 200, 40), -0.8, 0.8)); p.drawPath(_path([(-0.86, 0.02), ("q", -0.7, -0.34, 0.0, -0.36), ("q", 0.7, -0.34, 0.86, 0.02), ("q", 0.0, -0.22, -0.86, 0.02)]))
    p.setBrush(QColor(120, 130, 145)); p.drawRect(QRectF(-0.05, 1.18, 0.1, 0.36))


def spin(p, t):
    """The propeller's blades at time t (seconds), drawn live in hat coordinates."""
    c = math.cos(t * 9.0); w = 0.12 + 0.78 * abs(c)
    p.setPen(QPen(QColor(20, 24, 34, 200), 0.03))
    for side, col in ((-1, (250, 204, 21)), (1, (34, 211, 238))):
        p.setBrush(QColor(*(col if c >= 0 else ((34, 211, 238) if side < 0 else (250, 204, 21)))))
        p.drawEllipse(QPointF(side * w * 0.55, 1.56), w * 0.55, 0.1)
    p.setBrush(QColor(239, 68, 68)); p.drawEllipse(QPointF(0, 1.56), 0.1, 0.1)


def _cowboy(p):
    p.setBrush(_shade((133, 84, 44), -1.9, 1.9))
    p.drawPath(_path([(-1.95, 0.55), ("q", -1.5, -0.12, -0.6, -0.16), ("q", 0.0, -0.3, 0.6, -0.16), ("q", 1.5, -0.12, 1.95, 0.55), ("q", 1.3, 0.14, 0.9, 0.2), (-0.9, 0.2), ("q", -1.3, 0.14, -1.95, 0.55)]))
    p.setBrush(_shade((158, 104, 58)))
    p.drawPath(_path([(-0.94, 0.06), ("q", -0.95, 1.3, -0.5, 1.5), ("q", -0.2, 1.6, 0.0, 1.34), ("q", 0.2, 1.6, 0.5, 1.5), ("q", 0.95, 1.3, 0.94, 0.06), ("q", 0.0, -0.22, -0.94, 0.06)]))
    p.setBrush(QColor(70, 40, 22)); p.drawPath(_path([(-0.94, 0.08), (-0.94, 0.34), ("q", 0.0, 0.08, 0.94, 0.34), (0.94, 0.08), ("q", 0.0, -0.2, -0.94, 0.08)]))
    p.setBrush(QColor(250, 204, 21)); p.drawPolygon(_star(0.0, 0.1, 0.15))


def _santa(p):
    p.setBrush(_shade((214, 36, 48)))
    p.drawPath(_path([(-0.98, 0.1), ("q", -0.85, 1.35, 0.1, 1.72), ("q", 1.1, 1.9, 1.62, 0.72), ("q", 1.2, 1.05, 0.92, 0.95), ("q", 1.02, 0.5, 0.98, 0.1)]))
    p.setBrush(QColor(248, 250, 252))
    p.drawEllipse(QPointF(1.64, 0.62), 0.25, 0.25)
    trim = QPainterPath(); trim.setFillRule(Qt.FillRule.WindingFill)
    for i in range(13):
        x = -1.02 + i * 0.17; trim.addEllipse(QPointF(x, 0.06 - 0.12 * (1 - x * x)), 0.17, 0.2)
    p.drawPath(trim.simplified())


def _duck(p):
    p.setBrush(_shade((250, 204, 21)))
    p.drawPath(_path([(-1.1, 0.75), ("q", -1.15, -0.1, 0.0, -0.12), ("q", 1.05, -0.1, 0.98, 0.62), ("q", 0.6, 1.0, 0.2, 0.86), ("q", -0.5, 0.62, -1.1, 0.75)]))
    p.drawEllipse(QPointF(0.42, 1.34), 0.56, 0.54)
    p.setBrush(QColor(249, 115, 22)); p.drawPath(_path([(0.88, 1.36), ("q", 1.25, 1.45, 1.42, 1.22), ("q", 1.2, 1.02, 0.86, 1.1)]))
    p.setBrush(QColor(18, 22, 32)); p.drawEllipse(QPointF(0.56, 1.5), 0.085, 0.1)
    p.setBrush(QColor(255, 255, 255)); p.drawEllipse(QPointF(0.585, 1.535), 0.03, 0.03)
    p.setBrush(_shade((238, 180, 10), -0.8, 0.4)); p.drawPath(_path([(-0.72, 0.56), ("q", -0.5, 0.05, 0.1, 0.2), ("q", 0.35, 0.36, 0.2, 0.6), ("q", -0.2, 0.42, -0.72, 0.56)]))


_DRAW = {"wizard": _wizard, "party": _party, "crown": _crown, "top": _top, "propeller": _propeller, "cowboy": _cowboy, "santa": _santa, "duck": _duck}
_KEPT = {}


def hat(kind):
    """(picture, where the brim's middle is in it, pixels for half a head)."""
    if kind not in _KEPT:
        img = QImage(int((LEFT + RIGHT) * UNIT), int((UP + DOWN) * UNIT), QImage.Format.Format_ARGB32_Premultiplied); img.fill(0)
        p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(LEFT * UNIT, UP * UNIT); p.scale(UNIT, -UNIT)
        p.setPen(QPen(QColor(20, 24, 34, 200), 0.03, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        _DRAW[kind](p); p.end()
        _KEPT[kind] = (img, QPointF(LEFT * UNIT, UP * UNIT), float(UNIT))
    return _KEPT[kind]

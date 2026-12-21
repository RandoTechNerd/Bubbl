"""The lens: any outline (circle, square, named shapes, stars, letters, SVG paths), and the platform's live glass
(on Windows the native Magnification window, platforms/win/glass.py)."""
import re
import math
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPolygonF, QFont, QTransform, QPainterPath
from mag.base import log_msg
from platforms import P as _OS          # (P in the shapes below is a QPainterPath)


# ---- any lens shape. A spec string (see freefall/lensshape.py) becomes an outline in the box -1..1 each way, plus its
# natural width/height ratio. The lens stretches that box to its own size; the native glass is clipped to the same outline.
_LENS_CACHE = {}


def _svg_path(d):
    """SVG path data -> QPainterPath (M L H V C S Q T A Z, absolute and relative)."""
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    path = QPainterPath(); i = 0; cmd = ""; cx = cy = sx = sy = 0.0; last_c = last_q = None
    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    def flag():
        nonlocal i
        t = toks[i]
        if len(t) > 1 and t[0] in "01" and not t.startswith(("0.", "1.")):   # "a10 10 0 0110 10": flags written together
            toks[i] = t[1:]; return float(t[0])
        i += 1; return float(t)
    def arc(x1, y1, rx, ry, phi, fa, fs, x2, y2):
        if rx == 0 or ry == 0: path.lineTo(x2, y2); return
        rx, ry = abs(rx), abs(ry); c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
        dx, dy = (x1 - x2) / 2, (y1 - y2) / 2; x1p, y1p = c * dx + s * dy, -s * dx + c * dy
        lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
        if lam > 1: rx *= math.sqrt(lam); ry *= math.sqrt(lam)
        num_ = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p; den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
        co = math.sqrt(max(0.0, num_ / den)) if den else 0.0
        if fa == fs: co = -co
        cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
        ccx, ccy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2
        ang = lambda ux, uy, vx, vy: math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry); dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
        if not fs and dt > 0: dt -= 2 * math.pi
        elif fs and dt < 0: dt += 2 * math.pi
        n = max(1, int(math.ceil(abs(dt) / (math.pi / 2)))); step = dt / n; k = 4 / 3 * math.tan(step / 4)
        pt = lambda t: (ccx + rx * math.cos(t) * c - ry * math.sin(t) * s, ccy + rx * math.cos(t) * s + ry * math.sin(t) * c)
        dv = lambda t: (-rx * math.sin(t) * c - ry * math.cos(t) * s, -rx * math.sin(t) * s + ry * math.cos(t) * c)
        for j in range(n):
            a0 = t1 + j * step; a1 = a0 + step; p0 = pt(a0); p1 = pt(a1); d0 = dv(a0); d1 = dv(a1)
            path.cubicTo(p0[0] + k * d0[0], p0[1] + k * d0[1], p1[0] - k * d1[0], p1[1] - k * d1[1], p1[0], p1[1])
    try:
        while i < len(toks):
            if re.fullmatch(r"[A-Za-z]", toks[i]): cmd = toks[i]; i += 1
            if cmd in "Zz":
                path.closeSubpath(); cx, cy = sx, sy; last_c = last_q = None; continue
            rel = cmd.islower(); ox, oy = (cx, cy) if rel else (0.0, 0.0); C = cmd.upper()
            if C == "M":
                cx, cy = num() + ox, num() + oy; path.moveTo(cx, cy); sx, sy = cx, cy; cmd = "l" if rel else "L"; last_c = last_q = None
            elif C == "L": cx, cy = num() + ox, num() + oy; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "H": cx = num() + ox; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "V": cy = num() + oy; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "C":
                x1, y1, x2, y2, x, y = num() + ox, num() + oy, num() + ox, num() + oy, num() + ox, num() + oy
                path.cubicTo(x1, y1, x2, y2, x, y); last_c = (x2, y2); last_q = None; cx, cy = x, y
            elif C == "S":
                x1, y1 = (2 * cx - last_c[0], 2 * cy - last_c[1]) if last_c else (cx, cy)
                x2, y2, x, y = num() + ox, num() + oy, num() + ox, num() + oy
                path.cubicTo(x1, y1, x2, y2, x, y); last_c = (x2, y2); last_q = None; cx, cy = x, y
            elif C == "Q":
                x1, y1, x, y = num() + ox, num() + oy, num() + ox, num() + oy; path.quadTo(x1, y1, x, y); last_q = (x1, y1); last_c = None; cx, cy = x, y
            elif C == "T":
                x1, y1 = (2 * cx - last_q[0], 2 * cy - last_q[1]) if last_q else (cx, cy); x, y = num() + ox, num() + oy
                path.quadTo(x1, y1, x, y); last_q = (x1, y1); last_c = None; cx, cy = x, y
            elif C == "A":
                rx, ry, phi = num(), num(), num(); fa, fs = flag(), flag(); x, y = num() + ox, num() + oy
                arc(cx, cy, rx, ry, phi, fa, fs, x, y); cx, cy = x, y; last_c = last_q = None
            else: i += 1
    except (IndexError, ValueError): pass                      # a cut-off path keeps what was read
    return path


def _silhouette(path):
    """Only the outer outlines, filled solid: every outline that sits inside another one is dropped."""
    polys = [p for p in path.toSubpathPolygons() if p.count() >= 3]
    out = QPainterPath(); out.setFillRule(Qt.FillRule.WindingFill)
    for j, p in enumerate(polys):
        inside = any(k != j and q.boundingRect().contains(p.boundingRect()) and q.containsPoint(p.at(0), Qt.FillRule.OddEvenFill) for k, q in enumerate(polys))
        if not inside: sub = QPainterPath(); sub.addPolygon(p); sub.closeSubpath(); out = out.united(sub)
    return out if not out.isEmpty() else path


def _named_path(kind, n=5):
    """The built-in outlines, drawn in a 200 x 200 box (or wider, for the wide ones)."""
    P = QPainterPath(); poly = lambda pts: (P.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts])), P.closeSubpath())
    ring = lambda cx, cy, rr, k, rot=-90.0: [(cx + rr * math.cos(math.radians(rot + 360.0 * j / k)), cy + rr * math.sin(math.radians(rot + 360.0 * j / k))) for j in range(k)]
    if kind == "square": P.addRect(0, 0, 200, 200)
    elif kind == "rectangle": P.addRect(0, 0, 300, 200)
    elif kind == "oval": P.addEllipse(0, 0, 300, 200)
    elif kind == "egg": P.moveTo(100, 0); P.cubicTo(165, 0, 190, 110, 175, 160); P.cubicTo(160, 200, 40, 200, 25, 160); P.cubicTo(10, 110, 35, 0, 100, 0)
    elif kind == "pill": P.addRoundedRect(0, 0, 400, 200, 100, 100)
    elif kind == "rounded": P.addRoundedRect(0, 0, 200, 200, 48, 48)
    elif kind == "tv": P.addRoundedRect(0, 0, 320, 200, 30, 30)
    elif kind == "polygon": poly(ring(100, 100, 100, n, -90.0 + (180.0 / n if n % 2 == 0 else 0)))
    elif kind == "star": poly([pt for j in range(n) for pt in (ring(100, 100, 100, n)[j], ring(100, 100, 100 * (0.45 if n > 4 else 0.38), n, -90 + 180.0 / n)[j])])
    elif kind == "diamond": poly([(100, 0), (200, 100), (100, 200), (0, 100)])
    elif kind == "heart":
        P.moveTo(100, 196); P.cubicTo(40, 150, 0, 112, 0, 62); P.cubicTo(0, 22, 30, 0, 58, 0); P.cubicTo(80, 0, 94, 12, 100, 30)
        P.cubicTo(106, 12, 120, 0, 142, 0); P.cubicTo(170, 0, 200, 22, 200, 62); P.cubicTo(200, 112, 160, 150, 100, 196)
    elif kind == "cross": poly([(65, 0), (135, 0), (135, 65), (200, 65), (200, 135), (135, 135), (135, 200), (65, 200), (65, 135), (0, 135), (0, 65), (65, 65)])
    elif kind == "x": P.addPath(QTransform().translate(100, 100).rotate(45).translate(-100, -100).map(_named_path("cross")))
    elif kind == "arrow": poly([(0, 65), (170, 65), (170, 0), (300, 100), (170, 200), (170, 135), (0, 135)])
    elif kind == "moon":
        a = QPainterPath(); a.addEllipse(0, 0, 200, 200); b = QPainterPath(); b.addEllipse(60, -20, 200, 200); P.addPath(a.subtracted(b))
    elif kind == "drop": P.moveTo(100, 0); P.cubicTo(130, 60, 180, 100, 180, 140); P.cubicTo(180, 185, 145, 210, 100, 210); P.cubicTo(55, 210, 20, 185, 20, 140); P.cubicTo(20, 100, 70, 60, 100, 0)
    elif kind == "speech":
        P.addRoundedRect(0, 0, 260, 160, 50, 50); t = QPainterPath(); t.moveTo(60, 140); t.lineTo(40, 205); t.lineTo(120, 150); t.closeSubpath(); P = P.united(t)
    elif kind == "lightning": poly([(120, 0), (30, 120), (95, 120), (70, 220), (170, 85), (105, 85), (140, 0)])
    elif kind == "shield": P.moveTo(100, 0); P.lineTo(190, 30); P.cubicTo(190, 130, 160, 185, 100, 220); P.cubicTo(40, 185, 10, 130, 10, 30); P.closeSubpath()
    elif kind == "ring": P.addEllipse(0, 0, 200, 200); P.addEllipse(55, 55, 90, 90)
    elif kind == "flower":
        for j in range(6):
            pe = QPainterPath(); pe.addEllipse(70, 0, 60, 100); P.addPath(QTransform().translate(100, 100).rotate(60 * j).translate(-100, -100).map(pe))
        c = QPainterPath(); c.addEllipse(55, 55, 90, 90); P.addPath(c); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "sun":
        c = QPainterPath(); c.addEllipse(45, 45, 110, 110); P.addPath(c)
        for j in range(12):
            r = QPainterPath(); r.addPolygon(QPolygonF([QPointF(92, 30), QPointF(100, 0), QPointF(108, 30)])); r.closeSubpath()
            P.addPath(QTransform().translate(100, 100).rotate(30 * j).translate(-100, -100).map(r))
        P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "gear":
        poly([pt for j in range(10) for pt in ((100 + 100 * math.cos(math.radians(36 * j - 8)), 100 + 100 * math.sin(math.radians(36 * j - 8))), (100 + 100 * math.cos(math.radians(36 * j + 8)), 100 + 100 * math.sin(math.radians(36 * j + 8))),
                                                (100 + 76 * math.cos(math.radians(36 * j + 14)), 100 + 76 * math.sin(math.radians(36 * j + 14))), (100 + 76 * math.cos(math.radians(36 * j + 22)), 100 + 76 * math.sin(math.radians(36 * j + 22))))])
        P.addEllipse(70, 70, 60, 60)
    elif kind == "semicircle": P.moveTo(0, 100); P.arcTo(0, 0, 200, 200, 180, -180); P.closeSubpath()
    elif kind == "parallelogram": poly([(60, 0), (300, 0), (240, 200), (0, 200)])
    elif kind == "trapezoid": poly([(60, 0), (240, 0), (300, 200), (0, 200)])
    elif kind == "leaf": P.moveTo(0, 200); P.cubicTo(0, 60, 80, 0, 200, 0); P.cubicTo(200, 120, 140, 200, 0, 200)
    elif kind == "keyhole": P.addEllipse(40, 0, 120, 120); k = QPainterPath(); k.addPolygon(QPolygonF([QPointF(75, 90), QPointF(125, 90), QPointF(150, 240), QPointF(50, 240)])); k.closeSubpath(); P.addPath(k); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "house": poly([(100, 0), (200, 90), (175, 90), (175, 200), (25, 200), (25, 90), (0, 90)])
    elif kind == "cloud":
        for x, y, r in ((60, 110, 55), (110, 80, 70), (165, 105, 55), (200, 135, 40), (25, 140, 35)):
            c = QPainterPath(); c.addEllipse(QPointF(x, y), r, r); P.addPath(c)
        b = QPainterPath(); b.addRoundedRect(20, 110, 200, 65, 30, 30); P.addPath(b); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "binoculars": P.addEllipse(0, 0, 200, 200); P.addEllipse(160, 0, 200, 200); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    else: P.addEllipse(0, 0, 200, 200)
    return P


def lens_unit_path(spec):
    """(outline in the box -1..1, width / height) for a lens shape spec, or None for the classic circle."""
    spec = str(spec or "").strip()
    if not spec or spec == "circle": return None
    if spec in _LENS_CACHE: return _LENS_CACHE[spec]
    kind, _, arg = spec.partition(":"); path = None
    try:
        if kind == "text" and arg:
            path = QPainterPath(); emoji = any(ord(ch) > 0x2000 for ch in arg)
            f = QFont("Segoe UI Emoji" if emoji else "Arial Black"); f.setPixelSize(200)
            if not emoji: f.setWeight(QFont.Weight.Black)
            path.addText(0, 0, f, arg[:24]); path.setFillRule(Qt.FillRule.WindingFill); path = path.simplified()
            if emoji: path = _silhouette(path)               # emoji outlines are line drawings: the lens takes their solid outer shape
        elif kind == "svg" and arg: path = _svg_path(arg); path.setFillRule(Qt.FillRule.WindingFill); path = path.simplified()
        elif kind in ("star", "polygon"): path = _named_path(kind, max(3, min(24, int(arg or 5))))
        else: path = _named_path(kind)
    except Exception as e: log_msg(f"lens shape {spec[:40]}: {e}"); path = None
    if path is None or path.isEmpty(): return None
    b = path.boundingRect()
    if b.width() < 1 or b.height() < 1: return None
    aspect = max(0.4, min(2.6, b.width() / b.height()))
    # Fitted whole into a box of that ratio (a very long or tall shape gets a little empty space), then written in -1..1.
    k = min(2.0 * aspect / b.width(), 2.0 / b.height()); t = QTransform(); t.scale(k / aspect, k)
    t.translate(-b.center().x(), -b.center().y())
    out = (t.map(path), aspect); _LENS_CACHE[spec] = out
    if len(_LENS_CACHE) > 40: _LENS_CACHE.pop(next(iter(_LENS_CACHE)))
    return out


def lens_path(spec, center, rw, rh):
    """The lens outline at its size on screen."""
    got = lens_unit_path(spec); path = QPainterPath()
    if got is None: path.addEllipse(center, rw, rh); return path
    return QTransform().translate(center.x(), center.y()).scale(rw, rh).map(got[0])


if _OS.name == "win":
    from platforms.win.glass import WinLiveMagnifier, lens_region  # noqa: E402,F401
else:
    class WinLiveMagnifier:
        """No live glass on this platform yet: create() says so and the lens draws from snapshots instead, as it does on a
        Windows without the Magnification API."""
        _last_circle = None

        def create(self):
            log_msg(f"LIVE: no live glass on this platform ({_OS.name}) yet"); return False

        def update(self, *a, **k): pass
        def exclude(self, hwnds): pass
        def show(self): pass
        def hide(self): pass
        def destroy(self): pass

        def cursor_phys(self):
            return _OS.cursor_pos()

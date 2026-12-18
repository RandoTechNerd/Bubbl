"""Painting helpers shared by every window: the oil film, goo and glass looks, frosted cards, text, icons and the bubble picture."""
import sys
import os
import math
from PyQt6.QtCore import Qt, QPointF, QRect, QRectF
from PyQt6.QtGui import (
    QPainter, QBrush, QPen, QColor, QPixmap, QImage, QConicalGradient, QLinearGradient, QRadialGradient,
    QPainterPath, QIcon)
try: from PyQt6.QtSvg import QSvgRenderer
except Exception: QSvgRenderer = None      # no icons then; everything else works
from mag.base import INK, INK_TEXT, ff_load, log_msg


_BUBBL_ICON = None


def get_bubbl_icon():
    """Bubbl's bubble, the same picture as Bubbl-Setup.exe and Bubbl.exe: bubble.ico when it ships alongside, else drawn."""
    global _BUBBL_ICON
    if _BUBBL_ICON is None:
        here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
        for folder in (getattr(sys, "_MEIPASS", here), here, os.path.join(here, "freefall")):
            f = os.path.join(folder, "bubble.ico")
            if os.path.exists(f):
                ic = QIcon(f)
                if not ic.isNull(): _BUBBL_ICON = ic; break
        if _BUBBL_ICON is None: _BUBBL_ICON = QIcon(bubble_pixmap(256, 1.3))
    return _BUBBL_ICON


# ==========================================
# 1c. WATER OVERLAY (Bubbl splash + status bubble)
# ==========================================
def film(x, alpha=255, pastel=0.22, tint=None):
    """Thin-film (oil on water) colour for a position 0..1, the same cosine palette as the VidShrink bubble."""
    c = [0.5 + 0.5 * math.cos(6.28318 * (x + o)) for o in (0.0, 0.33, 0.67)]
    if tint: c = [v * (1 - tint[3]) + tint[i] / 255.0 * tint[3] for i, v in enumerate(c)]   # tint = (r, g, b, how much)
    return QColor(*[int(255 * (v + (1 - v) * pastel)) for v in c], int(alpha))


def film_conical(center, phase, alpha=255, turns=2, pastel=0.22, tint=None):
    """Iridescent sweep around a circle. phase drifts it, turns = how many rainbows fit in one lap."""
    g = QConicalGradient(center, 0)
    for i in range(25): g.setColorAt(i / 24.0, film(phase + turns * i / 24.0, alpha, pastel, tint))
    return g


def blob_path(c, R, t, amp=1.0):
    """A bubble that is never quite round: the outline breathes slowly, like the VidShrink blob."""
    path = QPainterPath()
    for i in range(73):
        th = 6.28318 * i / 72.0; r = R * (1 + amp * (0.045 * math.sin(2 * th + 0.8 * t) + 0.028 * math.sin(3 * th - 1.1 * t)))
        pt = QPointF(c.x() + r * math.cos(th), c.y() + r * math.sin(th))
        if i == 0: path.moveTo(pt)
        else: path.lineTo(pt)
    path.closeSubpath(); return path


def goo_path(R, t, amp=1.0, ring=0.0, lively=0.0):
    """The home bubble's outline, centred on 0,0, moving the way the VidShrink bubble does: a heavy liquid that sags a
    little toward the bottom and never quite sits still. ring is the wobble after a poke (it squashes and springs back),
    lively adds a fine shiver. Seventy-odd points and a few sines: cheap enough to draw every frame."""
    path = QPainterPath(); fine = 0.004 * (0.4 + 2.0 * lively)
    for i in range(73):
        th = 6.28318 * i / 72.0
        r = R * (1 + amp * (0.045 * math.sin(2 * th + 0.8 * t) + 0.028 * math.sin(3 * th - 1.1 * t)) + fine * math.sin(5 * th - 1.4 * t))
        x = r * math.cos(th); y = r * math.sin(th)
        if y > 0: x *= 1.0 + 0.075 * min(1.0, y / R)          # heavier below
        pt = QPointF(x * (1.0 + 0.06 * ring), y * (1.0 - 0.10 * ring))
        if i == 0: path.moveTo(pt)
        else: path.lineTo(pt)
    path.closeSubpath(); return path


def goo_blend(c1, r1, lobes, t=0.0, soft=0.85):
    """One body of liquid with smaller lobes pulled out of it, as a single smooth outline: the same "smooth minimum" blend
    the VidShrink bubble is drawn with, so the neck is broad and there is never a corner where the parts meet.
    lobes is [(centre, radius)]. The outline is found by walking out from the body's centre in every direction until the
    liquid ends: a hundred or so directions, a dozen steps each, which costs about a millisecond."""
    def field(x, y):
        dx, dy = x - c1.x(), y - c1.y(); a = math.atan2(dy, dx)
        d = math.hypot(dx, dy) - r1 * (1 + 0.035 * math.sin(2 * a + 0.8 * t) + 0.02 * math.sin(3 * a - 1.1 * t))      # the body, never quite round
        for c, r in lobes:
            b = math.hypot(x - c.x(), y - c.y()) - r; k = soft * r + 4.0
            h = max(0.0, min(1.0, 0.5 + 0.5 * (b - d) / k)); d = b + (d - b) * h - k * h * (1 - h)                  # smooth minimum: they melt together
        return d
    far = r1 * 1.3 + max([math.hypot(c.x() - c1.x(), c.y() - c1.y()) + r * 1.4 for c, r in lobes] or [0.0])
    path = QPainterPath(); n = 112
    for i in range(n + 1):
        a = 6.28318 * (i % n) / n; ca, sa = math.cos(a), math.sin(a); lo, hi = 0.0, far
        for _ in range(13):
            mid = (lo + hi) / 2.0
            if field(c1.x() + ca * mid, c1.y() + sa * mid) < 0: lo = mid
            else: hi = mid
        pt = QPointF(c1.x() + ca * lo, c1.y() + sa * lo)
        if i == 0: path.moveTo(pt)
        else: path.lineTo(pt)
    path.closeSubpath(); return path


def metaball(c1, r1, c2, r2, v=0.5, handle=2.4, reach=2.7, thin=0.72):
    """Two bubbles joined by a neck that thins as they part. Returns the joined outline, "inside" when
    the small one is still within the big one, or None once the neck has snapped."""
    d = math.hypot(c2.x() - c1.x(), c2.y() - c1.y())
    if d <= abs(r1 - r2) + 0.5: return "inside"
    if d > r1 + r2 * reach: return None
    u1 = math.acos(max(-1.0, min(1.0, (r1 * r1 + d * d - r2 * r2) / (2 * r1 * d)))) if d < r1 + r2 else 0.0
    u2 = math.acos(max(-1.0, min(1.0, (r2 * r2 + d * d - r1 * r1) / (2 * r2 * d)))) if d < r1 + r2 else 0.0
    ang = math.atan2(c2.y() - c1.y(), c2.x() - c1.x()); spread = math.acos(max(-1.0, min(1.0, (r1 - r2) / d)))
    # the neck narrows as the gap grows
    pinch = max(0.0, min(1.0, (d - (r1 + r2) * 0.6) / max(1.0, (r1 + r2 * reach) - (r1 + r2) * 0.6))); v = v * (1 - thin * pinch)
    a1 = ang + u1 + (spread - u1) * v; a2 = ang - u1 - (spread - u1) * v
    a3 = ang + math.pi - u2 - (math.pi - u2 - spread) * v; a4 = ang - math.pi + u2 + (math.pi - u2 - spread) * v
    pt = lambda c, r, a: QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a))
    p1, p2, p3, p4 = pt(c1, r1, a1), pt(c1, r1, a2), pt(c2, r2, a3), pt(c2, r2, a4)
    d2 = min(v * handle, math.hypot(p1.x() - p3.x(), p1.y() - p3.y()) / (r1 + r2)) * min(1.0, d * 2 / (r1 + r2))
    h1 = pt(p1, r1 * d2, a1 - math.pi / 2); h2 = pt(p2, r1 * d2, a2 + math.pi / 2)
    h3 = pt(p3, r2 * d2, a3 + math.pi / 2); h4 = pt(p4, r2 * d2, a4 - math.pi / 2)
    path = QPainterPath(); path.moveTo(p1); path.cubicTo(h1, h3, p3)
    for i in range(1, 25): path.lineTo(pt(c2, r2, a3 + (a4 - a3) * i / 24.0))                       # round the far side of the small bubble
    path.cubicTo(h4, h2, p2)
    for i in range(1, 41): path.lineTo(pt(c1, r1, a2 + ((a1 - 2 * math.pi) - a2) * i / 40.0))     # and the far side of the big one
    path.closeSubpath(); return path


def paint_oil(p, path, c, R, phase, dark=0.0, strength=1.0, smoke=0.0, tint=None, thick=1.0, lobes=()):
    """The VidShrink bubble skin: almost nothing in the middle, bands of oil-film colour hugging the edge.
    dark = 0 leaves it clear glass; dark = 1 fills it with black glass so white text reads on it."""
    p.save(); p.setClipPath(path); p.setPen(Qt.PenStyle.NoPen)
    if dark > 0.01:
        g = QRadialGradient(c.x() - R * 0.4, c.y() - R * 0.5, R * 2.4); g.setColorAt(0, QColor(30, 37, 54, int(236 * dark))); g.setColorAt(1, QColor(*INK, int(244 * dark)))
        p.setBrush(QBrush(g)); p.drawPath(path)
    else:
        # Clear glass. A breath of smoke toward the edge (smoke > 0) keeps a small bubble and its glare visible on a
        # white page while staying next to invisible on a dark one. Never fully empty, so a click can land on it.
        if not lobes:
            g = QRadialGradient(c, R * 1.08); g.setColorAt(0, QColor(*INK, int(3 + 16 * smoke))); g.setColorAt(0.62, QColor(*INK, int(3 + 30 * smoke))); g.setColorAt(1, QColor(*INK, int(3 + 84 * smoke)))
            p.setBrush(QBrush(g)); p.drawPath(path)
        else:
            # Stretched into a body, a neck and a lobe: each round part is shaded from its own middle, so a lobe pulled
            # far from the body stays as clear as the body is, instead of taking the dark of the body's far edge.
            # One even, faint fill for the whole stretched shape: shading each part separately left arcs showing where they met.
            p.setBrush(QColor(*INK, int(3 + 26 * smoke))); p.drawPath(path)
    # A thin film: the colour lives in a narrow band at the very edge, like the VidShrink bubble.
    base = min(R * 0.62, 20.0 * thick); p.setBrush(Qt.BrushStyle.NoBrush); k = strength * (0.8 + 0.2 * dark)
    for wf, alpha, ph, turns in ((1.15, 16, 0.00, 1), (0.62, 34, 0.31, 2), (0.30, 78, 0.58, 2), (0.11, 180, 0.17, 3)):
        p.setPen(QPen(QBrush(film_conical(c, phase + ph, min(255, alpha * k * 1.2), turns, pastel=0.0, tint=tint)), base * wf)); p.drawPath(path)
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, int(110 * strength)), 1.8 * thick)); p.drawPath(path)   # thin dark line so the bubble still reads on a white page
    p.setPen(QPen(QBrush(film_conical(c, phase + 0.45, 215 * strength, 3, pastel=0.3, tint=tint)), 1.1 * thick)); p.drawPath(path)


def oil_glare(p, cx, cy, rw, rh, lens=0.0, strength=1.0, crescent=True, big=1.0):
    """Light on the bubble: the window-pane reflection, a soft bloom low down, a thin crescent on the far side.
    lens = 0 for a small bubble (bold, central), 1 for the open zoom lens (small and out at the rim)."""
    off = 0.36 + 0.24 * lens; size = min(rw * (0.46 - 0.30 * lens), 46.0 * big); a = (205 - 140 * lens) * strength
    pane_glint(p, cx - rw * off, cy - rh * (off + 0.04), size, a)
    br = min(rw * (0.22 - 0.12 * lens), 60.0 * big); bx, by = cx + rw * (0.14 + 0.46 * lens), cy + rh * (0.44 + 0.18 * lens)
    g = QRadialGradient(bx, by, br); g.setColorAt(0, QColor(255, 214, 236, int((58 - 34 * lens) * strength))); g.setColorAt(1, QColor(255, 214, 236, 0))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(bx, by), br, br * 0.8)
    if crescent and lens < 0.5:
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, int(48 * strength * (1 - 2 * lens))), max(1.0, rw * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(cx - rw * 0.74, cy - rh * 0.74, rw * 1.48, rh * 1.48), -40 * 16, 70 * 16)


def text_capsule(p, rect, text, font, phase, opacity=1.0):
    """A bubble stretched to hold words: tinted black glass, film on the rim, glint at the left end."""
    R = rect.height() / 2.0; path = QPainterPath(); path.addRoundedRect(rect, R, R); p.setOpacity(opacity)
    paint_oil(p, path, rect.center(), R, phase, dark=1.0); pane_glint(p, rect.x() + R * 0.72, rect.y() + R * 0.56, R * 0.42, 150)
    p.setFont(font); p.setPen(QColor(INK_TEXT)); p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text); p.setOpacity(1.0)


def film_linear(p0, p1, phase, alpha=255, span=0.8):
    g = QLinearGradient(p0, p1)
    for i in range(9): g.setColorAt(i / 8.0, film(phase + span * i / 8.0, alpha))
    return g


def pastel_text(p0, p1):
    """The white -> blue -> lavender -> pink -> peach sweep of the VidShrink wordmark."""
    g = QLinearGradient(p0, p1)
    for stop, col in ((0.0, "#FFFFFF"), (0.35, "#E4ECFF"), (0.55, "#BCD3FF"), (0.72, "#D6C2FF"), (0.87, "#FFC6E2"), (1.0, "#FFD9B0")): g.setColorAt(stop, QColor(col))
    return g


def pane_glint(p, cx, cy, size, alpha):
    """The window-pane reflection on the bubble: two slanted white slabs."""
    p.save(); p.translate(cx, cy); p.rotate(-10); p.shear(-0.38, 0); p.setPen(Qt.PenStyle.NoPen)
    g = QLinearGradient(0, -size * 0.45, 0, size * 0.45); g.setColorAt(0, QColor(255, 255, 255, int(alpha))); g.setColorAt(1, QColor(255, 255, 255, int(alpha * 0.55)))
    p.setBrush(QBrush(g)); p.drawRect(QRectF(-size * 0.46, -size * 0.45, size * 0.42, size * 0.9)); p.drawRect(QRectF(size * 0.02, -size * 0.45, size * 0.42, size * 0.9)); p.restore()


def oil_bead(p, cx, cy, r, phase, tint=None):
    """A small black oil bubble: dark glass body, iridescent skin, window glint."""
    g = QRadialGradient(cx - r * 0.3, cy - r * 0.35, r * 1.5); g.setColorAt(0, QColor(40, 50, 70, 250)); g.setColorAt(1, QColor(*INK, 252))
    p.setPen(QPen(QBrush(film_conical(QPointF(cx, cy), phase)), max(1.4, r * 0.16))); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(cx, cy), r, r)
    if tint is not None:
        t = QRadialGradient(cx + r * 0.25, cy + r * 0.35, r * 0.7); c0 = QColor(tint); c0.setAlpha(150); c1 = QColor(tint); c1.setAlpha(0); t.setColorAt(0, c0); t.setColorAt(1, c1)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(t)); p.drawEllipse(QPointF(cx, cy), r * 0.9, r * 0.9)
    pane_glint(p, cx - r * 0.32, cy - r * 0.36, r * 0.55, 235)


def glass_pill(p, rect, phase, tint=None):
    """Black glass capsule with an iridescent rim and a soft highlight across the top half."""
    rad = rect.height() / 2.0
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft()); g.setColorAt(0, QColor(20, 26, 38, 244)); g.setColorAt(1, QColor(*INK, 248))
    rim = QBrush(film_linear(rect.topLeft(), rect.bottomRight(), phase, 235)) if tint is None else QBrush(tint)
    p.setPen(QPen(rim, 1.8)); p.setBrush(QBrush(g)); p.drawRoundedRect(rect, rad, rad)
    top = QRectF(rect.x() + 5, rect.y() + 3, rect.width() - 10, rect.height() * 0.42)
    h = QLinearGradient(top.topLeft(), top.bottomLeft()); h.setColorAt(0, QColor(255, 255, 255, 40)); h.setColorAt(1, QColor(255, 255, 255, 0))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(h)); p.drawRoundedRect(top, top.height() / 2.0, top.height() / 2.0)


# ---------------------------------------------------------------- frosted glass
def card_style():
    """How Bubbl's cards look: "glass" (frosted, see-through, the default) or "solid" (the older near-black cards).
    It is card_style in the settings file."""
    return "solid" if str(ff_load().get("card_style", "glass")).strip().lower() == "solid" else "glass"


def frost(img, w, h):
    """A frosted copy of a picture of the screen, w by h logical pixels. It is shrunk a long way and grown back smoothly,
    twice, which blurs it about as much as frosted glass does for almost no work. None when there is nothing to blur."""
    if img is None or img.isNull() or w < 4 or h < 4: return None
    ign, smooth = Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    sz = lambda k: (max(2, int(w / k)), max(2, int(h / k)))
    small = img.scaled(*sz(16), ign, smooth)                                # down to a sixteenth: the fine detail is gone
    small = small.scaled(*sz(5), ign, smooth).scaled(*sz(22), ign, smooth)    # up a little and down again: the blocks melt
    out = small.scaled(*sz(5), ign, smooth).scaled(int(w), int(h), ign, smooth)
    out = out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied); out.setDevicePixelRatio(1.0)
    return out


def grab_frost(screen, rect=None):
    """A frosted picture of what is on a screen right now: rect in that screen's own logical pixels, or the whole of it.
    None when the screen cannot be read (a locked desktop, or a test with no real screen): cards then use a darker tint."""
    try:
        g = screen.geometry(); r = QRect(rect) if rect is not None else QRect(0, 0, g.width(), g.height())
        r = r.intersected(QRect(0, 0, g.width(), g.height()))
        if r.width() < 4 or r.height() < 4: return None
        pix = screen.grabWindow(0, r.x(), r.y(), r.width(), r.height())
        if pix.isNull() or pix.width() < 4: return None
        return frost(pix.toImage(), r.width(), r.height())
    except Exception as e: log_msg(f"FROST GRAB ERROR: {e}"); return None


def frost_fill(p, path, img, origin=QPointF(0, 0)):
    """Lay the frosted picture inside path. path is in the painter's current coordinates, which may be moved or scaled;
    the picture is always drawn where it really was on screen, so the card reads as a pane of glass over it."""
    if img is None: return
    p.save(); shape = p.transform().map(path); p.resetTransform(); p.setClipPath(shape); p.drawImage(origin, img); p.restore()


def glass_card(p, path, centre, R, phase, img, origin=QPointF(0, 0), dark=0.6, strength=1.0):
    """A frosted glass card: the blurred screen behind it, a see-through dark tint so white words read, a soft sheen
    across the top and the oil-film rim. With no picture of the screen it falls back to a deeper tint only."""
    frost_fill(p, path, img, origin)
    paint_oil(p, path, centre, R, phase, dark=dark if img is not None else max(dark, 0.8), strength=strength)
    b = path.boundingRect(); p.save(); p.setClipPath(path); p.setPen(Qt.PenStyle.NoPen)
    g = QLinearGradient(b.topLeft(), QPointF(b.left(), b.top() + min(b.height() * 0.45, 140.0)))
    g.setColorAt(0, QColor(255, 255, 255, 30)); g.setColorAt(1, QColor(255, 255, 255, 0)); p.setBrush(QBrush(g)); p.drawRect(b)
    p.restore()


def card_shadow(p, path, strength=1.0):
    """A soft dark halo round a card, so it stands off a busy screen without the whole screen being dimmed."""
    p.save(); p.setBrush(Qt.BrushStyle.NoBrush)
    for w, al in ((26, 10), (16, 16), (8, 24)): p.setPen(QPen(QColor(0, 0, 0, int(al * strength)), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(path)
    p.restore()


def shadow_text(p, rect, flags, text, strength=1.0):
    """Words on glass: a soft dark shadow just under them first, so they stay readable whatever shows through."""
    pen = QPen(p.pen()); rect = QRectF(rect)
    p.setPen(QColor(0, 0, 0, int(70 * strength)))
    for dx, dy in ((-1.0, 1.0), (1.0, 1.0), (0.0, 2.2)): p.drawText(rect.translated(dx, dy), flags, text)
    p.setPen(QColor(0, 0, 0, int(150 * strength))); p.drawText(rect.translated(0, 1.2), flags, text)
    p.setPen(pen); p.drawText(rect, flags, text)


def wrap_words(fm, text, max_w, max_lines):
    """Break text into lines that fit max_w, keeping its own line breaks. Past max_lines the last line ends in an ellipsis."""
    lines = []
    for para in str(text).replace("\r", "").split("\n"):
        cur = ""
        for word in para.split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        lines.append(cur)
    while lines and not lines[-1]: lines.pop()
    if len(lines) > max_lines:
        last = " ".join(l for l in lines[max_lines - 1:] if l)
        lines = lines[:max_lines - 1] + [fm.elidedText(last + " …", Qt.TextElideMode.ElideRight, int(max_w)) if fm.horizontalAdvance(last) <= max_w else fm.elidedText(last, Qt.TextElideMode.ElideRight, int(max_w))]
    return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]


# How the bubble carries itself. tint leans its colours (r, g, b, how much); amp and speed drive the wobble.
MOODS = {
    "idle":      {"tint": None,                   "amp": 0.9, "speed": 1.0},
    "listening": {"tint": None,                   "amp": 0.9, "speed": 1.0},
    "sound":     {"tint": (150, 235, 255, 0.22),  "amp": 0.9, "speed": 2.0},   # it hears something: a light fizz of small bubbles rises through it
    "voice":     {"tint": (150, 235, 255, 0.50),  "amp": 0.9, "speed": 2.6},   # that is a voice: it goes to dark glass and draws the sound as a wave
    "hearing":   {"tint": (150, 235, 255, 0.50),  "amp": 0.9, "speed": 2.6},   # the old name for "voice"
    "heard":     {"tint": (196, 181, 253, 0.35),  "amp": 0.9, "speed": 2.2},   # perked up
    "working":   {"tint": (255, 205, 120, 0.40),  "amp": 0.9, "speed": 3.4},   # busy
    "thinking":  {"tint": (255, 170, 90, 0.50),   "amp": 0.9, "speed": 3.2},   # asking the model: a warm orange, moving
    "muted":     {"tint": (150, 158, 176, 0.75),  "amp": 0.6, "speed": 0.3},   # not listening: grey, still, a crossed-out microphone
    "linked":    {"tint": (255, 140, 50, 0.85),   "amp": 0.9, "speed": 2.6},   # a model has just connected: orange for a moment, then back to clear
    "happy":     {"tint": (110, 240, 170, 0.60),  "amp": 0.9, "speed": 2.6},   # it worked: a little hop
    "sad":       {"tint": (255, 110, 120, 0.65),  "amp": 0.5, "speed": 0.5},   # it didn't: a shake, then it sags
    "yield":     {"tint": (125, 211, 252, 0.45),  "amp": 0.9, "speed": 0.8},   # you took over: it backs off
}


# What "make the bubble pink" can mean. "dark" fills it with black glass; "clear" is the default.
BUBBLE_COLORS = {"blue": (96, 165, 250), "pink": (244, 114, 182), "purple": (167, 139, 250), "green": (74, 222, 128), "red": (248, 113, 113),
                 "orange": (251, 146, 60), "yellow": (250, 204, 21), "gold": (234, 179, 8), "teal": (45, 212, 191), "white": (240, 244, 255)}


_ICONS = {}


def topic_icon(name, size=96):
    """A topic icon (freefall/icons/<name>.svg) as a picture in the pastel sweep of the Bubbl title, or None."""
    name = "".join(ch for ch in str(name) if ch.isalnum() or ch == "_")[:40]
    if name in _ICONS: return _ICONS[name]
    img = None
    if QSvgRenderer is not None and name:
        here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
        for folder in (os.path.join(here, "freefall", "icons"), os.path.join(here, "icons"), os.path.join(getattr(sys, "_MEIPASS", here), "icons")):
            path = os.path.join(folder, name + ".svg")
            if not os.path.exists(path): continue
            try:
                mask = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied); mask.fill(Qt.GlobalColor.transparent)
                q = QPainter(mask); q.setRenderHint(QPainter.RenderHint.Antialiasing); QSvgRenderer(path).render(q, QRectF(0, 0, size, size)); q.end()
                img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied); img.fill(Qt.GlobalColor.transparent); q = QPainter(img)
                q.fillRect(0, 0, size, size, QBrush(pastel_text(QPointF(0, 0), QPointF(size, size)))); q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn); q.drawImage(0, 0, mask); q.end()
            except Exception as e: log_msg(f"ICON ERROR {name}: {e}"); img = None
            break
    _ICONS[name] = img; return img


def bubble_pixmap(size, t, mood="idle"):
    """The bubble as a small picture: tray icon frames and the app icon."""
    pix = QPixmap(size, size); pix.fill(Qt.GlobalColor.transparent); p = QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QPointF(size / 2.0, size / 2.0); R = size * 0.42; path = blob_path(c, R, t, amp=1.9)
    k = size / 64.0   # film and glare are sized in pixels for a small on-screen bubble, so scale them up for a big picture
    paint_oil(p, path, c, R, t * 0.09, dark=1.0, strength=1.25, tint=MOODS[mood]["tint"], thick=max(1.0, k * 0.34)); oil_glare(p, c.x(), c.y(), R, R, lens=0.0, strength=1.15, big=max(1.0, k * 0.8))
    p.end(); return pix


def squircle_path(rect, now, corner):
    """The settings menu's outline for any box: straight sides and the same superellipse corners, breathing the same
    slow wobble, so the clip shelf and the menu read as one family."""
    c = rect.center(); hw, hh = rect.width() / 2.0, rect.height() / 2.0; r = max(4.0, min(corner, hw, hh)); path = QPainterPath(); first = True
    for qx, qy, a0 in ((1, 1, 0.0), (-1, 1, 90.0), (-1, -1, 180.0), (1, -1, 270.0)):
        cx, cy = c.x() + qx * (hw - r), c.y() + qy * (hh - r)
        for i in range(19):
            th = math.radians(a0 + 90.0 * i / 18.0); cs, sn = math.cos(th), math.sin(th)
            wob = 1 + 0.02 * math.sin(3 * th + now * 0.9) + 0.015 * math.sin(5 * th - now * 0.7)
            pt = QPointF(cx + r * wob * math.copysign(abs(cs) ** 0.42, cs), cy + r * wob * math.copysign(abs(sn) ** 0.42, sn))
            if first: path.moveTo(pt); first = False
            else: path.lineTo(pt)
    path.closeSubpath(); return path


def clip_icon(p, name, c, s, col, width=1.4):
    """A small line icon, s across, centred on c: text, picture, files, paste, copy, pin or delete. Drawn, not an emoji."""
    p.save(); p.translate(c); p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(col, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); h = s / 2.0
    if name == "text":
        for k, w in enumerate((1.0, 0.8, 1.0, 0.55)):
            y = -h * 0.72 + k * h * 0.48; p.drawLine(QPointF(-h * 0.85, y), QPointF(-h * 0.85 + 1.7 * h * w, y))
    elif name == "picture":
        p.drawRoundedRect(QRectF(-h, -h * 0.78, s, h * 1.56), h * 0.22, h * 0.22)
        m = QPainterPath(QPointF(-h * 0.8, h * 0.6)); m.lineTo(-h * 0.25, -h * 0.05); m.lineTo(h * 0.15, h * 0.35); m.lineTo(h * 0.45, h * 0.08); m.lineTo(h * 0.8, h * 0.6); p.drawPath(m)
        p.drawEllipse(QPointF(h * 0.42, -h * 0.36), h * 0.15, h * 0.15)
    elif name == "files":
        d = QPainterPath(QPointF(-h * 0.7, -h)); d.lineTo(h * 0.25, -h); d.lineTo(h * 0.7, -h * 0.55); d.lineTo(h * 0.7, h); d.lineTo(-h * 0.7, h); d.closeSubpath(); p.drawPath(d)
        f = QPainterPath(QPointF(h * 0.25, -h)); f.lineTo(h * 0.25, -h * 0.55); f.lineTo(h * 0.7, -h * 0.55); p.drawPath(f)
        p.drawLine(QPointF(-h * 0.38, h * 0.05), QPointF(h * 0.38, h * 0.05)); p.drawLine(QPointF(-h * 0.38, h * 0.45), QPointF(h * 0.2, h * 0.45))
    elif name == "paste":
        p.drawRoundedRect(QRectF(-h * 0.75, -h * 0.75, h * 1.5, h * 1.75), h * 0.2, h * 0.2); p.drawRoundedRect(QRectF(-h * 0.35, -h * 0.98, h * 0.7, h * 0.42), h * 0.12, h * 0.12)
        p.drawLine(QPointF(0, -h * 0.2), QPointF(0, h * 0.62)); p.drawLine(QPointF(-h * 0.3, h * 0.32), QPointF(0, h * 0.62)); p.drawLine(QPointF(h * 0.3, h * 0.32), QPointF(0, h * 0.62))
    elif name == "copy":
        p.drawRoundedRect(QRectF(-h * 0.85, -h * 0.85, h * 1.2, h * 1.3), h * 0.2, h * 0.2); p.drawRoundedRect(QRectF(-h * 0.35, -h * 0.35, h * 1.2, h * 1.3), h * 0.2, h * 0.2)
    elif name == "pin":
        p.rotate(35); p.drawRoundedRect(QRectF(-h * 0.4, -h * 1.0, h * 0.8, h * 0.42), h * 0.12, h * 0.12)          # a push pin, leaning over
        body = QPainterPath(QPointF(-h * 0.28, -h * 0.58)); body.lineTo(-h * 0.42, -h * 0.12); body.lineTo(h * 0.42, -h * 0.12); body.lineTo(h * 0.28, -h * 0.58); p.drawPath(body)
        p.drawLine(QPointF(-h * 0.62, -h * 0.12), QPointF(h * 0.62, -h * 0.12)); p.drawLine(QPointF(0, -h * 0.12), QPointF(0, h * 0.95))
    elif name == "delete":
        p.drawLine(QPointF(-h * 0.85, -h * 0.6), QPointF(h * 0.85, -h * 0.6)); p.drawLine(QPointF(-h * 0.25, -h * 0.9), QPointF(h * 0.25, -h * 0.9))
        b = QPainterPath(QPointF(-h * 0.62, -h * 0.6)); b.lineTo(-h * 0.48, h * 0.95); b.lineTo(h * 0.48, h * 0.95); b.lineTo(h * 0.62, -h * 0.6); p.drawPath(b)
        p.drawLine(QPointF(-h * 0.18, -h * 0.2), QPointF(-h * 0.15, h * 0.6)); p.drawLine(QPointF(h * 0.18, -h * 0.2), QPointF(h * 0.15, h * 0.6))
    p.restore()

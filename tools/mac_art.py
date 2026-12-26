"""The Mac app's pictures, drawn with Bubbl's own paint (mag/paint.py): the app icon, and the window the download opens.
Run by build_mac.sh:  python ../tools/mac_art.py build
"""
import math
import os
import random
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen" if "--offscreen" in sys.argv else "cocoa")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QApplication
from mag.base import BUBBL_STAGE

WINDOW = (720, 480)                    # the installer window's inside, in points (mac_dmg.py lays the icons out on it)
APP_AT, FOLDER_AT, ICON = (190, 262), (530, 262), 112
LENS = 104                             # how far the glass round each icon reaches


def squircle(rect, n=5.0):
    """Apple's icon outline, near enough: a superellipse."""
    c, a, b = rect.center(), rect.width() / 2, rect.height() / 2; path = QPainterPath()
    for i in range(361):
        t = math.radians(i); x, y = math.cos(t), math.sin(t)
        pt = QPointF(c.x() + a * math.copysign(abs(x) ** (2 / n), x), c.y() + b * math.copysign(abs(y) ** (2 / n), y))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    return path


def glow(p, x, y, r, col, alpha):
    g = QRadialGradient(x, y, r); a = QColor(col); a.setAlpha(alpha); b = QColor(col); b.setAlpha(0)
    g.setColorAt(0, a); g.setColorAt(1, b); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(x, y), r, r)


def backdrop(p, w, h):
    g = QLinearGradient(0, 0, w, h)
    for stop, col in ((0, "#10162B"), (0.5, "#171C3A"), (1, "#0C1020")): g.setColorAt(stop, QColor(col))
    p.fillRect(QRectF(0, 0, w, h), QBrush(g))
    glow(p, w * 0.14, h * 0.18, w * 0.52, "#3F6BFF", 70); glow(p, w * 0.88, h * 0.22, w * 0.46, "#C25CFF", 62)
    glow(p, w * 0.80, h * 0.98, w * 0.50, "#FF7EB6", 58); glow(p, w * 0.20, h * 1.02, w * 0.46, "#2ED3C6", 50)


def bubble(p, x, y, r, t, dark=0.0, strength=1.0, wob=0.6):
    from mag.paint import blob_path, oil_glare, paint_oil
    c = QPointF(x, y); path = blob_path(c, r, t, amp=wob); k = r / 27.0
    paint_oil(p, path, c, r, t * 0.09, dark=dark, strength=strength, thick=max(0.35, k * 0.34)); oil_glare(p, x, y, r, r, strength=min(1.0, strength), big=max(0.4, k * 0.8))


def icon(size):
    im = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied); im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im); p.setRenderHint(QPainter.RenderHint.Antialiasing); s = size / 1024.0; p.scale(s, s)
    plate = squircle(QRectF(100, 100, 824, 824)); p.setClipPath(plate); p.translate(100, 100); backdrop(p, 824, 824); p.translate(-100, -100)
    glow(p, 512, 520, 430, "#A9BEFF", 190)
    bubble(p, 512, 516, 312, 1.3, dark=0.9, strength=1.7, wob=1.0)
    for x, y, r, t in ((792, 262, 44, 2.0), (842, 372, 22, 0.4), (236, 800, 32, 3.1)): bubble(p, x, y, r, t, strength=1.6)
    p.setClipping(False); g = QLinearGradient(0, 100, 0, 924); g.setColorAt(0, QColor(255, 255, 255, 110)); g.setColorAt(0.5, QColor(255, 255, 255, 25)); g.setColorAt(1, QColor(255, 255, 255, 50))
    p.setPen(QPen(QBrush(g), 5)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(squircle(QRectF(102.5, 102.5, 819, 819))); p.end()
    return im


def lens(p, x, y, r, t):
    """A pearl of glass for an icon to sit in, light enough for Finder's black name under it."""
    from mag.paint import blob_path
    glow(p, x, y, r * 1.42, "#A9BEFF", 105)
    path = blob_path(QPointF(x, y), r, t, amp=0.35); g = QRadialGradient(x - r * 0.3, y - r * 0.45, r * 1.9)
    for stop, col in ((0, "#FFFFFF"), (0.45, "#EEF1FF"), (0.72, "#E2DBFF"), (1, "#FFD9EA")): g.setColorAt(stop, QColor(col))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawPath(path)
    bubble(p, x, y, r, t, strength=1.25, wob=0.35)


def installer(scale):
    from mag.paint import pastel_text
    w, h = WINDOW; im = QImage(w * scale, h * scale, QImage.Format.Format_RGB32); im.setDotsPerMeterX(round(2834.65 * scale)); im.setDotsPerMeterY(round(2834.65 * scale))
    p = QPainter(im); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform); p.scale(scale, scale)
    backdrop(p, w, h); rnd = random.Random(11)
    spots = []                                                 # small bubbles drifting up, clear of the icons, the logo and the words
    while len(spots) < 30:
        r = rnd.choice((3, 4, 5, 7, 9, 12, 17)); x, y = rnd.uniform(8, w - 8), rnd.uniform(8, h - 8)
        clear = all(math.hypot(x - a, y - b) > LENS + r + 12 for a, b in (APP_AT, FOLDER_AT)) and not (215 < x < 505 and (y < 128 or y > 392)) and not (270 < x < 450 and 200 < y < 330)
        if clear and all(math.hypot(x - a, y - b) > r + c + 9 for a, b, c in spots): spots.append((x, y, r)); bubble(p, x, y, r, rnd.uniform(0, 9), strength=0.95)
    lens(p, *APP_AT, LENS, 1.0); lens(p, *FOLDER_AT, LENS, 4.2)
    x0, x1 = APP_AT[0] + LENS + 13, FOLDER_AT[0] - LENS - 13   # the way across: a trail of bubbles that grows into an arrowhead
    for i in range(5):
        f = i / 4.0; glow(p, x0 + (x1 - x0 - 38) * f, APP_AT[1] - 16 * math.sin(math.pi * f), 12 + 9 * f, "#C9D6FF", 95); bubble(p, x0 + (x1 - x0 - 38) * f, APP_AT[1] - 16 * math.sin(math.pi * f), 5.0 + 6.0 * f, 1.0 + i, strength=1.6)
    tip = QPainterPath(QPointF(x1 - 17, APP_AT[1] - 15)); tip.lineTo(x1, APP_AT[1]); tip.lineTo(x1 - 17, APP_AT[1] + 15)
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(pastel_text(QPointF(x1 - 20, APP_AT[1] - 15), QPointF(x1, APP_AT[1] + 15))), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(tip)
    logo = QImage(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "bubbl-logo-oil.png")); lw = 176.0; lh = lw * logo.height() / logo.width()
    p.drawImage(QRectF((w - lw) / 2, 18, lw, lh), logo)
    f = QFont("Avenir Next"); f.setPixelSize(21); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
    p.setPen(QPen(QBrush(pastel_text(QPointF(210, 0), QPointF(510, 0))), 1)); p.drawText(QRectF(0, 398, w, 30), Qt.AlignmentFlag.AlignCenter, f"Drag Bubbl{BUBBL_STAGE} into Applications")
    f.setPixelSize(13); f.setWeight(QFont.Weight.Medium); p.setFont(f); p.setPen(QColor(201, 212, 240, 215))
    p.drawText(QRectF(0, 428, w, 22), Qt.AlignmentFlag.AlignCenter, "Then open it and say “Hey Bubbl”"); p.end()
    return im


def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); app = QApplication(sys.argv[:1])
    folder = os.path.join(out, "Bubbl.iconset"); os.makedirs(folder, exist_ok=True); big = icon(1024)
    for n in (16, 32, 128, 256, 512):
        for k in (1, 2):
            im = big if n * k == 1024 else big.scaled(n * k, n * k, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            im.save(os.path.join(folder, f"icon_{n}x{n}{'@2x' if k == 2 else ''}.png"))
    subprocess.run(["iconutil", "-c", "icns", folder, "-o", os.path.join(out, "Bubbl.icns")], check=True)
    a, b = os.path.join(out, "installer.png"), os.path.join(out, "installer@2x.png"); installer(1).save(a); installer(2).save(b)
    subprocess.run(["tiffutil", "-cathidpicheck", a, b, "-out", os.path.join(out, "installer.tiff")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    del app


if __name__ == "__main__":
    main()

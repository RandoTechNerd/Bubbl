"""The coin flip, on the bubble: the bubble turns into the user's coin (mag/coin_faces, from their design), tosses it
up with the same physics as the web demo (a 1150 ms arc, 5 to 7 spins that ease out, a little Y and Z wobble, then a
280 ms bounce), and it lands on the face that was decided before the toss. Silver unless gold or copper is chosen.
Drawn with QPainter: the face squashes with the spin, an edge band gives it thickness, a glint sweeps across, and a
shadow on the ground shrinks as it rises. A short metallic toss and land sound, made here (no files from the net).
"""
import math
import os
import random
import struct
import time
from PyQt6.QtCore import Qt, QPointF, QRectF, QByteArray
from PyQt6.QtGui import QPainter, QColor, QImage, QRadialGradient, QLinearGradient, QPen, QBrush, QPainterPath

HERE = os.path.dirname(os.path.abspath(__file__))
FLIGHT, BOUNCE = 1.15, 0.28
FINISHES = {   # the design's finish tokens
    "gold":   {"face": ("#fff3b0", "#f5c542", "#d49b1a", "#8f620a"), "rim_in": "#a87410", "rim_out": "#ffe98a", "edge": ("#96680c", "#e6b83a", "#6e4905"), "fill": "#fce38a", "stroke": "#8c5f08", "glow": (245, 197, 66)},
    "silver": {"face": ("#ffffff", "#e2e8f0", "#94a3b8", "#475569"), "rim_in": "#475569", "rim_out": "#f8fafc", "edge": ("#64748b", "#cbd5e1", "#334155"), "fill": "#f1f5f9", "stroke": "#475569", "glow": (203, 213, 225)},
    "copper": {"face": ("#ffd7ba", "#e08e5a", "#b85d2b", "#6e3110"), "rim_in": "#7c3814", "rim_out": "#ffc499", "edge": ("#7a3612", "#d6814f", "#4f2008"), "fill": "#f5b487", "stroke": "#692c0c", "glow": (224, 142, 90)},
}
_FACES = {}


def face_image(side, finish, size):
    """The flat face (round, with rims and the design on it), cached per side, finish and size."""
    key = (side, finish, int(size))
    if key in _FACES:
        return _FACES[key]
    f = FINISHES.get(finish, FINISHES["silver"]); s = int(size)
    img = QImage(s, s, QImage.Format.Format_ARGB32_Premultiplied); img.fill(0)
    p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    g = QRadialGradient(QPointF(s * 0.35, s * 0.30), s * 0.75)
    for at, col in zip((0.0, 0.30, 0.68, 1.0), f["face"]): g.setColorAt(at, QColor(col))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QRectF(0, 0, s, s))
    k = s / 196.0
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(f["rim_out"]), 5 * k)); p.drawEllipse(QRectF(2.5 * k, 2.5 * k, s - 5 * k, s - 5 * k))
    p.setPen(QPen(QColor(f["rim_in"]), 3 * k)); p.drawEllipse(QRectF(6.5 * k, 6.5 * k, s - 13 * k, s - 13 * k))
    inner = QRadialGradient(QPointF(s / 2, s / 2), s / 2)                                     # the inset shadow round the edge
    inner.setColorAt(0.82, QColor(0, 0, 0, 0)); inner.setColorAt(1.0, QColor(0, 0, 0, 115))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(inner)); p.drawEllipse(QRectF(0, 0, s, s))
    try:
        from PyQt6.QtSvg import QSvgRenderer
        svg = open(os.path.join(HERE, "coin_faces", f"{side}.svg"), encoding="utf-8").read()
        svg = svg.replace("{EMBOSS_STROKE}", f["stroke"]).replace("{EMBOSS_FILL}", f["fill"])
        r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        r.render(p, QRectF(s * 0.05, s * 0.05, s * 0.9, s * 0.9))
    except Exception:
        pass
    p.end(); _FACES[key] = img
    return img


def _wav(path, partials, length, decay_end, attack=0.006):
    """A short metallic ping (sine partials with a fast attack and an exponential fall), written once as a WAV."""
    if os.path.exists(path):
        return path
    rate = 22050; n = int(rate * length); frames = bytearray()
    for i in range(n):
        t = i / rate; v = 0.0
        for k, (freq, peak) in enumerate(partials):
            end = decay_end - k * 0.06
            env = (t / attack) if t < attack else math.exp(-6.9 * (t - attack) / max(0.05, end - attack))
            v += peak * env * math.sin(2 * math.pi * freq * (1 + 0.02 * min(1, t / 0.12)) * t)
        frames += struct.pack("<h", int(max(-1, min(1, v * 2.2)) * 32000))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(frames)) + frames)
    return path


def sounds(folder):
    """The toss and land sounds (the design's partials), made the first time."""
    return (_wav(os.path.join(folder, "coin_toss.wav"), [(2850, 0.11), (4280, 0.045), (5910, 0.045)], 0.5, 0.45),
            _wav(os.path.join(folder, "coin_land.wav"), [(1950, 0.10), (3120, 0.04), (4800, 0.04)], 0.24, 0.18, attack=0.004))


def play(path):
    try:
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass


# ------------------------------------------------------------------ the frames rendered from the design itself
# tools/coin_frames.mjs renders the user's coin in headless Chrome, tools/coin_pack.py packs it here. All of it is read
# once (at start, in the background), kept compressed in memory, and a frame is decoded only when it is shown.
FRAMES_DIR = os.path.join(HERE, "coin_frames")
_ASSETS = {}


def load_assets():
    """Read the packed frames into memory once. {} when there are none (the drawn coin is used instead)."""
    if _ASSETS.get("loaded"):
        return _ASSETS
    try:
        import json
        idx = json.load(open(os.path.join(FRAMES_DIR, "index.json"), encoding="utf-8"))
        bins = {t["name"]: open(os.path.join(FRAMES_DIR, t["name"] + ".bin"), "rb").read() for t in idx["tosses"]}
        rest = {k: open(os.path.join(FRAMES_DIR, v), "rb").read() for k, v in idx.get("rest", {}).items()}
        _ASSETS.update(index=idx, bins=bins, rest=rest)
    except Exception:
        pass
    _ASSETS["loaded"] = True
    return _ASSETS


def _decode(data):
    img = QImage(); img.loadFromData(QByteArray(data), "WEBP")
    return img


class Toss:
    """One toss. result "heads" or "tails" is decided by Bubbl before it starts."""

    def __init__(self, result, finish="silver", size=96.0, sound_dir=None, now=None, frames=True):
        self.result = "tails" if str(result).lower().startswith("t") else "heads"
        self.finish = finish if finish in FINISHES else "silver"
        self.size = size; self.t0 = time.monotonic() if now is None else now
        self.clip = None; self._shown = (-1, None)
        a = load_assets() if frames else {}
        if a.get("index"):
            picks = [t for t in a["index"]["tosses"] if t["finish"] == self.finish and t["outcome"] == self.result]
            if picks:
                t = random.choice(picks); self.clip = (a["bins"][t["name"]], t["frames"], a["index"]["fps"], a["index"].get("coin_frac", 0.726))
                self.name = t["name"]
        start = 0.0
        spins = 5 + random.randint(0, 2)
        target = 0.0 if self.result == "heads" else 180.0
        self.start, self.total = start, spins * 360.0 + (target - start) % 360.0
        self.wy = random.choice((-1, 1)) * (12 + random.random() * 14); self.wz = random.choice((-1, 1)) * (6 + random.random() * 10)
        self.peak = size * 1.07                                  # the design: 210 px up for a 196 px coin
        self.sounds = sounds(sound_dir) if sound_dir else None; self._landed = False
        if self.sounds: play(self.sounds[0])

    def at(self, now):
        """(rotX, rotY, rotZ in degrees, height above the ground in pixels, morph 0..1, done) at this moment."""
        e = now - self.t0
        morph = min(1.0, e / 0.16)
        if e < FLIGHT:
            t = e / FLIGHT; h = self.peak * 4 * t * (1 - t)
            rx = self.start + self.total * (1 - (1 - t) ** 2.2); env = math.sin(t * math.pi)
            return rx, math.sin(t * math.pi * 2.5) * self.wy * env, math.sin(t * math.pi * 1.5) * self.wz * env, h, morph, False
        if not self._landed:
            self._landed = True
            if self.sounds: play(self.sounds[1])
        bt = min(1.0, (e - FLIGHT) / BOUNCE)
        base = self.start + self.total
        return base + math.sin(bt * math.pi * 2) * 8 * (1 - bt), math.sin(bt * math.pi) * 4 * (1 - bt), 0.0, 16 * (self.size / 196.0) * math.sin(bt * math.pi) * (1 - bt * 0.4), 1.0, e >= FLIGHT + BOUNCE

    def frame_at(self, now):
        """The rendered frame for this moment (decoded now; the one already shown is reused), or None."""
        if not self.clip:
            return None
        blob, offs, fps, _ = self.clip
        i = max(0, min(len(offs) - 1, int((now - self.t0) * fps)))
        if self._shown[0] != i:
            o, n = offs[i]; self._shown = (i, _decode(blob[o:o + n]))      # skipped frames are never decoded
        return self._shown[1]

    def face_up(self, rx):
        return "heads" if math.cos(math.radians(rx)) >= 0 else "tails"

    def paint(self, p, ground, now, start_d=None, shadow=True):
        """Draw it with its resting centre at `ground` (the bubble's centre). start_d: the bubble's size, to grow from."""
        rx, ry, rz, h, morph, done = self.at(now)
        d = self.size if start_d is None else start_d + (self.size - start_d) * morph
        c = QPointF(ground.x(), ground.y() - h)
        p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # the shadow on the ground: smaller and fainter as it rises
        lift = min(1.0, h / max(1.0, self.peak)); sw = d * (0.9 - 0.45 * lift); sh = d * 0.16 * (1 - 0.4 * lift)
        sg = QRadialGradient(QPointF(ground.x(), ground.y() + d * 0.52), sw / 2)
        sg.setColorAt(0.0, QColor(0, 0, 0, int(150 * (1 - 0.6 * lift)))); sg.setColorAt(1.0, QColor(0, 0, 0, 0))
        if shadow:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(sg)); p.save(); p.translate(ground.x(), ground.y() + d * 0.52); p.scale(1.0, sh / max(1.0, sw)); p.drawEllipse(QPointF(0, 0), sw / 2, sw / 2); p.restore()
        img = self.frame_at(now)
        if img is not None and not img.isNull():
            box = d / self.clip[3]                                      # the frame holds the coin with room round it
            p.drawImage(QRectF(c.x() - box / 2, c.y() - box / 2, box, box), img)
            p.restore()
            return done
        # the coin, drawn (when the rendered frames are missing): spin about X squashes it; Y wobble narrows it; Z turns it
        cx = math.cos(math.radians(rx)); sy = max(0.04, abs(cx)); sx = max(0.25, abs(math.cos(math.radians(ry))))
        thick = d * 0.09 * abs(math.sin(math.radians(rx)))                                             # how much edge shows
        p.translate(c); p.rotate(rz)
        f = FINISHES[self.finish]
        if thick > 0.5:
            edge = QLinearGradient(QPointF(-d / 2, 0), QPointF(d / 2, 0))
            for i, at in enumerate((0.0, 0.18, 0.36, 0.5, 0.64, 0.82, 1.0)): edge.setColorAt(at, QColor(f["edge"][i % 3]))
            band = QPainterPath(); band.addRoundedRect(QRectF(-d / 2 * sx, -thick / 2, d * sx, thick), thick / 2, thick / 2)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(edge))
            p.drawEllipse(QRectF(-d / 2 * sx, -d / 2 * sy + (thick / 2 if cx >= 0 else -thick / 2), d * sx, d * sy))   # the far rim
            p.drawPath(band)
        side = self.face_up(rx)
        img = face_image(side, self.finish, max(24, int(d)))
        p.save(); p.translate(0, (-thick / 2 if cx >= 0 else thick / 2)); p.scale(sx, sy)            # each face reads upright when it lands, as on the design
        p.drawImage(QRectF(-d / 2, -d / 2, d, d), img)
        # the glint: a light band sweeping across as it turns
        sweep = math.sin(math.radians(rx)) * 1.15 + ry * 0.015; op = 0.25 + abs(math.sin(math.radians(rx))) * 0.65
        clip = QPainterPath(); clip.addEllipse(QRectF(-d / 2, -d / 2, d, d)); p.setClipPath(clip)
        gl = QLinearGradient(QPointF(-d * (0.6 - sweep), -d * 0.3), QPointF(d * (0.6 + sweep), d * 0.3))
        for at, a in ((0.30, 0), (0.42, 30), (0.50, 165), (0.58, 30), (0.70, 0)): gl.setColorAt(at, QColor(255, 255, 255, int(a * op)))
        p.setBrush(QBrush(gl)); p.drawRect(QRectF(-d, -d, d * 2, d * 2))
        p.restore(); p.restore()
        return done

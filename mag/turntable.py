"""The model in the bubble, held in the hand: drag to turn it, let go mid-swing and it coasts, wheel or pinch to zoom,
double-click to set it turning by itself again. The card it sits on still lets clicks through; only the round pad over the
model takes the mouse. Pictures are drawn on a thread of their own (mag/shine.py), so a heavy model never holds up the
bubble, the lens or the mouse."""
import json
import math
import os
import sys
import threading
import time
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PyQt6.QtWidgets import QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget
from mag import shine
from mag.base import APP_DIR, log_msg

TILT = -64.0                                                      # how far the model leans toward the viewer to start with
VIEWS = {"front": (0, -90), "back": (180, -90), "left": (90, -90), "right": (-90, -90), "top": (0, 0), "bottom": (0, -180), "corner": (-35, TILT), "start": (0, TILT)}


def _shine_words():
    """freefall/brepshine.py (the looks by name): bundled in the installed app, beside this file in the source copy."""
    here = os.path.join(APP_DIR, "freefall")
    if os.path.isdir(here) and here not in sys.path: sys.path.append(here)
    import brepshine
    return brepshine


class Turntable:
    """Which way the model faces and how close it is. Angles in degrees: yaw about its own upright, pitch tipping it over."""
    SPIN = 34.0                                                   # degrees a second, turning by itself

    def __init__(self):
        self.reset()

    def reset(self):
        self.yaw, self.pitch, self.zoom = -20.0, TILT, 1.0; self.spin = True; self.held = False; self.vy = self.vp = 0.0; self.goal = None; self._at = time.monotonic(); self.touched = 0.0

    def matrix(self):
        import numpy as np
        a, t = math.radians(self.yaw), math.radians(self.pitch); ca, sa, ct, st = math.cos(a), math.sin(a), math.cos(t), math.sin(t)
        return np.array([[ca, -sa, 0], [sa * ct, ca * ct, -st], [sa * st, ca * st, ct]], dtype="float32")

    def step(self, now=None):
        """Moves it on to now: turning by itself, coasting after a throw, or swinging round to a view that was asked for."""
        now = time.monotonic() if now is None else now; dt = max(0.0, min(0.1, now - self._at)); self._at = now
        if self.held: return
        if self.goal is not None:
            k = 1 - math.exp(-dt * 9.0); dy, dp, dz = self.goal[0] - self.yaw, self.goal[1] - self.pitch, self.goal[2] - self.zoom
            self.yaw += dy * k; self.pitch += dp * k; self.zoom += dz * k
            if abs(dy) < 0.3 and abs(dp) < 0.3 and abs(dz) < 0.004: self.yaw, self.pitch, self.zoom = self.goal; self.goal = None
        elif self.spin: self.yaw += self.SPIN * dt
        elif self.vy or self.vp:
            self.yaw += self.vy * dt; self.pitch += self.vp * dt; f = math.exp(-dt * 3.2); self.vy *= f; self.vp *= f
            if abs(self.vy) + abs(self.vp) < 2.0: self.vy = self.vp = 0.0
        self._wrap()

    def _wrap(self):
        if self.goal is None: self.yaw = (self.yaw + 180) % 360 - 180; self.pitch = (self.pitch + 180) % 360 - 180

    def moving(self): return self.held or self.spin or self.goal is not None or bool(self.vy or self.vp)

    def grab(self): self.held = True; self.spin = False; self.goal = None; self.vy = self.vp = 0.0; self.touched = time.monotonic()

    def drag(self, dx, dy, dt=0.016):
        """Dragged by (dx, dy) pixels: the near side follows the hand, also when the model has been tipped upside down."""
        up = 1.0 if math.sin(math.radians(self.pitch)) <= 0 else -1.0; ky, kp = dx * 0.45 * up, dy * 0.45; self.yaw += ky; self.pitch += kp; self._wrap()
        dt = max(0.004, min(0.1, dt)); self.vy = 0.6 * self.vy + 0.4 * ky / dt; self.vp = 0.6 * self.vp + 0.4 * kp / dt; self.touched = time.monotonic()

    def drop(self, still=False):
        """Let go. still: the hand had stopped first, so it stays where it was put."""
        self.held = False; lim = lambda v: max(-540.0, min(540.0, v)); self.vy, self.vp = (0.0, 0.0) if still else (lim(self.vy), lim(self.vp)); self._at = time.monotonic(); self.touched = self._at

    def closer(self, k): self.zoom = max(0.4, min(6.0, self.zoom * k)); self.goal = None if self.goal is None else (self.goal[0], self.goal[1], self.zoom); self.touched = time.monotonic()

    def go(self, view=None, yaw=0.0, pitch=0.0, zoom=None):
        """Swings round to a named view, or on by so many degrees, the short way."""
        base = self.goal or (self.yaw, self.pitch, self.zoom)
        if view in VIEWS: y, p = VIEWS[view]
        else: y, p = base[0] + yaw, base[1] + pitch
        if view in VIEWS: y = self.yaw + ((y - self.yaw + 180) % 360 - 180); p = self.pitch + ((p - self.pitch + 180) % 360 - 180)
        self.goal = (y, p, max(0.4, min(6.0, zoom if zoom else (1.0 if view in VIEWS else base[2])))); self.spin = False; self.vy = self.vp = 0.0; self.touched = self._at = time.monotonic()

    def state(self): return {"yaw": round(self.yaw, 1), "pitch": round(self.pitch, 1), "zoom": round(self.zoom, 2), "spin": self.spin, "held": self.held}


class Artist:
    """Draws the model on its own thread, always the newest request and never a queue of old ones. The picture's size
    settles by itself where this computer keeps up; once the model rests, one large sharp picture is made."""
    def __init__(self):
        self._cv = threading.Condition(); self._want = None; self._busy = False; self.image = None; self.made = 0; self.px = 420; self.ms = 0.0; self.error = ""; self._mesh = {}; self._thread = None; self._quit = False

    def ask(self, path, R, zoom, mat, full, sharp):
        """full: the most pixels across that the screen can show. sharp: it is resting, so take the time."""
        with self._cv:
            self._want = (path, R, zoom, mat, int(full), bool(sharp))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="bubble-model", daemon=True); self._thread.start()
            self._cv.notify()

    def forget(self):
        with self._cv: self._want = None; self.image = None; self.error = ""

    def stop(self):
        with self._cv: self._quit = True; self._cv.notify()

    def mesh(self, path):
        at = os.path.getmtime(path)
        if self._mesh.get("path") != path or self._mesh.get("at") != at: self._mesh = {"path": path, "at": at, "mesh": shine.load(path)}
        return self._mesh["mesh"]

    def _run(self):
        idle = 0
        while True:
            with self._cv:
                if self._want is None and not self._quit: self._cv.wait(5.0)
                if self._quit: return
                want, self._want = self._want, None; self._busy = want is not None
            if want is None:
                idle += 1
                if idle > 12:
                    with self._cv:
                        if self._want is None: self._thread = None; self._mesh = {}; return      # nothing on screen for a minute: let the memory go
                continue
            idle = 0; path, R, zoom, mat, full, sharp = want; size = min(full, 1100) if sharp else max(220, min(full, self.px))
            try:
                t0 = time.perf_counter(); pic = shine.render(self.mesh(path), R, zoom, mat, size); ms = (time.perf_counter() - t0) * 1000
                img = QImage(pic.tobytes(), size, size, size * 4, QImage.Format.Format_RGBA8888_Premultiplied).copy(); self.image = img; self.made += 1; self.error = ""
                if not sharp:
                    self.ms = ms if not self.ms else self.ms * 0.8 + ms * 0.2
                    if self.ms > 36: self.px = max(220, int(self.px * 0.92))
                    elif self.ms < 22: self.px = min(900, int(self.px * 1.05) + 1)
            except Exception as e:
                if not self.error: log_msg(f"MODEL DRAW ERROR: {type(e).__name__}: {e}")
                self.error = f"{type(e).__name__}: {e}"
            self._busy = False


class GrabPad(QWidget):
    """The round, all but invisible patch over the model that takes the mouse (the card round it does not). A layered
    window only takes clicks where something is painted, so it paints a whisper."""
    def __init__(self, table, on_touch):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setWindowTitle("Bubbl Model")
        self.setCursor(Qt.CursorShape.OpenHandCursor); self.table = table; self._touch = on_touch; self._from = None; self._when = 0.0

    def place(self, rect):
        r = rect.toRect()
        if r != self.geometry(): self.setGeometry(r); self.setMask(QRegion(self.rect(), QRegion.RegionType.Ellipse))
        if not self.isVisible(): self.show()

    def hide(self):
        if self.table.held: self.table.drop(still=True)          # put away mid-drag: never left thinking it is held
        self._from = None; self.setCursor(Qt.CursorShape.OpenHandCursor); super().hide()

    def paintEvent(self, e):
        p = QPainter(self); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 1)); p.drawRect(self.rect())

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton: return
        self._from = e.globalPosition(); self._when = time.monotonic(); self.table.grab(); self.setCursor(Qt.CursorShape.ClosedHandCursor); self._touch()

    def mouseMoveEvent(self, e):
        if self._from is None: return
        if not e.buttons() & Qt.MouseButton.LeftButton: self._let_go(True); return      # the release went somewhere else
        at, now = e.globalPosition(), time.monotonic(); self.table.drag(at.x() - self._from.x(), at.y() - self._from.y(), now - self._when); self._from, self._when = at, now; self._touch()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._from is not None: self._let_go(time.monotonic() - self._when > 0.09)

    def _let_go(self, still): self._from = None; self.table.drop(still=still); self.setCursor(Qt.CursorShape.OpenHandCursor); self._touch()

    def mouseDoubleClickEvent(self, e):
        self._from = None; self.table.drop(still=True); self.table.goal = None; self.table.spin = True; self._touch()

    def wheelEvent(self, e):
        d = e.pixelDelta().y() if not e.pixelDelta().isNull() else e.angleDelta().y() / 2.0
        if d: self.table.closer(math.exp(max(-120.0, min(120.0, d)) * 0.004)); self._touch()
        e.accept()

    def event(self, e):
        if e.type() == QEvent.Type.NativeGesture and e.gestureType() == Qt.NativeGestureType.ZoomNativeGesture: self.table.closer(max(0.5, 1.0 + float(e.value()))); self._touch(); return True      # a pinch on a Mac's trackpad
        return super().event(e)


SHINE_QSS = """QWidget#shine { background: transparent; } QLabel { color:#DCE7F2; font: 600 9pt 'Segoe UI'; } QLabel#head { font: 700 11pt 'Segoe UI'; color:#EEF6FF; }
QToolButton { border:2px solid transparent; border-radius:12px; padding:1px; background:rgba(255,255,255,10); } QToolButton:hover { background:rgba(125,211,252,50); } QToolButton:checked { border-color:#7DD3FC; background:rgba(125,211,252,40); }
QPushButton { color:#DCE7F2; background:rgba(255,255,255,16); border:1px solid rgba(125,211,252,80); border-radius:9px; padding:3px 8px; font: 600 8pt 'Segoe UI'; } QPushButton:hover { background:rgba(125,211,252,60); } QPushButton:checked { background:rgba(125,211,252,110); color:#FFFFFF; }
QSlider::groove:horizontal { height:4px; border-radius:2px; background:rgba(255,255,255,50); } QSlider::sub-page:horizontal { background:#7DD3FC; border-radius:2px; } QSlider::handle:horizontal { width:14px; height:14px; margin:-5px 0; border-radius:7px; background:#EEF6FF; }"""


class ShinePanel(QWidget):
    """BREPcode's Shine lab, beside the model: swatches of every kind of material, and sliders for how shiny it is, the
    hologram, the glitter and how see-through. What is picked shows at once, and is kept with the model."""
    W = 316

    def __init__(self, on_change, on_touch):
        super().__init__()
        self.setObjectName("shine"); self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setWindowTitle("Bubbl Shine"); self.setStyleSheet(SHINE_QSS); self.setFixedWidth(self.W)
        self.words = _shine_words(); self._change = on_change; self._touch = on_touch; self.mat = {}; self.look = None; self._setting = False; self.swatches = {}; self._todo = []; self._drag = None
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 16); v.setSpacing(7); top = QHBoxLayout(); h = QLabel("Shine"); h.setObjectName("head"); top.addWidget(h); top.addStretch(1)
        self.b_colour = QPushButton("Color"); self.b_colour.clicked.connect(self._colour); top.addWidget(self.b_colour); x = QPushButton("Close"); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        g = QGridLayout(); g.setSpacing(4); v.addLayout(g)
        for i, name in enumerate(self.words.PANEL):
            b = QToolButton(); b.setCheckable(True); b.setFixedSize(52, 52); b.setIconSize(QSize(44, 44)); b.setToolTip(name.capitalize()); b.clicked.connect(lambda _=False, n=name: self._pick(n)); g.addWidget(b, i // 5, i % 5); self.swatches[name] = b; self._todo.append(name)
        self.sliders = {}
        for key, label in (("shine", "Shine"), ("holo", "Hologram"), ("flake", "Glitter"), ("clear", "See-through")):
            row = QHBoxLayout(); l = QLabel(label); l.setFixedWidth(80); s = QSlider(Qt.Orientation.Horizontal); s.setRange(0, 100); s.valueChanged.connect(lambda n, k=key: self._slid(k, n)); row.addWidget(l); row.addWidget(s); v.addLayout(row); self.sliders[key] = s
        row = QHBoxLayout(); row.setSpacing(3); self.pats = {}
        for key, label in (("foil", "Foil"), ("hex", "Hex"), ("shards", "Shards"), ("star", "Star"), ("guilloche", "Swirl"), ("flake", "Flake")):
            b = QPushButton(label); b.setCheckable(True); b.clicked.connect(lambda _=False, k=key: self._pattern(k)); row.addWidget(b); self.pats[key] = b
        v.addLayout(row); self._fill = QTimer(self); self._fill.setInterval(8); self._fill.timeout.connect(self._one)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(QPen(QColor(150, 215, 255, 110), 1.2)); p.setBrush(QColor(12, 17, 27, 238)); p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 26, 26)

    def show_for(self, mat, look, card, screen):
        """Beside the card, on the side with room."""
        self.load(mat, look); self.adjustSize(); x = card.right() + 14
        if x + self.width() > screen.right() - 6: x = card.left() - 14 - self.width()
        if x < screen.left() + 6: x = screen.right() - self.width() - 8
        self.move(int(x), int(max(screen.top() + 8, min(card.center().y() - self.height() / 2, screen.bottom() - self.height() - 8)))); self.show(); self.raise_()
        if self._todo: self._fill.start()

    def _one(self):
        """The swatches are balls of the real material, drawn one at a time so opening the panel never waits for them."""
        if not self._todo or not self.isVisible(): self._fill.stop(); return
        name = self._todo.pop(0)
        try:
            pic = shine.render(_ball(), Turntable().matrix(), 1.0, self.words.mat_for(name), 88, fill=0.45); self.swatches[name].setIcon(QIcon(QPixmap.fromImage(QImage(pic.tobytes(), 88, 88, 88 * 4, QImage.Format.Format_RGBA8888_Premultiplied).copy())))
        except Exception as ex: log_msg(f"SHINE SWATCH ERROR: {name}: {ex}")

    def load(self, mat, look):
        self._setting = True; self.mat = json.loads(json.dumps(mat)); self.look = look
        for n, b in self.swatches.items(): b.setChecked(n == look)
        val = {"shine": self.words.shininess(self.mat), "holo": self.mat.get("holo", 0) or 0, "flake": min(1.0, float((self.mat.get("flake") or {}).get("s", 0)) / 0.4), "clear": self.mat.get("clear", 0) or 0}
        for k, s in self.sliders.items(): s.setValue(int(float(val[k]) * 100 + 0.5))
        for k, b in self.pats.items(): b.setChecked(bool(self.mat.get("holo")) and self.mat.get("pattern", "foil") == k)
        c = self.mat.get("color") or [125, 211, 252]; self.b_colour.setStyleSheet(f"QPushButton {{ background: rgb({int(c[0])},{int(c[1])},{int(c[2])}); color: {'#101823' if sum(c[:3]) > 380 else '#FFFFFF'}; }}"); self._setting = False

    def _said(self, look):
        self._touch(); self.load(self.mat, look); self._change(self.mat, look)

    def _pick(self, name): self.mat = self.words.mat_for(name); self._said(name)

    def _slid(self, key, n):
        if self._setting: return
        w = self.words; v = n / 100.0
        if key == "shine": self.mat = w.set_shine(self.mat, v)
        elif key == "flake": f = {"d": 3.4, "k": 2.2, **(self.mat.get("flake") or {}), "s": 0.0}; self.mat = w.nudge({**self.mat, "flake": f}, "flake", v * 2)
        else: self.mat = w.nudge({**self.mat, key: 0}, key, v)
        self._touch(); self._change(self.mat, self.look)
        for k, b in self.pats.items(): b.setChecked(bool(self.mat.get("holo")) and self.mat.get("pattern", "foil") == k)

    def _pattern(self, k):
        self.mat = {**(self.mat if self.mat.get("holo") else self.words.nudge(self.mat, "holo", 0.9)), "pattern": k}; self._said(self.look)

    def _colour(self):
        c = self.mat.get("color") or [125, 211, 252]; d = QColorDialog(QColor(*[int(x) for x in c[:3]]), self); d.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog); d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); d.currentColorChanged.connect(self._coloured); d.open()                    # open, not exec: nothing waits on it

    def _coloured(self, q):
        self.mat = {**self.mat, "color": [q.red(), q.green(), q.blue()]}; self.mat.pop("grad", None); self._said(self.look)

    def mousePressEvent(self, e): self._drag = e.globalPosition().toPoint() - self.pos()
    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton: self.move(e.globalPosition().toPoint() - self._drag)
    def mouseReleaseEvent(self, e): self._drag = None


_BALL = None


def _ball():
    global _BALL
    if _BALL is None:
        import numpy as np
        la, lo = 20, 36; P = lambda i, j: (math.sin(math.pi * i / la) * math.cos(2 * math.pi * j / lo), math.sin(math.pi * i / la) * math.sin(2 * math.pi * j / lo), math.cos(math.pi * i / la))
        t = [q for i in range(la) for j in range(lo) for q in ((P(i, j), P(i + 1, j), P(i + 1, j + 1)), (P(i, j), P(i + 1, j + 1), P(i, j + 1)))]; v = np.array(t, dtype="float32")
        area = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1); v = v[area > 1e-6]; _BALL = {"v": v, "n": v.copy(), "mm": 15.0, "solid": True}
    return _BALL

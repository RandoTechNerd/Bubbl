"""Bubbl carrying things about the screen: a smaller bubble buds off, goes to a file on the desktop, takes it in, carries it
over and sets it down. Only drawing. The files are moved by freefall/tidy.py, which says over UDP where to go and when.

Click-through, never takes the keyboard, and never touches the pointer: the person's mouse stays theirs, and a mouse that
moves still means stop.

A Mac's desktop shows a moved file up to four seconds late, so two things fill the gap, both only until the desktop has
caught up: a *stand-in* (the file's picture and name, where it was set down) and a *patch* (the wallpaper, over an icon
whose file has already gone). tidy.py says when the desktop has caught up; without a word from it they go by themselves.
"""
import math
import os
import sys
import threading
import time

from PyQt6.QtCore import QFileInfo, QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QGuiApplication, QImage, QImageReader, QPainter, QPainterPath, QPen,
                         QPixmap, QRadialGradient)
from PyQt6.QtWidgets import QFileIconProvider, QWidget

from mag.base import log_msg
from mag.paint import film_conical, oil_glare, paint_oil
from platforms import P as _OS

IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".svg", ".ico"}
QUIET = 6.0             # seconds without a word from tidy.py before it all goes away by itself
KEEP = 7.0              # the longest a patch or a stand-in stays
POP = 0.2               # seconds for a picture to go into the bubble, or out of it


def _ease(u):
    u = max(0.0, min(1.0, u)); return u * u * (3 - 2 * u)


def _spring(u):
    """0 to 1 with a small overshoot: something put down with a little life in it."""
    u = max(0.0, min(1.0, u)); return 1 - (1 - u) ** 3 * math.cos(u * 7.0)


def _mix(a, b, u):
    return QRectF(a.x() + (b.x() - a.x()) * u, a.y() + (b.y() - a.y()) * u, a.width() + (b.width() - a.width()) * u, a.height() + (b.height() - a.height()) * u)


class Carrier(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Carrier")
        self._pics = {}; self._asked = set(); self._lock = threading.Lock(); self._icons = None
        self._font = QFont(); self._font.setPixelSize(12); self._font.setWeight(QFont.Weight.Medium)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)
        self._blank()

    def _blank(self):
        self.pos_ = None                 # where the small bubble is (on the whole desktop), or None when it is not out
        self._v = (0.0, 0.0); self._grow = 0.0; self._leg = None; self._home = False; self._load = None; self._trail = []; self._rings = []
        self._down = []; self._patches = []; self._wall = None; self._last = time.monotonic(); self._heard = self._last; self._dirty = None; self._trail_at = 0.0
        self._shake = 0.0

    # ------------------------------------------------------------------ what tidy.py says
    def handle(self, msg):
        """One message. Rectangles are raw screen coordinates, as the rest of the messages have them."""
        op = str(msg.get("op", "")); self._heard = time.monotonic()
        if op == "open":
            self._wall = None; path = str(msg.get("wall") or "")
            if path and os.path.exists(path):
                pm = QPixmap(path)
                if not pm.isNull() and msg.get("at"): self._wall = (self._rect(msg["at"]), pm)
            return {"ok": True}
        if op == "peek": self._fetch([str(x) for x in (msg.get("paths") or [])][:6]); return {"ok": True}
        if op == "go": self._go(self._rect(msg["to"]), max(0.02, min(5.0, float(msg.get("secs", 0.5))))); return {"ok": True}
        if op == "take": self._take(str(msg.get("path") or ""), str(msg.get("name") or ""), self._rect(msg["at"]), self._rect(msg["patch"]) if msg.get("patch") else None); return {"ok": True}
        if op == "set": self._set(self._rect(msg["at"]), str(msg.get("name") or ""), bool(msg.get("into"))); return {"ok": True}
        if op == "seen": self._seen(str(msg.get("name") or ""), self._rect(msg["at"]) if msg.get("at") else None); return {"ok": True}
        if op == "no": self._shake = 1.0; self._run(); return {"ok": True}
        if op == "home": self._go_home(); return {"ok": True}
        if op == "clear": self.clear(); return {"ok": True}
        return {"ok": False, "reason": "unknown op"}

    def state(self):
        """For ping: where it is and what it holds (the tests look)."""
        if not self.isVisible(): return None
        return {"at": [round(self.pos_.x()), round(self.pos_.y())] if self.pos_ is not None else None, "holds": self._load["name"] if self._load else "",
                "down": [d["name"] for d in self._down if not d["into"]], "patches": [v["name"] for v in self._patches], "r": round(self._radius(), 1)}

    def clear(self):
        self.timer.stop(); self.hide(); self._blank(); self.owner.home.set_traveller(None, 0)

    def _rect(self, r):
        l, t, r_, b = (float(v) for v in r[:4]); scr = self.owner._screen_for_phys((l + r_) / 2, (t + b) / 2) if sys.platform != "darwin" else None
        if scr is None: return QRectF(l, t, r_ - l, b - t)                  # a Mac's own coordinates are Qt's
        g = scr.geometry(); d = scr.devicePixelRatio()
        return QRectF(g.x() + (l - g.x()) / d, g.y() + (t - g.y()) / d, (r_ - l) / d, (b - t) / d)

    # ------------------------------------------------------------------ moving
    def _full(self):
        return max(30.0, 25.0 * self.owner.home.k * 1.18)                  # a little bigger than the resting bubble, so it reads as the one at work

    def _radius(self):
        r0 = min(15.0, self._full()); return r0 + (self._full() - r0) * self._grow

    def _spot(self, rect):
        """The middle of an icon, moved in just enough that no part of the bubble is off the screen or under the menu bar."""
        return self._inside(rect.center())

    def _inside(self, c):
        scr = QGuiApplication.screenAt(c.toPoint()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); g = scr.geometry(); m = self._full() * 1.12 + 2
        top = max(a.top(), g.top())
        return QPointF(min(max(c.x(), g.left() + m), g.left() + g.width() - m), min(max(c.y(), top + m), g.top() + g.height() - m))

    def _run(self):
        if not self.isVisible():
            self.show(); self.raise_(); self.owner.home.raise_()
        if not self.timer.isActive(): self._last = time.monotonic()
        self.timer.start(8)

    def _on(self, pt):
        scr = QGuiApplication.screenAt(pt.toPoint()) or QGuiApplication.primaryScreen()
        if self.geometry() != scr.geometry(): self.setGeometry(scr.geometry())

    def _go(self, rect, secs):
        to = self._spot(rect); self._on(to); now = time.monotonic()
        if self.pos_ is None:
            sock = self.owner.home.socket_global(); self.pos_ = QPointF(sock) if sock is not None else QPointF(to.x(), to.y() + 160); self._grow = 0.0; self._v = (0.0, 0.0)
        a = QPointF(self.pos_); dx, dy = to.x() - a.x(), to.y() - a.y(); far = math.hypot(dx, dy)
        lift = min(70.0, far * 0.14); n = (-dy / far * lift, dx / far * lift) if far > 1 else (0.0, 0.0); g = self.geometry()
        in_x, in_y = g.center().x() - (a.x() + to.x()) / 2, -abs(dx) * 4 - 1                      # a shallow arc: bowed upward, or toward the middle of the screen when it goes straight up or down
        if n[0] * in_x + n[1] * in_y < 0: n = (-n[0], -n[1])
        self._leg = {"a": a, "b": to, "n": n, "t": now, "secs": secs}; self._home = False; self._run()

    def _go_home(self):
        if self.pos_ is None: self._home = True; self._run(); return
        sock = self.owner.home.socket_global(); b = QPointF(sock) if sock is not None else QPointF(self.pos_)
        far = math.hypot(b.x() - self.pos_.x(), b.y() - self.pos_.y())
        self._leg = {"a": QPointF(self.pos_), "b": b, "n": (0.0, -min(60.0, far * 0.1)), "t": time.monotonic(), "secs": max(0.35, min(0.7, far / 1800.0))}
        if self._load: self._load["fade"] = time.monotonic()
        self._home = True; self._run()

    # ------------------------------------------------------------------ taking and setting down
    def _take(self, path, name, rect, patch):
        now = time.monotonic(); at = self.pos_ or rect.center()
        self._load = {"path": path, "name": name, "from": rect.translated(-at.x(), -at.y()), "t": now, "fade": None, "off": [0.0, 0.0]}
        self._fetch([path]); self._rings.append([QPointF(rect.center()), now, rect.width() * 0.7])
        if patch is not None and self._wall is not None:
            box, pm = self._wall; cover = patch.intersected(box); s = pm.width() / max(1.0, box.width())
            if not cover.isEmpty():
                self._patches.append({"name": name, "rect": cover, "t": now, "seen": None,
                                      "pm": pm.copy(QRectF((cover.x() - box.x()) * s, (cover.y() - box.y()) * s, cover.width() * s, cover.height() * s).toRect())})
        self._run()

    def _held(self):
        """The rectangle a picture has inside the bubble, round 0, 0."""
        s = self._full() * 1.16; return QRectF(-s / 2, -s / 2, s, s)

    def _set(self, rect, name, into):
        now = time.monotonic(); ld = self._load
        if ld is None: return
        at = self.pos_ or rect.center(); start = self._held().translated(at.x() + ld["off"][0], at.y() + ld["off"][1])
        self._down.append({"name": name, "path": ld["path"], "a": start, "b": rect, "t": now, "into": into, "seen": None})
        self._rings.append([QPointF(rect.center()), now + POP * 0.5, rect.width() * (0.62 if into else 0.8)]); self._load = None; self._run()

    def _seen(self, name, at):
        now = time.monotonic()
        if not any(x["name"] == name for x in self._patches + self._down): return
        for v in self._patches:
            if v["name"] == name and v["seen"] is None: v["seen"] = now
        for d in self._down:
            if d["name"] == name and d["seen"] is None and not d["into"]:
                d["seen"] = max(now, d["t"] + POP)
                if at is not None and (abs(at.x() - d["b"].x()) > 2 or abs(at.y() - d["b"].y()) > 2):
                    d["a"], d["b"], d["t"], d["slid"] = QRectF(d["b"]), at, now, True                        # the desktop put it somewhere else: it slides over there
                    d["seen"] = now + POP
        self._run()

    # ------------------------------------------------------------------ the files' pictures
    def _fetch(self, paths):
        new = [p for p in paths if p and p not in self._pics and p not in self._asked]
        if not new: return
        self._asked.update(new)
        if len(self._asked) > 400: self._asked = set(new)
        threading.Thread(target=self._read, args=(new,), daemon=True).start()

    def _read(self, paths):
        for path in paths:
            img = None
            try:
                if os.path.splitext(path)[1].lower() in IMAGES:
                    rd = QImageReader(path); rd.setAutoTransform(True); z = rd.size()
                    if z.isValid() and max(z.width(), z.height()) > 256: rd.setScaledSize(z.scaled(QSize(256, 256), Qt.AspectRatioMode.KeepAspectRatio))
                    img = rd.read()
                if (img is None or img.isNull()) and not os.path.isdir(path):
                    raw = _OS.file_picture(path, 256)
                    img = QImage.fromData(raw) if raw else None
            except Exception as e: log_msg(f"CARRIER PICTURE: {type(e).__name__}: {e}")
            if img is not None and not img.isNull():
                with self._lock: self._pics[path] = img

    def _picture(self, path):
        """The best picture there is of it now: its own, once it has been read, else the icon its kind of file has."""
        with self._lock:
            got = self._pics.get(path)
            if isinstance(got, QImage): got = self._pics[path] = QPixmap.fromImage(got)
            if len(self._pics) > 80:
                for k in list(self._pics)[:40]: self._pics.pop(k); self._asked.discard(k)
        if got is not None: return got
        try:
            if self._icons is None: self._icons = QFileIconProvider()
            key = "\0" + path
            if key not in self._pics:
                there = os.path.lexists(path)
                if not there: return None
                pm = self._icons.icon(QFileInfo(path)).pixmap(QSize(256, 256)); self._pics[key] = pm if not pm.isNull() and pm.width() >= 32 else None
            return self._pics[key]
        except Exception: return None

    def _draw_file(self, p, path, box, alpha=1.0):
        pm = self._picture(path); p.save(); p.setOpacity(p.opacity() * max(0.0, min(1.0, alpha)))
        if pm is not None:
            s = min(box.width() / pm.width(), box.height() / pm.height()); w, h = pm.width() * s, pm.height() * s
            at = QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)
            if "\0" + path not in self._pics or self._pics.get("\0" + path) is not pm:            # its own picture, not an icon with a shape of its own: the thin white edge the desktop gives it
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 60)); p.drawRoundedRect(at.adjusted(-1.5, 0, 1.5, 3), 3, 3)
                p.setBrush(QColor(255, 255, 255)); p.drawRoundedRect(at.adjusted(-1.5, -1.5, 1.5, 1.5), 2.5, 2.5)
            p.drawPixmap(at, pm, QRectF(pm.rect()))
        else:                                                            # a sheet of paper with its kind on it
            h = box.height() * 0.94; w = h * 0.78; x, y = box.center().x() - w / 2, box.center().y() - h / 2; f = w * 0.26
            sheet = QPainterPath(); sheet.moveTo(x, y); sheet.lineTo(x + w - f, y); sheet.lineTo(x + w, y + f); sheet.lineTo(x + w, y + h); sheet.lineTo(x, y + h); sheet.closeSubpath()
            p.setPen(QPen(QColor(120, 130, 150), 1)); p.setBrush(QColor(250, 251, 253)); p.drawPath(sheet)
            fold = QPainterPath(); fold.moveTo(x + w - f, y); fold.lineTo(x + w - f, y + f); fold.lineTo(x + w, y + f); fold.closeSubpath(); p.setBrush(QColor(214, 220, 230)); p.drawPath(fold)
            kind = os.path.splitext(path)[1].lstrip(".").upper()[:5]
            if kind:
                fnt = QFont(self._font); fnt.setPixelSize(max(6, int(h * 0.17))); fnt.setWeight(QFont.Weight.Bold); p.setFont(fnt); p.setPen(QColor(110, 120, 140))
                p.drawText(QRectF(x, y + h * 0.62, w, h * 0.26), Qt.AlignmentFlag.AlignCenter, kind)
        p.restore()

    def _draw_name(self, p, name, box, alpha):
        fm = QFontMetrics(self._font); wide = 112; words = os.path.splitext(name)[0] if _OS.name == "win" else name; lines = [words]
        if fm.horizontalAdvance(words) > wide:
            cut = len(words)
            while cut > 1 and fm.horizontalAdvance(words[:cut]) > wide: cut -= 1
            sp = words.rfind(" ", 0, cut + 1); cut = sp if sp > 3 else cut
            lines = [words[:cut].rstrip(), fm.elidedText(words[cut:].strip(), Qt.TextElideMode.ElideMiddle, wide)]
        p.save(); p.setFont(self._font); p.setOpacity(max(0.0, min(1.0, alpha))); y = box.bottom() + 3
        for ln in lines:
            r = QRectF(box.center().x() - 70, y, 140, fm.height())
            p.setPen(QColor(0, 0, 0, 150)); p.drawText(r.translated(0, 1.2), Qt.AlignmentFlag.AlignCenter, ln)
            p.setPen(QColor(255, 255, 255)); p.drawText(r, Qt.AlignmentFlag.AlignCenter, ln); y += fm.height() - 1
        p.restore()

    # ------------------------------------------------------------------ every frame
    def _tick(self):
        try: self._step()
        except Exception as e: log_msg(f"CARRIER ERROR: {type(e).__name__}: {e}"); self.clear()

    def _step(self):
        now = time.monotonic(); dt = max(0.001, min(0.05, now - self._last)); self._last = now; home = self.owner.home
        if self.pos_ is not None and not self._home and now - self._heard > QUIET: self._go_home()          # nobody is steering any more
        moving = False
        if self.pos_ is not None:
            old = QPointF(self.pos_); lg = self._leg
            if lg:
                if self._home:                                           # the resting bubble may be on the move itself (it grows as it talks)
                    s = home.socket_global()
                    if s is not None: lg["b"] = QPointF(s)
                u = (now - lg["t"]) / lg["secs"]; e = _ease(u); b = 4 * e * (1 - e)
                self.pos_ = QPointF(lg["a"].x() + (lg["b"].x() - lg["a"].x()) * e + lg["n"][0] * b, lg["a"].y() + (lg["b"].y() - lg["a"].y()) * e + lg["n"][1] * b); moving = True
                if not self._home and u > 0.25: self.pos_ = self._inside(self.pos_)
                if self._home: self._grow = min(self._grow, max(0.0, 1.0 - max(0.0, u - 0.35) / 0.6))
                if u >= 1:
                    self._leg = None
                    if self._home: self.pos_ = None; self._load = None; self._grow = 0.0; home.set_traveller(None, 0)
            if self.pos_ is not None:
                if not self._home: self._grow = min(1.0, self._grow + dt / 0.28)
                vx, vy = (self.pos_.x() - old.x()) / dt, (self.pos_.y() - old.y()) / dt; k = min(1.0, dt * 14)
                self._v = (self._v[0] + (vx - self._v[0]) * k, self._v[1] + (vy - self._v[1]) * k)
                if self._load:                                           # what it carries trails a little behind, and swings to rest
                    lim = self._full() * 0.2; o = self._load["off"]
                    for i in (0, 1): o[i] += (max(-lim, min(lim, -self._v[i] * 0.012)) - o[i]) * min(1.0, dt * 12)
                if math.hypot(*self._v) > 260 and now - self._trail_at > 0.028:
                    self._trail_at = now; j = (len(self._trail) * 2.399) % 6.283; r = self._radius()
                    self._trail.append([self.pos_.x() + math.cos(j) * r * 0.55, self.pos_.y() + math.sin(j) * r * 0.55, now, 2.2 + (len(self._trail) * 37 % 10) * 0.045 * r * 0.16])
                home.set_traveller(self.pos_, self._radius())
        self._shake = max(0.0, self._shake - dt / 0.45)
        self._trail = [t for t in self._trail if now - t[2] < 0.55]; self._rings = [r for r in self._rings if now - r[1] < 0.5]
        self._patches = [v for v in self._patches if now - v["t"] < KEEP and (v["seen"] is None or now - v["seen"] < 0.15)]
        self._down = [d for d in self._down if (now - d["t"] < POP * 1.25 if d["into"] else (now - d["t"] < KEEP and (d["seen"] is None or now - d["seen"] < 0.3)))]
        busy = moving or self.pos_ is not None or self._trail or self._rings or any(d["into"] or d["seen"] is not None or now - d["t"] < 0.5 for d in self._down) or any(v["seen"] is not None for v in self._patches)
        if not busy and not self._down and not self._patches:
            if self._home or now - self._heard > QUIET: self.clear(); return
        self.timer.setInterval(8 if busy else 60)
        o = self.geometry().topLeft(); box = self._extent().translated(-o.x(), -o.y()).toAlignedRect().adjusted(-3, -3, 3, 3)
        both = box if self._dirty is None else box.united(self._dirty); self._dirty = box
        if busy or both != box: self.repaint(both)

    def _extent(self):
        """Everything drawn now, in one rectangle."""
        out = QRectF()
        if self.pos_ is not None: r = self._radius() * 1.4 + 12; out = QRectF(self.pos_.x() - r, self.pos_.y() - r, r * 2, r * 2)
        if self._load and self.pos_ is not None and time.monotonic() - self._load["t"] < POP * 1.8: out = out.united(self._load["from"].translated(self.pos_).adjusted(-8, -8, 8, 8))
        for t in self._trail: out = out.united(QRectF(t[0] - 16, t[1] - 40, 32, 56))
        for c, _, r in self._rings: out = out.united(QRectF(c.x() - r * 2, c.y() - r * 2, r * 4, r * 4))
        for d in self._down: out = out.united(d["a"].united(d["b"]).adjusted(-60, -14, 60, 48))
        for v in self._patches: out = out.united(v["rect"])
        return out

    def paintEvent(self, ev):
        p = QPainter(self)
        try:
            p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source); p.fillRect(ev.rect(), Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            o = self.geometry().topLeft(); p.translate(-o.x(), -o.y()); self._paint(p, time.monotonic())
        except Exception as e: log_msg(f"CARRIER PAINT: {type(e).__name__}: {e}")
        finally: p.end()

    def _paint(self, p, now):
        for v in self._patches: p.drawPixmap(v["rect"], v["pm"], QRectF(v["pm"].rect()))
        for d in self._down:
            u = (now - d["t"]) / POP
            if d["into"]:
                e = _ease(u / 1.25); c = d["b"].center(); s = d["b"].width() * 0.3; self._draw_file(p, d["path"], _mix(d["a"], QRectF(c.x() - s / 2, c.y() - s / 2, s, s), e), 1 - max(0.0, e - 0.55) / 0.45)
            else:
                out = 1.0 if d["seen"] is None or now < d["seen"] else 1 - (now - d["seen"]) / 0.3
                box = _mix(d["a"], d["b"], _ease(u) if d.get("slid") else _spring(u / 1.8)); self._draw_file(p, d["path"], box, out); self._draw_name(p, d["name"], box, min(1.0 if d.get("slid") else u, out))
        for c, t, r in self._rings:
            u = (now - t) / 0.42
            if 0 < u < 1:
                R = r * (0.7 + 0.9 * (1 - (1 - u) ** 3)); p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, int(190 * (1 - u))), 2.4)); p.drawEllipse(c, R, R)
                p.setPen(QPen(QBrush(film_conical(c, now * 0.2, 150 * (1 - u), 2, pastel=0.3)), 5)); p.drawEllipse(c, R + 3, R + 3)
        for x, y, t, r in self._trail:
            u = (now - t) / 0.55; c = QPointF(x, y - 26 * u); a = 1 - u
            p.setBrush(QColor(255, 255, 255, int(34 * a))); p.setPen(QPen(QColor(255, 255, 255, int(170 * a)), 1.2)); p.drawEllipse(c, r, r)
        if self.pos_ is not None: self._paint_bubble(p, now)

    def _paint_bubble(self, p, now):
        r = self._radius(); c = QPointF(self.pos_)
        if self._shake: c.setX(c.x() + math.sin(self._shake * 22) * 9 * self._shake)
        ld = self._load
        if ld:
            u = (now - ld["t"]) / POP; box = _mix(ld["from"], self._held(), _spring(u / 1.6)).translated(c.x() + ld["off"][0], c.y() + ld["off"][1])
            g = QRadialGradient(c, r); g.setColorAt(0, QColor(12, 18, 34, 70)); g.setColorAt(1, QColor(12, 18, 34, 34)); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(c, r, r)
            self._draw_file(p, ld["path"], box, 1.0 if ld["fade"] is None else 1 - (now - ld["fade"]) / 0.3)
        if self.owner.home.bridging and r < 26: return                    # still joined to the resting bubble, which draws them as one
        speed = math.hypot(*self._v); st = min(0.16, speed / 9000.0); a = math.atan2(self._v[1], self._v[0]); path = QPainterPath()
        for i in range(61):                                              # round, stretched a little the way it is going
            th = 6.28318 * i / 60; q = r * (1 + 0.018 * math.sin(2 * th + now * 5) + 0.012 * math.sin(3 * th - now * 6)); x, y = q * math.cos(th) * (1 + st), q * math.sin(th) * (1 - st * 0.7)
            pt = QPointF(c.x() + x * math.cos(a) - y * math.sin(a), c.y() + x * math.sin(a) + y * math.cos(a)); path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath(); red = (255, 96, 96) if self._shake > 0.05 else None
        paint_oil(p, path, c, r, now * 0.25, dark=0.0, strength=1.0, smoke=0.35 if ld else 0.9, tint=red); oil_glare(p, c.x(), c.y(), r, r, lens=0.55 if ld else 0.0)

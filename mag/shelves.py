"""Things kept on the screen: sticky notes, timers and the clip shelf (My clips)."""
import ctypes
from ctypes import wintypes
import os
import sys
import time
import json
import math
from PyQt6.QtWidgets import QApplication, QWidget, QMenu, QToolTip
from PyQt6.QtCore import Qt, QTimer, QEvent, QAbstractNativeEventFilter, QPoint, QPointF, QRect, QRectF, QUrl
from PyQt6.QtGui import (
    QPainter, QBrush, QPen, QColor, QPixmap, QImage, QFont, QFontMetrics, QPainterPath, QCursor, QGuiApplication)
try: from PyQt6.QtGui import QAccessible, QAccessibleEvent
except ImportError: QAccessible = QAccessibleEvent = None   # some PyQt6 builds leave these out; setAccessibleName still tells screen readers itself
from mag.base import (
    INK, INK_TEXT, QUICK_QSS, VK_ALT, VK_CONTROL, ff_dir, ff_load, ff_save, force_foreground, is_key_pressed,
    P, log_msg)
from mag.paint import (
    clip_icon, film_conical, film_linear, paint_oil, pane_glint, shadow_text, squircle_path, wrap_words)


# ---------------------------------------------------------------- sticky notes and screen annotations
STICKY_PAPER = {"yellow": "#FFE987", "pink": "#FFBFD2", "blue": "#B5DDFF", "green": "#C2F0B8", "orange": "#FFCF96"}


def stickies_path(): return os.path.join(ff_dir(), "stickies.json")


def stickies_load():
    try:
        with open(stickies_path(), encoding="utf-8") as f: return [n for n in json.load(f) if isinstance(n, dict)]
    except Exception: return []


def stickies_save(items):
    tmp = stickies_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(items, f, indent=1)
    os.replace(tmp, stickies_path())


class StickyNote(QWidget):
    """One Bubbl sticky note: drag it anywhere, double-click to change the words, X to throw it away. It stays on top."""
    W, H = 236, 214

    def __init__(self, board, note):
        super().__init__()
        self.board = board; self.note = dict(note); self._drag = None; self._edit = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Sticky Note"); self.setFixedSize(self.W, self.H)

    def _x(self): return QRectF(self.W - 38, 12, 22, 22)

    def paintEvent(self, e):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            paper = QColor(STICKY_PAPER.get(self.note.get("colour"), "#FFE987")); card = QRectF(8, 8, self.W - 18, self.H - 18)
            for k, al in ((6, 22), (3, 34)):                                   # a soft shadow under the paper
                sh = QPainterPath(); sh.addRoundedRect(card.translated(k * 0.5, k), 6, 6); p.fillPath(sh, QColor(0, 0, 0, al))
            body = QPainterPath(); body.addRoundedRect(card, 6, 6); p.fillPath(body, paper)
            fold = QPainterPath(); fold.addRoundedRect(QRectF(card.left(), card.top(), card.width(), 26), 6, 6); p.fillPath(fold, paper.darker(108))
            p.setPen(QColor(0, 0, 0, 120)); f = QFont("Segoe UI", 8); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            p.drawText(QRectF(card.left() + 12, card.top() + 4, 120, 20), Qt.AlignmentFlag.AlignVCenter, f"#{self.board.number(self)}   {str(self.note.get('t', ''))[5:16]}")
            x = self._x(); p.setPen(QPen(QColor(0, 0, 0, 140), 1.8)); m = 7
            p.drawLine(QPointF(x.left() + m, x.top() + m), QPointF(x.right() - m, x.bottom() - m)); p.drawLine(QPointF(x.right() - m, x.top() + m), QPointF(x.left() + m, x.bottom() - m))
            if self._edit is None:
                tf = QFont("Segoe Print", 11); p.setFont(tf); p.setPen(QColor("#2B2B2B")); fm = QFontMetrics(tf)
                area = QRectF(card.left() + 14, card.top() + 34, card.width() - 26, card.height() - 44)
                text = str(self.note.get("text", "")); size = 11
                while size > 7 and fm.boundingRect(area.toRect(), int(Qt.TextFlag.TextWordWrap), text).height() > area.height():
                    size -= 1; tf = QFont("Segoe Print", size); p.setFont(tf); fm = QFontMetrics(tf)      # long notes get smaller writing, never cut off
                p.drawText(area, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, text)
        except Exception as ex: log_msg(f"STICKY PAINT ERROR: {ex}")

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton: return
        if self._x().contains(e.position()): self.board.remove(self); return
        self._drag = e.globalPosition().toPoint() - self.pos()
    def mouseMoveEvent(self, e):
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton): self.move(e.globalPosition().toPoint() - self._drag)
    def mouseReleaseEvent(self, e):
        if self._drag is not None: self._drag = None; self.note["x"], self.note["y"] = self.x(), self.y(); self.board.store(self)
    def mouseDoubleClickEvent(self, e):
        from PyQt6.QtWidgets import QPlainTextEdit
        if self._edit is not None: return
        self._drag = None; ed = QPlainTextEdit(self); ed.setPlainText(str(self.note.get("text", ""))); ed.setGeometry(20, 40, self.W - 40, self.H - 58)
        ed.setStyleSheet("QPlainTextEdit{background:rgba(255,255,255,90); border:1px solid rgba(0,0,0,60); border-radius:4px; color:#202020; font-family:'Segoe Print'; font-size:10pt;}")
        self._edit = ed; ed.show(); self.activateWindow(); ed.setFocus()
        def done():
            if self._edit is None: return
            self.note["text"] = self._edit.toPlainText().strip()[:600] or self.note.get("text", ""); self._edit.deleteLater(); self._edit = None; self.board.store(self); self.update()
        ed.focusOutEvent = lambda ev, d=done: d()
        ed.keyPressEvent = (lambda ev, orig=ed.keyPressEvent, d=done: d() if ev.key() == Qt.Key.Key_Escape or (ev.key() == Qt.Key.Key_Return and ev.modifiers() & Qt.KeyboardModifier.ControlModifier) else orig(ev))


class StickyBoard:
    """All the sticky notes. They live in stickies.json, which Bubbl writes when you say "make a sticky note"."""
    def __init__(self): self.notes = {}; self.shown = False

    def number(self, w): return [n.note.get("id") for n in self._ordered()].index(w.note.get("id")) + 1 if w.note.get("id") in [n.note.get("id") for n in self._ordered()] else 0
    def _ordered(self): return sorted(self.notes.values(), key=lambda w: int(w.note.get("id", 0)))

    def show(self):
        self.shown = True; self.refresh(place_new=True)
        for w in self.notes.values(): w.show(); w.raise_()

    def hide(self):
        self.shown = False
        for w in self.notes.values(): w.hide()

    def refresh(self, place_new=False):
        items = stickies_load(); ids = {n.get("id") for n in items}
        for nid in [k for k in self.notes if k not in ids]: self.notes.pop(nid).close()
        a = (QGuiApplication.primaryScreen()).availableGeometry()
        for n in items:
            w = self.notes.get(n.get("id"))
            if w is None:
                w = StickyNote(self, n); self.notes[n.get("id")] = w
                if n.get("x") is None:                                      # a new note: down the right-hand side, then the next column in
                    taken = {(int(v.note["x"]), int(v.note["y"])) for v in self.notes.values() if v is not w and v.note.get("x") is not None}
                    rows = max(1, a.height() // (StickyNote.H - 6))
                    for k in range(60):                                    # the first free spot, top right first
                        col, row = divmod(k, rows); spot = (a.right() - StickyNote.W - 10 - col * (StickyNote.W - 10), a.top() + 10 + row * (StickyNote.H - 6))
                        if spot not in taken: break
                    w.note["x"], w.note["y"] = spot
                w.move(int(w.note["x"]), int(w.note["y"]))
            else:
                keep = (w.note.get("x"), w.note.get("y")); w.note.update(n); w.note["x"], w.note["y"] = keep if keep[0] is not None else (n.get("x"), n.get("y")); w.update()
            if self.shown: w.show()
        self._persist()

    def _persist(self):
        items = stickies_load(); pos = {k: (w.note.get("x"), w.note.get("y"), w.note.get("text")) for k, w in self.notes.items()}
        for n in items:
            if n.get("id") in pos: n["x"], n["y"], n["text"] = pos[n["id"]]
        try: stickies_save(items)
        except Exception as e: log_msg(f"STICKY SAVE ERROR: {e}")

    def store(self, w): self._persist()

    def remove(self, w):
        nid = w.note.get("id"); self.notes.pop(nid, None); w.close()
        try: stickies_save([n for n in stickies_load() if n.get("id") != nid])
        except Exception as e: log_msg(f"STICKY SAVE ERROR: {e}")
        for o in self.notes.values(): o.update()


def clips_dir(): return os.path.join(ff_dir(), "clips")


def clips_watch_on():
    """Whether the clip shelf works like the Windows clipboard: everything copied lands in it, and a clicked clip stays
    copied. On unless clips_watch is turned off in the settings file."""
    return bool(ff_load().get("clips_watch", True))


def clips_load():
    try:
        with open(os.path.join(clips_dir(), "clips.json"), encoding="utf-8") as f:
            return sorted([c for c in json.load(f) if isinstance(c, dict) and c.get("id")], key=lambda c: -int(c["id"]))
    except Exception: return []


def clips_save(items):
    os.makedirs(clips_dir(), exist_ok=True); path = os.path.join(clips_dir(), "clips.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(items, f, indent=1)
    os.replace(path + ".tmp", path)


TIMER_SIZES = {"normal": 0.72, "big": 1.0, "huge": 1.4}      # timer_size in the settings file: how big the timer cards are


class TimerCard(QWidget):
    """One kitchen timer, big enough to read across a room: the time left in large digits, its name above, a thin oil-film
    bar of what is left, "Paused" while paused, and "Time's up" with a softly pulsing rim when it is done. Framed like the
    settings menu. Drag it anywhere (the whole stack moves); click a finished one, or its X, to put it away."""
    M = 12                                                         # clear room round the outline, as the settings menu has

    def __init__(self, board, tid):
        super().__init__()
        self.board = board; self.tid = tid; self.label = ""; self.end = 0.0; self.total = 0.0; self.paused = None; self.done = False
        self._press = None; self._moved = False; self._hot = False; self._k = 1.0
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowTitle("Bubbl Timer"); self.setMouseTracking(True); self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)

    # ---- the time
    def left(self):
        """Seconds still to go: frozen while paused, never below nothing."""
        return max(0.0, float(self.paused)) if self.paused is not None else max(0.0, self.end - time.time())

    def ringing(self):
        return self.done or (self.paused is None and self.end > 0 and self.left() <= 0.0)

    def text(self):
        s = int(math.ceil(self.left() - 1e-6)); h, rest = divmod(s, 3600); m, sec = divmod(rest, 60)
        return f"{h}:{m:02d}:{sec:02d}" if self._long() else f"{m:02d}:{sec:02d}"

    def _long(self):
        return max(self.total, self.left()) >= 3600 - 0.5

    # ---- size and fonts
    def _fonts(self):
        k = self._k; df = QFont("Segoe UI"); df.setPixelSize(int(round(120 * k))); df.setWeight(QFont.Weight.DemiBold)
        lf = QFont("Segoe UI"); lf.setPointSizeF(13 * k); lf.setWeight(QFont.Weight.DemiBold)
        sf = QFont("Segoe UI"); sf.setPointSizeF(9.5 * k); sf.setWeight(QFont.Weight.Bold)
        return df, lf, sf

    def fit(self):
        """Size the window to its digits (the widest they can be, so it never jumps about as they change)."""
        self._k = TIMER_SIZES.get(self.board.size, 1.0); k = self._k; df, lf, sf = self._fonts(); dm = QFontMetrics(df)
        digits = dm.horizontalAdvance("00:00:00" if self._long() else "00:00"); pad = 26 * k
        w = int(max(digits + 2 * pad, 250 * k)); cap = dm.tightBoundingRect("0").height()
        h = int(pad * 0.8 + 32 * k + 10 * k + cap + 22 * k + 6 * k + pad * 0.9)
        self.setFixedSize(w + 2 * self.M, h + 2 * self.M); self._cap = cap; self._pad = pad
        self.timer.start(90 if self.ringing() else 250)             # about four times a second; a little quicker for the pulse

    def _tick(self):
        if self.ringing() and self.timer.interval() != 90: self.timer.setInterval(90)
        self.update()

    def _close_rect(self):
        k = self._k; s = 26 * k; return QRectF(self.width() - self.M - 14 * k - s, self.M + 14 * k, s, s)

    # ---- painting
    def paintEvent(self, e):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); k = self._k; now = time.monotonic()
            W, H = float(self.width() - 2 * self.M), float(self.height() - 2 * self.M); p.translate(self.M, self.M)
            ring = self.ringing(); pulse = 0.5 + 0.5 * math.sin(now * 4.2) if ring else 0.0; left = self.left()
            body = squircle_path(QRectF(0, 0, W, H), now, 44.0 * k)
            if ring:                                                    # time is up: a warm glow breathes round the rim
                p.setBrush(Qt.BrushStyle.NoBrush)
                for w_, al in ((16, 26), (9, 46), (4, 70)): p.setPen(QPen(QColor(255, 160, 70, int(al * (0.35 + 0.65 * pulse))), w_ * k)); p.drawPath(body)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(*INK))); p.drawPath(body)
            paint_oil(p, body, QPointF(W / 2, H / 2), 150, now * (0.12 if ring else 0.04), dark=1.0, strength=1.2 + (0.6 * pulse if ring else 0.0),
                      tint=(255, 170, 90, 0.35 + 0.3 * pulse) if ring else None)
            pane_glint(p, 18 * k, 16 * k, 18 * k, 70)
            df, lf, sf = self._fonts(); lm, sm = QFontMetrics(lf), QFontMetrics(sf); pad = self._pad; left_al = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            # The top row: the timer's name (or "Time's up"), a Paused tag, and the X.
            xr = self._close_rect().translated(-self.M, -self.M); row = QRectF(pad, pad * 0.8, xr.left() - 8 * k - pad, 32 * k)
            tag = "Paused" if (self.paused is not None and not ring) else ""
            tw = (sm.horizontalAdvance(tag) + 18 * k) if tag else 0.0
            if ring: words = "Time's up" + (f": {self.label}" if self.label else ""); p.setPen(QColor("#FFB870"))
            else: words = self.label or "Timer"; p.setPen(QColor(INK_TEXT) if self.label else QColor("#9FB0C6"))
            p.setFont(lf); room = row.width() - (tw + 8 * k if tag else 0)
            p.drawText(QRectF(row.left(), row.top(), room, row.height()), left_al, lm.elidedText(words, Qt.TextElideMode.ElideRight, int(room)))
            if tag:
                pill = QRectF(row.left() + min(room, lm.horizontalAdvance(lm.elidedText(words, Qt.TextElideMode.ElideRight, int(room)))) + 10 * k, row.center().y() - (sm.height() + 6) / 2, tw, sm.height() + 6)
                p.setPen(QPen(QColor(125, 211, 252, 110), 1)); p.setBrush(QColor(125, 211, 252, 40)); p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
                p.setFont(sf); p.setPen(QColor("#CFEFFF")); p.drawText(pill, Qt.AlignmentFlag.AlignCenter, tag)
            p.setPen(QPen(QColor(125, 211, 252, 95), 1)); p.setBrush(QColor(255, 255, 255, 40 if self._hot else 20)); p.drawEllipse(xr)
            p.setPen(QPen(QColor(255, 255, 255, 210), 1.8 * max(0.8, k), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); m = xr.width() * 0.34
            p.drawLine(QPointF(xr.left() + m, xr.top() + m), QPointF(xr.right() - m, xr.bottom() - m)); p.drawLine(QPointF(xr.right() - m, xr.top() + m), QPointF(xr.left() + m, xr.bottom() - m))
            # The digits: white, warming toward orange over the last ten seconds, orange when it is up. Dimmer while paused.
            warm = 1.0 if ring else (max(0.0, min(1.0, (10.0 - left) / 10.0)) if (self.paused is None and left < 10.0) else 0.0)
            c0, c1 = QColor(INK_TEXT), QColor(255, 164, 76)
            col = QColor(int(c0.red() + (c1.red() - c0.red()) * warm), int(c0.green() + (c1.green() - c0.green()) * warm), int(c0.blue() + (c1.blue() - c0.blue()) * warm))
            if self.paused is not None and not ring: col.setAlpha(170)
            if ring: col.setAlpha(int(200 + 55 * pulse))
            text = "00:00" if (ring and not self._long()) else ("0:00:00" if ring else self.text())
            dm = QFontMetrics(df); base = row.bottom() + 10 * k + self._cap; tx = (W - dm.horizontalAdvance(text)) / 2.0
            p.setFont(df); p.setPen(QColor(0, 0, 0, 120)); p.drawText(QPointF(tx, base + 2.5 * k), text)            # a soft shadow under the digits
            p.setPen(col); p.drawText(QPointF(tx, base), text)
            # A thin bar of oil film for what is left of the time.
            bar = QRectF(pad, base + 22 * k, W - 2 * pad, 6 * k); frac = 0.0 if ring else max(0.0, min(1.0, left / self.total)) if self.total > 0 else 0.0
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 28)); p.drawRoundedRect(bar, bar.height() / 2, bar.height() / 2)
            if frac > 0.003:
                fill = QRectF(bar.left(), bar.top(), max(bar.height(), bar.width() * frac), bar.height())
                p.setBrush(QBrush(film_linear(bar.topLeft(), bar.topRight(), now * 0.05, 235 if self.paused is None else 130))); p.drawRoundedRect(fill, bar.height() / 2, bar.height() / 2)
            elif ring:
                p.setBrush(QColor(255, 164, 76, int(90 + 120 * pulse))); p.drawRoundedRect(bar, bar.height() / 2, bar.height() / 2)
        except Exception as ex: log_msg(f"TIMER PAINT ERROR: {ex}")

    # ---- the mouse: drag anywhere moves the stack; a click on a finished card, or the X, puts it away
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton: return
        if self._close_rect().contains(e.position()): self.board.dismiss(self.tid); return
        self._press = e.globalPosition().toPoint(); self._moved = False; self._start = self.pos()

    def mouseMoveEvent(self, e):
        hot = self._close_rect().contains(e.position())
        if hot != self._hot: self._hot = hot; self.setCursor(Qt.CursorShape.PointingHandCursor if hot else Qt.CursorShape.SizeAllCursor); self.update()
        if self._press is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            d = e.globalPosition().toPoint() - self._press
            if self._moved or d.manhattanLength() > 4: self._moved = True; self.board.drag(self, self._start + d)

    def mouseReleaseEvent(self, e):
        if self._press is None: return
        self._press = None
        if self._moved: self.board.dropped()
        elif self.ringing(): self.board.dismiss(self.tid)


class TimerBoard:
    """All the timers Bubbl is running, as cards stacked down from the top right of the screen the bubble is on (or from
    wherever the person dragged them: timer_pos). Bubbl itself keeps time, rings and speaks; this only shows the timers."""
    GAP = 6

    def __init__(self, owner=None):
        self.owner = owner; self.cards = {}; self.dismissed = []
        self.size = str(ff_load().get("timer_size", "big")).lower()
        if self.size not in TIMER_SIZES: self.size = "big"

    def _card(self, tid):
        c = self.cards.get(tid)
        if c is None: c = self.cards[tid] = TimerCard(self, tid)
        return c

    def start(self, tid, end, total, label=""):
        c = self._card(tid); c.end = float(end); c.total = max(1.0, float(total)); c.label = label; c.paused = None; c.done = False
        c.setAccessibleName(f"Timer {label}".strip()); self.layout(); c.show(); c.raise_()

    def update(self, tid, end=None, total=None, paused_left=None):
        c = self._card(tid)
        if total is not None: c.total = max(1.0, float(total))
        c.paused = None if paused_left is None else max(0.0, float(paused_left))
        if end is not None and paused_left is None: c.end = float(end)
        if c.paused is not None or c.left() > 0: c.done = False
        self.layout(); c.show(); c.update()

    def finish(self, tid):
        c = self.cards.get(tid)
        if c is None: return
        c.done = True; c.paused = None; c.end = min(c.end, time.time()); c.fit(); c.update()

    def cancel(self, tid=None):
        for t in ([tid] if tid is not None else list(self.cards)):
            c = self.cards.pop(t, None)
            if c is not None: c.timer.stop(); c.hide(); c.deleteLater()
        self.layout()

    def dismiss(self, tid):
        if tid not in self.dismissed: self.dismissed.append(tid)
        self.cancel(tid)

    def take_dismissed(self):
        out, self.dismissed = self.dismissed, []; return out

    def set_size(self, size):
        if size in TIMER_SIZES: self.size = size; ff_save({"timer_size": size}); self.layout()

    def _screen(self):
        home = getattr(self.owner, "home", None)
        if isinstance(home, QWidget) and home.isVisible():
            return QGuiApplication.screenAt(home.geometry().center()) or QGuiApplication.primaryScreen()
        return QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()

    def _saved(self):
        """Where the person dragged the stack to, pulled back onto a screen that is there now. None: the automatic place."""
        pos = ff_load().get("timer_pos")
        try: x, y = int(pos[0]), int(pos[1])
        except (TypeError, ValueError, IndexError, KeyError): return None
        scr = QGuiApplication.screenAt(QPoint(x + 60, y + 40))
        if scr is None: scr = min(QGuiApplication.screens(), key=lambda s: (s.geometry().center().x() - x) ** 2 + (s.geometry().center().y() - y) ** 2, default=None) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry(); return QPoint(max(a.left() - TimerCard.M, min(a.right() - 120, x)), max(a.top() - TimerCard.M, min(a.bottom() - 120, y)))

    def layout(self, at=None):
        """Stack the cards: from the saved (or dragged) top-left corner, or right-aligned at the top right of the screen."""
        cards = [self.cards[t] for t in self.cards]
        for c in cards: c.fit()
        if not cards: return
        start = at or self._saved(); a = self._screen().availableGeometry(); y = start.y() if start else a.top() + 16 - TimerCard.M
        for c in cards:
            x = start.x() if start else a.right() - c.width() + TimerCard.M - 16
            c.move(x, y); y += c.height() - 2 * TimerCard.M + self.GAP

    def drag(self, card, top_left):
        """The stack follows the card being dragged."""
        before = sum(c.height() - 2 * TimerCard.M + self.GAP for c in list(self.cards.values())[:list(self.cards.values()).index(card)])
        self._drag_at = QPoint(top_left.x(), top_left.y() - before); self.layout(self._drag_at)

    def dropped(self):
        at = getattr(self, "_drag_at", None)
        if at is not None: ff_save({"timer_pos": [at.x(), at.y()]}); self.layout()


CLIP_SIZES = {"small": 0.88, "normal": 1.0, "large": 1.22}     # clips_size in the settings file: how big the clip shelf's words and cards are


def mac_front():
    """The window in front on a Mac, when it isn't one of the lens's own."""
    try: h = P.foreground_window(); return h if h and P.window_pid(h) != os.getpid() else 0
    except Exception: return 0


class _HotkeyFilter(QAbstractNativeEventFilter):
    """Hears a hotkey registered with Windows for this thread (WM_HOTKEY) and calls fn for it."""
    def __init__(self, hid, fn):
        super().__init__(); self.hid = hid; self.fn = fn

    def nativeEventFilter(self, kind, message):
        try:
            if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam == self.hid: QTimer.singleShot(0, self.fn); return True, 0
        except Exception: pass
        return False, 0


class ClipShelf(QWidget):
    """Bubbl's own clipboard, as a shelf down the side of the screen, framed like the settings menu (drag its title to move it). With the mouse it never takes the keyboard,
    so the app you were typing in keeps it: click a clip to paste it there, drag a clip into any app (text, a picture, or the
    picture's file), use the small buttons on a card, or right-click for more. Ctrl+Alt+V opens it for the keyboard instead:
    Up and Down choose, typing filters, Enter pastes into the app you were in, Ctrl+C copies, P pins, Delete twice deletes,
    Escape closes. Clip 1 is the newest. Bubbl's voice commands write the same clips.json."""
    GAP, HOTKEY_ID, M = 8, 0xB0B1, 12       # M: clear room round the outline, as the settings menu has
    BUTTONS = (("paste", "Paste it where I was"), ("copy", "Copy to the Windows clipboard"), ("pin", "Pin or unpin"), ("delete", "Delete"))

    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner; self.kb = False; self.sel = 0; self.filter = ""; self._confirm = None; self._note = ("", 0.0); self._target = 0; self._busy = False
        self._set_focusable(False)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setWindowTitle("Bubbl Clips"); self.setMouseTracking(True); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Bubbl clips"); self.setAccessibleDescription("Your saved clips. Up and Down choose a clip, type to filter, Enter pastes it, Control C copies, P pins, Delete deletes, Escape closes.")
        self.items = []; self.view = []; self.rects = []; self.scroll = 0; self.hover = None; self._press = None; self._mtime = 0; self._thumbs = {}; self._drag = None
        self._frost = None; self._frost_at = QPoint(0, 0); self._glass = False; self._content = 0; self._hot = None; self._moving = None
        self.anim = QTimer(self); self.anim.timeout.connect(self.update)      # the oil on the rim drifts, as it does on the settings menu
        self._apply_size()
        self.timer = QTimer(self); self.timer.timeout.connect(self._watch); self.timer.start(800)
        self._hotkey_setup()
        self.reload()

    # ---- window and size
    def _set_focusable(self, on):
        """Only keyboard mode may take the keyboard. Changing this remakes the window, so it is done while hidden."""
        f = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        if not on: f |= Qt.WindowType.WindowDoesNotAcceptFocus
        self.setWindowFlags(f); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not on)

    def _apply_size(self):
        self._k = CLIP_SIZES.get(str(ff_load().get("clips_size", "normal")).strip().lower(), 1.0)
        self.W = int(round(320 * self._k)); self.HEAD0 = int(round(54 * self._k)); self._watch_on = clips_watch_on()
        self.HEAD = self.HEAD0 + (int(round(14 * self._k)) if self._watch_on else 0); self.SEARCH = int(round(46 * self._k)); self._thumbs = {}

    def _font(self, pt, weight=None):
        f = QFont("Segoe UI"); f.setPointSizeF(pt * self._k)
        if weight is not None: f.setWeight(weight)
        return f

    def _ch(self):
        """The height of the panel itself, inside the clear room round its outline."""
        return self.height() - 2 * self.M

    def _top(self):
        """Where the cards start: under the title, and under the filter box in keyboard mode."""
        return self.HEAD + (self.SEARCH if self.kb else 0)

    # ---- data
    def _watch(self):
        if not self.isVisible(): return
        try: m = os.path.getmtime(os.path.join(clips_dir(), "clips.json"))
        except OSError: m = 0
        if m != self._mtime: self.reload()

    def reload(self):
        try: self._mtime = os.path.getmtime(os.path.join(clips_dir(), "clips.json"))
        except OSError: self._mtime = 0
        keep = self._selected(); self.items = clips_load(); self._apply_filter(keep_id=keep.get("id") if keep else None); self._layout(); self.update()

    def _words(self, c):
        """Everything a filter can match in a clip: its text, where it came from, its file names."""
        return " ".join([str(c.get("text", "")), str(c.get("src", "")), " ".join(os.path.basename(x) for x in (c.get("files") or [])), os.path.basename(c.get("file") or ""), str(c.get("kind", ""))]).lower()

    def _apply_filter(self, keep_id=None):
        q = self.filter.strip().lower()
        self.view = [i for i, c in enumerate(self.items) if not q or all(w in self._words(c) for w in q.split())]
        if keep_id is not None:
            for n, i in enumerate(self.view):
                if self.items[i].get("id") == keep_id: self.sel = n; break
        self.sel = max(0, min(len(self.view) - 1, self.sel)) if self.view else 0

    def _selected(self):
        return self.items[self.view[self.sel]] if (self.view and 0 <= self.sel < len(self.view) and self.view[self.sel] < len(self.items)) else None

    def _thumb(self, c):
        key = (c.get("file"), c.get("id"), self.W)
        if key not in self._thumbs:
            pm = QPixmap(c.get("file") or ""); tw, th = self.W - 48, int(130 * self._k)
            big = not pm.isNull() and (pm.width() > tw or pm.height() > th)          # small pictures stay their own size
            self._thumbs[key] = (pm.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if big else pm) if not pm.isNull() else None
        return self._thumbs[key]

    def _row(self): return 30.0 * self._k

    def _text_lines(self, c):
        return min(4 if self._k > 1.1 else 3, max(1, len([l for l in str(c.get("text", "")).splitlines() if l.strip()])))

    def _height_of(self, c):
        lh = QFontMetrics(self._font(9.5)).lineSpacing(); top = self._row() + 4
        if c.get("kind") == "image":
            t = self._thumb(c); return int(top + (t.height() if t else 40) + 12)
        if c.get("kind") == "text": return int(top + self._text_lines(c) * lh + 10)
        names = [os.path.basename(x) for x in c.get("files") or []]
        n = len(wrap_words(QFontMetrics(self._font(9.5)), (f"{len(names)} files: " if len(names) > 1 else "File: ") + ", ".join(names), self.W - 20 - 24 * self._k, 2))
        return int(top + max(1, n) * lh + 10)

    def _saved_pos(self):
        """Where the person dragged the shelf to (clips_pos, logical pixels), pulled back onto a screen that is there now. None: automatic."""
        pos = ff_load().get("clips_pos")
        try: x, y = int(pos[0]), int(pos[1])
        except (TypeError, ValueError, IndexError, KeyError): return None
        scr = QGuiApplication.screenAt(QPoint(x + self.W // 2, y + 20))
        if scr is None:                                                     # that screen has gone: the nearest one
            scr = min(QGuiApplication.screens(), key=lambda s: (s.geometry().center().x() - x) ** 2 + (s.geometry().center().y() - y) ** 2, default=None) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        return QPoint(max(a.left() - self.M, min(a.right() + 1 + self.M - self.W - 2 * self.M, x)), max(a.top() - self.M, min(a.bottom() - 140, y))), a

    def _layout(self):
        a = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        want = self._top() + 26 + sum(self._height_of(self.items[i]) + self.GAP for i in self.view[:60]) + (70 if not self.view else 0)
        saved = None if self._moving is not None else self._saved_pos()
        if self._moving is not None or saved is not None:
            # Put where the person dragged it: it stays there, and grows down as far as its screen allows.
            at, a = (self.pos(), (QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()).availableGeometry()) if saved is None else saved
            h = min(want, a.bottom() + self.M - at.y() - 2 * self.M - 8)
            self.setGeometry(at.x(), at.y(), self.W + 2 * self.M, max(160, int(h)) + 2 * self.M)
        else:
            h = min(a.height() - 40, want)
            x = a.right() - self.W - 16
            for w in (getattr(self.owner, "home", None), self.owner):           # never under the bubble (whichever one is showing): beside it instead
                if isinstance(w, QWidget) and w.isVisible():
                    hg = w.frameGeometry()
                    if hg.width() < a.width() / 2 and QRect(x, a.top() + 24, self.W, max(140, h)).intersects(hg): x = max(a.left() + 8, hg.left() - self.W - 12)
            self.setGeometry(x - self.M, a.top() + 24 - self.M, self.W + 2 * self.M, max(160, int(h)) + 2 * self.M)
        self.rects = []; y = self._top() + 6 - self.scroll
        for i in self.view:
            hh = self._height_of(self.items[i]); self.rects.append(QRectF(12, y, self.W - 24, hh)); y += hh + self.GAP
        self._content = y + self.scroll

    def _ensure_visible(self):
        if not self.rects or not (0 <= self.sel < len(self.rects)): return
        r = self.rects[self.sel]; top = self._top() + 6; bottom = self._ch() - 8
        if r.top() < top: self.scroll = max(0, self.scroll - (top - r.top()))
        elif r.bottom() > bottom: self.scroll = self.scroll + (r.bottom() - bottom)
        self._layout()

    # ---- showing
    def show_shelf(self):
        self._apply_size(); self.reload()
        self.show(); self.raise_(); self.anim.start(90)

    def hideEvent(self, e):
        self.anim.stop(); super().hideEvent(e)

    def toggle(self):
        if self.isVisible(): self.close_shelf()
        else: self.show_shelf()

    def close_shelf(self, give_back=True):
        if self.kb: self._leave_keyboard(give_back)
        else: self.hide()
        self._frost = None

    def _close_rect(self): return QRectF(self.W - 44 * self._k, (self.HEAD0 - 28 * self._k) / 2 + 2, 28 * self._k, 28 * self._k)

    def _filter_rect(self):
        k = self._k; return QRectF(14 * k, self.HEAD - 4 * k, self.W - 28 * k, self.SEARCH - 12 * k)

    def _draggable(self, pos):
        """Any empty part of the shelf moves it: the title row, the rim, the gaps between clips, the space under the last one.
        Not a clip (a click pastes it, a drag carries it out), not the X, not the filter box."""
        if self._close_rect().contains(pos) or (self.kb and self._filter_rect().contains(pos)): return False
        if pos.y() > self._top() and self._at(pos) is not None: return False
        return QRectF(-self.M, -self.M, self.W + 2 * self.M, self._ch() + 2 * self.M).contains(pos)

    # ---- keyboard mode
    def _hotkey_setup(self):
        """Ctrl+Alt+V opens the shelf for the keyboard. Registered with Windows, so the app in front never sees the keys
        (in Word they would be Paste Special); if another app already owns them, the keys are watched instead."""
        self._hk = None; self._hk_down = False
        if QGuiApplication.platformName() != "windows": return
        try:
            if ctypes.windll.user32.RegisterHotKey(None, self.HOTKEY_ID, 0x0001 | 0x0002 | 0x4000, 0x56):     # Alt + Ctrl, no repeat, V
                self._hk = _HotkeyFilter(self.HOTKEY_ID, self._hotkey); QApplication.instance().installNativeEventFilter(self._hk); return
        except Exception as e: log_msg(f"CLIPS HOTKEY ERROR: {e}")
        log_msg("CLIPS: Ctrl+Alt+V is taken by another app; watching the keys instead")
        self._hk_poll = QTimer(self); self._hk_poll.timeout.connect(self._poll_hotkey); self._hk_poll.start(60)

    def _poll_hotkey(self):
        down = is_key_pressed(VK_CONTROL) and is_key_pressed(VK_ALT) and is_key_pressed(0x56)
        if down and not self._hk_down: self._hotkey()
        self._hk_down = down

    def _hotkey(self):
        if self.kb and self.isVisible(): self.close_shelf()          # the same keys again put it away
        else: self.open_keyboard()

    def open_keyboard(self):
        """Open the shelf for the keyboard: it remembers the app you were in, takes the keyboard, and gives it back after."""
        if self.kb and self.isVisible(): self._activate(); return
        if QGuiApplication.platformName() == "windows":
            fg = ctypes.windll.user32.GetForegroundWindow()
            if fg and fg != int(self.winId()): self._target = fg
        elif sys.platform == "darwin": self._target = mac_front() or self._target
        if self.isVisible(): self.hide()
        self.kb = True; self.filter = ""; self.sel = 0; self.scroll = 0; self._confirm = None
        self._set_focusable(True); self.show_shelf(); self._activate(); self._announce()

    def _activate(self):
        self.raise_(); self.activateWindow(); self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        if QGuiApplication.platformName() == "windows": force_foreground(int(self.winId()))

    def _leave_keyboard(self, give_back=True):
        self.kb = False; self.filter = ""; self._confirm = None; self.hide(); self._set_focusable(False); self._apply_filter()
        if give_back and self._target and QGuiApplication.platformName() == "windows": ctypes.windll.user32.SetForegroundWindow(self._target)
        elif give_back and self._target and sys.platform == "darwin": P.activate(self._target)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.kb and not self.isActiveWindow() and not self._busy:
            QTimer.singleShot(200, self._lost_focus)                # clicked away: keyboard mode ends and the shelf goes
        super().changeEvent(e)

    def _lost_focus(self):
        if self.kb and self.isVisible() and not self.isActiveWindow() and not self._busy: self.close_shelf(give_back=False)

    def _say(self, text):
        """A short word in the header (Copied, Pinned) that fades after a moment."""
        self._note = (text, time.monotonic()); self.update(); QTimer.singleShot(1700, self.update)

    def _announce(self):
        """Tell a screen reader which clip is chosen: the shelf's accessible name becomes the clip, and Windows hears it changed."""
        c = self._selected()
        if c is None: name = f"No clips match {self.filter}" if self.filter else "No clips yet"
        else:
            n = self.view[self.sel] + 1; total = len(self.items); kind = c.get("kind")
            if kind == "image": what = "picture" + (f" from {c.get('src')}" if c.get("src") else "")
            elif kind == "files": what = "files: " + ", ".join(os.path.basename(x) for x in (c.get("files") or []))[:120]
            else: what = "text: " + " ".join(str(c.get("text", "")).split())[:120]
            name = f"Clip {n} of {total}, {what}" + (", pinned" if c.get("pin") else "")
        self.setAccessibleName(name)                                       # Qt raises the name-changed event for this itself
        if QAccessible is not None:
            try:
                QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.NameChanged))
                QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.Focus))
            except Exception as e: log_msg(f"CLIPS ACCESSIBLE ERROR: {e}")
        elif QGuiApplication.platformName() == "windows" and self.isVisible():
            # Without Qt's accessibility classes, tell Windows directly that the shelf's name changed and that it has the focus.
            try:
                for ev in (0x800C, 0x8005): ctypes.windll.user32.NotifyWinEvent(ev, int(self.winId()), -4, 0)      # name change, focus; OBJID_CLIENT, CHILDID_SELF
            except Exception as e: log_msg(f"CLIPS ACCESSIBLE ERROR: {e}")

    def keyPressEvent(self, e):
        if not self.kb: return super().keyPressEvent(e)
        k = e.key(); mods = e.modifiers(); ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier); shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        c = self._selected(); armed = self._confirm; self._confirm = None; moved = False
        if k == Qt.Key.Key_Escape: self.close_shelf(); return
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if c is not None: self._act("paste", c)
            return
        if k == Qt.Key.Key_Delete:
            if c is not None:
                if armed == c.get("id"): self._delete(c)
                else: self._confirm = c.get("id")
            self._ensure_visible(); self.update(); return
        if ctrl and k == Qt.Key.Key_C:
            if c is not None: self._act("copy", c)
            return
        if (k == Qt.Key.Key_P and (ctrl or (not shift and not self.filter))):    # P pins; once a filter is being typed (or with Shift) it is a letter
            if c is not None: self._act("pin", c)
            return
        n = len(self.view); step = max(1, int((self.height() - self._top()) / max(60.0, 90.0 * self._k)))
        if k == Qt.Key.Key_Down: self.sel = min(n - 1, self.sel + 1); moved = True
        elif k == Qt.Key.Key_Up: self.sel = max(0, self.sel - 1); moved = True
        elif k == Qt.Key.Key_Home: self.sel = 0; moved = True
        elif k == Qt.Key.Key_End: self.sel = max(0, n - 1); moved = True
        elif k == Qt.Key.Key_PageDown: self.sel = min(n - 1, self.sel + step); moved = True
        elif k == Qt.Key.Key_PageUp: self.sel = max(0, self.sel - step); moved = True
        elif k == Qt.Key.Key_Backspace:
            if self.filter: self.filter = self.filter[:-1]; self.sel = 0; self.scroll = 0; self._apply_filter(); moved = True
        elif e.text() and e.text().isprintable() and not ctrl:
            self.filter = (self.filter + e.text())[:60]; self.sel = 0; self.scroll = 0; self._apply_filter(); moved = True
        if moved:
            self.sel = max(0, self.sel); self._layout(); self._ensure_visible(); self._announce()
        self.update()

    # ---- painting
    def _buttons(self, r, c):
        """The small round buttons on the top row of a card, right to left: delete, pin, copy, paste."""
        s = 24.0 * self._k; y = r.top() + (self._row() - s) / 2 + 2; out = []; x = r.right() - 6 - s
        for name, tip in reversed(self.BUTTONS):
            out.append((name, QRectF(x, y, s, s), ("Unpin" if c.get("pin") else "Pin (never scrolls off)") if name == "pin" else tip)); x -= s + 4
        return out[::-1]

    def _active(self, n):
        return n == self.hover or (self.kb and n == self.sel)

    def paintEvent(self, e):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(self.M, self.M)                                      # the outline sits inside a clear margin, as the menu's does
            W, H = float(self.W), float(self._ch()); k = self._k; now = time.monotonic(); phase = now * 0.04
            # The settings menu's frame: solid near-black behind the words, its oil-film rim, one small pane of light in the corner.
            bg = squircle_path(QRectF(0, 0, W, H), now, 54.0 * k)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(*INK))); p.drawPath(bg)
            paint_oil(p, bg, QPointF(W / 2, H / 2), 150, phase, dark=1.0, strength=1.2)
            pane_glint(p, 22 * k, 20 * k, 20 * k, 70)
            left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            # The header, styled like the menu's: a heavy title, then a count in one of its pill buttons, a passing word, and the X.
            tf = self._font(15, QFont.Weight.ExtraBold); tm = QFontMetrics(tf); p.setFont(tf); p.setPen(QColor(INK_TEXT))
            p.drawText(QRectF(20 * k, 2, W, self.HEAD0), left, "My clips"); x = 20 * k + tm.horizontalAdvance("My clips") + 10 * k
            if self._watch_on:                                               # working as the Windows clipboard: say so, small and dim
                hf = self._font(8); p.setFont(hf); p.setPen(QColor(159, 176, 198, 200)); hr = QRectF(20 * k, self.HEAD0 - 13 * k, W - 40 * k, 16 * k)
                p.drawText(hr, left, QFontMetrics(hf).elidedText("Copies from any app land here", Qt.TextElideMode.ElideRight, int(hr.width())))
            cf = self._font(9, QFont.Weight.DemiBold); cm = QFontMetrics(cf); count = str(len(self.items)) if not self.filter else f"{len(self.view)} of {len(self.items)}"
            pill = QRectF(x, self.HEAD0 / 2 + 1 - (cm.height() + 8) / 2, cm.horizontalAdvance(count) + 20 * k, cm.height() + 8)
            p.setPen(QPen(QColor(125, 211, 252, 95), 1)); p.setBrush(QColor(255, 255, 255, 20)); p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            p.setFont(cf); p.setPen(QColor(INK_TEXT)); p.drawText(pill, Qt.AlignmentFlag.AlignCenter, count)
            note, at = self._note
            if note and time.monotonic() - at < 1.6:
                nf = self._font(8.5, QFont.Weight.DemiBold); p.setFont(nf); p.setPen(QColor("#9FE6B8"))
                shadow_text(p, QRectF(pill.right() + 10 * k, 0, self._close_rect().left() - pill.right() - 14 * k, self.HEAD0), left, QFontMetrics(nf).elidedText(note, Qt.TextElideMode.ElideRight, int(self._close_rect().left() - pill.right() - 14 * k)), 0.8)
            xr = self._close_rect(); p.setPen(QPen(QColor(125, 211, 252, 95), 1)); p.setBrush(QColor(255, 255, 255, 40 if self._hot == "close" else 20)); p.drawEllipse(xr)
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); m = xr.width() * 0.33
            p.drawLine(QPointF(xr.left() + m, xr.top() + m), QPointF(xr.right() - m, xr.bottom() - m)); p.drawLine(QPointF(xr.right() - m, xr.top() + m), QPointF(xr.left() + m, xr.bottom() - m))
            if self.kb:
                # Keyboard mode: what is being typed (or how to use it), in a box under the title.
                box = self._filter_rect(); bf = self._font(9.5); bm = QFontMetrics(bf)
                p.setPen(QPen(QColor(125, 211, 252, 90), 1)); p.setBrush(QColor(255, 255, 255, 16)); p.drawRoundedRect(box, 10, 10)     # the menu's text box
                gx = box.left() + 14 * k; p.setFont(bf)
                p.setPen(QPen(QColor(207, 239, 255, 210), 1.6)); lens = QPointF(gx + 5 * k, box.center().y() - 1.5 * k); p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(lens, 4.6 * k, 4.6 * k); p.drawLine(QPointF(lens.x() + 3.4 * k, lens.y() + 3.4 * k), QPointF(lens.x() + 7 * k, lens.y() + 7 * k))
                tx = gx + 18 * k; room = box.right() - 12 * k - tx
                if self.filter:
                    shown = bm.elidedText(self.filter, Qt.TextElideMode.ElideLeft, int(room - 4)); p.setPen(QColor(INK_TEXT)); p.drawText(QRectF(tx, box.top(), room, box.height()), left, shown)
                    cx = tx + bm.horizontalAdvance(shown) + 1; p.setPen(QPen(QColor("#7DD3FC"), 1.4)); p.drawLine(QPointF(cx, box.top() + 7 * k), QPointF(cx, box.bottom() - 7 * k))
                else:
                    hf = self._font(8.5); p.setFont(hf); p.setPen(QColor(200, 214, 230, 190))
                    p.drawText(QRectF(tx, box.top(), room, box.height()), left, QFontMetrics(hf).elidedText("Type to filter. Enter pastes, Esc closes", Qt.TextElideMode.ElideRight, int(room)))
            top = self._top(); p.setClipRect(QRectF(0, top, W, H - top - 6))
            if not self.view:
                f2 = self._font(9.5); p.setFont(f2); p.setPen(QColor(230, 236, 244, 200))
                msg = (f"No clips match “{self.filter}”. Backspace to change it." if self.filter else "Nothing clipped yet. Select something and say \"clip this\", or say \"clip the screen\".")
                shadow_text(p, QRectF(18 * k, top + 8, W - 36 * k, 80 * k), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, msg, 0.8)
            small = self._font(8); sm = QFontMetrics(small); body = self._font(9.5); bm = QFontMetrics(body); bold = self._font(8, QFont.Weight.Bold)
            for n, (i, r) in enumerate(zip(self.view, self.rects)):
                if r.bottom() < top or r.top() > H: continue
                c = self.items[i]; on = self._active(n); chosen = self.kb and n == self.sel
                card = QPainterPath(); card.addRoundedRect(r, 11 * k, 11 * k)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 34 if chosen else 30 if on else 14)); p.drawPath(card)
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(125, 211, 252, 130 if on else 55), 1)); p.drawPath(card)
                if chosen:                                                       # a clear ring round the chosen clip, all the way round
                    ring = QPainterPath(); ring.addRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 13 * k, 13 * k)
                    p.setPen(QPen(QColor(125, 211, 252, 70), 6)); p.drawPath(ring); p.setPen(QPen(QColor("#7DD3FC"), 2.2)); p.drawPath(ring)
                row = QRectF(r.left(), r.top() + 2, r.width(), self._row())
                # The number, as a small bubble, then what kind of clip it is.
                bc = QPointF(r.left() + 18 * k, row.center().y()); br = 10 * k
                p.setPen(QPen(QBrush(film_conical(bc, phase + n * 0.1, 200, 2, pastel=0.3)), 1.2)); p.setBrush(QColor(22, 28, 40, 230)); p.drawEllipse(bc, br, br)
                p.setFont(bold); p.setPen(QColor(INK_TEXT)); p.drawText(QRectF(bc.x() - br - 4, bc.y() - br, br * 2 + 8, br * 2), Qt.AlignmentFlag.AlignCenter, str(i + 1) if i < 99 else "99+")
                kind = c.get("kind") if c.get("kind") in ("image", "files") else "text"
                clip_icon(p, {"image": "picture", "files": "files", "text": "text"}[kind], QPointF(bc.x() + br + 13 * k, bc.y()), 13 * k, QColor(207, 239, 255, 220), 1.3)
                x0 = bc.x() + br + 24 * k
                if self._confirm is not None and self._confirm == c.get("id") and chosen:
                    p.setFont(self._font(8.5, QFont.Weight.DemiBold)); p.setPen(QColor("#FFB4B4"))
                    shadow_text(p, QRectF(x0, row.top(), r.right() - 8 - x0, row.height()), left, QFontMetrics(self._font(8.5, QFont.Weight.DemiBold)).elidedText("Press Delete again to delete", Qt.TextElideMode.ElideRight, int(r.right() - 8 - x0)), 0.8)
                else:
                    right = r.right() - 8
                    if on:
                        btns = self._buttons(r, c); right = btns[0][1].left() - 6
                        for name, b, _ in btns:
                            hot = self._hot == (n, name)
                            p.setPen(QPen(QColor(255, 255, 255, 90 if hot else 46), 1)); p.setBrush(QColor(125, 211, 252, 90) if hot else QColor(255, 255, 255, 22)); p.drawEllipse(b)
                            col = QColor("#FFC2C2") if name == "delete" else QColor(INK_TEXT)
                            if name == "pin" and c.get("pin"): p.setBrush(QColor(125, 211, 252, 70)); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(b.adjusted(2, 2, -2, -2))
                            clip_icon(p, name, b.center(), b.width() * 0.5, col, 1.3)
                    else:
                        when = str(c.get("t", ""))[11:16]; ww = sm.horizontalAdvance(when) + 2
                        p.setFont(small); p.setPen(QColor(220, 230, 242, 170)); p.drawText(QRectF(right - ww, row.top(), ww, row.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, when); right -= ww + 6
                        if c.get("pin"):
                            pw = sm.horizontalAdvance("Pinned") + 24 * k; pr = QRectF(right - pw, row.center().y() - 9 * k, pw, 18 * k)
                            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(125, 211, 252, 52)); p.drawRoundedRect(pr, pr.height() / 2, pr.height() / 2)
                            clip_icon(p, "pin", QPointF(pr.left() + 10 * k, pr.center().y()), 10 * k, QColor("#CFEFFF"), 1.2)
                            p.setFont(small); p.setPen(QColor("#CFEFFF")); p.drawText(QRectF(pr.left() + 18 * k, pr.top(), pw - 20 * k, pr.height()), left, "Pinned"); right = pr.left() - 6
                    src = str(c.get("src") or "")
                    if src and right - x0 > 24:
                        p.setFont(small); p.setPen(QColor(220, 230, 242, 160)); p.drawText(QRectF(x0, row.top(), right - x0, row.height()), left, sm.elidedText(src, Qt.TextElideMode.ElideRight, int(right - x0)))
                inner = QRectF(r.left() + 12 * k, row.bottom() + 2, r.width() - 24 * k, r.bottom() - row.bottom() - 8)
                if kind == "image":
                    t = self._thumb(c)
                    if t:
                        tr = QRectF(inner.left() + (inner.width() - t.width()) / 2, inner.top(), t.width(), t.height()); clip = QPainterPath(); clip.addRoundedRect(tr, 7, 7)
                        p.save(); p.setClipPath(clip, Qt.ClipOperation.IntersectClip); p.drawPixmap(tr.topLeft(), t); p.restore()
                        p.setPen(QPen(QColor(255, 255, 255, 50), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(clip)
                    else: p.setFont(body); p.setPen(QColor(220, 230, 242, 170)); p.drawText(inner, Qt.AlignmentFlag.AlignCenter, "(picture missing)")
                elif kind == "files":
                    names = [os.path.basename(x) for x in c.get("files") or []]; p.setFont(body); p.setPen(QColor(INK_TEXT))
                    lines = wrap_words(bm, (f"{len(names)} files: " if len(names) > 1 else "File: ") + ", ".join(names), inner.width(), 2)
                    for j, line in enumerate(lines): shadow_text(p, QRectF(inner.left(), inner.top() + j * bm.lineSpacing(), inner.width(), bm.lineSpacing()), left, line, 0.7)
                else:
                    p.setFont(body); p.setPen(QColor(INK_TEXT))
                    lines = [l for l in str(c.get("text", "")).splitlines() if l.strip()][:self._text_lines(c)] or [""]
                    for j, line in enumerate(lines):
                        shadow_text(p, QRectF(inner.left(), inner.top() + j * bm.lineSpacing(), inner.width(), bm.lineSpacing()), left, bm.elidedText(line.strip(), Qt.TextElideMode.ElideRight, int(inner.width())), 0.7)
            if self._content > H:                                              # a thin scroll mark when the shelf is longer than the screen
                span = H - top - 12; frac = span / self._content; st = top + 6 + (self.scroll / self._content) * span
                p.setClipping(False); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 70))
                p.drawRoundedRect(QRectF(W - 7, st, 3, max(24, span * frac)), 1.5, 1.5)
        except Exception as ex: log_msg(f"CLIPS PAINT ERROR: {ex}")

    # ---- the mouse
    def _at(self, pos):
        for n, r in enumerate(self.rects):
            if r.contains(pos) and pos.y() > self._top(): return n
        return None

    def _button_at(self, pos):
        n = self._at(pos)
        if n is None or not self._active(n): return None
        for name, b, tip in self._buttons(self.rects[n], self.items[self.view[n]]):
            if b.adjusted(-2, -2, 2, 2).contains(pos): return n, name, tip
        return None

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            pos = QPointF(e.pos()) - QPointF(self.M, self.M); hit = self._button_at(pos); n = self._at(pos)
            if hit is not None: QToolTip.showText(e.globalPos(), hit[2], self)
            elif n is not None:
                c = self.items[self.view[n]]; kind = c.get("kind")
                if kind == "image": tip = "Picture" + (f" from {c.get('src')}" if c.get("src") else "") + ". Click to paste it, or drag it into an app."
                elif kind == "files": tip = "\n".join(c.get("files") or [])[:300]
                else: tip = str(c.get("text", ""))[:300] + ("…" if len(str(c.get("text", ""))) > 300 else "")
                QToolTip.showText(e.globalPos(), tip, self)
            elif self._close_rect().contains(pos): QToolTip.showText(e.globalPos(), "Close", self)
            elif self._draggable(pos): QToolTip.showText(e.globalPos(), "Drag to move. Double-click to put it back.", self)
            else: QToolTip.hideText()
            return True
        return super().event(e)

    def wheelEvent(self, e):
        room = max(0, self._content - self._ch() + 10)
        self.scroll = max(0, min(room, self.scroll - e.angleDelta().y() / 2)); self._layout(); self.update()

    def _pos(self, e): return e.position() - QPointF(self.M, self.M)        # mouse position inside the outline

    def mouseMoveEvent(self, e):
        if self._moving is not None:                                       # dragging the shelf by its title
            if e.buttons() & Qt.MouseButton.LeftButton: self.move(e.globalPosition().toPoint() - self._moving)
            return
        pos = self._pos(e); n = self._at(pos); hit = self._button_at(pos); hot = (hit[0], hit[1]) if hit else ("close" if self._close_rect().contains(pos) else None)
        self.setCursor(Qt.CursorShape.SizeAllCursor if self._draggable(pos) else Qt.CursorShape.PointingHandCursor if (hot or n is not None) else Qt.CursorShape.ArrowCursor)
        if n != self.hover or hot != getattr(self, "_hot", None): self.hover = n; self._hot = hot; self.update()
        if self._press and (e.buttons() & Qt.MouseButton.LeftButton) and (pos - self._press[1]).manhattanLength() > 10:
            c = self.items[self.view[self._press[0]]]; self._press = None; self._start_drag(c)

    def leaveEvent(self, e): self.hover = None; self._hot = None; self.update()

    def mousePressEvent(self, e):
        if not self.kb and QGuiApplication.platformName() == "windows":
            self._target = ctypes.windll.user32.GetForegroundWindow()        # the app you were in: the shelf never takes the keyboard from it
        elif not self.kb and sys.platform == "darwin": self._target = mac_front() or self._target
        pos = self._pos(e)
        if e.button() == Qt.MouseButton.LeftButton:
            if self._close_rect().contains(pos): self.close_shelf(); return
            if self._draggable(pos): self._moving = e.globalPosition().toPoint() - self.pos(); self._move_from = self.pos(); self._busy = True; return
            hit = self._button_at(pos)
            if hit is not None:
                c = self.items[self.view[hit[0]]]
                if hit[1] == "delete" and self._confirm != c.get("id"):
                    self._confirm = c.get("id"); self.sel = hit[0] if self.kb else self.sel; self._say("Click delete again to delete"); return
                self._act(hit[1], c); return
            n = self._at(pos)
            if n is not None: self._press = (n, pos)
        elif e.button() == Qt.MouseButton.RightButton:
            n = self._at(pos)
            if n is not None: self._menu(n, e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e):
        if self._moving is not None and e.button() == Qt.MouseButton.LeftButton:
            # Dropped somewhere: remember it (and stop placing it beside the bubble), pulled back onto the screen if it hangs off.
            self._moving = None; self._busy = False
            if self.pos() == getattr(self, "_move_from", self.pos()): return        # only a click on the title: nothing moved, nothing saved
            ff_save({"clips_pos": [int(self.x()), int(self.y())]}); fixed = self._saved_pos()
            if fixed is not None and fixed[0] != self.pos(): ff_save({"clips_pos": [fixed[0].x(), fixed[0].y()]})
            self._layout(); self.update(); return
        if self._press and e.button() == Qt.MouseButton.LeftButton:
            n = self._press[0]; self._press = None
            if n < len(self.view): self._act("paste", self.items[self.view[n]])

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._draggable(self._pos(e)):
            self._moving = None; self._busy = False; ff_save({"clips_pos": None}); self._layout(); self.update()     # back to the automatic place
            return
        super().mouseDoubleClickEvent(e)

    # ---- what a clip can do
    def _act(self, name, c):
        if name == "paste":
            if self.kb: self._leave_keyboard(give_back=False)             # the shelf steps aside; paste gives the app its keyboard back
            self.paste(c)
        elif name == "copy": self.copy(c); self._say("Copied")
        elif name == "pin": self._pin(c)
        elif name == "delete": self._delete(c)

    def _pin(self, c):
        items = clips_load(); now = not c.get("pin")
        for x in items:
            if x["id"] == c["id"]: x["pin"] = now
        clips_save(items); self.reload(); self._say("Pinned" if now else "Unpinned")
        if self.kb: self._announce()

    def _delete(self, c):
        items = [x for x in clips_load() if x["id"] != c["id"]]; self._confirm = None
        if c.get("file") and not any(x.get("file") == c["file"] for x in items):
            try: os.remove(c["file"])
            except OSError: pass
        clips_save(items); self.reload(); self._say("Deleted")
        if self.kb: self._ensure_visible(); self._announce()

    def _mime(self, c, with_file=True):
        from PyQt6.QtCore import QMimeData
        md = QMimeData()
        if c.get("kind") == "text": md.setText(str(c.get("text", "")))
        elif c.get("kind") == "image":
            img = QImage(c.get("file") or "")
            if not img.isNull(): md.setImageData(img)
            if with_file and c.get("file"): md.setUrls([QUrl.fromLocalFile(c["file"])])       # chats, email and folders take the file
        else: md.setUrls([QUrl.fromLocalFile(x) for x in c.get("files") or []])
        return md

    def _start_drag(self, c):
        from PyQt6.QtGui import QDrag
        d = QDrag(self); d.setMimeData(self._mime(c))
        if c.get("kind") == "image" and self._thumb(c): d.setPixmap(self._thumb(c).scaledToWidth(140, Qt.TransformationMode.SmoothTransformation))
        self._busy = True
        try: d.exec(Qt.DropAction.CopyAction)
        finally: self._busy = False

    PRIVATE = (('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', b"\0"),
               ('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"', b"\0\0\0\0"),
               ('application/x-qt-windows-mime;value="CanUploadToCloudClipboard"', b"\0\0\0\0"))

    def copy(self, c, private=False):
        md = self._mime(c, with_file=c.get("kind") != "image")
        if private:                                                        # only borrowed for a paste: keep it out of Win+V history
            for fmt, val in self.PRIVATE: md.setData(fmt, val)
        QGuiApplication.clipboard().setMimeData(md)

    def paste(self, c):
        """Into the app you were in. Working like the Windows clipboard (clips_watch, on unless turned off), the clip simply
        becomes what is copied, so Ctrl+V pastes it again and it shows in Win+V. Otherwise the clipboard is only borrowed
        for a moment and then put back."""
        cb = QGuiApplication.clipboard(); old = cb.mimeData(); keep = None; real = clips_watch_on()
        if old is not None and not real:
            from PyQt6.QtCore import QMimeData
            keep = QMimeData()
            for fmt in old.formats():
                if "CanIncludeInClipboardHistory" in fmt or "CanUploadToCloudClipboard" in fmt or "ExcludeClipboard" in fmt: continue
                try: keep.setData(fmt, old.data(fmt))
                except Exception: pass
            for fmt, val in self.PRIVATE: keep.setData(fmt, val)          # already in your history from when you copied it
        self.copy(c, private=not real)
        hwnd = getattr(self, "_target", 0)
        if sys.platform == "win32" and hwnd and hwnd != int(self.winId()): ctypes.windll.user32.SetForegroundWindow(hwnd)
        elif sys.platform == "darwin" and hwnd: P.activate(hwnd)
        def keys():
            if sys.platform == "darwin":                                   # Cmd+V, only into the app the person was in
                if hwnd and P.foreground_window() == hwnd:
                    import hands
                    hands.press("ctrl+v")
                else: self._say("Copied")
                return
            k = ctypes.windll.user32.keybd_event
            k(0x11, 0, 0, 0); k(0x56, 0, 0, 0); k(0x56, 0, 2, 0); k(0x11, 0, 2, 0)
        QTimer.singleShot(90, keys)
        if keep is not None: QTimer.singleShot(900, lambda: cb.setMimeData(keep))
        log_msg(f"CLIPS: pasted clip {c.get('id')} ({c.get('kind')})")

    def _menu(self, n, at):
        c = self.items[self.view[n]]; m = QMenu(self); m.setStyleSheet(QUICK_QSS)
        a_paste = m.addAction("Paste it where I was"); a_copy = m.addAction("Copy to the clipboard" if sys.platform == "darwin" else "Copy to the Windows clipboard")
        a_pin = m.addAction("Unpin" if c.get("pin") else "Pin (never scrolls off)")
        a_open = (m.addAction("Open the picture") if c.get("kind") == "image" else m.addAction("Show the files") if c.get("kind") == "files" else None)
        m.addSeparator(); a_del = m.addAction("Delete")
        self._busy = True
        try: got = m.exec(at)
        finally: self._busy = False
        if got is None: return
        if got == a_paste: self._act("paste", c)
        elif got == a_copy: self._act("copy", c)
        elif a_open is not None and got == a_open:
            target = c.get("file") or (c.get("files") or [None])[0]
            if target: os.startfile(target if c.get("kind") == "image" else os.path.dirname(target))
        elif got == a_pin: self._pin(c)
        elif got == a_del: self._delete(c)

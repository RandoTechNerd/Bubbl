"""The prompter: a script on the screen that moves as it is read. A program of its own: Bubbl.exe --prompter.

freefall/prompter.py starts it, gives it the words and tells it how far the voice has got; this file only shows them. It can
follow the voice (it waits when nothing in the script is being said) or move by itself at so many words a minute. It never
takes the keyboard when it opens, stays on top, remembers where it was put, and can fill another screen. If Bubbl goes away it
stays open and still works by hand: nobody should lose their script in the middle of a sentence.

By hand, without Bubbl:  python mag/prompter_view.py [--file script.txt]
"""
import argparse
import json
import math
import os
import socket
import sys
import threading
import time
import traceback

from PyQt6.QtCore import QElapsedTimer, QPoint, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QTextCharFormat, QTextLayout, QTextOption
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in (ROOT, os.path.join(ROOT, "freefall")):                  # from the source copy: Bubbl's other files are in these two
    if os.path.isdir(_d) and _d not in sys.path: sys.path.insert(0, _d)

import prompter_text
from mag import hotkeys, offcamera

BG, INK, DONE, ASIDE, MARK = QColor(8, 10, 16), QColor(246, 248, 252), QColor(120, 128, 146), QColor(250, 196, 94), QColor(125, 211, 252)
EYE = 0.32                      # the line being read sits this far down: near the camera, with what's next in view
SIZES = (18, 120)


class Page(QWidget):
    """The words themselves. pos counts the words said out loud, with a part for how far through one it is."""
    went = pyqtSignal(int)

    def __init__(self):
        super().__init__(); self.text, self.words, self.said, self.lines = "", [], [], []; self.pos = 0.0; self.y = None; self.px = 44; self.mirror = False; self.playing, self.follow, self.wpm = True, True, 140
        self.heard_at = 0.0; self.setMinimumSize(200, 80); self._wide = None; self._last = QElapsedTimer(); self._last.start(); self._drag = None
        self.tick = QTimer(self); self.tick.setTimerType(Qt.TimerType.PreciseTimer); self.tick.timeout.connect(self._step); self.tick.start(16)

    # ---- laying out
    def put(self, text):
        self.text = text; self.words = prompter_text.words(text); self.said = [i for i, w in enumerate(self.words) if w[3]]; self.pos = 0.0; self.y = None; self._wide = None; self.update()

    def _lay(self):
        want = (self.width(), self.px, self.text)
        if self._wide == want: return
        self._wide = want; self.lines, self.paras = [], []; f = QFont(self.font()); f.setPixelSize(self.px); f.setWeight(QFont.Weight.DemiBold); side = max(24, int(self.width() * .06)); wide = max(80, self.width() - 2 * side); y = 0.0; start = 0
        opt = QTextOption(); opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere); aside = QTextCharFormat(); aside.setForeground(ASIDE); aside.setFontItalic(True)
        for p in self.text.split("\n"):
            lay = QTextLayout(p, f); opt.setTextDirection(Qt.LayoutDirection.RightToLeft if p[:200].strip() and _rtl(p) else Qt.LayoutDirection.LeftToRight); lay.setTextOption(opt)
            r = []; at = p.find("[")
            while at >= 0:
                end = p.find("]", at); end = len(p) if end < 0 else end + 1; fr = QTextLayout.FormatRange(); fr.start, fr.length, fr.format = at, end - at, aside; r.append(fr); at = p.find("[", end)
            lay.setFormats(r); lay.beginLayout(); top = y
            while True:
                ln = lay.createLine()
                if not ln.isValid(): break
                ln.setLineWidth(wide); ln.setPosition(QPointF(0, y - top)); h = ln.height() * 1.18; self.lines.append((start + ln.textStart(), start + ln.textStart() + ln.textLength(), y, h)); y += h
            lay.endLayout(); self.paras.append((lay, top, start, len(p), r)); y += self.px * .45; start += len(p) + 1
        self.tall, self.side = y, side
        self.line_of = []; j = 0                                     # which line each word is on
        for a, b, *_ in self.words:
            while j + 1 < len(self.lines) and self.lines[j][1] <= a: j += 1
            self.line_of.append(j)
        self._cut = None

    def _aim(self):
        """How far down the script is, for where they are: moves on within a line too, so it glides instead of jumping."""
        if not self.said or not self.lines: return 0.0
        n = min(int(self.pos), len(self.said) - 1); j = self.line_of[self.said[n]]; a, b, y, h = self.lines[j]; w = self.words[self.said[n]]
        return y + h * min(1.0, max(0.0, ((w[0] - a) + (self.pos - n) * (w[1] - w[0])) / max(1, b - a))) * (0.9 if j + 1 < len(self.lines) else 0)

    def _step(self):
        dt = min(0.1, self._last.restart() / 1000.0)
        if not self.isVisible() or not self.said: return
        self._lay()
        if self.playing and not self.follow and self._drag is None:
            before = int(self.pos); self.pos = min(len(self.said), self.pos + self.wpm / 60.0 * dt)
            if int(self.pos) // 5 != before // 5: self.went.emit(self.word())
        aim = self._aim(); was = self.y
        if self.y is None: self.y = aim
        else: self.y += (aim - self.y) * (1 - math.exp(-dt * (4.5 if self.follow else 9)))
        if was is None or abs(self.y - was) > .05: self.update()

    def word(self): return self.said[min(int(self.pos), len(self.said) - 1)] if self.said else 0

    def to(self, word):
        """The next word to say, counted over everything shown."""
        import bisect
        n = bisect.bisect_left(self.said, word)
        if n != int(self.pos): self.pos = float(n); self.update()

    def line(self, by):
        """Up or down by lines: by hand."""
        self._lay()
        if not self.said: return
        j = self.line_of[self.said[min(int(self.pos), len(self.said) - 1)]] + by; j = max(0, min(j, len(self.lines) - 1)); step = 1 if by > 0 else -1
        while 0 <= j < len(self.lines):
            first = next((i for i in self.said if self.line_of[i] == j), None)
            if first is not None: self.to(first); self.went.emit(first); return
            j += step

    # ---- drawing
    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), BG); self._lay()
        if not self.text: return
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing); eye = self.height() * EYE; y0 = eye - (self.y if self.y is not None else self._aim())
        if self.mirror: p.translate(self.width(), 0); p.scale(-1, 1)
        here = self.words[self.word()][0] if self.said and self.pos < len(self.said) else len(self.text); clip = QRectF(0, 0, self.width(), self.height()); done = QTextCharFormat(); done.setForeground(DONE)
        for lay, top, start, n, r in self.paras:
            y = y0 + top
            if y > self.height(): break
            if y + lay.boundingRect().height() * 1.25 + self.px < 0: continue
            sel = []
            if start < here:
                fr = QTextLayout.FormatRange(); fr.start, fr.length, fr.format = 0, min(n, here - start), done; sel = [fr]
            p.setPen(INK); lay.draw(p, QPointF(self.side, y), sel, clip)
        if self.said:                                                 # a small arrow at the line being read
            c = QColor(MARK if self.playing else DONE); p.setPen(Qt.PenStyle.NoPen); p.setBrush(c); p.setRenderHint(QPainter.RenderHint.Antialiasing); h = self.px * .32; y = eye + self.px * .6
            from PyQt6.QtGui import QPolygonF
            x = self.side * .32; p.drawPolygon(QPolygonF([QPointF(x, y - h), QPointF(x + h * 1.1, y), QPointF(x, y + h)]))

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier: self.window().size_by(1 if d > 0 else -1)
        elif d: self.line(-1 if d > 0 else 1)


def _rtl(p):
    import unicodedata
    for ch in p:
        d = unicodedata.bidirectional(ch)
        if d in ("L", "R", "AL"): return d != "L"
    return False


class Prompter(QWidget):
    asked = pyqtSignal(dict)

    def __init__(self, cfg=None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow); self.setWindowTitle("Bubbl Prompter"); self.setMouseTracking(True)
        self.setStyleSheet("Prompter{background:#080a10} QLabel{color:#aab3c5;font:12px} QPushButton{color:#e8edf6;background:#1b2130;border:1px solid #2c3448;border-radius:7px;padding:4px 9px;font:12px} QPushButton:hover{background:#2a3247} QPushButton:checked{background:#24425a;border-color:#7dd3fc}")
        self.tell = lambda m: None; self.cfg = cfg or {}; self.full = False; self.page = Page(); self.page.went.connect(lambda w: self.tell({"event": "went", "word": w})); self._move = None; self._back = None; self._own = False
        self.bar = QWidget(); self.bar.setFixedHeight(38); h = QHBoxLayout(self.bar); h.setContentsMargins(10, 4, 8, 4); h.setSpacing(5); self.name = QLabel("Prompter"); h.addWidget(self.name, 1)
        b = lambda words, tip, do, check=False: self._button(h, words, tip, do, check)
        self.b_play = b("Wait", "Go or wait (Space)", self.toggle); self.b_follow = b("Follows my voice", "On: it follows what you say. Off: it moves by itself.", self.follow_toggle, True)
        self.b_slow = b("\u2212 speed", "Slower", lambda: self.speed_by(-10)); self.b_fast = b("+ speed", "Faster", lambda: self.speed_by(10)); b("A\u2212", "Smaller words", lambda: self.size_by(-1)); b("A+", "Bigger words", lambda: self.size_by(1))
        self.b_mirror = b("Mirror", "Turn the words round, for prompter glass", self.mirror_toggle, True); self.b_screen = b("Other screen", "Put it on another screen", lambda: self.to_screen("other")); self.b_full = b("Fill screen", "Fill this screen, or go back (F)", self.fill_toggle, True); b("\u00d7", "Close", self.close)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); v.addWidget(self.bar); v.addWidget(self.page, 1); self.setMinimumSize(420, 170)
        self.fade = QTimer(self); self.fade.setSingleShot(True); self.fade.timeout.connect(self._bar_away)
        self.keep = QTimer(self); self.keep.setSingleShot(True); self.keep.setInterval(700); self.keep.timeout.connect(self._keep_place)
        self.asked.connect(self._do); self.keys = None; app = QApplication.instance(); app.screenRemoved.connect(lambda s: QTimer.singleShot(300, self._on_a_screen)); app.screenAdded.connect(lambda s: self._words()); self.apply(self.cfg)

    def _button(self, h, words, tip, do, check):
        b = QPushButton(words); b.setToolTip(tip); b.setCheckable(check); b.setFocusPolicy(Qt.FocusPolicy.NoFocus); b.clicked.connect(lambda *_: do()); h.addWidget(b); return b

    # ---- settings
    def apply(self, cfg):
        """The settings that matter here, now and whenever they change."""
        self.cfg.update(cfg); g = self.cfg.get; self.page.px = _num(g("prompter_size"), 44, *SIZES); self.page.wpm = _num(g("prompter_wpm"), 140, 40, 400); self.page.follow = g("prompter_follow", True) is not False; self.page.mirror = bool(g("prompter_mirror"))
        if self.isVisible(): offcamera.hide(self, g("creator_hide", True) is not False)
        self.hold_keys(); self._words(); self.page.update()

    def _set(self, **changes): self.cfg.update(changes); self.tell({"event": "set", "set": changes}); self.apply({})

    def hold_keys(self):
        if self.isVisible():
            if self.keys is None: self.keys = hotkeys.Keys(self, base=0xB200); self.keys.fired.connect(self._key)
            t = self.keys.set({a: c for a, c in hotkeys.chosen(self.cfg).items() if a.startswith("p_")}); self.tell({"event": "keys", "trouble": t})

    def _key(self, a): {"p_play": self.toggle, "p_back": lambda: self.page.line(-3), "p_on": lambda: self.page.line(3)}[a]()

    def _words(self):
        p = self.page; self.b_play.setText("Wait" if p.playing else "Go"); self.b_follow.setChecked(p.follow); self.b_follow.setText("Follows my voice" if p.follow else f"{p.wpm} words a minute"); self.b_mirror.setChecked(p.mirror); self.b_full.setChecked(self.full)
        for x in (self.b_slow, self.b_fast): x.setVisible(not p.follow)
        self.b_screen.setVisible(len(QApplication.screens()) > 1); self.tell({"event": "state", "playing": p.playing, "follow": p.follow, "wpm": p.wpm, "screens": len(QApplication.screens())})

    # ---- what it can be asked
    def toggle(self): self.page.playing = not self.page.playing; self._words(); self.page.update()
    def follow_toggle(self): self._set(prompter_follow=not self.page.follow)
    def mirror_toggle(self): self._set(prompter_mirror=not self.page.mirror)
    def speed_by(self, n): self._set(prompter_wpm=_num(self.page.wpm + n, 140, 40, 400))
    def size_by(self, n): self._set(prompter_size=_num(self.page.px + 6 * n, 44, *SIZES))

    def _do(self, m):
        op = m.get("op"); ok, say = True, ""
        try:
            if op == "text": self.page.put(str(m.get("text") or "")); self.name.setText(str(m.get("title") or "Prompter")); self.page.playing = True; self.page.to(int(m.get("at") or 0)); self._words(); self._show_bar()
            elif op == "word":
                if self.page.playing and self.page.follow: self.page.to(int(m["at"]))
                return
            elif op == "go": self.page.to(int(m["at"]))
            elif op == "play": self.page.playing = bool(m.get("on", True)); self._words(); self.page.update()
            elif op == "line": self.page.line(int(m["by"]))
            elif op == "speed": self.speed_by(int(m["by"]))
            elif op == "size": self.size_by(int(m["by"]))
            elif op == "screen": ok, say = self.to_screen(str(m.get("which") or "other"))
            elif op == "fill": self.fill(bool(m.get("on", True)))
            elif op == "cfg": self.apply(m.get("cfg") or {})
            elif op == "ping": pass
            elif op == "hang": time.sleep(float(m.get("for", 5)))              # tests: a window that has stopped answering
            elif op == "close": self.tell({"id": m.get("id"), "ok": True}); self.close(); return
        except Exception as e: ok, say = False, ""; print(f"   (prompter: {op}: {type(e).__name__}: {e})", flush=True)
        if m.get("id") is not None: self.tell({"id": m["id"], "ok": ok, "say": say})

    # ---- where it is
    def _screens(self):
        """Left to right, as they stand on the desk."""
        return sorted(QApplication.screens(), key=lambda s: (s.geometry().x(), s.geometry().y()))

    def _screen(self): return QApplication.screenAt(self.geometry().center()) or self.screen() or QApplication.primaryScreen()

    def pick(self, which):
        """The screen a person means by "the other screen", "screen 2", "the left screen", "my main screen", or None."""
        all_ = self._screens(); now = self._screen(); w = which.lower().strip()
        if w in ("main", "this", "primary", "my"): return QApplication.primaryScreen()
        if w.isdigit(): return all_[int(w) - 1] if 0 < int(w) <= len(all_) else None
        if w in ("left", "right"): return all_[0] if w == "left" else all_[-1]
        if w in ("top", "bottom"): return sorted(all_, key=lambda s: s.geometry().y())[0 if w == "top" else -1]
        rest = [s for s in all_ if s != now]; i = all_.index(now) if now in all_ else 0
        return None if not rest else all_[(i + 1) % len(all_)]

    def to_screen(self, which):
        s = self.pick(which)
        if s is None: return False, "I only see one screen. Plug in the other one, or set it to extend this one, and ask me again." if len(self._screens()) < 2 else f"I see {len(self._screens())} screens, and that isn't one of them."
        self._back = None; other = s != QApplication.primaryScreen(); self._put(s, other); self.tell({"event": "set", "set": {"prompter_screen": s.name() if other else "", "prompter_rect": None}}); self.cfg.update(prompter_screen=s.name() if other else "", prompter_rect=None); return True, ""

    def _put(self, s, full):
        self.full = full; a = s.availableGeometry()
        if full: self.setGeometry(s.geometry())
        else: w, h = min(int(a.width() * .58), 1100), int(a.height() * .36); self._own = True; self.setGeometry(a.x() + (a.width() - w) // 2, a.y() + 6, w, h); self._own = False
        self._words()

    def fill(self, on):
        if on == self.full: return
        if on: self._back = self.geometry(); self._put(self._screen(), True)
        elif self._back is not None and QApplication.screenAt(self._back.center()): self.full = False; self.setGeometry(self._back); self._words()
        else: self._put(self._screen(), False)

    def fill_toggle(self): self.fill(not self.full)

    def place(self):
        """Where it was last time, if that screen is still there; else near the top of the main one, under the camera."""
        name = self.cfg.get("prompter_screen"); s = next((x for x in self._screens() if name and x.name() == name), None)
        if s is not None: self._put(s, True); return
        self._put(QApplication.primaryScreen(), False); r = self.cfg.get("prompter_rect")
        if isinstance(r, list) and len(r) == 4 and all(isinstance(x, (int, float)) for x in r):
            r = QRect(*[int(x) for x in r])
            if r.width() >= 420 and r.height() >= 170 and any(x.availableGeometry().intersected(r).width() > 200 and x.availableGeometry().intersected(r).height() > 100 for x in self._screens()): self.setGeometry(r)

    def _on_a_screen(self):
        """Its screen was unplugged: back to the main one rather than out of sight."""
        if self.full or not any(x.geometry().contains(self.geometry().center()) for x in self._screens()): self._put(QApplication.primaryScreen(), False)
        self._words()

    def _keep_place(self):
        if not self.full: g = self.geometry(); self.cfg["prompter_rect"] = r = [g.x(), g.y(), g.width(), g.height()]; self.tell({"event": "set", "set": {"prompter_rect": r, "prompter_screen": ""}})

    # ---- the mouse, the keyboard, coming and going
    def _edge(self, p):
        m = 9; e = Qt.Edge(0)
        if self.full: return e
        if p.x() < m: e |= Qt.Edge.LeftEdge
        if p.x() > self.width() - m: e |= Qt.Edge.RightEdge
        if p.y() > self.height() - m: e |= Qt.Edge.BottomEdge
        return e

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton: return
        edge = self._edge(e.position().toPoint()); w = self.windowHandle()
        if edge: w.startSystemResize(edge)
        elif not self.full: w.startSystemMove()

    def _show_bar(self):
        self.bar.setVisible(True); self.fade.start(2600)

    def _bar_away(self):
        if self.underMouse(): self.fade.start(1500)
        elif self.page.playing and self.page.text: self.bar.setVisible(False)

    def enterEvent(self, e): self._show_bar()

    def moveEvent(self, e): super().moveEvent(e); self._moved()

    def resizeEvent(self, e): super().resizeEvent(e); self._moved()

    def _moved(self):
        if self.isVisible() and not self.full and not self._own: self.keep.start()

    def keyPressEvent(self, e):
        K = Qt.Key; do = {K.Key_Space: self.toggle, K.Key_Down: lambda: self.page.line(1), K.Key_Up: lambda: self.page.line(-1), K.Key_PageDown: lambda: self.page.line(4), K.Key_PageUp: lambda: self.page.line(-4), K.Key_Home: lambda: self.page.line(-10 ** 6), K.Key_End: lambda: self.page.line(10 ** 6),
                          K.Key_Plus: lambda: self.size_by(1), K.Key_Equal: lambda: self.size_by(1), K.Key_Minus: lambda: self.size_by(-1), K.Key_M: self.mirror_toggle, K.Key_F: self.fill_toggle, K.Key_F11: self.fill_toggle, K.Key_Escape: lambda: self.fill(False), K.Key_Right: lambda: self.speed_by(10), K.Key_Left: lambda: self.speed_by(-10)}.get(e.key())
        if do: do(); self._show_bar()

    def showEvent(self, e): super().showEvent(e); QTimer.singleShot(0, lambda: self.apply({}))

    def closeEvent(self, e):
        if self.keys: self.keys.stop()
        self.tell({"event": "closed"}); super().closeEvent(e); QTimer.singleShot(50, QApplication.instance().quit)


def _num(x, first, low, high):
    try: return int(max(low, min(high, float(x))))
    except (TypeError, ValueError): return first


class Link(threading.Thread):
    """One connection on this computer to the Bubbl that started us (its port and a word only the two know come in the environment)."""

    def __init__(self, port, word, on_message, on_gone):
        super().__init__(daemon=True, name="link"); self.s = socket.create_connection(("127.0.0.1", port), timeout=5.0); self.s.sendall((json.dumps({"hello": word}) + "\n").encode()); self.s.settimeout(None)
        self.on_message, self.on_gone, self.lock = on_message, on_gone, threading.Lock()

    def tell(self, msg):
        try:
            with self.lock: self.s.sendall((json.dumps(msg) + "\n").encode("utf-8"))
        except OSError: pass

    def run(self):
        try:
            for line in self.s.makefile("r", encoding="utf-8"):
                try: msg = json.loads(line)
                except ValueError: continue
                if isinstance(msg, dict): self.on_message(msg)
        except (OSError, ValueError): pass
        self.on_gone()


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--file"); ap.add_argument("--seconds", type=float, default=0, help="close by itself after this long (tests)"); a, _ = ap.parse_known_args(argv)
    sys.excepthook = lambda kind, e, tb: print("   (prompter: " + "".join(traceback.format_exception(kind, e, tb))[-900:] + ")", flush=True)      # without this, PyQt ends the program at the first slip
    port, word = os.environ.pop("BUBBL_PROMPTER_PORT", ""), os.environ.pop("BUBBL_PROMPTER_WORD", "")
    app = QApplication(sys.argv[:1]); app.setApplicationName("Bubbl Prompter"); app.setQuitOnLastWindowClosed(False)
    if sys.platform == "darwin":
        try:                                                      # no second icon in the Dock, and it stays when the desktop changes
            import AppKit
            AppKit.NSApplication.sharedApplication().setActivationPolicy_(1)
        except Exception: pass
    try: cfg = json.loads(os.environ.pop("BUBBL_PROMPTER_CFG", "") or "{}")
    except ValueError: cfg = {}
    w = Prompter(cfg); w.place()
    if port:
        def gone(): w.asked.emit({"op": "cfg", "cfg": {"prompter_follow": False}}); w.asked.emit({"op": "play", "on": False})         # Bubbl has gone: the script stays, by hand
        link = Link(int(port), word, w.asked.emit, gone); w.tell = link.tell; link.start()
    if a.file:
        text, why = prompter_text.read(a.file); w._do({"op": "text", "text": text or why, "title": os.path.basename(a.file)})
    w.show()
    if a.seconds: QTimer.singleShot(int(a.seconds * 1000), w.close)
    app.exec(); return 0


if __name__ == "__main__":
    code = main(); sys.stdout.flush() if sys.stdout else None; os._exit(code)

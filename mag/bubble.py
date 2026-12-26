"""The bubble: Bubbl's face on the screen, its moods, words and clicks, and the Skip pill."""
import os
import sys
from mag.base import P
import time
import json
import re
import math
from mag import states             # what the bubble shows, decided in one place
from PyQt6.QtWidgets import QApplication, QWidget, QMenu, QFileDialog, QToolTip
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF, QUrl, QMimeData
from PyQt6.QtGui import (
    QPolygonF, QPainter, QBrush, QPen, QColor, QImage, QFont, QFontMetrics, QTransform, QLinearGradient,
    QRadialGradient, QPainterPath, QCursor, QGuiApplication)
from mag.paint import (
    BUBBLE_COLORS, MOODS, goo_blend, goo_path, metaball, oil_glare, paint_oil, pane_glint, pastel_text,
    shadow_text, topic_icon)
from mag.base import (
    FF_CLICKS, FF_CLICK_DEFAULTS, FF_PRESENCE, INK, INK_TEXT, QUICK_QSS, BETA_INSTANCE, INSTANCE, ff_dir, ff_load, ff_save, log_msg)


SIZE_MIN, SIZE_MAX = 60, 200        # bubble_size in the settings file: a percentage of the bubble's own size, on top of the screen's
SIZE_STEPS = (60, 80, 100, 125, 150, 175, 200)
HEARD_DARK, HEARD_CLEAR = (154, 160, 170), (176, 183, 194)     # the words it heard: muted grey on the dark bubble, a touch lighter on the clearer one


def auto_base(scr):
    """How much bigger to draw the bubble on this screen, so it looks about the same size in real life whatever Windows'
    display scale is: about 10.5 mm across. Never smaller than its plain size, never more than half as big again."""
    try:
        g = scr.geometry(); mm = scr.physicalSize()
        if g.width() <= 0 or mm.width() < 50: return 1.0           # a projector or a screen that does not say how big it is
        per = mm.width() / float(g.width())                          # millimetres per logical pixel
        if not 0.08 < per < 0.6: return 1.0
        return round(max(1.0, min(1.5, 10.5 / (50.0 * per))), 3)
    except Exception:
        return 1.0


def size_pct(cfg):
    """The person's own bubble size, 60 to 200 (percent); 100 unless they chose."""
    try: return max(SIZE_MIN, min(SIZE_MAX, int(round(float(cfg.get("bubble_size", 100))))))
    except (TypeError, ValueError): return 100


def mic_glyph(p, x, y, s, col, fill=0.0):
    """A small microphone, drawn (not a font glyph): capsule, cradle, stem and foot, s pixels tall, top-left at x, y.
    fill 0..1 lights the capsule from the bottom, for the live level."""
    p.save(); pen = QPen(col, max(1.1, s * 0.11), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    cw, ch = s * 0.42, s * 0.58; cx = x + s / 2.0; cap = QRectF(cx - cw / 2, y, cw, ch)
    if fill > 0.02:
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col); clip = QPainterPath(); clip.addRoundedRect(cap, cw / 2, cw / 2)
        p.setClipPath(clip); p.drawRect(QRectF(cap.left(), cap.bottom() - ch * fill, cw, ch * fill)); p.setClipping(False)
    p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(cap, cw / 2, cw / 2)
    arc = QRectF(cx - s * 0.34, y + s * 0.18, s * 0.68, s * 0.56); p.drawArc(arc, 200 * 16, 140 * 16)
    p.drawLine(QPointF(cx, y + s * 0.74), QPointF(cx, y + s * 0.92)); p.drawLine(QPointF(cx - s * 0.2, y + s * 0.94), QPointF(cx + s * 0.2, y + s * 0.94))
    p.restore()


class HomeBubble(QWidget):
    """Bubbl's resting place: a small, nearly clear oil bubble above the taskbar.
    It buds off a little bubble that becomes the pointer, darkens and stretches when it has
    something to say, shows its mood, can be dragged anywhere, and opens its menu on a double-click.
    With "rest in the taskbar" on, it sinks away when idle and pops back out when called."""
    W, H, R = 860, 320, 25.0
    BASE, OVER = 120, 150       # room below the bubble inside its window, and how far that window may hang past a screen edge

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setFixedSize(self.W, self.H)
        self._c = QPointF(self.W / 2.0, self.H - self.BASE)     # centre of the bubble inside this (mostly empty) window
        self._vis = (0.0, float(self.W))                         # the part of this window that is actually on a screen, left to right
        self.setWindowTitle("Bubbl Bubble")
        self._text = ""; self._shown_text = ""; self._state = "idle"; self._until = 0.0
        self._pop = 0.0; self._want_pop = 1.0; self._w = self.R * 2; self._h = self.R * 2; self._lines = [""]; self._dark = 0.0; self._last = time.monotonic()
        self._trav = None; self.bridging = False; self._drag = None; self._moved = False
        self.alive = False; self.docked = False; self._idle_since = None; self._kick = None; self._rest_taskbar = False; self._theme = "clear"
        self._s = [0.0, 0.0]; self._sv = [0.0, 0.0]; self._st = time.monotonic()    # how far the bubble's body lags behind where it is being dragged
        # The same play as the VidShrink bubble: a lobe that reaches for a nearby pointer [x, y, vx, vy, radius], the wobble
        # left by a poke (1 right after, decaying to 0), and how hurried the pull is (a yank necks down to a thread).
        self._lobe = [0.0, 0.0, 0.0, 0.0, 0.0]; self._ring = 0.0; self._haste = 0.0; self._near = False
        self._lv = 0.0; self._lvs = 0.0; self._vb = 0.0                              # microphone level (as sent, and smoothed) and how far into "voice" it is
        self._icon = None; self._icon_t0 = 0.0; self._ib = 0.0                       # the topic icon showing, when it arrived, and how far the bubble has gone over to showing it
        self._pin = None                                                             # while set, the bubble sits here (say, on the box being typed into) instead of at home
        self._linked = False; self._menu = None                                     # a model is connected (the bubble flashes orange when it connects)
        sm = owner.settings_manager
        dx0, dy0 = ("-420", "-300") if INSTANCE not in ("", BETA_INSTANCE) else ("0", "0")    # a test copy rests away from the person's own bubble, so a test's clicks never land on theirs
        try: self._off = QPoint(int(str(sm.value("home_dx", dx0))), int(str(sm.value("home_dy", dy0))))
        except: self._off = QPoint(int(dx0), int(dy0))
        self._home_scr = str(sm.value("home_screen", "") or "")                      # which screen the home is on (several screens)
        self._font = QFont("Century Gothic", 11); self._font.setWeight(QFont.Weight.DemiBold)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)
        if sys.platform == "darwin" and QGuiApplication.platformName() == "cocoa":
            # A Mac window takes clicks even where it is see-through, so this big, mostly empty window would swallow clicks on
            # whatever is under it (a double-click there muted Bubbl). Clicks pass through except over the bubble itself.
            self._passer = QTimer(self); self._passer.timeout.connect(self._mac_pass_clicks); self._passer.start(30)
        self._heard = ""; self._heard_at = 0.0                                        # what the person said: a grey line with a microphone, above the reply
        self.k = 0.0; self.H0 = HomeBubble.H; self.TALL = HomeBubble.TALL; self._rescale()
        import threading
        from mag import coin as _coin_frames
        threading.Thread(target=_coin_frames.load_assets, daemon=True).start()     # the coin's frames, read now: no disk read when a coin is asked for
        # Auto-sense: a screen plugged in or out, a new resolution, the taskbar moved, Windows' display scale changed. Each
        # of those puts the bubble back on the screen at the right size (a moment later, once Windows has finished).
        self._sense = QTimer(self); self._sense.setSingleShot(True); self._sense.timeout.connect(self._screens_changed)
        app = QGuiApplication.instance(); self._watched = set()
        if app is not None:
            app.screenAdded.connect(lambda scr: (self._watch(scr), self._sense.start(300)))
            app.screenRemoved.connect(lambda *_: self._sense.start(300)); app.primaryScreenChanged.connect(lambda *_: self._sense.start(300))
            for scr in app.screens(): self._watch(scr)

    def _watch(self, scr):
        if id(scr) in self._watched: return
        self._watched.add(id(scr))
        for sig in (scr.geometryChanged, scr.availableGeometryChanged, scr.logicalDotsPerInchChanged, scr.physicalDotsPerInchChanged):
            sig.connect(lambda *_: self._sense.start(300))

    def _screens_changed(self):
        """The screens changed under us: size the bubble for the screen it is on now, keep its home on that screen, put it
        (and the menu, if open) back in view."""
        try:
            scr = self._home_screen(); g = scr.availableGeometry()
            log_msg(f"SCREEN CHANGED: {scr.name()} {g.width()}x{g.height()} at {scr.devicePixelRatio():g}x, bubble base {auto_base(scr):g}")
            self._rescale(force=True); self._place()
            panel = getattr(self.owner, "panel", None)
            if panel is not None and panel.isVisible() and hasattr(panel, "fit_screen"): panel.fit_screen()
            self._run(12)
        except Exception as e: log_msg(f"SCREEN CHANGE ERROR: {e}")

    def _home_screen(self):
        """The screen the bubble lives on: the one it was put on, else the main one."""
        app = QGuiApplication.instance(); scrs = app.screens() if app is not None else []
        return next((s_ for s_ in scrs if s_.name() == self._home_scr), None) or QGuiApplication.primaryScreen()

    def _rescale(self, cfg=None, force=False):
        """Size everything for the screen and the person's own size: the bubble, its words, its window. True if it changed."""
        cfg = cfg if cfg is not None else ff_load(); scr = self._home_screen()
        base = auto_base(scr) if scr is not None else 1.0; k = round(base * size_pct(cfg) / 100.0, 3)
        if abs(k - self.k) < 0.004 and not force: return False
        self.k = k; self.R = 25.0 * k; big = max(1.0, k)
        self.W = int(HomeBubble.W * big); self.H0 = int(HomeBubble.H * big); self.BASE = int(HomeBubble.BASE * big); self.TALL = int(HomeBubble.TALL * big)
        tall = bool(getattr(self, "_media", None)) or bool(getattr(self, "_read", None) and self._read.get("h", 0) > 200)
        self.H = self.TALL if tall else self.H0; self.setFixedSize(self.W, self.H)
        self._font.setPointSizeF(11.0 * k)
        if self._text:
            self._wrap_w = self._room(); self._all = self._wrap(self._text, max_w=self._wrap_w, max_lines=400); self._lines = self._all[:self.ROWS]
        if getattr(self, "_read", None): self._read_layout()
        if self.isVisible(): self._place()
        else: self._c = QPointF(self.W / 2.0, self.H - self.BASE)
        return True

    def _room(self):
        """How wide a line of words may be: the bubble's own limit, or what is on screen."""
        return int(max(160.0 * self.k, min(680.0 * self.k, self._vis[1] - self._vis[0] - 16.0 - 96.0 * self.k)))

    def reset_home(self):
        """Back to where it starts: the middle of the screen, just above the taskbar (a test copy: its own spot, off to one side)."""
        self._off = QPoint(-420, -300) if INSTANCE not in ("", BETA_INSTANCE) else QPoint(0, 0); self._home_scr = QGuiApplication.primaryScreen().name(); self._pin = None
        self._save_home("reset"); self._place(); self._ring = max(self._ring, 0.6); self._run(12)

    def _save_home(self, why):
        sm = self.owner.settings_manager
        try:
            sm.setValue("home_dx", str(self._off.x())); sm.setValue("home_dy", str(self._off.y())); sm.setValue("home_screen", self._home_scr)
        except Exception as e:                       # a home that cannot be saved is still where the bubble sits now; never a crash
            log_msg(f"HOME NOT SAVED ({why}): {e}"); return
        log_msg(f"HOME SAVED ({why}): {self._off.x()}, {self._off.y()} on {self._home_scr or 'main screen'}, copy {INSTANCE or 'main'} port {os.environ.get('FREEFALL_PORT', '47800')}")

    def _place(self):
        """Keep this window wholly on screen and put the bubble where it belongs inside it. Near an edge the bubble
        sits toward that side of the window, so its text has the whole window to grow into, away from the edge."""
        scr = self._home_screen(); a = getattr(self, "_work_override", None) or scr.availableGeometry(); m = int(self.R) + 8   # (the tests can stand in a smaller screen)
        ax = max(a.left() + m, min(a.right() - m, a.center().x() + self._off.x()))          # where the bubble itself is, on screen
        ay = max(a.top() + m, min(a.bottom() - max(32.0, self.R + 6.0), a.bottom() - 32 + self._off.y()))   # a big bubble sits higher: all of it above the taskbar
        ay = int(ay)
        hx, hy = a.center().x() + self._off.x(), a.bottom() - 32 + self._off.y()      # where the saved home itself is
        if self._pin is None and not (a.left() <= hx <= a.right() and a.top() <= hy <= a.bottom()):
            self._off = QPoint(ax - a.center().x(), ay - (a.bottom() - 32)); self._save_home("kept on screen")   # a home off the screen (a smaller screen, a new scale) comes back onto it
        if self._pin is not None:
            scr = QGuiApplication.screenAt(self._pin) or scr; a = scr.availableGeometry()
            ax = max(a.left() + m, min(a.right() - m, self._pin.x())); ay = max(a.top() + m, min(a.bottom() - m, self._pin.y()))
        # The window may hang past the screen edge, so the bubble always has room around it and its outline is never cut flat.
        x = max(a.left() - self.OVER, min(a.right() - self.W + 1 + self.OVER, ax - self.W // 2)); y = max(a.top() - 40, ay - (self.H - self.BASE))
        self.move(x, y); self._c = QPointF(ax - x, ay - y); self._vis = (float(max(0, a.left() - x)), float(min(self.W, a.right() + 1 - x)))
        self._vband = (float(max(0, a.top() - y)), float(min(self.H, a.bottom() + 1 - y)))     # the screen's top and bottom (above the taskbar), inside this window

    def _box(self, w, h, R, c):
        """Where the text capsule goes: centred on the bubble, slid sideways and down as needed to stay inside the window."""
        lo, hi = self._vis; left = max(lo + 8.0, min(hi - 8.0 - w, c.x() - w / 2.0)); top = max(8.0, c.y() + R - h)   # words stay on the screen even where the window does not
        vt, vb = getattr(self, "_vband", (0.0, float(self.H)))
        if h > R * 2 + 3: top = max(vt + 8.0, min(top, vb - 8.0 - h))   # opened into a card (not the plain resting bubble, which may dip toward the taskbar): top to bottom too: a picture or reply near the top of the screen is never cut off by it (the top wins if both cannot fit)
        av = getattr(self, "_avoid", None)
        if av is not None and w > R * 2 + 3:
            # Never sit on top of the box someone is typing in: if the words would cover it, they ride just above it instead.
            mine = QRectF(self.x() + left, self.y() + top, w, h)
            if mine.intersects(QRectF(av)):
                lifted = av.top() - self.y() - h - 12.0
                if lifted >= 4.0: top = lifted
        return left, top

    def _run(self, ms):
        # Restarting a running timer resets its countdown, and the lens calls in every frame, so only touch it when needed.
        if not self.timer.isActive() or self.timer.interval() > ms: self.timer.start(ms)

    def wake(self):
        """Pop out of the taskbar (or appear for the first time)."""
        self.docked = False; self._want_pop = 1.0
        if not self.isVisible(): self._pop = 0.0; self._last = time.monotonic(); self._place(); self.show()
        self.raise_(); self._run(12)

    def set(self, text, state, ttl, icon=None, tint=None, heard=None, mark=None):
        cfg = ff_load(); self._rescale(cfg)
        own = str(cfg.get("name") or "").strip()
        if text and own and own.lower() not in ("bubbl", "bubble"):
            text = re.sub(r"\b(Hey|OK) Bubbl\b", lambda m: f"{m.group(1)} {own}", text)         # their name for it
        now = time.monotonic(); state = state if state in MOODS else "idle"
        self._flags = {"paused": bool(cfg.get("paused")), "muted": bool(cfg.get("muted")), "mute_off": bool(cfg.get("mute_off")),
                       "effects": cfg.get("effects", True) is not False}; self._flags_at = now      # read fresh: a click saves before it sets
        held = "muted" if cfg.get("muted") else "paused" if cfg.get("paused") else None
        if held and state != "muted":
            # Paused or muted (the settings say so): no mood, no hearing state and no reply card takes its place. Only the
            # word "Listening" from the very click that carries on gets through (the settings are saved before it).
            state, mark, heard = "muted", held, None
            text = "" if text.strip().rstrip(".") not in self.SHORT_WORDS else text
        self._tint_over = tuple(tint[:3]) if (isinstance(tint, (list, tuple)) and len(tint) >= 3 and state in ("thinking", "linked")) else None   # the brain's own colour
        if state == "muted": icon = "mic"            # muted always shows the microphone, crossed out
        # Paused or muted: a sign on the small bubble that stays until it is over (pause bars, or the crossed-out microphone).
        # Words said then (why, how to undo it) show for a moment and the bubble goes small again.
        mark_was = getattr(self, "_mark", None) if self._state == "muted" else None
        self._mark = (mark if mark in ("paused", "muted") else (getattr(self, "_mark", None) or "muted")) if state == "muted" else None
        self.setToolTip({"paused": "Paused. Click me the same way to carry on, or say Hey Bubbl, unpause.",
                         "muted": ("Muted, microphone off. Double-click me to turn me back on." if cfg.get("mute_off") else "Muted. Double-click me, or say Hey Bubbl, unmute.")}.get(self._mark, "")
                        or self._mode_tip(cfg))
        # One short word ("Paused", "Muted", "Listening") in a small pill that turns into the small bubble after 0.7 s, and the
        # sign fades in as it shrinks (2026-12-18: "just say Pause and quickly have the pause text transform into the ||").
        # A longer sentence said while paused or muted (why, how to undo it) stays a little longer.
        quick = text.strip().rstrip(".") in self.SHORT_WORDS if text else False
        # Paused or muted: straight to the small bubble with its sign, no word first (2026-12-18: "instantly"). The bubble
        # snaps small; the sign fades in over about 150 ms. It still hears ("come back"), unless the microphone is truly off.
        self._mark_live = bool(self._mark) and not (self._mark == "muted" and cfg.get("mute_off"))
        if self._mark and (quick or not text):
            if self._mark != mark_was: self._mark_t0 = now      # a new sign fades in; Bubbl confirming the same one changes nothing
            text = ""; heard = None; self._heard = ""; self._w = self._h = self.R * 2; self._all = []; self._lines = [""]; self._shown_text = ""   # the last heard line goes too
        self._text_until = (now + (0.7 if quick else 2.6)) if (text and (self._mark or quick)) else 0.0
        icon = icon if (icon and topic_icon(icon) is not None) else None
        if icon != self._icon:
            if icon: self._icon_t0 = now              # a new topic: cloud over, go dark, show it
            self._icon = icon
        if state != self._state and state in ("happy", "sad", "yield"): self._kick = (now, state); self._ring = max(self._ring, 0.5 if state == "happy" else 0.3)
        media = getattr(self, "_media", None)
        if media and media.get("kind") != "busy" and text and state in ("hearing", "voice", "thinking", "working"): self._media_clear(); media = None   # a new request: the picture steps aside
        if media or getattr(self, "_read", None): text = ""     # while a picture or a read-along is in the bubble, replies are spoken, not printed over it
        if heard is not None:
            heard = " ".join(str(heard).split())
            if heard != self._heard: self._heard = heard; self._heard_at = now; self._heard_replied = False      # a new request: its words show
            elif state in ("voice", "hearing", "working", "thinking") and not text: self._heard_replied = False
            elif heard: self._heard_at = now
        elif not text and state in ("idle", "listening") and now - getattr(self, "_heard_final_at", 0.0) >= 0.5: self._heard = ""   # back at rest; the final words stay up 0.5 s at least
        if heard and state not in ("voice", "hearing"): self._heard_final_at = now if getattr(self, "_heard_live", False) else getattr(self, "_heard_final_at", 0.0)
        self._heard_live = bool(heard) and state in ("voice", "hearing") if heard is not None else getattr(self, "_heard_live", False) and state in ("voice", "hearing")
        calm = not text and state in ("idle", "listening") and not self._heard_on()
        if not calm: self._idle_since = None
        elif self._idle_since is None: self._idle_since = now
        if (text and text.strip().rstrip(".") not in self.SHORT_WORDS) or state in ("happy", "sad", "yield"):
            self._heard_replied = True          # answered (in the bubble or in a card): those words never come back on their own (2026-12-20)
        self._text = text; self._state = state; self._until = (now + ttl) if ttl else 0.0
        if media: self._until = 0.0
        if text:
            if text != self._shown_text or not getattr(self, "_all", None): self._scroll_t0 = now       # new words: start at the top
            self._shown_text = text; self._wrap_w = self._room(); self._all = self._wrap(text, max_w=self._wrap_w, max_lines=400)
            self._lines = self._all[:self.ROWS]             # the bubble is sized for this many lines; more than that scroll through it
            extra = len(self._all) - self.ROWS
            if extra > 0 and self._until: self._until = max(self._until, self._scroll_t0 + self.LEAD + extra * self.PER_LINE + 5.0)
        if not text: self._shown_text = ""; self._all = []; self._lines = [""]
        self._rest_taskbar = cfg.get("rest") == "taskbar"; self._theme = str(cfg.get("bubble", "clear")).lower()
        self._logo = bool(cfg.get("bubble_logo"))                              # logo shots: the words sit tight against the glare lines
        fam = str(cfg.get("bubble_font") or "Century Gothic")                 # Bubbl's lettering (the logo's); "bubble_font" in the settings file changes it
        if fam != self._font.family():
            self._font = QFont(fam); self._font.setPointSizeF(11.0 * self.k); self._font.setWeight(QFont.Weight.Bold if "Rounded" in fam else QFont.Weight.DemiBold)
        self._linked = cfg.get("ai", True) and (bool(cfg.get("brain_url")) or cfg.get("key_ok") is True)
        if not self.alive: self.alive = True; self.wake()
        elif not calm or not self.docked: self.wake()
        else: self._run(250)   # resting in the taskbar: just keep the heartbeat

    def level(self, v):
        """How loud the microphone is right now, 0..1. Drives the fizz and the waveform."""
        self._lv = max(0.0, min(1.0, float(v)))
        if self.isVisible() and not self.docked: self._run(12)

    def pin(self, pt):
        """Park the bubble at a point on screen (None sends it home)."""
        if pt == self._pin: return
        self._pin = pt
        if self.isVisible(): self._place(); self._ring = max(self._ring, 0.6); self._s = [0.0, 30.0]; self._sv = [0.0, 0.0]; self._st = time.monotonic(); self._run(12)   # it lands with a little bounce

    def dismiss(self):
        self._pin = None; self._text = ""; self._trav = None; self.bridging = False; self.alive = False; self.docked = False; self.timer.stop(); self.hide()

    def set_traveller(self, pos, radius):
        """Where the pointer bubble is right now (global logical point), or None when there is none."""
        self._trav = (pos, radius) if pos is not None else None
        if not self.isVisible(): self.bridging = False; return
        self._run(12)
        if pos is None: self.bridging = False; return
        sock = self.socket_global()
        if math.hypot(pos.x() - sock.x(), pos.y() - sock.y()) < 150: self.repaint()   # near: redraw now so the two windows agree
        else: self.bridging = False

    def socket_global(self):
        """The spot the pointer bubble leaves from and returns to: the right-hand end of the bubble."""
        if not self.isVisible(): return None
        if self._w <= self.R * 2 + 3: return QPointF(self.x() + self._c.x(), self.y() + self._c.y())
        left, top = self._box(self._w, max(self._h, self.R * 2), self.R, self._c)
        return QPointF(self.x() + left + self._w - self.R, self.y() + top + max(self._h, self.R * 2) - self.R)

    ROWS, LEAD, PER_LINE = 4, 3.2, 2.3       # lines on show, seconds before a long reply starts to move, seconds a line

    def _heard_on(self):
        """Is the heard line showing? With a reply under it, while the reply shows; on its own, for a few seconds."""
        if not self._heard: return False
        if getattr(self, "_heard_replied", False) and not self._text: return False      # the reply came: the words alone are done
        age = time.monotonic() - self._heard_at
        return age < 60.0 and (bool(self._text) or self._state in ("voice", "hearing", "thinking", "working") or age < 8.0)   # on its own (heard), 8 s: the same as it is painted, so no empty card is left

    def _hfont(self, live=False):
        f = QFont(self._font); f.setPointSizeF(max(6.0, self._font.pointSizeF() - 1.0)); f.setWeight(QFont.Weight.Normal)
        f.setItalic(bool(live)); return f                  # the live guess in italics; the words it settled on, upright

    def _heard_rows(self, max_w):
        """The heard words in at most two lines that fit (the start is dropped while it runs on: the newest words matter)."""
        if not self._heard_on(): return []
        fm = QFontMetrics(self._hfont()); words = self._heard.split(); lines, cur = [], ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        if len(lines) > 2: lines = [fm.elidedText(" ".join(lines[:-1]), Qt.TextElideMode.ElideLeft, int(max_w)), lines[-1]]
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]

    def _heard_h(self, rows):
        return len(rows) * QFontMetrics(self._hfont()).lineSpacing() + (6.0 * self.k if rows else 0.0)

    def _wrap(self, text, max_w=680, max_lines=4):
        """Break text into lines that fit. The last line is cut with an ellipsis if there is still more."""
        fm = QFontMetrics(self._font); lines, cur = [], ""
        for word in text.split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        if len(lines) > max_lines: lines = lines[:max_lines - 1] + [fm.elidedText(" ".join(lines[max_lines - 1:]), Qt.TextElideMode.ElideRight, max_w)]
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, max_w) for l in lines]

    # ---- a picture or video Bubbl made, shown inside the bubble itself (it grows round it), with small icon actions under it
    MEDIA_W, MEDIA_H, MPAD, CAP, ICON, TALL = 380.0, 290.0, 12.0, 40.0, 30.0, 600     # TALL is per bubble once sized (self.TALL)
    MEDIA_ACTS = (("save", "Save a copy"), ("copy", "Copy"), ("window", "Open in a window"), ("ref", "Use as a reference"), ("close", "Close"))

    def _media_size(self):
        """(picture width, picture height) inside the bubble, keeping the picture's shape."""
        m = self._media; img = m.get("img") if m else None
        a = (img.width() / max(1.0, float(img.height()))) if img is not None and not img.isNull() else 16 / 9.0
        pw, ph = (self.MEDIA_W, self.MEDIA_W / a) if a >= self.MEDIA_W / self.MEDIA_H else (self.MEDIA_H * a, self.MEDIA_H)
        return max(220.0, pw), max(124.0, ph)

    def _grow(self, on):
        """The window is taller while a picture is in the bubble, so the bubble can grow upward round it."""
        want = self.TALL if on else self.H0
        if self.H != want: self.H = want; self.setFixedSize(self.W, self.H); self._place()

    def show_media(self, kind, path="", prompt="", note=""):
        """kind: "picture" or "video" (a finished one), "busy" (being made: a soft shimmer and the seconds), "clear"."""
        if kind == "clear": self._media_clear(); return True
        old = getattr(self, "_media", None) or (getattr(self, "_media_last", None) if kind == "busy" else None) or {}
        if kind == "busy":
            img = old.get("img")                                                 # changing a picture: the old one waits, dimmed, under the shimmer
            m = {"kind": "busy", "what": note or "Making the picture", "img": img, "path": old.get("path", ""), "prompt": prompt or old.get("prompt", ""),
                 "t0": old.get("t0") if old.get("kind") == "busy" else time.monotonic(), "for": old.get("for") or ("video" if "video" in (note or "").lower() else "picture")}
        elif kind == "picture":
            img = QImage(path)
            if img.isNull(): return False
            m = {"kind": "picture", "path": path, "img": img, "prompt": prompt, "note": note}
        elif kind == "video":
            m = {"kind": "video", "path": path, "img": old.get("img"), "prompt": prompt, "note": note or "Plays on a loop, without sound"}
            try:
                from PyQt6.QtMultimedia import QMediaPlayer, QVideoSink
                if getattr(self, "_vplayer", None) is None:
                    self._vplayer = QMediaPlayer(self); self._vsink = QVideoSink(self); self._vplayer.setVideoSink(self._vsink)       # no audio output: muted
                    self._vsink.videoFrameChanged.connect(self._on_frame); self._vplayer.setLoops(QMediaPlayer.Loops.Infinite)
                self._vplayer.setSource(QUrl.fromLocalFile(path)); self._vplayer.play()
            except Exception as e: log_msg(f"bubble video: {e}")
        else: return False
        if kind != "video" and getattr(self, "_vplayer", None) is not None: self._vplayer.stop()
        self._media = m; self._mhover = -1; self.setMouseTracking(True); self._grow(True)
        self._text = ""; self._shown_text = ""; self._until = 0.0; self.alive = True; self._idle_since = None; self.wake(); self._run(16)
        return True

    def _on_frame(self, frame):
        m = getattr(self, "_media", None)
        if not m or m.get("kind") != "video": return
        img = frame.toImage()
        if not img.isNull(): m["img"] = img; self.update()

    def _media_clear(self):
        if getattr(self, "_vplayer", None) is not None: self._vplayer.stop()
        if getattr(self, "_media", None) and self._media.get("kind") != "busy": self._media_last = dict(self._media, t0=None, kind="picture")   # an edit can show it dimmed while the new one is made
        self._media = None; self._mhits = []; self._run(12)              # it shrinks back; the window follows once it is small (see _tick)

    def _media_act(self, act):
        m = self._media or {}; path = m.get("path", ""); owner = self.owner
        if act == "close": self._media_clear(); return
        if not path or not os.path.exists(path): return
        if act == "save":
            ext = os.path.splitext(path)[1]
            f, _ = QFileDialog.getSaveFileName(None, "Save a copy", os.path.join(os.path.expanduser("~"), "Videos" if ext == ".mp4" else "Pictures", os.path.basename(path)), f"*{ext}")
            if f:
                import shutil
                try: shutil.copyfile(path, f)
                except OSError as e: log_msg(f"save copy: {e}")
        elif act == "copy":
            if m.get("kind") == "video" or path.endswith(".mp4"):
                md = QMimeData(); md.setUrls([QUrl.fromLocalFile(path)]); QApplication.clipboard().setMimeData(md)
            else: QApplication.clipboard().setImage(QImage(path))
        elif act == "window":
            if path.endswith(".mp4"): owner.video.show_video(path, m.get("prompt", ""))
            else: owner.picture.show_result(path, m.get("prompt", ""), ""); owner.picture.open_panel(activate=True)
        elif act == "ref" and not path.endswith(".mp4"):
            owner.picture.open_panel(ref=path, activate=True)

    def _paint_glyph(self, p, act, c, col):
        """Small drawn icons (no lettering): a tray with an arrow, two sheets, a window with an arrow, a framed picture, an X."""
        x, y = c.x(), c.y(); pen = QPen(col, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        if act == "save":
            p.drawLine(QPointF(x, y - 6), QPointF(x, y + 2)); p.drawPolyline(QPolygonF([QPointF(x - 3.5, y - 1.5), QPointF(x, y + 2), QPointF(x + 3.5, y - 1.5)]))
            p.drawPolyline(QPolygonF([QPointF(x - 6, y + 2), QPointF(x - 6, y + 6), QPointF(x + 6, y + 6), QPointF(x + 6, y + 2)]))
        elif act == "copy":
            p.drawRoundedRect(QRectF(x - 6, y - 4, 9, 10), 2, 2); p.drawPolyline(QPolygonF([QPointF(x - 3, y - 4), QPointF(x - 3, y - 7), QPointF(x + 6, y - 7), QPointF(x + 6, y + 3), QPointF(x + 3, y + 3)]))
        elif act == "window":
            p.drawRoundedRect(QRectF(x - 6.5, y - 5.5, 13, 11), 2, 2); p.drawLine(QPointF(x - 6.5, y - 2.5), QPointF(x + 6.5, y - 2.5))
            p.drawLine(QPointF(x - 1.5, y + 3), QPointF(x + 3, y - 0.5)); p.drawPolyline(QPolygonF([QPointF(x, y - 0.5), QPointF(x + 3, y - 0.5), QPointF(x + 3, y + 2.5)]))
        elif act == "ref":
            p.drawRoundedRect(QRectF(x - 6.5, y - 5, 13, 10), 2, 2); p.drawPolyline(QPolygonF([QPointF(x - 5, y + 3.5), QPointF(x - 1.5, y - 0.5), QPointF(x + 1, y + 2), QPointF(x + 2.5, y + 0.5), QPointF(x + 5, y + 3.5)]))
            p.drawEllipse(QPointF(x + 2.8, y - 2.4), 1.2, 1.2)
        elif act == "close":
            p.drawLine(QPointF(x - 4.5, y - 4.5), QPointF(x + 4.5, y + 4.5)); p.drawLine(QPointF(x + 4.5, y - 4.5), QPointF(x - 4.5, y + 4.5))

    def _paint_media(self, p, left, top, w, h, R):
        m = self._media; P = self.MPAD; now = time.monotonic()
        fade = max(0.0, min(1.0, (w - R * 2 - 30) / 120.0)); p.setOpacity(fade)
        area = QRectF(left + P, top + P, w - 2 * P, max(10.0, h - 2 * P - 6 - self.CAP - self.ICON))
        frame = QPainterPath(); frame.addRoundedRect(area, 14, 14)
        img = m.get("img"); p.save(); p.setClipPath(frame); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if img is not None and not img.isNull():
            sc = min(area.width() / img.width(), area.height() / img.height()); dw, dh = img.width() * sc, img.height() * sc
            p.setOpacity(fade * (0.35 if m["kind"] == "busy" else 1.0)); p.drawImage(QRectF(area.center().x() - dw / 2, area.center().y() - dh / 2, dw, dh), img); p.setOpacity(fade)
        if m["kind"] == "busy":
            # Being made: a soft glassy wash with a light that sweeps across it, and the seconds so far.
            p.fillRect(area, QColor(255, 255, 255, 14)); u = (now * 0.45) % 1.0; bx = area.left() - area.width() * 0.6 + u * area.width() * 2.2
            g = QLinearGradient(QPointF(bx, area.top()), QPointF(bx + area.width() * 0.6, area.bottom()))
            g.setColorAt(0, QColor(255, 255, 255, 0)); g.setColorAt(0.5, QColor(190, 235, 255, 46)); g.setColorAt(1, QColor(255, 255, 255, 0)); p.fillRect(area, QBrush(g))
            f = QFont(self._font); f.setPointSizeF(10.5); p.setFont(f); p.setPen(QColor(INK_TEXT))
            shadow_text(p, area, Qt.AlignmentFlag.AlignCenter, f"{m.get('what', 'Making it')}, {int(now - m['t0'])} s", 0.9)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 40), 1.0)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(frame)
        # caption: the request, and a quiet line under it
        f1 = QFont(self._font); f1.setPointSizeF(10.0); f2 = QFont("Segoe UI"); f2.setPointSizeF(8.5); fm1 = QFontMetrics(f1)
        cy = area.bottom() + 6; txt = (m.get("prompt") or "").strip(); txt = txt[:1].upper() + txt[1:]
        p.setFont(f1); p.setPen(QColor(INK_TEXT)); shadow_text(p, QRectF(area.left() + 2, cy, area.width() - 4, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fm1.elidedText(txt, Qt.TextElideMode.ElideRight, int(area.width() - 4)), 0.8)
        sub = m.get("note", "") if m["kind"] != "busy" else "You can keep working. It shows here when it's ready."
        p.setFont(f2); p.setPen(QColor(160, 172, 190)); p.drawText(QRectF(area.left() + 2, cy + 19, area.width() - 4, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, QFontMetrics(f2).elidedText(sub, Qt.TextElideMode.ElideRight, int(area.width() - 4)))
        # icon row, centred under the caption
        acts = [a for a in self.MEDIA_ACTS if (m["kind"] != "busy" or a[0] == "close") and not (a[0] == "ref" and str(m.get("path", "")).endswith(".mp4"))]
        gap = 8.0; d = self.ICON; total = len(acts) * d + (len(acts) - 1) * gap; x0 = left + w / 2 - total / 2; iy = top + h - P - d; self._mhits = []
        for i, (act, tip) in enumerate(acts):
            r = QRectF(x0 + i * (d + gap), iy, d, d); hov = (i == getattr(self, "_mhover", -1))
            p.setPen(QPen(QColor(255, 255, 255, 70 if hov else 38), 1.0)); p.setBrush(QColor(255, 255, 255, 46 if hov else 18)); p.drawEllipse(r)
            self._paint_glyph(p, act, r.center(), QColor(238, 243, 249, 255 if hov else 220)); self._mhits.append((r, act, tip if m["kind"] != "busy" else "Hide (it keeps going)"))
        p.setOpacity(1.0)

    def _media_hit(self, pos):
        for i, (r, act, tip) in enumerate(getattr(self, "_mhits", []) or []):
            if r.adjusted(-3, -3, 3, 3).contains(QPointF(pos)): return i
        return -1

    # ---- read-along: a sentence Bubbl asked for fills in word by word as it is heard, with what was heard under it
    READ_W = 560.0
    READ_COL = {"said": (238, 243, 249, 255), "todo": (238, 243, 249, 95), "missed": (255, 184, 107, 255), "ok": (176, 188, 206, 255), "off": (255, 184, 107, 255)}

    def show_read(self, msg):
        if msg is None or msg.get("clear"):
            if getattr(self, "_read", None): self._read = None; self._run(12)
            self._skip_pill(False); return
        self._read = {"title": msg.get("title") or "Say this:", "words": msg.get("words") or [], "heard": msg.get("heard") or [], "final": bool(msg.get("final")),
                      "note": msg.get("note") or "", "listening": bool(msg.get("listening")), "t": time.monotonic(),
                      "mic": str(msg.get("mic") or "")[:80], "skip": bool(msg.get("skip")), "free": bool(msg.get("free"))}
        self._read_layout(); self._text = ""; self._shown_text = ""; self._until = 0.0; self.alive = True; self._idle_since = None; self.wake(); self._run(16)

    def _skip_pill(self, on, at=None):
        """The Skip setup button on the setup card: a small window of its own, so it can take a click."""
        pill = getattr(self, "_skip", None)
        if not on:
            if pill is not None: pill.hide()
            return
        if pill is None:
            pill = self._skip = SkipPill(lambda: (ff_save({"ui_request": {"text": "skip setup", "t": time.time()}}), self._skip_pill(False)))
        if at is not None and pill.pos() != at: pill.move(at)
        if not pill.isVisible(): pill.show(); pill.raise_()

    def _read_fonts(self):
        big = QFont(self._font); big.setPointSizeF(12.5 * self.k); small = QFont("Segoe UI"); small.setPointSizeF(9.0 * self.k); return big, small

    def _flow(self, words, fm, max_w, lead=0.0):
        """Lay words out in lines: [(x, line, word, state)] and the widest line."""
        out, x, line, widest, sp = [], lead, 0, 0.0, fm.horizontalAdvance(" ")
        for w, st in words:
            ww = fm.horizontalAdvance(w)
            if x > lead and x + ww > max_w: widest = max(widest, x - sp); x = 0.0; line += 1
            out.append((x, line, w, st)); x += ww + sp
        return out, max(widest, x - sp), line + 1

    def _read_layout(self):
        r = self._read; big, small = self._read_fonts(); fb, fs = QFontMetrics(big), QFontMetrics(small)
        lab = fs.horizontalAdvance("Heard:  ")
        r["tw"], tw_w, tl = self._flow(r["words"], fb, self.READ_W)
        hwords = r["heard"] or [["...", "ok"]] if (r["listening"] and not r["heard"]) else r["heard"]
        r["hw"], hw_w, hl = self._flow(hwords, fs, self.READ_W, lead=lab)
        hl = 0 if r["free"] else min(hl, 3); r["hl"] = hl; r["tl"] = tl
        if r["free"]: hw_w = 0.0
        ml = fs.lineSpacing() + 2 if r["mic"] else 0                    # which microphone it is listening on, under the title
        r["w"] = max(260.0, min(self.READ_W, max(tw_w, hw_w, fs.horizontalAdvance(r["title"]) + 90 + (110 if r["skip"] else 0), fs.horizontalAdvance(r["mic"]) + 8 if r["mic"] else 0,
                                                 fs.horizontalAdvance(r["note"]) if r["note"] else 0))) + 52
        r["h"] = 12 + fs.lineSpacing() + 4 + ml + tl * fb.lineSpacing() + 8 + hl * fs.lineSpacing() + ((fs.lineSpacing() + 2) if r["note"] else 0) + 14
        self._grow(r["h"] > 200)

    def _paint_read(self, p, left, top, w, h, R):
        r = self._read; big, small = self._read_fonts(); fb, fs = QFontMetrics(big), QFontMetrics(small); now = time.monotonic()
        fade = max(0.0, min(1.0, (w - R * 2 - 30) / 120.0)); p.setOpacity(fade); x0 = left + 30; y = top + 12    # clear of the glint in the corner
        p.setFont(small); p.setPen(QColor(141, 155, 176)); p.drawText(QRectF(x0, y, w - 40, fs.lineSpacing()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, r["title"])
        if r["listening"] and not r["final"]:
            # listening: a soft pulse and the word, so it is plain it is taking the words in
            tx = x0 + fs.horizontalAdvance(r["title"]) + 12; k = 0.5 + 0.5 * math.sin(now * 6.0)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(127, 211, 247, int(120 + 135 * k))); p.drawEllipse(QPointF(tx + 4, y + fs.lineSpacing() / 2), 3.2 + 1.2 * k, 3.2 + 1.2 * k)
            p.setPen(QColor(127, 211, 247)); p.drawText(QRectF(tx + 14, y, 120, fs.lineSpacing()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "listening")
        if r["skip"]:
            gp = self.mapToGlobal(QPoint(int(left + w - 20 - SkipPill.W), int(y - 4)))
            self._skip_pill(fade > 0.6, gp)
        y += fs.lineSpacing() + 4
        if r["mic"]:
            p.setFont(small); p.setPen(QColor(141, 155, 176, 200))
            p.drawText(QRectF(x0, y, w - 50, fs.lineSpacing()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fs.elidedText(r["mic"], Qt.TextElideMode.ElideRight, int(w - 50)))
            y += fs.lineSpacing() + 2
        p.setFont(big); ls = fb.lineSpacing()
        for x, line, word, st in r["tw"]:
            c = self.READ_COL.get(st, self.READ_COL["todo"]); rect = QRectF(x0 + x, y + line * ls, fb.horizontalAdvance(word) + 2, ls)
            p.setPen(QColor(*c)); p.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, word)
            if st == "missed":
                pen = QPen(QColor(255, 184, 107, 200), 1.4, Qt.PenStyle.DotLine); p.setPen(pen); p.drawLine(QPointF(rect.left(), rect.bottom() - 3), QPointF(rect.left() + fb.horizontalAdvance(word), rect.bottom() - 3))
        y += r["tl"] * ls + 8; p.setFont(small); hs = fs.lineSpacing()
        if not r["free"]: p.setPen(QColor(141, 155, 176)); p.drawText(QRectF(x0, y, 60, hs), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Heard:")
        hw = [] if r["free"] else (r["heard"] or ([["...", "ok"]] if r["listening"] else [["nothing yet", "ok"]]))
        for x, line, word, st in self._flow(hw, fs, self.READ_W, lead=fs.horizontalAdvance("Heard:  "))[0]:
            if line >= 3: break
            p.setPen(QColor(*self.READ_COL.get(st, self.READ_COL["ok"]))); p.drawText(QRectF(x0 + x, y + line * hs, fs.horizontalAdvance(word) + 2, hs), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, word)
        y += r["hl"] * hs
        if r["note"]:
            good = r["note"].startswith("Got every")
            p.setPen(QColor(139, 224, 164) if good else QColor(141, 155, 176)); p.drawText(QRectF(x0, y + 2, w - 50, hs), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, fs.elidedText(r["note"], Qt.TextElideMode.ElideRight, int(w - 50)))
        p.setOpacity(1.0)

    SHORT_WORDS = ("Paused", "Muted", "Listening", "Sleeping")
    # The coin, inside the bubble: clouds in (0.4 s), the toss (1.43 s), the face held (0.6 s), clouds out (0.4 s), the word.
    COIN_TOSS_AT = 0.3
    COIN_END = 0.3 + 1.43 + 0.6 + 0.4

    def _paint_coin(self, p, body, cn, c, R, now):
        """The coin inside the glass, its rim a few pixels in from the skin; the milk clouds over it going in and out."""
        seq = now - self._coin_seq[0]
        p.save(); p.setClipPath(body); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if seq >= self.COIN_TOSS_AT - 0.1:
            d = R * 2 - max(4.0, R * 0.16)                                 # the coin's rim just inside the skin
            img = cn.frame_at(max(cn.t0, now)) if now >= cn.t0 else cn.frame_at(cn.t0)
            if img is not None and not img.isNull():
                box = d / cn.clip[3]; p.drawImage(QRectF(c.x() - box / 2, c.y() - box / 2, box, box), img)
            else:                                                           # no frames: the drawn coin
                cn.size = d; cn.paint(p, QPointF(c.x(), c.y() + cn.at(now)[3]), max(now, cn.t0), start_d=None, shadow=False)
        milk = 0.0                                                          # the clouds: in over the words, out over the face
        if seq < 0.42: milk = math.sin(min(1.0, seq / 0.42) * math.pi) ** 0.8
        elif seq > self.COIN_END - 0.42: milk = math.sin(min(1.0, (seq - (self.COIN_END - 0.42)) / 0.42) * math.pi) ** 0.8
        if milk > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            veil = QRadialGradient(QPointF(c.x(), c.y()), R * 1.05); veil.setColorAt(0, QColor(205, 214, 232, int(80 * milk))); veil.setColorAt(0.7, QColor(190, 200, 222, int(160 * milk))); veil.setColorAt(1, QColor(150, 162, 190, int(200 * milk)))
            p.setBrush(QBrush(veil)); p.drawPath(body)
            for k in range(6):
                ang = k * 1.047 + now * (5.0 if k % 2 else -4.0) + milk * 2.4; rr = R * (0.62 - 0.34 * milk); bx, by = c.x() + rr * math.cos(ang), c.y() + rr * math.sin(ang); br = R * 0.42
                g = QRadialGradient(bx, by, br); g.setColorAt(0, QColor(240, 244, 252, int(160 * milk))); g.setColorAt(1, QColor(214, 222, 240, 0)); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(bx, by), br, br)
        p.restore()

    def coin(self, result, finish="silver", sound=False):
        """Toss the coin (mag/coin.py) in the bubble's spot. The result is Bubbl's, decided before; the reply comes from it
        as the coin lands. Paused, muted or the microphone off: nothing happens."""
        self._hold_state(time.monotonic())
        if self.resolved() in ("mic_off", "muted", "paused"):
            return False
        from mag import coin as _coin
        self._text = ""; self._shown_text = ""; self._all = []; self._lines = [""]; self._heard = ""
        now = time.monotonic()
        self._coin_seq = (now, "Heads." if str(result).lower().startswith("h") else "Tails.")
        self._coin = _coin.Toss(result, finish, self.R * 2 * 1.45, sound_dir=os.path.join(ff_dir(), "sounds") if sound else None, now=now + self.COIN_TOSS_AT)
        self._icon = None; self._grow(True); self.wake(); self._run(16)
        return True

    def awake(self, left, total=300.0):
        """Awake for `left` seconds more (a thin ring that empties), or asleep (0): "Sleeping", then a dim bubble with a z.
        Waking from sleep shows a short "Listening"."""
        now = time.monotonic(); was_asleep = getattr(self, "_asleep", False); was_awake = getattr(self, "_awake_end", 0.0) > now
        if left > 0:
            self._awake_end = now + left; self._awake_total = max(left, total); self._asleep = False
            if was_asleep and not getattr(self, "_mark", None): self.set("Listening", "happy", 6.0)
        else:
            self._awake_end = 0.0
            if was_awake and not getattr(self, "_mark", None): self.set("Sleeping", "idle", 6.0)
            self._asleep = True; self._asleep_t0 = now + (0.75 if was_awake else 0.0)
        if self.isVisible() and not self.docked: self._run(40)

    def _paint_awake(self, p, x, y, R, now):
        """On the small bubble: awake, a thin ring that empties as the awake time runs out; asleep, dimmer, with a small z."""
        end = getattr(self, "_awake_end", 0.0); st = self.resolved(now)
        if st == "hearing":
            lv = min(1.0, self._lvs * 1.8); rr = R * 1.0 + max(2.0, R * 0.08) + R * 0.06 * lv        # hearing you: a blue ring that pulses with the voice
            p.save(); p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(125, 211, 252, int(120 + 120 * lv)), max(1.6, R * 0.07)))
            p.drawEllipse(QPointF(x, y), rr, rr); p.restore()
        elif end > now:
            frac = max(0.0, min(1.0, (end - now) / max(1.0, getattr(self, "_awake_total", 300.0))))
            p.save(); p.setBrush(Qt.BrushStyle.NoBrush); rr = R * 1.0 + max(2.0, R * 0.08)
            p.setPen(QPen(QColor(125, 211, 252, 55), max(1.6, R * 0.07))); p.drawEllipse(QPointF(x, y), rr, rr)             # the track
            p.setPen(QPen(QColor(125, 211, 252, 210), max(1.6, R * 0.07), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(x - rr, y - rr, rr * 2, rr * 2), 90 * 16, int(-360 * 16 * frac))                           # what is left, from the top
            p.restore()
        elif getattr(self, "_asleep", False) and now >= getattr(self, "_asleep_t0", 0.0):
            k = min(1.0, (now - getattr(self, "_asleep_t0", now)) / 0.3)
            p.save(); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(8, 12, 20, int(95 * k))); p.drawEllipse(QPointF(x, y), R * 0.98, R * 0.98)
            f = QFont("Segoe UI"); f.setBold(True); f.setPointSizeF(max(6.5, R * 0.42)); p.setFont(f)
            p.setPen(QColor(214, 222, 234, int(220 * k))); p.drawText(QRectF(x + R * 0.12, y - R * 0.82, R * 0.7, R * 0.7), Qt.AlignmentFlag.AlignCenter, "z")
            p.restore()

    def hearing_paused(self):
        """Paused or muted, still listening for "come back", and sound is coming in right now."""
        return bool(getattr(self, "_mark", None)) and getattr(self, "_mark_live", False) and self._lvs > 0.04

    def _paint_mark(self, p, x, y, R, now=None):
        """The sign on the small bubble: two pause bars (paused), or a microphone crossed out in red (muted). While it still
        hears (for "come back"), the sign breathes slowly, and sound coming in shows as a thin ring that moves with the
        voice and a soft ripple. With the microphone truly off, the sign is still: nothing is heard."""
        now = time.monotonic() if now is None else now; live = getattr(self, "_mark_live", False)
        p.save(); s = R * 0.95
        tone = QColor(255, 190, 110) if self._mark == "paused" else QColor(232, 238, 246)
        hear = self.hearing_paused()
        if hear:
            lv = min(1.0, self._lvs * 1.8); rr = R * (0.78 + 0.16 * lv)
            ring = QColor(tone); ring.setAlpha(int(70 + 150 * lv)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(ring, max(1.4, R * 0.07))); p.drawEllipse(QPointF(x, y), rr, rr)
            if not getattr(self, "_lean", False):
                u = (now % 1.1) / 1.1; rip = QColor(tone); rip.setAlpha(int(110 * (1 - u) * lv))      # a soft ripple going out (an effect: dropped under load)
                p.setPen(QPen(rip, max(1.0, R * 0.045))); p.drawEllipse(QPointF(x, y), R * (0.8 + 0.3 * u), R * (0.8 + 0.3 * u))
        if live and not getattr(self, "_lean", False):
            b = 0.5 + 0.5 * math.sin(now * 2 * math.pi / 2.8)                  # a slow breath, about every 3 s: still here, still paused
            p.setOpacity(p.opacity() * (0.72 + 0.28 * b)); p.translate(x, y); k = 0.96 + 0.06 * b; p.scale(k, k); p.translate(-x, -y)
        if self._mark == "paused":
            bw, bh, gap = s * 0.2, s * 0.62, s * 0.16; p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 190, 110, 240))
            for dx in (-gap / 2 - bw, gap / 2):
                p.drawRoundedRect(QRectF(x + dx, y - bh / 2, bw, bh), bw * 0.35, bw * 0.35)
        else:
            mic_glyph(p, x - s / 2, y - s / 2, s, QColor(232, 238, 246, 235))
            k2 = s * 0.46; pen = QPen(QColor(*INK, 255), max(4.0, s * 0.2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap); p.setPen(pen)
            p.drawLine(QPointF(x - k2, y - k2), QPointF(x + k2, y + k2))          # thick enough to read on the smallest bubble too
            p.setPen(QPen(QColor(255, 110, 120, 255), max(2.4, s * 0.1), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(x - k2, y - k2), QPointF(x + k2, y + k2))
        p.restore()

    def show_tag(self, text, ttl=7.0):
        """A small quiet tag under the bubble: what the last AI request used ("1,240 tokens, about 0.4 cents")."""
        self._tag = (str(text)[:80], time.monotonic() + max(2.0, min(30.0, float(ttl)))) if text else None
        if self.isVisible(): self._run(40)

    def _paint_tag(self, p, c, top, h, R):
        tag = getattr(self, "_tag", None)
        if not tag: return
        now = time.monotonic()
        if now > tag[1]: self._tag = None; return
        k = self.k; a = min(1.0, (tag[1] - now) / 1.2); f = QFont("Segoe UI"); f.setPointSizeF(8.0 * k); fm = QFontMetrics(f); tw = fm.horizontalAdvance(tag[0]) + 18 * k; th = max(18.0 * k, fm.height() + 4)
        lo, hi = self._vis; x = max(lo + 6, min(hi - 6 - tw, c.x() - tw / 2)); y = top + max(h, R * 2) + 8 * k
        if y + th + 2 > self.height(): y = top - th - 8 * k     # no room under it: above it
        p.setOpacity(a * 0.92); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(16, 22, 32, 200)); p.drawRoundedRect(QRectF(x, y, tw, th), th / 2, th / 2)
        p.setFont(f); p.setPen(QColor(176, 188, 206)); p.drawText(QRectF(x, y, tw, th), Qt.AlignmentFlag.AlignCenter, tag[0]); p.setOpacity(1.0)

    def _target_w(self):
        if getattr(self, "_read", None) and not getattr(self, "_media", None): return min(self.W - 60.0, self._vis[1] - self._vis[0] - 16.0, self._read["w"])
        if getattr(self, "_media", None): return min(self.W - 60.0, self._vis[1] - self._vis[0] - 16.0, self._media_size()[0] + 2 * self.MPAD)
        hr = self._heard_rows(self._room() - 22.0 * self.k)
        if not self._text and not hr: return self.R * 2
        fm = QFontMetrics(self._font); room = self._vis[1] - self._vis[0] - 16.0        # what is actually on screen, not the whole window
        widest = max([fm.horizontalAdvance(l) for l in (getattr(self, "_all", None) or self._lines)] + [0])
        hw = max([QFontMetrics(self._hfont()).horizontalAdvance(l) for l in hr] + [0]) + (22.0 * self.k if hr else 0.0)   # and the microphone in front of the heard words
        if hr and not self._text and self._state in ("working", "thinking"): hw += 34.0 * self.k                    # and the working dots after them
        return min(self.W - 60.0, room, max(widest, hw) + (90.0 if self._icon else 46.0 if getattr(self, "_logo", False) else 78.0) * self.k)

    def _target_h(self):
        if getattr(self, "_read", None) and not getattr(self, "_media", None): return self._read["h"]
        if getattr(self, "_media", None): return self._media_size()[1] + 2 * self.MPAD + 6 + self.CAP + self.ICON
        hr = self._heard_rows(self._room() - 22.0 * self.k)
        if not hr and (not self._text or len(self._lines) < 2): return self.R * 2
        body = (len(self._lines) * QFontMetrics(self._font).lineSpacing()) if self._text else 0.0
        return max(self.R * 2, body + self._heard_h(hr) + 22.0 * self.k)

    def resolved(self, now=None):
        """The one state shown now (mag/states.py): paused and muted from the settings file itself, the rest from here."""
        now = time.monotonic() if now is None else now; f = getattr(self, "_flags", {})
        return states.resolve(mic_off=bool(f.get("mute_off")), muted=bool(f.get("muted")), paused=bool(f.get("paused")),
                              working=self._state in ("working", "thinking") and not self._text, answer=bool(self._text),
                              hearing=self._state in ("voice", "sound", "hearing"), awake=getattr(self, "_awake_end", 0.0) > now,
                              asleep=bool(getattr(self, "_asleep", False)))

    def _hold_state(self, now):
        """Keep the sign of paused, muted or microphone-off up, whatever else was asked for (it never flickers away)."""
        if now - getattr(self, "_flags_at", 0.0) > 0.3:
            cfg = ff_load(); self._flags = {"paused": bool(cfg.get("paused")), "muted": bool(cfg.get("muted")), "mute_off": bool(cfg.get("mute_off")),
                                            "effects": cfg.get("effects", True) is not False}
            self._flags_at = now
        st = self.resolved(now)
        if st in ("mic_off", "muted", "paused"):
            want = "paused" if st == "paused" else "muted"
            if getattr(self, "_mark", None) != want or self._state != "muted":
                self._mark = want; self._state = "muted"; self._heard = ""; self._mark_t0 = getattr(self, "_mark_t0", now)
                if not getattr(self, "_text_until", 0.0): self._text = ""; self._shown_text = ""; self._all = []; self._lines = [""]
            self._mark_live = st != "mic_off"; self._until = 0.0                # never hidden while it holds
        # Effects come last: busy (a request running) or slow to paint, the moods, fizz, ripples and breathing are dropped.
        # The words and the signs never are. (The user's call, 2026-12-19: recognition, text and actions first.)
        self._lean = (not self._flags.get("effects", True)) or self._state in ("working", "thinking") or getattr(self, "_paint_ms", 0.0) > 6.0
        return st

    def _tick(self):
        now = time.monotonic(); steps = max(0.25, min(6.0, (now - self._last) * 60.0)); self._last = now; ease = lambda r: 1 - (1 - r) ** steps
        self._hold_state(now)
        if self._until and now > self._until: self.dismiss(); return     # the steerer went away
        if getattr(self, "_text_until", 0.0) and now > self._text_until:
            self._text_until = 0.0; self._text = ""; self._shown_text = ""; self._all = []; self._lines = [""]     # paused or muted: back to the small bubble with its sign
        if self.docked: return
        if self._rest_taskbar and self._idle_since is not None and self._trav is None and now - self._idle_since > 4.0: self._want_pop = 0.0   # sink into the taskbar
        talking = self._state in ("voice", "hearing"); since = now - self._icon_t0
        showing = self._icon is not None and since > 0.14 and not talking        # the first moment is the milky cloud; then it goes dark
        media = getattr(self, "_media", None) or getattr(self, "_read", None)
        cn = getattr(self, "_coin", None)
        if cn is not None and now - self._coin_seq[0] >= self.COIN_END:
            word = self._coin_seq[1]; self._coin = None; cn = None
            self.set(word, "happy", 8.0)                                  # the clouds part on the word: always shown, frames or not
        if cn is not None:
            self._text = ""; self._heard = ""; self._dark += (1.0 - self._dark) * ease(0.3)          # inside the glass, dark like an icon
            self._w += (self.R * 2 - self._w) * ease(0.3); self._h += (self.R * 2 - self._h) * ease(0.3)
            self.timer.setInterval(33 if getattr(self, "_lean", False) else 16); self.update(); return  # an effect: fewer frames when busy
        if not media and self.H != self.H0 and self._h < self.R * 2 + 6 and self._w < self.R * 2 + 6: self._grow(False)    # back to its small window once it has shrunk
        words = bool(self._text) or self._heard_on()
        tw = self._target_w(); th = self._target_h(); td = 1.0 if (words or talking or showing or media) else (0.9 if self._theme == "dark" else 0.0)
        self._ib += ((1.0 if (self._icon is not None and not talking) else 0.0) - self._ib) * ease(0.22)
        self._lvs += (self._lv - self._lvs) * ease(0.4); self._lv *= 0.94 ** steps; self._vb += ((1.0 if talking else 0.0) - self._vb) * ease(0.25)
        self._pop += (self._want_pop - self._pop) * ease(0.16); self._w += (tw - self._w) * ease(0.2); self._h += (th - self._h) * ease(0.2); self._dark += (td - self._dark) * ease(0.18)
        if self._want_pop == 0.0 and self._pop < 0.03: self.docked = True; self.hide(); self.timer.start(250); return
        dt = min(0.05, now - self._st); self._st = now
        # Heavy liquid, with the VidShrink bubble's own numbers: a firm spring while it is held, a lazier one once let go.
        ks, cs = (80.0, 12.0) if self._drag is not None else (42.0, 7.0); R = self.R; lb = self._lobe
        tx = ty = 0.0; self._near = False
        if self._drag is None and not words and self._trav is None and self._pin is None and self._pop > 0.9:
            # No grabbing needed: it stretches out toward a nearby pointer, as far as it can without tearing.
            cur = QCursor.pos(); dx = cur.x() - (self.x() + self._c.x()); dy = cur.y() - (self.y() + self._c.y()); pd = math.hypot(dx, dy)
            if 1.0 < pd < R * 2.9:
                u = max(0.0, min(1.0, (pd - R * 2.0) / (R * 0.9))); reach = min(pd, R * 1.72) * (1.0 - u * u * (3 - 2 * u))
                tx, ty = dx / pd * reach, dy / pd * reach; self._near = True
        for _ in range(max(1, int(dt * 240))):
            h = 1.0 / 240.0
            for k in (0, 1):
                self._sv[k] += (-ks * self._s[k] - cs * self._sv[k]) * h; self._s[k] += self._sv[k] * h
            lb[2] += ((tx - lb[0]) * 42.0 - lb[2] * 7.0) * h; lb[3] += ((ty - lb[1]) * 42.0 - lb[3] * 7.0) * h; lb[0] += lb[2] * h; lb[1] += lb[3] * h
        out = math.hypot(lb[0], lb[1]); lb[4] += (R * max(0.0, min(0.6, (out / R - 0.15) * 0.42)) - lb[4]) * min(1.0, dt * 14.0)
        speed = math.hypot(self._sv[0], self._sv[1]) / R; hurry = max(0.0, min(1.0, (speed - 1.8) / 5.4)); hurry = hurry * hurry * (3 - 2 * hurry)
        self._haste += (hurry - self._haste) * min(1.0, dt * (9.0 if hurry > self._haste else 0.8))
        self._ring *= math.exp(-2.4 * dt)
        still = abs(self._s[0]) + abs(self._s[1]) < 0.25 and abs(self._sv[0]) + abs(self._sv[1]) < 3.0 and out < 0.4 and abs(lb[2]) + abs(lb[3]) < 2.0 and self._ring < 0.02 and not self._near
        if abs(self._s[0]) + abs(self._s[1]) < 0.25 and abs(self._sv[0]) + abs(self._sv[1]) < 3.0: self._s = [0.0, 0.0]; self._sv = [0.0, 0.0]
        settled = abs(self._want_pop - self._pop) < 0.004 and abs(tw - self._w) < 0.4 and abs(th - self._h) < 0.4 and abs(td - self._dark) < 0.01 and self._trav is None and self._kick is None and self._state not in ("hearing", "voice", "sound", "thinking", "working") and self._vb < 0.02 and still and self._drag is None and (self._icon is None or since > 1.0) and abs(self._ib - (1.0 if self._icon else 0.0)) < 0.02
        want = self._room()
        if self._text and getattr(self, "_wrap_w", want) != want:        # the room on screen changed after the words were laid out: lay them out again
            self._wrap_w = want; self._all = self._wrap(self._text, max_w=want, max_lines=400); self._lines = self._all[:self.ROWS]
        scrolling = bool(self._text) and len(getattr(self, "_all", ())) > self.ROWS
        if getattr(self, "_tag", None): settled = False                 # the tag fades out on its own
        if self._heard and not self._text and time.monotonic() - self._heard_at < 9.0: settled = False   # a heard line on its own fades away
        moving_media = bool(media) and (media.get("kind") in ("busy", "video") or bool(media.get("listening")))
        self.timer.setInterval(16 if (scrolling or moving_media) else (66 if getattr(self, "_lean", False) else 40) if settled else 12)    # the idle bubble only needs to breathe
        self.update()

    def paintEvent(self, event):
        _p0 = time.perf_counter()
        try:
            self._paint(event)
        finally:
            ms = (time.perf_counter() - _p0) * 1000.0; self._paint_ms = getattr(self, "_paint_ms", ms) * 0.9 + ms * 0.1     # how much painting costs, smoothed

    def _paint(self, event):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            now = time.monotonic(); mood = MOODS[self._state]; c = QPointF(self._c)
            cn = getattr(self, "_coin", None); coin_k = 0.0; coin_h = 0.0
            if cn is not None:
                seq = now - self._coin_seq[0]
                coin_k = min(1.0, seq / 0.3) if seq < self.COIN_END - 0.4 else max(0.0, (self.COIN_END - seq) / 0.4)
                coin_h = cn.at(now)[3] if seq >= self.COIN_TOSS_AT else 0.0
                c.setY(c.y() - coin_h)                                      # the skin follows the coin up and down
            phase = now * (0.22 if self._state in ("thinking", "working") else 0.05 * mood["speed"])       # at work, the rainbow runs round the edge; the edge itself stays still
            if self._kick is not None:
                u = (now - self._kick[0]) / 0.7
                if u >= 1: self._kick = None
                elif self._kick[1] == "happy": c.setY(c.y() - 26 * abs(math.sin(u * math.pi * 2)) * (1 - u))        # two little hops
                elif self._kick[1] == "sad": c.setX(c.x() + 9 * math.sin(u * math.pi * 7) * (1 - u))                # a shake of the head
                else: c.setY(c.y() + 7 * math.sin(u * math.pi))                                                     # a small bow as it backs off
            pop = self._pop * (1 + 0.22 * math.sin(min(1.0, self._pop) * math.pi)) if self._want_pop else self._pop   # overshoot on the way out
            lv = self._lvs; R0 = self.R * max(0.05, pop)
            sag = 1.0 - (0.10 if self._state == "sad" else 0.0); R = R0 * (1.0 + max(0.24 * self._vb, 0.20 * self._ib, 0.45 * coin_k) + (0.07 * lv if self._state == "sound" else 0.0)); w = max(self._w * pop, R * 2)
            c.setY(c.y() + (1 - min(1.0, self._pop)) * 70)   # it rises out of the taskbar and sinks back into it
            h = max(self._h * pop, R * 2); left, top = self._box(w, h, R, c)      # grows upward and inward, never off the screen
            self._card = QRectF(self.x() + left, self.y() + top, w, h)            # where it is drawn, on screen (the tests ask)
            lobes = []
            if w > R * 2 + 3:
                body = QPainterPath(); body.addRoundedRect(QRectF(left, top, w, h), R, R)
            else:
                ring = self._ring * math.sin(self._ring * 26.0); lb = self._lobe; sx, sy = self._s; lag = math.hypot(sx, sy); grip = QPointF(c)
                # Volume is shared, as in the VidShrink bubble: whatever the lobe holds, the body gives up.
                rg = R * max(0.0, min(0.62, (lag / R - 0.15) * (0.42 + 0.06 * self._haste))) if lag > 0.4 else 0.0
                R0 = max(R * 0.34, (max(0.0, R ** 3 - lb[4] ** 3 - rg ** 3)) ** (1.0 / 3.0))
                body = goo_path(R0, now * mood["speed"], mood["amp"], ring, self._ring); tr = QTransform()
                if lag > 0.4:
                    # Dragged: the body trails behind the pointer, a fat sausage on a slow pull.
                    e = min(0.6, lag / 70.0); ang = math.degrees(math.atan2(sy, sx)); c = QPointF(c.x() + sx * (0.5 if rg < 1.5 else 0.92), c.y() + sy * (0.5 if rg < 1.5 else 0.92))
                    tr.translate(c.x(), c.y() + R * (1 - sag)); tr.rotate(ang); tr.scale(1.0 + e * 0.5, 1.0 - 0.28 * e); tr.rotate(-ang)
                else: tr.translate(c.x(), c.y() + R * (1 - sag))
                tr.scale(1.0 + (1 - sag) * 0.6, sag); body = tr.map(body)
                pulled = []
                if rg >= 1.5: pulled.append((QPointF(grip), rg))                                   # the part you are holding
                if lb[4] > 1.2: pulled.append((QPointF(c.x() + lb[0], c.y() + lb[1]), lb[4]))     # or the part reaching for a nearby pointer
                if pulled:
                    # Pulled: body and lobe are drawn as one smooth shape with a broad neck, the way the VidShrink bubble is.
                    body = goo_blend(c, R0, pulled, now * mood["speed"], soft=0.95 - 0.25 * self._haste)
                    lobes = pulled
            self.bridging = False
            if self._trav is not None and self._trav[1] < 26:
                # While the pointer bubble is close it is still part of this one: draw them as a single blob with a neck.
                sock = QPointF(left + w - R, top + h - R) if w > R * 2 + 3 else QPointF(c); tp = QPointF(self._trav[0].x() - self.x(), self._trav[0].y() - self.y())
                m = metaball(sock, R, tp, min(16.0, self._trav[1]))
                if m == "inside": self.bridging = True
                elif m is not None: body = body.united(m); self.bridging = True
            tint = mood["tint"] or ((*BUBBLE_COLORS[self._theme], 0.7) if self._theme in BUBBLE_COLORS else None)   # a mood outranks the chosen colour
            if getattr(self, "_tint_over", None) and mood["tint"]: tint = (*self._tint_over, mood["tint"][3])   # ...and the brain's colour replaces the mood's: orange Claude, blue OpenAI, green local, grey none
            if self._theme in BUBBLE_COLORS and self._dark < 0.5:
                wash = QRadialGradient(c, R * 1.1); r_, g_, b_ = BUBBLE_COLORS[self._theme]; wash.setColorAt(0, QColor(r_, g_, b_, 28)); wash.setColorAt(1, QColor(r_, g_, b_, 96))
                p.save(); p.setClipPath(body); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(wash)); p.drawPath(body); p.restore()
            # Stretched round words, the dark glass lets a little more of the screen through (the words carry a shadow instead).
            stretch = max(0.0, min(1.0, (w - R * 2 - 3) / 60.0)) if self._dark > 0.01 else 0.0
            paint_oil(p, body, c, R, phase, dark=self._dark, strength=0.85 + 0.15 * self._dark, smoke=1.0, tint=tint, lobes=tuple(lobes))
            if stretch > 0.02:      # words on a busy page: a solid backing under the glass, so the page does not show through them
                p.save(); p.setClipPath(body); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(12, 16, 24, int(150 * stretch * self._dark))); p.drawRect(QRectF(left, top, w, h)); p.restore()
            if stretch > 0.02:
                p.save(); p.setClipPath(body); p.setPen(Qt.PenStyle.NoPen); sh = QLinearGradient(QPointF(0, top), QPointF(0, top + min(h * 0.5, 34.0)))
                sh.setColorAt(0, QColor(255, 255, 255, int(34 * stretch * self._dark))); sh.setColorAt(1, QColor(255, 255, 255, 0)); p.setBrush(QBrush(sh)); p.drawRect(QRectF(left, top, w, h)); p.restore()
            ic = topic_icon(self._icon) if (self._icon and self._vb < 0.3 and not getattr(self, "_mark", None)) else None; since = now - self._icon_t0; gx, gy = ((left + R), (top + R)) if w > R * 2 + 3 else (c.x(), c.y())
            if cn is not None:
                self._paint_coin(p, body, cn, c, R, now)
            if ic is not None and 0.0 < since < 0.34:
                # Milk let into water: for a moment pale clouds curl in from the rim, then the dark takes them and the icon lands.
                milk = math.sin(min(1.0, since / 0.34) * math.pi) ** 0.8
                p.save(); p.setClipPath(body); p.setPen(Qt.PenStyle.NoPen)
                veil = QRadialGradient(QPointF(gx, gy), R * 1.05); veil.setColorAt(0, QColor(205, 214, 232, int(80 * milk))); veil.setColorAt(0.7, QColor(190, 200, 222, int(160 * milk))); veil.setColorAt(1, QColor(150, 162, 190, int(200 * milk)))
                p.setBrush(QBrush(veil)); p.drawPath(body)
                for k in range(6):
                    ang = k * 1.047 + now * (5.0 if k % 2 else -4.0) + milk * 2.4; rr = R * (0.62 - 0.34 * milk); bx, by = gx + rr * math.cos(ang), gy + rr * math.sin(ang); br = R * 0.42
                    g = QRadialGradient(bx, by, br); g.setColorAt(0, QColor(240, 244, 252, int(160 * milk))); g.setColorAt(1, QColor(214, 222, 240, 0)); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(bx, by), br, br)
                p.restore()
            if ic is not None and self._dark > 0.3 and since > 0.2:
                pop_in = min(1.0, (since - 0.2) / 0.14); k = pop_in * (1 + 0.3 * math.sin(pop_in * math.pi)); side = R * 1.06 * k
                p.setOpacity(min(1.0, self._ib * 1.3) * min(1.0, pop_in * 1.5)); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawImage(QRectF(gx - side / 2, gy - side / 2 + R * 0.03, side, side), ic)
                if self._state == "muted":                                   # crossed out: it is not listening
                    k2 = side * 0.46; p.setPen(QPen(QColor(*INK, 255), side * 0.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(gx - k2, gy - k2), QPointF(gx + k2, gy + k2))
                    p.setPen(QPen(QColor(255, 120, 130, 255), side * 0.09, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(gx - k2, gy - k2), QPointF(gx + k2, gy + k2))
                p.setOpacity(1.0)
                pane_glint(p, gx - R * 0.52, gy - R * 0.58, R * 0.2, 130)
            else: oil_glare(p, gx, gy, R, R, lens=0.0, strength=0.8 + 0.2 * self._dark, crescent=(w <= R * 2 + 3))
            if not getattr(self, "_mark", None) and not self._text and w <= R * 2 + 3:
                self._paint_awake(p, c.x(), c.y(), R, now)
            if getattr(self, "_mark", None) and not self._text and w <= R * 3.2:
                fade = max(0.0, min(1.0, 1.0 - (w - R * 2 - 3) / (R * 1.2))) * min(1.0, (now - getattr(self, "_mark_t0", 0.0)) / 0.15)
                p.setOpacity(fade); self._paint_mark(p, c.x(), c.y(), R, now); p.setOpacity(1.0)
            if self.bridging and self._trav is not None:
                tp = QPointF(self._trav[0].x() - self.x(), self._trav[0].y() - self.y()); oil_glare(p, tp.x(), tp.y(), 14.0, 14.0, lens=0.0, strength=0.7)
            round_now = w <= R * 2 + 3
            if self._state == "sound" and round_now and not getattr(self, "_lean", False) and states.visual(self.resolved(now))["moods"]:
                # It hears something: a light fizz. Small bubbles rise through it, livelier the louder the sound.
                p.save(); p.setClipPath(body)
                for n in range(7):
                    u = (now * (0.7 + 0.5 * lv) + n * 0.143) % 1.0; k = math.sin(u * math.pi) * (0.45 + 0.55 * lv)
                    x = c.x() + R * 0.6 * math.sin(n * 2.4 + u * 3.0); y = c.y() + R * (0.85 - 1.7 * u); r = (1.6 + (n % 3) * 1.0) * (0.7 + 0.6 * lv)
                    p.setPen(QPen(QColor(255, 255, 255, int(210 * k)), 1.1)); p.setBrush(QColor(150, 235, 255, int(70 * k))); p.drawEllipse(QPointF(x, y), r, r)
                p.restore()
            if self._vb > 0.04 and round_now:
                # That is a voice: the sound itself, drawn inside the dark glass, as tall as you are loud.
                p.save(); p.setClipPath(body); p.setOpacity(min(1.0, self._vb * 1.2)); ww = R * 1.36; line = QPainterPath(); n = 44; a = R * (0.10 + 0.62 * lv)
                for i in range(n + 1):
                    x = -ww / 2 + ww * i / n; edge = math.sin(math.pi * i / n) ** 1.2
                    y = edge * a * (math.sin(i * 0.9 + now * 14.0) * 0.6 + math.sin(i * 0.37 - now * 9.0) * 0.4)
                    if i == 0: line.moveTo(c.x() + x, c.y() + y)
                    else: line.lineTo(c.x() + x, c.y() + y)
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(pastel_text(QPointF(c.x() - ww / 2, 0), QPointF(c.x() + ww / 2, 0))), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line); p.restore(); p.setOpacity(1.0)
            self._paint_tag(p, c, top, h, R)
            if getattr(self, "_media", None) and w > R * 2 + 30: self._paint_media(p, left, top, w, h, R)
            elif getattr(self, "_read", None) and w > R * 2 + 30: self._paint_read(p, left, top, w, h, R)
            elif (self._shown_text or self._heard_on()) and self._dark > 0.25 and w > R * 2 + 30:
                k = self.k; fm = QFontMetrics(self._font); inset = (58 if ic is not None else 22 if getattr(self, "_logo", False) else 46) * k; tx = left + inset; tw = w - inset - 16 * k
                rows = (getattr(self, "_all", None) or self._lines) if self._shown_text else []
                fade = min(1.0, (self._dark - 0.25) / 0.5); hr = self._heard_rows(tw - 22.0 * k); hh = self._heard_h(hr)
                if hr:
                    # What it heard: its own line above the reply, a small microphone, muted grey, a point smaller.
                    hf = self._hfont(self._state in ("voice", "hearing")); hfm = QFontMetrics(hf); hls = hfm.lineSpacing(); body_h = len(rows[:self.ROWS]) * fm.lineSpacing() if rows else 0.0
                    hy = top + max(8.0 * k, (h - hh - body_h) / 2.0) if len(rows) <= self.ROWS else top + 8.0 * k
                    col = QColor(*(HEARD_DARK if self._theme == "dark" else HEARD_CLEAR)); live = self._state in ("voice", "hearing")
                    age = time.monotonic() - self._heard_at; alone = 1.0 if self._text else max(0.0, min(1.0, (9.0 - age) / 1.0)) if self._state not in ("voice", "hearing", "thinking", "working") else 1.0
                    p.setOpacity(fade * alone); ms = hfm.ascent() * 0.95
                    mic_glyph(p, tx, hy + (hls - ms) / 2.0, ms, col, fill=min(1.0, self._lvs * 1.6) if live else 0.0)
                    p.setFont(hf); p.setPen(col)
                    for i, l in enumerate(hr): p.drawText(QRectF(tx + ms + 7.0 * k, hy + i * hls, tw - ms - 7.0 * k, hls), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, l)
                    if not self._text and self._state in ("working", "thinking"):
                        # Working on it: three dots that pulse after the words, until the reply comes (he could not tell anything was happening).
                        dx = tx + ms + 7.0 * k + hfm.horizontalAdvance(hr[-1]) + 9.0 * k; dy = hy + (len(hr) - 0.5) * hls; t_ = time.monotonic()
                        p.setPen(Qt.PenStyle.NoPen)
                        for j in range(3):
                            a_ = 0.35 + 0.65 * max(0.0, math.sin(t_ * 5.0 - j * 0.8))
                            p.setBrush(QColor(125, 211, 252, int(255 * a_))); p.drawEllipse(QPointF(dx + j * 9.0 * k, dy), 2.6 * k, 2.6 * k)
                    bottom = top + h; top = hy + hh - 4.0 * k; h = max(0.0, bottom - top)
                p.setOpacity(fade); p.setFont(self._font); p.setPen(QColor(INK_TEXT))
                if not rows: pass
                elif len(rows) <= self.ROWS:
                    shown = "\n".join(fm.elidedText(l, Qt.TextElideMode.ElideRight, int(tw)) for l in rows)   # every line fits inside
                    shadow_text(p, QRectF(tx, top, tw, h if not hr else len(rows) * fm.lineSpacing()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown, 0.9)
                else:
                    # A long reply: the bubble stays where it is and the words roll up through it at reading pace, to the end.
                    ls = fm.lineSpacing(); box = QRectF(tx, top + (10.0 * k if not hr else 2.0), tw, self.ROWS * ls + 4.0); extra = len(rows) - self.ROWS
                    off = max(0.0, min(float(extra), (time.monotonic() - self._scroll_t0 - self.LEAD) / self.PER_LINE))
                    p.save(); p.setClipRect(box)
                    for i, l in enumerate(rows):
                        y = box.top() + 2.0 + (i - off) * ls
                        if y > box.bottom() or y + ls < box.top(): continue
                        edge = min(1.0, max(0.0, (y + ls - box.top()) / ls), max(0.0, (box.bottom() - y) / ls))      # lines fade as they come and go
                        p.setOpacity(min(1.0, (self._dark - 0.25) / 0.5) * (0.25 + 0.75 * edge))
                        shadow_text(p, QRectF(tx, y, tw, ls), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText(l, Qt.TextElideMode.ElideRight, int(tw)), 0.9)
                    p.restore()
                    if off < extra:                         # a small mark that there is more to come
                        p.setOpacity(0.55); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(INK_TEXT))
                        for k in range(3): p.drawEllipse(QPointF(left + w - 22.0 - k * 7.0, top + h - 9.0), 1.6, 1.6)
                p.setOpacity(1.0)
        except Exception as e: log_msg(f"HOME PAINT ERROR: {e}")

    # Layered windows only take clicks where something is painted, so the empty space around the bubble stays click-through.
    def mousePressEvent(self, e):
        if getattr(self, "_media", None) and e.button() == Qt.MouseButton.LeftButton:
            i = self._media_hit(e.position())
            if i >= 0: self._media_act(self._mhits[i][1]); self.update(); return       # an icon under the picture
        if e.button() == Qt.MouseButton.LeftButton and time.monotonic() - getattr(self, "_dbl_at", 0.0) < QApplication.doubleClickInterval() / 1000.0 + 0.05:
            return self.triple_click()                                        # a third click straight after a double-click
        if e.button() == Qt.MouseButton.LeftButton: self._on_words = HomeBubble._words_open(self)
        if e.button() == Qt.MouseButton.LeftButton: self._press = e.globalPosition().toPoint(); self._drag = self._press - self.pos(); self._moved = False; self._ring = max(self._ring, 0.8); self._st = time.monotonic(); self._run(12)   # a poke: it wobbles
        elif e.button() == Qt.MouseButton.RightButton: self.quick_menu(e.globalPosition().toPoint())
        elif e.button() == Qt.MouseButton.MiddleButton: self.click_do(ff_load().get("click_middle", FF_CLICK_DEFAULTS["click_middle"]))
    def mouseMoveEvent(self, e):
        if getattr(self, "_media", None) and self._drag is None:
            i = self._media_hit(e.position())
            if i != getattr(self, "_mhover", -1):
                self._mhover = i; self.update()
                if i >= 0: QToolTip.showText(e.globalPosition().toPoint(), self._mhits[i][2], self)
                else: QToolTip.hideText()
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            if not self._moved and (e.globalPosition().toPoint() - getattr(self, "_press", e.globalPosition().toPoint())).manhattanLength() < max(6, QApplication.startDragDistance()):
                return                                                        # a click with a shaky hand is still a click: it never moves the bubble
            was = self.pos(); self.move(e.globalPosition().toPoint() - self._drag); self._moved = True
            d = self.pos() - was                                              # the window jumped; the jelly stays behind for a moment
            sx2, sy2 = self._s[0] - d.x(), self._s[1] - d.y(); far = math.hypot(sx2, sy2); k = min(1.0, 44.0 / far) if far > 0 else 1.0
            self._s[0], self._s[1] = sx2 * k, min(46.0, sy2 * k); self._st = time.monotonic(); self._run(12)

    def quick_menu(self, pos):
        """Right-click: the handful of things worth changing without opening the full menu."""
        qss = QUICK_QSS.replace("font-size:10.5pt", f"font-size:{10.5 * max(0.8, min(1.6, self.k)):.1f}pt")   # the menu grows with the bubble
        cfg = ff_load(); m = QMenu(); m.setStyleSheet(qss); self._menu = m      # no parent: this window never takes focus, and a menu needs it
        m.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        def pick(changes): ff_save(changes); self._theme = str(ff_load().get("bubble", "clear")).lower(); self._rest_taskbar = ff_load().get("rest") == "taskbar"; self._idle_since = None; self.wake()
        # First: the mode, as a switch that says where it is now, and how it listens (2026-12-20: "I need to be able to switch to
        # AI mode by right clicking"; the greyed "Basic mode: no AI" line looked like the switch and did nothing).
        has_key = bool(cfg.get("brain_url") or cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY"))
        if cfg.get("ai", True) and has_key:
            who = (cfg.get("key_note") if cfg.get("key_ok") else "") or (cfg.get("brain_name") if cfg.get("brain_url") else "Claude")
            m.addAction(f"Switch to basic mode (no AI)      now: AI, {who}").triggered.connect(lambda: self._mode_switch(False))
        else:
            m.addAction("Switch to AI mode      now: Basic mode").triggered.connect(lambda: self._mode_switch(True))
        try:
            from mag.ctrltap import ptt_key as _pk
            hold = _pk(cfg)[1]
        except Exception:
            hold = "Right Ctrl"
        from mag.ctrltap import listen_mode as _lm
        mode = _lm(cfg)
        names = {"both": f"Hey Bubbl or hold {hold}", "wake": "Wake phrase (say Hey Bubbl)", "ptt": f"Push to talk (hold {hold})"}
        lm = m.addMenu("Listening: " + names[mode]); lm.setStyleSheet(qss)
        for val in ("both", "wake", "ptt"):
            a = lm.addAction(names[val]); a.setCheckable(True); a.setChecked(val == mode)
            a.triggered.connect(lambda _, v=val: (pick({"mode": v}), self.set("Listening: " + names[v], "happy", 5.0)))
        m.addSeparator()
        now = str(cfg.get("bubble", "clear")).lower()
        a = m.addAction("Dark bubble"); a.setCheckable(True); a.setChecked(now == "dark"); a.triggered.connect(lambda checked: pick({"bubble": "dark" if checked else "clear"}))
        col = m.addMenu("Bubble colour"); col.setStyleSheet(qss)
        for name in ["clear", "dark"] + list(BUBBLE_COLORS):
            a = col.addAction(name.capitalize()); a.setCheckable(True); a.setChecked(name == now); a.triggered.connect(lambda _, n=name: pick({"bubble": n}))
        size = m.addMenu("Bubble size"); size.setStyleSheet(qss); pct = size_pct(cfg)
        for v in SIZE_STEPS:
            a = size.addAction(f"{v}%" + ("  (normal)" if v == 100 else "")); a.setCheckable(True); a.setChecked(v == pct); a.triggered.connect(lambda _, n=v: (ff_save({"bubble_size": n}), self._rescale(force=True), self.set(f"Bubble size {n}%.", "happy", 4.0)))
        try:
            from mag import mic as _mic; _mic.add_to_menu(m, qss, pick)          # which microphone, a live meter, sensitivity, test
        except Exception as e:
            log(f"mic menu: {type(e).__name__}: {e}") if "log" in globals() else None
        cf = m.addMenu("Coin for coin flips"); cf.setStyleSheet(qss); now_cf = cfg.get("coin_finish", "silver")
        for name in ("silver", "gold", "copper"):
            a = cf.addAction(name.capitalize() + ("  (normal)" if name == "silver" else "")); a.setCheckable(True); a.setChecked(name == now_cf)
            a.triggered.connect(lambda _, n=name: pick({"coin_finish": n}))
        m.addAction("Reset bubble position").triggered.connect(lambda: (self.reset_home(), self.set("Back in my usual spot.", "happy", 4.0)))
        clk = m.addMenu("Bubble clicks"); clk.setStyleSheet(qss)
        for key, name in (("click_double", "Double-click"), ("click_triple", "Triple-click"), ("click_middle", "Middle-click")):
            sub = clk.addMenu(name); sub.setStyleSheet(qss); now_c = cfg.get(key, FF_CLICK_DEFAULTS[key])
            for label, act in FF_CLICKS:
                a = sub.addAction(label); a.setCheckable(True); a.setChecked(act == now_c); a.triggered.connect(lambda _, k=key, v=act: pick({k: v}))
        vis = m.addMenu("How visible I am"); vis.setStyleSheet(qss)
        try: lvl = max(0, min(4, int(cfg.get("presence", 2))))
        except (TypeError, ValueError): lvl = 2
        for n, text in enumerate(FF_PRESENCE):
            a = vis.addAction(text); a.setCheckable(True); a.setChecked(n == lvl); a.triggered.connect(lambda _, v=n: pick({"presence": v}))
        for label, key, on, off in (("Fast mode (barely pause before clicking)", "pace", "fast", "show"), ("Rest in the " + ("menu bar" if sys.platform == "darwin" else "taskbar") + " until called", "rest", "taskbar", "float")):
            a = m.addAction(label); a.setCheckable(True); a.setChecked(cfg.get(key) == on); a.triggered.connect(lambda checked, k=key, y=on, n=off: pick({k: y if checked else n}))
        a = m.addAction("Speak replies out loud"); a.setCheckable(True); a.setChecked(bool(cfg.get("speak", True))); a.triggered.connect(lambda checked: pick({"speak": bool(checked)}))
        from mag.mic import awake_minutes as _awm
        aw = m.addMenu("Stay awake after Hey Bubbl"); aw.setStyleSheet(qss); now_aw = _awm(cfg)        # replaces "Stay open for follow-ups"
        for v in (0, 1, 2, 5, 10, 20, 30, 60):
            a = aw.addAction("Off (say Hey Bubbl every time)" if v == 0 else f"{v} minute{'s' if v != 1 else ''}" + ("  (normal)" if v == 5 else ""))
            a.setCheckable(True); a.setChecked(v == now_aw); a.triggered.connect(lambda _, n=v: pick({"awake_minutes": n}))
        a = m.addAction("Fast lane (quick requests use the fastest model)"); a.setCheckable(True); a.setChecked(bool(cfg.get("fast_lane", True))); a.triggered.connect(lambda checked: pick({"fast_lane": bool(checked)}))
        a = m.addAction("Send dictation when I stop talking (never mail or buying)"); a.setCheckable(True); a.setChecked(bool(cfg.get("auto_send", True))); a.triggered.connect(lambda checked: pick({"auto_send": bool(checked)}))
        a = m.addAction("Scroll with my eyes (uses the camera, nothing saved)"); a.setCheckable(True); a.setChecked(bool(cfg.get("eye_scroll"))); a.triggered.connect(lambda checked: pick({"eye_scroll": bool(checked)}))
        a = m.addAction("Careful speech (more exact, a little slower)"); a.setCheckable(True); a.setChecked(bool(cfg.get("careful_speech", True))); a.triggered.connect(lambda checked: pick({"careful_speech": bool(checked)}))
        a = m.addAction("Show token use after each answer"); a.setCheckable(True); a.setChecked(bool(cfg.get("show_usage"))); a.triggered.connect(lambda checked: pick({"show_usage": bool(checked)}))
        m.addSeparator()
        try:
            with open(os.path.join(ff_dir(), "usage.json"), encoding="utf-8") as f: day = json.load(f).get("days", {}).get(time.strftime("%Y-%m-%d"), {})
        except Exception: day = {}
        a = m.addAction(f"Today: {int(day.get('in', 0) + day.get('out', 0)):,} tokens, about ${day.get('cost', 0.0):.2f}"); a.setEnabled(False)
        a = m.addAction("When muted, stop listening completely (mic off)"); a.setCheckable(True); a.setChecked(bool(cfg.get("mute_off"))); a.triggered.connect(lambda checked: pick({"mute_off": bool(checked)}))
        a = m.addAction("Muted (hears only: Hey Bubbl, unmute)"); a.setCheckable(True); a.setChecked(bool(cfg.get("muted"))); a.triggered.connect(lambda checked: pick({"muted": bool(checked)}))
        m.addAction("Voice setup (one minute)").triggered.connect(lambda: ff_save({"setup_request": time.time()}))
        if P.permissions(): m.addAction("Mac permissions").triggered.connect(lambda: __import__("mag.permissions", fromlist=["show_card"]).show_card(self.owner))
        m.addAction("Settings").triggered.connect(lambda: self.owner.panel.open("settings")); m.addAction("FAQ").triggered.connect(lambda: self.owner.panel.open("faq"))
        m.addSeparator(); m.addAction("Quit Bubbl").triggered.connect(lambda: (ff_save({"quit_request": time.time()}), self.owner.emergency_exit()))
        m.popup(pos); m.raise_(); m.activateWindow()
    def _mode_tip(self, cfg):
        """The hover hint at rest: how it is listening, and the mode it's in."""
        from mag.ctrltap import listen_mode as _lm
        if _lm(cfg) == "both":
            try:
                from mag.ctrltap import ptt_key as _pk
                hold = _pk(cfg)[1]
            except Exception:
                hold = "Ctrl"
            how = f"Listening for Hey Bubbl, or hold {hold} and talk."
        elif _lm(cfg) == "ptt":
            try:
                from mag.ctrltap import ptt_key as _pk
                hold = _pk(cfg)[1]
            except Exception:
                hold = "Right Ctrl"
            how = f"Push to talk: hold {hold} while you speak."
        else:
            how = "Listening for Hey Bubbl."
        return how + (" AI mode." if cfg.get("ai", True) else " Basic mode, no AI.") + " Right-click for the menu."
    def _mode_switch(self, on):
        """The right-click switch. AI mode only with a key: without one, Settings opens at AI services instead."""
        cfg = ff_load()
        if on and not (cfg.get("brain_url") or cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY")):
            self.owner.panel.open("settings", "ai"); self.set("Add a key to use AI mode.", "heard", 8.0); return
        ff_save({"ai": bool(on), "key_ok": None})
        self.set("AI mode" if on else "Basic mode: no AI", "happy", 5.0)
    def _takes_click_at(self, pos):
        """True if a click at this point on screen is the bubble's: over what it has drawn (its body, words, picture and their
        buttons, all inside _card), with a little room round it, or while it is being dragged. Anywhere else is someone else's."""
        if getattr(self, "_drag", None) is not None: return True
        card = getattr(self, "_card", None)
        if card is None or not self.isVisible(): return False
        m = max(6.0, getattr(self, "R", 25.0) * 0.5)
        return card.adjusted(-m, -m, m, m).contains(QPointF(pos))
    def _mac_pass_clicks(self):
        """macOS: let the clicks through wherever the bubble has not drawn anything (Windows does this by itself)."""
        try:
            if not self.isVisible(): return
            wid = int(self.winId())
            if getattr(self, "_nsw_id", None) != wid:
                import ctypes, objc
                self._nsw = objc.objc_object(c_void_p=ctypes.c_void_p(wid)).window(); self._nsw_id = wid
            through = not HomeBubble._takes_click_at(self, QCursor.pos())
            if bool(self._nsw.ignoresMouseEvents()) != through: self._nsw.setIgnoresMouseEvents_(through)
        except Exception as e:
            if not getattr(self, "_passer_said", False): self._passer_said = True; log_msg(f"CLICK-THROUGH ERROR: {e}")
    def _words_open(self):
        """True while the bubble is opened out into words (a reply, what was heard) that may be covering something."""
        if getattr(self, "_media", None) or getattr(self, "_w", 0.0) <= getattr(self, "R", 25.0) * 2 + 3: return False
        if (self._text or "").strip().rstrip(".") in self.SHORT_WORDS and not getattr(self, "_heard", ""): return False   # "Listening", "Muted": a click there is the bubble's own
        return bool(self._text or getattr(self, "_heard", ""))
    def words_away(self):
        """A click on the words: they go, so the next click reaches whatever they were covering. Nothing is muted or paused.
        (2026-12-23: a reply sat over a "Continue" button in a Google sign-in, and every try at it muted or unmuted Bubbl.)"""
        self._text_until = 0.0; self._text = ""; self._shown_text = ""; self._all = []; self._lines = [""]; self._heard = ""
        self._words_away_at = time.monotonic(); self._run(16)
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and getattr(self, "_on_words", False) and not (self._drag is not None and self._moved):
            self._on_words = False; self._drag = None; self.words_away(); return
        self._on_words = False
        if self._drag is not None and self._moved:
            bx, by = int(self.x() + self._c.x()), int(self.y() + self._c.y())       # where the bubble was dropped
            scr = QGuiApplication.screenAt(QPoint(bx, by)) or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); m = int(self.R) + 8
            bx = max(a.left() + m, min(a.right() - m, bx)); by = max(a.top() + m, min(a.bottom() - m, by))      # dropped half off a screen: home is on it
            self._off = QPoint(bx - a.center().x(), by - (a.bottom() - 32)); self._home_scr = scr.name()
            if self._rescale(): pass                                                 # a screen of another size or scale: sized for it
            self._save_home("dragged"); self._place()
            self._ring = max(self._ring, 0.55)                                     # set down: it settles with a wobble
        self._drag = None; self._run(12)
    def triple_click(self):
        """Triple-click: by default pause, or carry on (Settings > Bubble clicks can change it). Qt delivers a triple-click as a
        double-click then a press, so whatever the double-click did is taken back first when it can be (mute, pause)."""
        self._dbl_at = 0.0; self._drag = None; cfg = ff_load()
        if getattr(self, "_dbl_did", "") in ("mute", "pause"):
            ff_save({"muted": getattr(self, "_was_muted", False), "paused": getattr(self, "_was_paused", False)})
        if getattr(self, "_was_paused", False):                               # paused: any click brings it back
            ff_save({"paused": False, "muted": False}); self._ring = max(self._ring, 0.6); self.set("Listening", "happy", 20.0); return
        self.click_do(cfg.get("click_triple", FF_CLICK_DEFAULTS["click_triple"]))
    def mouseDoubleClickEvent(self, e):
        # Double-click: by default mute, or unmute. (The menu is on the right-click.) Bubbl itself sees the change within a second.
        if HomeBubble._words_open(self) or time.monotonic() - getattr(self, "_words_away_at", 0.0) < QApplication.doubleClickInterval() / 1000.0 + 0.15:
            self._drag = None; self._on_words = False; return HomeBubble.words_away(self) if HomeBubble._words_open(self) else None   # on the words: they go, nothing is muted
        self._dbl_at = time.monotonic(); self._was_muted = bool(ff_load().get("muted")); self._was_paused = bool(ff_load().get("paused")); self._drag = None
        if self._was_paused:                                                  # paused: a double-click brings it back as well
            self._dbl_did = "pause"; ff_save({"paused": False, "muted": False}); self._ring = max(self._ring, 0.6); self.set("Listening", "happy", 20.0); return
        self._dbl_did = ff_load().get("click_double", FF_CLICK_DEFAULTS["click_double"]); self.click_do(self._dbl_did)
    def click_do(self, what):
        """One bubble click's job, as chosen in Settings > Bubble clicks."""
        self._ring = max(self._ring, 0.6)
        if what == "mute":
            now_muted = not bool(ff_load().get("muted")); ff_save({"muted": now_muted})
            self.set("Muted" if now_muted else "Listening", "muted" if now_muted else "happy", 20.0, mark="muted" if now_muted else None)
        elif what == "pause":
            pausing = not bool(ff_load().get("paused"))
            if pausing:
                if getattr(self, "_media", None): self._media_clear()          # a picture in the bubble steps aside, so "Paused" can be seen
                if getattr(self, "_read", None): self._read = None; self._skip_pill(False)
            ff_save({"paused": pausing, **({} if pausing else {"muted": False})}); self._ring = max(self._ring, 0.9)
            self.set("Paused" if pausing else "Listening", "muted" if pausing else "happy", 20.0, mark="paused" if pausing else None)
        elif what == "menu": self.quick_menu(QCursor.pos())
        elif what == "settings": self.owner.panel.open("settings")
        elif what == "clips": self.owner.shelf.toggle()                          # the clip shelf is drawn here: no need to ask Bubbl
        elif what in ("notes", "screenshot", "read", "stop"):
            ff_save({"bubble_request": [what, time.time()]})                 # Bubbl picks it up within a second
            self.set({"notes": "Your sticky notes.", "screenshot": "Taking a screenshot.", "read": "Reading along: I'll scroll at reading pace.", "stop": "Stopping."}[what], "working", 4.0)


class SkipPill(QWidget):
    """"Skip setup", on the setup card in the bubble."""
    W, H = 100, 24
    def __init__(self, on_click):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Skip Setup"); self.setFixedSize(self.W, self.H); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Skip setup"); self._on = on_click; self._hot = False
    def enterEvent(self, e): self._hot = True; self.update()
    def leaveEvent(self, e): self._hot = False; self.update()
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self._on()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(150, 235, 255, 170), 1.2)); p.setBrush(QColor(242, 140, 40, 235) if self._hot else QColor(24, 30, 42, 235))
        p.drawRoundedRect(QRectF(1, 1, self.W - 2, self.H - 2), (self.H - 2) / 2, (self.H - 2) / 2)
        f = QFont("Segoe UI"); f.setPointSizeF(9.0); f.setBold(True); p.setFont(f); p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(0, 0, self.W, self.H), Qt.AlignmentFlag.AlignCenter, "Skip setup")

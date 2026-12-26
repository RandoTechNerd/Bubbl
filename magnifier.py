import sys
import ctypes
import traceback
import os
import time
import json
import math
from PyQt6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QSettings, QSharedMemory, QProcess
from PyQt6.QtGui import (
    QPainter, QBrush, QPen, QColor, QPixmap, QFont, QFontMetrics, QPainterPath, QCursor, QIcon, QGuiApplication)
from PyQt6.QtNetwork import QUdpSocket, QHostAddress
try: from PyQt6.QtSvg import QSvgRenderer
except Exception: QSvgRenderer = None      # no icons then; everything else works
try: from PyQt6.QtGui import QAccessible, QAccessibleEvent
except ImportError: QAccessible = QAccessibleEvent = None   # some PyQt6 builds leave these out; setAccessibleName still tells screen readers itself

# The windows live in mag/, one module each. Imported back here for the Magnifier, and for anyone who reads
# magnifier.HomeBubble, magnifier.ff_load or magnifier.KEY_KINDS (the tests do).
from mag.base import (
    APP_NAME, APP_ID, VERSION, VK_ALT, VK_MBUTTON, VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT, VK_0, VK_1, VK_2, VK_3,
    VK_4, VK_8, VK_NUM0, VK_NUM1, VK_NUM2, VK_NUM3, VK_NUM4, VK_NUM8, STYLE_NORMAL, STYLE_LASER, STYLE_CROSSHAIR,
    CAP_STEALTH, CAP_PRESENTATION, CAP_LIVE, SHAPE_CIRCLE, SHAPE_SQUARE, SHAPE_RECTANGLE, REMOTE_PORT, BUD_TIME,
    AI_LAG, AI_COLOR, RAINBOW_COLORS, log_msg, is_key_pressed, cursor_phys, ff_load, ff_save, set_dpi_aware,
    restore_cursors, create_blank_cursor, SETTINGS_SCOPE, keep_tool_windows_shown,
    mac_app_name, mac_menu_bar_only)
from mag.paint import paint_oil, oil_glare, text_capsule, bubble_pixmap, get_bubbl_icon
from mag.lens import lens_unit_path, lens_path, WinLiveMagnifier
from mag.bubble import HomeBubble
from mag.menu import KEY_KINDS, BubblePanel
from mag.panels import HelpPopup, PicturePanel, VideoPanel, AnswerWindow, AnswerCard
from mag.shelves import StickyBoard, TIMER_SIZES, TimerBoard, ClipShelf
from mag.overlays import WaterOverlay, GazeMark, Annotations, Spotlight
from mag.settings import SettingsWindow
from mag import ctrltap
from PyQt6.QtCore import QObject, pyqtSignal


class _TapBridge(QObject):
    """Carries a Ctrl double or triple tap from the keyboard-hook thread to the bubble, on the Qt thread."""
    fired = pyqtSignal(str)


class Magnifier(QWidget):
    def __init__(self):
        super().__init__()
        try:
            self._cursor_hidden = False; self.settings_manager = QSettings(*SETTINGS_SCOPE); self.tick_rate = 16
            self.pix = None; self._is_active = False; self._grab_pos = QPoint(0, 0); self.spotlight_enabled = False
            self._frac = (0.0, 0.0, 1.0, 1.0)  # (x, y, w, h) fraction of lens that self.pix maps to (anti-edge-bend)
            self.live = WinLiveMagnifier(); self._live_active = False; self._use_cache = False
            self._last_0, self._last_1, self._last_2, self._last_3, self._last_4, self._last_8 = False, False, False, False, False, False
            self.load_settings(); self._cache = None
            self._ai = None; self._ai_shown = False; self._ai_live = False; self._ai_pos = [0.0, 0.0]; self._ai_zoom = 1.1
            self._ai_scale = 1.0; self._ai_cap_above = False; self._remote = None; self.water = WaterOverlay(); self.spot = Spotlight(); self.board = StickyBoard(); self.shelf = ClipShelf(self); self.annot = Annotations(); self.home = HomeBubble(self); self.panel = BubblePanel(self)
            self.picture = PicturePanel(self); self.answer_window = AnswerWindow(self); self.video = VideoPanel(self); self.help = HelpPopup(self)                                                          # Make a picture (Gemini), by voice or typed
            self.answer = AnswerCard(self); self.gaze_target = GazeMark("target"); self.gaze_dot = GazeMark("dot")     # quick answers, and the eye-tracking marks
            from mag.creator_lens import CreatorLens
            from mag.carrier import Carrier
            self.carrier = Carrier(self)                                                        # the small bubble that carries files about the desktop
            self.creator = CreatorLens(self)                                                    # keyboard commands for people making videos
            self.timers = TimerBoard(self)                                                      # kitchen timers, shown big
            # Ctrl twice = pause, three times = mute (2026-12-20). Watched only, never blocked; which key is in Settings.
            self._taps_hook = None; self._taps_side = None
            self._tap_bridge = _TapBridge(); self._tap_bridge.fired.connect(self._ctrl_tap)
            self._taps_timer = QTimer(self); self._taps_timer.timeout.connect(self._taps_check); self._taps_timer.start(2000)
            QTimer.singleShot(1500, self._taps_check)
            self._tray_frames = None; self._tray_i = -1; self.tray_timer = QTimer(self); self.tray_timer.timeout.connect(self._tray_tick); self.tray_timer.start(170)
            self._ai_bud = None; self._ai_glass = False; self._ai_size = 0.0; self._ai_zc = 1.1; self._ai_cur = (15.0, 15.0); self._ai_last = 0.0; self._ai_frames = 0; self._ai_t0 = 0.0
            
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
            
            self.update_window_size(); self.apply_capture_flags()
            self.tray_dummy = QWidget(); self.tray = QSystemTrayIcon(self.tray_dummy); self.update_tray(False)
            self.menu = QMenu(self.tray_dummy); self.menu.addAction("Bubbl settings", lambda: self.panel.open("settings")); self.menu.addAction("OK Zoomer settings", self.show_settings); self._permissions_item(); self.menu.addSeparator(); self.menu.addAction("Exit", self.emergency_exit); self.tray.setContextMenu(self.menu); self.tray.show()
            self.timer = QTimer(); self.timer.setTimerType(Qt.TimerType.PreciseTimer)  # steady ticks = smoother follow
            self.timer.timeout.connect(self.tick); self.timer.start(self.tick_rate)
            self.settings_window = SettingsWindow(self); self.hide(); self.apply_remote()
            if "--tray" not in sys.argv: QTimer.singleShot(1000, self.show_settings)  # --tray: start silently
            log_msg(f"{VERSION} Started.")
        except Exception as e: log_msg(f"INIT ERROR: {e}\n{traceback.format_exc()}")

    # ---- the lens outline: the classic circle, square and rectangle, or any shape at all
    def _lens_spec(self):
        return getattr(self, "lens_shape", "") or {SHAPE_SQUARE: "square", SHAPE_RECTANGLE: "rectangle"}.get(self.shape, "circle")

    def _lens_rw(self):
        spec = self._lens_spec()
        if spec in ("circle", "square"): return float(self.radius)
        if spec == "rectangle": return self.radius * 1.5
        got = lens_unit_path(spec); return self.radius * (got[1] if got else 1.0)

    def _lens_kind(self):
        """What the native glass is clipped to: True = circle, False = rectangle, or the spec of any other shape."""
        spec = self._lens_spec(); return True if spec == "circle" else False if spec in ("square", "rectangle") else spec

    def _lens_outline(self, center, rw, rh):
        spec = self._lens_spec(); path = QPainterPath()
        if spec == "circle": path.addEllipse(center, rw, rh)
        elif spec in ("square", "rectangle"): path.addRect(center.x() - rw, center.y() - rh, rw * 2, rh * 2)
        else: path = lens_path(spec, center, rw, rh)
        return path

    def set_lens_shape(self, spec):
        """Any shape, from Bubbl or the Lens settings. Returns (ok, the spec in use)."""
        spec = str(spec or "").strip()[:12000]
        if spec in ("", "circle", "square", "rectangle"):
            self.lens_shape = ""; self.shape = {"square": SHAPE_SQUARE, "rectangle": SHAPE_RECTANGLE}.get(spec, SHAPE_CIRCLE)
        else:
            if lens_unit_path(spec) is None: return False, self._lens_spec()
            self.lens_shape = spec
        self.save_settings(); self.update_window_size()
        if self._ai_shown and self._ai is not None and self._ai_live: self.live._last_circle = None       # the glass picks up the new outline next frame
        try: self.settings_window.refresh_ui()
        except Exception: pass
        return True, self._lens_spec()

    def load_settings(self):
        self.zoom = float(self.settings_manager.value("zoom", 2.0)); self.radius = int(self.settings_manager.value("radius", 150))
        self.border_color = QColor(self.settings_manager.value("color", "#00FF00"))
        self.pointer_style = int(self.settings_manager.value("pointer_style", STYLE_NORMAL)); self.shape = int(self.settings_manager.value("shape", SHAPE_CIRCLE))
        self.lens_shape = str(self.settings_manager.value("lens_shape", "") or "")       # any other shape (a spec, see lens_unit_path); "" = the radio buttons' shape
        self.capture_mode = int(self.settings_manager.value("capture_mode", CAP_PRESENTATION))
        # QSettings stores negatives as unsigned DWORDs on Windows; restore the sign and clamp to the slider range.
        def _signed(key):
            try: v = int(self.settings_manager.value(key, 0))
            except: return 0
            if v >= 0x80000000: v -= 0x100000000   # unsigned 32-bit -> signed
            return max(-200, min(200, v))
        self.pull_x = _signed("pull_x"); self.pull_y = _signed("pull_y")
        self.dpi_trim = float(self.settings_manager.value("dpi_trim", 1.0))  # 1.0 = pure auto-detect; optional manual nudge
        self.live_fps = max(30, min(144, int(self.settings_manager.value("live_fps", 60))))  # Live mode update rate
        self.remote_enabled = str(self.settings_manager.value("remote_enabled", "true")).lower() in ("true", "1")
        self.color_cycle_idx = 0; keys = self.settings_manager.value("activation_keys", [VK_ALT, VK_MBUTTON])
        try: self.activation_keys = [int(k) for k in (keys if isinstance(keys, list) else [keys])]
        except: self.activation_keys = [VK_ALT, VK_MBUTTON]

    def save_settings(self):
        self.settings_manager.setValue("zoom", self.zoom); self.settings_manager.setValue("radius", self.radius); self.settings_manager.setValue("color", self.border_color.name(QColor.NameFormat.HexArgb))
        self.settings_manager.setValue("pointer_style", self.pointer_style); self.settings_manager.setValue("shape", self.shape); self.settings_manager.setValue("lens_shape", getattr(self, "lens_shape", "")); self.settings_manager.setValue("activation_keys", self.activation_keys)
        self.settings_manager.setValue("capture_mode", self.capture_mode); self.settings_manager.setValue("pull_x", self.pull_x); self.settings_manager.setValue("pull_y", self.pull_y); self.settings_manager.setValue("dpi_trim", self.dpi_trim); self.settings_manager.setValue("live_fps", self.live_fps)
        self.settings_manager.setValue("remote_enabled", "true" if self.remote_enabled else "false")

    def update_window_size(self):
        self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
        if self.spotlight_enabled: 
            if sys.platform != "win32": self.setGeometry(QApplication.primaryScreen().virtualGeometry()); self.setWindowOpacity(1.0); return
            u32 = ctypes.windll.user32; self.setGeometry(u32.GetSystemMetrics(76), u32.GetSystemMetrics(77), u32.GetSystemMetrics(78), u32.GetSystemMetrics(79))
        else:
            w, h = int(self.radius * 2 + 100), int(self.radius * 2 + 100); w = int(self._lens_rw() * 2 + 100); self.setFixedSize(w, h)
        self.setWindowOpacity(1.0)

    def apply_timer_rate(self):
        # Live mode runs at the user-chosen FPS; other modes stay at the lighter base rate.
        try:
            interval = max(1, int(1000 / self.live_fps)) if self._live_active else self.tick_rate
            if self.timer.interval() != interval: self.timer.setInterval(interval)
        except: pass

    def apply_capture_flags(self):
        try:
            hwnd = int(self.winId())
            # Only STEALTH hides from screen capture; PRESENTATION & LIVE stay visible to OBS.
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x00000011 if self.capture_mode == CAP_STEALTH else 0x00000000)
        except: pass
        # If we left LIVE mode, make sure the native live window is hidden.
        if self.capture_mode != CAP_LIVE: self.live.hide()

    def _taps_check(self):
        """Every 2 s: which keys to watch, from Settings, and the hook moved over at once if that changed (no restart)."""
        try:
            cfg = ff_load(); keys, _ = ctrltap.watched(cfg)
            if not getattr(self, "_taps_told", False):          # once, at start: another app that also reacts to Ctrl twice
                self._taps_told = True
                note = ctrltap.conflict_note(cfg, ctrltap.conflicts())
                if note: log_msg("Ctrl taps: " + note); QTimer.singleShot(6000, lambda: self.home.set(note, "heard", 12.0))
            if keys == self._taps_side: return
            if self._taps_hook: self._taps_hook.stop(); self._taps_hook = None
            self._taps_side = keys
            if keys:
                self._taps_hook = ctrltap.Hook(keys, self._tap_bridge.fired.emit); self._taps_hook.start()
            log_msg(f"Ctrl taps: watching {', '.join(hex(k) for k in keys) or 'nothing'}")
        except Exception as e: log_msg(f"Ctrl taps error: {e}")
    def _ctrl_tap(self, act):
        log_msg(f"Ctrl taps: {act}")
        try: self.home.click_do(act)               # the same instant path as the bubble's clicks
        except Exception as e: log_msg(f"Ctrl taps error: {e}")
    def _tray_tick(self):
        # While Bubbl is running the tray icon is its bubble. Resting in the taskbar, it wobbles there.
        if not self.home.alive:
            if self._tray_i != -1: self._tray_i = -1; self.update_tray(self._is_active)
            return
        if self._tray_frames is None: self._tray_frames = [QIcon(bubble_pixmap(64, i * 0.62)) for i in range(10)]
        if self.home.docked or self._tray_i < 0: self._tray_i = (max(0, self._tray_i) + 1) % len(self._tray_frames); self.tray.setIcon(self._tray_frames[self._tray_i])

    def update_tray(self, active):
        if getattr(self, "home", None) is not None and self.home.alive: return   # the bubble owns the icon for now
        pix = QPixmap(32, 32); pix.fill(Qt.GlobalColor.transparent); p = QPainter(pix)
        p.setBrush(QBrush(QColor("#2ecc71") if active else QColor("#e74c3c"))); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(4, 4, 24, 24); p.end(); self.tray.setIcon(QIcon(pix))

    def show_settings(self, tab=None):
        sw = self.settings_window; sw.refresh_ui()
        if isinstance(tab, str) and tab == "Bubbl" and sw.ff_tab_index >= 0: sw.load_freefall(); sw.tabs.setCurrentIndex(sw.ff_tab_index)
        sw.show(); sw.raise_(); sw.activateWindow()
    def force_cursor_update(self):
        if self._is_active: self.toggle_global_cursor(self.pointer_style != STYLE_NORMAL)
    def toggle_global_cursor(self, hide):
        try:
            if hide and not self._cursor_hidden:
                blank = create_blank_cursor(); [ctypes.windll.user32.SetSystemCursor(ctypes.windll.user32.CopyImage(blank, 2, 0, 0, 0), cid) for cid in [32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32511]]; self._cursor_hidden = True
            elif not hide and self._cursor_hidden: restore_cursors(); self._cursor_hidden = False
        except: pass

    def _permissions_item(self):
        from mag import permissions
        if permissions.P.permissions(): self.menu.addAction("Mac permissions", lambda: permissions.show_card(self))
    def quit_bubbl(self):
        """All of Bubbl, as Quit in the bubble's menu does: the listener sees the request, this lens goes now."""
        import time
        from mag.base import ff_save
        ff_save({"quit_request": time.time()}); self.emergency_exit()
    def emergency_exit(self): self.live.destroy(); restore_cursors(); QApplication.instance().quit()
    def restart_app(self):
        self.live.destroy(); restore_cursors()
        QProcess.startDetached(sys.executable, ["--zoomer"] + sys.argv[1:] if getattr(sys, "frozen", False) else [os.path.abspath(__file__)] + sys.argv[1:]); QApplication.instance().quit()

    # ==========================================
    # AI FOLLOW (remote-controlled lens)
    # ==========================================
    def apply_remote(self):
        try:
            if self.remote_enabled and self._remote is None:
                s = QUdpSocket(self)
                if s.bind(QHostAddress(QHostAddress.SpecialAddress.LocalHost), REMOTE_PORT):
                    s.readyRead.connect(self._remote_read); self._remote = s
                else: log_msg(f"REMOTE: could not bind 127.0.0.1:{REMOTE_PORT} ({s.errorString()})")
            elif not self.remote_enabled and self._remote is not None:
                self._remote.close(); self._remote.deleteLater(); self._remote = None; self._ai_end()
        except Exception as e: log_msg(f"REMOTE setup error: {e}")

    def _remote_read(self):
        while self._remote is not None and self._remote.hasPendingDatagrams():
            d = self._remote.receiveDatagram()
            try: msg = json.loads(bytes(d.data()).decode("utf-8")); reply = self._remote_handle(msg)
            except Exception as e: reply = {"ok": False, "reason": f"bad message: {e}"}
            try: self._remote.writeDatagram(json.dumps(reply).encode("utf-8"), d.senderAddress(), d.senderPort())
            except: pass

    def _remote_handle(self, msg):
        cmd = msg.get("cmd")
        if cmd == "ping":
            spot = self._ai_home() if self.home.isVisible() else None      # where the bubble is, in raw screen pixels
            lens = {"at": [int(self._ai_pos[0]), int(self._ai_pos[1])], "target": [int(self._ai["tx"]), int(self._ai["ty"])]} if (self._ai is not None and self._ai_shown) else None   # raw pixels: where the lens is, and where it is going
            return {"ok": True, "app": APP_NAME, "version": VERSION, "busy": self._is_active, "frame_closed": self.spot.frame_closed, "bubble": [int(spot[0]), int(spot[1])] if spot else None, "spot": self.spot.active(),
                    "lens": lens, "carry": self.carrier.state(), "bubble_size": round(self.home.k, 3), "bubble_card": self._card_raw(), "bubble_box": [self.home.x(), self.home.y(), self.home.width(), self.home.height()] if self.home.isVisible() else None,
                    "showing": ("zoom" if self.spot._zoom is not None else "model" if self.spot._model is not None else "sketch" if self.spot._sketch is not None else "diagram" if self.spot._diagram is not None else "cover" if self.spot._cover is not None else "spot") if self.spot.active() else "", "model": ({"id": self.spot._model.get("id"), **self.spot.table.state()} if self.spot.active() and self.spot._is_mesh() else None)}
        if cmd == "release":
            self._ai_release()
            if self.carrier.isVisible(): self.carrier.handle({"op": "home"})
            return {"ok": True}
        if cmd == "carry":                         # the small bubble that carries a file (mag/carrier.py): go, take, set, seen, home, clear
            if self._is_active: return {"ok": False, "reason": "user is zooming"}
            return self.carrier.handle(msg)
        if cmd == "resense":                       # as after a screen change (the tests use it); "work": [l, t, r, b] logical stands in a smaller work area, [] puts the real one back
            wk = msg.get("work")
            if isinstance(wk, list): self.home._work_override = QRect(int(wk[0]), int(wk[1]), int(wk[2] - wk[0]), int(wk[3] - wk[1])) if len(wk) == 4 else None
            self.home._screens_changed(); return {"ok": True, "bubble_size": round(self.home.k, 3)}
        if cmd == "restart": QTimer.singleShot(150, self.restart_app); return {"ok": True}   # Bubbl asks for this after improving itself
        if cmd == "splash":
            # Droplet hits the screen and a wake races outward. x,y (raw pixels) are optional: default is screen centre.
            if "x" in msg and "y" in msg:
                scr = self._screen_for_phys(float(msg["x"]), float(msg["y"])); g = scr.geometry(); d = scr.devicePixelRatio()
                lx, ly = g.x() + (float(msg["x"]) - g.x()) / d, g.y() + (float(msg["y"]) - g.y()) / d
            else:
                scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); g = scr.geometry()
                lx, ly = g.x() + g.width() / 2.0, g.y() + g.height() * 0.46
            self.water.splash(scr, lx, ly, str(msg.get("label", ""))[:60]); return {"ok": True}
        if cmd == "bubble":
            # Bubbl's home bubble. Empty text = idle and clear; text = it stretches and tints to show it.
            if msg.get("hide"): self.home.dismiss(); return {"ok": True}
            if msg.get("unpin"): self.home.pin(None)
            if msg.get("reset_home"): self.home.reset_home()
            av = msg.get("avoid"); self.home._avoid = None
            if isinstance(av, list) and len(av) == 4 and av[2] > av[0] and av[3] > av[1]:      # raw pixels: a text box the words must not cover
                scr = self._screen_for_phys((av[0] + av[2]) / 2.0, (av[1] + av[3]) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
                self.home._avoid = QRectF(g.x() + (av[0] - g.x()) / d, g.y() + (av[1] - g.y()) / d, (av[2] - av[0]) / d, (av[3] - av[1]) / d)
            at = msg.get("at")
            if isinstance(at, list) and len(at) == 2:      # raw pixels: sit there (on the box being typed into) until unpinned
                scr = self._screen_for_phys(float(at[0]), float(at[1])); g = scr.geometry(); d = scr.devicePixelRatio()
                self.home.pin(QPoint(int(g.x() + (float(at[0]) - g.x()) / d), int(g.y() + (float(at[1]) - g.y()) / d)))
            hd = msg.get("heard"); hd = str(hd)[:300] if hd is not None else None    # what the person said: its own grey line, with a microphone
            self.home.set(str(msg.get("text", ""))[:4000], str(msg.get("state", "idle")), max(0.0, min(120.0, float(msg.get("ttl", 0)))), msg.get("icon"), msg.get("tint"), heard=hd, mark=msg.get("mark"))
            return {"ok": True}
        if cmd == "coin": return {"ok": bool(self.home.coin(str(msg.get("result", "heads")), str(msg.get("finish", "silver")), bool(msg.get("sound"))))}
        if cmd == "awake": self.home.awake(float(msg.get("left", 0)), float(msg.get("total", 300))); return {"ok": True}
        if cmd == "permissions":
            from mag import permissions
            return {"ok": True, "open": permissions.is_open()} if msg.get("look") else {"ok": bool(permissions.show_card(self))}
        if cmd == "setup_end":
            from mag import ready; ready.show_card(self); return {"ok": True}
        if cmd == "level": self.home.level(msg.get("v", 0)); self.spot.level(msg.get("v", 0)); return {"ok": True}      # microphone level, many times a second
        if cmd == "wrap":
            # Wrap the bubble round a box on screen (raw pixels) with a few words on a tab above it: used while dictating into it.
            if msg.get("clear"): self.spot.clear(); return {"ok": True}
            rc = msg.get("rect")
            if not (isinstance(rc, list) and len(rc) == 4 and rc[2] > rc[0] and rc[3] > rc[1]): return {"ok": False, "reason": "wrap needs a rect"}
            scr = self._screen_for_phys((rc[0] + rc[2]) / 2.0, (rc[1] + rc[3]) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
            self.spot.show_wrap(scr, QRectF((rc[0] - g.x()) / d, (rc[1] - g.y()) / d, (rc[2] - rc[0]) / d, (rc[3] - rc[1]) / d), str(msg.get("label", ""))[-600:], max(1.0, min(120.0, float(msg.get("ttl", 20)))))
            return {"ok": True}
        if cmd == "frame":
            # An outline round the box being dictated into (raw pixels), with a hint outside it and an X to stop.
            if msg.get("clear"): self.spot._frame_gone(); return {"ok": True}
            rc = msg.get("rect")
            if not (isinstance(rc, list) and len(rc) == 4 and rc[2] > rc[0] and rc[3] > rc[1]): return {"ok": False, "reason": "frame needs a rect"}
            scr = self._screen_for_phys((rc[0] + rc[2]) / 2.0, (rc[1] + rc[3]) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
            bl = msg.get("below"); bl = (float(bl) - g.y()) / d if isinstance(bl, (int, float)) else None
            self.spot.show_frame(scr, QRectF((rc[0] - g.x()) / d, (rc[1] - g.y()) / d, (rc[2] - rc[0]) / d, (rc[3] - rc[1]) / d), str(msg.get("hint", ""))[:90], max(1.0, min(120.0, float(msg.get("ttl", 20)))), new=bool(msg.get("new")), below=bl)
            return {"ok": True, "closed": self.spot.frame_closed}
        if cmd == "settings": self.panel.open("settings"); return {"ok": True}
        if cmd == "spot":
            # Show, don't do: dim the screen and light up one or more rectangles (raw pixels), each with a few words beside it.
            if msg.get("clear"): self.spot.clear(); return {"ok": True}
            raw = [i for i in (msg.get("items") or []) if isinstance(i, dict) and isinstance(i.get("rect"), list) and len(i["rect"]) == 4][:8]
            if not raw: return {"ok": False, "reason": "spot needs items with a rect"}
            scr = self._screen_for_phys((float(raw[0]["rect"][0]) + float(raw[0]["rect"][2])) / 2.0, (float(raw[0]["rect"][1]) + float(raw[0]["rect"][3])) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
            items = []
            for i in raw:
                l, t, r, b = [float(v) for v in i["rect"]]
                if r > l and b > t: items.append((QRectF((l - g.x()) / d, (t - g.y()) / d, (r - l) / d, (b - t) / d), str(i.get("text", ""))[:160], int(i.get("n", 0) or 0)))
            if not items: return {"ok": False, "reason": "empty rect"}
            self.spot.show_items(scr, items, max(0.2, min(0.85, float(msg.get("dim", 0.62)))), max(1.0, min(180.0, float(msg.get("ttl", 12))))); self.home.raise_()
            return {"ok": True}
        if cmd == "zoomcard":
            # A close-up of part of the screen (raw pixels): outlined where it is, shown large in a card, with an X.
            if msg.get("clear"): self.spot.clear(); return {"ok": True}
            rc = msg.get("rect") or []
            if len(rc) != 4 or rc[2] <= rc[0] or rc[3] <= rc[1]: return {"ok": False, "reason": "zoomcard needs a rect"}
            scr = self._screen_for_phys((float(rc[0]) + float(rc[2])) / 2.0, (float(rc[1]) + float(rc[3])) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
            local = QRectF((rc[0] - g.x()) / d, (rc[1] - g.y()) / d, (rc[2] - rc[0]) / d, (rc[3] - rc[1]) / d)
            if self.spot.isVisible(): self.spot.hide(); QApplication.processEvents(); time.sleep(0.05)      # our own dimming stays out of the picture
            pix = scr.grabWindow(0, int(local.x()), int(local.y()), max(1, int(local.width())), max(1, int(local.height())))
            self.spot.show_zoom(scr, local, pix, str(msg.get("label", ""))[:90], max(2.0, min(300.0, float(msg.get("ttl", 40))))); self.home.raise_()
            return {"ok": True}
        if cmd == "model":
            if msg.get("clear"): self.spot.clear(); return {"ok": True}
            if msg.get("turn"): return {"ok": self.spot.turn(msg), "model": self.spot.table.state()}      # the one already showing: view, yaw, pitch, zoom, spin, lab
            spec = {"kind": str(msg.get("kind", "box"))[:12], "dims": {str(k)[:6]: float(v) for k, v in (msg.get("dims") or {}).items() if isinstance(v, (int, float))}, "label": str(msg.get("label", ""))[:80],
                    "hint": str(msg.get("hint", ""))[:90], "colour": [int(v) for v in (msg.get("colour") or [125, 211, 252])][:3],
                    "mesh": str(msg.get("mesh", ""))[:400], "finish": str(msg.get("finish", "matte"))[:12], "id": str(msg.get("id", ""))[:80], "look": str(msg.get("look", ""))[:40] or None,
                    "mat": msg.get("mat") if isinstance(msg.get("mat"), dict) else None, "style": str(msg.get("style", ""))[:400]}
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            self.spot.show_model(scr, spec, max(2.0, min(600.0, float(msg.get("ttl", 60))))); self.home.raise_()
            return {"ok": True}
        if cmd == "sketch":
            # The drawing bubble. It keeps its own list of shapes; ops: open, add (shapes), label (text), undo, clear, close.
            op = str(msg.get("op", "add")); now_shapes = list(self.spot._sketch or [])
            if op == "close" or msg.get("clear"): self.spot.clear(); return {"ok": True}
            if op == "add": now_shapes += [sh for sh in (msg.get("shapes") or []) if isinstance(sh, dict)]
            elif op == "undo" and now_shapes: now_shapes.pop()
            elif op == "clear": now_shapes = []
            elif op == "label":
                text = str(msg.get("text", ""))[:60]
                if now_shapes and not now_shapes[-1].get("label") and now_shapes[-1].get("kind") != "text": now_shapes[-1] = dict(now_shapes[-1], label=text[:40])
                else: now_shapes.append({"kind": "text", "colour": [238, 243, 249], "size": 1.0, "label": text})
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            self.spot.show_sketch(scr, now_shapes[-24:], max(2.0, min(900.0, float(msg.get("ttl", 600))))); self.home.raise_()
            return {"ok": True, "count": len(now_shapes)}
        if cmd == "diagram":
            if msg.get("clear"): self.spot.clear(); return {"ok": True}
            nodes = [{"id": str(n.get("id", k)), "label": str(n.get("label", ""))[:60], "note": str(n.get("note", ""))[:90]} for k, n in enumerate(msg.get("nodes") or []) if isinstance(n, dict) and n.get("label")][:12]
            if not nodes: return {"ok": False, "reason": "diagram needs nodes"}
            ids = {n["id"] for n in nodes}; links = []
            for l in (msg.get("links") or [])[:24]:
                if isinstance(l, (list, tuple)) and len(l) >= 2 and str(l[0]) in ids and str(l[1]) in ids: links.append((str(l[0]), str(l[1]), str(l[2])[:28] if len(l) > 2 and l[2] else ""))
            if not links: links = [(nodes[k]["id"], nodes[k + 1]["id"], "") for k in range(len(nodes) - 1)]      # no arrows given: read it as steps in order
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            self.spot.show_diagram(scr, {"title": str(msg.get("title", ""))[:70], "nodes": nodes, "links": links}, max(2.0, min(300.0, float(msg.get("ttl", 60))))); self.home.raise_()
            return {"ok": True}
        if cmd == "timer":
            # Timers, shown big. Bubbl keeps the time, rings and speaks; this only shows them. end is a time.time() moment.
            op = str(msg.get("op", "start")); tid = str(msg.get("id", "") or "")[:40]
            num = lambda k: float(msg[k]) if isinstance(msg.get(k), (int, float)) else None
            if op == "list": return {"ok": True, "dismissed": self.timers.take_dismissed()}
            if op == "size":
                if str(msg.get("size", "")) not in TIMER_SIZES: return {"ok": False, "reason": "size is normal, big or huge"}
                self.timers.set_size(str(msg["size"])); return {"ok": True}
            if op == "cancel":
                if msg.get("all"): self.timers.cancel()
                else: self.timers.cancel(tid)
                return {"ok": True}
            if not tid: return {"ok": False, "reason": "timer needs an id"}
            if op == "done": self.timers.finish(tid); return {"ok": True}
            if op == "start" or (op == "update" and tid not in self.timers.cards and num("paused_left") is None):
                end = num("end")
                if end is None: return {"ok": False, "reason": "timer start needs end"}
                total = num("total"); self.timers.start(tid, end, total if total else max(1.0, end - time.time()), str(msg.get("label", "") or "")[:60]); return {"ok": True}
            if op == "update": self.timers.update(tid, num("end"), num("total"), num("paused_left")); return {"ok": True}
            return {"ok": False, "reason": "timer op is start, update, done, cancel, size or list"}
        if cmd == "answer":
            # A quick answer on frosted glass beside the bubble. Nothing is dimmed; it fades out after ttl seconds.
            if msg.get("clear"): self.answer.clear(); return {"ok": True}
            title = str(msg.get("title", "") or "")[:160]; text = str(msg.get("text", "") or "")[:3000]
            if not (title.strip() or text.strip()): return {"ok": False, "reason": "answer needs a title or text"}
            try: ttl = max(3.0, min(600.0, float(msg.get("ttl", 30) or 30)))
            except (TypeError, ValueError): ttl = 30.0
            self.answer.show_answer(title, text, str(msg.get("source", "") or "")[:60], str(msg.get("url", "") or "")[:600], str(msg.get("image", "") or "")[:500], ttl)
            return {"ok": True}
        if cmd == "gaze":
            # Eye tracking: a calibration target ("target"), the live gaze marker ("dot"), or neither ("clear"). x, y are raw pixels.
            op = str(msg.get("op", "dot"))
            if op == "clear" or msg.get("clear"): self.gaze_target.clear(); self.gaze_dot.clear(); return {"ok": True}
            try: x, y = float(msg["x"]), float(msg["y"])
            except (KeyError, TypeError, ValueError): return {"ok": False, "reason": "gaze needs x and y"}
            scr = self._screen_for_phys(x, y); g = scr.geometry(); d = scr.devicePixelRatio(); pt = QPointF(g.x() + (x - g.x()) / d, g.y() + (y - g.y()) / d)
            if op == "target":
                try: n, of = int(msg.get("n", 0) or 0), int(msg.get("of", 0) or 0)
                except (TypeError, ValueError): n, of = 0, 0
                self.gaze_target.target(pt, n, of, str(msg.get("text", "") or "")[:80]); return {"ok": True}
            if op == "dot": self.gaze_dot.dot(pt); return {"ok": True}
            return {"ok": False, "reason": "gaze op is target, dot or clear"}
        if cmd == "clips":
            op = str(msg.get("op", "show"))
            if op == "keyboard": self.shelf.open_keyboard(); return {"ok": True, "clips": len(self.shelf.items)}
            if op == "hide": self.shelf.close_shelf()
            elif op == "refresh": self.shelf.reload()
            else: self.shelf.show_shelf()
            return {"ok": True, "clips": len(self.shelf.items)}
        if cmd == "notes":
            op = str(msg.get("op", "show"))
            if op == "hide": self.board.hide()
            elif op == "refresh": self.board.refresh()
            else: self.board.show()
            return {"ok": True, "notes": len(self.board.notes)}
        if cmd == "annotate":
            # Words, arrows, boxes and circles over the screen (raw pixels). Click-through. {"clear": true} takes them off.
            if msg.get("clear"): self.annot.clear(); return {"ok": True}
            raw = [i for i in (msg.get("items") or []) if isinstance(i, dict)][:24]
            if not raw: return {"ok": False, "reason": "annotate needs items"}
            def where(i):
                if isinstance(i.get("rect"), list) and len(i["rect"]) == 4: r = [float(v) for v in i["rect"]]; return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                if isinstance(i.get("to"), list): return float(i["to"][0]), float(i["to"][1])
                return float(i.get("x", 0)), float(i.get("y", 0))
            scr = self._screen_for_phys(*where(raw[0])); g = scr.geometry(); d = scr.devicePixelRatio()
            L = lambda x, y: QPointF((float(x) - g.x()) / d, (float(y) - g.y()) / d)
            items = []
            for i in raw:
                k = str(i.get("kind", "label")); text = str(i.get("text", ""))[:200]; n = int(i.get("n", 0) or 0)
                c = i.get("color"); extra = {"col": QColor(*[max(0, min(255, int(v))) for v in c[:3]]) if isinstance(c, list) and len(c) >= 3 else None,
                                             "w": max(1.0, min(14.0, float(i.get("width", 3.0) or 3.0)))}
                try:
                    if k in ("box", "highlight", "node"): l, t, r, b = [float(v) for v in i["rect"]]; items.append({"kind": k, "rect": QRectF(L(l, t), L(r, b)), "text": text, "n": n, "shape": str(i.get("shape", "round")), **extra})
                    elif k in ("arrow", "line"): items.append({"kind": k, "from": L(*i["from"][:2]), "to": L(*i["to"][:2]), "text": text, "n": n, "edge": bool(i.get("edge")), **extra})
                    elif k in ("circle", "star", "check", "x", "pulse"): items.append({"kind": k, "at": L(i["x"], i["y"]), "r": float(i.get("r", 40)) / d, "ry": float(i.get("ry", i.get("r", 40))) / d, "text": text, "n": n, **extra})
                    elif k in ("label", "text", "caption"): items.append({"kind": k, "at": L(i["x"], i["y"]), "text": text, "n": n, **extra})
                except (KeyError, TypeError, ValueError, IndexError): continue
            self.annot.show_items(scr, items, str(msg.get("title", ""))[:80], max(2.0, min(86400.0, float(msg.get("ttl", 45))))); self.home.raise_()
            return {"ok": True, "shown": len(items)}
        if cmd == "tag":
            self.home.show_tag(str(msg.get("text", "") or ""), msg.get("ttl", 7)); return {"ok": True}
        if cmd == "help":
            # The What I can do window: "open" (optionally searching), "step" (the Try it tour's progress), "done".
            op = str(msg.get("op", "open"))
            if op == "step": self.help.set_step(int(msg.get("n", 0) or 0), int(msg.get("total", 0) or 0), str(msg.get("text", ""))[:200])
            elif op == "done": self.help.tour_done()
            else: self.help.open_popup(str(msg.get("query", "") or "")[:80])
            return {"ok": True}
        if cmd == "read":
            # Read-along: the asked-for sentence filling in as it is heard (see freefall/readalong.py), or clear.
            self.home.show_read(msg if not msg.get("clear") else None); return {"ok": True}
        if cmd == "picks":
            # The buttons beside a question of Bubbl's; an empty list puts them away.
            got = [(str(i[0]), str(i[1])) for i in msg.get("items") or [] if isinstance(i, (list, tuple)) and len(i) == 2]
            if getattr(self, "_picks", None) is None:
                if not got: return {"ok": True}
                from mag.picks import PickRow
                self._picks = PickRow(self.home)
            self._picks.open(got, float(msg.get("ttl", 45) or 45)); return {"ok": True}
        if cmd == "media":
            # A made picture or video in the bubble itself: op show (kind picture|video), busy (being made), clear.
            op = str(msg.get("op", "show")); kind = str(msg.get("kind", "picture")); path = str(msg.get("path", "") or "")
            if op == "show" and not os.path.exists(path): return {"ok": False, "reason": "no such file"}
            ok = self.home.show_media("clear" if op == "clear" else "busy" if op == "busy" else kind, path, str(msg.get("prompt", "") or "")[:600], str(msg.get("note", "") or "")[:200])
            return {"ok": bool(ok)}
        if cmd == "video":
            # The video window: "busy" while Google makes it, "show" a finished MP4, "error" why not.
            op = str(msg.get("op", "show")); prompt = str(msg.get("prompt", "") or "")[:600]; note = str(msg.get("note", "") or "")[:400]
            if op == "busy": self.video.busy(prompt, note)
            elif op == "error": self.video.error(prompt, note)
            else:
                path = str(msg.get("path", "") or "")
                if not os.path.exists(path): return {"ok": False, "reason": "no such video"}
                self.video.show_video(path, prompt)
            return {"ok": True}
        if cmd == "window":
            # A result in a window of its own (the "window" output kind).
            title = str(msg.get("title", "") or "")[:160]; text = str(msg.get("text", "") or "")[:20000]
            if not (title.strip() or text.strip()): return {"ok": False, "reason": "window needs a title or text"}
            self.answer_window.show_window(title, text, str(msg.get("source", "") or "")[:80], str(msg.get("url", "") or "")[:600], str(msg.get("image", "") or "")[:500])
            return {"ok": True}
        if cmd == "lens_shape":
            # Any outline for the lens: a spec (circle, heart, star:7, polygon:6, text:B, svg:<path data>). Returns the spec in use.
            if "shape" not in msg: return {"ok": True, "shape": self._lens_spec()}
            ok, now = self.set_lens_shape(str(msg.get("shape") or "circle"))
            return {"ok": ok, "shape": now} if ok else {"ok": False, "reason": "could not draw that shape", "shape": now}
        if cmd == "picture":
            # The Make a picture window. "show": a finished picture; "busy": being made now; "error": why not; "open"/"pick": ready to type.
            op = str(msg.get("op", "show")); path = str(msg.get("path", "") or ""); prompt = str(msg.get("prompt", "") or "")[:600]
            note = str(msg.get("note", "") or "")[:400]; ref = str(msg.get("ref", "") or "")
            self.picture.open_panel(prompt, "" if op in ("show", "busy", "error") else note, ref if ref else (None if op in ("open", "pick") else ""), activate=op in ("open", "pick"))
            if op == "busy": self.picture.busy(prompt)
            elif op == "error": self.picture.show_error(note or "I couldn't make that picture.")
            elif op == "show":
                if not os.path.exists(path): return {"ok": False, "reason": "no such picture"}
                self.picture.show_result(path, prompt, note)
            elif op == "pick": QTimer.singleShot(200, self.picture._from_file)
            return {"ok": True}
        if cmd == "panel":
            if msg.get("close"): self.panel.hide()
            else: self.panel.open(str(msg.get("page", "settings")), msg.get("section"))
            return {"ok": True}
        if cmd == "focus":
            if self._is_active: return {"ok": False, "reason": "user is zooming"}   # the person always wins
            self.spot.clear()                                                        # it is acting now, not pointing things out
            if self.home.alive and self.home.docked: self.home.wake()   # pop out of the taskbar to do the job
            rect = msg.get("rect")
            if rect is not None: rect = [float(v) for v in rect][:4]; rect = rect if len(rect) == 4 and rect[2] > rect[0] and rect[3] > rect[1] else None
            if "x" in msg and "y" in msg: tx, ty = float(msg["x"]), float(msg["y"])
            elif rect: tx, ty = (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0
            else: return {"ok": False, "reason": "focus needs x,y or rect"}
            color = QColor(str(msg.get("color", AI_COLOR)))
            if not color.isValid(): color = QColor(AI_COLOR)
            zoom = msg.get("zoom"); zoom = max(1.2, min(15.0, float(zoom))) if zoom else None
            hold = max(0.3, min(30.0, float(msg.get("hold", 2.5))))
            self._ai = {"tx": tx, "ty": ty, "rect": rect, "zoom": zoom, "label": str(msg.get("label", ""))[:120],
                        "color": color, "until": time.monotonic() + hold, "boost": max(1.0, min(3.0, float(msg.get("boost", 1.0) or 1.0))),
                        "ripple": time.monotonic() if msg.get("ripple") else None}
            return {"ok": True}
        return {"ok": False, "reason": "unknown cmd"}

    def _screen_for_phys(self, x, y):
        # Qt keeps each screen's origin in native pixels and its size in logical ones.
        for s in QGuiApplication.screens():
            g = s.geometry(); d = s.devicePixelRatio()
            if g.x() <= x < g.x() + g.width() * d and g.y() <= y < g.y() + g.height() * d: return s
        return QGuiApplication.primaryScreen()

    def _ai_lens(self):
        return self._lens_rw(), float(self.radius)

    def _ai_end(self):
        self._ai = None
        if self._ai_shown:
            dur = time.monotonic() - self._ai_t0
            if dur > 0.3: log_msg(f"AI FOLLOW: {self._ai_frames} frames in {dur:.1f}s, {self._ai_frames / dur:.0f} fps, paint {self._ai_paint_ms / max(1, self._ai_frames):.1f} ms, native {self._prof[0] * 1000 / max(1, self._ai_frames):.1f} ms, home {self._prof[1] * 1000 / max(1, self._ai_frames):.1f} ms, timer {self.timer.interval()} ms")
            self._ai_shown = False; self.live.hide(); self.hide(); self.update_tray(False)
            self.update_window_size(); self.apply_timer_rate()
        self.home.set_traveller(None, 0)

    def _ai_home(self):
        """Where the pointer bubble lives when idle: Bubbl's home bubble (raw pixels), if it is showing."""
        pt = self.home.socket_global()
        if pt is None: return None
        scr = QGuiApplication.screenAt(QPoint(int(pt.x()), int(pt.y()))) or QGuiApplication.primaryScreen(); sg = scr.geometry(); d = scr.devicePixelRatio()
        return sg.x() + (pt.x() - sg.x()) * d, sg.y() + (pt.y() - sg.y()) * d

    def _card_raw(self):
        """The bubble's drawn card in raw screen pixels [l, t, r, b] (None when hidden), and the screen's work area."""
        c = getattr(self.home, "_card", None)
        if c is None or not self.home.isVisible(): return None
        scr = QGuiApplication.screenAt(c.center().toPoint()) or QGuiApplication.primaryScreen(); g = scr.geometry(); d = scr.devicePixelRatio(); a = getattr(self.home, "_work_override", None) or scr.availableGeometry()
        raw = lambda x, y: [int(g.x() + (x - g.x()) * d), int(g.y() + (y - g.y()) * d)]
        return {"card": raw(c.left(), c.top()) + raw(c.right(), c.bottom()), "work": raw(a.left(), a.top()) + raw(a.right() + 1, a.bottom() + 1)}

    def _ai_release(self):
        # Don't just vanish: shrink back into a small bubble and return to the status bubble.
        if self._ai is None or not self._ai_shown: self._ai_end(); return
        home = self._ai_home() or tuple(self._ai_pos)
        self._ai = {"tx": home[0], "ty": home[1], "rect": None, "zoom": None, "label": "", "color": QColor(AI_COLOR),
                    "until": time.monotonic() + 0.9, "ripple": None, "back": True}

    def _ai_tick(self):
        a = self._ai; back = bool(a.get("back")); scr = self._screen_for_phys(a["tx"], a["ty"]); scale = scr.devicePixelRatio() if scr else 1.0
        rw, rh = self._ai_lens(); dw, dh = int(rw * 2 * scale), int(rh * 2 * scale)   # full lens size in raw pixels
        if a["zoom"]: tz = a["zoom"]
        elif a["rect"]: tz = min(dw * 0.6 / (a["rect"][2] - a["rect"][0]), dh * 0.6 / (a["rect"][3] - a["rect"][1]))  # fit the target in the lens
        else: tz = self.zoom
        boost = a.get("boost", 1.0)                                    # "show me" and "front and centre" look closer
        tz = max(1.3, min(8.0 if boost > 1.0 else 6.0, tz * boost))
        if not self._ai_shown:
            home = self._ai_home(); self._ai_live = bool(self.live.create()); cx, cy = home or cursor_phys()   # the bubble leaves from its socket
            self._ai_bud = (time.monotonic(), float(cx), float(cy)) if home else None; self._ai_glass = False
            self._ai_pos = [float(cx), float(cy)]; self._ai_zoom = tz; self._ai_size = 0.0; self._ai_shown = True; self.update_tray(True)
            cap = 54; self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
            self.setFixedSize(max(int(rw * 2 + 100), 560), int(rh * 2 + 100 + cap * 2))
            self.show(); self.raise_()
            if self._ai_live: self.live.exclude([int(self.winId()), int(self.water.winId()), int(self.home.winId()), int(self.spot.winId())])
            self.timer.setInterval(2)   # the magnifier call below waits for the next screen refresh, so that is what paces us
            self._ai_last = time.monotonic(); self._ai_frames = 0; self._ai_t0 = self._ai_last; self._ai_paint_ms = 0.0; self._prof = [0.0, 0.0]; self._ai_hist = []; self._ai_native = (cx, cy, 1.1)
        # Travel as a small bubble, then swell into the lens on arrival (and the reverse on the way home).
        dist = math.hypot(a["tx"] - self._ai_pos[0], a["ty"] - self._ai_pos[1])
        now = time.monotonic(); steps = max(0.25, min(6.0, (now - self._ai_last) * 60.0)); self._ai_last = now; self._ai_frames += 1
        ease = lambda rate: 1 - (1 - rate) ** steps   # same speed on screen whatever the frame rate
        bud = self._ai_bud
        if bud is not None and not back and now - bud[0] < BUD_TIME:
            # Budding: it swells out of the home bubble toward the target and the neck stretches until it snaps.
            u = (now - bud[0]) / BUD_TIME; e = u * u * (3 - 2 * u); L = max(1.0, math.hypot(a["tx"] - bud[1], a["ty"] - bud[2]))
            out = min(L, (self.home.R + 15.0 * 3.0) * scale) * e
            self._ai_pos = [bud[1] + (a["tx"] - bud[1]) / L * out, bud[2] + (a["ty"] - bud[2]) / L * out]
        else:
            k = ease(0.17)
            for i, t in ((0, a["tx"]), (1, a["ty"])):
                self._ai_pos[i] += (t - self._ai_pos[i]) * k
                if abs(t - self._ai_pos[i]) < 0.5: self._ai_pos[i] = t
        want = 0.0 if (back or dist > dh * 0.55) else 1.0
        self._ai_size += (want - self._ai_size) * ease(0.2 if want < self._ai_size else 0.13)
        if abs(want - self._ai_size) < 0.004: self._ai_size = want
        if back and dist < 6 and self._ai_size < 0.04: self._ai_end(); return   # back in its socket
        self._ai_zoom = tz   # zoom is set once per target, never animated: every magnifier call costs a whole screen refresh
        sz = self._ai_size; r0 = 15.0 * scale; px, py = self._ai_pos; self._ai_scale = scale
        cw = int(r0 * 2 + (dw - r0 * 2) * sz); ch = int(r0 * 2 + (dh - r0 * 2) * sz)
        self._ai_zc = self._ai_zoom
        self._ai_cur = (cw / scale / 2.0, ch / scale / 2.0)
        # The glass is clipped a hair inside the painted rim, and the rim is painted in this same tick
        # (repaint, not update), so the two never drift apart while the bubble is changing size.
        # The painted overlay reaches the screen a couple of frames after the native glass does, so the glass
        # follows a short history instead: the oldest position, and the smallest recent size. It can then only
        # ever sit inside the rim, never peek out around it while the bubble is moving or changing size.
        self._ai_hist = (self._ai_hist + [(int(px), int(py), cw, ch, self._ai_zc)])[-AI_LAG:]
        hx, hy, _, _, hz = self._ai_hist[0]; self._ai_native = (hx, hy, hz); hw = min(h[2] for h in self._ai_hist); hh = min(h[3] for h in self._ai_hist)
        t_a = time.perf_counter()
        if self._ai_live:
            # The glass only exists once the bubble starts to open. A tiny pointer bubble is just painted skin:
            # the glass would cut a hole in the home bubble it is leaving, and skipping it keeps travel at full frame rate.
            glass = sz > 0.1
            if glass: self.live.update(hx, hy, dw, dh, hz, circle=self._lens_kind(), clip=(hw - int(4 * scale), hh - int(4 * scale)))
            else: time.sleep(0.004)
            if glass != self._ai_glass:
                self._ai_glass = glass
                if glass: self.live.show(); self.raise_()
                else: self.live.hide()
        g = scr.geometry(); lx = g.x() + (px - g.x()) / scale; ly = g.y() + (py - g.y()) / scale
        self._ai_cap_above = (ly + self._ai_cur[1] + 60) > (g.y() + g.height())   # no room under the lens -> caption goes on top
        t_b = time.perf_counter(); self.home.set_traveller(QPointF(lx, ly), self._ai_cur[0]); t_c = time.perf_counter()
        self._prof[0] += t_b - t_a; self._prof[1] += t_c - t_b
        self.move(int(lx - self.width() / 2.0), int(ly - self.height() / 2.0)); t_p = time.perf_counter(); self.repaint(); self._ai_paint_ms += (time.perf_counter() - t_p) * 1000

    def _paint_ai(self):
        a = self._ai
        if a is None: return
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2.0, self.height() / 2.0); rw, rh = self._ai_cur; sz = self._ai_size; color = a["color"]; nobrush = Qt.BrushStyle.NoBrush
        now = time.monotonic(); phase = now * 0.05; openness = max(0.0, min(1.0, (sz - 0.55) / 0.45))   # 0 while a bubble, 1 when fully a lens
        path = QPainterPath()
        kind = self._lens_kind()
        if kind is True or (isinstance(kind, str) and sz < 0.5): path.addEllipse(center, rw, rh)            # any shape travels as a round bubble and opens into its outline
        elif isinstance(kind, str): path = self._lens_outline(center, rw, rh)
        else: path.addRoundedRect(center.x() - rw, center.y() - rh, rw * 2, rh * 2, min(rw, rh) * (1 - sz) * 0.9 + 2, min(rw, rh) * (1 - sz) * 0.9 + 2)
        if a["rect"] and openness > 0:
            # Translucent marker on the target, drawn where the magnified control appears.
            # It is placed from what the glass is showing right now, then shifted by how far the glass trails the bubble.
            nx, ny, nz = self._ai_native if self._ai_live else (self._ai_pos[0], self._ai_pos[1], 1.0); sc = max(0.1, self._ai_scale); z = nz / sc
            px, py = self._ai_pos; l, t, r, b = a["rect"]; ox, oy = (nx - px) / sc, (ny - py) / sc
            box = QRectF(center.x() + ox + (l - nx) * z, center.y() + oy + (t - ny) * z, (r - l) * z, (b - t) * z).adjusted(-5, -5, 5, 5)
            edge = QColor(color); edge.setAlpha(int(120 * openness)); fill = QColor(color); fill.setAlpha(int(30 * openness)); soft = QColor(color); soft.setAlpha(int(34 * openness))
            p.save()
            if self._ai_live: p.setClipPath(path)
            p.setPen(QPen(soft, 9)); p.setBrush(nobrush); p.drawRoundedRect(box, 10, 10)          # soft halo
            p.setPen(QPen(edge, 2.2)); p.setBrush(QBrush(fill)); p.drawRoundedRect(box, 10, 10)   # see-through edge and fill
            p.restore()
        if a["ripple"] is not None:
            # A click lands like a drop: two quick rings spread from the middle of the lens.
            p.save(); p.setClipPath(path); p.setBrush(nobrush)
            for delay in (0.0, 0.09):
                u = (now - a["ripple"] - delay) / 0.42
                if 0 < u < 1:
                    R = 8 + rh * 0.95 * (1 - (1 - u) ** 3); fade = 1 - u
                    p.setPen(QPen(QColor(255, 255, 255, int(210 * fade)), 3)); p.drawEllipse(center, R, R)
                    p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), int(120 * fade)), 9)); p.drawEllipse(center, R + 5, R + 5)
            p.restore()
        # Skin: clear glass with oil-film colour hugging the rim, and light on it. While the pointer is still
        # joined to the home bubble, that window draws the whole blob, so nothing is drawn here.
        if not (self.home.bridging and sz < 0.3):
            paint_oil(p, path, center, min(rw, rh), phase + now * 0.2 * (1 - sz), dark=0.0, smoke=max(0.0, 1 - sz * 2.2))
            oil_glare(p, center.x(), center.y(), rw, rh, lens=sz)
        if a["label"] and openness > 0:
            # Caption: a bubble tinted dark so the words read. Sized to the text, which is elided to fit the window.
            font = QFont("Segoe UI", 11); font.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(font)
            text = fm.elidedText(a["label"], Qt.TextElideMode.ElideRight, self.width() - 80)
            w = fm.horizontalAdvance(text) + 48; h = fm.height() + 20
            y = center.y() - rh - 14 - h if self._ai_cap_above else center.y() + rh + 14
            text_capsule(p, QRectF(center.x() - w / 2.0, y, w, h), text, font, phase, openness)

    def tick(self):
        try:
            is_down = any(is_key_pressed(int(key)) for key in self.activation_keys)
            if self._ai is not None:
                # AI Follow yields the moment the person holds their own zoom key, and expires on its own.
                if is_down: self._ai_end()
                elif not self._is_active:
                    if time.monotonic() > self._ai["until"]:
                        if self._ai.get("back") or not self._ai_shown: self._ai_end()
                        else: self._ai_release()   # shrink back to a bubble and drift home
                    if self._ai is not None: self._ai_tick(); return
            
            if is_down and not self._is_active:
                self._is_active = True; self.update_tray(True)
                # LIVE mode uses the native Magnification window; fall back to snapshot if it can't start.
                self._live_active = (self.capture_mode == CAP_LIVE and self.live.create())
                if self._live_active:
                    self.live.show(); self.apply_timer_rate(); self.live.exclude([int(self.winId()), int(self.water.winId()), int(self.home.winId()), int(self.spot.winId())])
                    # Qt window rides on top as a transparent overlay drawing the border + pointer marker.
                    self.update_window_size(); self.show(); self.raise_()
                    if self.pointer_style != STYLE_NORMAL: self.toggle_global_cursor(True)
                else:
                    self._use_cache = (self.capture_mode != CAP_STEALTH)  # snapshot for PRESENTATION or failed-LIVE
                    if self._use_cache:
                        screen = QGuiApplication.screenAt(QCursor.pos())
                        if not screen: screen = QGuiApplication.primaryScreen()
                        self._cache_rect = screen.geometry(); self._cache = screen.grabWindow(0)
                        # Work in raw device pixels: a DPR-tagged pixmap makes drawPixmap mis-scale
                        # the source rect, shoving the image up-left on scaled (e.g. 150%) displays.
                        self._cache.setDevicePixelRatio(1.0)
                    self.update_window_size(); self.show(); self.raise_()
                    if self.pointer_style != STYLE_NORMAL: self.toggle_global_cursor(True)
            elif not is_down and self._is_active:
                self._is_active = False; self.update_tray(False); self.hide(); self.live.hide()
                self._cache = None; self._live_active = False; self.apply_timer_rate()
                if self.pointer_style != STYLE_NORMAL: self.toggle_global_cursor(False)
            
            if is_down:
                changed = False; k0 = is_key_pressed(VK_0) or is_key_pressed(VK_NUM0)
                if k0 and not self._last_0: self.pointer_style = (self.pointer_style + 1) % 4; changed = True; self.force_cursor_update()
                self._last_0 = k0
                k1 = is_key_pressed(VK_1) or is_key_pressed(VK_NUM1)
                if k1 and not self._last_1: self.border_color = QColor(0,0,0,0) if self.border_color.alpha() != 0 else QColor("#FFFFFF"); changed = True
                self._last_1 = k1
                k2 = is_key_pressed(VK_2) or is_key_pressed(VK_NUM2)
                if k2 and not self._last_2: self.border_color = QColor(RAINBOW_COLORS[self.color_cycle_idx]); self.color_cycle_idx = (self.color_cycle_idx + 1) % len(RAINBOW_COLORS); changed = True
                self._last_2 = k2
                k3 = is_key_pressed(VK_3) or is_key_pressed(VK_NUM3)
                if k3 and not self._last_3: self.border_color = QColor("#000000"); changed = True
                self._last_3 = k3
                k4 = is_key_pressed(VK_4) or is_key_pressed(VK_NUM4)
                if k4 and not self._last_4: self.shape = (self.shape + 1) % 3 if not self.lens_shape else SHAPE_CIRCLE; self.lens_shape = ""; changed = True; self.update_window_size()
                self._last_4 = k4
                k8 = is_key_pressed(VK_8) or is_key_pressed(VK_NUM8)
                if k8 and not self._last_8: self.spotlight_enabled = not self.spotlight_enabled; changed = True; self.update_window_size()
                self._last_8 = k8
                if is_key_pressed(VK_UP): self.zoom = min(15.0, self.zoom + 0.05); changed = True
                if is_key_pressed(VK_DOWN): self.zoom = max(1.1, self.zoom - 0.05); changed = True
                if is_key_pressed(VK_RIGHT): self.radius = min(600, self.radius + 3); self.update_window_size(); changed = True
                if is_key_pressed(VK_LEFT): self.radius = max(50, self.radius - 3); self.update_window_size(); changed = True
                if changed: self.save_settings(); self.settings_window.refresh_ui()

            if not is_down: return

            if self._live_active:
                # Live mode: drive the native Magnification window in raw screen pixels (any DPI).
                cx, cy = self.live.cursor_phys()
                scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
                scale = scr.devicePixelRatio() if scr else 1.0
                rw = self._lens_rw()
                self.live.update(cx, cy, int(rw * 2 * scale), int(self.radius * 2 * scale), self.zoom, circle=self._lens_kind())
                # Just move the transparent overlay each frame; only repaint it when its look changed.
                pos = QCursor.pos(); self.move(int(pos.x() - self.width() / 2.0), int(pos.y() - self.height() / 2.0))
                if changed: self.update()
                return

            pos = QCursor.pos(); self.move(int(pos.x() - self.width() / 2.0), int(pos.y() - self.height() / 2.0))
            rw = int(self._lens_rw())
            ocw, och = int((rw * 2) / self.zoom), int((self.radius * 2) / self.zoom)   # logical capture region
            gx, gy = pos.x() - (ocw / 2.0), pos.y() - (och / 2.0)                       # logical top-left (global coords)
            self._frac = (0.0, 0.0, 1.0, 1.0); self.pix = None

            if self._use_cache and self._cache:
                # Auto-detect scale = physical cache pixels per logical pixel. This equals the
                # monitor's display scaling, measured directly, so it works on ANY screen/DPI.
                gw, gh = self._cache_rect.width(), self._cache_rect.height()
                sc_x = (self._cache.width() / gw if gw else 1.0) * self.dpi_trim
                sc_y = (self._cache.height() / gh if gh else 1.0) * self.dpi_trim
                px = (gx - self._cache_rect.x()) * sc_x + self.pull_x
                py = (gy - self._cache_rect.y()) * sc_y + self.pull_y
                pw, ph = ocw * sc_x, och * sc_y
                cw, ch = float(self._cache.width()), float(self._cache.height())
                # Clamp source rect to the cache bounds so we never copy off the edge (= no bending).
                vx0, vy0 = max(0.0, px), max(0.0, py)
                vx1, vy1 = min(cw, px + pw), min(ch, py + ph)
                if vx1 - vx0 >= 1.0 and vy1 - vy0 >= 1.0 and pw > 0 and ph > 0:
                    self.pix = self._cache.copy(int(vx0), int(vy0), int(vx1 - vx0), int(vy1 - vy0))
                    # Where this valid slice sits within the lens (rest stays black).
                    self._frac = ((vx0 - px) / pw, (vy0 - py) / ph, (vx1 - vx0) / pw, (vy1 - vy0) / ph)
            else:
                # Live capture from whichever monitor the cursor is on (multi-monitor safe).
                screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
                if screen and ocw > 0 and och > 0:
                    geo = screen.geometry()
                    vx0, vy0 = max(float(geo.x()), gx), max(float(geo.y()), gy)
                    vx1 = min(float(geo.x() + geo.width()), gx + ocw)
                    vy1 = min(float(geo.y() + geo.height()), gy + och)
                    if vx1 - vx0 >= 1.0 and vy1 - vy0 >= 1.0:
                        self.pix = screen.grabWindow(0, int(vx0), int(vy0), int(vx1 - vx0), int(vy1 - vy0))
                        self.pix.setDevicePixelRatio(1.0)  # keep source-rect math in raw device pixels
                        self._frac = ((vx0 - gx) / ocw, (vy0 - gy) / och, (vx1 - vx0) / ocw, (vy1 - vy0) / och)
            self.update()
        except Exception as e: log_msg(f"TICK ERROR: {e}")

    def paintEvent(self, event):
        if self._ai_shown and not self._is_active:
            try: self._paint_ai()
            except Exception as e: log_msg(f"AI PAINT ERROR: {e}")
            return
        if not self._is_active: return
        try:
            if self._live_active:
                # Overlay only: the magnified image comes from the native window beneath; here we
                # paint just the colored border ring + pointer marker over a fully transparent center.
                p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
                center = QPointF(self.width()/2.0, self.height()/2.0)
                rw = self._lens_rw(); rh = float(self.radius)
                path = self._lens_outline(center, rw, rh)
                paint_oil(p, path, center, min(rw, rh), time.monotonic() * 0.05, dark=0.0); oil_glare(p, center.x(), center.y(), rw, rh, lens=1.0)   # the lens is a bubble
                if self.border_color.alpha() != 0: p.setPen(QPen(self.border_color, 5)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
                if self.pointer_style == STYLE_LASER: p.setBrush(QBrush(QColor(255, 0, 0, 200))); p.setPen(QPen(QColor(255, 255, 255, 150), 2)); p.drawEllipse(center, 5, 5); p.setPen(QPen(QColor(255, 0, 0, 100), 10)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(center, 8, 8)
                elif self.pointer_style == STYLE_CROSSHAIR: p.setPen(QPen(self.border_color, 2)); l = 20; p.drawLine(center + QPointF(-l, 0), center + QPointF(l, 0)); p.drawLine(center + QPointF(0, -l), center + QPointF(0, l)); p.drawEllipse(center, 10, 10)
                return
            if self.pix is None: return
            p = QPainter(self); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            center = QPointF(self.width()/2.0, self.height()/2.0); rw, rh = self._lens_rw(), float(self.radius); path = self._lens_outline(center, rw, rh)
            if self.spotlight_enabled: p.fillRect(self.rect(), QColor(0, 0, 0, 180)); p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear); p.drawPath(path); p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setClipPath(path); p.fillRect(self.rect(), QColor(0, 0, 0, 255))
            fx, fy, fw, fh = self._frac; lx, ly, lw, lh = center.x() - rw, center.y() - rh, rw * 2, rh * 2
            p.drawPixmap(QRectF(lx + fx * lw, ly + fy * lh, fw * lw, fh * lh), self.pix, QRectF(0, 0, self.pix.width(), self.pix.height()))
            p.setClipping(False); paint_oil(p, path, center, min(rw, rh), time.monotonic() * 0.05, dark=0.0); oil_glare(p, center.x(), center.y(), rw, rh, lens=1.0)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(self.border_color, 5)); p.drawPath(path)
            if self.pointer_style == STYLE_LASER: p.setBrush(QBrush(QColor(255, 0, 0, 200))); p.setPen(QPen(QColor(255, 255, 255, 150), 2)); p.drawEllipse(center, 5, 5); p.setPen(QPen(QColor(255, 0, 0, 100), 10)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(center, 8, 8)
            elif self.pointer_style == STYLE_CROSSHAIR: p.setPen(QPen(self.border_color, 2)); l = 20; p.drawLine(center + QPointF(-l, 0), center + QPointF(l, 0)); p.drawLine(center + QPointF(0, -l), center + QPointF(0, l)); p.drawEllipse(center, 10, 10)
        except Exception as e: log_msg(f"PAINT ERROR: {e}")

def main():
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"): QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    set_dpi_aware(); restore_cursors(); mac_app_name(); app = QApplication(sys.argv); app.setWindowIcon(get_bubbl_icon())
    if sys.platform == "darwin": app.setApplicationName("Bubbl")       # the menu bar's name for it (Windows unchanged)
    keep_tool_windows_shown(app); mac_menu_bar_only()
    if "--make-icon" in sys.argv:   # render the bubble logo to a PNG (used by the installer build)
        bubble_pixmap(512, 1.3).save(sys.argv[sys.argv.index("--make-icon") + 1], "PNG"); return
    # Single-instance guard: if create() fails, another copy is already running -> exit
    # (otherwise multiple magnifiers stack and overlapping lenses flicker/bend at edges).
    if sys.platform == "win32":
        shared_mem = QSharedMemory(APP_ID + os.environ.get("FREEFALL_PORT", ""))
        claimed = shared_mem.create(1)
    else:
        # Elsewhere Qt's shared memory outlives a lens that was stopped (macOS keeps the segment), and the next lens would
        # think one is still running: a file lock instead, which the system lets go of when the process ends.
        from platforms import P
        shared_mem = P.claim_single("OKZoomer" + os.environ.get("FREEFALL_PORT", ""))
        claimed = shared_mem is not None
    if not claimed:
        log_msg("Another instance is already running. Exiting.")
        sys.exit(0)
    app.setQuitOnLastWindowClosed(False); app.aboutToQuit.connect(restore_cursors)
    try: m = Magnifier(); sys.exit(app.exec())
    except Exception as e: log_msg(f"FATAL ERROR: {e}"); restore_cursors()

if __name__ == "__main__":
    main()

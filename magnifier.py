import sys
import ctypes
from ctypes import wintypes
import traceback
import os
import time
import winreg
import json
import re
import math
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                             QLabel, QSlider, QPushButton, QColorDialog,
                             QSystemTrayIcon, QMenu, QFrame, QCheckBox, QRadioButton,
                             QButtonGroup, QScrollArea, QTabWidget, QStackedWidget, QLineEdit, QComboBox, QFileDialog)
from PyQt6.QtCore import (Qt, QTimer, QPoint, QPointF, QRect, QRectF, QSettings, QSharedMemory, QUrl, QProcess)
from PyQt6.QtGui import (QPolygonF, QPainter, QBrush, QPen, QColor, QPixmap, QImage, QFont, QFontMetrics, QTransform,
                         QConicalGradient, QLinearGradient, QRadialGradient,
                         QPainterPath, QPainterPathStroker, QCursor, QAction, QIcon, QGuiApplication, QDesktopServices)
from PyQt6.QtNetwork import QUdpSocket, QHostAddress
try: from PyQt6.QtSvg import QSvgRenderer
except Exception: QSvgRenderer = None      # no icons then; everything else works

# ==========================================
# 1. CONSTANTS
# ==========================================
APP_NAME = "OK Zoomer Live"
APP_ID = "RandoTechNerd.OKZoomer.Live.V4"
LOG_FILE = "OK_ZOOMER_LOG.txt"
VERSION = "v4.0"

VK_ALT, VK_SHIFT, VK_MBUTTON = 0x12, 0x10, 0x04
VK_UP, VK_DOWN, VK_LEFT, VK_RIGHT = 0x26, 0x28, 0x25, 0x27
VK_COMMA, VK_PERIOD, VK_C, VK_SLASH, VK_CONTROL = 0xBC, 0xBE, 0x43, 0xBF, 0x11
VK_0, VK_1, VK_2, VK_3, VK_4, VK_8 = 0x30, 0x31, 0x32, 0x33, 0x34, 0x38
VK_NUM0, VK_NUM1, VK_NUM2, VK_NUM3, VK_NUM4, VK_NUM8 = 0x60, 0x61, 0x62, 0x63, 0x64, 0x68

STYLE_NORMAL, STYLE_HIDDEN, STYLE_LASER, STYLE_CROSSHAIR = 0, 1, 2, 3
CAP_STEALTH, CAP_PRESENTATION, CAP_LIVE = 0, 1, 2
SHAPE_CIRCLE, SHAPE_SQUARE, SHAPE_RECTANGLE = 0, 1, 2

# AI Follow: local apps (e.g. the Bubbl voice steerer) send JSON datagrams to this UDP port on
# 127.0.0.1 to point the lens at something. See freefall/README.md for the message format.
REMOTE_PORT = int(os.environ.get("FREEFALL_PORT", 47800))   # FREEFALL_PORT lets a second copy run beside an installed one, for testing
BUD_TIME = 0.34   # seconds the pointer bubble takes to pull away from the home bubble
AI_LAG = 3   # frames the native lens trails the painted bubble (see _ai_tick)
AI_COLOR = "#7DD3FC"   # the pale blue accent from the VidShrink page
HUD_COLORS = {"listening": "#7DD3FC", "heard": "#C4B5FD", "working": "#FFD9A8", "idle": "#8D9BB0"}
# How visible Bubbl is while it works: the "presence" setting, 0 to 4.
FF_PRESENCE = ("Out of sight: works in the background and tells you when it is done",
               "Quiet: stays where you are and says each step in the bubble",
               "Normal: brings the app forward and points at what it presses",
               "Show me: zooms in closer and ripples on every step",
               "Front and centre: fills the screen, biggest zoom, nothing missed")
FF_MODELS = (("Opus 5.5 (balanced)", "claude-opus-5-5"), ("Fable 5.2 (most capable)", "claude-fable-5-2"), ("Haiku 5.5 (fastest)", "claude-haiku-5-5"))
# One slider from fastest to most careful. Each stop sets the knobs that already exist, so they can still be changed one at a time.
FF_SPEED = (("Fastest: no pause before clicks, quick listening, the fastest model, least checking",
             {"pace": "fast", "careful_speech": False, "fast_lane": True, "model": "claude-haiku-5-5", "effort": "low"}),
            ("Quick: barely pauses, quick listening, a quick model for short requests",
             {"pace": "fast", "careful_speech": False, "fast_lane": True, "model": "claude-opus-5-5", "effort": "low"}),
            ("Balanced: shows each step, careful listening, quick model only for short requests",
             {"pace": "show", "careful_speech": True, "fast_lane": True, "model": "claude-opus-5-5", "effort": "low"}),
            ("Careful: shows each step, careful listening, the main model for everything, thinks a little longer",
             {"pace": "show", "careful_speech": True, "fast_lane": False, "model": "claude-opus-5-5", "effort": "medium"}),
            ("Most accurate: the most capable model, thinks longest, slowest and costs the most",
             {"pace": "show", "careful_speech": True, "fast_lane": False, "model": "claude-fable-5-2", "effort": "high"}))
# Spoken replies. The Windows voice needs nothing; the others are natural voices that run on this PC (fetched once, about 115 MB).
FF_VOICES = (("Windows voice (built in, nothing to fetch)", "windows"), ("Deep narrator: low, slow and warm", "deep"),
             ("Warm companion: soft, close and friendly", "warm"), ("Bright helper: clear and upbeat", "bright"),
             ("Storyteller: calm British, rich and even", "storyteller"), ("Gentle guide: soft British, light and kind", "gentle"))
# What a click on the bubble does. Right-click is always the quick menu.
FF_CLICKS = (("Mute or unmute", "mute"), ("Pause, or carry on", "pause"), ("Open the quick menu", "menu"), ("Open Settings", "settings"),
             ("Show my sticky notes", "notes"), ("Show my clips", "clips"), ("Take a screenshot", "screenshot"), ("Read this page to me", "read"),
             ("Stop what it is doing", "stop"), ("Nothing", "none"))
FF_CLICK_DEFAULTS = {"click_double": "mute", "click_triple": "pause", "click_middle": "notes"}
INK, INK_TEXT = (6, 8, 12), "#EEF3F9"   # VidShrink's near-black and its off-white text

RAINBOW_COLORS = ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#4B0082", "#9400D3", "#FFC0CB", "#39FF14"]

GetAsyncKeyState = ctypes.windll.user32.GetAsyncKeyState

def log_msg(msg):
    try:
        with open(LOG_FILE, "a") as f: f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except: pass

def is_key_pressed(vk):
    try: return bool(GetAsyncKeyState(int(vk)) & 0x8000)
    except: return False

def cursor_phys():
    pt = wintypes.POINT(); ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)); return pt.x, pt.y

class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

def protect(text):
    """Encrypt a secret so only this Windows account on this PC can read it back (Windows DPAPI). Returns hex."""
    raw = text.encode("utf-8"); src = _BLOB(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char))); out = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)): return ""
    data = ctypes.string_at(out.pbData, out.cbData); ctypes.windll.kernel32.LocalFree(out.pbData); return data.hex()

def ff_dir():
    root = os.environ.get("APPDATA") or os.path.expanduser("~"); d = os.path.join(root, "Bubbl")
    if not os.path.isdir(d) and os.path.isdir(os.path.join(root, "FreeFall")):          # renamed from FreeFall: copy its folder across once
        import shutil; tmp = d + ".moving-%d" % os.getpid()
        try: shutil.copytree(os.path.join(root, "FreeFall"), tmp, ignore=shutil.ignore_patterns("*.tmp", "log.txt")); os.rename(tmp, d)
        except OSError: shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(d, exist_ok=True); return d

def ff_load():
    try:
        with open(os.path.join(ff_dir(), "settings.json"), encoding="utf-8") as f: return json.load(f)
    except: return {}

def ff_save(changes):
    cfg = ff_load(); cfg.update(changes)
    try:
        with open(os.path.join(ff_dir(), "settings.json"), "w", encoding="utf-8") as f: json.dump(cfg, f, indent=2)
    except Exception as e: log_msg(f"Bubbl settings save error: {e}")

if getattr(sys, "frozen", False): LOG_FILE = os.path.join(ff_dir(), "log.txt")   # the install folder may not be writable

def set_dpi_aware():
    try: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except:
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except:
            try: ctypes.windll.user32.SetProcessDPIAware()
            except: pass

def restore_cursors(): ctypes.windll.user32.SystemParametersInfoW(0x0057, 0, None, 0)

def create_blank_cursor():
    and_mask = (ctypes.c_ubyte * 128)(*(0xFF for _ in range(128)))
    xor_mask = (ctypes.c_ubyte * 128)(*(0x00 for _ in range(128)))
    return ctypes.windll.user32.CreateCursor(None, 0, 0, 32, 32, and_mask, xor_mask)

def get_magnifier_icon():
    pix = QPixmap(256, 256); pix.fill(Qt.GlobalColor.transparent); p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Draw Handle
    p.setPen(QPen(QColor("#2c3e50"), 20, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(160, 160, 230, 230)
    # Draw Lens
    p.setPen(QPen(QColor("#3498db"), 15))
    p.setBrush(QBrush(QColor(255, 255, 255, 40)))
    p.drawEllipse(30, 30, 150, 150)
    # Draw Shine
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(255, 255, 255, 80)))
    p.drawEllipse(60, 60, 40, 20)
    p.end(); return QIcon(pix)

# ==========================================
# 1b. LIVE MAGNIFIER (Windows Magnification API)
# ==========================================
# Unlike snapshot Presentation mode, this updates every frame (no freeze on video) and the OS
# automatically excludes the magnifier's own window from the captured source, so there is no
# hall-of-mirrors recursion even though OBS/Zoom can see the lens normally.
_LRESULT = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long
_WNDPROCTYPE = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM)

class WNDCLASSEX(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("style", ctypes.c_uint), ("lpfnWndProc", _WNDPROCTYPE),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]

class MAGTRANSFORM(ctypes.Structure):
    _fields_ = [("v", ctypes.c_float * 9)]

class WinLiveMagnifier:
    _CLASS_NAME = "OKZoomerLiveHostClass"

    def __init__(self):
        self.hwnd_host = None; self.hwnd_mag = None; self._wndproc = None
        self._class_atom = None; self._ok = False; self._last_dw = None; self._last_dh = None; self._last_circle = None; self._last_zoom = None; self._last_clip = None

    def _setup(self):
        self.u32 = ctypes.windll.user32; self.g32 = ctypes.windll.gdi32
        self.k32 = ctypes.windll.kernel32; self.mag = ctypes.windll.Magnification
        u, g, k, m = self.u32, self.g32, self.k32, self.mag
        u.CreateWindowExW.restype = wintypes.HWND
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
            wintypes.HINSTANCE, wintypes.LPVOID]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
        u.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]
        u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u.RegisterClassExW.restype = wintypes.ATOM; u.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEX)]
        u.DefWindowProcW.restype = _LRESULT
        u.DefWindowProcW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
        g.CreateEllipticRgn.restype = wintypes.HANDLE; g.CreateRectRgn.restype = wintypes.HANDLE
        k.GetModuleHandleW.restype = wintypes.HMODULE
        m.MagInitialize.restype = wintypes.BOOL
        m.MagSetWindowSource.argtypes = [wintypes.HWND, wintypes.RECT]; m.MagSetWindowSource.restype = wintypes.BOOL
        m.MagSetWindowTransform.argtypes = [wintypes.HWND, ctypes.POINTER(MAGTRANSFORM)]; m.MagSetWindowTransform.restype = wintypes.BOOL
        m.MagSetWindowFilterList.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_int, ctypes.POINTER(wintypes.HWND)]; m.MagSetWindowFilterList.restype = wintypes.BOOL

    def create(self):
        if self._ok and self.hwnd_host: return True
        try:
            self._setup()
            if not self.mag.MagInitialize(): log_msg("LIVE: MagInitialize failed (needs Win10 2004+)"); return False
            hInst = self.k32.GetModuleHandleW(None)
            if self._class_atom is None:
                self._wndproc = _WNDPROCTYPE(lambda h, msg, wp, lp: self.u32.DefWindowProcW(h, msg, wp, lp))
                wc = WNDCLASSEX(); wc.cbSize = ctypes.sizeof(WNDCLASSEX); wc.style = 0
                wc.lpfnWndProc = self._wndproc; wc.hInstance = hInst; wc.lpszClassName = self._CLASS_NAME
                self._class_atom = self.u32.RegisterClassExW(ctypes.byref(wc))
            WS_POPUP = 0x80000000; WS_CLIPCHILDREN = 0x02000000; WS_VISIBLE = 0x10000000; WS_CHILD = 0x40000000
            EX = 0x00000008 | 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000  # TOPMOST|LAYERED|TRANSPARENT|TOOLWINDOW|NOACTIVATE
            self.hwnd_host = self.u32.CreateWindowExW(EX, self._CLASS_NAME, "OKZoomerLive",
                WS_POPUP | WS_CLIPCHILDREN, 0, 0, 400, 400, None, None, hInst, None)
            if not self.hwnd_host: log_msg("LIVE: host create failed"); return False
            self.u32.SetLayeredWindowAttributes(self.hwnd_host, 0, 255, 0x00000002)  # LWA_ALPHA, opaque
            # No MS_SHOWMAGNIFIEDCURSOR: the real OS cursor (hardware, lag-free) stays the only pointer.
            self.hwnd_mag = self.u32.CreateWindowExW(0, "Magnifier", "OKZoomerMagChild",
                WS_CHILD | WS_VISIBLE, 0, 0, 400, 400, self.hwnd_host, None, hInst, None)
            if not self.hwnd_mag: log_msg("LIVE: magnifier child create failed"); return False
            self._ok = True; return True
        except Exception as e:
            log_msg(f"LIVE create error: {e}\n{traceback.format_exc()}"); return False

    def update(self, cx, cy, dw, dh, zoom, circle=True, clip=None):
        # clip=(w, h): show only a centred part of the lens. Lets the lens grow and shrink smoothly
        # by changing just the window region, without resizing the magnifier every frame.
        if not self._ok: return
        try:
            dw = max(20, int(dw)); dh = max(20, int(dh)); hw = dw // 2; hh = dh // 2; zoom = max(1.1, float(zoom))
            SWP_NOACTIVATE = 0x0010; SWP_NOZORDER = 0x0004; SWP_NOSIZE = 0x0001
            resized = (dw != self._last_dw or dh != self._last_dh or circle != self._last_circle)
            # Move the host every frame; only resize host+child+region when the size actually changes.
            # hWndInsertAfter is ignored under SWP_NOZORDER, so z-order isn't recomputed each frame (= smooth).
            flags = SWP_NOACTIVATE | SWP_NOZORDER | (0 if resized else SWP_NOSIZE)
            self.u32.SetWindowPos(self.hwnd_host, wintypes.HWND(0), cx - hw, cy - hh, dw, dh, flags)
            if resized or clip != self._last_clip:
                if resized: self.u32.SetWindowPos(self.hwnd_mag, wintypes.HWND(0), 0, 0, dw, dh, SWP_NOACTIVATE | SWP_NOZORDER)
                cw, ch = (max(4, int(clip[0])), max(4, int(clip[1]))) if clip else (dw, dh); x0 = (dw - cw) // 2; y0 = (dh - ch) // 2
                rgn = self.g32.CreateEllipticRgn(x0, y0, x0 + cw, y0 + ch) if circle else self.g32.CreateRectRgn(x0, y0, x0 + cw, y0 + ch)
                self.u32.SetWindowRgn(self.hwnd_host, rgn, True)  # window takes ownership of rgn
                self._last_dw = dw; self._last_dh = dh; self._last_circle = circle; self._last_clip = clip
            if zoom != self._last_zoom:
                t = MAGTRANSFORM(); t.v[0] = zoom; t.v[4] = zoom; t.v[8] = 1.0
                self.mag.MagSetWindowTransform(self.hwnd_mag, ctypes.byref(t)); self._last_zoom = zoom
            sw = max(1, int(dw / zoom)); sh = max(1, int(dh / zoom))
            self.mag.MagSetWindowSource(self.hwnd_mag, wintypes.RECT(cx - sw // 2, cy - sh // 2, cx - sw // 2 + sw, cy - sh // 2 + sh))
        except Exception as e:
            log_msg(f"LIVE update error: {e}")

    def exclude(self, hwnds):
        # Keep these windows out of the magnified source (so an overlay drawn over the lens isn't re-magnified).
        if not self._ok: return
        try:
            arr = (wintypes.HWND * len(hwnds))(*hwnds)
            self.mag.MagSetWindowFilterList(self.hwnd_mag, 0, len(hwnds), arr)  # MW_FILTERMODE_EXCLUDE
        except Exception as e: log_msg(f"LIVE exclude error: {e}")

    def cursor_phys(self):
        pt = wintypes.POINT(); self.u32.GetCursorPos(ctypes.byref(pt)); return pt.x, pt.y
    def show(self):
        if not self._ok: return
        self.u32.ShowWindow(self.hwnd_host, 8)  # SW_SHOWNA (no focus steal)
        # Raise to topmost once here; per-frame moves then skip z-order work for smoothness.
        SWP_NOMOVE = 0x0002; SWP_NOSIZE = 0x0001; SWP_NOACTIVATE = 0x0010
        self.u32.SetWindowPos(self.hwnd_host, wintypes.HWND(-1), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    def hide(self):
        if self._ok: self.u32.ShowWindow(self.hwnd_host, 0)  # SW_HIDE
    def destroy(self):
        try:
            if self.hwnd_host: self.u32.DestroyWindow(self.hwnd_host)
            self.mag.MagUninitialize()
        except: pass
        self.hwnd_host = self.hwnd_mag = None; self._ok = False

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
        try: self._off = QPoint(int(str(sm.value("home_dx", "0"))), int(str(sm.value("home_dy", "0"))))
        except: self._off = QPoint(0, 0)
        self._font = QFont("Century Gothic", 11); self._font.setWeight(QFont.Weight.DemiBold)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def _place(self):
        """Keep this window wholly on screen and put the bubble where it belongs inside it. Near an edge the bubble
        sits toward that side of the window, so its text has the whole window to grow into, away from the edge."""
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); m = int(self.R) + 8
        ax = max(a.left() + m, min(a.right() - m, a.center().x() + self._off.x()))          # where the bubble itself is, on screen
        ay = max(a.top() + m, min(a.bottom() + 30 - 62, a.bottom() - 32 + self._off.y()))
        if self._pin is not None:
            scr = QGuiApplication.screenAt(self._pin) or scr; a = scr.availableGeometry()
            ax = max(a.left() + m, min(a.right() - m, self._pin.x())); ay = max(a.top() + m, min(a.bottom() - m, self._pin.y()))
        # The window may hang past the screen edge, so the bubble always has room around it and its outline is never cut flat.
        x = max(a.left() - self.OVER, min(a.right() - self.W + 1 + self.OVER, ax - self.W // 2)); y = max(a.top() - 40, ay - (self.H - self.BASE))
        self.move(x, y); self._c = QPointF(ax - x, ay - y); self._vis = (float(max(0, a.left() - x)), float(min(self.W, a.right() + 1 - x)))

    def _box(self, w, h, R, c):
        """Where the text capsule goes: centred on the bubble, slid sideways and down as needed to stay inside the window."""
        lo, hi = self._vis; left = max(lo + 8.0, min(hi - 8.0 - w, c.x() - w / 2.0)); top = max(8.0, c.y() + R - h)   # words stay on the screen even where the window does not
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

    def set(self, text, state, ttl, icon=None, tint=None):
        own = str(ff_load().get("name") or "").strip()
        if text and own and own.lower() not in ("bubbl", "bubble"):
            text = re.sub(r"\b(Hey|OK) Bubbl\b", lambda m: f"{m.group(1)} {own}", text)         # their name for it
        now = time.monotonic(); state = state if state in MOODS else "idle"
        self._tint_over = tuple(tint[:3]) if (isinstance(tint, (list, tuple)) and len(tint) >= 3 and state in ("thinking", "linked")) else None   # the brain's own colour
        if state == "muted": icon = "mic"            # muted always shows the microphone, crossed out
        icon = icon if (icon and topic_icon(icon) is not None) else None
        if icon != self._icon:
            if icon: self._icon_t0 = now              # a new topic: cloud over, go dark, show it
            self._icon = icon
        if state != self._state and state in ("happy", "sad", "yield"): self._kick = (now, state); self._ring = max(self._ring, 0.5 if state == "happy" else 0.3)
        calm = not text and state in ("idle", "listening")
        if not calm: self._idle_since = None
        elif self._idle_since is None: self._idle_since = now
        self._text = text; self._state = state; self._until = (now + ttl) if ttl else 0.0
        if text:
            if text != self._shown_text or not getattr(self, "_all", None): self._scroll_t0 = now       # new words: start at the top
            self._shown_text = text; self._wrap_w = int(max(160.0, min(680.0, self._vis[1] - self._vis[0] - 16.0 - 96.0))); self._all = self._wrap(text, max_w=self._wrap_w, max_lines=400)
            self._lines = self._all[:self.ROWS]             # the bubble is sized for this many lines; more than that scroll through it
            extra = len(self._all) - self.ROWS
            if extra > 0 and self._until: self._until = max(self._until, self._scroll_t0 + self.LEAD + extra * self.PER_LINE + 5.0)
        cfg = ff_load(); self._rest_taskbar = cfg.get("rest") == "taskbar"; self._theme = str(cfg.get("bubble", "clear")).lower()
        self._logo = bool(cfg.get("bubble_logo"))                              # logo shots: the words sit tight against the glare lines
        fam = str(cfg.get("bubble_font") or "Century Gothic")                 # Bubbl's lettering (the logo's); "bubble_font" in the settings file changes it
        if fam != self._font.family():
            self._font = QFont(fam, 11); self._font.setWeight(QFont.Weight.Bold if "Rounded" in fam else QFont.Weight.DemiBold)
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

    def _target_w(self):
        if not self._text: return self.R * 2
        fm = QFontMetrics(self._font); room = self._vis[1] - self._vis[0] - 16.0        # what is actually on screen, not the whole window
        return min(self.W - 60.0, room, max(fm.horizontalAdvance(l) for l in (getattr(self, "_all", None) or self._lines)) + (90.0 if self._icon else 46.0 if getattr(self, "_logo", False) else 78.0))

    def _target_h(self):
        if not self._text or len(self._lines) < 2: return self.R * 2
        return len(self._lines) * QFontMetrics(self._font).lineSpacing() + 24.0

    def _tick(self):
        now = time.monotonic(); steps = max(0.25, min(6.0, (now - self._last) * 60.0)); self._last = now; ease = lambda r: 1 - (1 - r) ** steps
        if self._until and now > self._until: self.dismiss(); return     # the steerer went away
        if self.docked: return
        if self._rest_taskbar and self._idle_since is not None and self._trav is None and now - self._idle_since > 4.0: self._want_pop = 0.0   # sink into the taskbar
        talking = self._state in ("voice", "hearing"); since = now - self._icon_t0
        showing = self._icon is not None and since > 0.14 and not talking        # the first moment is the milky cloud; then it goes dark
        tw = self._target_w(); th = self._target_h(); td = 1.0 if (self._text or talking or showing) else (0.9 if self._theme == "dark" else 0.0)
        self._ib += ((1.0 if (self._icon is not None and not talking) else 0.0) - self._ib) * ease(0.22)
        self._lvs += (self._lv - self._lvs) * ease(0.4); self._lv *= 0.94 ** steps; self._vb += ((1.0 if talking else 0.0) - self._vb) * ease(0.25)
        self._pop += (self._want_pop - self._pop) * ease(0.16); self._w += (tw - self._w) * ease(0.2); self._h += (th - self._h) * ease(0.2); self._dark += (td - self._dark) * ease(0.18)
        if self._want_pop == 0.0 and self._pop < 0.03: self.docked = True; self.hide(); self.timer.start(250); return
        dt = min(0.05, now - self._st); self._st = now
        # Heavy liquid, with the VidShrink bubble's own numbers: a firm spring while it is held, a lazier one once let go.
        ks, cs = (80.0, 12.0) if self._drag is not None else (42.0, 7.0); R = self.R; lb = self._lobe
        tx = ty = 0.0; self._near = False
        if self._drag is None and not self._text and self._trav is None and self._pin is None and self._pop > 0.9:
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
        want = int(max(160.0, min(680.0, self._vis[1] - self._vis[0] - 16.0 - 96.0)))
        if self._text and getattr(self, "_wrap_w", want) != want:        # the room on screen changed after the words were laid out: lay them out again
            self._wrap_w = want; self._all = self._wrap(self._text, max_w=want, max_lines=400); self._lines = self._all[:self.ROWS]
        scrolling = bool(self._text) and len(getattr(self, "_all", ())) > self.ROWS
        self.timer.setInterval(16 if scrolling else 40 if settled else 12)    # the idle bubble only needs to breathe
        self.update()

    def paintEvent(self, event):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            now = time.monotonic(); mood = MOODS[self._state]; c = QPointF(self._c)
            phase = now * (0.22 if self._state in ("thinking", "working") else 0.05 * mood["speed"])       # at work, the rainbow runs round the edge; the edge itself stays still
            if self._kick is not None:
                u = (now - self._kick[0]) / 0.7
                if u >= 1: self._kick = None
                elif self._kick[1] == "happy": c.setY(c.y() - 26 * abs(math.sin(u * math.pi * 2)) * (1 - u))        # two little hops
                elif self._kick[1] == "sad": c.setX(c.x() + 9 * math.sin(u * math.pi * 7) * (1 - u))                # a shake of the head
                else: c.setY(c.y() + 7 * math.sin(u * math.pi))                                                     # a small bow as it backs off
            pop = self._pop * (1 + 0.22 * math.sin(min(1.0, self._pop) * math.pi)) if self._want_pop else self._pop   # overshoot on the way out
            lv = self._lvs; R0 = self.R * max(0.05, pop)
            sag = 1.0 - (0.10 if self._state == "sad" else 0.0); R = R0 * (1.0 + max(0.24 * self._vb, 0.20 * self._ib) + (0.07 * lv if self._state == "sound" else 0.0)); w = max(self._w * pop, R * 2)
            c.setY(c.y() + (1 - min(1.0, self._pop)) * 70)   # it rises out of the taskbar and sinks back into it
            h = max(self._h * pop, R * 2); left, top = self._box(w, h, R, c)      # grows upward and inward, never off the screen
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
            paint_oil(p, body, c, R, phase, dark=self._dark, strength=0.85 + 0.15 * self._dark, smoke=1.0, tint=tint, lobes=tuple(lobes))
            ic = topic_icon(self._icon) if (self._icon and self._vb < 0.3) else None; since = now - self._icon_t0; gx, gy = ((left + R), (top + R)) if w > R * 2 + 3 else (c.x(), c.y())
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
            if self.bridging and self._trav is not None:
                tp = QPointF(self._trav[0].x() - self.x(), self._trav[0].y() - self.y()); oil_glare(p, tp.x(), tp.y(), 14.0, 14.0, lens=0.0, strength=0.7)
            round_now = w <= R * 2 + 3
            if self._state == "sound" and round_now:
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
            if self._shown_text and self._dark > 0.25 and w > R * 2 + 30:
                fm = QFontMetrics(self._font); inset = 58 if ic is not None else 22 if getattr(self, "_logo", False) else 46; tx = left + inset; tw = w - inset - (16 if ic is not None else 16); rows = getattr(self, "_all", None) or self._lines
                p.setOpacity(min(1.0, (self._dark - 0.25) / 0.5)); p.setFont(self._font); p.setPen(QColor(INK_TEXT))
                if len(rows) <= self.ROWS:
                    shown = "\n".join(fm.elidedText(l, Qt.TextElideMode.ElideRight, int(tw)) for l in rows)   # every line fits inside
                    p.drawText(QRectF(tx, top, tw, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
                else:
                    # A long reply: the bubble stays where it is and the words roll up through it at reading pace, to the end.
                    ls = fm.lineSpacing(); box = QRectF(tx, top + 10.0, tw, self.ROWS * ls + 4.0); extra = len(rows) - self.ROWS
                    off = max(0.0, min(float(extra), (time.monotonic() - self._scroll_t0 - self.LEAD) / self.PER_LINE))
                    p.save(); p.setClipRect(box)
                    for i, l in enumerate(rows):
                        y = box.top() + 2.0 + (i - off) * ls
                        if y > box.bottom() or y + ls < box.top(): continue
                        edge = min(1.0, max(0.0, (y + ls - box.top()) / ls), max(0.0, (box.bottom() - y) / ls))      # lines fade as they come and go
                        p.setOpacity(min(1.0, (self._dark - 0.25) / 0.5) * (0.25 + 0.75 * edge))
                        p.drawText(QRectF(tx, y, tw, ls), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText(l, Qt.TextElideMode.ElideRight, int(tw)))
                    p.restore()
                    if off < extra:                         # a small mark that there is more to come
                        p.setOpacity(0.55); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(INK_TEXT))
                        for k in range(3): p.drawEllipse(QPointF(left + w - 22.0 - k * 7.0, top + h - 9.0), 1.6, 1.6)
                p.setOpacity(1.0)
        except Exception as e: log_msg(f"HOME PAINT ERROR: {e}")

    # Layered windows only take clicks where something is painted, so the empty space around the bubble stays click-through.
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and time.monotonic() - getattr(self, "_dbl_at", 0.0) < QApplication.doubleClickInterval() / 1000.0 + 0.05:
            return self.triple_click()                                        # a third click straight after a double-click
        if e.button() == Qt.MouseButton.LeftButton: self._drag = e.globalPosition().toPoint() - self.pos(); self._moved = False; self._ring = max(self._ring, 0.8); self._st = time.monotonic(); self._run(12)   # a poke: it wobbles
        elif e.button() == Qt.MouseButton.RightButton: self.quick_menu(e.globalPosition().toPoint())
        elif e.button() == Qt.MouseButton.MiddleButton: self.click_do(ff_load().get("click_middle", FF_CLICK_DEFAULTS["click_middle"]))
    def mouseMoveEvent(self, e):
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            was = self.pos(); self.move(e.globalPosition().toPoint() - self._drag); self._moved = True
            d = self.pos() - was                                              # the window jumped; the jelly stays behind for a moment
            sx2, sy2 = self._s[0] - d.x(), self._s[1] - d.y(); far = math.hypot(sx2, sy2); k = min(1.0, 44.0 / far) if far > 0 else 1.0
            self._s[0], self._s[1] = sx2 * k, min(46.0, sy2 * k); self._st = time.monotonic(); self._run(12)

    def quick_menu(self, pos):
        """Right-click: the handful of things worth changing without opening the full menu."""
        cfg = ff_load(); m = QMenu(); m.setStyleSheet(QUICK_QSS); self._menu = m      # no parent: this window never takes focus, and a menu needs it
        m.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        def pick(changes): ff_save(changes); self._theme = str(ff_load().get("bubble", "clear")).lower(); self._rest_taskbar = ff_load().get("rest") == "taskbar"; self._idle_since = None; self.wake()
        now = str(cfg.get("bubble", "clear")).lower()
        a = m.addAction("Dark bubble"); a.setCheckable(True); a.setChecked(now == "dark"); a.triggered.connect(lambda checked: pick({"bubble": "dark" if checked else "clear"}))
        col = m.addMenu("Bubble colour"); col.setStyleSheet(QUICK_QSS)
        for name in ["clear", "dark"] + list(BUBBLE_COLORS):
            a = col.addAction(name.capitalize()); a.setCheckable(True); a.setChecked(name == now); a.triggered.connect(lambda _, n=name: pick({"bubble": n}))
        clk = m.addMenu("Bubble clicks"); clk.setStyleSheet(QUICK_QSS)
        for key, name in (("click_double", "Double-click"), ("click_triple", "Triple-click"), ("click_middle", "Middle-click")):
            sub = clk.addMenu(name); sub.setStyleSheet(QUICK_QSS); now_c = cfg.get(key, FF_CLICK_DEFAULTS[key])
            for label, act in FF_CLICKS:
                a = sub.addAction(label); a.setCheckable(True); a.setChecked(act == now_c); a.triggered.connect(lambda _, k=key, v=act: pick({k: v}))
        vis = m.addMenu("How visible I am"); vis.setStyleSheet(QUICK_QSS)
        try: lvl = max(0, min(4, int(cfg.get("presence", 2))))
        except (TypeError, ValueError): lvl = 2
        for n, text in enumerate(FF_PRESENCE):
            a = vis.addAction(text); a.setCheckable(True); a.setChecked(n == lvl); a.triggered.connect(lambda _, v=n: pick({"presence": v}))
        for label, key, on, off in (("Fast mode (barely pause before clicking)", "pace", "fast", "show"), ("Rest in the taskbar until called", "rest", "taskbar", "float")):
            a = m.addAction(label); a.setCheckable(True); a.setChecked(cfg.get(key) == on); a.triggered.connect(lambda checked, k=key, y=on, n=off: pick({k: y if checked else n}))
        a = m.addAction("Speak replies out loud"); a.setCheckable(True); a.setChecked(bool(cfg.get("speak", True))); a.triggered.connect(lambda checked: pick({"speak": bool(checked)}))
        a = m.addAction("Stay open for follow-ups (no wake phrase)"); a.setCheckable(True); a.setChecked(bool(cfg.get("stay_open", True))); a.triggered.connect(lambda checked: pick({"stay_open": bool(checked)}))
        a = m.addAction("Fast lane (quick requests use the fastest model)"); a.setCheckable(True); a.setChecked(bool(cfg.get("fast_lane", True))); a.triggered.connect(lambda checked: pick({"fast_lane": bool(checked)}))
        a = m.addAction("Use AI (off = basic mode)"); a.setCheckable(True); a.setChecked(bool(cfg.get("ai", True))); a.triggered.connect(lambda checked: pick({"ai": bool(checked), "key_ok": None}))
        a = m.addAction("Send dictation when I stop talking (never mail or buying)"); a.setCheckable(True); a.setChecked(bool(cfg.get("auto_send", True))); a.triggered.connect(lambda checked: pick({"auto_send": bool(checked)}))
        a = m.addAction("Scroll with my eyes (uses the camera, nothing saved)"); a.setCheckable(True); a.setChecked(bool(cfg.get("eye_scroll"))); a.triggered.connect(lambda checked: pick({"eye_scroll": bool(checked)}))
        a = m.addAction("Careful speech (more exact, a little slower)"); a.setCheckable(True); a.setChecked(bool(cfg.get("careful_speech", True))); a.triggered.connect(lambda checked: pick({"careful_speech": bool(checked)}))
        a = m.addAction("Show token use after each answer"); a.setCheckable(True); a.setChecked(bool(cfg.get("show_usage"))); a.triggered.connect(lambda checked: pick({"show_usage": bool(checked)}))
        m.addSeparator()
        try:
            with open(os.path.join(ff_dir(), "usage.json"), encoding="utf-8") as f: day = json.load(f).get("days", {}).get(time.strftime("%Y-%m-%d"), {})
        except Exception: day = {}
        a = m.addAction(f"Today: {int(day.get('in', 0) + day.get('out', 0)):,} tokens, about ${day.get('cost', 0.0):.2f}"); a.setEnabled(False)
        link = "Basic mode: no AI" if not cfg.get("ai", True) else "Model: connected" if self._linked else ("Model: key saved, not verified yet" if cfg.get("claude_key") else "Model: none connected")
        a = m.addAction(link); a.setEnabled(False)
        a = m.addAction("When muted, stop listening completely (mic off)"); a.setCheckable(True); a.setChecked(bool(cfg.get("mute_off"))); a.triggered.connect(lambda checked: pick({"mute_off": bool(checked)}))
        a = m.addAction("Muted (hears only: Hey Bubbl, unmute)"); a.setCheckable(True); a.setChecked(bool(cfg.get("muted"))); a.triggered.connect(lambda checked: pick({"muted": bool(checked)}))
        m.addAction("Voice setup (one minute)").triggered.connect(lambda: ff_save({"setup_request": time.time()}))
        m.addAction("Settings").triggered.connect(lambda: self.owner.panel.open("settings")); m.addAction("FAQ").triggered.connect(lambda: self.owner.panel.open("faq"))
        m.addSeparator(); m.addAction("Quit Bubbl").triggered.connect(lambda: (ff_save({"quit_request": time.time()}), self.owner.emergency_exit()))
        m.popup(pos); m.raise_(); m.activateWindow()
    def mouseReleaseEvent(self, e):
        if self._drag is not None and self._moved:
            bx, by = int(self.x() + self._c.x()), int(self.y() + self._c.y())       # where the bubble was dropped
            scr = QGuiApplication.screenAt(QPoint(bx, by)) or QGuiApplication.primaryScreen(); a = scr.availableGeometry()
            self._off = QPoint(bx - a.center().x(), by - (a.bottom() - 32))
            sm = self.owner.settings_manager; sm.setValue("home_dx", str(self._off.x())); sm.setValue("home_dy", str(self._off.y())); self._place()
            self._ring = max(self._ring, 0.55)                                     # set down: it settles with a wobble
        self._drag = None; self._run(12)
    def triple_click(self):
        """Triple-click: by default pause, or carry on (Settings > Bubble clicks can change it). Qt delivers a triple-click as a
        double-click then a press, so whatever the double-click did is taken back first when it can be (mute, pause)."""
        self._dbl_at = 0.0; self._drag = None; cfg = ff_load()
        if getattr(self, "_dbl_did", "") in ("mute", "pause"):
            ff_save({"muted": getattr(self, "_was_muted", False), "paused": getattr(self, "_was_paused", False)})
        if getattr(self, "_was_paused", False):                               # paused: any click brings it back
            ff_save({"paused": False, "muted": False}); self._ring = max(self._ring, 0.6); self.set("Listening again.", "happy", 20.0); return
        self.click_do(cfg.get("click_triple", FF_CLICK_DEFAULTS["click_triple"]))
    def mouseDoubleClickEvent(self, e):
        # Double-click: by default mute, or unmute. (The menu is on the right-click.) Bubbl itself sees the change within a second.
        self._dbl_at = time.monotonic(); self._was_muted = bool(ff_load().get("muted")); self._was_paused = bool(ff_load().get("paused")); self._drag = None
        if self._was_paused:                                                  # paused: a double-click brings it back as well
            self._dbl_did = "pause"; ff_save({"paused": False, "muted": False}); self._ring = max(self._ring, 0.6); self.set("Listening again.", "happy", 20.0); return
        self._dbl_did = ff_load().get("click_double", FF_CLICK_DEFAULTS["click_double"]); self.click_do(self._dbl_did)
    def click_do(self, what):
        """One bubble click's job, as chosen in Settings > Bubble clicks."""
        self._ring = max(self._ring, 0.6)
        if what == "mute":
            now_muted = not bool(ff_load().get("muted")); ff_save({"muted": now_muted})
            self.set(("Muted, microphone off. Double-click me to bring me back." if ff_load().get("mute_off") else "Muted. Double-click me, or say Hey Bubbl, unmute.") if now_muted else "Listening again.", "muted" if now_muted else "happy", 20.0)
        elif what == "pause":
            pausing = not bool(ff_load().get("paused")); ff_save({"paused": pausing, **({} if pausing else {"muted": False})}); self._ring = max(self._ring, 0.9)
            self.set("Paused. Everything is stopped and the microphone is off. Click me the same way to carry on." if pausing else "Listening again.", "muted" if pausing else "happy", 20.0)
        elif what == "menu": self.quick_menu(QCursor.pos())
        elif what == "settings": self.owner.panel.open("settings")
        elif what == "clips": self.owner.shelf.toggle()                          # the clip shelf is drawn here: no need to ask Bubbl
        elif what in ("notes", "screenshot", "read", "stop"):
            ff_save({"bubble_request": [what, time.time()]})                 # Bubbl picks it up within a second
            self.set({"notes": "Your sticky notes.", "screenshot": "Taking a screenshot.", "read": "Reading along: I'll scroll at reading pace.", "stop": "Stopping."}[what], "working", 4.0)

# Whose key is this? Told from how it starts, so a person only has to paste it. (name, address its models are served from)
KEY_KINDS = (("sk-ant-", "Claude", ""), ("sk-or-", "OpenRouter", "https://openrouter.ai/api/v1"), ("AIza", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
             ("gsk_", "Groq", "https://api.groq.com/openai/v1"), ("xai-", "xAI", "https://api.x.ai/v1"), ("sk-", "OpenAI", "https://api.openai.com/v1"))

WELCOME_HTML = """
<p style='font-size:13pt'><b>Welcome to Bubbl.</b></p>
<p>It already works, with no AI and nothing to sign up for. Say <b>Hey Bubbl</b> and it can <b>click, type, scroll, press keys,
open apps and websites, take screenshots, read the screen aloud, highlight things and take dictation</b>. All of that stays on this PC.</p>
<p><b style='color:#7DD3FC'>Add an AI key and it can also think.</b><br>Then it answers questions about what is on screen, works through
jobs with several steps, walks you through an app, corrects dictation, and looks at the screen as a picture when an app does not describe itself.</p>
<p><b style='color:#7DD3FC'>Which key?</b><br>We recommend <b>Claude</b>: it is what Bubbl is built and tested on, and it is the quickest.
Get a key at console.anthropic.com under API keys. It is pay as you go, a cent or two for a typical request.</p>
<p><b style='color:#7DD3FC'>Any other key works too.</b><br>Paste a key from OpenAI, OpenRouter, Google Gemini, Groq or xAI and Bubbl recognises it.
A model running on your own PC (Ollama, LM Studio) needs no key at all, just its address. These work a step at a time, so they are slower than Claude.</p>
<p style='color:#8D9BB0'>Keys are stored encrypted on this PC and are sent only to the provider you chose. You can add or change one any time: double-click the bubble.</p>
"""

FAQ_HTML = """
<p><b style='color:#7DD3FC'>How do I talk to it?</b><br>Say <b>Hey Bubbl</b>, then what you want: <i>click Save</i>, <i>type hello</i>, <i>press control S</i>, <i>scroll down</i>, or a whole sentence like <i>save this and open the settings</i>.</p>
<p><b style='color:#7DD3FC'>How do I stop it?</b><br>Say <b>stop</b>, or just move the mouse. It lets go and floats back to its bubble.</p>
<p><b style='color:#7DD3FC'>Will it do something drastic on its own?</b><br>No. Send, delete, buy, publish and the like wait for you to say <b>yes</b>.</p>
<p><b style='color:#7DD3FC'>What do the colours mean?</b><br>Clear: resting. Lavender: it heard you. Amber: working. Green hop: done. Red shake: that didn't work. Blue: you took over.</p>
<p><b style='color:#7DD3FC'>Is it listening to everything?</b><br>Speech is recognised on this PC and nothing is saved. Only the names of the buttons on screen go to the AI, and only for commands it can't match itself. Prefer a key? Choose push to talk in Settings.</p>
<p><b style='color:#7DD3FC'>Can I move the bubble?</b><br>Drag it anywhere. Right-click it for quick settings and this menu.</p>
<p><b style='color:#7DD3FC'>How do I make it stop listening?</b><br><b>Double-click the bubble</b>, or say <b>mute</b>. It shows a crossed-out microphone and hears nothing but <i>Hey Bubbl, unmute</i>. Double-click again to bring it back.</p>
<p><b style='color:#7DD3FC'>Where did it go?</b><br>With <i>Rest in the taskbar</i> on, it sinks into the tray icon when idle and pops out when you call it.</p>
"""

QUICK_QSS = """
QMenu { background:#0B0E14; color:#EEF3F9; border:1px solid rgba(125,211,252,110); border-radius:12px; padding:7px; font-family:'Segoe UI'; font-size:10.5pt; }
QMenu::item { padding:6px 26px 6px 26px; border-radius:7px; }
QMenu::item:selected { background:rgba(125,211,252,60); }
QMenu::item:disabled { color:#8D9BB0; }
QMenu::separator { height:1px; background:rgba(255,255,255,30); margin:6px 8px; }
QMenu::indicator { width:11px; height:11px; left:8px; border-radius:6px; border:1.5px solid rgba(190,235,255,150); }
QMenu::indicator:checked { background:#7DD3FC; }
"""

PANEL_QSS = """
QWidget { color:#EEF3F9; background:transparent; font-family:'Segoe UI'; font-size:10.5pt; }
QPushButton { background:rgba(255,255,255,20); border:1px solid rgba(125,211,252,95); border-radius:15px; padding:6px 16px; }
QPushButton:hover { background:rgba(255,255,255,40); }
QPushButton:checked { background:rgba(125,211,252,70); border-color:rgba(190,235,255,200); }
QRadioButton, QCheckBox { spacing:9px; padding:3px 0; }
QRadioButton::indicator { width:13px; height:13px; border-radius:8px; border:1.5px solid rgba(190,235,255,170); background:transparent; }
QRadioButton::indicator:checked { background:#7DD3FC; border:3px solid #10202E; outline:none; }
QCheckBox::indicator { width:13px; height:13px; border-radius:4px; border:1.5px solid rgba(190,235,255,170); background:transparent; }
QCheckBox::indicator:checked { background:#7DD3FC; border:3px solid #10202E; }
QLabel#head { color:#7DD3FC; font-weight:600; margin-top:8px; }
QLabel#title { font-size:17pt; font-weight:800; }
QComboBox { background:rgba(255,255,255,16); border:1px solid rgba(125,211,252,90); border-radius:10px; padding:4px 10px; }
QComboBox QAbstractItemView { background:#0B1220; color:#EEF3F9; selection-background-color:#1E3A52; }
QLineEdit { background:rgba(255,255,255,16); border:1px solid rgba(125,211,252,90); border-radius:10px; padding:5px 10px; selection-background-color:#7DD3FC; }
QScrollArea { border:none; }
QScrollBar:vertical { background:transparent; width:8px; }
QScrollBar::handle:vertical { background:rgba(255,255,255,60); border-radius:4px; min-height:30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""

class BubblePanel(QWidget):
    """Bubbl's menu: a big bubble wrapped around Settings and the FAQ."""
    W, H = 620, 800

    def __init__(self, owner):
        super().__init__()
        self.owner = owner; self._drag = None; self._t0 = 0.0; self.setWindowTitle("Bubbl Menu")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setFixedSize(self.W, self.H)
        self.setStyleSheet(PANEL_QSS); lay = QVBoxLayout(self); lay.setContentsMargins(78, 66, 78, 70); lay.setSpacing(8)
        top = QHBoxLayout(); title = QLabel("Bubbl"); title.setObjectName("title"); top.addWidget(title); top.addStretch()
        self.b_set = QPushButton("Settings"); self.b_faq = QPushButton("FAQ"); b_close = QPushButton("Close")
        for b, page in ((self.b_set, 0), (self.b_faq, 1)): b.setCheckable(True); b.clicked.connect(lambda _, n=page: self._page(n)); top.addWidget(b)
        b_close.clicked.connect(self.hide); top.addWidget(b_close); lay.addLayout(top)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        # Settings page
        sp = QWidget(); sl = QVBoxLayout(sp); sl.setContentsMargins(0, 4, 0, 0); sl.setSpacing(3)
        def head(t): l = QLabel(t); l.setObjectName("head"); sl.addWidget(l)
        head("Its name")
        self.e_name = QLineEdit(); self.e_name.setPlaceholderText("Bubbl"); self.e_name.setMaxLength(24)
        self.e_name.editingFinished.connect(lambda: ff_save({"name": " ".join(w[:1].upper() + w[1:] for w in self.e_name.text().split()) if self.e_name.text().strip() else ""}))
        sl.addWidget(self.e_name)
        nl = QLabel("Call it anything: Gerald, Jarvis... You say Hey and the name. After a change it asks you to say it three times, to learn how you say it. Hey Bubbl always works too.")
        nl.setWordWrap(True); nl.setStyleSheet("color:#9aa6b8; font-size:9pt;"); sl.addWidget(nl)
        head("How it listens"); self.g_mode = QButtonGroup(self)
        for label, key in (("Wake phrase: Hey Bubbl", 0), ("Push to talk: hold Right Ctrl", 1)):
            rb = QRadioButton(label); self.g_mode.addButton(rb, key); rb.clicked.connect(self._save); sl.addWidget(rb)
        head("Where it rests"); self.c_rest = QCheckBox("Rest in the taskbar until called"); self.c_rest.clicked.connect(self._save); sl.addWidget(self.c_rest)
        head("How visible it is while it works")
        self.s_presence = QSlider(Qt.Orientation.Horizontal); self.s_presence.setRange(0, 4); self.s_presence.setPageStep(1); self.s_presence.setTickInterval(1)
        self.s_presence.setStyleSheet("QSlider{min-height:26px;} QSlider::groove:horizontal{height:6px;background:#263244;border-radius:3px;}"
                                      "QSlider::sub-page:horizontal{background:#7DD3FC;border-radius:3px;} QSlider::handle:horizontal{width:18px;margin:-7px 0;border-radius:9px;background:#EEF3F9;}")
        sl.addWidget(self.s_presence)
        self.l_presence = QLabel(""); self.l_presence.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_presence.setWordWrap(True); sl.addWidget(self.l_presence)
        def presence_moved(v): self.l_presence.setText(FF_PRESENCE[max(0, min(4, int(v)))]); ff_save({"presence": int(v)})
        self.s_presence.valueChanged.connect(presence_moved)
        head("Speed or accuracy")
        self.s_speed = QSlider(Qt.Orientation.Horizontal); self.s_speed.setRange(0, len(FF_SPEED) - 1); self.s_speed.setPageStep(1); self.s_speed.setTickInterval(1)
        self.s_speed.setStyleSheet(self.s_presence.styleSheet()); sl.addWidget(self.s_speed)
        ends = QHBoxLayout(); a_ = QLabel("Faster"); b_ = QLabel("More accurate")
        for l_ in (a_, b_): l_.setStyleSheet("color:#8D9BB0; font-size:8.5pt;")
        ends.addWidget(a_); ends.addStretch(); ends.addWidget(b_); sl.addLayout(ends)
        self.l_speed = QLabel(""); self.l_speed.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_speed.setWordWrap(True); sl.addWidget(self.l_speed)
        def speed_moved(v):
            v = max(0, min(len(FF_SPEED) - 1, int(v))); label, changes = FF_SPEED[v]; self.l_speed.setText(label); ff_save({"speed_accuracy": v, **changes})
            ids = [m for _, m in FF_MODELS]
            if changes.get("model") in ids: self.g_model.button(ids.index(changes["model"])).setChecked(True)
        self.s_speed.valueChanged.connect(speed_moved)
        head("Voice for spoken replies")
        self.c_voice = QComboBox()
        for label, vid in FF_VOICES: self.c_voice.addItem(label, vid)
        vrow = QHBoxLayout(); vrow.addWidget(self.c_voice, 1); b_hear = QPushButton("Hear it"); vrow.addWidget(b_hear); sl.addLayout(vrow)
        self.l_voice = QLabel(""); self.l_voice.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_voice.setWordWrap(True); sl.addWidget(self.l_voice)
        def voice_picked(_=None):
            vid = self.c_voice.currentData() or "windows"; ff_save({"voice": vid})
            self.l_voice.setText("Built into Windows." if vid == "windows" else "A natural voice that runs on this PC, fetched once when you press Hear it (about 115 MB, needs the kokoro-onnx add-on). Until then a Windows voice tuned to match speaks.")
        self.c_voice.currentIndexChanged.connect(voice_picked)
        b_hear.clicked.connect(lambda: ff_save({"voice": self.c_voice.currentData() or "windows", "voice_test": time.time()}))
        head("Bubble clicks (right-click is always the menu)")
        self.c_clicks = {}
        for key, name in (("click_double", "Double-click"), ("click_triple", "Triple-click"), ("click_middle", "Middle-click")):
            row = QHBoxLayout(); lab = QLabel(name); lab.setFixedWidth(110); row.addWidget(lab); cb = QComboBox()
            for label, act in FF_CLICKS: cb.addItem(label, act)
            cb.currentIndexChanged.connect(lambda _, k=key, c=cb: ff_save({k: c.currentData()})); row.addWidget(cb, 1); sl.addLayout(row); self.c_clicks[key] = cb
        head("Screenshots and sticky notes")
        self.e_shots = QLineEdit(); self.e_shots.setPlaceholderText("Screenshot folder"); self.e_shots.editingFinished.connect(lambda: ff_save({"shot_dir": self.e_shots.text().strip()}))
        srow = QHBoxLayout(); srow.addWidget(self.e_shots, 1); b_pick = QPushButton("Choose"); b_open = QPushButton("Open"); srow.addWidget(b_pick); srow.addWidget(b_open); sl.addLayout(srow)
        def pick_dir():
            d = QFileDialog.getExistingDirectory(self, "Where screenshots go", self.e_shots.text() or os.path.expanduser("~"))
            if d: self.e_shots.setText(os.path.normpath(d)); ff_save({"shot_dir": os.path.normpath(d)})
        b_pick.clicked.connect(pick_dir)
        b_open.clicked.connect(lambda: (os.makedirs(self.e_shots.text(), exist_ok=True), os.startfile(self.e_shots.text())) if self.e_shots.text() else None)
        self.c_keepshots = QCheckBox("Keep every screenshot in that folder (off: only the clipboard)"); self.c_keepshots.clicked.connect(lambda c: ff_save({"keep_shots": bool(c)})); sl.addWidget(self.c_keepshots)
        b_notes = QPushButton("Show my sticky notes"); b_notes.clicked.connect(lambda: (ff_save({"bubble_request": ["notes", time.time()]}), self.hide())); sl.addWidget(b_notes)
        head("My clips (Bubbl's own clipboard)")
        self.c_clipwatch = QCheckBox("Also keep everything I copy (off: only what I clip)"); self.c_clipwatch.clicked.connect(lambda c: ff_save({"clips_watch": bool(c)})); sl.addWidget(self.c_clipwatch)
        crow = QHBoxLayout(); b_clips = QPushButton("Show my clips"); b_cdir = QPushButton("Open the clips folder")
        b_clips.clicked.connect(lambda: (self.owner.shelf.show_shelf(), self.hide())); b_cdir.clicked.connect(lambda: (os.makedirs(clips_dir(), exist_ok=True), os.startfile(clips_dir())))
        crow.addWidget(b_clips); crow.addWidget(b_cdir); sl.addLayout(crow)
        head("Which AI handles harder commands"); self.g_model = QButtonGroup(self)
        for i, (label, mid) in enumerate(FF_MODELS):
            rb = QRadioButton(label); self.g_model.addButton(rb, i); rb.clicked.connect(self._save); sl.addWidget(rb)
        self.c_ai = QCheckBox("Use AI for harder requests (off = basic mode: free, local only)"); self.c_ai.clicked.connect(self._save); sl.addWidget(self.c_ai)
        self.c_dark = QCheckBox("Dark bubble (black glass instead of clear)"); self.c_dark.clicked.connect(self._save); sl.addWidget(self.c_dark)
        self.c_speak = QCheckBox("Speak replies out loud"); self.c_speak.clicked.connect(self._save); sl.addWidget(self.c_speak)
        head("Connect a model (for thinking, questions and bigger jobs)")
        self.e_key = QLineEdit(); self.e_key.setEchoMode(QLineEdit.EchoMode.Password); self.e_key.setPlaceholderText("Paste an API key: Claude (recommended), OpenAI, OpenRouter, Gemini...")
        self.e_url = QLineEdit(); self.e_url.setPlaceholderText("Only for other models: their address, e.g. http://localhost:11434/v1")
        self.e_model = QLineEdit(); self.e_model.setPlaceholderText("Only for other models: the model's name, as the provider writes it")
        # A key that is in is plain to see: an orange tick and the words, right beside the box (the key itself stays hidden).
        self.l_key = QLabel(""); self.l_key.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;"); self.l_key.setVisible(False); sl.addWidget(self.l_key)
        for e in (self.e_key, self.e_url, self.e_model): e.editingFinished.connect(self._save); sl.addWidget(e)
        self._key_watch = QTimer(self); self._key_watch.setInterval(1000); self._key_watch.timeout.connect(lambda: self.isVisible() and self._conn_note(ff_load())); self._key_watch.start()
        self.l_conn = QLabel(""); self.l_conn.setStyleSheet("color:#8D9BB0; font-size:9pt;"); self.l_conn.setWordWrap(True); sl.addWidget(self.l_conn)
        note = QLabel("Listening choice applies next time Bubbl starts."); note.setStyleSheet("color:#8D9BB0; font-size:9pt;"); note.setWordWrap(True); sl.addWidget(note)
        sl.addStretch(); tune = QPushButton("Voice setup: one minute, tunes it to your voice and room"); tune.clicked.connect(lambda: (ff_save({"setup_request": time.time()}), self.hide())); sl.addWidget(tune)
        lens = QPushButton("Lens settings (shape, size, hotkeys)"); lens.clicked.connect(lambda: (self.hide(), self.owner.show_settings())); sl.addWidget(lens)
        ss = QScrollArea(); ss.setWidgetResizable(True); ss.setWidget(sp); ss.viewport().setAutoFillBackground(False); sp.setAutoFillBackground(False)
        self.stack.addWidget(ss)                                          # the settings scroll: there are more of them than fit
        # FAQ page
        faq = QLabel(FAQ_HTML); faq.setWordWrap(True); faq.setTextFormat(Qt.TextFormat.RichText); faq.setAlignment(Qt.AlignmentFlag.AlignTop)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(faq); sa.viewport().setAutoFillBackground(False); faq.setAutoFillBackground(False); self.stack.addWidget(sa)
        # Welcome page: shown once, the first time Bubbl runs with no model connected
        wp = QWidget(); wl = QVBoxLayout(wp); wl.setContentsMargins(0, 4, 0, 0); wl.setSpacing(8)
        wtext = QLabel(WELCOME_HTML); wtext.setWordWrap(True); wtext.setTextFormat(Qt.TextFormat.RichText); wtext.setAlignment(Qt.AlignmentFlag.AlignTop)
        wa = QScrollArea(); wa.setWidgetResizable(True); wa.setWidget(wtext); wa.viewport().setAutoFillBackground(False); wtext.setAutoFillBackground(False); wl.addWidget(wa, 1)
        row = QHBoxLayout(); b_add = QPushButton("Add a key"); b_later = QPushButton("Not now, use it without AI"); row.addWidget(b_add); row.addWidget(b_later); wl.addLayout(row)
        b_add.clicked.connect(lambda: (self._page(0), self.e_key.setFocus())); b_later.clicked.connect(self.hide); self.stack.addWidget(wp)
        self.timer = QTimer(self); self.timer.timeout.connect(self.update)

    def _page(self, n): self.stack.setCurrentIndex(n); self.b_set.setChecked(n == 0); self.b_faq.setChecked(n == 1)

    def _load(self):
        cfg = ff_load(); ids = [m for _, m in FF_MODELS]; mid = cfg.get("model", ids[0])
        self.g_mode.button(1 if cfg.get("mode") == "ptt" else 0).setChecked(True); self.g_model.button(ids.index(mid) if mid in ids else 0).setChecked(True)
        self.c_dark.setChecked(str(cfg.get("bubble", "clear")).lower() == "dark"); self.c_ai.setChecked(bool(cfg.get("ai", True))); self.c_speak.setChecked(bool(cfg.get("speak", True))); self.c_rest.setChecked(cfg.get("rest") == "taskbar")
        try: lvl = max(0, min(4, int(cfg.get("presence", 2))))
        except (TypeError, ValueError): lvl = 2
        self.s_presence.blockSignals(True); self.s_presence.setValue(lvl); self.s_presence.blockSignals(False); self.l_presence.setText(FF_PRESENCE[lvl])
        try: spd = max(0, min(len(FF_SPEED) - 1, int(cfg.get("speed_accuracy", 2))))
        except (TypeError, ValueError): spd = 2
        self.s_speed.blockSignals(True); self.s_speed.setValue(spd); self.s_speed.blockSignals(False); self.l_speed.setText(FF_SPEED[spd][0])
        vids = [v for _, v in FF_VOICES]; self.c_voice.blockSignals(True); self.c_voice.setCurrentIndex(vids.index(cfg.get("voice")) if cfg.get("voice") in vids else 0); self.c_voice.blockSignals(False)
        self.l_voice.setText("Built into Windows." if (cfg.get("voice") or "windows") == "windows" else "A natural voice that runs on this PC, fetched once when you press Hear it (about 115 MB, needs the kokoro-onnx add-on). Until then a Windows voice tuned to match speaks.")
        acts = [a for _, a in FF_CLICKS]
        for key, cb in self.c_clicks.items():
            cb.blockSignals(True); cb.setCurrentIndex(acts.index(cfg.get(key, FF_CLICK_DEFAULTS[key])) if cfg.get(key, FF_CLICK_DEFAULTS[key]) in acts else 0); cb.blockSignals(False)
        self.e_shots.setText(cfg.get("shot_dir") or os.path.join(os.path.expanduser("~"), "Pictures", "Bubbl", "Screenshots")); self.c_keepshots.setChecked(bool(cfg.get("keep_shots", True))); self.c_clipwatch.setChecked(bool(cfg.get("clips_watch"))); self.e_name.setText(str(cfg.get("name") or ""))
        self.e_key.setText(""); self.e_url.setText(cfg.get("brain_url", "")); self.e_model.setText(cfg.get("brain_model", "")); self._conn_note(cfg)

    def _key_mark(self, cfg):
        has = bool(cfg.get("claude_key") or cfg.get("brain_key")); ok = cfg.get("key_ok")
        who = (cfg.get("brain_name") or "another model") if cfg.get("brain_url") else "Claude"
        if not has: self.l_key.setVisible(False); self.e_key.setPlaceholderText("Paste an API key: Claude (recommended), OpenAI, OpenRouter, Gemini..."); return
        if ok is False: self.l_key.setStyleSheet("color:#F87171; font-size:11pt; font-weight:600;"); self.l_key.setText(f"\u2715  A key is entered for {who}, but it was not accepted")
        else:
            self.l_key.setStyleSheet("color:#FF9A3C; font-size:11pt; font-weight:600;")
            self.l_key.setText(f"\u2713  Key entered for {who}" + (" and working" if ok is True else ": checking it now") + ("" if cfg.get("ai", True) else " (resting: basic mode is on)"))
        self.l_key.setVisible(True); self.e_key.setPlaceholderText("Your key is saved and hidden. Paste a new one here to replace it.")

    def _conn_note(self, cfg):
        self._key_mark(cfg)
        if not cfg.get("ai", True):
            self.l_conn.setText("Basic mode: no AI is used and nothing is sent anywhere. Clicking, typing, dictation, keys, windows, screenshots and mapping all still work. Your key is kept for when you switch back."); return
        if cfg.get("brain_url"):
            who = cfg.get("brain_name") or "another model"
            if cfg.get("key_ok") is True: t = f"Connected and verified: {cfg.get('brain_model') or 'a model'} from {who}. It uses the same tools Claude does, if the model supports tools; if not, it works a step at a time."
            elif cfg.get("key_ok") is False: t = f"Not connected to {who}: {cfg.get('key_note') or 'check the key, the address and the model name'}."
            else: t = f"Saved for {who}. Checking it now: the bubble will turn orange when it connects."
        elif cfg.get("claude_key") and cfg.get("key_ok") is True: t = f"Connected and verified: {cfg.get('key_note') or 'Claude'} with your API key. The bubble flashes orange when it connects."
        elif cfg.get("claude_key") and cfg.get("key_ok") is False: t = "A key is saved, but it was not accepted. Check it and paste it again."
        elif cfg.get("claude_key"): t = "Key saved. Checking it now: the bubble will say when it is connected."
        elif os.environ.get("ANTHROPIC_API_KEY"): t = "Connected: Claude with an API key (fast, works step by step)."
        else: t = "No key set: using the claude command-line tool if it is installed. That works, at about 15 seconds a step."
        self.l_conn.setText(t)

    def _save(self):
        changes = {"mode": "ptt" if self.g_mode.checkedId() == 1 else "wake", "model": FF_MODELS[max(0, self.g_model.checkedId())][1],
                   "ai": self.c_ai.isChecked(), "speak": self.c_speak.isChecked(),
                   "bubble": "dark" if self.c_dark.isChecked() else ("clear" if str(ff_load().get("bubble", "clear")).lower() == "dark" else ff_load().get("bubble", "clear")), "rest": "taskbar" if self.c_rest.isChecked() else "float",
                   "brain_url": self.e_url.text().strip(), "brain_model": self.e_model.text().strip()}
        key = self.e_key.text().strip(); before = ff_load()
        if key:
            # Any provider's key: who it belongs to is read from how it starts. Never kept or shown in the clear.
            kind = next((k for k in KEY_KINDS if key.startswith(k[0])), None); self.e_key.setText("")
            if kind and kind[1] == "Claude": changes.update({"claude_key": protect(key), "brain_url": "", "brain_model": "", "brain_name": ""}); self.e_url.setText(""); self.e_model.setText("")
            else:
                changes["brain_key"] = protect(key); changes["brain_name"] = kind[1] if kind else "your provider"
                if kind and not changes["brain_url"]: changes["brain_url"] = kind[2]; self.e_url.setText(kind[2])
        if key or changes["brain_url"] != before.get("brain_url", "") or changes["brain_model"] != before.get("brain_model", "") or changes["ai"] != bool(before.get("ai", True)): changes["key_ok"] = None     # Bubbl checks it and says so
        ff_save(changes); self._conn_note(ff_load())

    def open(self, page="settings"):
        self._load(); self._page({"faq": 1, "welcome": 2}.get(page, 0))
        if not self.isVisible():
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen(); a = scr.availableGeometry(); home = self.owner.home
            x = (home.x() + home.W // 2 - self.W // 2) if home.isVisible() else a.center().x() - self.W // 2
            self.move(max(a.left(), min(a.right() - self.W, x)), max(a.top(), a.bottom() - self.H - 90)); self._t0 = time.monotonic(); self.setWindowOpacity(0.0)
        self.show(); self.raise_(); self.activateWindow(); self.timer.start(33)

    def hideEvent(self, e): self.timer.stop(); super().hideEvent(e)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.hide()

    def paintEvent(self, event):
        try:
            now = time.monotonic(); grow = min(1.0, (now - self._t0) / 0.22); self.setWindowOpacity(min(1.0, grow * 1.3))
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); c = QPointF(self.W / 2.0, self.H / 2.0)
            # A bubble pressed around a window: a squircle whose outline never quite sits still.
            a = (self.W / 2.0 - 12) * (0.9 + 0.1 * grow); b = (self.H / 2.0 - 12) * (0.9 + 0.1 * grow); path = QPainterPath()
            for i in range(145):
                th = 6.28318 * i / 144.0; cs, sn = math.cos(th), math.sin(th); wob = 1 + 0.008 * math.sin(3 * th + now * 0.9) + 0.006 * math.sin(5 * th - now * 0.7)
                pt = QPointF(c.x() + a * wob * math.copysign(abs(cs) ** 0.42, cs), c.y() + b * wob * math.copysign(abs(sn) ** 0.42, sn))
                if i == 0: path.moveTo(pt)
                else: path.lineTo(pt)
            path.closeSubpath(); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(QColor(*INK))); p.drawPath(path)   # solid behind the words
            paint_oil(p, path, c, 150, now * 0.04, dark=1.0, strength=1.2)
            pane_glint(p, c.x() - a * 0.80, c.y() - b * 0.80, 34, 70)   # one small window reflection up in the corner, clear of the text
        except Exception as e: log_msg(f"PANEL PAINT ERROR: {e}")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton: self._drag = e.globalPosition().toPoint() - self.pos()
    def mouseMoveEvent(self, e):
        if self._drag is not None and (e.buttons() & Qt.MouseButton.LeftButton): self.move(e.globalPosition().toPoint() - self._drag)
    def mouseReleaseEvent(self, e): self._drag = None

class WaterOverlay(QWidget):
    """Full-screen, click-through layer that plays the droplet splash."""
    FALL = 0.0       # no falling drop: the ripple simply starts
    WAKE = 0.6       # seconds the ripple takes to cross the whole screen
    LENGTH = 0.85    # the whole thing

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._t0 = None; self._snap = None; self._c = QPointF(0, 0); self._label = ""; self._frames = 0
        self._bottom = 0
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def _fit(self, screen):
        if self.geometry() != screen.geometry(): self.setGeometry(screen.geometry())
        self._bottom = screen.availableGeometry().bottom() - screen.geometry().y()   # stay above the taskbar

    def _present(self, interval):
        if not self.isVisible(): self.show()
        self.raise_(); self.timer.start(interval); self.update()

    def splash(self, screen, lx, ly, label):
        was_visible = self.isVisible()
        if was_visible: self.hide(); QApplication.processEvents()   # keep our own bubble out of the snapshot
        try: self._snap = screen.grabWindow(0); self._snap.setDevicePixelRatio(1.0)   # refracted inside the wake
        except: self._snap = None
        self._fit(screen); g = screen.geometry(); self._c = QPointF(lx - g.x(), ly - g.y()); self._label = ""   # a quick ripple and nothing else: no title over the screen
        self._t0 = time.monotonic(); self._frames = 0; self._present(8)

    def _tick(self):
        if self._t0 is not None and time.monotonic() - self._t0 > self.LENGTH:
            log_msg(f"SPLASH: {self._frames} frames, {self._frames / self.LENGTH:.0f} fps"); self._t0 = None; self._snap = None
        if self._t0 is None: self.timer.stop(); self.hide(); return
        self.update()

    def paintEvent(self, event):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self._t0 is not None: self._frames += 1; self._paint_splash(p, time.monotonic() - self._t0)
        except Exception as e: log_msg(f"WATER PAINT ERROR: {e}")

    def _paint_splash(self, p, t):
        """A drop lands and a ripple runs out across the screen, bending what is underneath like water. Nothing is
        covered or dimmed: the screen itself is the picture, and it is back to normal in about a second."""
        W, H = float(self.width()), float(self.height()); c = self._c; none = Qt.PenStyle.NoPen; nobrush = Qt.BrushStyle.NoBrush
        phase = time.monotonic() * 0.35
        if t < self.FALL:
            f = (t / self.FALL) ** 2; y = c.y() - H * 0.5 * (1 - f)
            p.save(); p.translate(c.x(), y); p.scale(0.84, 1.24); drop = QPainterPath(); drop.addEllipse(QPointF(0, 0), 13, 13)
            paint_oil(p, drop, QPointF(0, 0), 13, phase, dark=0.0, strength=1.1, smoke=1.0); oil_glare(p, 0, 0, 13, 13, lens=0.0, strength=1.0); p.restore(); return
        ti = t - self.FALL
        rmax = max(math.hypot(c.x() - x, c.y() - y) for x in (0.0, W) for y in (0.0, H)) * 1.05
        K, STEP = 0.082, 5.0                              # ripple spacing (about 77 px crest to crest) and how finely the bend is drawn
        full = QRectF(0, 0, W, H); src = QRectF(self._snap.rect()) if self._snap is not None else None
        # Two sets of rings: the splash, then the smaller one as the surface springs back. (delay, strength, speed)
        for delay, power, speed in ((0.0, 1.0, 1.0),):                      # one set of rings, once
            u = (ti - delay) / (self.WAKE / speed)
            if u <= 0 or u >= 1.3: continue
            front = rmax * (1 - (1 - min(u, 1.0)) ** 2.2) * (1.0 if speed == 1.0 else 0.86)
            life = max(0.0, 1 - u / 1.3) * min(1.0, u * 10); span = 130.0 + 200.0 * min(u, 1.0)     # the train lengthens as it travels
            env = lambda r: (math.sin(math.pi * min(1.0, (front - r) / span)) ** 0.8) * (1 - 0.45 * (front - r) / span)
            if src is not None:
                amp = 5.5 * power * life; r = max(STEP, front - span)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)            # hard-edged bands are far quicker to cut, and the picture hides the joins
                while r < front:
                    mid = r + STEP / 2.0; d = amp * env(mid) * math.sin((front - mid) * K)          # how far the picture is pushed along the radius here
                    if abs(d) > 0.3:
                        band = QPainterPath(); band.addEllipse(c, r + STEP, r + STEP); band.addEllipse(c, r, r)
                        k = mid / max(1.0, mid - d)
                        p.save(); p.setClipPath(band); p.translate(c); p.scale(k, k); p.translate(-c); p.drawPixmap(full, self._snap, src); p.restore()
                    r += STEP
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            # Light on the water, and no drawn lines: each crest carries a soft sheen on the side facing the light
            # (upper left) and a fainter one opposite, the way a real ripple picks up the sky.
            p.setBrush(nobrush)
            for n in range(3):
                r = front - (1.5708 + 6.28318 * n) / K
                if r < 10 or r > front: continue
                a = life * power * env(r); box = QRectF(c.x() - r, c.y() - r, r * 2, r * 2)
                for width, alpha in ((30.0, 13), (17.0, 20), (7.0, 30)):
                    p.setPen(QPen(QColor(255, 255, 255, int(alpha * a)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawArc(box, 80 * 16, 110 * 16)
                    p.setPen(QPen(QColor(235, 244, 255, int(alpha * a * 0.45)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawArc(box, 265 * 16, 100 * 16)
        if self._label and ti > 0.12:
            a = min(1.0, (ti - 0.12) / 0.16) * min(1.0, max(0.0, (self.LENGTH - self.FALL - ti) / 0.28))
            font = QFont("Segoe UI", 34); font.setWeight(QFont.Weight.Black); font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5); fm = QFontMetrics(font)
            text = fm.elidedText(self._label, Qt.TextElideMode.ElideRight, int(W - 200)); tw = fm.horizontalAdvance(text); h = fm.height() + 34
            pill = QRectF(c.x() - (tw + 150) / 2.0, c.y() - h / 2.0, tw + 150, h)
            pill.moveLeft(max(20.0, min(W - pill.width() - 20, pill.x()))); pill.moveTop(max(20.0, min(H - pill.height() - 20, pill.y())))
            p.setOpacity(a); glass_pill(p, pill, phase)
            oil_bead(p, pill.x() + h / 2.0 + 4, pill.center().y(), h * 0.27, phase)
            words = QRectF(pill.x() + h + 2, pill.y(), tw + 8, h)
            p.setFont(font); p.setPen(QPen(QBrush(pastel_text(words.topLeft(), words.topRight())), 1)); p.drawText(words, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text); p.setOpacity(1.0)

class FrameClose(QWidget):
    """The little X on the corner of the dictation frame. The frame itself lets clicks through; this is the one part that takes one."""
    def __init__(self, on_close):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Stop Dictation"); self.setFixedSize(30, 30); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setMouseTracking(True)
        self.setToolTip("Stop dictating"); self._on_close = on_close; self._hot = False

    def enterEvent(self, e): self._hot = True; self.update()
    def leaveEvent(self, e): self._hot = False; self.update()
    def mousePressEvent(self, e):
        self.hide(); self._on_close()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(150, 235, 255, 200), 1.4)); p.setBrush(QColor("#F28C28") if self._hot else QColor(10, 13, 20, 240)); p.drawEllipse(QRectF(2, 2, 26, 26))
        p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(QPointF(10.5, 10.5), QPointF(19.5, 19.5)); p.drawLine(QPointF(19.5, 10.5), QPointF(10.5, 19.5))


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


def clips_load():
    try:
        with open(os.path.join(clips_dir(), "clips.json"), encoding="utf-8") as f:
            return sorted([c for c in json.load(f) if isinstance(c, dict) and c.get("id")], key=lambda c: -int(c["id"]))
    except Exception: return []


def clips_save(items):
    os.makedirs(clips_dir(), exist_ok=True); path = os.path.join(clips_dir(), "clips.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(items, f, indent=1)
    os.replace(path + ".tmp", path)


class ClipShelf(QWidget):
    """Bubbl's own clipboard, as a shelf down the side of the screen. It never takes the keyboard, so the app you were
    typing in keeps it: click a clip to paste it there, drag a clip into any app (text, a picture, or the picture's file),
    right-click for copy, pin, delete. Clip 1 is the newest. Bubbl's voice commands write the same clips.json."""
    W, HEAD, GAP = 300, 44, 8

    def __init__(self, owner=None):
        super().__init__()
        self.owner = owner
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Clips"); self.setMouseTracking(True)
        self.items = []; self.rects = []; self.scroll = 0; self.hover = None; self._press = None; self._mtime = 0; self._thumbs = {}; self._drag = None
        self.timer = QTimer(self); self.timer.timeout.connect(self._watch); self.timer.start(800)
        self.reload()

    # ---- data
    def _watch(self):
        if not self.isVisible(): return
        try: m = os.path.getmtime(os.path.join(clips_dir(), "clips.json"))
        except OSError: m = 0
        if m != self._mtime: self.reload()

    def reload(self):
        try: self._mtime = os.path.getmtime(os.path.join(clips_dir(), "clips.json"))
        except OSError: self._mtime = 0
        self.items = clips_load(); self._layout(); self.update()

    def _thumb(self, c):
        key = (c.get("file"), c.get("id"))
        if key not in self._thumbs:
            pm = QPixmap(c.get("file") or "")
            big = not pm.isNull() and (pm.width() > self.W - 44 or pm.height() > 120)          # small pictures stay their own size
            self._thumbs[key] = (pm.scaled(self.W - 44, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if big else pm) if not pm.isNull() else None
        return self._thumbs[key]

    def _height_of(self, c):
        if c.get("kind") == "image":
            t = self._thumb(c); return 34 + (t.height() if t else 40) + 10
        if c.get("kind") == "text":
            fm = QFontMetrics(self._body()); lines = min(3, max(1, len([l for l in str(c.get("text", "")).splitlines() if l.strip()])))
            return 34 + lines * (fm.height() + 1) + 8
        return 70

    @staticmethod
    def _body():
        f = QFont("Segoe UI"); f.setPointSizeF(9.5); return f

    def _layout(self):
        a = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        h = min(a.height() - 40, self.HEAD + 12 + sum(self._height_of(c) + self.GAP for c in self.items[:60]) + (60 if not self.items else 0))
        x = a.right() - self.W - 16
        for w in (getattr(self.owner, "home", None), self.owner):           # never under the bubble (whichever one is showing): beside it instead
            if isinstance(w, QWidget) and w.isVisible():
                hg = w.frameGeometry()
                if hg.width() < a.width() / 2 and QRect(x, a.top() + 24, self.W, max(140, h)).intersects(hg): x = max(a.left() + 8, hg.left() - self.W - 12)
        self.setGeometry(x, a.top() + 24, self.W, max(140, h))
        self.rects = []; y = self.HEAD + 6 - self.scroll
        for c in self.items:
            hh = self._height_of(c); self.rects.append(QRectF(10, y, self.W - 20, hh)); y += hh + self.GAP
        self._content = y + self.scroll

    # ---- showing
    def show_shelf(self): self.reload(); self.show(); self.raise_()
    def toggle(self): self.hide() if self.isVisible() else self.show_shelf()

    def _close_rect(self): return QRectF(self.W - 38, 10, 24, 24)

    def paintEvent(self, e):
        try:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            bg = QPainterPath(); bg.addRoundedRect(QRectF(0.5, 0.5, self.W - 1, self.height() - 1), 14, 14)
            p.fillPath(bg, QColor(16, 18, 24, 250)); p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawPath(bg)
            f = QFont("Segoe UI"); f.setPointSizeF(11); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor(INK_TEXT))
            p.drawText(QRectF(16, 0, 200, self.HEAD), Qt.AlignmentFlag.AlignVCenter, f"My clips  ({len(self.items)})")
            x = self._close_rect(); p.setPen(QPen(QColor(255, 255, 255, 170), 1.8)); m = 7
            p.drawLine(QPointF(x.left() + m, x.top() + m), QPointF(x.right() - m, x.bottom() - m)); p.drawLine(QPointF(x.right() - m, x.top() + m), QPointF(x.left() + m, x.bottom() - m))
            p.setClipRect(QRectF(0, self.HEAD, self.W, self.height() - self.HEAD - 6))
            if not self.items:
                f2 = QFont("Segoe UI"); f2.setPointSizeF(9.5); p.setFont(f2); p.setPen(QColor(255, 255, 255, 170))
                p.drawText(QRectF(18, self.HEAD + 4, self.W - 36, 80), Qt.TextFlag.TextWordWrap, "Nothing clipped yet. Select something and say \"clip this\", or say \"clip the screen\".")
            small = QFont("Segoe UI"); small.setPointSizeF(8); body = QFont("Segoe UI"); body.setPointSizeF(9.5)
            for i, (c, r) in enumerate(zip(self.items, self.rects)):
                if r.bottom() < self.HEAD or r.top() > self.height(): continue
                card = QPainterPath(); card.addRoundedRect(r, 9, 9)
                p.fillPath(card, QColor(255, 255, 255, 34 if self.hover == i else 18))
                p.setPen(QPen(QColor(255, 255, 255, 70 if self.hover == i else 26), 1)); p.drawPath(card)
                p.setFont(small); p.setPen(QColor(255, 255, 255, 150))
                tag = f"{i + 1}" + ("  pinned" if c.get("pin") else "") + f"   {c.get('src') or ''}"
                p.drawText(QRectF(r.left() + 10, r.top() + 4, r.width() - 80, 20), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(small).elidedText(tag, Qt.TextElideMode.ElideRight, int(r.width() - 90)))
                p.drawText(QRectF(r.right() - 70, r.top() + 4, 62, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, str(c.get("t", ""))[11:16])
                inner = QRectF(r.left() + 10, r.top() + 26, r.width() - 20, r.height() - 32)
                if c.get("kind") == "image":
                    t = self._thumb(c)
                    if t: p.drawPixmap(int(inner.left() + (inner.width() - t.width()) / 2), int(inner.top()), t)
                    else: p.setFont(body); p.drawText(inner, Qt.AlignmentFlag.AlignCenter, "(picture missing)")
                elif c.get("kind") == "files":
                    p.setFont(body); p.setPen(QColor(INK_TEXT)); names = [os.path.basename(x) for x in c.get("files") or []]
                    p.drawText(inner, Qt.TextFlag.TextWordWrap, (f"{len(names)} files: " if len(names) > 1 else "File: ") + ", ".join(names)[:160])
                else:
                    p.setFont(body); p.setPen(QColor(INK_TEXT)); fm = QFontMetrics(body)
                    lines = [l for l in str(c.get("text", "")).splitlines() if l.strip()][:3] or [""]
                    for k, line in enumerate(lines):
                        p.drawText(QRectF(inner.left(), inner.top() + k * (fm.height() + 1), inner.width(), fm.height()), Qt.AlignmentFlag.AlignVCenter,
                                   fm.elidedText(line.strip(), Qt.TextElideMode.ElideRight, int(inner.width())))
            if self._content > self.height():                                  # a thin scroll mark when the shelf is longer than the screen
                span = self.height() - self.HEAD - 12; frac = span / self._content
                top = self.HEAD + 6 + (self.scroll / self._content) * span
                p.setClipping(False); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 60))
                p.drawRoundedRect(QRectF(self.W - 6, top, 3, max(24, span * frac)), 1.5, 1.5)
        except Exception as ex: log_msg(f"CLIPS PAINT ERROR: {ex}")

    def _at(self, pos):
        for i, r in enumerate(self.rects):
            if r.contains(pos) and pos.y() > self.HEAD: return i
        return None

    def wheelEvent(self, e):
        room = max(0, self._content - self.height() + 10)
        self.scroll = max(0, min(room, self.scroll - e.angleDelta().y() / 2)); self._layout(); self.update()

    def mouseMoveEvent(self, e):
        i = self._at(e.position())
        if i != self.hover: self.hover = i; self.update()
        if self._press and (e.buttons() & Qt.MouseButton.LeftButton) and (e.position() - self._press[1]).manhattanLength() > 10:
            c = self.items[self._press[0]]; self._press = None; self._start_drag(c)

    def leaveEvent(self, e): self.hover = None; self.update()

    def mousePressEvent(self, e):
        self._target = ctypes.windll.user32.GetForegroundWindow()            # the app you were in: the shelf never takes the keyboard from it
        if e.button() == Qt.MouseButton.LeftButton:
            if self._close_rect().contains(e.position()): self.hide(); return
            i = self._at(e.position())
            if i is not None: self._press = (i, e.position())
        elif e.button() == Qt.MouseButton.RightButton:
            i = self._at(e.position())
            if i is not None: self._menu(i, e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e):
        if self._press and e.button() == Qt.MouseButton.LeftButton:
            i = self._press[0]; self._press = None
            if i < len(self.items): self.paste(self.items[i])

    # ---- moving clips into other apps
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
        d.exec(Qt.DropAction.CopyAction)

    PRIVATE = (('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', b"\0"),
               ('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"', b"\0\0\0\0"),
               ('application/x-qt-windows-mime;value="CanUploadToCloudClipboard"', b"\0\0\0\0"))

    def copy(self, c, private=False):
        md = self._mime(c, with_file=c.get("kind") != "image")
        if private:                                                        # only borrowed for a paste: keep it out of Win+V history
            for fmt, val in self.PRIVATE: md.setData(fmt, val)
        QGuiApplication.clipboard().setMimeData(md)

    def paste(self, c):
        """Into the app you were in. The Windows clipboard is borrowed for a moment and then put back."""
        cb = QGuiApplication.clipboard(); old = cb.mimeData(); keep = None
        if old is not None:
            from PyQt6.QtCore import QMimeData
            keep = QMimeData()
            for fmt in old.formats():
                if "CanIncludeInClipboardHistory" in fmt or "CanUploadToCloudClipboard" in fmt or "ExcludeClipboard" in fmt: continue
                try: keep.setData(fmt, old.data(fmt))
                except Exception: pass
            for fmt, val in self.PRIVATE: keep.setData(fmt, val)          # already in your history from when you copied it
        self.copy(c, private=True)
        hwnd = getattr(self, "_target", 0)
        if hwnd and hwnd != int(self.winId()): ctypes.windll.user32.SetForegroundWindow(hwnd)
        def keys():
            k = ctypes.windll.user32.keybd_event
            k(0x11, 0, 0, 0); k(0x56, 0, 0, 0); k(0x56, 0, 2, 0); k(0x11, 0, 2, 0)
        QTimer.singleShot(90, keys)
        if keep is not None: QTimer.singleShot(900, lambda: cb.setMimeData(keep))
        log_msg(f"CLIPS: pasted clip {c.get('id')} ({c.get('kind')})")

    def _menu(self, i, at):
        from PyQt6.QtWidgets import QMenu
        c = self.items[i]; m = QMenu(self)
        a_paste = m.addAction("Paste it where I was"); a_copy = m.addAction("Copy to the Windows clipboard")
        a_pin = m.addAction("Unpin" if c.get("pin") else "Pin (never scrolls off)")
        a_open = m.addAction("Open the picture" if c.get("kind") == "image" else "Show the files" if c.get("kind") == "files" else None) if c.get("kind") != "text" else None
        m.addSeparator(); a_del = m.addAction("Delete")
        got = m.exec(at)
        if got is None: return
        if got == a_paste: self.paste(c)
        elif got == a_copy: self.copy(c)
        elif got == a_open:
            target = c.get("file") or (c.get("files") or [None])[0]
            if target: os.startfile(target if c.get("kind") == "image" else os.path.dirname(target))
        elif got in (a_pin, a_del):
            items = clips_load()
            if got == a_pin:
                for x in items:
                    if x["id"] == c["id"]: x["pin"] = not c.get("pin")
            else:
                items = [x for x in items if x["id"] != c["id"]]
                if c.get("file") and not any(x.get("file") == c["file"] for x in items):
                    try: os.remove(c["file"])
                    except OSError: pass
            clips_save(items); self.reload()

class Annotations(QWidget):
    """Words, arrows, boxes and circles laid over one screen, like notes on a picture. Click-through: everything underneath
    still works. Items arrive in this screen's logical pixels."""
    FADE = 0.25

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bubbl Annotations"); self.items = []; self.title = ""; self._t0 = 0.0; self._until = 0.0; self._closing = None
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)

    def show_items(self, screen, items, title, ttl):
        self.setGeometry(screen.geometry()); self.items = items; self.title = title; self._t0 = time.monotonic(); self._until = self._t0 + ttl; self._closing = None
        self.show(); self.raise_(); self.timer.start(33); self.update()

    def clear(self):
        if self.isVisible() and self._closing is None: self._closing = time.monotonic()

    def _tick(self):
        now = time.monotonic()
        if self._closing is None and now > self._until: self._closing = now
        if self._closing is not None and now - self._closing > self.FADE: self.timer.stop(); self.hide(); self.items = []; return
        self.timer.setInterval(33 if now - self._t0 < 1.0 or self._closing is not None else 120); self.update()

    def _pill(self, p, text, anchor, placed, n=0, big=False, prefer=(1, -1)):
        """A dark glass label with the words, put near anchor where it overlaps nothing already placed. Returns its rect."""
        f = QFont("Segoe UI"); f.setPointSizeF(13.0 if big else 10.5); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); maxw = 360 if not big else 520
        lines = []
        for para in str(text).split("\n"):
            cur = ""
            for w in para.split():
                t = f"{cur} {w}".strip()
                if fm.horizontalAdvance(t) <= maxw or not cur: cur = t
                else: lines.append(cur); cur = w
            if cur: lines.append(cur)
        lines = lines[:5] or [""]
        tw = max(fm.horizontalAdvance(l) for l in lines); badge = 26 if n else 0
        w = tw + 28 + badge; h = fm.height() * len(lines) + 16; W, H = self.width(), self.height()
        cands = []
        for dx, dy in ((prefer[0] * 40, prefer[1] * 50), (40, 40), (-40 - w, -50), (-40 - w, 40), (40, -50 - h), (-w / 2, 46), (-w / 2, -60 - h)):
            r = QRectF(anchor.x() + dx, anchor.y() + dy, w, h)
            r.moveLeft(max(6, min(W - w - 6, r.left()))); r.moveTop(max(6, min(H - h - 6, r.top())))
            cands.append(r)
        rect = next((r for r in cands if not any(r.adjusted(-6, -6, 6, 6).intersects(o) for o in placed)), cands[0])
        for _ in range(12):                                                    # still on top of another: step down until it is not
            if not any(rect.adjusted(-6, -6, 6, 6).intersects(o) for o in placed): break
            rect.moveTop(min(H - h - 6, rect.top() + h + 8))
        path = QPainterPath(); path.addRoundedRect(rect, 14, 14)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(*INK, 232)); p.drawPath(path)
        p.setPen(QPen(QColor(125, 211, 252, 200), 1.4)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        if n:
            bc = QPointF(rect.left() + 18, rect.top() + h / 2); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#7DD3FC")); p.drawEllipse(bc, 10, 10)
            bf = QFont("Segoe UI", 9); bf.setWeight(QFont.Weight.Bold); p.setFont(bf); p.setPen(QColor(*INK)); p.drawText(QRectF(bc.x() - 10, bc.y() - 10, 20, 20), Qt.AlignmentFlag.AlignCenter, str(n))
        p.setFont(f); p.setPen(QColor(INK_TEXT))
        for i, l in enumerate(lines): p.drawText(QRectF(rect.left() + 14 + badge, rect.top() + 8 + i * fm.height(), tw + 4, fm.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, l)
        placed.append(rect)
        return rect

    def _arrow(self, p, a, b, col):
        p.setPen(QPen(QColor(*INK, 150), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(a, b)      # a dark edge so it shows on light pages too
        p.setPen(QPen(col, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(a, b)
        ang = math.atan2(b.y() - a.y(), b.x() - a.x()); L = 22
        head = QPolygonF([b, QPointF(b.x() - L * math.cos(ang - 0.45), b.y() - L * math.sin(ang - 0.45)), QPointF(b.x() - L * math.cos(ang + 0.45), b.y() - L * math.sin(ang + 0.45))])
        p.setPen(QPen(QColor(*INK, 170), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.setBrush(col); p.drawPolygon(head)

    def paintEvent(self, e):
        try:
            now = time.monotonic(); a = min(1.0, (now - self._t0) / self.FADE)
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setOpacity(a)
            accent = QColor("#7DD3FC"); glow = QColor(125, 211, 252, 70); placed = []
            pulse = 0.5 + 0.5 * math.sin(now * 3.0)
            # outlines first, so no label is drawn under a line
            for it in self.items:
                k = it["kind"]
                if k == "box":
                    r = it["rect"]; p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, 140), 7)); p.drawRoundedRect(r, 10, 10); p.setPen(QPen(accent, 3)); p.drawRoundedRect(r, 10, 10)
                    placed.append(r)
                elif k == "circle":
                    c, rr = it["at"], it["r"]; p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(*INK, 140), 7)); p.drawEllipse(c, rr, rr); p.setPen(QPen(accent, 3)); p.drawEllipse(c, rr, rr)
                elif k == "label":
                    c = it["at"]; p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(125, 211, 252, int(60 + 60 * pulse))); p.drawEllipse(c, 13, 13)
                    p.setBrush(QColor(*INK)); p.drawEllipse(c, 7.5, 7.5); p.setBrush(accent); p.drawEllipse(c, 5.0, 5.0); placed.append(QRectF(c.x() - 14, c.y() - 14, 28, 28))
                elif k == "arrow":
                    self._arrow(p, it["from"], it["to"], accent)
            if self.title:
                self._pill(p, self.title, QPointF(self.width() / 2, 10), placed, big=True, prefer=(0, 0))
            for i, it in enumerate(self.items):
                k = it["kind"]; text = it.get("text", ""); n = it.get("n", 0)
                if not text: continue
                if k == "box":
                    r = it["rect"]; self._pill(p, text, QPointF(r.left(), r.top()), placed, n, prefer=(0, -0.85))
                elif k == "circle":
                    c, rr = it["at"], it["r"]; self._pill(p, text, QPointF(c.x() + rr * 0.7, c.y() - rr * 0.7), placed, n)
                elif k == "label":
                    c = it["at"]; side = (1, -1) if i % 2 == 0 else (-1, 1)
                    r = self._pill(p, text, c, placed, n, prefer=side)
                    end = QPointF(max(r.left(), min(r.right(), c.x())), r.top() if r.top() > c.y() else r.bottom())
                    p.setPen(QPen(QColor(*INK, 150), 5.0)); p.drawLine(c, end); p.setPen(QPen(QColor(125, 211, 252, 230), 2.2)); p.drawLine(c, end)        # a leader line from the dot to its words
                elif k == "arrow":
                    self._pill(p, text, it["from"], placed, n, prefer=(-0.5, 0.4))
                elif k == "text":
                    self._pill(p, text, it["at"], placed, n, big=True, prefer=(0.3, 0.3))
        except Exception as ex: log_msg(f"ANNOTATE PAINT ERROR: {ex}")


class Spotlight(QWidget):
    """Full-screen, click-through layer for showing rather than doing. It dims the screen and leaves pools of
    light on the things being pointed out, parks a bubble with a few words beside each one, and can hold an
    explainer diagram. Nothing here takes clicks: what is underneath stays usable."""
    FADE = 0.22

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setWindowTitle("Bubbl Spotlight")
        self._items = []; self._diagram = None; self._dim = 0.62; self._t0 = 0.0; self._until = 0.0; self._closing = None
        self._sketch = None; self._new_at = 0.0; self._model = None
        self._cover = None; self._lv = 0.0; self._lvs = 0.0       # a box the bubble is wrapped round (rect, a few words), and the microphone level
        self._frame = None; self.frame_closed = False; self.closer = FrameClose(self._close_frame)      # the outline round a box being dictated into, and its X
        self._box = None                                          # where the card being shown is (a diagram, a solid, a drawing), for its X
        self._zoom = None                                         # a close-up: (where it is on screen, a picture of it, a few words)
        self.hover = QTimer(self); self.hover.setInterval(120); self.hover.timeout.connect(self._hover); self.hover.start()
        self._font = QFont("Segoe UI", 11); self._font.setWeight(QFont.Weight.DemiBold)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self._tick)

    def _begin(self, screen, ttl, keep_zoom=False):
        if not keep_zoom: self._zoom = None
        if self.geometry() != screen.geometry(): self.setGeometry(screen.geometry())
        fresh = not self.isVisible() or self._closing is not None
        if fresh: self._t0 = time.monotonic()
        self._closing = None; self._until = time.monotonic() + ttl
        if not self.isVisible(): self.show()
        self.raise_(); self.timer.start(16); self.update()

    def show_items(self, screen, items, dim, ttl):
        """items: [(QRectF in this screen's logical pixels, words, number or 0)]."""
        self._items = items; self._diagram = None; self._sketch = None; self._model = None; self._dim = dim; self._begin(screen, ttl)

    def show_zoom(self, screen, rect, pix, label, ttl):
        """A close-up: the part of the screen asked for (a paragraph, a line, a logo), outlined where it is and shown large and sharp in a card."""
        self._zoom = (rect, pix, label); self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._cover = None; self._frame = None
        self._dim = 0.55; self._begin(screen, ttl, keep_zoom=True)

    def show_diagram(self, screen, spec, ttl):
        self._diagram = spec; self._items = []; self._sketch = None; self._model = None; self._dim = 0.5; self._begin(screen, ttl)

    def show_wrap(self, screen, rect, label, ttl):
        """The bubble wrapped round a box on screen (the one being dictated into): nothing dimmed, nothing covered."""
        self._cover = (rect, label); self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._begin(screen, ttl)

    def show_frame(self, screen, rect, hint, ttl, new=False, below=None):
        """An outline round the box being dictated into, a few words outside it, and an X on its corner. Nothing inside is covered."""
        if new: self.frame_closed = False
        if self.frame_closed: return                                # the X was pressed: stay gone until the next dictation starts
        self._frame = (rect, hint); self._below = below; self._cover = None; self._items = []; self._diagram = None; self._sketch = None; self._model = None; self._begin(screen, ttl)
        g = screen.geometry(); x = g.x() + min(rect.right() - 8, g.width() - 34); y = g.y() + max(rect.top() - 22, 2)
        self.closer.move(int(x), int(y))
        if not self.closer.isVisible(): self.closer.show()
        self.closer.raise_()

    def _close_frame(self):
        if self._frame is None:                                   # the X on a diagram, a solid or a drawing: put it away
            self.clear(); return
        self.frame_closed = True; self._frame_gone()

    def _hover(self):
        """The mouse over a card Bubbl put up: a small X on its corner, so it can always be put away by hand."""
        if self._frame is not None or not self.isVisible() or self._closing is not None or self._box is None or (self._diagram is None and self._model is None and self._sketch is None and self._zoom is None):
            if self._frame is None and self.closer.isVisible(): self.closer.hide()
            return
        c = QCursor.pos(); g = self.geometry(); b = self._box.translated(g.x(), g.y())
        near = b.adjusted(-24, -40, 24, 24).contains(QPointF(c)) or self.closer.geometry().contains(c)
        if near:
            self.closer.setToolTip("Close"); self.closer.move(int(b.right() - 40), int(b.top() + 10))
            if not self.closer.isVisible(): self.closer.show()
            self.closer.raise_()
        elif self.closer.isVisible():
            self.closer.hide()

    def _frame_gone(self):
        self.closer.hide()
        if self._frame is not None and self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def show_model(self, screen, spec, ttl):
        """A simple solid turning slowly in a bubble: what a box or a cylinder of those sizes looks like, before anything is built."""
        self._model = spec; self._mesh = None; self._items = []; self._diagram = None; self._cover = None; self._sketch = None; self._dim = 0.35; self._begin(screen, ttl)

    def show_sketch(self, screen, shapes, ttl):
        """The drawing bubble: simple shapes on a card, added one at a time by voice."""
        fresh = self._sketch is None
        self._sketch = shapes; self._items = []; self._diagram = None; self._cover = None; self._model = None; self._dim = 0.3
        if fresh or not self.isVisible(): self._begin(screen, ttl)
        else: self._until = time.monotonic() + ttl; self._closing = None; self._new_at = time.monotonic(); self.timer.start(16); self.update()

    def level(self, v):
        self._lv = max(0.0, min(1.0, float(v)))

    def active(self): return self.isVisible() and self._closing is None

    def clear(self):
        self.closer.hide()
        if self.isVisible() and self._closing is None: self._closing = time.monotonic(); self.timer.start(16)

    def _tick(self):
        now = time.monotonic()
        if self._closing is None and now > self._until: self._closing = now
        if self._closing is not None and now - self._closing > self.FADE:
            self.timer.stop(); self.hide(); self.closer.hide(); self._zoom = None; self._items = []; self._diagram = None; self._cover = None; self._sketch = None; self._model = None; self._frame = None; self._closing = None; return
        self._lvs += (self._lv - self._lvs) * 0.35; self._lv *= 0.86
        settled = self._closing is None and now - self._t0 > 0.6 and self._cover is None and now - self._new_at > 0.4
        self.timer.setInterval(33 if (self._model is not None or (self._frame is not None and self._closing is None and now - self._t0 > 0.4)) else 50 if settled else 16)     # once it has arrived only the oil film keeps moving (a turning solid stays smooth)
        self.update()

    def _wrap(self, fm, text, max_w, max_lines):
        lines, cur = [], ""
        for word in str(text).split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        if len(lines) > max_lines: lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]

    def paintEvent(self, event):
        try:
            now = time.monotonic(); a = min(1.0, (now - self._t0) / self.FADE)
            if self._closing is not None: a *= max(0.0, 1 - (now - self._closing) / self.FADE)
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self._frame is not None: self._paint_frame(p, a, now)
            elif self._zoom is not None: self._paint_zoom(p, a, now)
            elif self._diagram is not None: self._paint_diagram(p, a, now)
            elif self._model is not None: self._paint_model(p, a, now)
            elif self._sketch is not None: self._paint_sketch(p, a, now)
            elif self._cover is not None: self._paint_wrap(p, a, now)
            elif self._items: self._paint_spot(p, a, now)
        except Exception as e: log_msg(f"SPOTLIGHT PAINT ERROR: {e}")

    # ---- a solid, turning: boxes, cylinders, cones, spheres, tubes
    def _solid(self, spec):
        """Faces of the solid as lists of (x, y, z), z up, scaled to fit a unit ball."""
        kind = str(spec.get("kind", "box")); d = spec.get("dims") or {}; g = lambda k, v: float(d.get(k, v) or v); faces = []
        def ring(r, z, n=36): return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
        def wall(a, b, flip=False):
            n = len(a)
            for i in range(n):
                q = [a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]]; faces.append(q[::-1] if flip else q)
        if kind in ("box", "cube", "block", "plate"):
            x, y, z = g("x", 30) / 2, g("y", 20) / 2, g("z", 10) / 2
            v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
            faces = [[v[i] for i in f] for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))]
        elif kind in ("octahedron", "pyramid", "tetrahedron"):
            s = g("s", 30) / 2
            if kind == "octahedron":
                v = [(s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)]
                faces = [[v[i] for i in f] for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
            elif kind == "pyramid":
                v = [(-s, -s, -s * 0.7), (s, -s, -s * 0.7), (s, s, -s * 0.7), (-s, s, -s * 0.7), (0, 0, s * 0.9)]
                faces = [[v[i] for i in f] for f in ((0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4))]
            else:
                v = [(s, s, s), (s, -s, -s), (-s, s, -s), (-s, -s, s)]
                faces = [[v[i] for i in f] for f in ((0, 1, 2), (0, 3, 1), (0, 2, 3), (1, 3, 2))]
        elif kind == "sphere":
            r = g("r", 15); la, lo = 12, 24
            P = lambda i, j: (r * math.sin(math.pi * i / la) * math.cos(2 * math.pi * j / lo), r * math.sin(math.pi * i / la) * math.sin(2 * math.pi * j / lo), r * math.cos(math.pi * i / la))
            faces = [[P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)] for i in range(la) for j in range(lo)]
        else:
            h = g("h", 30) / 2; r1 = g("r", 10); r2 = g("r2", r1) if kind == "cone" else r1; inner = g("inner", 0) if kind in ("tube", "ring", "pipe") else 0.0
            lo, hi = ring(r1, -h), ring(max(r2, 0.01), h); wall(lo, hi); faces.append(lo[::-1])
            if inner > 0:
                ilo, ihi = ring(inner, -h), ring(inner, h); wall(ilo, ihi, flip=True); wall(hi, ihi)
            else: faces.append(hi)
        size = max(1e-6, max(math.sqrt(x * x + y * y + z * z) for f in faces for x, y, z in f))
        return [[(x / size, y / size, z / size) for x, y, z in f] for f in faces]

    def _paint_model(self, p, a, now):
        W, H = float(self.width()), float(self.height()); spec = self._model or {}; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        if spec.get("kind") == "mesh": return self._paint_mesh(p, a, now, spec)
        if getattr(self, "_mesh", None) is None: self._mesh = self._solid(spec)
        cw = ch = 560.0; card = QRectF(W / 2 - cw / 2, H / 2 - ch / 2 - 20, cw, ch + 70); body = QPainterPath(); body.addRoundedRect(card, 44, 44); self._box = QRectF(card)
        p.setOpacity(a); p.setPen(none); p.setBrush(QColor(*INK, 244)); p.drawPath(body)
        paint_oil(p, body, card.center(), 150, now * 0.05, dark=1.0, strength=1.1)
        ang = now * 0.8; ca, sa = math.cos(ang), math.sin(ang); tilt = math.radians(-62); ct, st = math.cos(tilt), math.sin(tilt); S = 190.0; cx, cy = card.center().x(), card.top() + ch / 2 + 6
        col = spec.get("colour") or [125, 211, 252]; L = (0.35, 0.5, 0.79); drawn = []
        for f in self._mesh:
            pts = []
            for x, y, z in f:
                x, y = x * ca - y * sa, x * sa + y * ca                    # turning about its own upright
                y, z = y * ct - z * st, y * st + z * ct                    # tipped toward the viewer
                pts.append((x, y, z))
            ax, ay, az = (pts[1][i] - pts[0][i] for i in range(3)); bx, by, bz = (pts[2][i] - pts[0][i] for i in range(3))
            nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx; ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            if nz / ln < -0.02: continue                                    # facing away
            lit = max(0.0, (nx * L[0] + ny * L[1] + nz * L[2]) / ln)
            drawn.append((sum(q[2] for q in pts) / len(pts), pts, 0.30 + 0.70 * lit))
        edge = QPen(QColor(8, 12, 20, 110), 1.0)
        for _, pts, k in sorted(drawn, key=lambda d: d[0]):
            poly = QPolygonF([QPointF(cx + q[0] * S, cy - q[1] * S) for q in pts])
            p.setPen(edge if len(self._mesh) < 60 else none); p.setBrush(QColor(int(col[0] * k), int(col[1] * k), int(col[2] * k))); p.drawPolygon(poly)
        f = QFont("Segoe UI", 13); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor(INK_TEXT)); fm = QFontMetrics(f)
        p.drawText(QRectF(card.left() + 20, card.bottom() - 96, cw - 40, 36), Qt.AlignmentFlag.AlignCenter, fm.elidedText(str(spec.get("label", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        hf = QFont("Segoe UI", 9); p.setFont(hf); p.setPen(QColor("#9FB0C6"))
        p.drawText(QRectF(card.left() + 20, card.bottom() - 54, cw - 40, 28), Qt.AlignmentFlag.AlignCenter, QFontMetrics(hf).elidedText(str(spec.get("hint", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        p.setOpacity(1.0)

    # ---- a real BREPcode model, turning, in one of its looks
    def _paint_mesh(self, p, a, now, spec):
        import numpy as np
        if getattr(self, "_mesh_for", None) != spec.get("mesh"):
            try: self._tris = np.load(spec["mesh"]).astype("float64")
            except Exception as e: log_msg(f"MESH LOAD ERROR: {e}"); self._tris = np.zeros((0, 3, 3))
            self._mesh_for = spec.get("mesh"); n = len(self._tris)
            self._seed = np.random.default_rng(7).random(n); self._zrel = (self._tris[:, :, 2].mean(1) + 1) / 2 if n else np.zeros(0)
        W, H = float(self.width()), float(self.height()); none = Qt.PenStyle.NoPen
        cw = ch = 600.0; card = QRectF(W / 2 - cw / 2, H / 2 - ch / 2 - 20, cw, ch + 70); body = QPainterPath(); body.addRoundedRect(card, 44, 44); self._box = QRectF(card)
        p.setOpacity(a); p.setPen(none); p.setBrush(QColor(*INK, 244)); p.drawPath(body)
        paint_oil(p, body, card.center(), 150, now * 0.05, dark=1.0, strength=1.1)
        t = self._tris
        if len(t):
            ang = now * 0.6; ca, sa = math.cos(ang), math.sin(ang); tilt = math.radians(-64); ct, st = math.cos(tilt), math.sin(tilt)
            x, y, z = t[..., 0], t[..., 1], t[..., 2]
            x, y = x * ca - y * sa, x * sa + y * ca; y, z = y * ct - z * st, y * st + z * ct
            P = np.stack([x, y, z], -1); n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); ln = np.linalg.norm(n, axis=1); ln[ln == 0] = 1; n = n / ln[:, None]
            finish = spec.get("finish", "matte"); clear = finish == "clear"
            vis = np.ones(len(t), bool)                                   # a lightened mesh's faces can point either way: draw them all, back to front
            n = n * np.where(n[:, 2:3] < 0, -1.0, 1.0)                  # and light each as if it faces the viewer
            L = np.array([0.35, 0.5, 0.79]); dif = np.clip(n @ L, 0, 1)
            col = np.array(spec.get("colour") or [125, 211, 252], dtype="float64") / 255.0
            base = np.tile(col, (len(t), 1)); k = 0.30 + 0.70 * dif
            if finish in ("gloss", "metal", "clear"):
                R = 2 * (n @ L)[:, None] * n - L; spec_ = np.clip(R[:, 2], 0, 1) ** (14 if finish == "metal" else 30)
                k = (0.28 + 0.8 * dif) if finish == "metal" else k
                base = base * k[:, None] + spec_[:, None] * (0.85 if finish == "metal" else 0.6); k = np.ones(len(t))
            elif finish in ("rainbow", "holo", "irid", "silk"):
                hue = ((n[:, 0] * 0.5 + n[:, 1] * 0.35 + now * 0.07) if finish != "silk" else (self._zrel * 3 + now * 0.03)) % 1.0
                rgb = np.stack([np.abs(hue * 6 - 3) - 1, 2 - np.abs(hue * 6 - 2), 2 - np.abs(hue * 6 - 4)], -1).clip(0, 1)
                mix = 0.4 if finish == "irid" else 0.5 if finish == "holo" else 0.65
                base = base * (1 - mix) + rgb * mix
            elif finish == "gradient":
                other = 1.0 - col * 0.6; base = col[None, :] * (1 - self._zrel[:, None]) + other[None, :] * self._zrel[:, None]
            elif finish == "glow":
                k = 0.65 + 0.35 * dif
            out = (base * k[:, None]).clip(0, 1)
            tw = np.zeros(len(t), bool)
            if finish in ("glitter", "rainbow", "holo"):
                tw = (np.sin(self._seed * 97.0 + now * (2.0 + self._seed * 4)) > 0.97) & (dif > 0.4)      # flakes catching the light as it turns
            depth = P[:, :, 2].mean(1); order = np.argsort(depth); S = 200.0; cx, cy = card.center().x(), card.top() + ch / 2 + 6
            sx = cx + P[:, :, 0] * S; sy = cy - P[:, :, 1] * S; alpha = 165 if clear else 255
            for i in order:
                if not vis[i]: continue
                c = out[i]; q = QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255), alpha)
                p.setPen(QPen(q, 0.6)); p.setBrush(q)
                p.drawPolygon(QPolygonF([QPointF(sx[i, 0], sy[i, 0]), QPointF(sx[i, 1], sy[i, 1]), QPointF(sx[i, 2], sy[i, 2])]))
                if tw[i]:                                               # a flake: a small bright point, not a whole face
                    fx, fy = sx[i].mean(), sy[i].mean(); r_ = 0.9 + 1.6 * self._seed[i]
                    p.setPen(none); p.setBrush(QColor(255, 255, 255, 235)); p.drawEllipse(QPointF(fx, fy), r_, r_)
                    p.setBrush(QColor(255, 255, 255, 70)); p.drawEllipse(QPointF(fx, fy), r_ * 2.6, r_ * 2.6)
        f = QFont("Segoe UI", 13); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor(INK_TEXT)); fm = QFontMetrics(f)
        p.drawText(QRectF(card.left() + 20, card.bottom() - 96, cw - 40, 36), Qt.AlignmentFlag.AlignCenter, fm.elidedText(str(spec.get("label", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        hf = QFont("Segoe UI", 9); p.setFont(hf); p.setPen(QColor("#9FB0C6"))
        p.drawText(QRectF(card.left() + 20, card.bottom() - 54, cw - 40, 28), Qt.AlignmentFlag.AlignCenter, QFontMetrics(hf).elidedText(str(spec.get("hint", "")), Qt.TextElideMode.ElideRight, int(cw - 60)))
        p.setOpacity(1.0)

    # ---- the drawing bubble: simple shapes, drawn by voice
    def _shape(self, kind, c, r):
        """The outline of one shape, centred on c, about r across."""
        path = QPainterPath(); pt = lambda a, k=1.0: QPointF(c.x() + r * k * math.cos(math.radians(a)), c.y() + r * k * math.sin(math.radians(a)))
        poly = lambda pts: (path.moveTo(pts[0]), [path.lineTo(q) for q in pts[1:]], path.closeSubpath())
        if kind == "circle": path.addEllipse(c, r, r)
        elif kind == "oval": path.addEllipse(c, r * 1.25, r * 0.78)
        elif kind == "square": path.addRoundedRect(QRectF(c.x() - r * 0.9, c.y() - r * 0.9, r * 1.8, r * 1.8), r * 0.12, r * 0.12)
        elif kind == "rectangle": path.addRoundedRect(QRectF(c.x() - r * 1.25, c.y() - r * 0.75, r * 2.5, r * 1.5), r * 0.12, r * 0.12)
        elif kind == "triangle": poly([pt(-90, 1.05), pt(30, 1.05), pt(150, 1.05)])
        elif kind == "diamond": poly([pt(-90, 1.1), pt(0, 0.85), pt(90, 1.1), pt(180, 0.85)])
        elif kind == "hexagon": poly([pt(60 * k) for k in range(6)])
        elif kind == "star": poly([pt(-90 + 36 * k, 1.1 if k % 2 == 0 else 0.46) for k in range(10)])
        elif kind == "heart":
            path.moveTo(c.x(), c.y() + r * 0.95); path.cubicTo(c.x() - r * 1.5, c.y() - r * 0.1, c.x() - r * 0.75, c.y() - r * 1.25, c.x(), c.y() - r * 0.42)
            path.cubicTo(c.x() + r * 0.75, c.y() - r * 1.25, c.x() + r * 1.5, c.y() - r * 0.1, c.x(), c.y() + r * 0.95)
        elif kind == "arrow":
            poly([QPointF(c.x() - r * 1.2, c.y() - r * 0.22), QPointF(c.x() + r * 0.4, c.y() - r * 0.22), QPointF(c.x() + r * 0.4, c.y() - r * 0.62), QPointF(c.x() + r * 1.25, c.y()),
                  QPointF(c.x() + r * 0.4, c.y() + r * 0.62), QPointF(c.x() + r * 0.4, c.y() + r * 0.22), QPointF(c.x() - r * 1.2, c.y() + r * 0.22)])
        elif kind == "line": path.addRoundedRect(QRectF(c.x() - r * 1.25, c.y() - r * 0.07, r * 2.5, r * 0.14), r * 0.07, r * 0.07)
        return path

    def _paint_sketch(self, p, a, now):
        W, H = float(self.width()), float(self.height()); shapes = self._sketch or []; phase = now * 0.05; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        n = max(1, len(shapes)); cols = min(6, max(3, int(math.ceil(math.sqrt(n * 1.7))))); rows = int(math.ceil(n / cols)); cell = 210.0
        cw = max(cols * cell + 96.0, 720.0); hint = "Say draw a circle, write hello, undo, or close the drawing"
        hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf); ch = rows * (cell + 34.0) + 120.0 + hm.height()
        k = min(1.0, (W - 60.0) / cw, (H - 80.0) / ch); grow = 0.95 + 0.05 * (1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3)
        p.setOpacity(a); p.translate(W / 2.0, H / 2.0); p.scale(k * grow, k * grow); p.translate(-cw / 2.0, -ch / 2.0); s = k * grow; self._box = QRectF(W / 2 - cw * s / 2, H / 2 - ch * s / 2, cw * s, ch * s)
        card = QPainterPath(); card.addRoundedRect(QRectF(0, 0, cw, ch), 34, 34)
        p.setPen(none); p.setBrush(QColor(*INK, 244)); p.drawPath(card); paint_oil(p, card, QPointF(cw / 2, ch / 2), 150, phase, dark=1.0, strength=1.1); pane_glint(p, 30, 28, 16, 55)
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); lm = QFontMetrics(lf); ox = (cw - cols * cell) / 2.0
        if not shapes:
            f = QFont("Segoe UI", 15); f.setWeight(QFont.Weight.DemiBold); p.setFont(f); p.setPen(QColor("#9FB0C6")); p.drawText(QRectF(40, 40, cw - 80, ch - 120), Qt.AlignmentFlag.AlignCenter, "An empty page. Say: draw a square.")
        for i, sh in enumerate(shapes):
            cx, cy = ox + (i % cols + 0.5) * cell, 60.0 + (i // cols) * (cell + 34.0) + cell / 2.0
            pop = 1.0 if i < len(shapes) - 1 else min(1.0, 0.4 + (now - max(self._new_at, self._t0)) / 0.22)      # the newest one pops in
            r = 64.0 * max(0.5, min(1.4, float(sh.get("size", 1.0)))) * pop; col = QColor(*[int(v) for v in (sh.get("colour") or (125, 211, 252))[:3]])
            kind = str(sh.get("kind", "square")); c = QPointF(cx, cy)
            if kind == "text":
                f = QFont("Segoe UI", 16); f.setWeight(QFont.Weight.Black); p.setFont(f); p.setPen(col)
                p.drawText(QRectF(cx - cell / 2 + 8, cy - 60, cell - 16, 120), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, QFontMetrics(f).elidedText(str(sh.get("label", "")), Qt.TextElideMode.ElideRight, int((cell - 16) * 2)))
                continue
            path = self._shape(kind, c, r); fill = QColor(col); fill.setAlpha(70)
            p.setBrush(fill); p.setPen(QPen(col, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(path)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QBrush(film_linear(QPointF(cx - r, cy - r), QPointF(cx + r, cy + r), phase + i * 0.13, 150)), 1.4)); p.drawPath(path)
            if sh.get("label"):
                p.setFont(lf); p.setPen(QColor(INK_TEXT)); p.drawText(QRectF(cx - cell / 2 + 6, cy + cell / 2 - 6, cell - 12, 30), Qt.AlignmentFlag.AlignCenter, lm.elidedText(str(sh["label"]), Qt.TextElideMode.ElideRight, int(cell - 14)))
        p.setFont(hf); p.setPen(QColor("#8D9BB0")); p.drawText(QRectF(0, ch - hm.height() - 26, cw, hm.height() + 4), Qt.AlignmentFlag.AlignCenter, hint)
        p.resetTransform(); p.setOpacity(1.0)

    # ---- the bubble laid over the box being typed into
    def _paint_wrap(self, p, a, now):
        """The bubble becomes the box: dark glass over the place the words are going (and only that, so the buttons beside it
        stay in view), showing what has been heard so far. The same words are being typed into the real box underneath."""
        rect, label = self._cover; W, H = float(self.width()), float(self.height()); lv = self._lvs; phase = now * 0.09
        grow = 1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3
        pad = 5.0 + 22.0 * (1 - grow); r = rect.adjusted(-pad, -pad, pad, pad).intersected(QRectF(3, 3, W - 6, H - 6)); rad = min(22.0, r.height() / 2.0)
        base = QPainterPath(); base.addRoundedRect(r, rad, rad); body = QPainterPath(); amp = 0.5 + 2.6 * lv
        for i in range(145):                                                          # the skin shivers with your voice
            u = (i % 144) / 144.0; pt = base.pointAtPercent(u); t = math.radians(base.angleAtPercent(u))
            off = amp * (0.6 * math.sin(u * 50.0 - now * 7.0) + 0.4 * math.sin(u * 23.0 + now * 5.0))
            q = QPointF(pt.x() + math.sin(t) * off, pt.y() + math.cos(t) * off)
            if i == 0: body.moveTo(q)
            else: body.lineTo(q)
        body.closeSubpath(); p.setOpacity(a)
        paint_oil(p, body, r.center(), max(rad, 26.0), phase, dark=0.94, strength=1.1 + 0.5 * lv, tint=(150, 235, 255, 0.35 * min(1.0, lv * 2)) if lv > 0.03 else None)
        pane_glint(p, r.left() + 17, r.top() + min(13.0, r.height() * 0.3), 11, 110)
        words, _, hint = label.partition("\x1f")                                      # what has been heard so far, and a short hint
        f = QFont("Segoe UI", 11); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf)
        inner = r.adjusted(38, 4, -16, -4); hw = (hm.horizontalAdvance(hint) + 18.0) if (hint and inner.width() > 420) else 0.0
        if hw:
            p.setFont(hf); p.setPen(QColor("#8D9BB0")); p.drawText(QRectF(inner.right() - hw, inner.top(), hw, inner.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, hint)
        room = inner.adjusted(0, 0, -hw, 0); p.setFont(f)
        if words:
            lines = max(1, int(room.height() // fm.lineSpacing())); shown = words
            if lines == 1: shown = fm.elidedText(words, Qt.TextElideMode.ElideLeft, int(room.width()))      # one line: keep the newest words in view
            else:
                wrapped = self._wrap_lines(fm, words, room.width()); shown = "\n".join(wrapped[-lines:])
            p.setPen(QColor(INK_TEXT)); p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
        else:
            p.setPen(QColor(190, 235, 255, int(150 + 80 * math.sin(now * 3.0)))); p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText("Listening. Just talk.", Qt.TextElideMode.ElideRight, int(room.width())))
        p.setOpacity(1.0)

    def _paint_frame(self, p, a, now):
        """A ring of the bubble's own light round the box the words are going into. It shivers with the voice; the box itself stays clear."""
        rect, hint = self._frame; W, H = float(self.width()), float(self.height()); lv = self._lvs
        grow = 1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3; pad = 5.0 + 18.0 * (1 - grow)
        r = rect.adjusted(-pad, -pad, pad, pad).intersected(QRectF(4, 4, W - 8, H - 8)); rad = min(16.0, r.height() / 2.0)
        base = QPainterPath(); base.addRoundedRect(r, rad, rad); ring = QPainterPath(); amp = 0.3 + 2.4 * lv
        for i in range(181):
            u = (i % 180) / 180.0; pt = base.pointAtPercent(u); t = math.radians(base.angleAtPercent(u))
            off = amp * (0.6 * math.sin(u * 60.0 - now * 7.0) + 0.4 * math.sin(u * 27.0 + now * 5.0))
            q = QPointF(pt.x() + math.sin(t) * off, pt.y() + math.cos(t) * off)
            if i == 0: ring.moveTo(q)
            else: ring.lineTo(q)
        ring.closeSubpath(); p.setOpacity(a); p.setBrush(Qt.BrushStyle.NoBrush)
        glow = int(46 + 90 * min(1.0, lv * 2.5))
        p.setPen(QPen(QColor(120, 215, 255, glow), 9.0)); p.drawPath(ring)
        g = QConicalGradient(r.center(), (now * 40.0) % 360.0)
        for stop, col in ((0.0, QColor(120, 225, 255)), (0.33, QColor(190, 160, 255)), (0.66, QColor(255, 170, 120)), (1.0, QColor(120, 225, 255))): g.setColorAt(stop, col)
        p.setPen(QPen(QBrush(g), 2.6)); p.drawPath(ring)
        if hint:
            f = QFont("Segoe UI", 9); f.setWeight(QFont.Weight.DemiBold); fm = QFontMetrics(f); tw = fm.horizontalAdvance(hint) + 22.0; th = fm.height() + 8.0
            top = max(r.bottom() + 6, (getattr(self, "_below", None) or 0.0) + 8)     # under the whole window when its own bars sit below the box
            below = top + th < H - 4
            pill = QRectF(min(max(4.0, r.left() + 10), W - tw - 4), top if below else max(4.0, r.top() - th - 6), tw, th)
            p.setPen(QPen(QColor(150, 235, 255, 120), 1.0)); p.setBrush(QColor(10, 13, 20, 235)); p.drawRoundedRect(pill, th / 2.0, th / 2.0)
            p.setFont(f); p.setPen(QColor(INK_TEXT)); p.drawText(pill, Qt.AlignmentFlag.AlignCenter, hint)
            spot = QPoint(int(self.geometry().x() + pill.right() + 8), int(self.geometry().y() + pill.center().y() - 15))
            if self.closer.isVisible() and self.closer.pos() != spot: self.closer.move(spot)      # the X sits with the words under the window, not on the app
        p.setOpacity(1.0)

    def _wrap_lines(self, fm, text, max_w):
        lines, cur = [], ""
        for word in text.split():
            trial = f"{cur} {word}".strip()
            if fm.horizontalAdvance(trial) <= max_w or not cur: cur = trial
            else: lines.append(cur); cur = word
        if cur: lines.append(cur)
        return [fm.elidedText(l, Qt.TextElideMode.ElideRight, int(max_w)) for l in lines]

    # ---- pools of light, each with a bubble beside it
    def _paint_spot(self, p, a, now):
        W, H = float(self.width()), float(self.height()); phase = now * 0.06; none = Qt.PenStyle.NoPen
        settle = 1 - (1 - min(1.0, (now - self._t0) / 0.4)) ** 3          # the light closes in on its target as it arrives
        holes = [r.adjusted(-9 - 26 * (1 - settle), -7 - 26 * (1 - settle), 9 + 26 * (1 - settle), 7 + 26 * (1 - settle)).intersected(QRectF(2, 2, W - 4, H - 4)) for r, _, _ in self._items]
        rad = lambda h: min(14.0, h.height() / 2.0, h.width() / 2.0)
        shade = QPainterPath(); shade.setFillRule(Qt.FillRule.OddEvenFill); shade.addRect(QRectF(0, 0, W, H)); lit = QPainterPath(); lit.setFillRule(Qt.FillRule.WindingFill)
        for h in holes: lit.addRoundedRect(h, rad(h), rad(h))
        lit = lit.simplified(); shade = shade.subtracted(lit)
        p.setPen(none); p.setBrush(QColor(*INK, int(255 * self._dim * a))); p.drawPath(shade)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(1, 6):                                              # the dark eases in toward the edge of the light
            p.setPen(QPen(QColor(*INK, int(255 * self._dim * a * (1 - k / 6.0) * 0.55)), 3.0))
            for h in holes: g = h.adjusted(3.0 * k - 1.5, 3.0 * k - 1.5, -(3.0 * k - 1.5), -(3.0 * k - 1.5)); (g.width() > 6 and g.height() > 6) and p.drawRoundedRect(g, max(2.0, rad(h) - 3.0 * k), max(2.0, rad(h) - 3.0 * k))
        for h in holes:
            p.setPen(none); p.setBrush(QColor(255, 255, 255, int(16 * a))); p.drawRoundedRect(h, rad(h), rad(h))                 # a touch brighter than it really is
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, int(46 * a)), 6.0)); p.drawRoundedRect(h.adjusted(-2, -2, 2, 2), rad(h) + 2, rad(h) + 2)
            p.setPen(QPen(QBrush(film_linear(h.topLeft(), h.bottomRight(), phase, int(235 * a))), 1.8)); p.drawRoundedRect(h, rad(h), rad(h))
        fm = QFontMetrics(self._font); taken = list(holes)
        for (r, text, num), h in zip(self._items, holes):
            if not text and not num: continue
            lines = self._wrap(fm, text, 340, 5) if text else []
            bead = 15.0; tw = max([fm.horizontalAdvance(l) for l in lines] or [0]); bh = max(bead * 2 + 8, len(lines) * fm.lineSpacing() + 20.0)
            bw = (tw + bead * 2 + 34) if lines else bh
            spots = [QRectF(h.right() + 22, h.center().y() - bh / 2, bw, bh), QRectF(h.left() - 22 - bw, h.center().y() - bh / 2, bw, bh),
                     QRectF(h.center().x() - bw / 2, h.bottom() + 22, bw, bh), QRectF(h.center().x() - bw / 2, h.top() - 22 - bh, bw, bh)]
            fits = [s for s in spots if s.left() >= 8 and s.top() >= 8 and s.right() <= W - 8 and s.bottom() <= H - 8]
            free = [s for s in fits if not any(s.intersects(t.adjusted(-6, -6, 6, 6)) for t in taken)]
            box = (free or fits or [QRectF(max(8.0, min(W - bw - 8, h.center().x() - bw / 2)), max(8.0, min(H - bh - 8, h.bottom() + 22)), bw, bh)])[0]
            taken.append(box); p.setOpacity(a)
            # a thread of film from the bubble to what it is talking about
            c = box.center(); t = QPointF(max(h.left(), min(h.right(), c.x())), max(h.top(), min(h.bottom(), c.y())))
            s = QPointF(max(box.left(), min(box.right(), t.x())), max(box.top(), min(box.bottom(), t.y())))
            p.setPen(QPen(QBrush(film_linear(s, t, phase, 220)), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawLine(s, t)
            R = min(box.height() / 2.0, 22.0); path = QPainterPath(); path.addRoundedRect(box, R, R)
            paint_oil(p, path, box.center(), R, phase, dark=1.0)
            bc = QPointF(box.left() + bead + 7, box.center().y()) if lines else box.center()
            if not num: oil_bead(p, bc.x(), bc.y(), bead * 0.7, phase)
            else:
                p.setPen(QPen(QBrush(film_conical(bc, phase)), 2.2)); p.setBrush(QColor(22, 28, 40, 255)); p.drawEllipse(bc, bead, bead)
                nf = QFont("Segoe UI", 10); nf.setWeight(QFont.Weight.Black); p.setFont(nf); p.setPen(QColor(INK_TEXT))
                p.drawText(QRectF(bc.x() - bead, bc.y() - bead, bead * 2, bead * 2), Qt.AlignmentFlag.AlignCenter, str(num))
            if lines:
                p.setFont(self._font); p.setPen(QColor(INK_TEXT))
                p.drawText(QRectF(box.left() + bead * 2 + 16, box.top(), tw + 6, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "\n".join(lines))
            p.setOpacity(1.0)

    # ---- an explainer diagram: boxes in rows, arrows between them
    def _layout(self, spec, max_w):
        nodes = spec["nodes"]; links = spec["links"]; ids = [n["id"] for n in nodes]; layer = {i: 0 for i in ids}
        for _ in range(len(ids)):                                         # longest path from the start; a loop simply stops moving things
            moved = False
            for s, t, _ in links:
                if s in layer and t in layer and s != t and layer[t] < layer[s] + 1 and layer[s] + 1 < len(ids): layer[t] = layer[s] + 1; moved = True
            if not moved: break
        rows = {}
        for i in ids: rows.setdefault(layer[i], []).append(i)
        rows = [rows[k] for k in sorted(rows)]
        chain = all(layer[t] - layer[s] == 1 for s, t, _ in links if s in layer and t in layer)
        across = chain and all(len(r) == 1 for r in rows) and len(rows) <= 5   # a short, plain chain of steps reads best left to right
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); nf = QFont("Segoe UI", 9); lm, nm = QFontMetrics(lf), QFontMetrics(nf)
        widest = len(rows) if across else max(len(r) for r in rows)
        bw = max(120.0, min(230.0, (max_w - 30.0 * (widest - 1) - (60.0 * (widest - 1) if across else 0)) / widest)); boxes = {}; sizes = {}
        for n in nodes:
            label = self._wrap(lm, n["label"], bw - 28, 3); note = self._wrap(nm, n.get("note", ""), bw - 28, 3) if n.get("note") else []
            sizes[n["id"]] = (label, note, len(label) * lm.lineSpacing() + (len(note) * nm.lineSpacing() + 6 if note else 0) + 24.0)
        if across:
            hgt = max(sizes[r[0]][2] for r in rows); x = 0.0
            for r in rows: boxes[r[0]] = QRectF(x, 0, bw, hgt); x += bw + 64.0
            size = (x - 64.0, hgt)
        else:
            y = 0.0; full = max(len(r) for r in rows) * (bw + 30.0) - 30.0
            for r in rows:
                hgt = max(sizes[i][2] for i in r); x = (full - (len(r) * (bw + 30.0) - 30.0)) / 2.0
                for i in r: boxes[i] = QRectF(x, y, bw, hgt); x += bw + 30.0
                y += hgt + 54.0
            size = (full, y - 54.0)
        return boxes, sizes, size, across, lf, nf, layer, (0.0 if chain else 78.0)

    def _paint_zoom(self, p, a, now):
        W, H = float(self.width()), float(self.height()); src, pix, label = self._zoom; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a))); p.setOpacity(a)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(QPen(QColor(125, 211, 252, 235), 3)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(src.adjusted(-5, -5, 5, 5), 8, 8)    # where it is
        lf = QFont("Segoe UI", 11); lf.setWeight(QFont.Weight.DemiBold); lm = QFontMetrics(lf); top = (lm.height() + 14.0) if label else 0.0
        k = max(1.0, min(3.0, (W * 0.84) / max(1.0, src.width()), (H * 0.74 - top) / max(1.0, src.height())))
        grow = 0.92 + 0.08 * (1 - (1 - min(1.0, (now - self._t0) / 0.28)) ** 3); cw, ch = src.width() * k * grow, src.height() * k * grow
        img = QRectF(W / 2 - cw / 2, H / 2 - ch / 2 + top / 2, cw, ch); card = img.adjusted(-22, -22 - top, 22, 22); self._box = QRectF(card)
        body = QPainterPath(); body.addRoundedRect(card, 26, 26); p.setPen(none); p.setBrush(QColor(*INK, 246)); p.drawPath(body)
        paint_oil(p, body, card.center(), 150, now * 0.05, dark=1.0, strength=0.9)
        p.drawPixmap(img, pix, QRectF(0, 0, pix.width(), pix.height()))
        p.setPen(QPen(QColor(125, 211, 252, 200), 1.6)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(img.adjusted(-2, -2, 2, 2), 6, 6)
        if label:
            p.setFont(lf); p.setPen(QColor("#DCEBFA")); p.drawText(QRectF(card.left() + 24, card.top() + 10, card.width() - 90, lm.height() + 4), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, lm.elidedText(label, Qt.TextElideMode.ElideRight, int(card.width() - 90)))

    def _paint_diagram(self, p, a, now):
        W, H = float(self.width()), float(self.height()); phase = now * 0.05; spec = self._diagram; none = Qt.PenStyle.NoPen
        p.fillRect(self.rect(), QColor(*INK, int(255 * self._dim * a)))
        boxes, sizes, (dw, dh), across, lf, nf, layer, gutter = self._layout(spec, min(1040.0, W - 220.0))
        tf = QFont("Segoe UI", 19); tf.setWeight(QFont.Weight.Black); tm = QFontMetrics(tf); hint = "Say “close the diagram” when you are done"
        hf = QFont("Segoe UI", 9); hm = QFontMetrics(hf); cw = max(dw + gutter * 2, 420.0, float(hm.horizontalAdvance(hint))) + 96.0
        title = tm.elidedText(spec.get("title", ""), Qt.TextElideMode.ElideRight, int(cw - 96)); th = (tm.height() + 18.0) if title else 0.0
        ch = dh + th + 96.0 + hm.height(); k = min(1.0, (W - 60.0) / cw, (H - 80.0) / ch)              # a big diagram is scaled to fit the screen
        grow = 0.94 + 0.06 * (1 - (1 - min(1.0, (now - self._t0) / 0.3)) ** 3)
        p.setOpacity(a); p.translate(W / 2.0, H / 2.0); p.scale(k * grow, k * grow); p.translate(-cw / 2.0, -ch / 2.0); s = k * grow; self._box = QRectF(W / 2 - cw * s / 2, H / 2 - ch * s / 2, cw * s, ch * s)
        card = QPainterPath(); card.addRoundedRect(QRectF(0, 0, cw, ch), 34, 34)
        p.setPen(none); p.setBrush(QColor(*INK, 244)); p.drawPath(card); paint_oil(p, card, QPointF(cw / 2, ch / 2), 150, phase, dark=1.0, strength=1.1)
        pane_glint(p, 30, 28, 16, 55)
        if title:
            tr = QRectF(48, 30, cw - 96, tm.height()); p.setFont(tf); p.setPen(QPen(QBrush(pastel_text(tr.topLeft(), tr.topRight())), 1)); p.drawText(tr, Qt.AlignmentFlag.AlignCenter, title)
        ox, oy = (cw - dw) / 2.0, 40.0 + th
        at = {i: b.translated(ox, oy) for i, b in boxes.items()}; sf = QFont("Segoe UI", 8); sm = QFontMetrics(sf)
        for s, t, label in spec["links"]:
            if s not in at or t not in at or s == t: continue
            A, B = at[s], at[t]
            if across and B.left() > A.right(): p0, p1 = QPointF(A.right(), A.center().y()), QPointF(B.left(), B.center().y()); c0, c1 = QPointF((p0.x() + p1.x()) / 2, p0.y()), QPointF((p0.x() + p1.x()) / 2, p1.y())
            elif not across and layer[t] - layer[s] == 1: p0, p1 = QPointF(A.center().x(), A.bottom()), QPointF(B.center().x(), B.top()); c0, c1 = QPointF(p0.x(), (p0.y() + p1.y()) / 2), QPointF(p1.x(), (p0.y() + p1.y()) / 2)
            else:                                                             # skipping a row goes round the right, going back goes round the left
                d = 1.0 if layer[t] > layer[s] else -1.0
                p0 = QPointF(A.right() if d > 0 else A.left(), A.center().y()); p1 = QPointF(B.right() if d > 0 else B.left(), B.center().y())
                edge = (max(b.right() for b in at.values()) if d > 0 else min(b.left() for b in at.values())); bow = min(gutter - 12.0, 40.0 + abs(p0.y() - p1.y()) * 0.08)
                c0, c1 = QPointF(edge + d * bow * 1.3, p0.y()), QPointF(edge + d * bow * 1.3, p1.y())
            path = QPainterPath(p0); path.cubicTo(c0, c1, p1)
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(125, 211, 252, 215), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawPath(path)
            ang = math.atan2(p1.y() - c1.y(), p1.x() - c1.x()); head = QPainterPath(p1)
            head.lineTo(p1.x() - 11 * math.cos(ang - 0.42), p1.y() - 11 * math.sin(ang - 0.42)); head.lineTo(p1.x() - 11 * math.cos(ang + 0.42), p1.y() - 11 * math.sin(ang + 0.42)); head.closeSubpath()
            p.setPen(none); p.setBrush(QColor(125, 211, 252, 235)); p.drawPath(head)
            if label:
                mid = path.pointAtPercent(0.5); text = sm.elidedText(str(label), Qt.TextElideMode.ElideRight, 150); lw = sm.horizontalAdvance(text) + 16.0
                tag = QRectF(mid.x() - lw / 2, mid.y() - sm.height() / 2 - 3, lw, sm.height() + 6)
                p.setBrush(QColor(*INK, 250)); p.setPen(QPen(QColor(125, 211, 252, 110), 1.0)); p.drawRoundedRect(tag, tag.height() / 2, tag.height() / 2)
                p.setFont(sf); p.setPen(QColor("#BFE8FF")); p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
        lm, nm = QFontMetrics(lf), QFontMetrics(nf)
        for n in spec["nodes"]:
            b = at[n["id"]]; label, note, _ = sizes[n["id"]]
            g = QLinearGradient(b.topLeft(), b.bottomLeft()); g.setColorAt(0, QColor(28, 36, 52, 250)); g.setColorAt(1, QColor(12, 16, 24, 252))
            p.setPen(QPen(QBrush(film_linear(b.topLeft(), b.bottomRight(), phase + 0.07 * len(label), 230)), 1.7)); p.setBrush(QBrush(g)); p.drawRoundedRect(b, 14, 14)
            used = len(label) * lm.lineSpacing() + (len(note) * nm.lineSpacing() + 6 if note else 0); y = b.top() + (b.height() - used) / 2.0
            p.setFont(lf); p.setPen(QColor(INK_TEXT)); p.drawText(QRectF(b.left() + 12, y, b.width() - 24, len(label) * lm.lineSpacing()), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "\n".join(label))
            if note:
                p.setFont(nf); p.setPen(QColor("#9FB0C6")); p.drawText(QRectF(b.left() + 12, y + len(label) * lm.lineSpacing() + 6, b.width() - 24, len(note) * nm.lineSpacing()), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "\n".join(note))
        p.setFont(hf); p.setPen(QColor("#8D9BB0")); p.drawText(QRectF(0, ch - hm.height() - 26, cw, hm.height() + 4), Qt.AlignmentFlag.AlignCenter, hint)
        p.resetTransform(); p.setOpacity(1.0)

class SettingsWindow(QWidget):
    def __init__(self, magnifier):
        super().__init__()
        self.magnifier = magnifier; self.setWindowTitle(f"{APP_NAME} Settings"); self.setWindowIcon(get_magnifier_icon())
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)

        root = QVBoxLayout(self); root.setContentsMargins(12, 12, 12, 12); root.setSpacing(10)

        # --- Header (logo + title) ---
        header = QHBoxLayout(); logo = QLabel(); logo.setPixmap(get_magnifier_icon().pixmap(48, 48)); header.addWidget(logo)
        vbox = QVBoxLayout(); vbox.setSpacing(0)
        vbox.addWidget(QLabel("<span style='font-size:19px; font-weight:bold; color:#2c3e50;'>OK Zoomer</span>"
                              "&nbsp;<span style='font-size:12px; font-weight:bold; color:#2980b9; letter-spacing:2px;'>LIVE</span>"))
        vbox.addWidget(QLabel(f"<span style='color:#7f8c8d;'>{VERSION}</span>"))
        header.addLayout(vbox); header.addStretch(); root.addLayout(header)

        # --- Tabs ---
        self.tabs = QTabWidget(); root.addWidget(self.tabs, 1)

        # Appearance tab
        ap = self._tab("Appearance")
        ap.addWidget(self._hdr("Magnifier Shape"))
        hl = QHBoxLayout(); self.shape_group = QButtonGroup(self)
        for label, sid in [("Circle", SHAPE_CIRCLE), ("Square", SHAPE_SQUARE), ("Rectangle", SHAPE_RECTANGLE)]:
            rb = QRadioButton(label); self.shape_group.addButton(rb, sid); rb.clicked.connect(self.update_shape); hl.addWidget(rb)
        ap.addLayout(hl)
        ap.addWidget(self._hdr("Pointer Style"))
        sl = QHBoxLayout(); self.style_group = QButtonGroup(self)
        for label, sid in [("Normal", STYLE_NORMAL), ("Hidden", STYLE_HIDDEN), ("Laser", STYLE_LASER), ("Crosshair", STYLE_CROSSHAIR)]:
            rb = QRadioButton(label); self.style_group.addButton(rb, sid); rb.clicked.connect(self.update_style); sl.addWidget(rb)
        ap.addLayout(sl)
        ap.addWidget(self._hdr("Default Zoom"))
        self.zoom_s = QSlider(Qt.Orientation.Horizontal); self.zoom_s.setRange(11, 150); self.zoom_s.valueChanged.connect(self.update_zoom); ap.addWidget(self.zoom_s)
        ap.addWidget(self._hdr("Magnifier Size"))
        self.radius_s = QSlider(Qt.Orientation.Horizontal); self.radius_s.setRange(50, 600); self.radius_s.setValue(self.magnifier.radius); self.radius_s.valueChanged.connect(self.update_radius); ap.addWidget(self.radius_s)
        self.fps_l = QLabel("Live Smoothness:"); ap.addWidget(self.fps_l)
        self.fps_s = QSlider(Qt.Orientation.Horizontal); self.fps_s.setRange(30, 144); self.fps_s.valueChanged.connect(self.update_fps); ap.addWidget(self.fps_s)
        ap.addStretch()

        # Capture tab
        cp = self._tab("Capture")
        info = QLabel("Hold your activation key to zoom. <b>Live</b> is smoothest for video; "
                      "<b>Presentation</b> is a frozen snapshot; <b>Stealth</b> hides from recording. "
                      "Screen size &amp; scaling are auto-detected.")
        info.setWordWrap(True); info.setStyleSheet("color:#555;"); cp.addWidget(info)
        cp.addWidget(self._hdr("Capture Mode")); self.cap_group = QButtonGroup(self)
        r1 = QRadioButton("STEALTH  (invisible to recording)"); self.cap_group.addButton(r1, CAP_STEALTH); cp.addWidget(r1)
        r2 = QRadioButton("PRESENTATION  (snapshot — visible to OBS, freezes video)"); r2.setStyleSheet("font-weight:bold; color:#27ae60;"); self.cap_group.addButton(r2, CAP_PRESENTATION); cp.addWidget(r2)
        r3 = QRadioButton("LIVE  (smooth — best for video/animation, visible to OBS)"); r3.setStyleSheet("font-weight:bold; color:#2980b9;"); self.cap_group.addButton(r3, CAP_LIVE); cp.addWidget(r3)
        r1.clicked.connect(self.update_capture); r2.clicked.connect(self.update_capture); r3.clicked.connect(self.update_capture)
        cp.addStretch()

        # Controls tab
        ct = self._tab("Controls")
        ct.addWidget(self._hdr("Activation Keys"))
        ct.addWidget(QLabel("Hold any selected key (or middle mouse) to zoom."))
        kl = QHBoxLayout(); self.alt_cb = QPushButton("Alt"); self.shift_cb = QPushButton("Shift"); self.mid_cb = QPushButton("Mid-Mouse")
        for cb in [self.alt_cb, self.shift_cb, self.mid_cb]: cb.setCheckable(True); cb.clicked.connect(self.update_keys); kl.addWidget(cb)
        ct.addLayout(kl)
        ct.addWidget(self._hdr("AI Follow"))
        self.remote_cb = QCheckBox(f"Let apps on this PC steer the lens (127.0.0.1, UDP port {REMOTE_PORT})")
        self.remote_cb.clicked.connect(self.update_remote); ct.addWidget(self.remote_cb)
        hint = QLabel("While zooming (hold a keypad number): <b>0</b> pointer · <b>1</b> border · <b>2</b> rainbow · "
                      "<b>4</b> shape · <b>8</b> spotlight · <b>arrows</b> zoom/size.")
        hint.setWordWrap(True); hint.setStyleSheet("color:#777; margin-top:6px;"); ct.addWidget(hint)
        ct.addStretch()

        # Calibration tab
        cb = self._tab("Calibration")
        cb.addWidget(QLabel("Auto-detect handles scaling. Only touch these if the zoom looks misaligned."))
        cb.addWidget(self._hdr("Zoom Trim (1.0 = Auto)"))
        self.dpi_s = QSlider(Qt.Orientation.Horizontal); self.dpi_s.setRange(5, 20); self.dpi_s.valueChanged.connect(self.update_dpi); cb.addWidget(self.dpi_s)
        self.dpi_l = QLabel(""); cb.addWidget(self.dpi_l)
        cb.addWidget(self._hdr("Horizontal Fine-Tune"))
        self.offx_s = QSlider(Qt.Orientation.Horizontal); self.offx_s.setRange(-200, 200); self.offx_s.valueChanged.connect(self.update_offset_x); cb.addWidget(self.offx_s)
        cb.addWidget(self._hdr("Vertical Fine-Tune"))
        self.offy_s = QSlider(Qt.Orientation.Horizontal); self.offy_s.setRange(-200, 200); self.offy_s.valueChanged.connect(self.update_offset_y); cb.addWidget(self.offy_s)
        self.reset_cal_btn = QPushButton("↺ Reset to Auto (Recommended)"); self.reset_cal_btn.setStyleSheet("background-color:#3498db; color:white; font-weight:bold; padding:6px;"); self.reset_cal_btn.clicked.connect(self.reset_calibration); cb.addWidget(self.reset_cal_btn)
        cb.addStretch()

        # Bubbl tab (only when the steerer sits beside this file)
        self.ff_tab_index = -1
        if True:
            ff = self._tab("Bubbl"); self.ff_tab_index = self.tabs.count() - 1
            note = QLabel("Bubbl is the voice steerer. Say <b>Hey Bubbl</b>, then what you want. "
                          "Double-click its bubble, or say <b>Bubbl settings</b>, to come back here.")
            note.setWordWrap(True); note.setStyleSheet("color:#555;"); ff.addWidget(note)
            ff.addWidget(self._hdr("How it listens")); self.ff_mode = QButtonGroup(self)
            for label, key in (("Wake phrase (always listening, on this PC only)", 0), ("Push to talk (hold Right Ctrl)", 1)):
                rb = QRadioButton(label); self.ff_mode.addButton(rb, key); rb.clicked.connect(self.save_freefall); ff.addWidget(rb)
            ff.addWidget(self._hdr("Claude model for harder commands")); self.ff_model = QButtonGroup(self)
            for i, (label, mid) in enumerate(FF_MODELS):
                rb = QRadioButton(label); self.ff_model.addButton(rb, i); rb.clicked.connect(self.save_freefall); ff.addWidget(rb)
            self.ff_speak = QCheckBox("Speak replies out loud"); self.ff_speak.clicked.connect(self.save_freefall); ff.addWidget(self.ff_speak)
            self.ff_note = QLabel("The listening choice takes effect the next time Bubbl starts. The rest applies to the next command.")
            self.ff_note.setWordWrap(True); self.ff_note.setStyleSheet("color:#777; margin-top:6px;"); ff.addWidget(self.ff_note)
            ff.addStretch(); self.load_freefall()

        # --- Footer buttons ---
        self.apply_btn = QPushButton("Save & Close"); self.apply_btn.clicked.connect(self.hide); self.apply_btn.setStyleSheet("background-color:#2c3e50; color:white; font-weight:bold; padding:9px;"); root.addWidget(self.apply_btn)
        self.restart_btn = QPushButton("♻ Restart App"); self.restart_btn.setStyleSheet("background-color:#e67e22; color:white; font-weight:bold; padding:6px;"); self.restart_btn.clicked.connect(self.magnifier.restart_app); root.addWidget(self.restart_btn)

        self.setMinimumSize(360, 420); self._restore_geometry(); self.refresh_ui()

    def _tab(self, title):
        """Create a scrollable tab and return its content layout (so it works at any window size)."""
        content = QWidget(); lay = QVBoxLayout(content); lay.setContentsMargins(14, 14, 14, 14); lay.setSpacing(8)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); sa.setWidget(content)
        self.tabs.addTab(sa, title); return lay

    def _hdr(self, text):
        l = QLabel(f"<b>{text}</b>"); l.setStyleSheet("color:#2c3e50; margin-top:6px;"); return l

    def load_freefall(self):
        cfg = ff_load()
        self.ff_mode.button(1 if cfg.get("mode") == "ptt" else 0).setChecked(True)
        ids = [m for _, m in FF_MODELS]; mid = cfg.get("model", ids[0]); self.ff_model.button(ids.index(mid) if mid in ids else 0).setChecked(True)
        self.ff_speak.setChecked(bool(cfg.get("speak", True)))

    def save_freefall(self):
        ff_save({"mode": "ptt" if self.ff_mode.checkedId() == 1 else "wake", "model": FF_MODELS[max(0, self.ff_model.checkedId())][1], "speak": self.ff_speak.isChecked()})

    def _restore_geometry(self):
        geo = self.magnifier.settings_manager.value("settings_geometry")
        if geo is not None:
            try: self.restoreGeometry(geo); return
            except: pass
        avail = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(480, avail.width()), min(620, int(avail.height() * 0.9)))

    def _save_geometry(self):
        try: self.magnifier.settings_manager.setValue("settings_geometry", self.saveGeometry())
        except: pass
    def hideEvent(self, e): self._save_geometry(); super().hideEvent(e)
    def closeEvent(self, e): self._save_geometry(); super().closeEvent(e)
    def refresh_ui(self):
        self.alt_cb.setChecked(VK_ALT in self.magnifier.activation_keys); self.shift_cb.setChecked(VK_SHIFT in self.magnifier.activation_keys); self.mid_cb.setChecked(VK_MBUTTON in self.magnifier.activation_keys)
        if self.shape_group.button(self.magnifier.shape): self.shape_group.button(self.magnifier.shape).setChecked(True)
        if self.style_group.button(self.magnifier.pointer_style): self.style_group.button(self.magnifier.pointer_style).setChecked(True)
        if self.cap_group.button(self.magnifier.capture_mode): self.cap_group.button(self.magnifier.capture_mode).setChecked(True)
        self.zoom_s.setValue(int(self.magnifier.zoom * 10)); self.radius_s.setValue(self.magnifier.radius)
        self.offx_s.setValue(self.magnifier.pull_x); self.offy_s.setValue(self.magnifier.pull_y)
        self.dpi_s.setValue(int(self.magnifier.dpi_trim * 10)); self.dpi_l.setText(f"Trim: {self.magnifier.dpi_trim}x (1.0 = Auto)")
        self.remote_cb.setChecked(self.magnifier.remote_enabled)
        self.fps_s.setValue(self.magnifier.live_fps); self.fps_l.setText(f"Live Smoothness: {self.magnifier.live_fps} FPS (higher = smoother, more CPU)")
    def update_dpi(self, v): self.magnifier.dpi_trim = v / 10.0; self.dpi_l.setText(f"Trim: {self.magnifier.dpi_trim}x (1.0 = Auto)"); self.magnifier.save_settings()
    def update_fps(self, v):
        self.magnifier.live_fps = v; self.fps_l.setText(f"Live Smoothness: {v} FPS (higher = smoother, more CPU)")
        self.magnifier.apply_timer_rate(); self.magnifier.save_settings()
    def update_keys(self):
        keys = []; [keys.append(k) for k, b in [(VK_ALT, self.alt_cb.isChecked()), (VK_SHIFT, self.shift_cb.isChecked()), (VK_MBUTTON, self.mid_cb.isChecked())] if b]
        if not keys: self.alt_cb.setChecked(True); keys = [VK_ALT]
        self.magnifier.activation_keys = keys; self.magnifier.save_settings(); self.refresh_ui()
    def update_remote(self): self.magnifier.remote_enabled = self.remote_cb.isChecked(); self.magnifier.save_settings(); self.magnifier.apply_remote()
    def update_capture(self, v): self.magnifier.capture_mode = self.cap_group.checkedId(); self.magnifier.save_settings(); self.magnifier.apply_capture_flags()
    def update_offset_x(self, v): self.magnifier.pull_x = v; self.magnifier.save_settings()
    def update_offset_y(self, v): self.magnifier.pull_y = v; self.magnifier.save_settings()
    def reset_calibration(self):
        # One-click return to pure auto-detect: no manual offsets, no zoom trim.
        self.magnifier.pull_x = 0; self.magnifier.pull_y = 0; self.magnifier.dpi_trim = 1.0
        self.magnifier.save_settings(); self.refresh_ui()
    def update_shape(self, v): self.magnifier.shape = self.shape_group.checkedId(); self.magnifier.save_settings(); self.magnifier.update_window_size()
    def update_style(self, v): self.magnifier.pointer_style = self.style_group.checkedId(); self.magnifier.save_settings(); self.magnifier.force_cursor_update()
    def update_zoom(self, v): self.magnifier.zoom = v / 10.0; self.magnifier.save_settings()
    def update_radius(self, v): self.magnifier.radius = v; self.magnifier.update_window_size(); self.magnifier.save_settings()
    def pick_color(self):
        c = QColorDialog.getColor(self.magnifier.border_color, self, "Pick Color"); [self.magnifier.__setattr__('border_color', c), self.magnifier.save_settings(), self.refresh_ui()] if c.isValid() else None
    def set_clear_color(self): self.magnifier.border_color = QColor(0,0,0,0) if self.clear_btn.isChecked() else QColor("#00FF00"); self.magnifier.save_settings(); self.refresh_ui()

class Magnifier(QWidget):
    def __init__(self):
        super().__init__()
        try:
            self._cursor_hidden = False; self.settings_manager = QSettings("RTN", "OK_Zoomer_Supreme_V3"); self.tick_rate = 16
            self.pix = None; self._is_active = False; self._grab_pos = QPoint(0, 0); self.spotlight_enabled = False
            self._frac = (0.0, 0.0, 1.0, 1.0)  # (x, y, w, h) fraction of lens that self.pix maps to (anti-edge-bend)
            self.live = WinLiveMagnifier(); self._live_active = False; self._use_cache = False
            self._last_0, self._last_1, self._last_2, self._last_3, self._last_4, self._last_8 = False, False, False, False, False, False
            self.load_settings(); self._cache = None
            self._ai = None; self._ai_shown = False; self._ai_live = False; self._ai_pos = [0.0, 0.0]; self._ai_zoom = 1.1
            self._ai_scale = 1.0; self._ai_cap_above = False; self._remote = None; self.water = WaterOverlay(); self.spot = Spotlight(); self.board = StickyBoard(); self.shelf = ClipShelf(self); self.annot = Annotations(); self.home = HomeBubble(self); self.panel = BubblePanel(self)
            self._tray_frames = None; self._tray_i = -1; self.tray_timer = QTimer(self); self.tray_timer.timeout.connect(self._tray_tick); self.tray_timer.start(170)
            self._ai_bud = None; self._ai_glass = False; self._ai_size = 0.0; self._ai_zc = 1.1; self._ai_cur = (15.0, 15.0); self._ai_last = 0.0; self._ai_frames = 0; self._ai_t0 = 0.0
            
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.Tool)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
            
            self.update_window_size(); self.apply_capture_flags()
            self.tray_dummy = QWidget(); self.tray = QSystemTrayIcon(self.tray_dummy); self.update_tray(False)
            self.menu = QMenu(self.tray_dummy); self.menu.addAction("Settings", self.show_settings); self.menu.addAction("Exit", self.emergency_exit); self.tray.setContextMenu(self.menu); self.tray.show()
            self.timer = QTimer(); self.timer.setTimerType(Qt.TimerType.PreciseTimer)  # steady ticks = smoother follow
            self.timer.timeout.connect(self.tick); self.timer.start(self.tick_rate)
            self.settings_window = SettingsWindow(self); self.hide(); self.apply_remote()
            if "--tray" not in sys.argv: QTimer.singleShot(1000, self.show_settings)  # --tray: start silently
            log_msg(f"{VERSION} Started.")
        except Exception as e: log_msg(f"INIT ERROR: {e}\n{traceback.format_exc()}")

    def load_settings(self):
        self.zoom = float(self.settings_manager.value("zoom", 2.0)); self.radius = int(self.settings_manager.value("radius", 150))
        self.border_color = QColor(self.settings_manager.value("color", "#00FF00"))
        self.pointer_style = int(self.settings_manager.value("pointer_style", STYLE_NORMAL)); self.shape = int(self.settings_manager.value("shape", SHAPE_CIRCLE))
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
        self.settings_manager.setValue("pointer_style", self.pointer_style); self.settings_manager.setValue("shape", self.shape); self.settings_manager.setValue("activation_keys", self.activation_keys)
        self.settings_manager.setValue("capture_mode", self.capture_mode); self.settings_manager.setValue("pull_x", self.pull_x); self.settings_manager.setValue("pull_y", self.pull_y); self.settings_manager.setValue("dpi_trim", self.dpi_trim); self.settings_manager.setValue("live_fps", self.live_fps)
        self.settings_manager.setValue("remote_enabled", "true" if self.remote_enabled else "false")

    def update_window_size(self):
        self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
        if self.spotlight_enabled: 
            u32 = ctypes.windll.user32; self.setGeometry(u32.GetSystemMetrics(76), u32.GetSystemMetrics(77), u32.GetSystemMetrics(78), u32.GetSystemMetrics(79))
        else:
            w, h = int(self.radius * 2 + 100), int(self.radius * 2 + 100); w = int(w * 1.5) if self.shape == SHAPE_RECTANGLE else w; self.setFixedSize(w, h)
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
            return {"ok": True, "app": APP_NAME, "version": VERSION, "busy": self._is_active, "frame_closed": self.spot.frame_closed, "bubble": [int(spot[0]), int(spot[1])] if spot else None, "spot": self.spot.active(),
                    "showing": ("zoom" if self.spot._zoom is not None else "model" if self.spot._model is not None else "sketch" if self.spot._sketch is not None else "diagram" if self.spot._diagram is not None else "cover" if self.spot._cover is not None else "spot") if self.spot.active() else ""}
        if cmd == "release": self._ai_release(); return {"ok": True}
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
            av = msg.get("avoid"); self.home._avoid = None
            if isinstance(av, list) and len(av) == 4 and av[2] > av[0] and av[3] > av[1]:      # raw pixels: a text box the words must not cover
                scr = self._screen_for_phys((av[0] + av[2]) / 2.0, (av[1] + av[3]) / 2.0); g = scr.geometry(); d = scr.devicePixelRatio()
                self.home._avoid = QRectF(g.x() + (av[0] - g.x()) / d, g.y() + (av[1] - g.y()) / d, (av[2] - av[0]) / d, (av[3] - av[1]) / d)
            at = msg.get("at")
            if isinstance(at, list) and len(at) == 2:      # raw pixels: sit there (on the box being typed into) until unpinned
                scr = self._screen_for_phys(float(at[0]), float(at[1])); g = scr.geometry(); d = scr.devicePixelRatio()
                self.home.pin(QPoint(int(g.x() + (float(at[0]) - g.x()) / d), int(g.y() + (float(at[1]) - g.y()) / d)))
            self.home.set(str(msg.get("text", ""))[:4000], str(msg.get("state", "idle")), max(0.0, min(120.0, float(msg.get("ttl", 0)))), msg.get("icon"), msg.get("tint"))
            return {"ok": True}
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
            spec = {"kind": str(msg.get("kind", "box"))[:12], "dims": {str(k)[:6]: float(v) for k, v in (msg.get("dims") or {}).items() if isinstance(v, (int, float))}, "label": str(msg.get("label", ""))[:80],
                    "hint": str(msg.get("hint", ""))[:90], "colour": [int(v) for v in (msg.get("colour") or [125, 211, 252])][:3],
                    "mesh": str(msg.get("mesh", ""))[:400], "finish": str(msg.get("finish", "matte"))[:12]}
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
        if cmd == "clips":
            op = str(msg.get("op", "show"))
            if op == "hide": self.shelf.hide()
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
                try:
                    if k == "box": l, t, r, b = [float(v) for v in i["rect"]]; items.append({"kind": "box", "rect": QRectF(L(l, t), L(r, b)), "text": text, "n": n})
                    elif k == "arrow": items.append({"kind": "arrow", "from": L(*i["from"][:2]), "to": L(*i["to"][:2]), "text": text, "n": n})
                    elif k == "circle": items.append({"kind": "circle", "at": L(i["x"], i["y"]), "r": float(i.get("r", 40)) / d, "text": text, "n": n})
                    elif k in ("label", "text"): items.append({"kind": k, "at": L(i["x"], i["y"]), "text": text, "n": n})
                except (KeyError, TypeError, ValueError, IndexError): continue
            self.annot.show_items(scr, items, str(msg.get("title", ""))[:80], max(2.0, min(600.0, float(msg.get("ttl", 45))))); self.home.raise_()
            return {"ok": True, "shown": len(items)}
        if cmd == "panel":
            if msg.get("close"): self.panel.hide()
            else: self.panel.open(str(msg.get("page", "settings")))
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
        rw = self.radius * 1.5 if self.shape == SHAPE_RECTANGLE else float(self.radius)
        return rw, float(self.radius)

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
            out = min(L, (HomeBubble.R + 15.0 * 3.0) * scale) * e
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
            if glass: self.live.update(hx, hy, dw, dh, hz, circle=(self.shape == SHAPE_CIRCLE), clip=(hw - int(4 * scale), hh - int(4 * scale)))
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
        if self.shape == SHAPE_CIRCLE: path.addEllipse(center, rw, rh)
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
                if k4 and not self._last_4: self.shape = (self.shape + 1) % 3; changed = True; self.update_window_size()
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
                rw = self.radius * 1.5 if self.shape == SHAPE_RECTANGLE else self.radius
                self.live.update(cx, cy, int(rw * 2 * scale), int(self.radius * 2 * scale), self.zoom, circle=(self.shape == SHAPE_CIRCLE))
                # Just move the transparent overlay each frame; only repaint it when its look changed.
                pos = QCursor.pos(); self.move(int(pos.x() - self.width() / 2.0), int(pos.y() - self.height() / 2.0))
                if changed: self.update()
                return

            pos = QCursor.pos(); self.move(int(pos.x() - self.width() / 2.0), int(pos.y() - self.height() / 2.0))
            rw = int(self.radius * 1.5) if self.shape == SHAPE_RECTANGLE else self.radius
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
                rw = self.radius * 1.5 if self.shape == SHAPE_RECTANGLE else float(self.radius); rh = float(self.radius)
                path = QPainterPath()
                if self.shape == SHAPE_CIRCLE: path.addEllipse(center, rw, rh)
                else: path.addRect(center.x() - rw, center.y() - rh, rw * 2, rh * 2)
                paint_oil(p, path, center, min(rw, rh), time.monotonic() * 0.05, dark=0.0); oil_glare(p, center.x(), center.y(), rw, rh, lens=1.0)   # the lens is a bubble
                if self.border_color.alpha() != 0: p.setPen(QPen(self.border_color, 5)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
                if self.pointer_style == STYLE_LASER: p.setBrush(QBrush(QColor(255, 0, 0, 200))); p.setPen(QPen(QColor(255, 255, 255, 150), 2)); p.drawEllipse(center, 5, 5); p.setPen(QPen(QColor(255, 0, 0, 100), 10)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(center, 8, 8)
                elif self.pointer_style == STYLE_CROSSHAIR: p.setPen(QPen(self.border_color, 2)); l = 20; p.drawLine(center + QPointF(-l, 0), center + QPointF(l, 0)); p.drawLine(center + QPointF(0, -l), center + QPointF(0, l)); p.drawEllipse(center, 10, 10)
                return
            if self.pix is None: return
            p = QPainter(self); p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            center = QPointF(self.width()/2.0, self.height()/2.0); rw, rh = float(self.radius), float(self.radius); rw = rw * 1.5 if self.shape == SHAPE_RECTANGLE else rw; path = QPainterPath()
            if self.shape == SHAPE_CIRCLE: path.addEllipse(center, rw, rh)
            else: path.addRect(center.x() - rw, center.y() - rh, rw * 2, rh * 2)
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
    set_dpi_aware(); restore_cursors(); app = QApplication(sys.argv); app.setWindowIcon(get_magnifier_icon())
    if "--make-icon" in sys.argv:   # render the bubble logo to a PNG (used by the installer build)
        bubble_pixmap(512, 1.3).save(sys.argv[sys.argv.index("--make-icon") + 1], "PNG"); return
    # Single-instance guard: if create() fails, another copy is already running -> exit
    # (otherwise multiple magnifiers stack and overlapping lenses flicker/bend at edges).
    shared_mem = QSharedMemory(APP_ID + os.environ.get("FREEFALL_PORT", ""))
    if not shared_mem.create(1):
        log_msg("Another instance is already running. Exiting.")
        sys.exit(0)
    app.setQuitOnLastWindowClosed(False); app.aboutToQuit.connect(restore_cursors)
    try: m = Magnifier(); sys.exit(app.exec())
    except Exception as e: log_msg(f"FATAL ERROR: {e}"); restore_cursors()

if __name__ == "__main__":
    main()

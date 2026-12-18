"""The lens: any outline (circle, square, named shapes, stars, letters, SVG paths) and the native Windows Magnification glass."""
import ctypes
from ctypes import wintypes
import traceback
import re
import math
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPolygonF, QFont, QTransform, QPainterPath
from mag.base import log_msg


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


# ---- any lens shape. A spec string (see freefall/lensshape.py) becomes an outline in the box -1..1 each way, plus its
# natural width/height ratio. The lens stretches that box to its own size; the native glass is clipped to the same outline.
_LENS_CACHE = {}


def _svg_path(d):
    """SVG path data -> QPainterPath (M L H V C S Q T A Z, absolute and relative)."""
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    path = QPainterPath(); i = 0; cmd = ""; cx = cy = sx = sy = 0.0; last_c = last_q = None
    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    def flag():
        nonlocal i
        t = toks[i]
        if len(t) > 1 and t[0] in "01" and not t.startswith(("0.", "1.")):   # "a10 10 0 0110 10": flags written together
            toks[i] = t[1:]; return float(t[0])
        i += 1; return float(t)
    def arc(x1, y1, rx, ry, phi, fa, fs, x2, y2):
        if rx == 0 or ry == 0: path.lineTo(x2, y2); return
        rx, ry = abs(rx), abs(ry); c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
        dx, dy = (x1 - x2) / 2, (y1 - y2) / 2; x1p, y1p = c * dx + s * dy, -s * dx + c * dy
        lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
        if lam > 1: rx *= math.sqrt(lam); ry *= math.sqrt(lam)
        num_ = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p; den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
        co = math.sqrt(max(0.0, num_ / den)) if den else 0.0
        if fa == fs: co = -co
        cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
        ccx, ccy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2
        ang = lambda ux, uy, vx, vy: math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry); dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
        if not fs and dt > 0: dt -= 2 * math.pi
        elif fs and dt < 0: dt += 2 * math.pi
        n = max(1, int(math.ceil(abs(dt) / (math.pi / 2)))); step = dt / n; k = 4 / 3 * math.tan(step / 4)
        pt = lambda t: (ccx + rx * math.cos(t) * c - ry * math.sin(t) * s, ccy + rx * math.cos(t) * s + ry * math.sin(t) * c)
        dv = lambda t: (-rx * math.sin(t) * c - ry * math.cos(t) * s, -rx * math.sin(t) * s + ry * math.cos(t) * c)
        for j in range(n):
            a0 = t1 + j * step; a1 = a0 + step; p0 = pt(a0); p1 = pt(a1); d0 = dv(a0); d1 = dv(a1)
            path.cubicTo(p0[0] + k * d0[0], p0[1] + k * d0[1], p1[0] - k * d1[0], p1[1] - k * d1[1], p1[0], p1[1])
    try:
        while i < len(toks):
            if re.fullmatch(r"[A-Za-z]", toks[i]): cmd = toks[i]; i += 1
            if cmd in "Zz":
                path.closeSubpath(); cx, cy = sx, sy; last_c = last_q = None; continue
            rel = cmd.islower(); ox, oy = (cx, cy) if rel else (0.0, 0.0); C = cmd.upper()
            if C == "M":
                cx, cy = num() + ox, num() + oy; path.moveTo(cx, cy); sx, sy = cx, cy; cmd = "l" if rel else "L"; last_c = last_q = None
            elif C == "L": cx, cy = num() + ox, num() + oy; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "H": cx = num() + ox; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "V": cy = num() + oy; path.lineTo(cx, cy); last_c = last_q = None
            elif C == "C":
                x1, y1, x2, y2, x, y = num() + ox, num() + oy, num() + ox, num() + oy, num() + ox, num() + oy
                path.cubicTo(x1, y1, x2, y2, x, y); last_c = (x2, y2); last_q = None; cx, cy = x, y
            elif C == "S":
                x1, y1 = (2 * cx - last_c[0], 2 * cy - last_c[1]) if last_c else (cx, cy)
                x2, y2, x, y = num() + ox, num() + oy, num() + ox, num() + oy
                path.cubicTo(x1, y1, x2, y2, x, y); last_c = (x2, y2); last_q = None; cx, cy = x, y
            elif C == "Q":
                x1, y1, x, y = num() + ox, num() + oy, num() + ox, num() + oy; path.quadTo(x1, y1, x, y); last_q = (x1, y1); last_c = None; cx, cy = x, y
            elif C == "T":
                x1, y1 = (2 * cx - last_q[0], 2 * cy - last_q[1]) if last_q else (cx, cy); x, y = num() + ox, num() + oy
                path.quadTo(x1, y1, x, y); last_q = (x1, y1); last_c = None; cx, cy = x, y
            elif C == "A":
                rx, ry, phi = num(), num(), num(); fa, fs = flag(), flag(); x, y = num() + ox, num() + oy
                arc(cx, cy, rx, ry, phi, fa, fs, x, y); cx, cy = x, y; last_c = last_q = None
            else: i += 1
    except (IndexError, ValueError): pass                      # a cut-off path keeps what was read
    return path


def _silhouette(path):
    """Only the outer outlines, filled solid: every outline that sits inside another one is dropped."""
    polys = [p for p in path.toSubpathPolygons() if p.count() >= 3]
    out = QPainterPath(); out.setFillRule(Qt.FillRule.WindingFill)
    for j, p in enumerate(polys):
        inside = any(k != j and q.boundingRect().contains(p.boundingRect()) and q.containsPoint(p.at(0), Qt.FillRule.OddEvenFill) for k, q in enumerate(polys))
        if not inside: sub = QPainterPath(); sub.addPolygon(p); sub.closeSubpath(); out = out.united(sub)
    return out if not out.isEmpty() else path


def _named_path(kind, n=5):
    """The built-in outlines, drawn in a 200 x 200 box (or wider, for the wide ones)."""
    P = QPainterPath(); poly = lambda pts: (P.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts])), P.closeSubpath())
    ring = lambda cx, cy, rr, k, rot=-90.0: [(cx + rr * math.cos(math.radians(rot + 360.0 * j / k)), cy + rr * math.sin(math.radians(rot + 360.0 * j / k))) for j in range(k)]
    if kind == "square": P.addRect(0, 0, 200, 200)
    elif kind == "rectangle": P.addRect(0, 0, 300, 200)
    elif kind == "oval": P.addEllipse(0, 0, 300, 200)
    elif kind == "egg": P.moveTo(100, 0); P.cubicTo(165, 0, 190, 110, 175, 160); P.cubicTo(160, 200, 40, 200, 25, 160); P.cubicTo(10, 110, 35, 0, 100, 0)
    elif kind == "pill": P.addRoundedRect(0, 0, 400, 200, 100, 100)
    elif kind == "rounded": P.addRoundedRect(0, 0, 200, 200, 48, 48)
    elif kind == "tv": P.addRoundedRect(0, 0, 320, 200, 30, 30)
    elif kind == "polygon": poly(ring(100, 100, 100, n, -90.0 + (180.0 / n if n % 2 == 0 else 0)))
    elif kind == "star": poly([pt for j in range(n) for pt in (ring(100, 100, 100, n)[j], ring(100, 100, 100 * (0.45 if n > 4 else 0.38), n, -90 + 180.0 / n)[j])])
    elif kind == "diamond": poly([(100, 0), (200, 100), (100, 200), (0, 100)])
    elif kind == "heart":
        P.moveTo(100, 196); P.cubicTo(40, 150, 0, 112, 0, 62); P.cubicTo(0, 22, 30, 0, 58, 0); P.cubicTo(80, 0, 94, 12, 100, 30)
        P.cubicTo(106, 12, 120, 0, 142, 0); P.cubicTo(170, 0, 200, 22, 200, 62); P.cubicTo(200, 112, 160, 150, 100, 196)
    elif kind == "cross": poly([(65, 0), (135, 0), (135, 65), (200, 65), (200, 135), (135, 135), (135, 200), (65, 200), (65, 135), (0, 135), (0, 65), (65, 65)])
    elif kind == "x": P.addPath(QTransform().translate(100, 100).rotate(45).translate(-100, -100).map(_named_path("cross")))
    elif kind == "arrow": poly([(0, 65), (170, 65), (170, 0), (300, 100), (170, 200), (170, 135), (0, 135)])
    elif kind == "moon":
        a = QPainterPath(); a.addEllipse(0, 0, 200, 200); b = QPainterPath(); b.addEllipse(60, -20, 200, 200); P.addPath(a.subtracted(b))
    elif kind == "drop": P.moveTo(100, 0); P.cubicTo(130, 60, 180, 100, 180, 140); P.cubicTo(180, 185, 145, 210, 100, 210); P.cubicTo(55, 210, 20, 185, 20, 140); P.cubicTo(20, 100, 70, 60, 100, 0)
    elif kind == "speech":
        P.addRoundedRect(0, 0, 260, 160, 50, 50); t = QPainterPath(); t.moveTo(60, 140); t.lineTo(40, 205); t.lineTo(120, 150); t.closeSubpath(); P = P.united(t)
    elif kind == "lightning": poly([(120, 0), (30, 120), (95, 120), (70, 220), (170, 85), (105, 85), (140, 0)])
    elif kind == "shield": P.moveTo(100, 0); P.lineTo(190, 30); P.cubicTo(190, 130, 160, 185, 100, 220); P.cubicTo(40, 185, 10, 130, 10, 30); P.closeSubpath()
    elif kind == "ring": P.addEllipse(0, 0, 200, 200); P.addEllipse(55, 55, 90, 90)
    elif kind == "flower":
        for j in range(6):
            pe = QPainterPath(); pe.addEllipse(70, 0, 60, 100); P.addPath(QTransform().translate(100, 100).rotate(60 * j).translate(-100, -100).map(pe))
        c = QPainterPath(); c.addEllipse(55, 55, 90, 90); P.addPath(c); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "sun":
        c = QPainterPath(); c.addEllipse(45, 45, 110, 110); P.addPath(c)
        for j in range(12):
            r = QPainterPath(); r.addPolygon(QPolygonF([QPointF(92, 30), QPointF(100, 0), QPointF(108, 30)])); r.closeSubpath()
            P.addPath(QTransform().translate(100, 100).rotate(30 * j).translate(-100, -100).map(r))
        P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "gear":
        poly([pt for j in range(10) for pt in ((100 + 100 * math.cos(math.radians(36 * j - 8)), 100 + 100 * math.sin(math.radians(36 * j - 8))), (100 + 100 * math.cos(math.radians(36 * j + 8)), 100 + 100 * math.sin(math.radians(36 * j + 8))),
                                                (100 + 76 * math.cos(math.radians(36 * j + 14)), 100 + 76 * math.sin(math.radians(36 * j + 14))), (100 + 76 * math.cos(math.radians(36 * j + 22)), 100 + 76 * math.sin(math.radians(36 * j + 22))))])
        P.addEllipse(70, 70, 60, 60)
    elif kind == "semicircle": P.moveTo(0, 100); P.arcTo(0, 0, 200, 200, 180, -180); P.closeSubpath()
    elif kind == "parallelogram": poly([(60, 0), (300, 0), (240, 200), (0, 200)])
    elif kind == "trapezoid": poly([(60, 0), (240, 0), (300, 200), (0, 200)])
    elif kind == "leaf": P.moveTo(0, 200); P.cubicTo(0, 60, 80, 0, 200, 0); P.cubicTo(200, 120, 140, 200, 0, 200)
    elif kind == "keyhole": P.addEllipse(40, 0, 120, 120); k = QPainterPath(); k.addPolygon(QPolygonF([QPointF(75, 90), QPointF(125, 90), QPointF(150, 240), QPointF(50, 240)])); k.closeSubpath(); P.addPath(k); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "house": poly([(100, 0), (200, 90), (175, 90), (175, 200), (25, 200), (25, 90), (0, 90)])
    elif kind == "cloud":
        for x, y, r in ((60, 110, 55), (110, 80, 70), (165, 105, 55), (200, 135, 40), (25, 140, 35)):
            c = QPainterPath(); c.addEllipse(QPointF(x, y), r, r); P.addPath(c)
        b = QPainterPath(); b.addRoundedRect(20, 110, 200, 65, 30, 30); P.addPath(b); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    elif kind == "binoculars": P.addEllipse(0, 0, 200, 200); P.addEllipse(160, 0, 200, 200); P.setFillRule(Qt.FillRule.WindingFill); P = P.simplified()
    else: P.addEllipse(0, 0, 200, 200)
    return P


def lens_unit_path(spec):
    """(outline in the box -1..1, width / height) for a lens shape spec, or None for the classic circle."""
    spec = str(spec or "").strip()
    if not spec or spec == "circle": return None
    if spec in _LENS_CACHE: return _LENS_CACHE[spec]
    kind, _, arg = spec.partition(":"); path = None
    try:
        if kind == "text" and arg:
            path = QPainterPath(); emoji = any(ord(ch) > 0x2000 for ch in arg)
            f = QFont("Segoe UI Emoji" if emoji else "Arial Black"); f.setPixelSize(200)
            if not emoji: f.setWeight(QFont.Weight.Black)
            path.addText(0, 0, f, arg[:24]); path.setFillRule(Qt.FillRule.WindingFill); path = path.simplified()
            if emoji: path = _silhouette(path)               # emoji outlines are line drawings: the lens takes their solid outer shape
        elif kind == "svg" and arg: path = _svg_path(arg); path.setFillRule(Qt.FillRule.WindingFill); path = path.simplified()
        elif kind in ("star", "polygon"): path = _named_path(kind, max(3, min(24, int(arg or 5))))
        else: path = _named_path(kind)
    except Exception as e: log_msg(f"lens shape {spec[:40]}: {e}"); path = None
    if path is None or path.isEmpty(): return None
    b = path.boundingRect()
    if b.width() < 1 or b.height() < 1: return None
    aspect = max(0.4, min(2.6, b.width() / b.height()))
    # Fitted whole into a box of that ratio (a very long or tall shape gets a little empty space), then written in -1..1.
    k = min(2.0 * aspect / b.width(), 2.0 / b.height()); t = QTransform(); t.scale(k / aspect, k)
    t.translate(-b.center().x(), -b.center().y())
    out = (t.map(path), aspect); _LENS_CACHE[spec] = out
    if len(_LENS_CACHE) > 40: _LENS_CACHE.pop(next(iter(_LENS_CACHE)))
    return out


def lens_path(spec, center, rw, rh):
    """The lens outline at its size on screen."""
    got = lens_unit_path(spec); path = QPainterPath()
    if got is None: path.addEllipse(center, rw, rh); return path
    return QTransform().translate(center.x(), center.y()).scale(rw, rh).map(got[0])


def lens_region(g32, spec, x0, y0, cw, ch):
    """A Win32 region in the lens outline (the native magnifier window is clipped to it). 0 if it cannot be made."""
    got = lens_unit_path(spec)
    if got is None: return 0
    polys = QTransform().translate(x0 + cw / 2.0, y0 + ch / 2.0).scale(cw / 2.0, ch / 2.0).map(got[0]).toSubpathPolygons()
    polys = [p for p in polys if p.count() >= 3]
    if not polys: return 0
    pts = (wintypes.POINT * sum(p.count() for p in polys))(); counts = (ctypes.c_int * len(polys))(); k = 0
    for j, p in enumerate(polys):
        counts[j] = p.count()
        for q in range(p.count()): pts[k].x = int(round(p.at(q).x())); pts[k].y = int(round(p.at(q).y())); k += 1
    g32.CreatePolyPolygonRgn.restype = wintypes.HANDLE
    g32.CreatePolyPolygonRgn.argtypes = [ctypes.POINTER(wintypes.POINT), ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_int]
    return g32.CreatePolyPolygonRgn(pts, counts, len(polys), 1) or 0          # ALTERNATE: holes stay holes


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
                rgn = lens_region(self.g32, circle, x0, y0, cw, ch) if isinstance(circle, str) else 0       # any other shape: its own outline
                if not rgn: rgn = self.g32.CreateEllipticRgn(x0, y0, x0 + cw, y0 + ch) if circle else self.g32.CreateRectRgn(x0, y0, x0 + cw, y0 + ch)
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

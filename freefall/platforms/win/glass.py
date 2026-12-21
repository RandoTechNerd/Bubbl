"""Windows: the live lens glass, through the Magnification API (moved here from mag/lens.py).

Unlike snapshot Presentation mode, this updates every frame (no freeze on video) and the OS automatically excludes the
magnifier's own window from the captured source, so there is no hall-of-mirrors recursion even though OBS/Zoom can see
the lens normally.
"""
import ctypes
import traceback
from ctypes import wintypes

from mag.base import log_msg

_LRESULT = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long


_WNDPROCTYPE = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEX(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("style", ctypes.c_uint), ("lpfnWndProc", _WNDPROCTYPE),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class MAGTRANSFORM(ctypes.Structure):
    _fields_ = [("v", ctypes.c_float * 9)]


def lens_region(g32, spec, x0, y0, cw, ch):
    """A Win32 region in the lens outline (the native magnifier window is clipped to it). 0 if it cannot be made."""
    from PyQt6.QtGui import QTransform
    from mag.lens import lens_unit_path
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

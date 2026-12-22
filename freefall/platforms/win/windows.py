"""Top-level windows and screens through user32 (moved here from screen.py)."""
import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
# Monitor handles are pointers: asked through a user32 of our own, so setting their return type here leaves the shared
# ctypes.windll.user32 (which other modules call MonitorFrom... through, with their own expectations) as it was.
_mon = ctypes.WinDLL("user32")
_mon.MonitorFromPoint.restype = ctypes.c_void_p
_mon.MonitorFromWindow.restype = ctypes.c_void_p


def title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    _user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def pid(hwnd):
    p = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(p))
    return p.value


def klass(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    _user32.GetClassNameW(wintypes.HWND(hwnd), buf, 128)
    return buf.value


def top(minimised=False):
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if _user32.IsWindowVisible(hwnd) and (minimised or not _user32.IsIconic(hwnd)):
            out.append(int(hwnd))
        return True

    _user32.EnumWindows(proto(cb), 0)
    return out  # top of the z-order first


def foreground():
    return int(_user32.GetForegroundWindow() or 0)


def rect(hwnd):
    r = wintypes.RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def owner(hwnd):
    return int(_user32.GetWindow(wintypes.HWND(hwnd), 4) or 0)          # GW_OWNER


def at(x, y):
    under = _user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return int(_user32.GetAncestor(under, 2) or 0) if under else 0       # GA_ROOT: the top-level window, not a control in it


def exists(hwnd):
    return bool(hwnd) and bool(_user32.IsWindow(wintypes.HWND(hwnd))) and bool(_user32.IsWindowVisible(wintypes.HWND(hwnd)))


def minimised(hwnd):
    return bool(_user32.IsIconic(wintypes.HWND(hwnd)))


def can_minimise(hwnd):
    """A real window with a minimise button, showing on this desktop. Store apps leave "cloaked" windows about: listed as
    visible, seen by nobody."""
    _user32.GetWindowLongW.restype = ctypes.c_long
    style = _user32.GetWindowLongW(wintypes.HWND(hwnd), -16)              # GWL_STYLE
    if not style & 0x00020000:                                            # WS_MINIMIZEBOX
        return False
    cloaked = wintypes.DWORD(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))   # DWMWA_CLOAKED
    except Exception:
        pass
    return not cloaked.value


def maximised(hwnd):
    return bool(_user32.IsZoomed(wintypes.HWND(hwnd)))


def activate(hwnd):
    """Bring a window to the front. Windows refuses this from a background program unless we
    briefly join the input queue of whatever is in front."""
    k32 = ctypes.windll.kernel32
    fg = _user32.GetForegroundWindow()
    mine, theirs = k32.GetCurrentThreadId(), _user32.GetWindowThreadProcessId(fg, None)
    if _user32.IsIconic(wintypes.HWND(hwnd)):
        _user32.ShowWindow(wintypes.HWND(hwnd), 9)   # SW_RESTORE
    _user32.AttachThreadInput(mine, theirs, True)
    try:
        _user32.BringWindowToTop(wintypes.HWND(hwnd))
        _user32.SetForegroundWindow(wintypes.HWND(hwnd))
    finally:
        _user32.AttachThreadInput(mine, theirs, False)
    if int(_user32.GetForegroundWindow() or 0) != int(hwnd):
        # Windows said no (it does, to a program that has not just been clicked or typed into). A tap of Alt counts as
        # the person's own input and lifts the lock; if even that fails, ask the shell to switch as Alt+Tab would.
        _user32.keybd_event(0x12, 0, 0, 0); _user32.keybd_event(0x12, 0, 2, 0)
        _user32.SetForegroundWindow(wintypes.HWND(hwnd))
        if int(_user32.GetForegroundWindow() or 0) != int(hwnd):
            _user32.SwitchToThisWindow(wintypes.HWND(hwnd), True)
    return int(_user32.GetForegroundWindow() or 0) == int(hwnd)


def show(hwnd, how):
    _user32.ShowWindow(wintypes.HWND(hwnd), {"minimize": 6, "maximize": 3, "restore": 9}[how])


def close(hwnd):
    _user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)       # WM_CLOSE: the app still gets to ask about unsaved work


def move(hwnd, x, y, w, h, activate=False):
    _user32.SetWindowPos(wintypes.HWND(hwnd), None, int(x), int(y), int(w), int(h), 0x0004 | (0 if activate else 0x0010))   # no z-order change


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitor_at(x, y):
    return _mon.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)               # the nearest screen


def monitor_of(hwnd, nearest=True):
    return _mon.MonitorFromWindow(wintypes.HWND(hwnd), 2 if nearest else 0)       # 0: none when it is on no screen at all


def work_area(mon):
    info = _MONITORINFO(); info.cbSize = ctypes.sizeof(_MONITORINFO)
    if not _mon.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(info)):
        return None
    return info.rcWork.left, info.rcWork.top, info.rcWork.right, info.rcWork.bottom


def set_dpi_aware():
    try: _user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # rectangles in raw pixels
    except Exception:
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try: _user32.SetProcessDPIAware()
            except Exception: pass


def monitor_rect(mon):
    info = _MONITORINFO(); info.cbSize = ctypes.sizeof(_MONITORINFO)
    if not _mon.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(info)):
        return None
    return info.rcMonitor.left, info.rcMonitor.top, info.rcMonitor.right, info.rcMonitor.bottom


def monitors():
    """Work areas of every screen, left to right (moved here from extras.py)."""
    out = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wintypes.RECT), ctypes.c_ssize_t)

    def each(hmon, hdc, rect, data):
        w = work_area(hmon)
        if w: out.append(w)
        return 1
    _mon.EnumDisplayMonitors(None, None, proc(each), 0)
    return sorted(out) or [(0, 0, 1920, 1040)]


def frame_margins(hwnd):
    """Windows 10 and 11 draw an invisible border round most windows (moved here from extras.py)."""
    try:
        ext = wintypes.RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(ext), ctypes.sizeof(ext))     # DWMWA_EXTENDED_FRAME_BOUNDS
        l, t, r, b = rect(hwnd)
        return ext.left - l, ext.top - t, r - ext.right, b - ext.bottom
    except Exception:
        return 0, 0, 0, 0


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds():
    info = _LASTINPUTINFO(); info.cbSize = ctypes.sizeof(info)
    if not _user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)

"""Windows and screens on macOS.

- A window's handle is its CGWindowID (kCGWindowNumber): a plain int that lasts as long as the window does.
- Listing, titles, owners and rectangles come from CGWindowListCopyWindowInfo (front first, top-left origin, in points).
  Titles there need the Screen Recording permission, so a missing one is read from Accessibility instead.
- Raising, moving, sizing, minimising and closing go through Accessibility (AXUIElement), which needs the Accessibility
  permission. The AX window for a handle is found with _AXUIElementGetWindow (what Rectangle, yabai and Hammerspoon use),
  else by matching the title and frame.
- Screens are NSScreen, flipped to a top-left origin: y grows downwards from the top of the main screen, as Quartz events
  and CGWindowList already have it. A screen's handle is its CGDirectDisplayID.
- "Maximised" on a Mac is a window filling its screen's work area (or in full screen); maximising fills the work area,
  as Window > Fill does, and restoring puts back the frame it had before.
"""
import ctypes
import ctypes.util
import time

import objc
import Quartz as Q
import ApplicationServices as AX
from AppKit import NSRunningApplication, NSScreen, NSWorkspace

_LIST_OPTS = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
FLOATING = (3, 8)       # a window kept above the others (Bubbl's Test Pad, a floating player) is still a window, when it has a title
_before_fill = {}       # handle -> the frame a window had before Bubbl filled its screen


# ------------------------------------------------------------------ listing (CGWindowList)
def _infos(all_windows=False):
    opts = Q.kCGWindowListOptionAll if all_windows else _LIST_OPTS
    out = []
    for w in Q.CGWindowListCopyWindowInfo(opts, Q.kCGNullWindowID) or []:
        layer = w.get("kCGWindowLayer", 0)
        if layer != 0 and not (layer in FLOATING and w.get("kCGWindowName")):     # menus, the Dock, the menu bar, overlays
            continue
        b = w.get("kCGWindowBounds") or {}
        if b.get("Width", 0) < 40 or b.get("Height", 0) < 40:
            continue
        out.append(w)
    return out


def _info(hwnd):
    if not hwnd:
        return None
    got = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, int(hwnd)) or []
    if got:
        return got[0]
    # A minimised window is not given back on its own (macOS 15), only in the list of every window
    return next((w for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionAll, Q.kCGNullWindowID) or []
                 if int(w.get("kCGWindowNumber", 0)) == int(hwnd)), None)


def _rect_of(info):
    b = info.get("kCGWindowBounds") or {}
    x, y = int(round(b.get("X", 0))), int(round(b.get("Y", 0)))
    return x, y, x + int(round(b.get("Width", 0))), y + int(round(b.get("Height", 0)))


def top(minimised=False):
    shown = [int(w["kCGWindowNumber"]) for w in _infos()]
    if not minimised:
        return shown
    extra, asked = [], {}
    for w in _infos(all_windows=True):
        h = int(w["kCGWindowNumber"])
        if h in shown or w.get("kCGWindowIsOnscreen"):
            continue
        p = int(w.get("kCGWindowOwnerPID", 0))
        if p not in asked:
            asked[p] = _minimised_of(p)
        if h in asked[p] if _get_window is not None else _is_minimised_ax(h, w):
            extra.append(h)
    return shown + extra


_SLOW = {}                  # {pid: until}: a program that did not answer Accessibility in time is not asked again for a while


def _minimised_of(p):
    """The minimised windows of one program, asked for once and not waited for long: most programs with hidden windows have
    none minimised, and one that is busy would hold up every "open ..." (2026-12-23: over a minute)."""
    if _get_window is None or _SLOW.get(p, 0) > time.monotonic():
        return set()
    app = AX.AXUIElementCreateApplication(p); AX.AXUIElementSetMessagingTimeout(app, 0.4)
    err, wins = AX.AXUIElementCopyAttributeValue(app, "AXWindows", None)
    if err == AX.kAXErrorCannotComplete:
        _SLOW[p] = time.monotonic() + 20.0
    return {_window_id(el) for el in (wins or []) if _attr(el, "AXMinimized")} if err == 0 else set()


def pid(hwnd):
    info = _info(hwnd)
    return int(info.get("kCGWindowOwnerPID", 0)) if info else 0


def rect(hwnd):
    info = _info(hwnd)
    return _rect_of(info) if info else (0, 0, 0, 0)


# How each browser ends its window titles on Windows ("Inbox - Google Chrome"). A Mac leaves the app's name out, and Bubbl
# knows a browser, and a page from a program, by that ending: so it is put back. TextEdit is a Mac's Notepad: the same.
BROWSER_ENDING = {"Google Chrome": "Google Chrome", "Google Chrome Beta": "Google Chrome", "Microsoft Edge": "Microsoft Edge", "Firefox": "Mozilla Firefox",
                  "Brave Browser": "Brave", "Opera": "Opera", "Vivaldi": "Vivaldi", "Safari": "Safari", "TextEdit": "TextEdit"}


def title(hwnd):
    info = _info(hwnd)
    name = _title(hwnd, info)
    end = BROWSER_ENDING.get(str((info or {}).get("kCGWindowOwnerName") or ""))
    return f"{name} - {end}" if end and name and not name.endswith(end) else name


def _title(hwnd, info):
    if not info:
        return ""
    name = info.get("kCGWindowName")
    if name:
        return str(name)
    el = ax_window(hwnd, info)                                # no Screen Recording permission: ask Accessibility
    t = _attr(el, "AXTitle") if el is not None else None
    return str(t or "")


def app_name(hwnd):
    info = _info(hwnd)
    return str(info.get("kCGWindowOwnerName") or "") if info else ""


def klass(hwnd):
    """The app's bundle id ("com.apple.Terminal"): the nearest a Mac has to a window class."""
    p = pid(hwnd)
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(p) if p else None
    return str(app.bundleIdentifier() or "") if app is not None else ""


def exists(hwnd):
    if not hwnd:
        return False
    info = _info(hwnd)
    return bool(info) and (bool(info.get("kCGWindowIsOnscreen")) or minimised(hwnd))


SEE_THROUGH = {"Bubbl Annotations", "Bubbl Carrier", "Bubbl Eye Target", "Bubbl Gaze"}       # drawn over everything, and clicks go through them


def at(x, y):
    for w in _infos():
        if w.get("kCGWindowName") in SEE_THROUGH:
            continue
        l, t, r, b = _rect_of(w)
        if l <= x < r and t <= y < b:
            return int(w["kCGWindowNumber"])
    return 0


def frontmost_pid():
    """The process of the app in front. Accessibility is asked first: NSWorkspace's answer is only brought up to
    date by a run loop, so in a script or a thread it can name the app that was in front before."""
    a = _attr(AX.AXUIElementCreateSystemWide(), "AXFocusedApplication")
    if a is not None:
        err, p = AX.AXUIElementGetPid(a, None)
        if err == 0 and p:
            return int(p)
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app is not None else 0


def foreground():
    p = frontmost_pid()
    if not p:
        return 0
    focused = _attr(AX.AXUIElementCreateApplication(p), "AXFocusedWindow")
    if focused is not None:
        h = _window_id(focused)
        if h:
            return h
    for w in _infos():                                         # the app's frontmost window
        if int(w.get("kCGWindowOwnerPID", 0)) == p:
            return int(w["kCGWindowNumber"])
    return 0


# ------------------------------------------------------------------ Accessibility
_ax = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
try:
    _get_window = _ax._AXUIElementGetWindow
    _get_window.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    _get_window.restype = ctypes.c_int32
except AttributeError:                                          # gone in some future macOS: matching by title and frame instead
    _get_window = None


def trusted(prompt=False):
    """Does the app running Bubbl have the Accessibility permission? prompt=True asks macOS to show its dialog."""
    if prompt:
        return bool(AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True}))
    return bool(AX.AXIsProcessTrusted())


def _attr(el, name):
    if el is None:
        return None
    err, value = AX.AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def _set(el, name, value):
    return el is not None and AX.AXUIElementSetAttributeValue(el, name, value) == 0


def _window_id(el):
    if _get_window is None or el is None:
        return 0
    out = ctypes.c_uint32(0)
    return int(out.value) if _get_window(objc.pyobjc_id(el), ctypes.byref(out)) == 0 else 0


def _point(el, name):
    v = _attr(el, name)
    if v is None:
        return None
    ok, p = AX.AXValueGetValue(v, AX.kAXValueCGPointType, None)
    return (p.x, p.y) if ok else None


def _size(el, name):
    v = _attr(el, name)
    if v is None:
        return None
    ok, s = AX.AXValueGetValue(v, AX.kAXValueCGSizeType, None)
    return (s.width, s.height) if ok else None


def ax_window(hwnd, info=None):
    """The Accessibility element of a window, or None."""
    info = info or _info(hwnd)
    if not info:
        return None
    app = AX.AXUIElementCreateApplication(int(info.get("kCGWindowOwnerPID", 0)))
    wins = _attr(app, "AXWindows") or []
    for el in wins:
        if _window_id(el) == int(hwnd):
            return el
    name = info.get("kCGWindowName"); l, t, r, b = _rect_of(info)       # no window ids: the same title and frame
    for el in wins:
        p, s = _point(el, "AXPosition"), _size(el, "AXSize")
        if p and s and abs(p[0] - l) < 2 and abs(p[1] - t) < 2 and abs(s[0] - (r - l)) < 2 and abs(s[1] - (b - t)) < 2:
            if not name or _attr(el, "AXTitle") == name:
                return el
    if name:
        for el in wins:
            if _attr(el, "AXTitle") == name:
                return el
    return None


def _is_minimised_ax(hwnd, info=None):
    return bool(_attr(ax_window(hwnd, info), "AXMinimized"))


def minimised(hwnd):
    return _is_minimised_ax(hwnd)


def can_minimise(hwnd):
    """In full screen a window has no minimise button; and one Accessibility does not know cannot be told to."""
    el = ax_window(hwnd)
    return el is not None and not _attr(el, "AXFullScreen")


def is_dialog(hwnd):
    el = ax_window(hwnd)
    return _attr(el, "AXSubrole") in ("AXDialog", "AXSystemDialog", "AXFloatingWindow") or _attr(el, "AXRole") == "AXSheet"


def maximised(hwnd):
    el = ax_window(hwnd)
    if _attr(el, "AXFullScreen"):
        return True
    l, t, r, b = rect(hwnd)
    w = work_area(monitor_of(hwnd))
    return bool(w) and abs(l - w[0]) <= 4 and abs(t - w[1]) <= 4 and abs(r - w[2]) <= 4 and abs(b - w[3]) <= 4


def _app(hwnd):
    p = pid(hwnd)
    return NSRunningApplication.runningApplicationWithProcessIdentifier_(p) if p else None


def activate(hwnd):
    el = ax_window(hwnd)
    if el is not None and _attr(el, "AXMinimized"):
        _set(el, "AXMinimized", False); time.sleep(0.25)
    app = _app(hwnd)
    for go in range(2):
        if app is not None:
            app.activateWithOptions_(1 << 1)                   # NSApplicationActivateIgnoringOtherApps
        if el is not None:
            AX.AXUIElementPerformAction(el, "AXRaise")
            _set(el, "AXMain", True); _set(el, "AXFocused", True)
        # Since macOS 14 an app in the background may ask to bring another forward and be ignored; Accessibility is not.
        p = pid(hwnd)
        if p and (go or frontmost_pid() != p):
            _set(AX.AXUIElementCreateApplication(p), "AXFrontmost", True)
        for _ in range(10):                                    # activation is asynchronous
            if foreground() == int(hwnd):
                return True
            time.sleep(0.05)
    return foreground() == int(hwnd)


def show(hwnd, how):
    el = ax_window(hwnd)
    if el is None:
        return
    if how == "minimize":
        _set(el, "AXMinimized", True)
    elif how == "maximize":
        if _attr(el, "AXMinimized"):
            _set(el, "AXMinimized", False); time.sleep(0.25)
        if not maximised(hwnd):
            _before_fill[int(hwnd)] = rect(hwnd)
        l, t, r, b = work_area(monitor_of(hwnd)) or rect(hwnd)
        _frame(el, l, t, r - l, b - t)
    elif how == "restore":
        if _attr(el, "AXMinimized"):
            _set(el, "AXMinimized", False); return
        if _attr(el, "AXFullScreen"):
            _set(el, "AXFullScreen", False); time.sleep(0.8); return     # the full-screen animation takes a moment
        was = _before_fill.pop(int(hwnd), None)
        if was and maximised(hwnd):
            l, t, r, b = was; _frame(el, l, t, r - l, b - t)


def close(hwnd):
    """The window's own close button, so the app can still ask about unsaved work."""
    el = ax_window(hwnd)
    button = _attr(el, "AXCloseButton")
    if button is not None:
        AX.AXUIElementPerformAction(button, "AXPress")


def _frame(el, x, y, w, h):
    # Size, then position, then size again: a window refuses a size that would put it past the screen's edge from where it
    # is now, so the second size is the one that holds.
    _set(el, "AXSize", AX.AXValueCreate(AX.kAXValueCGSizeType, Q.CGSizeMake(w, h)))
    _set(el, "AXPosition", AX.AXValueCreate(AX.kAXValueCGPointType, Q.CGPointMake(x, y)))
    _set(el, "AXSize", AX.AXValueCreate(AX.kAXValueCGSizeType, Q.CGSizeMake(w, h)))


def move(hwnd, x, y, w, h, activate_it=False):
    el = ax_window(hwnd)
    if el is None:
        return
    # With AXEnhancedUserInterface on (ax.py turns it on in browsers, so their pages can be read) some apps animate and
    # fight a move: it is off while the window moves, as Rectangle does.
    app = AX.AXUIElementCreateApplication(pid(hwnd))
    enhanced = bool(_attr(app, "AXEnhancedUserInterface"))
    if enhanced:
        _set(app, "AXEnhancedUserInterface", False)
    try:
        _frame(el, float(x), float(y), float(w), float(h))
    finally:
        if enhanced:
            _set(app, "AXEnhancedUserInterface", True)
    if activate_it:
        activate(hwnd)


# ------------------------------------------------------------------ screens (NSScreen, flipped to a top-left origin)
def _screens():
    """[(display id, whole screen, work area)], each rectangle (l, t, r, b) with y down from the top of the main screen."""
    screens = NSScreen.screens() or []
    if not screens:
        return []
    main_h = screens[0].frame().size.height                     # screens[0] holds the menu bar: the origin of it all

    def flip(f):
        l, b = f.origin.x, main_h - f.origin.y
        return int(round(l)), int(round(b - f.size.height)), int(round(l + f.size.width)), int(round(b))
    out = []
    for s in screens:
        did = int(s.deviceDescription()["NSScreenNumber"])
        out.append((did, flip(s.frame()), flip(s.visibleFrame())))
    return out


def monitor_at(x, y):
    scr = _screens()
    if not scr:
        return 0
    for did, (l, t, r, b), _ in scr:
        if l <= x < r and t <= y < b:
            return did

    def dist(item):
        l, t, r, b = item[1]
        return max(l - x, 0, x - r) + max(t - y, 0, y - b)
    return min(scr, key=dist)[0]


def monitor_of(hwnd, nearest=True):
    l, t, r, b = rect(hwnd); cx, cy = (l + r) // 2, (t + b) // 2
    for did, (sl, st, sr, sb), _ in _screens():
        if sl <= cx < sr and st <= cy < sb:
            return did
    return monitor_at(cx, cy) if nearest else None


def work_area(mon):
    return next((w for did, _, w in _screens() if did == mon), None)


def monitor_rect(mon):
    return next((f for did, f, _ in _screens() if did == mon), None)


def monitors():
    return sorted(w for _, _, w in _screens()) or [(0, 25, 1440, 900)]


def element_at(x, y):
    """(rect, name) of the smallest thing under the point that Accessibility knows of."""
    system = AX.AXUIElementCreateSystemWide()
    err, el = AX.AXUIElementCopyElementAtPosition(system, float(x), float(y), None)
    if err != 0 or el is None:
        return None
    p, s = _point(el, "AXPosition"), _size(el, "AXSize")
    if not p or not s:
        return None
    name = _attr(el, "AXTitle") or _attr(el, "AXDescription") or ""
    if not name and _attr(el, "AXRole") != "AXSecureTextField":
        v = _attr(el, "AXValue")
        name = v if isinstance(v, str) else ""
    l, t = int(round(p[0])), int(round(p[1]))
    return (l, t, l + int(round(s[0])), t + int(round(s[1]))), str(name)

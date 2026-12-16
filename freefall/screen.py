"""Reads what is on screen as structure, not pixels: the Windows UI Automation tree of a window.

One cached FindAll per window returns every visible control with its name, type and rectangle,
so a whole window costs a single cross-process call instead of a screenshot and a vision model.
"""
import ctypes
from ctypes import wintypes

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # rectangles in raw pixels
except Exception:
    pass

import comtypes
import comtypes.client

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as UIA  # noqa: E402

_user32 = ctypes.windll.user32
_uia = None

# UIA property ids
P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_OFFSCREEN, P_VALUE = 30001, 30003, 30005, 30010, 30019, 30022, 30045

ROLES = {
    50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50005: "link",
    50007: "listitem", 50011: "menuitem", 50013: "radio", 50015: "slider", 50019: "tab",
    50024: "treeitem", 50029: "dataitem", 50030: "document", 50031: "splitbutton",
}
NAMELESS_OK = {"edit", "document", "combobox"}
MAX_ELEMENTS = 300


def _client():
    global _uia
    if _uia is None:
        _uia = comtypes.CoCreateInstance(UIA.CUIAutomation._reg_clsid_, interface=UIA.IUIAutomation,
                                         clsctx=comtypes.CLSCTX_INPROC_SERVER)
    return _uia


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    _user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def _pid(hwnd):
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def _top_windows(minimised=False):
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if _user32.IsWindowVisible(hwnd) and (minimised or not _user32.IsIconic(hwnd)):
            out.append(int(hwnd))
        return True

    _user32.EnumWindows(proto(cb), 0)
    return out  # top of the z-order first


TERMINALS = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow", "mintty", "VirtualConsoleClass")


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    _user32.GetClassNameW(wintypes.HWND(hwnd), buf, 128)
    return buf.value


def foreground_window(behind=False):
    """The window the person is working in. With behind=True (typed mode), a terminal in front is skipped,
    because that is just where the command was typed. Any other window in front is the target as it stands:
    guessing "the one behind" once sent keystrokes to the wrong app."""
    fg = int(_user32.GetForegroundWindow() or 0)
    in_terminal = behind and fg and _class(fg) in TERMINALS
    if fg and not in_terminal and window_title(fg) not in OURS:
        return fg
    for hwnd in _top_windows():
        if hwnd != fg and window_title(hwnd) and window_title(hwnd) not in OURS and _class(hwnd) not in TERMINALS:
            return hwnd
    return fg


def find_window(title_part):
    want = title_part.lower()
    for hwnd in _top_windows():
        if want in window_title(hwnd).lower():
            return hwnd
    return None


OURS = ("FreeFall Bubble", "FreeFall Menu", "OKZoomerLive", "OK Zoomer Live Settings", "Program Manager", "Windows Input Experience", "Search", "Start")


def list_windows():
    """Titles of the windows a person would call 'open', front to back."""
    out = []
    for hwnd in _top_windows(minimised=True):      # a minimised app is still "open" to the person asking for it
        t = window_title(hwnd)
        if t and t not in OURS and t not in [x[1] for x in out]:
            out.append((hwnd, t))
    return out


def match_window(name):
    """The open window someone means by a spoken name ('claude', 'chrome', 'notepad'), or None."""
    want = "".join(ch for ch in name.lower() if ch.isalnum() or ch == " ").strip()
    if len(want) < 2:
        return None
    best, score = None, 0.0
    for hwnd, title in list_windows():
        t = title.lower(); words = "".join(ch if ch.isalnum() else " " for ch in t).split()
        if t == want: s = 1.0
        elif want in words: s = 0.9 - 0.001 * len(words)      # a whole word of the title; shorter titles win ties
        elif t.startswith(want) or t.endswith(want): s = 0.8
        elif len(want) >= 4 and want in t: s = 0.7
        elif len(want.split()[0]) >= 4 and want.split()[0] in words: s = 0.6     # "claude code" still finds the window titled "Claude"
        else: s = 0.0
        if s > score:
            best, score = hwnd, s
    return best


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


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def bring_here(hwnd, force=False):
    """Make sure a window is actually on a screen the person can see. force=True moves it to the screen the mouse
    is on even if it was fine where it was ("bring Chrome here"). Returns True if it had to move."""
    if _user32.IsIconic(wintypes.HWND(hwnd)):
        _user32.ShowWindow(wintypes.HWND(hwnd), 9)                     # SW_RESTORE
    pt = wintypes.POINT(); _user32.GetCursorPos(ctypes.byref(pt))
    _user32.MonitorFromPoint.restype = ctypes.c_void_p; _user32.MonitorFromWindow.restype = ctypes.c_void_p
    here = _user32.MonitorFromPoint(pt, 2)                             # nearest monitor to the mouse
    info = _MONITORINFO(); info.cbSize = ctypes.sizeof(_MONITORINFO)
    _user32.GetMonitorInfoW(ctypes.c_void_p(here), ctypes.byref(info))
    wl, wt, wr, wb = info.rcWork.left, info.rcWork.top, info.rcWork.right, info.rcWork.bottom
    l, t, r, b = _window_rect(hwnd)
    seen = max(0, min(r, wr) - max(l, wl)) * max(0, min(b, wb) - max(t, wt))       # how much of it is on this screen
    elsewhere = _user32.MonitorFromWindow(wintypes.HWND(hwnd), 2) != here
    lost = seen < 0.25 * max(1, (r - l) * (b - t)) and _user32.MonitorFromWindow(wintypes.HWND(hwnd), 0) is None   # off every screen
    if not (lost or (force and (elsewhere or seen < 0.6 * max(1, (r - l) * (b - t))))):
        return False
    was_max = bool(_user32.IsZoomed(wintypes.HWND(hwnd)))
    if was_max:
        _user32.ShowWindow(wintypes.HWND(hwnd), 9)
        l, t, r, b = _window_rect(hwnd)
    w, h = min(r - l, wr - wl), min(b - t, wb - wt)
    _user32.SetWindowPos(wintypes.HWND(hwnd), None, wl + (wr - wl - w) // 2, wt + (wb - wt - h) // 2, w, h, 0x0004 | 0x0010)   # centred on this screen
    if was_max:
        _user32.ShowWindow(wintypes.HWND(hwnd), 3)
    return True


def window_action(hwnd, what):
    """minimize / maximize / restore / close a window."""
    if what == "close":
        _user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)       # WM_CLOSE: the app still gets to ask about unsaved work
    else:
        _user32.ShowWindow(wintypes.HWND(hwnd), {"minimize": 6, "maximize": 3, "restore": 9}[what])


def main_textbox(elements):
    """Where typing should go in an app: the box named like a message field, else the biggest text field."""
    boxes = [e for e in elements if e["role"] == "edit"] or [e for e in elements if e["role"] == "document" and e["name"]]
    if not boxes:
        return None
    for e in boxes:
        if any(w in e["name"].lower() for w in ("prompt", "message", "reply", "chat", "ask", "write", "compose", "type", "search")):
            return e
    return max(boxes, key=lambda e: (e["rect"][2] - e["rect"][0]) * (e["rect"][3] - e["rect"][1]))


def _window_rect(hwnd):
    r = wintypes.RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _read_one(hwnd, out, seen, rich=False):
    uia = _client()
    cr = uia.CreateCacheRequest()
    for pid in (P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_VALUE):
        cr.AddProperty(pid)
    cond = uia.CreateAndCondition(uia.ControlViewCondition, uia.CreatePropertyCondition(P_OFFSCREEN, False))
    try:
        root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
        found = root.FindAllBuildCache(UIA.TreeScope_Descendants, cond, cr)
    except comtypes.COMError:
        return
    wl, wt, wr, wb = _window_rect(hwnd)
    for i in range(found.Length):
        if len(out) >= MAX_ELEMENTS:
            return
        el = found.GetElement(i)
        try:
            role = ROLES.get(el.CachedControlType)
            if role is None and rich and el.CachedControlType == 50020:
                role = "text"   # plain words on the page: only wanted when a model needs to understand what is going on
            if role is None or not el.CachedIsEnabled:
                continue
            if el.CachedIsPassword:
                continue  # password fields are never read, shown to the model, or typed into
            name = (el.CachedName or "").strip()
            if not name and role not in NAMELESS_OK:
                continue
            if role == "text" and (len(name) < 2 or sum(1 for e in out if e["role"] == "text") >= 220):
                continue
            r = el.CachedBoundingRectangle
            rect = (r.left, r.top, r.right, r.bottom)
            if rect[2] - rect[0] < 3 or rect[3] - rect[1] < 3:
                continue
            if rect[2] <= wl or rect[0] >= wr or rect[3] <= wt or rect[1] >= wb:
                continue
            key = (role, name, rect)
            if key in seen:
                continue
            seen.add(key)
            value = ""
            if role in ("edit", "combobox"):
                value = str(el.GetCachedPropertyValue(P_VALUE) or "")[:80]
            out.append({"id": len(out), "role": role, "name": name[:320 if role == "text" else 80], "rect": rect, "value": value})
        except comtypes.COMError:
            continue


def read(hwnd, rich=False):
    """Controls of the window plus any popup (menu, dropdown, dialog) its process has open.
    rich=True also returns the readable text on the page, for questions like "what chats are open"."""
    out, seen = [], set()
    pid = _pid(hwnd)
    popups = [h for h in _top_windows() if h != hwnd and _pid(h) == pid][:4]
    for h in popups + [hwnd]:  # popups first: an open menu is what the next command is about
        _read_one(h, out, seen, rich)
    if rich and sum(1 for e in out if e["role"] != "button") < 25:
        # The app tells Windows very little about itself (3D tools, slicers, canvases): read the pixels instead.
        try:
            import ocr
            have = {e["name"].lower() for e in out}
            for line in ocr.read_rect(_window_rect(hwnd)):
                if line["text"].lower() not in have and len(out) < MAX_ELEMENTS + 160:
                    out.append({"id": len(out), "role": "ocr", "name": line["text"][:200], "rect": line["rect"], "value": ""})
        except Exception:
            pass
    return out


def focused_text(limit=3000):
    """The words in whatever has the keyboard right now (a message box, a document), for reading back. Never a password."""
    try:
        el = _client().GetFocusedElement()
        if el.GetCurrentPropertyValue(P_PASSWORD):
            return ""
        value = str(el.GetCurrentPropertyValue(P_VALUE) or "").strip()
        if value:
            return value[:limit]
        try:
            pattern = el.GetCurrentPattern(10014)                      # TextPattern: rich text boxes, editors, web pages
            if pattern:
                text = pattern.QueryInterface(UIA.IUIAutomationTextPattern).DocumentRange.GetText(limit)
                if text and text.strip():
                    return text.strip()
        except Exception:
            pass
        return str(el.CurrentName or "").strip()[:limit]
    except Exception:
        return ""


def as_text(elements):
    lines = []
    for e in elements:
        l, t, r, b = e["rect"]
        extra = f' value="{e["value"]}"' if e["value"] else ""
        lines.append(f'{e["id"]} {e["role"]} "{e["name"]}"{extra} at ({(l + r) // 2},{(t + b) // 2})')
    return "\n".join(lines)

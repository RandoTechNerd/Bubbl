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


def _top_windows():
    out = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if _user32.IsWindowVisible(hwnd) and not _user32.IsIconic(hwnd):
            out.append(int(hwnd))
        return True

    _user32.EnumWindows(proto(cb), 0)
    return out  # top of the z-order first


def foreground_window(behind=False):
    """The window the person is working in. behind=True returns the one under it instead,
    for typed mode, where the foreground window is the terminal FreeFall is running in."""
    fg = int(_user32.GetForegroundWindow() or 0)
    if fg and not behind:
        return fg
    for hwnd in _top_windows():
        if hwnd != fg and window_title(hwnd) and window_title(hwnd) != "Program Manager":
            return hwnd
    return fg


def find_window(title_part):
    want = title_part.lower()
    for hwnd in _top_windows():
        if want in window_title(hwnd).lower():
            return hwnd
    return None


def activate(hwnd):
    _user32.SetForegroundWindow(wintypes.HWND(hwnd))


def _window_rect(hwnd):
    r = wintypes.RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _read_one(hwnd, out, seen):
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
            if role is None or not el.CachedIsEnabled:
                continue
            if el.CachedIsPassword:
                continue  # password fields are never read, shown to the model, or typed into
            name = (el.CachedName or "").strip()
            if not name and role not in NAMELESS_OK:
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
            out.append({"id": len(out), "role": role, "name": name[:80], "rect": rect, "value": value})
        except comtypes.COMError:
            continue


def read(hwnd):
    """Controls of the window plus any popup (menu, dropdown, dialog) its process has open."""
    out, seen = [], set()
    pid = _pid(hwnd)
    popups = [h for h in _top_windows() if h != hwnd and _pid(h) == pid][:4]
    for h in popups + [hwnd]:  # popups first: an open menu is what the next command is about
        _read_one(h, out, seen)
    return out


def as_text(elements):
    lines = []
    for e in elements:
        l, t, r, b = e["rect"]
        extra = f' value="{e["value"]}"' if e["value"] else ""
        lines.append(f'{e["id"]} {e["role"]} "{e["name"]}"{extra} at ({(l + r) // 2},{(t + b) // 2})')
    return "\n".join(lines)

"""Reading windows through Windows UI Automation (moved here from screen.py).

One cached FindAll per window returns every visible control with its name, type and rectangle, so a whole window costs a
single cross-process call instead of a screenshot and a vision model.
"""
import ctypes

import comtypes
import comtypes.client

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as UIA  # noqa: E402

from platforms.win import windows as _w  # noqa: E402

_uia = None

# UIA property ids
P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_OFFSCREEN, P_VALUE = 30001, 30003, 30005, 30010, 30019, 30022, 30045

ROLES = {
    50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50005: "link",
    50007: "listitem", 50011: "menuitem", 50013: "radio", 50015: "slider", 50019: "tab",
    50024: "treeitem", 50029: "dataitem", 50030: "document", 50031: "splitbutton", 50034: "header",
}
NAMELESS_OK = {"edit", "document", "combobox"}


def client():
    global _uia
    if _uia is None:
        _uia = comtypes.CoCreateInstance(UIA.CUIAutomation._reg_clsid_, interface=UIA.IUIAutomation,
                                         clsctx=comtypes.CLSCTX_INPROC_SERVER)
    return _uia


def controls(hwnd, rich, seen, texts):
    uia = client()
    cr = uia.CreateCacheRequest()
    for pid in (P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_VALUE):
        cr.AddProperty(pid)
    cond = uia.CreateAndCondition(uia.ControlViewCondition, uia.CreatePropertyCondition(P_OFFSCREEN, False))
    try:
        root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
        found = root.FindAllBuildCache(UIA.TreeScope_Descendants, cond, cr)
    except comtypes.COMError:
        return []
    wl, wt, wr, wb = _w.rect(hwnd)
    got = []
    for i in range(min(found.Length, 4000)):
        if len(got) >= 1600:                  # a page can list thousands of rows: enough is gathered to choose well from
            break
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
            if role == "text":
                if len(name) < 2 or texts >= 90:
                    continue
                texts += 1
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
            got.append({"role": role, "name": name[:140 if role == "text" else 80], "rect": rect, "value": value})
        except comtypes.COMError:
            continue
    return got


def focus_box(hwnd):
    """The panel the keyboard is in, when that is a part of the window and not the whole of it: a compose box, a dialog, a side
    panel. (l, t, r, b), or None. (screen.py has already checked that hwnd has the keyboard.)"""
    try:
        uia = client(); el = uia.GetFocusedElement(); walker = uia.ControlViewWalker
        wl, wt, wr, wb = _w.rect(hwnd); area = max(1, (wr - wl) * (wb - wt)); best = None
        for _ in range(40):
            if el is None:
                break
            r = el.CurrentBoundingRectangle; box = (r.left, r.top, r.right, r.bottom); a = (box[2] - box[0]) * (box[3] - box[1])
            if box[0] < wl - 4 or box[1] < wt - 4 or box[2] > wr + 4 or box[3] > wb + 4:
                return None if best is None else best          # the focus is not in this window at all
            if 0 < a <= 0.62 * area:
                best = box                                      # the largest thing round the focus that is still only part of the window
            elif a > 0.62 * area:
                break
            el = walker.GetParentElement(el)
        return best
    except Exception:
        return None


def focused_text(limit=3000):
    """The words in whatever has the keyboard right now (a message box, a document), for reading back. Never a password."""
    try:
        el = client().GetFocusedElement()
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


def element_at(x, y):
    """(rect, name) of the control under a point (moved here from screen.under_mouse)."""
    el = client().ElementFromPoint(UIA.tagPOINT(int(x), int(y)))
    r = el.CurrentBoundingRectangle
    return (int(r.left), int(r.top), int(r.right), int(r.bottom)), str(el.CurrentName or "")


def _desktop_list():
    """The window that holds the desktop's icons: in Progman, or in a WorkerW once the wallpaper has been changed by some apps."""
    u = ctypes.WinDLL("user32"); find = u.FindWindowExW
    find.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]; find.restype = ctypes.c_void_p
    for klass in ("Progman", "WorkerW"):
        top = None
        for _ in range(200):
            top = find(None, top, klass, None)
            if not top:
                break
            view = find(top, None, "SHELLDLL_DefView", None)
            if view:
                return find(view, None, "SysListView32", None) or 0
    return 0


def desktop_icons():
    """[(name shown, (l, t, r, b) of the picture)]: only looks. The name may be without its ending, as Explorer shows it."""
    hwnd = _desktop_list()
    if not hwnd:
        return []
    uia = client(); cr = uia.CreateCacheRequest()
    for pid in (P_RECT, P_NAME):
        cr.AddProperty(pid)
    found = uia.ElementFromHandle(ctypes.c_void_p(hwnd)).FindAllBuildCache(UIA.TreeScope_Children, uia.CreatePropertyCondition(P_TYPE, 50007), cr)
    try:
        scale = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96.0
    except Exception:
        scale = 1.0
    out = []
    for i in range(min(found.Length, 3000)):
        el = found.GetElement(i); r = el.CachedBoundingRectangle; name = (el.CachedName or "").strip()
        w, h = r.right - r.left, r.bottom - r.top
        if not name or w < 12 or h < 12:
            continue
        side = int(min(w, max(16 * scale, h - 36 * scale))); x = (r.left + r.right) // 2          # the picture, above its name
        out.append((name, (x - side // 2, r.top + int(2 * scale), x - side // 2 + side, r.top + int(2 * scale) + side)))
    return out

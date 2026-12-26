"""Reading what is in a window on macOS, through Accessibility (AXUIElement). Needs the Accessibility permission.

The Windows side does one cached FindAll per window; a Mac has no such call, so the window's tree is walked here, asking
each element for everything at once (AXUIElementCopyMultipleAttributeValues: one cross-process call per element).
The walk keeps to what can be seen: a subtree that lies wholly outside the window, or outside the scroll area round it,
is not entered, so a long list costs only the rows on screen. It also stops at a number of elements and a time limit.

Roles are given the names the Windows side uses (button, edit, link, listitem...), so the rest of Bubbl reads both alike.
Password fields (AXSecureTextField) are never read.
"""
import time

import ApplicationServices as AX

from platforms.mac import windows as _w

# AX role (or role/subrole) -> the role names screen.py knows
ROLES = {
    "AXButton": "button", "AXMenuButton": "button", "AXDisclosureTriangle": "button", "AXIncrementor": "button",
    "AXCheckBox": "checkbox", "AXSwitch": "checkbox",
    "AXPopUpButton": "combobox", "AXComboBox": "combobox",
    "AXTextField": "edit", "AXTextArea": "edit", "AXSearchField": "edit",
    "AXLink": "link",
    "AXMenuItem": "menuitem", "AXMenuBarItem": "menuitem",
    "AXRadioButton": "radio",
    "AXSlider": "slider",
    "AXCell": "dataitem",
    "AXWebArea": "document",
}
NAMELESS_OK = {"edit", "document", "combobox"}
SCROLLERS = {"AXScrollArea", "AXWebArea", "AXList", "AXTable", "AXOutline", "AXBrowser"}   # what clips its children
ATTRS = ["AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue", "AXEnabled", "AXPosition", "AXSize",
         "AXChildren", "AXFilename", "AXPlaceholderValue", "AXLabel", "AXHelp"]
WINDOW_BUTTONS = {"AXCloseButton": "Close", "AXMinimizeButton": "Minimise", "AXZoomButton": "Zoom",
                  "AXFullScreenButton": "Full screen"}           # the coloured buttons at the top left say nothing themselves
MASKS = set("•●*\u2022\u25cf") | {chr(c) for c in range(0xF700, 0xF8FF)}   # what a password box shows in place of letters
BROWSERS = ("com.google.Chrome", "com.brave.Browser", "com.microsoft.edgemac", "org.mozilla.firefox", "com.vivaldi.Vivaldi",
            "com.operasoftware.Opera", "company.thebrowser.Browser", "org.chromium.Chromium")
MAX_VISITS = 5000
MAX_SECONDS = 2.5


def _many(el):
    """Every attribute in ATTRS for one element, as a dict (a missing one is None)."""
    err, vals = AX.AXUIElementCopyMultipleAttributeValues(el, ATTRS, 0, None)
    if err != 0 or vals is None:
        return None
    out = {}
    for name, v in zip(ATTRS, vals):
        # an attribute the element lacks comes back as an AXValue holding an error
        if v is not None and type(v).__name__.startswith("AXValueRef") and AX.AXValueGetType(v) == AX.kAXValueAXErrorType:
            v = None
        out[name] = v
    return out


def _rect(a):
    p, s = a.get("AXPosition"), a.get("AXSize")
    if p is None or s is None:
        return None
    ok1, pt = AX.AXValueGetValue(p, AX.kAXValueCGPointType, None)
    ok2, sz = AX.AXValueGetValue(s, AX.kAXValueCGSizeType, None)
    if not (ok1 and ok2) or not all(abs(v) < 1e7 for v in (pt.x, pt.y, sz.width, sz.height)):
        return None                                     # some apps give infinite or nonsense frames for hidden parts
    l, t = int(round(pt.x)), int(round(pt.y))
    return l, t, l + int(round(sz.width)), t + int(round(sz.height))


def _text(v):
    return v.strip() if isinstance(v, str) else ""


def _words(a):
    """The words of a piece of text: in its value (Cocoa), or its title (Qt's list items)."""
    return _text(a.get("AXValue")) or _text(a.get("AXTitle")) or _text(a.get("AXDescription"))


def _clip(a, b):
    if a is None or b is None:
        return a or b
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def _outside(r, box):
    return r[2] <= box[0] or r[0] >= box[2] or r[3] <= box[1] or r[1] >= box[3]


def _row_name(a, limit=140):
    """A table or list row says nothing itself: its name is the words in its cells."""
    words = []
    stack = list(a.get("AXChildren") or [])[:30]
    seen = 0
    while stack and seen < 60 and len(" ".join(words)) < limit:
        el = stack.pop(0); seen += 1
        c = _many(el)
        if not c:
            continue
        if c.get("AXFilename"):
            return _text(c["AXFilename"])[:limit]           # a file in Finder: its name, not its date and size too
        t = _words(c) if c.get("AXRole") == "AXStaticText" else _text(c.get("AXTitle"))
        if t:
            words.append(t)
        stack[:0] = list(c.get("AXChildren") or [])[:10]
    return " ".join(words)[:limit]


def _masked(v):
    """A password box some toolkits (Qt) do not mark as one: its value is nothing but dots."""
    return isinstance(v, str) and len(v) > 0 and set(v) <= MASKS


def _name(a, role):
    if a.get("AXSubrole") in WINDOW_BUTTONS:
        return WINDOW_BUTTONS[a["AXSubrole"]]
    name = _text(a.get("AXTitle")) or _text(a.get("AXDescription")) or _text(a.get("AXLabel"))
    if not name and role in ("edit", "combobox"):
        name = _text(a.get("AXPlaceholderValue")) or _text(a.get("AXHelp"))
    if not name and role in ("button", "link", "menuitem", "checkbox", "radio") and isinstance(a.get("AXValue"), str):
        name = _text(a.get("AXValue"))
    return name


_woken = set()          # apps already told that an assistant is reading them


def _wake(hwnd):
    """Chrome and Electron apps (Slack, Teams, VS Code, Claude) keep their pages out of Accessibility until something asks:
    AXManualAccessibility for Electron, AXEnhancedUserInterface for the browsers (what VoiceOver sets). Once per app.
    True the first time, when the app needs a moment to build what it shows."""
    p = _w.pid(hwnd)
    if not p or p in _woken:
        return False
    _woken.add(p)
    app = AX.AXUIElementCreateApplication(p)
    AX.AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)       # an error in apps that are not Electron: fine
    if (_w.klass(hwnd) or "").startswith(BROWSERS):
        AX.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)
    return True


def controls(hwnd, rich, seen, texts):
    try: opened, bar = _menus(hwnd)
    except Exception: opened, bar = [], []              # the window's own controls still count
    key = lambda e: (e["role"], e["name"], e["rect"])
    opened, bar = [e for e in opened if key(e) not in seen], [e for e in bar if key(e) not in seen]
    seen.update(key(e) for e in opened + bar)           # an open menu is what the next words are about: it comes first
    got = _window_controls(hwnd, rich, seen, texts)
    have = {e["name"].lower() for e in got}             # a button in the window called Edit is meant before the menu of that name
    return opened + got + [e for e in bar if e["name"].lower() not in have]


def _menus(hwnd):
    """(the items of the menu that is open, the names along the menu bar) of the program in front. A Mac's menus are at the top
    of the screen, not in the window, and belong to whichever program is in front."""
    if _w.foreground() != hwnd:
        return [], []
    app = AX.AXUIElementCreateApplication(_w.pid(hwnd)); AX.AXUIElementSetMessagingTimeout(app, 0.5)
    opened, bar = [], []
    def item(el, a):
        r = _rect(a); name = str(a.get("AXTitle") or "").strip()
        ok = name and r and r[2] - r[0] > 3 and r[3] - r[1] > 3 and a.get("AXEnabled") is not False
        return {"role": "menuitem", "name": name[:80], "rect": r, "value": ""} if ok else None
    def items(menu, deep=0):
        for k in _w._attr(menu, "AXChildren") or []:
            a = _many(k); e = item(k, a) if a else None
            if e: opened.append(e)
            if a and a.get("AXSelected") and deep < 3:                       # a submenu shown beside it
                for sub in a.get("AXChildren") or []: items(sub, deep + 1)
    for n, el in enumerate(_w._attr(_w._attr(app, "AXMenuBar"), "AXChildren") or []):
        a = _many(el)
        if n == 0 or not a: continue                                         # the Apple menu: shut down, log out
        e = item(el, a)
        if e: bar.append(e)
        if _w._attr(el, "AXSelected"):
            for menu in a.get("AXChildren") or []: items(menu)
    return opened, bar


def _window_controls(hwnd, rich, seen, texts):
    if _wake(hwnd):
        got = _controls(hwnd, rich, set(seen), texts)
        if len(got) > 8:
            seen.update((e["role"], e["name"], e["rect"]) for e in got)
            return got
        time.sleep(1.2)                                 # the page is being built for us: read it once it is there
    return _controls(hwnd, rich, seen, texts)


def _controls(hwnd, rich, seen, texts):
    win = _w.ax_window(hwnd)
    if win is None:
        return []
    wl, wt, wr, wb = _w.rect(hwnd)
    got, visits, stop_at = [], 0, time.monotonic() + MAX_SECONDS
    stack = [(win, (wl, wt, wr, wb), None)]          # (element, the box it can be seen in, its parent's role)
    while stack and visits < MAX_VISITS and len(got) < 1600 and time.monotonic() < stop_at:
        el, box, parent_role = stack.pop()
        visits += 1
        a = _many(el)
        if not a:
            continue
        ax_role, sub = a.get("AXRole") or "", a.get("AXSubrole") or ""
        r = _rect(a)
        sized = r is not None and r[2] > r[0] and r[3] > r[1]   # web apps wrap things in groups of no size: those hide nothing
        if sized and el is not win and _outside(r, box):
            continue                                    # off screen, scrolled away, or outside the window: nor its children
        kids = a.get("AXChildren") or []
        inner = _clip(box, r) if ax_role in SCROLLERS and sized else box
        for k in reversed(list(kids)):                  # reversed onto the stack: read in screen order, top first
            stack.append((k, inner, ax_role))

        if ax_role == "AXSecureTextField" or sub == "AXSecureTextField" or _masked(a.get("AXValue")):
            continue                                    # password fields are never read, shown to the model, or typed into
        if a.get("AXEnabled") is False:
            continue
        role = ROLES.get(ax_role)
        if ax_role == "AXRadioButton" and parent_role == "AXTabGroup" or sub == "AXTabButton":
            role = "tab"
        elif ax_role == "AXRow":
            role = "treeitem" if sub == "AXOutlineRow" or parent_role == "AXOutline" else "listitem"
        elif ax_role == "AXStaticText" and rich and parent_role not in ("AXButton", "AXLink", "AXCell", "AXRow", "AXMenuItem"):
            role = "text"                               # plain words on the page: only when a model needs the whole picture
        elif ax_role == "AXCell" and parent_role == "AXRow":
            role = None                                 # the row is named after its cells; a cell on its own adds nothing
        if a.get("AXFilename") and ax_role in ("AXImage", "AXGroup"):
            role, a["AXTitle"] = "listitem", a["AXFilename"]     # Finder's icons
        if role is None or r is None:
            continue
        if role == "text":
            name = _words(a)
        elif role in ("listitem", "treeitem"):
            name = _name(a, role) or _row_name(a)
        else:
            name = _name(a, role)
        if not name and role not in NAMELESS_OK:
            continue
        if role == "text":
            if len(name) < 2 or texts >= 90:
                continue
            texts += 1
        if r[2] - r[0] < 3 or r[3] - r[1] < 3:
            continue
        key = (role, name, r)
        if key in seen:
            continue
        seen.add(key)
        value = ""
        if role in ("edit", "combobox"):
            v = a.get("AXValue")
            value = (v if isinstance(v, str) else "")[:80]
        got.append({"role": role, "name": name[:140 if role == "text" else 80], "rect": r, "value": value})
    return got


def _focused():
    system = AX.AXUIElementCreateSystemWide()
    return _w._attr(system, "AXFocusedUIElement")


def focus_box(hwnd):
    """The panel the keyboard is in, when that is a part of the window and not the whole of it, or None."""
    try:
        el = _focused()
        wl, wt, wr, wb = _w.rect(hwnd); area = max(1, (wr - wl) * (wb - wt)); best = None
        for _ in range(40):
            if el is None:
                break
            a = _many(el)
            box = _rect(a) if a else None
            if box is not None:
                if box[0] < wl - 4 or box[1] < wt - 4 or box[2] > wr + 4 or box[3] > wb + 4:
                    return best                         # the focus is not in this window at all
                size = (box[2] - box[0]) * (box[3] - box[1])
                if 0 < size <= 0.62 * area:
                    best = box
                elif size > 0.62 * area:
                    break
            el = _w._attr(el, "AXParent")
        return best
    except Exception:
        return None


def focused_text(limit=3000):
    """The words in whatever has the keyboard. Never a password."""
    try:
        el = _focused()
        if el is None:
            return ""
        a = _many(el) or {}
        if a.get("AXRole") == "AXSecureTextField" or a.get("AXSubrole") == "AXSecureTextField" or _masked(a.get("AXValue")):
            return ""
        v = _text(a.get("AXValue"))
        if v:
            return v[:limit]
        n = _w._attr(el, "AXNumberOfCharacters")             # web pages and rich editors: ask for a range of their text
        if isinstance(n, int) and n > 0:
            rng = AX.AXValueCreate(AX.kAXValueCFRangeType, (0, min(n, limit)))
            err, s = AX.AXUIElementCopyParameterizedAttributeValue(el, "AXStringForRange", rng, None)
            if err == 0 and isinstance(s, str) and s.strip():
                return s.strip()[:limit]
        if a.get("AXRole") in ("AXWebArea", "AXWindow", "AXApplication", "AXScrollArea", "AXGroup"):
            return ""                                        # the page or window itself: its title is not what is in a box
        return (_text(a.get("AXTitle")) or _text(a.get("AXDescription")))[:limit]
    except Exception:
        return ""

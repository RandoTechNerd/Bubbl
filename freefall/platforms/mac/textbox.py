"""The words behind a window and the text box with the keyboard, on macOS, through Accessibility (AXUIElement).

    page(hwnd, limit)       (address, text) of the web page or document a window shows, the part below the fold included.
    folder_of(hwnd)         the folder a Finder window is showing, or None.
    MacBox                  the focused text box: its words, where the cursor is, and selecting a stretch of it by character.
                            It answers as edits.Box does on Windows, so the editing commands are the same code on both.

Accessibility counts characters in UTF-16 units; Python counts code points. MacBox turns one into the other, so an emoji
before the cursor never puts a selection one character out. Password boxes are never read.
"""
import os
import time
import urllib.parse

import ApplicationServices as AX

from platforms.mac import ax as _ax
from platforms.mac import windows as _w

EDITABLE = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"}
BLOCKS = {"AXHeading", "AXParagraph", "AXListItem", "AXRow", "AXGroup", "AXList", "AXTable", "AXArticle"}


def _u16(text):
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _chars(text, units):
    """How many of text's characters the first `units` UTF-16 units are."""
    n = 0
    for i, ch in enumerate(text):
        if n >= units:
            return i
        n += 2 if ord(ch) > 0xFFFF else 1
    return len(text)


def _range(el, name):
    v = _w._attr(el, name)
    if v is None:
        return None
    ok, r = AX.AXValueGetValue(v, AX.kAXValueCFRangeType, None)
    if not ok:
        return None
    try:
        return int(r.location), int(r.length)
    except AttributeError:
        return int(r[0]), int(r[1])


def _secret(a):
    return a.get("AXRole") == "AXSecureTextField" or a.get("AXSubrole") == "AXSecureTextField" or _ax._masked(a.get("AXValue"))


def _whole(el, a, limit=400000):
    """Everything in a text element: its value, or (rich editors) its whole range asked for as a string."""
    v = a.get("AXValue")
    if isinstance(v, str) and v:
        return v[:limit]
    n = _w._attr(el, "AXNumberOfCharacters")
    if isinstance(n, int) and n > 0:
        rng = AX.AXValueCreate(AX.kAXValueCFRangeType, (0, min(n, limit)))
        err, s = AX.AXUIElementCopyParameterizedAttributeValue(el, "AXStringForRange", rng, None)
        if err == 0 and isinstance(s, str):
            return s
    return v if isinstance(v, str) else ""


class MacBox:
    def __init__(self, el):
        self.el = el
        self.tp = el                                   # edits.py asks "can text be selected here?" by this being there

    @classmethod
    def focused(cls):
        el = _ax._focused()
        a = _ax._many(el) if el is not None else None
        if not a or _secret(a) or a.get("AXRole") not in EDITABLE:
            return None
        err, can = AX.AXUIElementIsAttributeSettable(el, "AXValue", None)
        err2, sel = AX.AXUIElementIsAttributeSettable(el, "AXSelectedTextRange", None)
        if not (err == 0 and can) and not (err2 == 0 and sel):
            return None                                # a page's own text, a label
        return cls(el)

    def text(self):
        a = _ax._many(self.el) or {}
        return "" if _secret(a) else _whole(self.el, a)

    def caret(self):
        r = _range(self.el, "AXSelectedTextRange")
        return None if r is None else _chars(self.text(), r[0])

    def selected(self):
        r = _range(self.el, "AXSelectedTextRange")
        if r is None or r[1] <= 0:
            return ""
        s = _w._attr(self.el, "AXSelectedText")
        if isinstance(s, str) and s:
            return s
        t = self.text(); a = _chars(t, r[0])
        return t[a:_chars(t, r[0] + r[1])]

    def select(self, a, b):
        """Select characters a..b of text(). True when the selection read back is exactly those characters."""
        t = self.text(); a, b = max(0, a), min(len(t), b); want = t[a:b]
        rng = AX.AXValueCreate(AX.kAXValueCFRangeType, (_u16(t[:a]), _u16(want)))
        if AX.AXUIElementSetAttributeValue(self.el, "AXSelectedTextRange", rng) != 0:
            return False
        for _ in range(8):
            if a == b:
                r = _range(self.el, "AXSelectedTextRange")
                if r and r[0] == _u16(t[:a]) and r[1] == 0:
                    return True
            elif self.selected() == want:
                return True
            time.sleep(0.03)                           # some apps move the selection a moment after being asked
        return False

    def rect(self, a, b):
        """Where characters a..b are on the screen, or None."""
        t = self.text(); rng = AX.AXValueCreate(AX.kAXValueCFRangeType, (_u16(t[:a]), max(1, _u16(t[a:b]))))
        err, v = AX.AXUIElementCopyParameterizedAttributeValue(self.el, "AXBoundsForRange", rng, None)
        if err != 0 or v is None:
            return None
        ok, r = AX.AXValueGetValue(v, AX.kAXValueCGRectType, None)
        if not ok or r.size.width <= 0 or r.size.height <= 0:
            return None
        l, tp = int(round(r.origin.x)), int(round(r.origin.y))
        return l, tp, l + int(round(r.size.width)), tp + int(round(r.size.height))


def _find(root, want, most=1, visits=2500, seconds=1.5):
    """Up to `most` elements for which want(attributes) is true, nearest the window first."""
    out, queue, n, end = [], [root], 0, time.monotonic() + seconds
    while queue and n < visits and len(out) < most and time.monotonic() < end:
        el = queue.pop(0); n += 1
        a = _ax._many(el)
        if not a:
            continue
        if want(a):
            out.append((el, a)); continue
        queue.extend(a.get("AXChildren") or [])
    return out


def window_box(hwnd):
    """The main text box of a window, focused or not: the one with the most words in it."""
    win = _w.ax_window(hwnd)
    if win is None:
        return None
    best = None
    for el, a in _find(win, lambda a: a.get("AXRole") in ("AXTextArea", "AXTextField") and not _secret(a), most=8):
        n = len(_whole(el, a, 20000))
        if best is None or n > best[0]:
            best = (n, el)
    return MacBox(best[1]) if best else None


def _page_text(root, limit, seconds=4.0, visits=12000):
    """Every word under a web page's element, in order, a line for each block."""
    out, size, n, end = [], 0, 0, time.monotonic() + seconds
    stack = [(root, False)]
    while stack and size < limit and n < visits and time.monotonic() < end:
        el, shut = stack.pop()
        if shut:
            if out and out[-1] != "\n": out.append("\n")
            continue
        n += 1
        a = _ax._many(el)
        if not a or _secret(a):
            continue
        role = a.get("AXRole")
        if role == "AXStaticText":
            t = _ax._words(a)
            if t: out.append(t + " "); size += len(t) + 1
            continue
        if role in EDITABLE:
            t = _whole(el, a, 20000).strip()
            if t: out.append(t + "\n"); size += len(t) + 1
            continue
        kids = a.get("AXChildren") or []
        if role in BLOCKS and kids:
            stack.append((el, True))
        stack.extend((k, False) for k in reversed(list(kids)))
    return "".join(out)[:limit]


def _web_area(hwnd):
    win = _w.ax_window(hwnd)
    if win is None:
        return None
    _ax._wake(hwnd)
    got = _find(win, lambda a: a.get("AXRole") == "AXWebArea", most=3)
    return got[0][0] if got else None


def page(hwnd, limit=200000):
    el = _web_area(hwnd)
    if el is not None:
        url = _w._attr(el, "AXURL"); where = str(url.absoluteString() if hasattr(url, "absoluteString") else url or "")
        return where, (_page_text(el, limit) if limit > 1 else "")
    doc = _w._attr(_w.ax_window(hwnd), "AXDocument")            # TextEdit, Preview, Word: the file it has open
    where = str(doc or "")
    box = window_box(hwnd) if limit > 1 else None
    return (where if where.startswith("file:") else ""), (box.text()[:limit] if box else "")


def folder_of(hwnd):
    """The folder a Finder window is showing (finder.py), or None."""
    from platforms.mac import finder
    return finder.folder_of(hwnd) if finder.is_finder(hwnd) else None


def show_text(hwnd, words):
    """Scroll a page so the smallest piece of text with these words is in view. (found, its rectangle or None)."""
    root = _web_area(hwnd) or _w.ax_window(hwnd)
    if root is None:
        return False, None
    want = " ".join(words.lower().split()); best = None
    for el, a in _find(root, lambda a: a.get("AXRole") == "AXStaticText" and want in " ".join(_ax._words(a).lower().split()), most=12, visits=12000, seconds=5.0):
        n = len(_ax._words(a))
        if best is None or n < best[0]:
            best = (n, el)
    if best is None:
        return False, None
    AX.AXUIElementPerformAction(best[1], "AXScrollToVisible"); time.sleep(0.35)
    return True, _ax._rect(_ax._many(best[1]) or {})

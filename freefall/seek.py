"""Scrolling to something: fast while it isn't on the page yet, checking the page as it goes, then slower, stopping with
the target in the middle of the window. "Find the comment by Lisa", "find the text that says drainage hole".

The page's own text (Windows' accessibility text of the browser document) is searched each step, so nothing is guessed
from pictures. Pages that load more as you go (YouTube comments) are scrolled until the words turn up.
"""
import ctypes
import re
import time

import hands
import screen
from platforms import P

FIND_TEXT = re.compile(r"^(?:(?:ok|okay|please|now|can you|could you)[,]?\s+)*(?:find|scroll to|go to|jump to|show me|take me to|search (?:the page )?for)"
                       r"(?: the)? (?:text|words?|part|line|sentence|bit|spot|place)(?: that| which)? (?:says?|reads?|with|mentioning|about)[:,]?\s+(?P<q>.+)$", re.I)


def _doc(hwnd):
    """The browser page's document element and its text pattern."""
    from comtypes.gen import UIAutomationClient as UIA
    uia = screen._client(); root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
    docs = root.FindAll(UIA.TreeScope_Descendants, uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_DocumentControlTypeId))
    best = None
    for i in range(docs.Length):
        d = docs.GetElement(i)
        try:
            r = d.CurrentBoundingRectangle; area = (r.right - r.left) * (r.bottom - r.top)
            tp = d.GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern)
            if best is None or area > best[0]:
                best = (area, d, tp, (r.left, r.top, r.right, r.bottom))
        except Exception:
            continue
    return best[1:] if best else (None, None, None)


def _find(tp, q):
    """The first place the words are, as a text range, or None. Tries the whole phrase, then its first few words."""
    words = q.split()
    for n in (len(words), 6, 4, 3):
        if n > len(words) or n < 2 and len(words) > 1:
            continue
        try:
            r = tp.DocumentRange.FindText(" ".join(words[:n]), False, True)
            if r:
                return r
        except Exception:
            continue
    return None


def _norm(t):
    return re.sub(r"\s+", " ", (t or "").lower()).strip()


def _find_el(doc, q):
    """The smallest element on the page (text, link, paragraph) whose name has the words in it: (left, top, right, bottom) or None.
    Chrome gives every element its real place on the page, above or below the window too."""
    from comtypes.gen import UIAutomationClient as UIA
    uia = screen._client(); want = _norm(q)
    found = doc.FindAll(UIA.TreeScope_Descendants, uia.CreateOrCondition(
        uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_TextControlTypeId),
        uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_HyperlinkControlTypeId)))
    best = None
    for i in range(found.Length):
        e = found.GetElement(i)
        try:
            n = _norm(e.CurrentName)
            if want and want in n:
                r = e.CurrentBoundingRectangle
                if r.bottom - r.top > 2 and (best is None or len(n) < best[0]):
                    best = (len(n), (r.left, r.top, r.right, r.bottom))
        except Exception:
            continue
    return best[1] if best else None


def _percent(doc):
    try:
        from comtypes.gen import UIAutomationClient as UIA
        sp = doc.GetCurrentPattern(UIA.UIA_ScrollPatternId).QueryInterface(UIA.IUIAutomationScrollPattern)
        return float(sp.CurrentVerticalScrollPercent)
    except Exception:
        return -1.0


def seek(hwnd, q, stopped=lambda: False, limit=45.0):
    """Scroll until the words q are in the middle of the window: big wheel steps while they are far or not on the page yet,
    smaller ones as they come close. (found, seconds, note)."""
    t0 = time.monotonic()
    if P.name == "mac":
        from platforms.mac import textbox
        while not stopped() and time.monotonic() - t0 < min(limit, 20.0):
            found, _ = textbox.show_text(hwnd, q)
            if found:
                return True, time.monotonic() - t0, ""
            hands.over(hwnd, lambda: hands.wheel(-1440)); time.sleep(0.4)       # a page that loads more as you go (comments)
        return False, time.monotonic() - t0, "Stopped." if stopped() else "I couldn't find that on this page."
    doc, tp, rect = _doc(hwnd)
    if doc is None:
        return False, 0.0, "I can't read this page."
    l, t, r, b = rect; mid = (t + b) // 2; tol = max(40, (b - t) // 12)
    hands.glide_to((l + r) // 2, (t + b) // 2 + (b - t) // 6, 0.12)        # the wheel scrolls what is under the pointer
    px_per_unit = 100 / 120.0; stuck = 0; last_pct = None
    while time.monotonic() - t0 < limit:
        if stopped():
            return False, time.monotonic() - t0, "Stopped."
        box = _find_el(doc, q)
        if box:
            dy = (box[1] + box[3]) // 2 - mid
            if abs(dy) <= tol:
                return True, time.monotonic() - t0, ""
            units = -dy / px_per_unit
            units = max(-2400, min(2400, units * (1.0 if abs(dy) > 600 else 0.85)))
            hands.wheel(int(units)); time.sleep(0.12 if abs(dy) > 600 else 0.22)
            box2 = _find_el(doc, q)
            if box2:
                moved = abs((box[1] - box2[1]))
                if moved > 10 and abs(units) > 30:
                    px_per_unit = max(0.2, min(3.0, moved / abs(units)))            # learn how far one unit moves this page
            continue
        pct = _percent(doc)
        stuck = stuck + 1 if pct >= 0 and pct == last_pct else 0
        last_pct = pct
        if stuck >= 6 or pct >= 99.9 and stuck >= 2:
            return False, time.monotonic() - t0, "I got to the end of the page without finding it."
        hands.wheel(-1440); time.sleep(0.2)                                   # not here yet (or not loaded): on, fast
    return False, time.monotonic() - t0, "It took too long to find."

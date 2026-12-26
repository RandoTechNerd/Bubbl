"""Browser tabs by voice, in basic mode (no AI, no debugging port): read through Windows accessibility, the same way
any screen reader does. Chrome and Edge (and Firefox where its tab strip reads): each tab is a "tab" with its title,
and each has its own Close button inside it. The selected tab is the one the window title names.

"close the YouTube tab", "close tab 3", "close the last tab", "switch to Gmail", "go to tab 2", "close the other tabs",
"close tabs to the right", "which tabs do I have". (2026-12-20)
"""
import re

_TAB = r"(?:tab|tabs)"
_POS = r"(?P<pos>first|second|third|fourth|fifth|sixth|seventh|eighth|last|\d{1,2}(?:st|nd|rd|th)?)"
_WORDPOS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "last": -1}

CLOSE_POS = re.compile(r"^(?:please )?(?:close|shut|kill) (?:the )?(?:" + _POS + r" " + _TAB + r"|" + _TAB + r" (?:number )?(?P<n>\d{1,2}))$", re.I)
CLOSE_OTHERS = re.compile(r"^(?:please )?(?:close|shut|kill) (?:all )?(?:the |my )?other " + _TAB + r"(?: but this one)?$|^(?:close|shut) (?:all )?(?:the )?" + _TAB + r" except (?:this|the current) one$", re.I)
CLOSE_RIGHT = re.compile(r"^(?:please )?(?:close|shut|kill) (?:all )?(?:the )?" + _TAB + r" (?:to|on) the right$", re.I)
CLOSE_NAMED = re.compile(r"^(?:please )?(?:close|shut|kill|get rid of) (?:the |my |that )?(?P<what>.+?)(?: " + _TAB + r")?$", re.I)
SWITCH_POS = re.compile(r"^(?:please )?(?:go|switch|jump|move) to (?:the )?(?:" + _POS + r" " + _TAB + r"|" + _TAB + r" (?:number )?(?P<n>\d{1,2}))$", re.I)
SWITCH_NAMED = re.compile(r"^(?:please )?(?:go|switch|jump|move|flip) (?:back )?(?:to|over to) (?:the |my )?(?P<what>.+?)(?P<tab> " + _TAB + r")?$|^(?:show|open|bring up) (?:the |my )?(?P<what2>.+?) " + _TAB + r"$", re.I)
LIST = re.compile(r"^(?:which|what) tabs (?:do i have|are open|have i got)(?: open)?$|^(?:list|read|name|show me) (?:all )?(?:my |the )?(?:open )?" + _TAB + r"$|^how many tabs (?:do i have|are open)(?: open)?$", re.I)
NOT_A_TAB = {"this", "this one", "current", "the current one", "it", "that", "window", "this window", "the window", "tab", "browser", "chrome", "edge", "firefox"}
OFF_LIMITS = re.compile(r"^(?:settings|who's using chrome\??|chrome://|edge://|about:|manage your google account|sign in)", re.I)
SUFFIX = re.compile(r"\s*[-–—]\s*(?:Google Chrome|Microsoft​? Edge|Mozilla Firefox|Brave|Opera|Vivaldi|Safari)\s*$", re.I)


def position(m):
    """1-based position from a CLOSE_POS / SWITCH_POS match, or -1 for "last"."""
    if m.group("n"):
        return int(m.group("n"))
    p = m.group("pos").lower()
    return _WORDPOS[p] if p in _WORDPOS else int(re.sub(r"\D", "", p))


def strip_of(elements, window_rect=None):
    """The tabs, left to right: [{"tab": element, "close": its own Close button or None, "title": str}]."""
    tabs = [e for e in elements if (e.get("role") or "").lower() in ("tab", "tab item", "tabitem") and (e.get("name") or "").strip()]
    if not tabs:
        return []
    top = min(e["rect"][1] for e in tabs)
    tabs = sorted((e for e in tabs if e["rect"][1] - top < 30), key=lambda e: e["rect"][0])         # the one strip along the top
    closes = [e for e in elements if (e.get("role") or "").lower() == "button" and (e.get("name") or "").strip().lower() in ("close", "close tab")]
    out = []
    for t in tabs:
        l, tp, r, b = t["rect"]
        mine = next((c for c in closes if l <= (c["rect"][0] + c["rect"][2]) / 2 <= r and tp <= (c["rect"][1] + c["rect"][3]) / 2 <= b), None)
        out.append({"tab": t, "close": mine, "title": re.sub(r"\s+", " ", t["name"]).strip()})
    return out


def selected(strip, window_title):
    """Index of the tab the window title names (the selected one), or None."""
    name = SUFFIX.sub("", (window_title or "").replace("​", "")).strip()
    hits = [i for i, t in enumerate(strip) if t["title"] == name]
    return hits[0] if len(hits) == 1 else (hits[0] if hits else None)


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def matches(strip, what):
    """Tabs whose title is this name, loosely: case, spaces and punctuation do not count, and a whole word of the title is
    enough ("YouTube" for "Lofi beats - YouTube"). Best matches only; [] if none."""
    w = _norm(what)
    if not w or what.strip().lower() in NOT_A_TAB or len(w) < 3 and not any(_norm(t["title"]) == w for t in strip):
        return []
    exact = [i for i, t in enumerate(strip) if _norm(t["title"]) == w]
    if exact:
        return exact
    words = [i for i, t in enumerate(strip) if re.search(r"(?:^|[^a-z0-9])" + re.escape(what.strip().lower()) + r"(?:$|[^a-z0-9])", t["title"].lower())]
    if words:
        return words
    joined = [i for i, t in enumerate(strip) if w in _norm(t["title"])]
    return joined

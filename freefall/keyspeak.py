"""Keys said aloud, and everyday actions said in plain words, turned into key presses and mouse moves by rules (no AI).

Keys:  "press alt F4", "control shift T", "windows D", "win shift left", "hit function twelve", "press control shift alpha".
       A key name alone needs "press" (or hit, push, tap); with a modifier first it doesn't ("control L"). Every word has to
       be a key, so "control yourself" and "windows are dirty" are not keys.
Words: the 30 actions of window and app, mouse and browser ("close this window", "bring back that tab", "put this on the
       other monitor", "park the mouse"), each with the key it stands for. Ctrl+H depends on the app: History in a browser,
       Replace in an editor.
"""
import re

MODS = {"control": "ctrl", "ctrl": "ctrl", "controls": "ctrl", "ctl": "ctrl", "alt": "alt", "alternate": "alt", "option": "alt",
        "shift": "shift", "windows": "win", "window": "win", "win": "win", "start": "win", "super": "win", "windows key": "win"}
NATO = {"alpha": "a", "alfa": "a", "bravo": "b", "charlie": "c", "delta": "d", "echo": "e", "foxtrot": "f", "golf": "g", "hotel": "h", "india": "i",
        "juliet": "j", "juliett": "j", "kilo": "k", "lima": "l", "mike": "m", "november": "n", "oscar": "o", "papa": "p", "quebec": "q", "romeo": "r",
        "sierra": "s", "tango": "t", "uniform": "u", "victor": "v", "whiskey": "w", "xray": "x", "x-ray": "x", "yankee": "y", "zulu": "z",
        "bee": "b", "cee": "c", "see": "c", "dee": "d", "gee": "g", "jay": "j", "kay": "k", "el": "l", "em": "m", "en": "n", "pee": "p", "cue": "q",
        "queue": "q", "are": "r", "ess": "s", "tee": "t", "tea": "t", "you": "u", "vee": "v", "double you": "w", "ex": "x", "why": "y", "zed": "z", "zee": "z"}
NUMS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "for": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ten": "10", "eleven": "11", "twelve": "12"}
NAMED = {"enter": "enter", "return": "enter", "tab": "tab", "escape": "escape", "esc": "escape", "space": "space", "spacebar": "space", "space bar": "space",
         "backspace": "backspace", "back space": "backspace", "delete": "delete", "del": "delete", "insert": "insert", "home": "home", "end": "end",
         "page up": "pageup", "pageup": "pageup", "page down": "pagedown", "pagedown": "pagedown", "up": "up", "down": "down", "left": "left", "right": "right",
         "up arrow": "up", "down arrow": "down", "left arrow": "left", "right arrow": "right", "arrow up": "up", "arrow down": "down", "arrow left": "left",
         "arrow right": "right", "plus": "plus", "minus": "minus", "dash": "minus", "equals": "plus", "comma": "comma", "period": "period", "dot": "period",
         "slash": "slash", "forward slash": "slash", "print screen": "printscreen", "prt sc": "printscreen"}
VERB = r"(?:press|hit|push|tap|type|do|use|send|press down|hold)"


def _key_token(words, i):
    """(key name, words used) for the key starting at words[i], or (None, 0)."""
    two = " ".join(words[i:i + 2]); three = " ".join(words[i:i + 3])
    for span, text in ((3, three), (2, two)):
        if text in NAMED: return NAMED[text], span
        if text in MODS: return "mod:" + MODS[text], span
        m = re.fullmatch(r"(?:f|function|function key|eff) ?(\d{1,2}|" + "|".join(NUMS) + ")", text)
        if m:
            n = m.group(1); n = NUMS.get(n, n)
            if 1 <= int(n) <= 12: return f"f{int(n)}", span
        if text in NATO: return NATO[text], span
        m = re.fullmatch(r"(?:the )?letter ([a-z])", text)
        if m: return m.group(1), span
        m = re.fullmatch(r"(?:the )?number (\d|" + "|".join(k for k in NUMS if len(NUMS[k]) == 1) + ")", text)
        if m: return NUMS.get(m.group(1), m.group(1)), span
    w = words[i]
    if w in NAMED: return NAMED[w], 1
    if w in MODS: return "mod:" + MODS[w], 1
    m = re.fullmatch(r"f(\d{1,2})", w)
    if m and 1 <= int(m.group(1)) <= 12: return w, 1
    if w in NATO: return NATO[w], 1
    if re.fullmatch(r"[a-z0-9]", w): return w, 1
    if w in NUMS and len(NUMS[w]) == 1: return NUMS[w], 1
    return None, 0


TIMES = re.compile(r"\s+(?:(?P<n>\d+|two|three|four|five|six|seven|eight|nine|ten) times|(?P<w>once|twice|three times))$")


def spoken_keys(text):
    """(combo, times): 'press enter twice' -> ('enter', 2); None when the words are not all keys."""
    t = text.lower().strip(" .!?"); n = 1
    m = TIMES.search(t)
    if m:
        v = m.group("n") or m.group("w")
        n = {"once": 1, "twice": 2, "three times": 3}.get(v) or int(NUMS.get(v, v)); t = t[:m.start()]
    c = spoken_combo(t) or (spoken_combo("press " + t) if m else None)      # "backspace three times": the count says it's a key
    return (c, max(1, min(30, n))) if c else None


def spoken_combo(text):
    """'press alt F4' -> 'alt+f4'; 'control shift T' -> 'ctrl+shift+t'; None when the words are not all keys."""
    t = text.lower().strip(" .!?")
    t = re.sub(r"^(?:(?:ok|okay|please|now|bubbl|bubble|can you|could you|just)[,]?\s+)*", "", t)
    m = re.match(VERB + r"\s+(?:the\s+)?(.+?)(?:\s+(?:key|keys|button|combo|shortcut))?$", t)
    said_verb = bool(m)
    body = m.group(1) if m else t
    body = re.sub(r"(?<=[a-z0-9])\s*\+\s*", " ", body).replace("-", " ")
    body = re.sub(r"\b(?:and|then|the|key|keys)\b", " ", body)
    words = [w for w in re.split(r"[\s,]+", body) if w]
    if not words or len(words) > 6:
        return None
    mods, keys, i = [], [], 0
    while i < len(words):
        k, n = _key_token(words, i)
        if not k:
            return None
        if k.startswith("mod:"):
            if keys:
                return None                                   # a modifier after the key: not a combo said in order
            if k[4:] not in mods: mods.append(k[4:])
        else:
            keys.append(k)
        i += n
    if len(keys) > 1 and keys[-2] == "plus" and mods:          # "control plus T": the plus joins, it isn't a key
        keys.pop(-2)
    if not keys and len(mods) == 1 and said_verb:
        return mods[0]                                         # "press the windows key", "press control"
    if len(keys) != 1:
        return None
    if not said_verb and not mods:
        return None                                           # "home", "end", "escape" alone are words people say: they need press
    if not said_verb and len(words) == 1:
        return None
    order = [x for x in ("ctrl", "win", "alt", "shift") if x in mods]
    if "win" in mods and "ctrl" in mods:
        order = ["win", "ctrl"] + [x for x in ("alt", "shift") if x in mods]
    return "+".join(order + keys)


# ---------------------------------------------------------------- the 30 actions in plain words
_L = r"^(?:(?:ok|okay|please|now|and|then|can you|could you|will you|would you|just|go ahead and)[,]?\s+)*"
_THIS = r"(?:this|the|that|my|the current|current)?\s?"
WORDS = [
    # window and app
    (r"(?:close|quit|exit|shut) " + _THIS + r"(?:window|app|application|program)|close it(?: down)?|quit (?:this|it)", "alt+f4", None),
    (r"(?:switch|go|move)(?: over)? to (?:the )?(?:next|other) window|next window|(?:press )?alt tab", "alt+tab", None),
    (r"(?:go )?back to (?:the )?(?:previous|last|other) window", "alt+tab", None),
    (r"(?:put|move|send|throw|drag) " + _THIS + r"(?:window |app )?(?:on|onto|to|over to) (?:the )?(?:other|second|next|right(?:-hand)?) (?:monitor|screen|display)", "win+shift+right", None),
    (r"(?:put|move|send|throw|drag) " + _THIS + r"(?:window |app )?(?:on|onto|to|over to) (?:the )?left(?:-hand)? (?:monitor|screen|display)", "win+shift+left", None),
    (r"(?:open|show|bring up|start) (?:the )?task manager", "ctrl+shift+escape", None),
    (r"(?:go to |switch to |move to )?(?:the )?next (?:virtual )?desktop|(?:switch|go|move) to the (?:virtual )?desktop on the right|desktop (?:to the )?right", "win+ctrl+right", None),
    (r"(?:go to |switch to |move to )?(?:the )?previous (?:virtual )?desktop|(?:switch|go|move) to the (?:virtual )?desktop on the left|desktop (?:to the )?left", "win+ctrl+left", None),
    (r"(?:make|add|create|open) (?:a )?new (?:virtual )?desktop", "win+ctrl+d", None),
    # browser
    (r"(?:bring back|reopen|re-open|restore|open again|undo close|get back) (?:that|the|my)? ?(?:last |closed )?tab(?: (?:i|that i|you) (?:just )?closed)?|reopen (?:the )?last (?:closed )?tab(?: i closed)?|(?:open|bring back) (?:the )?(?:last )?(?:tab|page) i (?:just )?closed", "ctrl+shift+t", "browser"),
    (r"(?:go to|switch to|open|show) (?:the )?(?P<ord>first|second|third|fourth|fifth|sixth|seventh|eighth) tab|(?:go to |switch to )?tab (?:number )?(?P<num>[1-8]|one|two|three|four|five|six|seven|eight)", "ctrl+{n}", "browser"),
    (r"(?:go to|switch to) (?:the )?(?:last|rightmost|final) tab", "ctrl+9", "browser"),
    (r"(?:go to|click|click in|focus|select|jump to)(?: on)? (?:the )?(?:address|url|search|location) bar", "ctrl+l", "browser"),
    (r"(?:hard|force|full) (?:reload|refresh)(?: (?:the |this )?page)?|(?:reload|refresh) (?:the |this )?page (?:without|and skip|ignoring) (?:the )?cache", "ctrl+shift+r", "browser"),
    (r"bookmark (?:this|the|that)(?: page| site| tab)?|(?:add|save) (?:this|the) (?:page |site )?(?:to|as a) (?:my )?bookmarks?", "ctrl+d", "browser"),
    (r"(?:show|open|see|view)(?: me)? (?:my |the )?(?:browser |browsing )?history", "ctrl+h", "browser"),
    (r"(?:show|open|see|view)(?: me)? (?:my |the )?downloads(?: page| list)?", "ctrl+j", "browser"),
    (r"go forward(?: a page)?|forward a page", "alt+right", "browser"),
    # editors
    (r"(?:open |show )?(?:find and replace|replace(?: dialog| box| window)?)|open replace", "ctrl+h", "editor"),
]
WORDS = [(re.compile(_L + r"(?:" + rx + r")$", re.I), combo, where) for rx, combo, where in WORDS]
ORDN = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "one": 1, "two": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "seven": 7, "eight": 8}

MOUSE = re.compile(_L + r"(?P<how>(?:left |single )?click|double[- ]?click|right[- ]?click|middle[- ]?click|hover)(?: (?:on|over|at|in))?(?: (?P<what>.+?))?$", re.I)
PARK = re.compile(_L + r"(?:park|hide|move|get|put|tuck)(?: the| my)? (?:mouse|cursor|pointer)(?: (?:away|aside|out of the way|in the corner|out of sight))?$"
                  r"|^(?:move|get) (?:the |my )?(?:mouse|cursor|pointer) out of (?:the|my) way$", re.I)
CENTRE = re.compile(_L + r"(?:center|centre|middle)(?: the| my)? (?:mouse|cursor|pointer)$|^(?:move|put) (?:the |my )?(?:mouse|cursor|pointer) (?:to|in) the (?:middle|center|centre)(?: of the screen)?$", re.I)
HSCROLL = re.compile(_L + r"scroll(?: (?:to )?(?:the )?)?(?P<d>left|right)(?: a (?:bit|little))?$", re.I)
FORCE = re.compile(_L + r"(?:force (?:quit|close|stop)|kill|end task(?: on| for)?) (?P<what>this|it|that|(?:the )?(?:app|window|program)|.+?)(?: app| program| window)?$", re.I)
HERE = re.compile(r"^(?:here|there|it|this|that|that spot|where the (?:mouse|cursor|pointer) is|right here)?$", re.I)


def words_action(plain, browser, editor):
    """The key for an action said in words, in this kind of window: (combo, label) or None."""
    p = plain.strip(" .!?")
    for rx, combo, where in WORDS:
        m = rx.match(p)
        if not m:
            continue
        if where == "browser" and not browser or where == "editor" and (browser or not editor):
            continue
        if "{n}" in combo:
            n = m.group("ord") or m.group("num")
            combo = combo.replace("{n}", str(ORDN.get(n.lower(), n) if not n.isdigit() else n))
        return combo
    return None


DRAG = re.compile(_L + r"(?:drag|drop|pull) (?P<a>.+?) (?:onto|on to|into|in to|over to|over onto|to|on|in) (?P<b>.+?)(?: please)?$"
                  r"|" + _L + r"(?:move|put) (?P<a2>(?:the |that |this |my )?(?:[\w .-]+ )?(?:file|video|clip|picture|photo|image|song|track|folder))"
                  r" (?:onto|on to|into|in to|over to|to|on|in) (?P<b2>(?:the |my |that )?(?:[\w .-]+ )?(?:folder|timeline|time line|track|desktop))(?: please)?$", re.I)
SPOTS = re.compile(r"^(?:the )?(?:left|right|top|bottom|upper|lower|middle|centre|center|other (?:monitor|screen|display))\b", re.I)
THATS = {"video": ("video", "clip", "mp4", "movie"), "clip": ("video", "clip", "mp4"), "picture": ("image", "photo", "jpg", "png"), "photo": ("image", "photo", "jpg", "png"),
         "song": ("audio", "mp3", "music"), "file": ("",)}


def uia_all(hwnd):
    """Every element of the window with its name, automation id and rectangle (unnamed panes too)."""
    import ctypes, screen
    from platforms import P
    if P.name != "win":                              # the Windows numbers drag_source and drop_point tell kinds apart by
        kinds = {"listitem": 50007, "dataitem": 50007, "treeitem": 50024, "button": 50000, "link": 50005, "group": 50026, "text": 50020, "edit": 50004}
        return [{"name": e["name"], "aid": "", "type": kinds.get(e["role"], 50033), "rect": tuple(e["rect"])} for e in screen.read(hwnd, rich=True) if e.get("name")]
    from comtypes.gen import UIAutomationClient as UIA
    uia = screen._client(); root = uia.ElementFromHandle(ctypes.c_void_p(hwnd))
    f = root.FindAll(UIA.TreeScope_Descendants, uia.CreateTrueCondition()); out = []
    for i in range(f.Length):
        e = f.GetElement(i)
        try:
            r = e.CurrentBoundingRectangle
            if r.right - r.left > 2 and r.bottom - r.top > 2:
                out.append({"name": (e.CurrentName or "").strip(), "aid": (e.CurrentAutomationId or ""), "type": e.CurrentControlType, "rect": (r.left, r.top, r.right, r.bottom)})
        except Exception:
            continue
    return out


def drag_source(els, said):
    """The thing to pick up: "that video" -> the media item whose name says video (not one already on a timeline)."""
    s = re.sub(r"^(?:the|that|this|my|a)\s+", "", said.lower().strip())
    kinds = THATS.get(s)
    pool = [e for e in els if e["name"] and not re.search(r"timeline|playhead|button$|add to timeline", e["name"], re.I) and e["type"] in (50007, 50026, 50005, 50000, 50029)]
    if kinds:
        hits = [e for e in pool if any(k and k in e["name"].lower() for k in kinds) or (kinds == ("",) and re.search(r"\.\w{2,4}\b", e["name"]))]
        hits = [e for e in hits if e["type"] == 50007] or hits                      # a list item: the thing itself, not a part of it
        return hits[0] if hits else None
    words = [w for w in re.findall(r"[a-z0-9]+", s) if w not in ("file", "folder", "the")]
    best = None
    for e in pool:
        n = e["name"].lower(); score = sum(w in n for w in words) / max(1, len(words))
        if score >= 0.6 and (best is None or score > best[0] or score == best[0] and e["type"] == 50007):
            best = (score, e)
    return best[1] if best else None


def drop_point(els, said):
    """Where to let go: "the timeline" -> just after the last thing on its track; a folder -> on the folder."""
    s = re.sub(r"^(?:the|that|this|my|a)\s+", "", said.lower().strip())
    if re.search(r"time ?line|track", s):
        panes = [e for e in els if re.search(r"timeline", e["name"] + " " + e["aid"], re.I)]
        if not panes:
            return None, None
        objs = [e for e in panes if re.search(r"timeline object", e["name"], re.I)]
        area = max(panes, key=lambda e: (e["rect"][2] - e["rect"][0]) * (e["rect"][3] - e["rect"][1]))
        if objs:
            last = max(objs, key=lambda e: e["rect"][2]); l, t, r, b = last["rect"]
            return (min(r + 140, area["rect"][2] - 40), (t + b) // 2), len(objs)
        l, t, r, b = area["rect"]
        return (l + 200, (t + b) // 2), 0
    words = [w for w in re.findall(r"[a-z0-9]+", s) if w not in ("folder", "the")]
    for e in els:
        if e["name"] and e["type"] in (50007, 50024, 50026) and all(w in e["name"].lower() for w in words):
            l, t, r, b = e["rect"]; return ((l + r) // 2, (t + b) // 2), None
    for e in els:                     # not a file or folder: anything called exactly that (a panel, a drop zone, a button)
        if e["name"] and e["name"].strip().lower() == s and e["rect"][2] > e["rect"][0]:
            l, t, r, b = e["rect"]; return ((l + r) // 2, (t + b) // 2), None
    return None, None


# ---------------------------------------------------------------- symbols said aloud, for typing
SYMBOLS = [(r"hash ?tag(?: sign| symbol)?|(?:hash|pound|number) (?:sign|symbol)", "#", "next"), (r"dollar (?:sign|symbol)", "$", "next"),
           (r"percent (?:sign|symbol)", "%", "prev"), (r"ampersand|and sign", "&", ""), (r"asterisk|star symbol", "*", ""),
           (r"under ?score", "_", "both"), (r"back ?slash", "\\", "both"), (r"forward slash", "/", "both"), (r"plus sign", "+", ""),
           (r"equals? sign", "=", ""), (r"tilde", "~", "next"), (r"caret", "^", "both"), (r"pipe (?:symbol|character)|vertical bar", "|", ""),
           (r"open (?:curly )?brace", "{", "next"), (r"close (?:curly )?brace", "}", "prev"), (r"open square bracket", "[", "next"),
           (r"close square bracket", "]", "prev"), (r"less than sign", "<", ""), (r"greater than sign", ">", ""),
           (r"em dash", "—", "both"), (r"en dash", "–", "both"), (r"open paren(?:thesis)?", "(", "next"), (r"close paren(?:thesis)?", ")", "prev")]
_SYM_RX = re.compile(r"(?:\b(?:a|an|the)\s+)?\b(" + "|".join(p for p, _, _ in SYMBOLS) + r")\b", re.I)


def symbols(text, plain_dash=False):
    """Symbol names said aloud as the symbols: "hashtag blessed" -> "#blessed", "dollar sign 5" -> "$5", "a hashtag" -> "#".
    An em dash is typed as one, unless the person asked in Settings for a plain hyphen."""
    if not text or not _SYM_RX.search(text):
        return text
    def one(m):
        word = m.group(1).lower()
        sym, glue = next((s, g) for p, s, g in SYMBOLS if re.fullmatch(p, word, re.I))
        if plain_dash and sym in ("—", "–"):
            sym = "-"
        return {"next": f" {sym}\x00", "prev": f"\x00{sym} ", "both": f"\x00{sym}\x00", "": f" {sym} "}[glue]
    out = _SYM_RX.sub(one, text)
    out = re.sub(r"\s*\x00\s*", "", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


TYPE_WORDS = [
    (r"(?:new|next) line without sending|(?:a )?soft (?:return|line break|enter)|line break without sending|shift enter", "shift+enter", None),
    (r"(?:press |hit )?backspace|delete (?:the |that )?(?:last )?(?:letter|character)|back up (?:one|a letter)", "backspace", None),
    (r"(?:go |move |tab |jump |skip )?(?:to )?(?:the )?next (?:field|box|input|blank)|tab (?:over|forward)", "tab", None),
    (r"(?:go |move |jump )?(?:back )?(?:to )?(?:the )?previous (?:field|box|input)|tab back", "shift+tab", None),
    (r"submit(?: (?:it|this|that|the form|the page))?", "enter", "risky"),
    (r"paste (?:it |that |this )?(?:as|in) plain text|paste (?:it |that )?without (?:the )?formatting|paste plain(?: text)?|plain paste", "ctrl+shift+v", None),
    (r"(?:make (?:it|that|this|them) bold|bold (?:it|that|this|them)|turn (?:on|off) bold)", "ctrl+b", None),
    (r"(?:make (?:it|that|this|them) italic|italici[sz]e (?:it|that|this|them)|italic (?:it|that|this)|turn (?:on|off) italics?)", "ctrl+i", None),
    (r"(?:underline (?:it|that|this|them)|turn (?:on|off) underline)", "ctrl+u", None),
    (r"save (?:it |this |the file )?as|(?:open )?save as(?: dialog)?", "ctrl+shift+s", None),
    (r"open (?:a|the)? ?file(?: dialog)?|(?:show )?the open dialog|open (?:a )?document", "ctrl+o", "app"),
]
TYPE_WORDS = [(re.compile(_L + r"(?:" + rx + r")$", re.I), combo, flag) for rx, combo, flag in TYPE_WORDS]
FIND_ON_PAGE = re.compile(_L + r"(?:find|search for|look for|search (?:this|the) page for)(?: the word| the words| the phrase)? [\"']?(?P<q>.+?)[\"']? (?:on|in) (?:this|the) (?:page|document|file|note|email|window)$"
                          r"|" + _L + r"find the (?:word|words|phrase) [\"']?(?P<q2>.+?)[\"']?$", re.I)
TYPE_SYMBOL = re.compile(_L + r"(?:type|insert|put in|add|enter)(?: in)? (?:an? |the )?(?P<s>" + "|".join(p for p, _, _ in SYMBOLS) + r")$", re.I)
NEGATIVE = re.compile(r"^(?:i need a new line of work|copy that,? over|roger,? copy that|save me (?:some )?time|.* new line of .*)$", re.I)


def type_action(plain):
    """(combo, flag) for a typing or formatting action said in words, or None."""
    p = plain.strip(" .!?")
    if NEGATIVE.match(p):
        return None
    for rx, combo, flag in TYPE_WORDS:
        if rx.match(p):
            return combo, flag
    return None


# ---------------------------------------------------------------- system, media, calls, calendar (round 6)
NAMED.update({"volume up": "volumeup", "volume down": "volumedown", "volume mute": "volumemute", "mute key": "volumemute",
              "play pause": "playpause", "next track": "nexttrack", "previous track": "prevtrack"})
VOL_GO = re.compile(_L + r"(?:make|have|let) (?:the |my )?(?:volume|sound|music) (?:go )?(?P<d>up|down|louder|quieter|softer)$", re.I)
VOL_NOTCH = re.compile(_L + r"turn (?:it|that|the volume|the sound|the music) (?P<d>up|down) (?:a )?(?:notch|bit|little|touch|tad|smidge)$", re.I)
VOL_READ = re.compile(_L + r"(?:what'?s|what is|tell me) the volume(?: at| set to)?$|^how loud is (?:it|the sound)(?: set)?$|^what volume (?:is it|am i at)$", re.I)
SNIP = re.compile(_L + r"(?:snip|grab part of)(?: a| part of)?(?: the)? screen(?: shot)?|(?:open |start )?(?:the )?snipping tool|screen snip|snip (?:a |part of )?(?:the )?(?:screen|bit|part)$", re.I)
RADIO = re.compile(_L + r"(?:(?:turn|switch) (?P<a>on|off) (?:the |my )?(?P<k1>wi-?fi|wifi|wireless|bluetooth)|(?:turn|switch) (?:the |my )?(?P<k2>wi-?fi|wifi|wireless|bluetooth) (?P<b>on|off)"
                   r"|(?P<c>enable|disable) (?:the |my )?(?P<k3>wi-?fi|wifi|wireless|bluetooth))$", re.I)
YT_KEYS = [(re.compile(_L + r"(?:play )?(?:the )?next video|skip (?:this|the) video|go to the next video$", re.I), "shift+n"),
           (re.compile(_L + r"(?:play )?(?:the )?(?:previous|last) video|go back a video$", re.I), "shift+p"),
           (re.compile(_L + r"speed (?:it|this|that|the video) up|play (?:it |this )?faster|faster playback|(?:increase|raise) (?:the )?(?:playback )?speed|go faster$", re.I), "shift+period"),
           (re.compile(_L + r"slow (?:it|this|that|the video) down|play (?:it |this )?slower|slower playback|(?:decrease|lower) (?:the )?(?:playback )?speed$", re.I), "shift+comma")]
AUDIO_LIST = re.compile(_L + r"(?:what are|list|show me|tell me|which are|say)(?: all)? (?:my |the )?(?:audio|sound) (?:outputs|output devices|devices|outputs and inputs)$"
                        r"|^what (?:speakers|audio devices|sound devices|headphones) (?:do i have|are there)$|^where is the sound (?:coming from|playing|going)$", re.I)
AUDIO_SET = re.compile(_L + r"(?:switch|change|move|set|put|send) (?:the )?(?:audio|sound|output|audio output|sound output)(?: output)? (?:to|over to|onto) (?P<d>.+)$"
                       r"|" + _L + r"(?:play|use) (?:the )?(?:sound|audio|music) (?:through|on|from|out of) (?P<d2>.+)$|" + _L + r"use (?P<d3>.+?) for (?:sound|audio)$", re.I)
MIC = re.compile(_L + r"(?P<v>mute|unmute) (?:my |the )?(?:mic|microphone)|^(?:turn|switch) (?:my |the )?(?:mic|microphone) (?P<o>on|off)$", re.I)
CALL = re.compile(_L + r"(?P<join>join|enter|accept|answer) (?:the |this )?(?:call|meeting|video call)(?: now)?$|" + _L + r"(?P<leave>leave|exit|end|hang up(?: on)?) (?:the |this )?(?:call|meeting)?$"
                  r"|" + _L + r"(?:(?:turn|switch) (?:my |the )?(?:camera|video|webcam) (?P<cam>on|off)|(?P<cam2>start|stop) (?:my )?(?:video|camera))$", re.I)
CALL_APPS = {"teams": {"mic": "ctrl+shift+m", "cam": "ctrl+shift+o", "leave": "ctrl+shift+h", "join": "ctrl+shift+a"},
             "zoom": {"mic": "alt+a", "cam": "alt+v", "leave": "alt+q"},
             "meet": {"mic": "ctrl+d", "cam": "ctrl+e"}}


def call_app(title):
    t = title.lower()
    if "microsoft teams" in t or t.endswith("| microsoft teams"): return "teams"
    if re.search(r"\bzoom (?:meeting|workplace)|^zoom\b", t): return "zoom"
    if t.startswith("meet - ") or "google meet" in t: return "meet"
    return ""


EVENT = re.compile(_L + r"(?:create|add|make|schedule|set up|put|book) (?:a |an )?(?:new )?(?:calendar )?(?:event|meeting|appointment|call)?(?: on my calendar| in my calendar)?\s*(?P<rest>.+)$", re.I)
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


def parse_event(rest, now=None):
    """'tomorrow at 3 pm called dentist' -> {'title': 'Dentist', 'start': datetime, 'minutes': 60}; None without a day or time."""
    import datetime as dt
    now = now or dt.datetime.now(); orig = " " + rest.strip(" .") + " "; t = orig.lower()
    m = re.search(r"\b(?:called|titled|named|for|about)\s+(?!\d)(?P<title>.+?)(?=\s+(?:on|at|tomorrow|today|next|this|from)\b|\s+for \d+|\s*$)", t)
    title = orig[m.start("title"):m.end("title")].strip() if m else ""
    day = None
    if re.search(r"\btomorrow\b", t): day = now.date() + dt.timedelta(days=1)
    elif re.search(r"\btoday\b|\btonight\b", t): day = now.date()
    else:
        m = re.search(r"\b(?:on |this |next )?(" + "|".join(_DAYS) + r")\b", t)
        if m:
            want = _DAYS.index(m.group(1)); ahead = (want - now.weekday()) % 7 or 7
            if re.search(r"\bnext " + m.group(1), t) and ahead < 7: ahead += 7 if ahead <= 0 else 0
            day = now.date() + dt.timedelta(days=ahead)
        m = re.search(r"\b(" + "|".join(_MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
        if m:
            day = dt.date(now.year, _MONTHS.index(m.group(1)) + 1, int(m.group(2)))
            if day < now.date(): day = day.replace(year=now.year + 1)
    m = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?|\b(noon|midday)\b", t)
    hour = minute = None
    if m:
        if m.group(4): hour, minute = 12, 0
        else:
            hour, minute = int(m.group(1)), int(m.group(2) or 0); ap = (m.group(3) or "").replace(".", "")
            if ap == "pm" and hour < 12: hour += 12
            if ap == "am" and hour == 12: hour = 0
            if not ap and 1 <= hour <= 7: hour += 12                         # "at 3" means the afternoon
    if not title:
        rest2 = re.sub(r"\bfor \d+ (?:minutes?|hours?)\b|\b(?:tomorrow|today|tonight|on|this|next|at|" + "|".join(_DAYS) + r"|" + "|".join(_MONTHS) + r")\b|\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?|\d+(?:st|nd|rd|th)?", " ", orig, flags=re.I)
        title = re.sub(r"\s+", " ", rest2).strip(" ,.") or "Event"
    if day is None and hour is None:
        return None
    day = day or now.date(); hour = 9 if hour is None else hour
    start = dt.datetime.combine(day, dt.time(hour, minute or 0))
    mins = 60
    m = re.search(r"\bfor (\d+) (minutes?|hours?)\b", t)
    if m: mins = int(m.group(1)) * (60 if m.group(2).startswith("hour") else 1)
    return {"title": title[:1].upper() + title[1:], "start": start, "minutes": mins}

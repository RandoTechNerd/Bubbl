"""What people say about the windows Bubbl builds: clocks, timers and counters in any style, sizes, colors, and "build me a ...".

parse(plain, ctx) is the whole grammar and touches nothing: it returns what is wanted as a dict, or None when it is not about these
windows. ctx says what is going on: {"open": titles of the windows that are open, "recent": the last thing done was one of them,
"mode": what that one is, "timers": how many timers run, "shown": a timer is showing in a window, "names": looks that were saved, "front": one of these windows has the keyboard}.

    {"do": "timer", "start": "set a timer for 5 minutes", "look": "sand"}      start Bubbl's timer and show it that way
    {"do": "look", "look": "tubes"}                                            change how a timer or the open window looks
    {"do": "open", "mode": "clock", "look": "future", "size": {...}}           a new window, ready-made, no AI
    {"do": "ai"}                                                               for the model, which can build anything (build_window)
    size, color, edit, undo, original, close, save, list, back, count, top     about the window that is open
"""
import re

import timers

LOOK_WORDS = (
    ("sand", r"(?:one of (?:those|these) )?(?:sand[- ]?(?:timers?|clocks?|glass(?:es)?)|hour[- ]?glass(?:es)?)(?:,? (?:that |which )?you (?:can )?(?:flip|turn)(?: it)?(?: over| upside down)?)?|\bsand(?= \w+ (?:timer|clock))|\bsand\b(?= (?:look|style|one))"),
    ("tubes", r"nixie(?: tubes?)?|(?:glow(?:ing)? |glass |vacuum )?number tubes?|(?:glow(?:ing)? )?(?:numbers?|digits?) (?:that (?:are|glow) )?in(?:side)? (?:of )?(?:the |a |some |little |glass |glowing )*(?:tubes?|bulbs?)|(?:glow(?:ing)?|glass|vacuum) tubes?|\btubes?(?= (?:look|style|clock|timer|counter|numbers?))|like (?:the|a) tubes?|\btubes\b"),
    ("future", r"futuristic|sci[- ]?fi|science fiction|space[- ]?age|space ?ship|from the future|cyber ?punk|holograph(?:ic)?|hologram"),
    ("face", r"analog(?:ue)?|clock face|round clock|clock with hands|with hands|old school clock"),
    ("plain", r"\b(?:plain|simple|basic)\b"),
)
LOOK_WORDS = tuple((k, re.compile(rx, re.I)) for k, rx in LOOK_WORDS)
KINDS = (("stopwatch", re.compile(r"\bstop ?watch(?:es)?\b", re.I)), ("counter", re.compile(r"\b(?:(?:tally|click|people|lap) )?(?:counters?|tally)\b", re.I)),
         ("timer", re.compile(r"\b(?:(?:kitchen |countdown )?timers?|count ?downs?)\b", re.I)), ("clock", re.compile(r"\b(?:wall |desk |digital )?clocks?\b", re.I)))
COLORS = {"red": "#f87171", "orange": "#ff9f43", "amber": "#fbbf24", "gold": "#eab308", "golden": "#eab308", "yellow": "#facc15", "green": "#4ade80", "lime": "#a3e635", "teal": "#2dd4bf",
          "turquoise": "#2dd4bf", "cyan": "#22d3ee", "light blue": "#7dd3fc", "sky blue": "#7dd3fc", "blue": "#60a5fa", "dark blue": "#1e3a8a", "navy": "#1e3a8a", "purple": "#a78bfa", "violet": "#a78bfa",
          "hot pink": "#ec4899", "pink": "#f9a8d4", "magenta": "#e879f9", "white": "#ffffff", "silver": "#cbd5e1", "gray": "#94a3b8", "grey": "#94a3b8", "black": "#000000", "brown": "#b07d4f"}
_COL = r"(?:" + "|".join(sorted(map(re.escape, COLORS), key=len, reverse=True)) + r")"
_LEAD = re.compile(r"^(?:(?:please|okay|ok|now|and|so|oh|hey|also|actually|just|can you|could you|would you|will you|i(?:'d| would)? (?:want|like|need)(?: you)?(?: to(?= \w+ me| make| build| see| have))?|let'?s|go ahead and|let me (?:have|see))[\s,]+)+", re.I)
_BUILD = r"(?:make|build|create|design|code(?: up)?|program|write|whip up|put together|generate|give|show|bring up|pull up|put up|pop up|get|do|have|open|start|turn|change|switch|set)"
_MAKE = r"(?:make|build|create|design|code(?: up)?|program|write|whip up|put together|generate|give me|bring up|pull up|put up|pop up|show me)"
_IT = r"(?:it|that|this|that one|this one)"
_WIN = r"(?:(?:the|my|that|this) (?:(?:\w+ ){0,2}(?:clock|timer|counter|tally|stopwatch|countdown)(?: window)?|window you (?:made|built)|(?:bubbl|bubble)(?:'s)? window|html(?: window| page)?|game|widget|app you (?:made|built)))"

# Things an AI can build as a page. A build verb in front, and the thing itself as what is being made, not a word along the way.
_THING = (r"(?:html(?: \w+){0,2}|web ?(?:page|app)s?|(?<!new )page(?= (?:with|that|which|about|showing) )|mini[- ]?(?:app|game)s?|(?:little |tiny |small )?(?:app|widget|gadget)s?|games?|clock|timer|count ?down|counter|stop ?watch|tally|score ?(?:board|keeper)|dashboard|calculator|converter|metronome|"
          r"pomodoro(?: timer)?|dice(?: roller)?|coin flipper|spinner|(?:prize |spinning )?wheel|progress (?:bar|ring)|flash ?cards?|habit tracker|check ?list|quiz|color picker|white ?board|breathing (?:exercise|circle|bubble|guide)|lava lamp|"
          r"fire ?works?(?: show)?|snow ?globe|aquarium|fish tank|screen ?saver|solar system|star ?field|visuali[sz](?:er|ation)|piano|drum (?:pad|machine|kit)|sound ?board|loading (?:bar|screen)|name ?plate|sign|on air sign|banner|ticker|puzzle|maze|"
          r"tic[- ]tac[- ]toe|snake|pong|tetris|minesweeper|memory game|sudoku|hangman|animated \w+|interactive \w+(?: \w+)?)")
BUILD = re.compile(r"^" + _MAKE + r"(?: me| us)? (?:an? |the |some |my |another |a new |one )?(?:(?!(?:of|with|for|to|in|from|about|and|list|folder|copy) )[\w'-]+ ){0,5}?" + _THING + r"(?=$|[ ,.]+(?:that|which|who|with|for|to|in(?! page)|on|of|like|where|when|about|so|and|as|using|showing|made|at|but|called|from|counting|i|it|\d))", re.I)
IN_HTML = re.compile(r"\b(?:in|as|with|using|out of) (?:an? )?(?:html|java ?script|css|web ?page)\b|\bhtml (?:page|window|animation|thing|app|version)\b", re.I)
IN_SIZE = re.compile(r"\bin an? (?:[\w-]+ ){0,3}(?:window|box)\b(?: (?:that(?:'s| is)|of|about|at))? ?(?:\d{2,4} ?(?:x|by) ?\d{2,4})?|\b\d{2,4} ?(?:x|by) ?\d{2,4}\b", re.I)
NOT_OURS = re.compile(r"\b(?:pictures?|images?|photos?|drawings?|paintings?|logos?|videos?|clips?|movies?|gifs?|documents?|docs?|spread ?sheets?|presentations?|slides?|power ?point|emails?|e-mails?|folders?|files?|playlists?|sticky|notes?|reminders?|"
                      r"meetings?|events?|appointments?|brep ?code|3d|stl|blender|visio|diagrams?|calendars?|screenshots?|tabs?|bookmarks?|shortcuts?|macros?|repos?(?:itory)?|branch|pull request|layouts?)\b"
                      r"|\b(?:in|on|with|using|into|from) (?:claude|chat ?gpt|gemini|copilot|cursor|vs ?code|visual studio|replit|lovable|figma|canva|word|excel|notepad|outlook|gmail|teams|slack|chrome|edge|the browser|a browser|youtube|spotify|steam)\b", re.I)
CHANGE = re.compile(r"^(?:make|turn|change|add|put|give|remove|take|move|use|let|have|replace|swap|animate|draw|fix|speed|slow|round|center|centre|show|hide|write|can it|could it)\b", re.I)
NOT_CHANGE = re.compile(r"\bturn (?:it|that|this) (?:up|down|on|off|back on|back off)\b|\b(?:bold|italic|underlined?|louder|quieter|volume|brighter|brightness|dimmer|mute|caps|upper ?case|lower ?case|shorter|longer|formal|friendlier|paragraph|sentence|email|reply|calendar|to ?do|shopping list|my list|clipboard|clips?|"
                        r"desktop|taskbar|screen (?:brighter|darker)|dark mode|lens|bubble|microphone|music|song|lights?|full ?screen mode|slide|cell|column|row|document|folder|file|tab|browser|page \d+|note|sticky|screenshot|model|stl)\b", re.I)

_HUND = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "a": 1}


def _digits(p):
    """"six hundred by four hundred fifty" -> "600 by 450"."""
    def one(m):
        return str(_HUND[m.group(1).lower()] * 100 + (50 if m.group(2) else 0))
    return re.sub(r"\b(" + "|".join(_HUND) + r") hundred((?: and)? fifty)?\b", one, p, flags=re.I)


def size(p):
    """(size, the words with it taken out). {"w", "h"} in points, {"share": [across, down]} of the screen, {"by": n} times what it is, or None."""
    p = _digits(p)
    for rx, got in (
            (r"(?:(?:and|make it|size|sized|about|at|to|in|that'?s|of) )*(?:an? )?(\d{2,4}) ?(?:x|by|times|\u00d7) ?(\d{2,4})(?: pixels?| points?)?(?: (?:window|box|big|wide|in size))?", None),
            (r"(?:to |in |make it |on |the )*(?:full[- ]?screen|(?:the )?(?:whole|entire|full) screen|fill (?:up )?(?:the|my) screen)", {"share": [1, 1]}),
            (r"(?:to |in |make it |on |on the |the )*(?:half (?:of )?(?:the |my )?screen|half[- ]screen)", {"share": [.5, 1]}),
            (r"(?:to |in |make it |on |on the |the )*(?:a )?(?:third) (?:of )?(?:the |my )?screen", {"share": [.34, 1]}),
            (r"(?:to |in |make it |on |on the |the )*(?:a )?(?:quarter) (?:of )?(?:the |my )?screen", {"share": [.5, .5]}),
            (r"\b(?:a lot|much|way|even|lots) (?:bigger|larger)\b|\btwice (?:as|the) (?:big|large|size)\b|\bdouble (?:the |its )?size\b", {"by": 1.7}),
            (r"\b(?:a lot|much|way|even|lots) smaller\b|\bhalf (?:as big|the size|its size)\b", {"by": .55}),
            (r"\ba (?:little|bit|little bit|tad|touch) (?:bit )?(?:bigger|larger)\b", {"by": 1.15}), (r"\ba (?:little|bit|little bit|tad|touch) (?:bit )?smaller\b", {"by": .87}),
            (r"\b(?:bigger|larger)\b", {"by": 1.35}), (r"\bsmaller\b", {"by": .74}), (r"\bwider\b", {"by": 1, "bw": 1.3}), (r"\bnarrower\b", {"by": 1, "bw": .77}), (r"\btaller\b", {"by": 1, "bh": 1.3}), (r"\bshorter\b(?! and)", {"by": 1, "bh": .77}),
            (r"(?:in an? |an? )?(?:really |very |super )?\b(?:huge|giant|enormous|gigantic|massive)\b(?: window)?", {"of": 2.0}), (r"(?:in an? |an? )?(?:really |very |nice )?\b(?:big|large)\b(?: window)?", {"of": 1.45}),
            (r"(?:in an? |an? )?(?:really |very |super )?\b(?:tiny|teeny|itty bitty)\b(?: window)?", {"of": .5}), (r"(?:in an? |an? )?\b(?:small|little|mini)\b(?: window)?", {"of": .72}),
            (r"(?:in an? |an? )?\b(?:medium|normal|regular)[- ]?(?:sized?)\b(?: window)?", {"of": 1})):
        m = re.search(rx, p, re.I)
        if m:
            got = got or {"w": max(100, min(4000, int(m.group(1)))), "h": max(80, min(3000, int(m.group(2))))}
            return dict(got), re.sub(r"\s{2,}", " ", p[:m.start()] + " " + p[m.end():]).strip(" ,")
    return None, p


def color(p):
    """({"accent": hex} and/or {"bg": hex}, the words with them taken out)."""
    got = {}
    m = re.search(r"\b(?:on |with |and |over |make |change |turn |set )*(?:an? |the )?(?:background(?: colou?r)? (?:to |to be |be |is )?(" + _COL + r")|(" + _COL + r") background)\b", p, re.I)
    if m:
        got["bg"] = COLORS[(m.group(1) or m.group(2)).lower()]; p = p[:m.start()] + " " + p[m.end():]
    m = re.search(r"\b(?:in |with |and |to |(?:make|turn|change|set) (?:it |the (?:numbers|digits|sand|hands|text|colou?r) )?(?:to |to be )?)*(?:the colou?r )?(" + _COL + r")\b(?: (?:numbers|digits|sand|glow|colou?r|one))?", p, re.I)
    if m:
        got["accent"] = COLORS[m.group(1).lower()]; p = p[:m.start()] + " " + p[m.end():]
    return got, re.sub(r"\s{2,}", " ", p).strip(" ,")


def look(p):
    """(id of a ready-made look, the words without it)."""
    for k, rx in LOOK_WORDS:
        m = rx.search(p)
        if m:                                                                   # said twice ("like the tube, one of those with the numbers in the tube") is still one look
            return k, re.sub(r"\s{2,}", " ", rx.sub(" ", p)).strip(" ,")
    return None, p


_FILLER = re.compile(r"\b(?:" + _BUILD + r"|me|us|an?|the|my|mine|some|one|ones|of|those|these|that|this|it|its|it's|is|be|to|too|into|in|as|with|and|but|or|so|i|i'm|you|we|want|wanted|need|like|looks?|looking|style|styled|theme|design|kind|sort|type|"
                     r"real|really|very|super|cool|nice|good|fancy|pretty|please|thing|things|something|window|html|page|up|on|at|for|over|flip|screen|new|another|instead|again|all|show|see|have|get|please|way|just|maybe|now|numbers?|digits?|ticking|big|different|version)\b", re.I)


def _only(p):
    """True when nothing is left but the small words of asking."""
    return not re.search(r"[a-z0-9]", _FILLER.sub(" ", p), re.I)


def _kind(p):
    for k, rx in KINDS:
        m = rx.search(p)
        if m:
            return k, (p[:m.start()] + " " + p[m.end():]).strip()
    return None, p


def _timer_words(p):
    """A timer asked for with a look: ("set a timer for 5 minutes called pasta", look, extra words for an AI), or None."""
    m = re.match(r"^(?P<a>.*?\b(?:timer|count ?down)\b.*?)[, ]+(?:and |but )?(?:make it |have it |show it |(?:i want|i'd like) it to |that |which |to )?(?:(?:look(?:s|ing)?|shaped|styled|show[ns]?|display(?:ed)?)(?: up)? (?:like|as)|like|as|in the (?:style|shape) of)\s+(?:an? |the |some )?(?P<b>.+)$", p, re.I)
    if m and _starts(_tidy(m.group("a"))):
        k, rest = look(m.group("b"))
        return _tidy(m.group("a")), (k if k and _only(_kind(rest)[1]) else None), ("" if k and _only(_kind(rest)[1]) else m.group("b"))
    k, rest = look(p)
    if not k:
        return None
    rest = re.sub(r"\b(?:look(?:ing)?|styled?) (?=timer|count ?down)", "", rest, flags=re.I)
    if k == "sand" and not re.search(r"\btimer\b|\bcount ?down\b", rest, re.I):              # "a five minute hourglass", "a sand timer for 5 minutes": the look was the word for timer too
        m = re.search(timers.DUR, rest, re.I)
        if not m:
            return None
        tail = rest[m.end():].strip(); label = re.match(r"^(?:called|named|for(?: the)?|to) .+$", tail, re.I)
        rest = f"set a timer for {m.group(0)}" + (f" {label.group(0)}" if label else "")
    rest = _tidy(rest)
    return (rest, k, "") if _starts(rest) else None


def _starts(p):
    """Would timers.py start a timer from this? ("as" is not "a second", which is how its number words read it.)"""
    return bool(timers.START.match(re.sub(r"\bas\b", "", p)))


def _tidy(p):
    p = _LEAD.sub("", re.sub(r"\s{2,}", " ", p).strip(" ,."))
    p = re.sub(r"\b(?:an?|the) (?=(?:for|called)\b)", "", p, flags=re.I); p = re.sub(r"\b(a|an) (?:an?|the)\b", r"\1", p, flags=re.I)
    return re.sub(r"^(?:make|build|create|show|bring up|put up|do|get)(?: me)?\b", "set", p, flags=re.I).strip()


def parse(plain, ctx=None):
    c = dict({"open": [], "recent": False, "mode": "", "timers": 0, "shown": False, "names": []}, **(ctx or {}))
    said = re.sub(r"\s{2,}", " ", (plain or "").strip(" .!?,"))
    p = _LEAD.sub("", said)
    if not p or len(p) > 900:
        return None
    here = bool(c["open"]) and (c["recent"] or bool(re.search(r"\b" + _WIN + r"\b", p, re.I)))          # "it" is the window, or it was named
    target = rf"(?:{_IT}|{_WIN})"
    if c.get("front") and re.match(r"^close (?:(?:this|the|that) )?(?:window|this|it)$", p, re.I):
        return {"do": "close", "which": "front"}
    if here:
        if re.match(rf"^(?:(?:edit|customi[sz]e|tweak|adjust) {target}|(?:open|show|bring up|give)(?: me)? (?:the )?(?:(?:clock|timer|window|html|look|style|page) )?(?:editor|code|html)|(?:show|let) me (?:see |edit |change )(?:the )?(?:code|html|look|style|{target})|edit (?:the )?(?:code|html|look|style))(?: for {target})?$", p, re.I):
            return {"do": "edit", "on": True}
        if re.match(r"^(?:close|hide|shut|put away) (?:the )?(?:(?:clock|timer|window|html|look|style|page) )?(?:editor|code|html)$|^(?:i'?m )?(?:done|finished) editing$", p, re.I):
            return {"do": "edit", "on": False}
        if re.match(rf"^(?:close|get rid of|put away|dismiss|hide|remove|take away) {target}(?: away)?$", p, re.I) and not re.search(r"\btimer\b", p, re.I):
            return {"do": "close", "which": p}
        if c["recent"] and re.match(rf"^(?:undo(?: {_IT})?|undo (?:that|the last) change|put (?:it|that) back(?: (?:how|the way) it was)?|change it back|i (?:liked|prefer(?:red)?) (?:it|the) (?:before|old one|other one))$", p, re.I):
            return {"do": "undo"}
        if re.match(rf"^(?:(?:go |change |put |set )?(?:{_IT} )?(?:back )?to (?:the )?(?:original|first)(?: one| look| version)?|(?:back to )?(?:the )?original(?: look| one)?|(?:reset|restore) (?:the look|{target}))$", p, re.I) and not (c["mode"] == "counter" and re.match(r"^reset", p, re.I)):
            return {"do": "original"}
        m = re.match(rf"^(?:save|keep|remember) (?:{_IT}|this look|that look|the look|{_WIN})(?: look| style)?(?: as| and call it| called| named)?(?: (?:my |the )?(?P<n>.+?))?$|^(?:call|name) (?:{_IT}|{_WIN}) (?P<n2>.+)$", p, re.I)
        if m and not re.match(r"^(?:save|keep|remember) (?:it|that|this)$", p, re.I) and not re.search(r"\b(?:desktop|folder|file|on top|on screen|documents|clips?|stl|picture)\b", p, re.I):
            return {"do": "save", "name": (m.group("n") or m.group("n2") or "").strip()[:40]}
        m = re.match(rf"^(?:keep|put|leave|make) {target} (?:always )?on top(?: of everything)?$|^(?:stop keeping|don'?t keep|take) {target} (?:off (?:the )?top|on top)$", p, re.I)
        if m:
            return {"do": "top", "on": not re.match(r"^(?:stop|don|take)", p, re.I)}
        m = re.match(rf"^make {_IT} (?:an? |the )?(24|12)[- ]hour(?: clock| time)?$|^(?:use |in )?(24|12)[- ]hour (?:time|clock|format)$", p, re.I)
        if m and c["mode"] == "clock":
            return {"do": "hours", "h24": (m.group(1) or m.group(2)) == "24"}
        if re.match(rf"^(?:flip|turn) (?:{_IT}|the (?:sand ?timer|hour ?glass|glass|timer|sand))(?: over| upside down| again)?$", p, re.I) and re.search(r"flip|over|upside", p, re.I) and c["mode"] == "timer":
            return {"do": "flip"}
    if c["mode"] == "counter" and c["open"]:
        m = re.match(r"^(?:(?:add|plus|count(?: up)?(?: by)?|up) (?P<a>one|two|three|four|five|ten|\d{1,4})(?: more)?(?: (?:to|on) (?:it|the (?:counter|tally|count)))?|(?P<o>one more|count(?: it| one| that)?|add (?:it|another)(?: one)?|click it))$", p, re.I)
        if m and (m.group("a") or c["recent"] or re.search(r"count", p, re.I)):
            return {"do": "count", "d": _num(m.group("a")) if m.group("a") else 1}
        m = re.match(r"^(?:(?:minus|subtract|take(?: off| away)?|down|count down by) (?P<a>one|two|three|four|five|ten|\d{1,4})(?: (?:off|away))?(?: (?:from|off) (?:it|the (?:counter|tally|count)))?)$", p, re.I)
        if m:
            return {"do": "count", "d": -_num(m.group("a"))}
        m = re.match(r"^(?:set (?:it|the (?:counter|tally|count)) to|make (?:it|the count) say) (?P<n>\d{1,7}|zero)$|^(?:reset|clear|zero)(?: (?:it|the (?:counter|tally|count)))?$", p, re.I)
        if m and (c["recent"] or re.search(r"counter|tally|count", p, re.I)):
            return {"do": "count", "to": 0 if not m.group("n") or m.group("n").lower() == "zero" else int(m.group("n"))}
    if re.match(r"^(?:what|which) (?:windows|clocks|looks|pages|apps|things) (?:have|did) you (?:made|make|built|build|saved?)(?: for me)?$|^(?:list|show me)(?: all)? (?:the |my )?(?:saved )?(?:looks|(?:bubbl|bubble) windows|windows (?:you|that you|i had you) (?:made|make|built|build)|clocks and timers)$|^(?:what|which) (?:clock|timer) (?:looks|styles) (?:are there|do you have|can you (?:do|show))$", p, re.I):
        return {"do": "list"}
    m = re.match(r"^(?:bring|pull|open|show|put|get)(?: me)?(?: back| up| up again)? (?:my |the |that )?(?P<n>.+?)(?: (?:back up|back|up|again|window|look))*$", p, re.I)
    if m:
        n = m.group("n").lower(); hit = next((x for x in c["names"] if x.lower() == n or (len(x) > 3 and re.search(r"\b" + re.escape(x.lower()) + r"\b", n) and len(n.split()) <= len(x.split()) + 2)), None)
        if hit:
            return {"do": "back", "name": hit}
    # a timer, started and dressed in one go
    t = _timer_words(p) if re.search(r"timer|count ?down|hour ?glass|sand", p, re.I) else None
    if t:
        start, k, extra = t; sz, extra = size(extra) if extra else (None, "")
        if not sz: sz, start = size(start) if re.search(r"\d ?(?:x|by) ?\d|\b(?:big|huge|giant|tiny|small)\b", start, re.I) else (None, start)
        col, start2 = color(start)
        if col and _starts(_tidy(start2)): start = start2
        else: col = {}
        start = _tidy(start)
        if _starts(start):
            return {"do": "timer", "start": start, "look": k, "size": sz, "vars": col, **({"ai": extra} if extra else {})}
    if NOT_OURS.search(p) or _starts(p) or any(rx.match(p) for rx in (timers.ALARM, timers.LEFT, timers.PAUSE, timers.RESUME, timers.ADD, timers.CANCEL, timers.WATCH_START, timers.WATCH_STOP, timers.WATCH_LEFT)):
        return None                                                             # a file, a picture, another app, or an ordinary timer request
    # a ready-made look, by name
    sz, rest = size(p); col, rest = color(rest); k, rest = look(rest); mode, rest = _kind(rest)
    if mode is None and k == "sand": mode = "timer"
    every = bool(re.search(r"\b(?:all (?:the |my |of my )?timers|my timers|timers (?:always|from now on)|always|from now on|every timer)\b", p, re.I))
    rest = re.sub(r"\b(?:always|from now on|every|all|24[- ]?hour)\b", "", rest, flags=re.I)
    verb = re.match(r"^" + _BUILD + r"\b", p, re.I); wanted = p != said or bool(verb)
    about_it = bool(re.match(rf"^(?:make|turn|change|switch|show|set|have|do|put)(?: me)? (?:{target}|(?:the |my |all my |all the )?(?:timers?|clocks?|counters?|count ?downs?|stop ?watch))\b", p, re.I)) or bool(re.match(r"^(?:change|switch|set) (?:the )?(?:look|style)\b", p, re.I))
    if k and _only(rest):
        out = {"look": k, "size": sz, "vars": col}
        if every and mode == "timer":
            return dict(out, do="look", every=True)
        if about_it and (c["recent"] or c["shown"] or c["timers"]) and not re.search(r"\b(?:an?|another|new) (?:\w+ ){0,3}(?:clock|counter|stop ?watch)\b", p, re.I):
            return dict(out, do="look")
        if about_it and re.match(rf"^\w+(?: me)? {_IT}\b", p, re.I) and not (mode or c["open"]):
            return None                                                         # "make it futuristic", and there is no "it" of ours
        if about_it and k == "plain" and not c["open"] and not c["timers"] and mode != "timer":
            return None
        if about_it and mode == "timer" and re.match(r"^\w+(?: me)? (?:my|the) ", p, re.I):
            return dict(out, do="look")                                         # "make my timer a sand timer", none running: the next one
        if mode or (k in ("sand", "tubes") and wanted):
            return dict(out, do="open", mode=mode or "clock", **({"h24": True} if re.search(r"24[- ]?hour", p, re.I) else {}))
        return None
    if k is None and mode and _only(rest) and re.match(r"^(?:" + _MAKE + r")(?: me| us)? (?:up )?(?:an? |another |a new |one )", p, re.I) and not re.match(r"^(?:make|create)(?: me)? an? (?:new )?alarm", p, re.I):
        return {"do": "open", "mode": mode, "look": None, "size": sz, "vars": col, **({"h24": True} if re.search(r"24[- ]?hour", p, re.I) else {})}
    if (c["recent"] or (here and re.search(_WIN, p, re.I))) and k is None:
        q = re.sub(_WIN, "it", p, flags=re.I); qs, r2 = size(q); qc, r2 = color(r2)
        if (qs or qc) and re.match(r"^(?:make|turn|change|set|resize|put|have)\b", q, re.I) and _only(re.sub(r"\b(?:colou?r|size|resize|change)\b", "", r2, flags=re.I)):
            if qs and "of" in qs and not qc: qs = {"by": qs["of"]}
            return {"do": "size", "size": qs, "vars": qc}
    # a change to what is open, in words of their own: the model makes it
    if here and CHANGE.match(p) and not re.match(r"^" + _MAKE + r"(?: me| us)? (?:an?|another|some) ", p, re.I) and not NOT_CHANGE.search(p) and (c["recent"] and re.search(rf"\b(?:{_IT}|them|there)\b", p, re.I) or re.search(_WIN, p, re.I)) and len(p.split()) >= 3:
        return {"do": "ai", "mode": c["mode"], "new": False}
    # anything else that a page can be: the model builds it
    if re.match(r"^" + _MAKE + r"\b", p, re.I) and (BUILD.match(_digits(p)) or IN_HTML.search(p) or re.search(r"\b\d{2,4} ?(?:x|by) ?\d{2,4}\b(?: pixels?)? window\b|\bin an? (?:[\w-]+ )?window (?:that(?:'s| is) )?\d{2,4} ?(?:x|by) ?\d{2,4}\b", _digits(p), re.I)):
        if not re.match(r"^(?:show me|give me|pull up|bring up|pop up) (?:the|my) ", p, re.I):
            return {"do": "ai", "mode": mode or "", "look": k, "new": True}
    return None


def _num(w):
    w = (w or "one").lower()
    return int(w) if w.isdigit() else timers.WORDS.get(w, 1)

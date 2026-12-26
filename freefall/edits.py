"""Basic text editing by voice, by rules alone (no AI, no mouse, no arrow-key walking), on whatever text box has the keyboard:
Notepad, a box in a web page, an email body.

    select / delete / copy / cut  the last word, the next sentence, the previous line, the second paragraph, this sentence,
                                  the sentence that starts with X, the line that says X, the word X
    replace X with Y, change X to Y, delete the word X
    capitalize X, uppercase / lowercase X (X: words, or one of the picks above)
    move this sentence to the end / start
    new line, new paragraph, go to the end / start, select all, delete everything
    undo (that), redo; "never mind" and "scratch that" undo only Bubbl's own last edit

The words come from the box itself (Windows' accessibility text); the place is worked out here; a selection is made through
the same accessibility layer and checked before anything is deleted. Changes that rewrite text (replace, case, move) put the
box back in one paste and read it back.

Also here: hearing "@". "john at gmail dot com" is john@gmail.com, "at randotechnerd" after a word like type, tag, mention
or follow is @randotechnerd, "at sign" is always @; "look at this" and "meet at noon" are left alone.
"""
import re
from platforms import P

ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "seventh": 7, "eighth": 8,
       "ninth": 9, "tenth": 10, "last": -1, "final": -1, "second to last": -2, "next to last": -2, "penultimate": -2}
_ORD = "|".join(sorted((re.escape(k) for k in ORD), key=len, reverse=True))
_LEAD = r"^(?:(?:ok|okay|great|alright|so|now|actually|please|can you|could you|will you|would you|and|then|just|uh|um|hey)[,.!]?\s+)*"
UNITS = r"(?P<unit>word|words|sentence|line|paragraph)"
_WHICH = r"(?:(?P<which>" + _ORD + r"|next|previous|prior|preceding|this|current|that) )"
_PICK = (r"(?:the |this |that |a )?(?:" + _WHICH + r"?" + UNITS + r"(?: (?:that |which )?(?:starts with|begins with|starting with|beginning with|says|that says|with|containing|has|mentioning|about) [\"']?(?P<has>.+?)[\"']?)?"
         r"|word [\"']?(?P<word>[^\"']+?)[\"']?)")
VERB = r"(?P<verb>select|highlight|delete|remove|erase|get rid of|take out|copy|cut|grab|capitali[sz]e|uppercase|upper case|lowercase|lower case|make)"

PICK = re.compile(_LEAD + VERB + r" " + _PICK + r"(?: (?P<case>upper ?case|lower ?case|all caps|capitali[sz]ed|bold))?$", re.I)
REPLACE = re.compile(_LEAD + r"(?:replace|swap|switch|change|correct) (?:the word |the words |the phrase |every |all )?[\"']?(?P<old>[^\"']+?)[\"']? (?:with|to|into|for) [\"']?(?P<new>[^\"']+?)[\"']?(?: everywhere| please)?$", re.I)
CASE_LIT = re.compile(_LEAD + r"(?P<how>capitali[sz]e|uppercase|upper case|lowercase|lower case|put in all caps|make all caps|title case) (?:the words? )?[\"']?(?P<lit>[^\"']+?)[\"']?$", re.I)
MOVE = re.compile(_LEAD + r"(?:move|put) " + _PICK + r" (?:to|at) (?:the )?(?P<where>end|start|beginning|top|bottom)(?: of (?:it|the (?:text|note|box|paragraph|document)))?$", re.I)
KEYS = [(re.compile(_LEAD + r"(?:new line|next line|line break|enter|press enter)$", re.I), ["enter"], "New line."),
        (re.compile(_LEAD + r"(?:new paragraph|next paragraph|start a new paragraph|blank line)$", re.I), ["enter", "enter"], "New paragraph."),
        (re.compile(_LEAD + r"(?:go|jump|skip|move)(?: the cursor)? to the (?:very )?(?:end|bottom)(?: of (?:it|the (?:text|note|box|document|page)))?$", re.I), ["ctrl+end"], "At the end."),
        (re.compile(_LEAD + r"(?:go|jump|skip|move)(?: the cursor)? (?:back )?to the (?:very )?(?:start|beginning|top)(?: of (?:it|the (?:text|note|box|document|page)))?$", re.I), ["ctrl+home"], "At the start."),
        (re.compile(_LEAD + r"select (?:all|everything)(?: of it| in (?:it|here|the box))?$", re.I), ["ctrl+a"], "Selected everything."),
        (re.compile(_LEAD + r"(?:delete|erase|clear|wipe|remove) (?:everything|all of it|it all|all the text|the text|the whole thing|all)(?: in (?:it|here|the box))?$|^clear (?:the|this) (?:box|text|note|field)$", re.I), ["ctrl+a", "delete"], "Cleared."),
        (re.compile(_LEAD + r"(?:delete|erase|remove) (?:that|this|it|the selection|the selected (?:text|words?|part)|what(?:'s| is) selected|the highlighted (?:text|words?|part))$", re.I), ["delete"], "Deleted. Say undo to bring it back."),
        (re.compile(_LEAD + r"redo(?: that| it)?$", re.I), ["ctrl+y"], "Redone."),
        (re.compile(_LEAD + r"undo(?: that| it| the last (?:thing|change|edit))?$", re.I), ["ctrl+z"], "Undone.")]
SOFT_UNDO = re.compile(_LEAD + r"(?:never ?mind|scratch that|take that back|forget that)$", re.I)      # only after Bubbl's own edit


def parse(plain):
    """("pick", m) / ("replace", m) / ("case", m) / ("move", m) / ("keys", (keys, words)) / ("soft_undo", None), or (None, None)."""
    p = plain.strip(" .!?")
    p = re.split(r"(?<=[.!?])\s+(?:actually|no|sorry|i mean)[,.]?\s+", p, flags=re.I)[-1].strip(" .!?")       # a self-correction: the last part counts
    # As he says it (2026-12-18 recordings): "... in this notepad document", "the text that's the last sentence".
    p = re.sub(r"\s+(?:in|from|of|on) (?:this|the|my|that) (?:notepad |word |text )?(?:document|doc|note|file|box|window|page|text|notepad)$", "", p, flags=re.I)
    p = re.sub(r"\bthe (?:text|words?) (?:that'?s|that is|which is) (?=(?:the |this |that )?(?:" + _ORD + r"|next|previous|this|that|last)? ?(?:word|sentence|line|paragraph)\b)", "", p, flags=re.I)
    for rx, keys, words in KEYS:
        if rx.match(p):
            return "keys", (keys, words)
    if SOFT_UNDO.match(p):
        return "soft_undo", None
    m = MOVE.match(p)
    if m:
        return "move", m
    m = PICK.match(p)
    if m and not (m.group("verb").lower() == "make" and not m.group("case")):
        if m.group("verb").lower() in ("copy", "cut", "grab") and (m.group("unit") or "").lower() in ("sentence", "line", "paragraph") and (m.group("which") or "").lower() not in ("next", "previous", "prior", "preceding", "this", "current", "that"):
            return None, None                         # copying a sentence or paragraph off the page: textmove's, tested job
        return "pick", m
    m = CASE_LIT.match(p)
    if m:
        return "case", m
    m = REPLACE.match(p)
    if m and re.match(r"^(?:the |this |that )?(?:" + _ORD + r"|next|previous|this|that)? ?(?:sentence|line|paragraph)\b", m.group("old"), re.I):
        return None, None                             # "change the second sentence to say ...": textedit's job
    if m and len(m.group("old").split()) <= 6 and not re.match(r"^(?:the |your |my |this |that )?(?:volume|brightness|voice|language|theme|mode|channel|tab|window|view|font|size|name|wake word|zoom|lens|shape|magnifier|bubble|bubbl|colou?r|speed|setting|settings|model|background|wallpaper|resolution|display|screen|layout|key|shortcut|password|sticky|sticky note|post-?it|note|notes|to-?do|list)\b|^your\b", m.group("old"), re.I):
        return "replace", m
    return None, None


# ---------------------------------------------------------------- finding the place
def spans(text, unit):
    unit = unit.rstrip("s")
    if unit == "word":
        return [(m.start(), m.end()) for m in re.finditer(r"[A-Za-z0-9@][\w'@.\-]*[\w]|[A-Za-z0-9]", text)]
    if unit == "sentence":
        out = []
        for m in re.finditer(r"[^\s][^\r\n]*?(?:[.!?]+[\"')\]]*(?=\s|$)|(?=[\r\n])|$)", text):     # "gmail.com" is not two sentences
            if m.group().strip():
                out.append((m.start() + len(m.group()) - len(m.group().lstrip()), m.end()))
        return out
    if unit == "line":
        out, pos = [], 0
        for l in re.split(r"(\r\n|\r|\n)", text):
            if l in ("\r\n", "\r", "\n"):
                pos += len(l); continue
            if l.strip():
                out.append((pos, pos + len(l)))
            pos += len(l)
        return out
    out, pos = [], 0
    for block in re.split(r"((?:\r\n|\r|\n)[ \t]*(?:\r\n|\r|\n)+)", text):
        if block.strip() and not re.fullmatch(r"[\r\n \t]+", block):
            a = pos + len(block) - len(block.lstrip()); out.append((a, pos + len(block.rstrip())))
        pos += len(block)
    return out


def find(text, m, caret=None):
    """(start, end) of what a pick means in the text, or (None, why not)."""
    if m.group("word"):
        w = m.group("word").strip(); hits = [x for x in re.finditer(r"(?<![\w])" + re.escape(w) + r"(?![\w])", text, re.I)]
        if not hits:
            return None, f"I can't find “{w}”."
        if caret is not None:
            before = [h for h in hits if h.start() <= caret]
            h = before[-1] if before else hits[0]
        else:
            h = hits[-1]
        return (h.start(), h.end()), ""
    unit = (m.group("unit") or "word").lower().rstrip("s"); sp = spans(text, unit)
    if not sp:
        return None, f"There's no {unit} here."
    if m.group("has"):
        want = re.sub(r"\s+", " ", m.group("has").lower().strip())
        starts = re.search(r"\b(?:starts|begins|starting|beginning) with\b", m.group(0), re.I)
        flat = lambda s: re.sub(r"\s+", " ", text[s[0]:s[1]].lower())
        hit = next((s for s in sp if (flat(s).startswith(want) if starts else want in flat(s))), None)
        if hit is None:
            import difflib
            hit = next((s for s in sp if difflib.SequenceMatcher(None, want, flat(s)[:len(want)]).ratio() >= 0.8), None) if starts else None
        return (hit, "") if hit else (None, f"No {unit} here {'starts with' if starts else 'has'} “{m.group('has')}”.")
    which = (m.group("which") or "").lower()
    if which in ("this", "current", "that") and caret is not None:
        s = next((s for s in sp if s[0] <= caret <= s[1]), None) or next((s for s in reversed(sp) if s[0] <= caret), None)
        return (s, "") if s else (None, f"The cursor isn't in a {unit}.")
    if which in ("previous", "prior", "preceding"):
        if caret is None:
            caret = len(text)
        before = [s for s in sp if s[1] <= caret]
        cur = next((s for s in sp if s[0] < caret < s[1]), None)
        if cur and unit != "word":
            before = [s for s in sp if s[1] <= cur[0]]
        return (before[-1], "") if before else (None, f"There's no {unit} before the cursor.")
    if which == "next":
        if caret is None:
            caret = 0
        after = [s for s in sp if s[0] >= caret]
        cur = next((s for s in sp if s[0] < caret < s[1]), None)
        if cur:
            after = [s for s in sp if s[0] >= cur[1]]
        return (after[0], "") if after else (None, f"There's no {unit} after the cursor.")
    n = ORD.get(which) if which else -1          # "delete the word" with nothing else: the last one
    i = n - 1 if n > 0 else len(sp) + n
    return (sp[i], "") if 0 <= i < len(sp) else (None, f"There {'is' if len(sp) == 1 else 'are'} only {len(sp)} {unit}{'s' if len(sp) != 1 else ''} here.")


def recase(s, how):
    h = how.lower().replace(" ", "")
    if h.startswith(("upper", "allcaps", "putinallcaps", "makeallcaps")):
        return s.upper()
    if h.startswith("lower"):
        return s.lower()
    if h.startswith("title"):
        return re.sub(r"[A-Za-z]+('[a-z]+)?", lambda w: w.group()[:1].upper() + w.group()[1:].lower(), s)
    return re.sub(r"(^|(?<=\s))([a-z])", lambda w: w.group(1) + w.group(2).upper(), s) if len(s.split()) > 1 else s[:1].upper() + s[1:]


def remove(text, a, b, unit):
    """The text with [a, b) taken out, spaces and line breaks tidied the way a person would."""
    if unit in ("line", "paragraph"):
        tail = re.match(r"\r\n|\r|\n" if unit == "line" else r"(?:\r\n|\r|\n)+", text[b:]); b2 = b + (tail.end() if tail else 0)
        if not tail:
            lead = re.search(r"(?:\r\n|\r|\n)+$", text[:a]); a = lead.start() if lead else a
        return text[:a] + text[b2 if tail else b:]
    left, right = text[:a], text[b:]
    if right[:1] == " " and (not left or left[-1:] in " \r\n"):
        right = right[1:]
    elif left[-1:] == " " and (not right or right[:1] in " .,;:!?\r\n"):
        left = left[:-1]
    return left + right


def plan(text, kind, m, caret=None):
    """What to do, worked out on the words alone: {"select": (a, b)} and/or {"text": new text}, with "say"; or {"error": why}."""
    if kind == "pick":
        verb = m.group("verb").lower()
        span, why = find(text, m, caret)
        if span is None:
            return {"error": why}
        a, b = span; unit = (m.group("unit") or "word").lower().rstrip("s") if not m.group("word") else "word"
        piece = text[a:b]; short = " ".join(piece.split()[:6]) + ("..." if len(piece.split()) > 6 else "")
        if verb in ("select", "highlight"):
            return {"select": (a, b), "say": f"Selected “{short}”."}
        if verb in ("copy", "grab"):
            return {"select": (a, b), "copy": piece, "say": f"Copied “{short}”."}
        if verb in ("delete", "remove", "erase", "get rid of", "take out", "cut"):
            return {"select": (a, b), "delete": True, "copy": piece if verb == "cut" else None, "text": remove(text, a, b, unit), "unit": unit,
                    "say": f"{'Cut' if verb == 'cut' else 'Deleted'} “{short}”."}
        how = m.group("case") or verb
        return {"text": text[:a] + recase(piece, how) + text[b:], "say": f"Changed it to {recase(short, how)}."}
    if kind == "case":
        lit = m.group("lit").strip(); hits = list(re.finditer(r"(?<![\w])" + re.escape(lit) + r"(?![\w])", text, re.I))
        if not hits:
            return {"error": f"I can't find “{lit}”."}
        new = text
        for h in reversed(hits):
            new = new[:h.start()] + recase(h.group(), m.group("how")) + new[h.end():]
        return {"text": new, "say": f"Changed {lit} to {recase(lit, m.group('how'))}" + (f", {len(hits)} times." if len(hits) > 1 else ".")}
    if kind == "replace":
        old, rep = m.group("old").strip(), m.group("new").strip()
        rx = re.compile(r"(?<![\w])" + re.escape(old) + r"(?![\w])", re.I); n = len(rx.findall(text))
        if not n:
            return {"error": f"I can't find “{old}”."}
        keep = lambda h: (rep[:1].upper() + rep[1:]) if h.group()[:1].isupper() and rep[:1].islower() else rep
        return {"text": rx.sub(keep, text), "say": f"Changed {old} to {rep}" + (f", {n} times." if n > 1 else ".")}
    if kind == "move":
        span, why = find(text, m, caret)
        if span is None:
            return {"error": why}
        a, b = span; piece = text[a:b].strip(); rest = remove(text, a, b, (m.group("unit") or "sentence").lower().rstrip("s"))
        if m.group("where").lower() in ("end", "bottom"):
            sep = "" if not rest.strip() else ("\n\n" if (m.group("unit") or "").lower() == "paragraph" else " ")
            new = rest.rstrip() + sep + piece + ("\n" if text.endswith(("\n", "\r")) else "")
        else:
            sep = "\n\n" if (m.group("unit") or "").lower() == "paragraph" else " "
            new = piece + sep + rest.lstrip()
        return {"text": new, "say": f"Moved it to the {m.group('where').lower()}."}
    return {"error": "I'm not sure what to change."}


# ---------------------------------------------------------------- hearing "@"
_TLD = r"(?:com|net|org|io|co|uk|me|edu|gov|us|ca|dev|app|ai|my|info|biz|tv|au|de|fr|nl|in|so|xyz|email)"
_SEP = {"dot": ".", "period": ".", "point": ".", "underscore": "_", "under score": "_", "dash": "-", "hyphen": "-", "minus": "-", "plus": "+"}
_SEPW = r"(?:dot|period|point|underscore|under score|dash|hyphen|minus|plus)"
_EMAIL = re.compile(r"(?<![\w@.])([A-Za-z0-9][A-Za-z0-9+]*(?:\s+" + _SEPW + r"\s+[A-Za-z0-9]+|[._-][A-Za-z0-9]+)*)\s+(?:at|at sign|@)\s+"
                    r"([A-Za-z0-9-]+(?:\s*(?:\.|\s(?:dot|period|point)\s)\s*[A-Za-z0-9-]+)*\s*(?:\.|\s(?:dot|period|point)\s)\s*" + _TLD + r")\b", re.I)
_HANDLE_AFTER = r"(?:type|write|tag|mention|follow|followed|reply to|replying to|message|dm|handle is|username is|user name is|account is|find|search for|look up|subscribe to|it'?s|is)"
_COMMON = set("this that the a an home work noon night once least last first all least most times school church least lunch dinner breakfast "
              "it them him her me us you one two three four five six seven eight nine ten twelve the end start top bottom".split())


def addresses(text):
    """Spoken addresses written as addresses: "john at gmail dot com" -> john@gmail.com; "at sign rando" -> @rando;
    "tag at randotechnerd" -> tag @randotechnerd. Ordinary sentences ("look at this", "meet at noon") are left alone."""
    if not text or not re.search(r"\bat\b|@", text, re.I):
        return text
    def mail(m):
        if re.match(r"(?:the|a|an|this|that|my|your|our|their|his|her)\b", m.group(2), re.I):
            return m.group(0)                                  # "look at the dot com era": not an address
        local = re.sub(r"\s+(" + _SEPW + r")\s+", lambda s: _SEP[s.group(1).lower()], m.group(1), flags=re.I)
        dom = re.sub(r"\s*(?:\.|\s(?:dot|period|point)\s)\s*", ".", m.group(2), flags=re.I)
        return (local + "@" + dom).replace(" ", "").lower()
    out = _EMAIL.sub(mail, text)
    out = re.sub(r"\bat (?:sign|symbol)\s+([A-Za-z0-9_][\w.]*)", r"@\1", out, flags=re.I)
    def handle(m):
        word = m.group(2)
        if word.lower() in _COMMON or re.fullmatch(r"\d+(?::\d+)?(?:am|pm)?", word, re.I):
            return m.group(0)
        return m.group(1) + "@" + word
    out = re.sub(r"(\b" + _HANDLE_AFTER + r"\s+)at\s+([A-Za-z0-9_][A-Za-z0-9_.]*)(?=\s*[,.!?]?\s*$|\s*[,.!?]\s|\s+(?:on|in|and|please|period|comma|full stop|question mark|exclamation (?:mark|point)|new line|for)\b)", handle, out, flags=re.I)
    out = re.sub(r"^at\s+([A-Za-z0-9_][A-Za-z0-9_.]{2,})$", lambda m: m.group(0) if m.group(1).lower() in _COMMON else "@" + m.group(1), out.strip(), flags=re.I) if re.fullmatch(r"at\s+\S+", out.strip(), re.I) else out
    return out


# ---------------------------------------------------------------- the box that has the keyboard
class Box:
    """The focused text box, through Windows' accessibility layer: its words, where the cursor is, and selecting a stretch
    of it by character, checked by reading the selection back. None of it moves the mouse or walks with arrow keys."""

    def __init__(self, el, tp, value):
        self.el, self.tp, self.value = el, tp, value

    @classmethod
    def focused(cls):
        if P.name == "mac":
            try:
                from platforms.mac.textbox import MacBox
                return MacBox.focused()
            except Exception:
                return None
        try:
            import screen
            from comtypes.gen import UIAutomationClient as UIA
            el = screen._client().GetFocusedElement()
            if el is None or el.GetCurrentPropertyValue(screen.P_PASSWORD):
                return None
            role = el.CurrentControlType
            if role not in (UIA.UIA_EditControlTypeId, UIA.UIA_DocumentControlTypeId, UIA.UIA_ComboBoxControlTypeId):
                return None
            try:
                if el.GetCurrentPropertyValue(30046) and (el.CurrentClassName or "") not in ("_WwG",):      # read-only: a web page's own text, a label.
                    return None                                                                     # (Word's page says read-only too, and isn't)
            except Exception:
                pass
            tp = None
            try:
                tp = el.GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern)
            except Exception:
                tp = None
            if role == UIA.UIA_DocumentControlTypeId and tp is not None:
                try:                                                     # a read-only page: its selection can't take a caret
                    if tp.SupportedTextSelection == 0:
                        return None
                except Exception:
                    pass
            return cls(el, tp, str(el.GetCurrentPropertyValue(30045) or ""))
        except Exception:
            return None

    def text(self):
        if self.tp is not None:
            try:
                return self.tp.DocumentRange.GetText(-1) or ""
            except Exception:
                pass
        try:
            return str(self.el.GetCurrentPropertyValue(30045) or "")
        except Exception:
            return self.value

    def caret(self):
        """Characters before the cursor (or the selection's start), counted the way text() counts them."""
        if self.tp is None:
            return None
        try:
            from comtypes.gen import UIAutomationClient as UIA
            sel = self.tp.GetSelection()
            if not sel or sel.Length == 0:
                return None
            r = self.tp.DocumentRange.Clone()
            r.MoveEndpointByRange(UIA.TextPatternRangeEndpoint_End, sel.GetElement(0), UIA.TextPatternRangeEndpoint_Start)
            return len(r.GetText(-1) or "")
        except Exception:
            return None

    def selected(self):
        try:
            sel = self.tp.GetSelection()
            return sel.GetElement(0).GetText(-1) if sel and sel.Length else ""
        except Exception:
            return ""

    def select(self, a, b):
        """Select characters a..b of text(). True when the selection read back is exactly those characters."""
        if self.tp is None:
            return False
        from comtypes.gen import UIAutomationClient as UIA
        text = self.text(); want = text[a:b]
        for shift in (lambda n: n, lambda n: n - text[:n].count("\r\n")):     # some boxes count a line break as one character
            try:
                r = self.tp.DocumentRange.Clone()
                r.MoveEndpointByRange(UIA.TextPatternRangeEndpoint_End, r, UIA.TextPatternRangeEndpoint_Start)
                s, e = shift(a), shift(b)
                if s:
                    r.Move(UIA.TextUnit_Character, s)
                if e - s:
                    r.MoveEndpointByUnit(UIA.TextPatternRangeEndpoint_End, UIA.TextUnit_Character, e - s)
                r.Select()
                got = self.selected()
                if got == want or got.replace("\r\n", "\n").replace("\r", "\n") == want.replace("\r\n", "\n").replace("\r", "\n"):
                    return True
            except Exception:
                continue
        return False


def diff(old, new):
    """The one stretch that changed: (start, end in old, what goes there)."""
    p = 0
    while p < min(len(old), len(new)) and old[p] == new[p]:
        p += 1
    s = 0
    while s < min(len(old), len(new)) - p and old[len(old) - 1 - s] == new[len(new) - 1 - s]:
        s += 1
    return p, len(old) - s, new[p:len(new) - s]


def dictated(text, marks):
    """Dictation: addresses first ("sam period lee at gmail dot com"), kept whole while the spoken marks ("comma",
    "period") become punctuation, so an address never turns into "gmail. Com"."""
    out = addresses(text or "")
    keep = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<![\w])@[\w.]*\w", out)
    for i, k in enumerate(keep):
        out = out.replace(k, f"⁣{i}⁣", 1)
    out = marks(out)
    for i, k in enumerate(keep):
        out = out.replace(f"⁣{i}⁣", k, 1)
    return out


def spaced(text, box):
    """A space in front of typed words when the cursor sits right after a word or a sentence's last mark."""
    if not text or not box or text[:1].isspace() or not re.match(r"[\w@\"'(]", text):
        return text
    try:
        before = box.text(); at = box.caret()
        if at is None or at == 0:
            return text
        if box.selected():
            return text                                 # typing over a selection replaces it
        prev = before[at - 1:at]
        return (" " + text) if prev and (prev.isalnum() or prev in ".!?,;:)\"'") else text
    except Exception:
        return text


def rect_of(el_box, a, b):
    """Where characters a..b of a text box are on the screen: (left, top, right, bottom), or None."""
    if hasattr(el_box, "rect"):                            # a Mac's box answers for itself
        return el_box.rect(a, b)
    try:
        from comtypes.gen import UIAutomationClient as UIA
        r = el_box.tp.DocumentRange.Clone()
        r.MoveEndpointByRange(UIA.TextPatternRangeEndpoint_End, r, UIA.TextPatternRangeEndpoint_Start)
        if a: r.Move(UIA.TextUnit_Character, a)
        r.MoveEndpointByUnit(UIA.TextPatternRangeEndpoint_End, UIA.TextUnit_Character, max(1, b - a))
        vals = list(r.GetBoundingRectangles() or [])
        if len(vals) < 4:
            return None
        boxes = [(vals[i], vals[i + 1], vals[i] + vals[i + 2], vals[i + 1] + vals[i + 3]) for i in range(0, len(vals) - 3, 4)]
        return (min(x[0] for x in boxes), min(x[1] for x in boxes), max(x[2] for x in boxes), max(x[3] for x in boxes))
    except Exception:
        return None


def window_box(hwnd):
    """The main document or edit box of a window as a Box, focused or not (for finding where a paragraph is)."""
    if P.name == "mac":
        try:
            from platforms.mac import textbox
            return textbox.window_box(hwnd)
        except Exception:
            return None
    try:
        import ctypes, screen
        from comtypes.gen import UIAutomationClient as UIA
        uia = screen._client(); root = uia.ElementFromHandle(ctypes.c_void_p(hwnd)); best = None
        for ct in (UIA.UIA_DocumentControlTypeId, UIA.UIA_EditControlTypeId):
            els = root.FindAll(UIA.TreeScope_Descendants, uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, ct))
            for i in range(min(els.Length, 6)):
                e = els.GetElement(i)
                try:
                    tp = e.GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern)
                    n = len(tp.DocumentRange.GetText(20000) or "")
                    if best is None or n > best[0]: best = (n, Box(e, tp, ""))
                except Exception:
                    continue
            if best: break
        return best[1] if best else None
    except Exception:
        return None

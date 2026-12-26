"""Moving words between apps by voice, with no AI (summaries need the model you connected).

    cut all of this and paste it into Gmail        everything in this window -> a new Gmail message
    copy everything into Word                      -> the end of the Word document (a blank one if Word is just opening)
    move what I wrote into a new Notepad           -> a new Notepad tab
    copy the second paragraph                      that paragraph -> the clipboard and My clips
    cut the last paragraph                         Word and Notepad (other apps: copied, and said so)
    grab paragraph 3 and paste it into Claude      -> Claude's message box, not sent
    summarize this                                 spoken, and put on the clipboard and in My clips
    summarize this page and paste it into Gmail    -> a new Gmail message
    paste it into Teams                            what is on the clipboard -> Teams

Every cut is also kept in My clips first, so nothing is lost if the other app is slow. Nothing is ever sent:
it stops in the message box for you to read, and "send it" still asks for a yes.
"""
import re
import time

import clips
import hands
import screen
import zoomer
from platforms import P

ORD = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
       "fifth": 5, "5th": 5, "five": 5, "sixth": 6, "6th": 6, "six": 6, "seventh": 7, "7th": 7, "seven": 7, "eighth": 8, "8th": 8, "eight": 8,
       "ninth": 9, "9th": 9, "nine": 9, "tenth": 10, "10th": 10, "ten": 10, "last": -1, "final": -1, "second to last": -2, "next to last": -2,
       "penultimate": -2, "second last": -2}
_ORDS = "|".join(sorted((re.escape(k) for k in ORD), key=len, reverse=True))

_ALL = (r"(?:(?:all|everything)(?: (?:of )?(?:this|that|it|the text|my (?:text|note|notes|writing|words)))?(?: (?:text|note|notes|words|writing))?"
        r"|the (?:whole|entire) (?:thing|note|document|page|text|paragraph)|all (?:of )?the text|(?:the|this|my) (?:text|note|notes|words|writing|document)|what i (?:just )?(?:wrote|said|typed|dictated))")
_PARA = r"(?:the )?(?:(?P<ord>" + _ORDS + r") paragraph|paragraph (?:number )?(?P<num>\d+|one|two|three|four|five|six|seven|eight|nine|ten))"
_PAGE = r"(?:(?:this|the|that) (?:page|document|doc|article|email|e-mail|message|text|note|thread|chat|conversation|file|pdf|website|site|post)|this|that|it)"
_VERB = r"(?P<verb>cut|copy|grab|take|clip|move|transfer|send|put|summari[sz]e|sum up|give me a summary of|make a summary of|write a summary of|summary of)"

HEAD = re.compile(r"^(?:select (?:all|everything)(?: of (?:it|this))?[, ]+(?:and )?(?:then )?)?" + _VERB + r"(?: me)?"
                  r"(?: (?P<what>" + _ALL + r"|" + _PARA + r"|" + _PAGE + r"))?(?: out| over| up)?$", re.I)
TAIL = re.compile(r"(?:[, ]+(?:and )?(?:then )?(?:paste|put|drop|stick|move|place|send|e-?mail|add|type)(?: it| that| them| this| the summary| the text| all| that paragraph| it all)?)?"
                  r" (?:into|in|to|onto|over to|in to|from) (?:an? |the |my )?(?P<new>new |blank |fresh )?(?P<target>[a-z0-9][a-z0-9 .'&+-]*?)"
                  r"(?: app| window| doc| document| file| message| draft| chat| box| tab| note)?$", re.I)
PASTE_INTO = re.compile(r"^(?:paste|put|drop)(?: it| that| this| them| what i copied| the clipboard| text| the text| the following(?: text)?| all(?: of)? (?:it|the text)| everything| the copied text)? (?:in|into|in to|to) (?:an? |the |my )?(?P<new>new |blank |fresh )?"
                        r"(?P<target>[a-z0-9][a-z0-9 .'&+-]*?)(?: app| window| doc| document| file| message| draft| chat| box| tab| note)?$", re.I)
MAILWORDS = re.compile(r"^(?:gmail|g-mail|g mail|e-?mail|mail|email in gmail|gmail message)$", re.I)
NOT_APPS = re.compile(r"^(?:my clips|clips|the clipboard|clipboard|my clip shelf|the left|the right|the middle|the corner|the top|the bottom|the screen|"
                      r"full screen|my other monitor|the other monitor|the trash|the recycle bin|a folder|the folder|my documents|documents|downloads)$", re.I)
SUMMARY = re.compile(r"^(?:summari[sz]e|sum up|give me a summary of|make a summary of|write a summary of|summary of)$", re.I)


# A sentence, a bullet, or a paragraph picked by position or by its words: "copy the sentence that starts with the river
# runs", "grab the third bullet", "copy the last sentence", "copy the paragraph that mentions pricing".
_UNIT = re.compile(r"^(?P<verb>copy|cut|grab|clip|take)(?: me)? (?:the |that |a )?"
                   r"(?:(?P<ord>" + _ORDS + r") (?P<u1>sentence|bullet(?: point)?|paragraph|line)"
                   r"|(?P<u2>sentence|bullet(?: point)?|paragraph|line) (?:number )?(?P<num>\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
                   r"|(?P<u3>sentence|bullet(?: point)?|paragraph|line) (?:that |which )?(?:starts?|begins?|starting|beginning) with (?:the words? )?[\"']?(?P<starts>.+?)[\"']?"
                   r"|(?P<u4>sentence|bullet(?: point)?|paragraph|line) (?:that |which )?(?:has|have|with|containing|contains|mentions|mentioning|about|says|saying|that says) (?:the words? |the phrase )?[\"']?(?P<has>.+?)[\"']?)$", re.I)


def parse_unit(p):
    """{verb, what: 'unit', unit, n, starts, has, target, new} for a sentence / bullet / paragraph pick, else None."""
    tail = None
    for t in TAIL.finditer(p):
        tail = t
    head = (p[:tail.start()] if tail else p).strip()
    m = _UNIT.match(head)
    if not m and tail:
        tail, m = None, _UNIT.match(p)
    if not m:
        return None
    unit = (m.group("u1") or m.group("u2") or m.group("u3") or m.group("u4")).lower().split()[0]
    if unit == "paragraph" and (m.group("ord") or m.group("num")) and not (m.group("starts") or m.group("has")):
        return None                                                # the plain "second paragraph" keeps its own, tested path
    n = None
    if m.group("ord") or m.group("num"):
        key = (m.group("ord") or m.group("num")).lower(); n = int(key) if key.isdigit() else ORD.get(key)
    target = tail.group("target").strip().lower() if tail else ""
    if target and NOT_APPS.match(target):
        return None
    return {"verb": "cut" if m.group("verb").lower() == "cut" else "copy", "what": "unit", "unit": unit, "n": n, "starts": (m.group("starts") or "").strip(),
            "has": (m.group("has") or "").strip(), "para": None, "target": target, "new": bool(tail and tail.group("new"))}


def sentences(text):
    """The sentences of some text, each on one line with single spaces. Lines and bullets that end without a full stop count as one each."""
    out = []
    for block in paragraphs(text):
        flat = re.sub(r"\s+", " ", block).strip()
        for part in re.split(r"(?<=[.!?])[\"')\]]?\s+(?=[\"'(\[]?[A-Z0-9])", flat):
            part = part.strip()
            if part:
                out.append(part)
    return out


_BULLET = re.compile(r"^\s*(?:[-*\u2022\u25aa\u25cf\u00b7\u2023\u2043\u25e6]|\d{1,2}[.)]|[a-z][.)])\s+(?P<t>.+)$")


def bullets(text):
    """The bulleted or numbered items, their marks taken off."""
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return [re.sub(r"\s+", " ", m.group("t")).strip() for m in (_BULLET.match(l) for l in t.split("\n")) if m]


def prose(blocks):
    """A web page's own paragraphs: the blocks that read as sentences, not menus, buttons and links."""
    keep_ = [b for b in blocks if len(b.split()) >= 8 and re.search(r"[.!?][\"')\]]?$", b.strip())]
    return keep_ or blocks


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", (s or "").lower())).strip()


def pick_unit(text, req, web=False):
    """(the text, a label) for a sentence / bullet / paragraph pick, or (None, why not)."""
    unit = req["unit"]
    if web and unit == "sentence":
        text = "\n\n".join(prose(paragraphs(text)))            # a web page's sentences come from its prose, not its menus and footer links
    items = sentences(text) if unit == "sentence" else bullets(text) if unit == "bullet" else (prose(paragraphs(text)) if web else paragraphs(text)) if unit == "paragraph" else \
        [l.strip() for l in (text or "").splitlines() if l.strip()]
    if unit == "paragraph":
        items = [re.sub(r"[ \t]+", " ", b).strip() for b in items]
    if not items:
        return None, f"I can't find any {unit}s here."
    if req["starts"]:
        want = _norm(req["starts"])
        hits = [i for i, x in enumerate(items) if _norm(x).startswith(want)]
        if not hits:
            hits = [i for i, x in enumerate(items) if want and want in _norm(x)[:len(want) + 25]]
        if not hits:                                                # misheard ("text each tool" for "test each tool"): close enough counts
            import difflib
            hits = [i for i, x in enumerate(items) if difflib.SequenceMatcher(None, want, _norm(x)[:len(want)]).ratio() >= 0.8]
        if not hits:
            return None, f"No {unit} here starts with \u201c{req['starts']}\u201d."
        i = hits[0]; return items[i], f"the {unit} that starts \u201c{' '.join(items[i].split()[:5])}\u201d"
    if req["has"]:
        want = _norm(req["has"])
        hits = [i for i, x in enumerate(items) if re.search(r"\b" + re.escape(want) + r"\b", _norm(x))]
        if not hits:
            return None, f"No {unit} here has \u201c{req['has']}\u201d in it."
        i = hits[0]; return items[i], f"the {unit} with \u201c{req['has']}\u201d" + (f" (the first of {len(hits)})" if len(hits) > 1 else "")
    n = req["n"] or 1
    i = n - 1 if n > 0 else len(items) + n
    if not 0 <= i < len(items):
        return None, f"There {'is' if len(items) == 1 else 'are'} only {len(items)} {unit}{'s' if len(items) != 1 else ''} here."
    return items[i], f"{unit} {i + 1}" if n > 0 else f"the last {unit}" if n == -1 else f"{unit} {i + 1}"


_SPAN = re.compile(r"^(?:copy|grab|get|take|highlight|select)(?: me)? (?:the |that |a )?(?:text|words|part|bit|line|passage|sentences?)? ?(?:that |which )?"
                   r"(?:says|starts with|starting with|begins with|beginning with|from|that starts with)\s+[\"']?(?P<start>.+?)[\"']?,?\s+(?:all the way |right |just )?(?:to|through|until|up to|till|thru)\s+(?:the )?"
                   r"(?P<end>(?P<n>first|second|third|fourth|fifth|\d+(?:st|nd|rd|th)?) (?:period|full stop|dot|sentence)|end(?: of (?:the |that |this )?(?P<unit>sentence|paragraph|comment|line))?|word\s+[\"']?(?P<word>[\w'-]+)[\"']?)$", re.I)
_NTH = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def _tidy_ask(p):
    """Speech to the shape the patterns expect: fillers off the front, "starts by" = "starts with", a trailing "copy that entire
    paragraph" folded in, "into a notepad, a new notepad" = "into a new notepad", "get" = "copy"."""
    p = re.sub(r"^(?:(?:ok|okay|great|alright|so|now|actually|just|uh|um|will you|can you|could you|would you|please|yes|yeah)[,.!]?\s+)+", "", p, flags=re.I)
    p = re.sub(r"\b(start(?:s|ing)?|begin(?:s|ning)?) by\b", r"\1 with", p, flags=re.I)
    tail = re.search(r"[.?!,]?\s+(?:and )?(?:then )?(?:just )?copy (?:that|the|this|it)(?: entire| whole| full)?(?: paragraph| sentence| text| thing| comment)?$", p, re.I)
    if tail:
        p = re.sub(r"^(?:get|grab|find|take)\b", "copy", p[:tail.start()].strip(), flags=re.I)
    p = re.sub(r"\b(into|in|to) (?:a |the )?(\w+),? (?:a |an )?(?:entirely |brand |completely )?new \2\b", r"\1 a new \2", p, flags=re.I)
    p = re.sub(r"\b(?:an |a )?(?:entirely|brand|completely) new\b", "a new", p, flags=re.I)
    return p.strip(" ,.!?")


def pick_span(text, req):
    """The words from a spoken start ("test each tool", heard as "text each tool") to a spoken end ("the second period",
    "the end of the paragraph", "the word board"). (text, label) or (None, why not)."""
    import difflib
    flat = re.sub(r"[ \t]+", " ", (text or "").replace("\r", "\n"))
    words = list(re.finditer(r"\S+", flat)); norm = [_norm(w.group()) for w in words]
    want = [_norm(w) for w in req["start"].split() if _norm(w)][:5]
    if not want:
        return None, "Say the words it starts with."
    best, at = 0.0, None
    for i in range(len(norm) - len(want) + 1):
        score = sum(difflib.SequenceMatcher(None, a, b).ratio() for a, b in zip(want, norm[i:i + len(want)])) / len(want)
        if score > best:
            best, at = score, i
    if at is None or best < 0.72:
        return None, f"I can't find words starting \u201c{req['start']}\u201d here."
    begin = words[at].start(); rest = flat[begin:]
    if req.get("word"):
        m = re.search(r"\b" + re.escape(req["word"]) + r"\b[\w'-]*[.!?,]?", rest, re.I)
        stop = m.end() if m else None
    elif req.get("unit") in ("paragraph", "comment") or (req.get("end") or "").lower() == "end":
        m = re.search(r"\n\s*\n|\n(?=\S)", rest); stop = m.start() if m else len(rest)
    elif req.get("unit") in ("sentence", "line"):
        m = re.search(r"[.!?](?=\s|$)" if req["unit"] == "sentence" else r"\n", rest); stop = m.end() if m else len(rest)
    else:
        n = req.get("n") or 1; stop = None
        for k, m in enumerate(re.finditer(r"[.!?](?=[\s\"')\]]|$)", rest), 1):
            if k == n:
                stop = m.end(); break
    if not stop:
        return None, "I found where it starts, but not where you said it ends."
    out = re.sub(r"\s+", " ", rest[:stop]).strip()
    return out, f"the words from \u201c{' '.join(out.split()[:4])}\u201d"


def parse(plain):
    """{verb, what, para, target, new} for a request this module handles, else None. Said with a false start ("highlight
    this, uh... actually just copy the text that says..."), the last sentence that is a request counts."""
    whole = _parse_one(plain)
    if whole:
        return whole
    parts = [x for x in re.split(r"(?<=[.!?])\s+", plain.strip()) if x.strip()]
    for part in reversed(parts[1:] if len(parts) > 1 else []):
        got = _parse_one(re.sub(r"^(?:actually|no|sorry|i mean|rather|instead)[,.]?\s+", "", part.strip(), flags=re.I))
        if got:
            return got
    return None


# Where the words come from, said as the window in front: "take all the text in the text editor and paste it into a new
# Notepad", "copy everything here into Notepad". They always come from the window in front, so this part is dropped (2026-12-20).
_FROM_HERE = re.compile(r"(?<=\S)\s+(?:(?:in|from|on|inside|out of) (?:the |this |that |my )?(?:text ?editor|editor|text ?box|box|text ?field|field|"
                        r"text ?area|window|app|page|screen)|here|over here|on (?:the )?screen)(?=\s|,|$)", re.I)


def _parse_one(plain):
    p = _tidy_ask(re.sub(r"[.!?]+$", "", plain.strip()).strip())
    if re.match(_VERB + r"\b", p, re.I):
        p = _FROM_HERE.sub("", p, count=1)
    m = _SPAN.match(p)
    if m:
        n = m.group("n"); n = (int(re.sub(r"\D", "", n)) if n and n[0].isdigit() else _NTH.get((n or "").lower())) if n else None
        return {"verb": "copy", "what": "span", "start": m.group("start"), "end": m.group("end"), "n": n, "unit": (m.group("unit") or "").lower(),
                "word": m.group("word") or "", "para": None, "target": "", "new": False}
    u = parse_unit(p)
    if u:
        return u
    m = PASTE_INTO.match(p)
    if m and not NOT_APPS.match(m.group("target").strip()):
        return {"verb": "paste", "what": "clipboard", "para": None, "target": m.group("target").strip().lower(), "new": bool(m.group("new"))}
    tail = None
    for t in TAIL.finditer(p):
        tail = t                                                   # the last "into X" is where it goes
    h = HEAD.match((p[:tail.start()] if tail else p).strip())
    if not h and tail:
        tail, h = None, HEAD.match(p)                              # "the second to last paragraph": that "to" was not a place
    if not h:
        return None
    verb = h.group("verb").lower()
    summary = bool(SUMMARY.match(verb))
    what = (h.group("what") or "").lower()
    target = tail.group("target").strip().lower() if tail else ""
    if target and NOT_APPS.match(target):
        return None
    para = None
    if h.group("ord") or h.group("num"):
        key = (h.group("ord") or h.group("num")).lower()
        para = ORD.get(key) if not key.isdigit() else int(key)
        what = "para"
    elif re.match(_ALL + "$", what, re.I):
        what = "all"
    elif what:
        what = "this"
    if summary:
        what = what or "this"
    elif what == "this" or not what:
        if not target:
            return None                                            # "copy this", "cut that": the ordinary keys, not this
        what = "selection"
    if verb in ("send", "put", "move", "take", "transfer") and what in ("all", "selection") and not target:
        return None                                                # "move all" with nowhere to go is not about text
    if verb in ("send", "put", "move", "take", "transfer") and what == "selection" and not re.search(r"\b(?:text|words|writing|note|paragraph|summary)\b", p, re.I):
        return None                                                # "send it to Sam", "move it to the left": not ours
    kind = "summary" if summary else ("cut" if verb in ("cut", "move", "take", "transfer", "send", "put") else "copy")
    return {"verb": kind, "what": what, "para": para, "target": target, "new": bool(tail and tail.group("new"))}


def resolve(target):
    """'gmail' for mail, an app name for an app we can find or start, or None."""
    t = target.lower().strip()
    if MAILWORDS.match(t) or re.search(r"\bgmail\b", t):
        return "gmail"
    import apps
    if screen.match_window(t) or apps.find(t):
        return t
    try:
        import freefall
        fav = freefall.favourite(t)
        if fav:
            return fav
    except Exception:
        pass
    return None


# ------------------------------------------------------------------ reading the words in a window
def _copy_keys(hwnd, keys, cut=False):
    """Press keys that copy (or cut) and return what landed on the clipboard; the clipboard is put back unless cut=True
    and the caller wants the text kept there."""
    before = hands.clip_snapshot()
    for attempt in range(2):                                     # a busy app (Word with a document just opened) can miss the first try
        screen.activate(hwnd); time.sleep(0.25 + 0.5 * attempt)
        if screen.foreground_window() != hwnd and attempt == 0:
            continue
        start = clips.seq(); clips.quiet_until = time.time() + 4
        for k in keys:
            hands.press(k); time.sleep(0.12 + 0.1 * attempt)
        for _ in range(30):
            time.sleep(0.05)
            if clips.seq() != start:
                time.sleep(0.1)
                return hands._clip_text(), before
    return None, before


def uia_text(hwnd):
    """The words of the window's main document or edit box, line breaks and all, read through Windows' accessibility
    layer: no keys pressed, nothing selected. '' when the app does not offer it."""
    if P.name == "mac":
        import edits
        box = edits.window_box(hwnd)
        return box.text().replace("\r\n", "\n").replace("\r", "\n") if box else ""
    try:
        import ctypes
        from comtypes.gen import UIAutomationClient as UIA
        uia = screen._client(); root = uia.ElementFromHandle(ctypes.c_void_p(hwnd)); best = ""
        for ct in (UIA.UIA_DocumentControlTypeId, UIA.UIA_EditControlTypeId):
            els = root.FindAll(UIA.TreeScope_Descendants, uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, ct))
            for i in range(min(els.Length, 4)):
                try:
                    tp = els.GetElement(i).GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern)
                    t = tp.DocumentRange.GetText(-1) or ""
                    if len(t.strip()) > len(best.strip()):
                        best = t
                except Exception:
                    continue
            if best.strip():
                break
        return best.replace("\r\n", "\n").replace("\r", "\n")
    except Exception:
        return ""


def all_text(st, hwnd, cut=False):
    """Everything in the window: the page itself for a browser, the document's own text through accessibility (no keys),
    else select all and copy (or cut). Reading never presses keys when the app can be read: a dropped Ctrl once typed a
    plain "a" into a note (2026-12-17)."""
    if not cut and screen.is_browser(hwnd):
        text = st.page_text(hwnd)
        if text and text.strip():
            return text
    if not cut:
        text = uia_text(hwnd)
        if text.strip():
            return text
    text, before = _copy_keys(hwnd, ["ctrl+a", "ctrl+x" if cut else "ctrl+c"])
    if not cut:
        hands.press("ctrl+home")                                  # nothing left selected
        if before: hands.clip_restore(before)
    return text


def paragraphs(text):
    """The paragraphs of some text: blocks between blank lines, or single lines when there are no blank lines."""
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", t) if b.strip()]
    if len(blocks) <= 1:
        blocks = [b.strip() for b in t.split("\n") if b.strip()]
    return blocks


def pick(blocks, n):
    if not blocks:
        return None, None
    i = n - 1 if n > 0 else len(blocks) + n
    if 0 <= i < len(blocks):
        return blocks[i], i + 1
    return None, None


def _is_word(hwnd):
    return screen._class(hwnd) == "OpusApp" or bool(re.search(r"\bword\b", screen.window_title(hwnd), re.I))


def _is_notepad(hwnd):
    return screen._class(hwnd) == "Notepad" or screen.window_title(hwnd).rstrip().endswith(("Notepad", "- TextEdit"))


def cut_paragraph(st, hwnd, text_all, blocks, idx):
    """Take paragraph idx (1-based) out of the document. Word: selected with its own paragraph keys and cut, after checking
    the selection is that paragraph. Notepad: the whole note is rewritten without it (Ctrl+Z brings it back). Else None."""
    want = blocks[idx - 1]
    if _is_word(hwnd):
        screen.activate(hwnd); time.sleep(0.2)
        keys = ["ctrl+home"] + ["ctrl+down"] * (idx - 1) + ["ctrl+shift+down"]
        got, before = _copy_keys(hwnd, keys + ["ctrl+c"])
        if not got or re.sub(r"\s+", " ", got).strip() != re.sub(r"\s+", " ", want).strip():
            hands.press("ctrl+home")
            if before: hands.clip_restore(before)
            return None                                           # the selection was not that paragraph: copy instead
        hands.press("ctrl+x"); time.sleep(0.15)
        return want
    if _is_notepad(hwnd):
        rest = [b for i, b in enumerate(blocks) if i != idx - 1]
        sep = "\n\n" if re.search(r"\n\s*\n", text_all.replace("\r\n", "\n")) else "\n"
        screen.activate(hwnd); time.sleep(0.2)
        hands.press("ctrl+a"); time.sleep(0.1)
        if rest:
            hands.paste_text(sep.join(rest))
        else:
            hands.press("delete")
        return want
    return None


# ------------------------------------------------------------------ putting words somewhere
def keep(text, src):
    try:
        clips.add_text(text, src)
    except Exception:
        pass


def to_clipboard(text):
    clips.quiet_until = time.time() + 2
    return hands._clip_set(hands.CF_TEXT, text.replace("\r\n", "\n").replace("\n", "\r\n"), private=False)


def into_gmail(st, text):
    """Into a new Gmail message, only in the account set in "gmail_account" when there is one: compose opens with that
    account chosen, and nothing is pasted unless the page shows it. Never sent, no recipients."""
    import urllib.parse
    try:
        import freefall
        acct = str(freefall.load_settings().get("gmail_account") or "").strip()
    except Exception:
        acct = ""
    mine = lambda t: bool(re.search(r"\bgmail\b", t, re.I)) and (not acct or acct.lower() in t.lower())
    hwnd = next((h for h, t in screen.list_windows() if mine(t)), None)
    if hwnd:
        screen.activate(hwnd); st.forced = hwnd; time.sleep(0.5)
    else:
        zoomer.bubble("Opening Gmail", "working", ttl=15)
        url = (f"https://mail.google.com/mail/?authuser={urllib.parse.quote(acct)}#inbox?compose=new" if acct else "https://mail.google.com/mail/u/0/#inbox?compose=new")
        hwnd = st.open_url(url)
        for _ in range(50):
            hwnd = next((h for h, t in screen.list_windows() if mine(t)), None) or hwnd
            if hwnd and mine(screen.window_title(hwnd)):
                break
            time.sleep(0.3)
        if not hwnd:
            return "Gmail didn't open. The words are safe in your clips: say paste the last clip, in a new message."
        if acct and not mine(screen.window_title(hwnd)):
            return f"Gmail opened, but not in {acct}, so I didn't paste anything. The words are in your clips."
        st.forced = hwnd
    # Always a NEW message: an earlier draft that is still open is never added to. Note the message boxes already open,
    # press Compose, and use only a box that was not there before (a fresh Gmail page opened on compose=new has one ready).
    BODY = ("message body", "page 1 content")
    is_body = lambda e: e["role"] in ("edit", "document") and e["name"].lower().startswith(BODY)
    time.sleep(1.0)
    before_bodies = [tuple(e["rect"]) for e in screen.read(hwnd) if is_body(e)]
    box = None
    start, els = st.mail_part(hwnd, ("compose", "new mail", "new email", "new message"), ("button", "splitbutton", "menuitem", "link"), wait=4.0)
    if start is not None:
        out = st.execute({"do": "click", "id": start["id"], "risky": False}, els)
        if out.startswith(("cancelled", "failed", "refused")):
            return "Stopped."
        end = time.time() + 7
        while time.time() < end and box is None:
            time.sleep(0.3)
            fresh = [e for e in screen.read(hwnd) if is_body(e) and tuple(e["rect"]) not in before_bodies]
            box = max(fresh, key=lambda e: e["rect"][0]) if fresh else None      # Gmail opens the new one on the right and slides older drafts left
    if box is None and len(before_bodies) == 1 and not start:
        box, els = st.mail_part(hwnd, BODY, ("edit", "document"), wait=2.0)           # a page opened straight on a new message
    if box is None:
        return "I couldn't open a new message in Gmail. The words are in your clips: say paste the last clip."
    if acct and not mine(screen.window_title(hwnd)):
        return f"This Gmail is not {acct}, so I didn't paste anything. The words are in your clips."
    l, t, r, b = box["rect"]; hands.glide_to((l + r) // 2, t + min(60, (b - t) // 2), 0.15); hands.click(); time.sleep(0.3)
    zoomer.bubble("Pasting into the email", "working", ttl=10)
    if not hands.paste_text(text):
        return "The clipboard was busy. The words are in your clips: say paste the last clip."
    return None


def into_app(st, name, text, new=False):
    """Switch to (or start) the app and paste where its cursor is. Documents get the words at the end; a new one when asked."""
    if new and P.name == "mac" and re.fullmatch(r"notepad|textedit", name.strip(), re.I):
        h = P.new_note()
        if not h: return "TextEdit didn't open. The words are in your clips: say paste the last clip, when you're there."
        st.forced = h
        return None if hands.paste_text(text) else "The clipboard was busy. The words are in your clips: say paste the last clip."
    out = st.open_app(name)
    if str(out).startswith("failed"):
        return f"I couldn't open {name}. The words are in your clips: say paste the last clip, when you're there."
    hwnd = st.forced or screen.foreground_window()
    screen.activate(hwnd); time.sleep(0.6)
    title = screen.window_title(hwnd)
    if _is_word(hwnd) and not re.search(r" - (?:word|microsoft word)\b", title, re.I) and re.match(r"^\s*(?:microsoft )?word\s*$", title, re.I):
        hands.press("escape"); time.sleep(1.2)                    # Word's start screen: Esc opens a blank document
    elif new:
        hands.press("ctrl+n"); time.sleep(0.8)
    elif _is_word(hwnd) or _is_notepad(hwnd):
        hands.press("ctrl+end"); time.sleep(0.1)
        hands.press("enter")                                      # after what is already there, on a line of its own
    zoomer.bubble(f"Pasting into {name}", "working", ttl=10)
    if not hands.paste_text(text):
        return "The clipboard was busy. The words are in your clips: say paste the last clip."
    return None


def deliver(st, target, text, new=False):
    if target == "gmail":
        return into_gmail(st, text)
    return into_app(st, target, text, new)


def _place(target):
    return "a new Gmail message" if target == "gmail" else target


# ------------------------------------------------------------------ one entry point
def handle(st, plain, command):
    req = parse(plain)
    if not req:
        return False
    target = None
    if req["target"]:
        req["target"] = re.sub(r"\s+(?:too|as well|also|again)$", "", req["target"].strip(), flags=re.I)     # "paste it into Notepad too"
        target = resolve(req["target"])
        if not target:
            return False                                          # somewhere we can't place: leave it to the model
    src = st.window(); src_title = screen.window_title(src) if src else ""
    src_name = re.split(r"\s+[-|–—]\s+", src_title)[-1][:40] if src_title else "Text"
    what = {"span": "some words", "unit": "a " + str(req.get("unit", "")), "all": "everything", "para": f"paragraph {req['para']}" if req["para"] and req["para"] > 0 else "the last paragraph" if req["para"] == -1 else "the second to last paragraph",
            "selection": "the selection", "this": "this", "clipboard": "the clipboard"}.get(req["what"], req["what"])
    if req["verb"] == "paste":
        print(f"\n> {command}   (paste the clipboard into {'a new ' if req.get('new') and target != 'gmail' else ''}{_place(target)})")
    elif req["verb"] == "summary":
        print(f"\n> {command}   (summarize {what} in {src_title[:40]!r}{' into ' + _place(target) if target else ''})")
    else:
        print(f"\n> {command}   ({req['verb']} {what} in {src_title[:40]!r}{' into ' + _place(target) if target else ''})")
    if st.dictating is not None:
        st.end_dictation("")
    if st.args.dry_run:
        return True
    ask = st.model_ask() if req["verb"] == "summary" else None
    if req["verb"] == "summary" and ask is None:
        st.say("Summaries need an AI model. Connect one in Settings, under AI and API keys.", "sad"); return True
    if req["verb"] != "paste" and (not src or (target == "gmail" and re.search(r"\bgmail\b", src_title, re.I))):
        st.say("Click into the window with the words first, then say it again.", "sad"); return True

    # 1. the words
    text, label = None, what
    if req["verb"] == "paste":
        text = hands._clip_text() or ""
        if not text.strip():
            st.say("There's nothing on the clipboard to paste.", "sad"); return True
    elif req["what"] == "span":
        whole = all_text(st, src)
        text, label = pick_span(whole or "", req)
        if not text:
            st.say(label, "sad"); return True
        keep(text, src_name)
    elif req["what"] == "unit":
        whole = all_text(st, src)
        text, label = pick_unit(whole or "", req, web=screen.is_browser(src))
        if not text:
            st.say(label, "sad"); return True
        if req["verb"] == "cut":
            req["verb"] = "copy"; label += " (copied: cutting works for whole paragraphs in Word and Notepad)"
        keep(text, src_name)
    elif req["what"] == "para":
        whole = all_text(st, src)
        blocks = paragraphs(whole)
        if screen.is_browser(src):
            blocks = prose(blocks)                              # a web page: its own paragraphs, not the menus and links
        text, n = pick(blocks, req["para"])
        if not text:
            st.say(f"There {'is' if len(blocks) == 1 else 'are'} only {len(blocks)} paragraph{'s' if len(blocks) != 1 else ''} here.", "sad"); return True
        label = f"paragraph {n}"
        if req["verb"] == "cut":
            keep(text, src_name)
            if cut_paragraph(st, src, whole, blocks, n) is None:
                req["verb"] = "copy"; label += " (copied: cutting a paragraph works in Word and Notepad)"
        else:
            keep(text, src_name)
    elif req["what"] == "selection":
        text, before = _copy_keys(src, ["ctrl+x" if req["verb"] == "cut" else "ctrl+c"])
        if not (text or "").strip():
            if before: hands.clip_restore(before)
            text = all_text(st, src, cut=req["verb"] == "cut"); label = "everything"
        if text and text.strip(): keep(text, src_name)
    elif req["what"] == "this" and req["verb"] == "summary":
        sel, before = _copy_keys(src, ["ctrl+c"])
        if before: hands.clip_restore(before)
        text = sel if sel and len(sel.split()) > 25 else all_text(st, src)
    else:
        text = all_text(st, src, cut=req["verb"] == "cut")
        if text and text.strip() and req["verb"] != "summary": keep(text, src_name)
    if not (text or "").strip():
        st.say("There were no words there to take.", "sad"); return True
    st.acted = True

    # 2. a summary, if asked
    if req["verb"] == "summary":
        zoomer.bubble("Summarizing", "thinking", ttl=60)
        try:
            out = ask("Summarize the text below in 3 to 5 short, plain sentences. No heading, no preamble, no bullet points.\n\n" + text[:14000])
        except Exception as e:
            st.say(f"The summary didn't come back ({type(e).__name__}).", "sad"); return True
        summary = (out or "").strip()
        if not summary:
            st.say("The summary came back empty.", "sad"); return True
        keep(summary, "Summary of " + src_name)
        if not target:
            to_clipboard(summary)
            st.say(summary[:700] + " That's on the clipboard and in your clips.", "heard"); return True
        text, label = summary, "the summary"

    # 3. where it goes
    n_words = len(text.split())
    if not target:
        if req["verb"] == "copy" or req["what"] in ("para", "unit", "span"):
            to_clipboard(text)
        st.say(f"{'Cut' if req['verb'] == 'cut' else 'Copied'} {label}, {n_words} word{'s' if n_words != 1 else ''}. It's on the clipboard and in your clips.", "happy")
        return True
    problem = deliver(st, target, text, req["new"])
    if problem:
        st.say(problem, "sad"); return True
    if target == "gmail":
        st.say(f"Put {label} in a new Gmail message, {n_words} words. Add who it's to, then say send it when you're happy with it.", "happy")
    else:
        st.say(f"Pasted {label} into {target}, {n_words} words. Nothing was sent.", "happy")
    return True

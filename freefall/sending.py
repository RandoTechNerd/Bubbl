"""Who a chat message goes to and what it says: did the person say both, or did Bubbl (or an AI using it) work one out?

  The person said who and what     it goes, with no extra question. Bubbl says it is sending it.
  Bubbl or the AI worked it out    each person and message is read back, and nothing goes until they say yes. One yes covers
                                   exactly that list, each message once.

"Message Miriam saying on my way" is the first kind. "Message everybody the status on this task" is the second, and so is a
message in the chat of somebody who wasn't named. When it can't be told, it asks. Rules only: no AI decides this.

Only chats with people. Email, forms, buying and typing to an AI assistant keep the rules they had (Steerer.confirm).
"""
import re

import schedule_do as do
import screen
from platforms import P

ENTER = re.compile(r"^(?:(?:ctrl|control|cmd|command|alt|option|win)\s*\+\s*)?(?:enter|return)$", re.I)
AI = re.compile(r"\b(?:claude|chat ?gpt|gemini|copilot|perplexity|grok|assistant)\b", re.I)
_MORE_CHATS = re.compile(r"\bphone link\b|\bgoogle voice\b|\bmattermost\b|\bviber\b|\bwechat\b|\bfacetime\b", re.I)
_SEARCH = re.compile(r"\b(?:search|find|filter|look up|address|url|to:|recipients?|new (?:chat|conversation)|name or number)\b", re.I)
_BOX = re.compile(r"\b(?:message|chat|reply|dm|text)\b", re.I)
_BUTTON = re.compile(r"\b(?:send|post|submit|reply)\b", re.I)
_YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|send (?:it|them|all)|confirm(?:ed)?|please do|sounds good|looks good|perfect|correct)\b", re.I)
_BUT = re.compile(r"\b(?:but|except|change|not|don'?t|wait|no|instead|first|only|unless|without|hold|skip|remove)\b", re.I)
MOST = 10                       # more than this can't be followed by ear: asked for in smaller groups

# ---------------------------------------------------------------- words
_NUM = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_SPOKEN = {"comma", "period", "colon", "semicolon", "um", "uh", "er", "erm"}                 # said for a mark, or not meant at all
_SMALL = {"a", "an", "the", "and", "that", "so", "hi", "hey", "hello", "just", "okay", "ok"}    # one more or less changes nothing
_SHORT = {"i'm": "i am", "i'll": "i will", "i've": "i have", "it's": "it is", "that's": "that is", "we're": "we are", "we'll": "we will", "you're": "you are", "don't": "do not",
          "can't": "can not", "cannot": "can not", "won't": "will not", "isn't": "is not", "gonna": "going to", "wanna": "want to"}


def words(text):
    t = re.sub(r"\b(?:question mark|exclamation (?:mark|point)|full stop|new (?:line|paragraph))\b", " ", do.norm_text(text).casefold())      # marks said aloud
    out = []
    for w in re.findall(r"[^\W_]+(?:'[^\W_]+)*", t):
        out += [_NUM.get(x, x) for x in _SHORT.get(w, w).split()]
    return [w for w in out if w not in _SPOKEN]


_VERB = r"(?:message|text|dm|ping|tell|ask|remind|let|reply|respond|answer|write|send|shoot|drop|type|say|post)"
_HEAD_END = {"saying", "says", "say", "that", "said", "message", "text", "reply", "type", "write", "send", "know", "with", "reads", "reading", "respond", "answer", "back", "is", "tell", "this", "following", "to"}
_ON = r"(?:(?:on|in|over|via|through|using|from) (?:the )?(?:whats ?app|messenger|slack|(?:microsoft )?teams|discord|telegram|signal|google chat|instagram|linkedin|skype|i?messages?|zoom|chat|app)\b\s*)"
_TAIL = re.compile(r"^(?:" + _ON + r"|please\b\s*|thanks\b\s*|thank you\b\s*|for me\b\s*|now\b\s*|and (?:then )?(?:send|hit|press|click|post|enter)\b.*|(?:send|hit send|press send|press enter|click send)\b.*"
                   r"|(?:and|then) (?:also )?" + _VERB + r"\b.*|to [\w' ]{2,40}$)*$")
# "Send it", "hit send", "go ahead and send that": what is on the screen in front of them, as it stands.
_AS_IS = re.compile(r"^(?:(?:ok|okay|yes|yeah|now|please|go ahead and|just|and|then|hey bubbl|bubbl)[\s,]+)*(?:(?:hit|press|click|tap|push)(?: the)?(?: on)? )?(?:send|submit|enter|return|post)(?: (?:it|this|that|button|key|the (?:message|reply|text)|(?:this|that) (?:message|reply|text)))?(?: (?:now|off|please|for me))*[\s.!]*$", re.I)
# Content they pointed at instead of saying it: "send this to Sam", "paste paragraph 2 into the chat with Sam and send it".
_POINTED = re.compile(r"\b(?:send|forward|share|paste|give|pass|drop|put)\b.{0,20}?\b(?:this|that|it|these|those|(?:my |the )?(?:last |first |second |third )?(?:clip|paragraph|sentence|selection|screen ?shot|picture|photo|link|file|recording)\b(?: \w+)?)\b", re.I)
_MANY = re.compile(r"\b(?:every ?(?:body|one)|all (?:of )?(?:them|my|the|our|\w+s)|each|them|people|others?|the rest|anyone|anybody|whoever|who(?:m)?ever|the (?:team|group|guys|crew|family|gang|staff|class)|my (?:team|family|friends|group|coworkers|colleagues))\b", re.I)
_ONE_GROUP = r"(?:chat|channel|group|thread|server|room)"
_NAMED = re.compile(r"\b(?:message|text|dm|ping|tell|ask|remind|reply to|respond to|answer|write(?: to)?|(?:send|shoot|drop)(?: (?:a|the|my|this|that|it)(?: quick)?(?: message| text| note| reply| dm)?)?(?: over)?(?: to)?|to|let)\s+(?:(?:my|our)\s+)?"
                    r"(?P<who>(?!(?:a|an|the|this|that|it|my|your|me|him|her|them|back|message|saying|say|is|be|do|go)\b)[^\W\d_][\w'-]*)", re.I)
_NOT_A_NAME = {"saying", "that", "message", "text", "reply", "and", "on", "in", "send", "know", "work", "you", "us", "see", "get", "make", "come", "a", "the", "slack", "whatsapp", "teams", "discord", "telegram", "signal", "messenger", "messages"}


def said_it(text, heard, who=()):
    """Are these the person's own words, all of them and nothing else? who: the name words the message goes to, when known: they
    have to belong to this part of the request ("tell Miriam I'm late and tell Sam I'm on the bus"). Gives the rest of the
    request (who it is for, and how), or "" when they aren't."""
    t, h = words(text), words(heard)
    if not t or not h:
        return ""
    names = {w for w in who}
    a = [w for w in t if w not in _SMALL and w not in names] or t
    spots = [i for i, w in enumerate(h) if w == a[0]]
    for start in spots:
        i, ok, last = start, True, start
        for w in a:
            while i < len(h) and h[i] != w and (h[i] in _SMALL or h[i] in names):
                i += 1
            if i >= len(h) or h[i] != w:
                ok = False; break
            last = i; i += 1
        if not ok:
            continue
        end = last + 1
        while end < len(h) and h[end] in _SMALL and end - last <= 1 and t[-1] == h[end]:
            end += 1
        if not _TAIL.match(" ".join(h[end:])):
            continue                                              # they said more than this: "...but don't wait"
        head = h[:start]
        while head and head[-1] in _SMALL - {"that"} and head[-1] in t:
            head = head[:-1]
        if head and not (head[-1] in _HEAD_END or head[-1] in names or re.search(r"\b(?:" + _ON.replace(r"\b\s*", r"\b") + r")$", " ".join(head)) or _name_ends(head)):
            continue
        if names:
            part = " ".join(head); cut = [m.start() for m in re.finditer(r"\b" + _VERB + r"\b(?! (?:saying|that)\b)", part)]
            mine = set(words(part[cut[-1]:] if cut else part)) | _to_whom(h[end:])
            if not mine & names and cut:                          # "message Miriam and say ...": the name sits one verb back, with no other name since
                mine |= set(words(part[cut[-2]:])) if len(cut) > 1 and part[cut[-1]:].split()[0] in ("say", "send", "write", "type", "text", "message", "let") else set()
            if not mine & names:
                continue
        return " ".join(head) + " ... " + " ".join(h[end:])
    return ""


def _to_whom(tail):
    """The names after the message: "... to Miriam on Teams", up to the next thing asked for."""
    m = re.match(r"(?:.*?\b)?to ((?:(?!\b(?:and|then)\b " + _VERB + r"\b).)+)", re.split(r"\b(?:and|then) (?:also )?" + _VERB + r"\b", " ".join(tail))[0])
    return set(m.group(1).split()) if m else set()


def _name_ends(head):
    """Does this end on somebody's name, right after the verb: "tell Miriam", "message Miriam and Sam", "text Miriam Chen"?"""
    part = " ".join(head); m = None
    for m in re.finditer(r"\b(?:message|text|dm|ping|tell|ask|remind|answer|reply to|respond to|write to|write|send|shoot|drop)\b (.{1,40})$", part):
        pass
    if not m:
        return False
    rest = m.group(1).split()
    return len(rest) <= 5 and not any(w in _NOT_A_NAME - {"and", "a", "the"} for w in rest)


def named(heard):
    """The first person the request names, or ""."""
    for m in _NAMED.finditer(do.norm_text(heard)):
        w = m.group("who")
        if w.casefold() not in _NOT_A_NAME:
            return w
    return ""


# ---------------------------------------------------------------- the chat in front
def _title(hwnd):
    t = screen.window_title(hwnd) if hwnd else ""
    try:
        app = P.window_app(hwnd) or ""                             # a Mac: Messages titles its window with the person only
    except Exception:
        app = ""
    return t or "", app


def chat(st, hwnd):
    """The chat app in front ("WhatsApp"), or "" when this isn't a chat with people."""
    t, app = _title(hwnd); both = f"{t} | {app}"
    import freefall as ff
    if ff.MAIL_WINDOWS.search(both) or AI.search(app) or AI.search(re.split(r"\s+[-|\u2013\u2014]\s+", t)[-1] if t else "") or AI.search(t) and not any(re.search(rx, both, re.I) for _, rx in do.CHAT_APPS):
        return ""
    for name, rx in do.CHAT_APPS:
        if re.search(rx, both, re.I):
            return name
    m = _MORE_CHATS.search(both)
    if m:
        return m.group(0).title()
    notes = _notes(st)
    if notes["box"] and _BOX.search(notes["box"]) and not _SEARCH.search(notes["box"]) and notes["typed"]:
        return app or do.app_of(t)                                 # an app not known here, but what was typed went into its message box
    return ""


_NO_NAME = re.compile(r"^(?:\W*\d*\W*|chats?|channels?|dms?|direct messages?|activity|home|inbox|unread|new items?|\d+ new items?|calls?|threads?|google chrome|chrome|microsoft.? edge|edge|firefox|mozilla firefox|safari|brave|opera|arc|personal|profile \d+|work)$", re.I)


def whose(els, title, app, box=None):
    """(the name of the chat that is open, sure). The message box and the window's title are sure; a heading is a hint."""
    if box:
        m = do._BOXNAME.match(do.plain(box["name"])); who = m.group("who") if m else ""
        if who and not do._NOT_WHO.match(who):
            return who, True
    t = re.sub(r"^\(\d+\)\s*", "", do.plain(title))
    for s in re.split(r"\s+[-|\u2013\u2014\u2022\u00b7]\s+|\s*\|\s*", t):
        s = re.sub(r"\s*\((?:channel|dm|direct message|private channel|group)\)\s*$", "", s, flags=re.I).strip()
        if s and not _NO_NAME.match(s) and not any(re.search(rx, s, re.I) for _, rx in do.CHAT_APPS) and s.casefold() != (app or "").casefold():
            return s, True
    seen = do.open_chat(els, "", "\0", box)[1] if els else ""
    return ("" if _NO_NAME.match(seen or "") else seen or ""), False


def _notes(st):
    """What Bubbl has typed and clicked for this request, so it knows whose words are in the box."""
    n = st.__dict__.setdefault("_msg", {"req": None, "typed": [], "box": "", "moved": False, "list": [], "said": ""})
    req = getattr(st, "req_id", 0)
    if n["req"] != req:
        n.update(req=req, typed=[], box="", moved=False, list=[], said="")
    return n


def clicked(st, name, role=""):
    n = _notes(st)
    if role in ("edit", "document", "combobox"):
        n["box"] = name or "box"
    elif not _BUTTON.search(name or ""):
        n["moved"] = True; n["box"] = ""                           # a chat in the list, say: which one was somebody's choice


def typed(st, text):
    n = _notes(st)
    if not _SEARCH.search(n["box"]):
        n["typed"].append(text)


def sent(st):
    n = _notes(st); n["typed"] = []; n["box"] = ""; n["moved"] = False


def _going(st, hwnd, els, box):
    """What will go when Send is pressed: what the box says when it can be read (their own words from before included)."""
    mine = "".join(_notes(st)["typed"]).strip()
    there = do.box_text(hwnd, box) if box else None
    if there and do.norm_text(there) != do.norm_text(mine):
        return there, bool(mine)
    return mine or there or "", bool(mine)


def look(st):
    """The message that is about to go, or None when this isn't one: {"app", "who", "sure", "text", "mine"}."""
    hwnd = screen.foreground_window(); app = chat(st, hwnd)
    if not app:
        return None
    try:
        els = screen.read(hwnd, rich=True)
    except Exception:
        els = []
    box = do.chat_box(els); title, own = _title(hwnd)
    text, mine = _going(st, hwnd, els, box); who, sure = whose(els, title, own or app, box)
    return {"app": app, "who": who, "sure": sure, "text": text, "mine": mine, "hwnd": hwnd}


def is_send(st, combo):
    """Would this key send a message to people? Enter in a search box, or with nothing written, is only a key."""
    if not ENTER.match(combo.strip()):
        return False
    n = _notes(st)
    if _SEARCH.search(n["box"]):
        return False
    m = look(st)
    return bool(m and m["text"])


# ---------------------------------------------------------------- the rule
def given(heard, m):
    """Did the request itself say who and what? m: look()."""
    if _AS_IS.match(do.norm_text(heard)):
        return True                                                # "send it": it is on the screen in front of them
    h = set(words(heard)); who = [w for w in words(m["who"]) if len(w) > 1 and w not in _SMALL]
    hit = [w for w in who if w in h]
    rest = said_it(m["text"], heard, hit) if m["text"] else ""
    group = bool(re.search(r"\b(?:the |my |our )?[\w' -]{2,30} " + _ONE_GROUP + r"\b|#\w", heard, re.I)) and bool(hit)
    if _MANY.search(rest or heard) and not group:                # "...saying everyone is here" is not to everyone
        return False
    if m["who"] and m["sure"]:
        if not hit and (named(heard) or _notes_moved(m)):
            return False                                           # somebody else's chat, or one that was picked for them
        if hit and not group and do.is_group(m["who"], next((s for s in [m["who"].split(",")[0]]), "")):
            if not all(any(w in h for w in words(p)) for p in re.split(r",|&|\band\b", m["who"]) if words(p)):
                return False                                       # "Miriam, Dana" when only Miriam was named
    elif not named(heard) and _notes_moved(m):
        return False
    if rest:
        return True
    return not m["mine"] and bool(_POINTED.search(heard))         # their own content, pointed at; nothing in it was written here


def _notes_moved(m):
    return m.get("moved", False)


def _listed(st, m):
    """The item of a list they said yes to that this message is, or None."""
    for it in _notes(st)["list"]:
        if do.norm_text(it["text"]) == do.norm_text(m["text"]):
            if not m["who"] or not m["sure"] or set(words(it["to"])) & set(words(m["who"])):
                return it
    return None


def label(m):
    return m["who"] or m["app"]


def check(st):
    """Before Send or Enter: None when it isn't a message to people, True when it may go, else the question to ask."""
    m = look(st)
    if not m:
        return None
    m["moved"] = _notes(st)["moved"]
    n = _notes(st); it = _listed(st, m)
    heard = str(getattr(st, "msg_request", "") or getattr(st, "as_heard", "") or "")
    if it is not None:
        n["list"].remove(it); return True                          # each message once
    if not m["text"]:
        return None if not _MANY.search(heard) else f"About to send this in {label(m)}"
    if given(heard, m):
        if n["said"] != label(m):
            n["said"] = label(m); tell(st, f"Sending it to {named_for(m, heard)}.")
        return True
    return f"About to send this to {label(m)}: \u201c{m['text'][:400]}\u201d" + (" and more" if len(m["text"]) > 400 else "")


def named_for(m, heard):
    return m["who"] if m["who"] and m["sure"] else named(heard) or m["app"]


def tell(st, words_):
    try:
        st.say(words_, "working")
    except Exception:
        pass


# ---------------------------------------------------------------- several at once: one list, one yes
def tidy(messages):
    out = []
    for it in messages if isinstance(messages, (list, tuple)) else []:
        if isinstance(it, dict) and str(it.get("to") or "").strip() and str(it.get("text") or "").strip():
            out.append({"to": do.plain(str(it["to"]))[:80], "text": str(it["text"]).strip()})
    return out


def is_yes(answer):
    """A yes to all of it. "Yes, but change Sam's" is not one."""
    return bool(_YES.match(answer or "")) and not _BUT.search(do.norm_text(answer))


def allow(st, items):
    """These may go, each once, exactly as they are."""
    _notes(st)["list"] = [dict(i) for i in items]


def all_given(heard, items):
    rest = [said_it(i["text"], heard, [w for w in words(i["to"]) if w in words(heard)] or ["\0"]) for i in items]
    return bool(items) and all(rest) and not any(_MANY.search(r) for r in rest)


def aloud(items):
    n = len(items)
    return ("I'd send this message. " if n == 1 else f"I'd send {n} messages. ") + " ".join(f"To {i['to']}: \u201c{i['text']}\u201d." for i in items)


def ask_all(st, messages, heard=None):
    """An AI worked out who gets what: read all of it back and ask once. What to tell the AI."""
    items = tidy(messages)
    if not items or len(items) != len(messages):
        return "failed: every message needs \"to\" (one person or chat) and \"text\" (exactly what it will say)"
    if len(items) > MOST:
        return f"failed: too many to follow by ear. Ask about {MOST} at most, send those, then ask about the next ones"
    if all_given(heard if heard is not None else str(getattr(st, "as_heard", "") or ""), items):
        allow(st, items)
        return "go ahead: they said who and what themselves. Send each one exactly as given, with no question"
    whole = getattr(st, "_whole", False); st._whole = True         # Simple replies would keep only the first sentence of the list
    try:
        st.say(aloud(items), "working"); st.finish_speaking(most=120.0)
        ok = st.confirm("Send it" if len(items) == 1 else f"Send all {len(items)}", plain=True)
    finally:
        st._whole = whole
    if not ok:
        return "cancelled: the person did not say yes. Send none of them"
    allow(st, items)
    return "confirmed: send each of these exactly as read out, to that person, once. Anything different is asked about again"

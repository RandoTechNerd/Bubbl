"""What was asked for later, taken apart by rules (no AI): when, and what.

    "in 30 minutes, click the chat with Miriam and respond I'll be right there, and then click send"
    "at 5, open Spotify"   "tomorrow at 9, message Sam on Slack saying good morning"   "send this email in 10 minutes"
    "watch this video until it exports, and as soon as it does, attach it to this email to Dana and click send"
    "when the export finishes, tell me"

parse() gives {"kind": "at" | "done" | "every", ...} or None when the sentence is not about later. plan() gives the job itself:
a chat message, an email, words to say, or any other request in the person's own words. Nothing here looks at the screen.

A time inside the words of a message is part of the message: "tell Miriam I'll be there in 30 minutes" is not for later.
"""
import datetime
import re

import timers

DUR = timers.DUR
_LEAD = re.compile(r"^(?:(?:oh|hey|hi|ok|okay|so|and|now|um+|uh+|yeah|yes|well|alright|also|then|please|like|actually|bubbl|bubble)\b[\s,.!]*)+", re.I)
_ASKER = re.compile(r"^(?:(?:i (?:want|need|would like)(?: you)? to|i'd like(?: you)? to|i want|you to|(?:can|could|will|would) you|please|go ahead and|you should|just|and|then|to)\b[\s,]*)+", re.I)
_DAY = r"(?:today|tonight|tomorrow(?: morning| afternoon| evening| night)?|this (?:morning|afternoon|evening)|(?:on |this |next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))"
_CLOCK = (r"(?:(?:at|for)\s+(?:exactly |about |around )?(?P<h>\d{1,2})(?:(?::|\s)?(?P<mi>[0-5]\d))?\s*(?P<ap>a\.?m\b\.?|p\.?m\b\.?|o'?\s?clock)?"
          r"(?:\s*(?P<part>in the (?:morning|afternoon|evening)|at night))?|(?:at|for)\s+(?P<named>noon|midnight|midday))")
_AT = r"(?:(?P<d1>" + _DAY + r"),?\s+)?" + _CLOCK + r"(?:,?\s+(?P<d2>" + _DAY + r"))?"
_IN = r"(?:(?:in|after)\s+(?:about |around |another )?(?P<dur>" + DUR + r")(?:\s+from now|(?:'s)? time)?|(?P<dur2>" + DUR + r")\s+from now)"
WHEN = r"(?:" + _IN + r"|" + _AT + r")"
_START = re.compile(r"^" + WHEN + r"(?=[\s,.:;]|$)[\s,.:;]*(?P<rest>.*)$", re.I | re.S)
_END = re.compile(r"^(?P<head>.*?\S)[\s,]+" + WHEN + r"[\s.!?]*$", re.I | re.S)
# What starts a request (so "in 10 minutes it will rain" and "at 5 there's a meeting" are left alone).
_VERBS = (r"(?:click|press|hit|tap|open|launch|start|run|close|quit|play|pause|resume|stop|skip|mute|unmute|lock|save|send|turn|switch|go|show|take|minimi[sz]e|"
          r"maximi[sz]e|scroll|type|write|say|tell|message|text|dm|reply|respond|answer|e-?mail|attach|insert|put|copy|paste|print|read|refresh|reload|search|google|"
          r"look|check|find|make|create|set|remind|let me know|post|publish|submit|record|select|pull|bring|move|shut|restart|sleep|upload|download|add|draft|compose|notify|ping|wake|dim|call|delete|remove|empty|buy|order|pay|book|discard|erase|rename|do)")
_ACTION = re.compile(r"^" + _VERBS + r"\b", re.I)
# Said with the time at the end ("click Save in 10 minutes"): only plain actions, where the time can't be part of the words.
_PLAIN = re.compile(r"^(?:click|press|hit|tap|open|launch|start|run|close|quit|play|pause|resume|stop|skip|mute|unmute|lock|save|send|minimi[sz]e|maximi[sz]e|scroll|"
                    r"take|print|refresh|reload|copy|paste|record|shut|restart|switch|go to|show|do|submit|publish|post)\b", re.I)
_NOT_OURS = re.compile(r"\b(?:timer|alarm|countdown|stop ?watch)\b|^wake me|\bevery\b", re.I)
# Where the words of a message begin. A time after this belongs to the message.
MARK = r"(?:(?:and |then |just |that )*(?:say(?:s|ing)?|respond(?:ing)?|repl(?:y|ies|ying)|answer|type|write|tell(?:ing)? (?:him|her|them)|message (?:him|her|them)|with the (?:message|words)|the message is|to say)(?: back)?(?: with)?(?: that)?)"
_MARK = re.compile(r"\b" + MARK + r"\b[\s,:]*", re.I)
EVERY = re.compile(r"^(?:every|each) (?:single )?(?:day|morning|evening|night|weekday|week|hour|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday|" + DUR + r")\b"
                   r"(?:\s+at\s+[\w:. ]{1,12}?)?[\s,]+(?P<rest>.+)$", re.I | re.S)
# "when the export finishes", "as soon as it's done", "watch this video until it exports"
_FIN = (r"(?:(?:(?:is|are|has|have|gets?|'s)\s+)?(?:been )?(?:all |fully )?(?:finish(?:ed|es)?|done|complete[ds]?|ready|over|export(?:ed|s|ing)?|render(?:ed|s)?|download(?:ed|s)?|"
        r"upload(?:ed|s)?|saved|saves|converted|ends|through)(?: (?:exporting|rendering|downloading|uploading|saving|converting|encoding|processing))?)")
_WHEN = r"(?:when(?:ever)?|once|as soon as|after|the (?:moment|second|minute)(?: that)?|soon as)"
_COND = re.compile(r"^" + _WHEN + r"\s+(?P<what>(?!(?:i|i'm|you|you're|we|he|she|they|is|are|was|did|do|does|will|can|should)\b)[^,.;]{1,60}?)(?:'s\s+|\s+)" + _FIN + r"[\s,.;:]+(?!" + _FIN + r"\b)(?P<rest>.+)$", re.I | re.S)
_WATCH = re.compile(r"^(?:watch|monitor|wait for|wait on|wait|keep an eye on|look at)\s+(?P<what>[^,.;]{0,60}?)\s*(?:(?:while|and)\s+)?(?:until|till|for it to|to|when)\s+(?:(?:it|that|they|this)(?:'s)?\s+)?(?:(?P<sub>the [\w ]{2,30}?)\s+)?"
                    + _FIN + r"(?![\s]+" + _FIN + r"\b)(?P<rest>[\s,.;:].+)$", re.I | re.S)
_THEN = re.compile(r"^[\s,.;:]*(?:(?:and|then|and then)\b[\s,]*)*(?:" + _WHEN + r"\s+(?:it|that|they|this|the \w+)(?:'s|\s+)?\s*(?:does|is|has|" + _FIN + r")[\s,.;:]*)?", re.I)
_BARE_WATCH = re.compile(r"^(?:tell me|let me know|say so|alert me|notify me|ping me|give me a shout)\s+" + _WHEN + r"\s+(?P<what>(?!(?:i|you|we|he|she|they)\b)[^,.;]{1,60}?)(?:'s\s+|\s+)" + _FIN + r"[\s.!]*$", re.I)
_WDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def clean(raw):
    s = re.sub(r"\s+", " ", (raw or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')).strip()
    return _LEAD.sub("", s).strip() or s


def due_of(m, now):
    """The moment a WHEN match means (a timestamp), or None. A bare hour is the next one, morning or evening."""
    g = m.groupdict()
    d = g.get("dur") or g.get("dur2")
    if d:
        secs = timers.seconds(d)
        return now + secs if secs else None
    t0 = datetime.datetime.fromtimestamp(now)
    day = re.sub(r"^(?:on|this|next) (?=\w+day$)", "", (g.get("d1") or g.get("d2") or "").lower().strip())
    part = (g.get("part") or "").lower()
    if g.get("named"):
        h, mi, ap = (0 if g["named"].lower() == "midnight" else 12), 0, "set"
    else:
        h, mi, ap = int(g["h"]), int(g.get("mi") or 0), (g.get("ap") or "").lower().replace(".", "").strip()
        ap = "" if ap.startswith("o") else ap
    if h > 23 or mi > 59 or (ap in ("am", "pm") and not 1 <= h <= 12):
        return None
    late = ap == "pm" or re.search(r"afternoon|evening|night", part + " " + day)
    early = ap == "am" or "morning" in part + " " + day
    if late and h < 12 and not early:
        h += 0 if (h <= 4 and "night" in part + " " + day and ap != "pm") else 12
    if ap == "am" and h == 12:
        h = 0
    said = bool(late or early or ap or h > 12)
    t = t0.replace(hour=h, minute=mi, second=0, microsecond=0)
    if day.startswith("tomorrow"):
        t += datetime.timedelta(days=1)
        if not said and h < 7:
            t += datetime.timedelta(hours=12)               # "tomorrow at 3": the afternoon, not the middle of the night
    elif day in _WDAYS:
        t += datetime.timedelta(days=(_WDAYS.index(day) - t0.weekday()) % 7)
        if not said and h < 7:
            t += datetime.timedelta(hours=12)
        if t <= t0:
            t += datetime.timedelta(days=7)
    elif not said and h <= 12:
        while t <= t0:
            t += datetime.timedelta(hours=12)
    while t <= t0:
        t += datetime.timedelta(days=1)
    return t.timestamp()


def parse(raw, now):
    """{"kind": "at", "due", "what"} | {"kind": "done", "label", "what"} | {"kind": "every", "what"} | None."""
    s = clean(raw)
    if len(s) < 6 or len(s) > 900:
        return None
    m = EVERY.match(s)
    if m and _ACTION.match(_ASKER.sub("", m.group("rest"))) and not _NOT_OURS.search(m.group("rest")):
        return {"kind": "every", "what": _ASKER.sub("", m.group("rest"))}
    if re.match(r"^(?:watch|check|monitor|look at|keep an eye on)\b.*\bevery\b", s, re.I):
        return None                                        # "check Claude every 30 minutes": the watches do that
    m = _BARE_WATCH.match(s)
    if m:
        return {"kind": "done", "label": _label(m.group("what")), "what": "tell me"}
    m = _COND.match(_ASKER.sub("", s))
    if m:
        rest = _ASKER.sub("", m.group("rest")).strip()
        if _ACTION.match(rest):
            return {"kind": "done", "label": _label(m.group("what")), "what": rest}
    m = _WATCH.match(_ASKER.sub("", s))
    if m:
        rest = _ASKER.sub("", _THEN.sub("", m.group("rest"), count=1)).strip()
        if _ACTION.match(rest):
            return {"kind": "done", "label": _label(m.group("sub") or m.group("what")), "what": rest}
    # "schedule a message to Miriam for 5 pm saying ...": the time stands before the words
    s1 = re.sub(r"^(?:schedule|queue(?: up)?|set up|plan)\s+(?=(?:a |an |this |that |my |the )?(?:message|text|dm|e-?mail|reply)\b)", "send ", _ASKER.sub("", s), flags=re.I)
    s2 = re.sub(r"^(?:schedule|plan)\s+(?=(?:it|that|this)\b|to\s)", "", s1, flags=re.I)
    m = _START.match(s)
    if not m and s2 != s:
        m = _START.match(s2)
    if m:
        due, rest = due_of(m, now), _ASKER.sub("", _LEAD.sub("", m.group("rest"))).strip()
        if due and re.match(r"^remind me\b", rest, re.I) and (m.group("dur") or m.group("dur2")):
            return None                                    # "in 20 minutes remind me to ...": a reminder timer, with its card
        if due and _ACTION.match(rest) and not re.match(r"^(?:set|start|cancel|stop)\b.*\b(?:timer|alarm)\b", rest, re.I):
            return {"kind": "at", "due": due, "what": rest}
        return None
    s2 = _ASKER.sub("", s2).strip()
    if not _ACTION.match(s2) or _NOT_OURS.search(s2):
        return None
    mk = _MARK.search(s2, 1)                              # the words of a message start here; only what comes before can hold the time
    head, tail = (s2[:mk.start()], s2[mk.start():]) if mk and mk.start() > 3 else (s2, "")
    m = _END.match(head.rstrip(" ,"))
    if not m:
        return None
    due = due_of(m, now); body = m.group("head").strip(" ,")
    if not due:
        return None
    if tail:
        if not re.search(r"\b(?:message|text|dm|e-?mail|reply|chat|note|send|write)\b", body, re.I):
            return None
        return {"kind": "at", "due": due, "what": f"{body} {tail}"}
    if re.match(r"^remind me\b", body, re.I):
        return {"kind": "at", "due": due, "what": body} if not (m.group("dur") or m.group("dur2")) else None
    if not _PLAIN.match(body) or _MSG_FREE.match(body):
        return None
    return {"kind": "at", "due": due, "what": body}


# "send Miriam I'll be there [in 30 minutes]": free words after the name, so a time at the end is part of them.
_MSG_FREE = re.compile(r"^send (?!(?:it|this|that|the|my|an?)\b)\S+ .+|^send (?:the|my|an?) (?:message|text|e-?mail) to \S+ .*\b(?:i|we|that|the|it|you)\b", re.I)


def _label(what):
    w = re.sub(r"^(?:this|that|the|my|a|for|on)\s+", "", (what or "").strip(" ,."), flags=re.I)
    w = re.sub(r"\s+(?:is|has|to|while|and)$", "", w, flags=re.I)
    w = re.sub(r"\b(?:file|video|movie|clip)\s+(?:export|render)$", lambda m: m.group(0), w)
    return "" if w.lower() in ("", "it", "this", "that") else w[:50]


# ---------------------------------------------------------------- the job itself
_SENDTAIL = re.compile(r"[\s,.;]*(?:\b(?:and|then|now|just|go ahead and)\b[\s,]*)*\b(?:(?:click|press|hit|tap|push)(?: on)?(?: the)? (?:send|enter)(?: button| key| it)?|send(?: it| that| the (?:message|e-?mail|text)| off)*)[\s.!]*$", re.I)
_APP = r"(?:\s+(?:on|in|over|through|via|using)\s+(?:the |my )?(?P<app>whats ?app|slack|teams|microsoft teams|messenger|facebook messenger|messages|imessage|discord|telegram|signal|instagram|google chat|skype|linkedin|zoom)(?: app| chat)?)?"
_NAME = r"(?P<who>(?!(?:it|this|that|me|you|him|her|them|the|a|an|my|everyone|everybody)\b)[\w'\u00c0-\u024f.-]+(?:\s+(?!(?:and|on|in|saying|says|say|that|to|over|via|with|respond|reply|type|write|then|back)\b)[\w'\u00c0-\u024f.-]+){0,3}?)"
_CHAT = [
    # "click the chat with Miriam and respond I'll be right there"
    re.compile(r"^(?:click|press|tap|open|go to|go into|find|select|pull up|switch to)(?: on)?(?: up)?\s+(?:the |my )?(?:chat|conversation|thread|messages?|dms?|texts?|convo)\s+(?:with|from|for|to)\s+" + _NAME + _APP
               + r"[\s,.]+(?:(?:and|then)[\s,]+)*(?P<verb>respond|reply|answer|say|type|write|send|tell (?:him|her|them)|message (?:him|her|them))(?: back)?(?: with| saying| that| a message saying)?[\s,:]+(?P<text>.+)$", re.I | re.S),
    # "click on Miriam's chat and say ..."
    re.compile(r"^(?:click|press|tap|open|go to|go into|find|select|pull up)(?: on)?(?: up)?\s+(?P<who>[\w\u00c0-\u024f.-]+(?:\s+[\w\u00c0-\u024f.-]+){0,2}?)(?:'s|s')\s+(?:chat|conversation|thread|messages?|dms?|convo)" + _APP
               + r"[\s,.]+(?:(?:and|then)[\s,]+)*(?P<verb>respond|reply|answer|say|type|write|send|tell (?:him|her|them)|message (?:him|her|them))(?: back)?(?: with| saying| that)?[\s,:]+(?P<text>.+)$", re.I | re.S),
    # "send a message to Miriam on Slack saying ..."
    re.compile(r"^(?P<verb>send)\s+(?:a |an |the |my )?(?:quick |short )?(?:message|text|dm|note|chat|reply)\s+to\s+" + _NAME + _APP + r"[\s,:]+" + MARK + r"\b[\s,:]*(?P<text>.+)$", re.I | re.S),
    # "send Miriam a message saying ..."
    re.compile(r"^(?P<verb>send)\s+" + _NAME + r"\s+(?:a |an |the |my )?(?:quick |short )?(?:message|text|dm|note|chat|reply)" + _APP + r"[\s,:]+" + MARK + r"\b[\s,:]*(?P<text>.+)$", re.I | re.S),
    # "message Miriam on Slack saying ...", "reply to Miriam with ..."
    re.compile(r"^(?P<verb>message|text|dm|ping|reply to|respond to|answer|write to|write|tell)\s+" + _NAME + _APP + r"(?:[\s,:]+(?:" + MARK + r"|that|with)\b[\s,:]*|\s*[,:]\s+)(?P<text>.+)$", re.I | re.S),
]
# "tell Miriam I'll be right there": no word between the name and the message. A capital says it is a name.
_CHAT_BARE = re.compile(r"^(?P<verb>[Tt]ell|[Mm]essage|[Tt]ext)\s+(?P<who>[A-Z][\w'\u00c0-\u024f-]+(?: [A-Z][\w'\u00c0-\u024f-]+)?)" + r"(?P<app>)\s+(?P<text>(?:I|I'm|I'll|I've|we|we're|we'll|my|the|it|it's|you|your|happy|good|dinner|lunch|see|on|yes|no|thanks|thank|hi|hello|hey)\b.+)$", re.S)
_MAIL_WORD = re.compile(r"\be-?mails?\b|\bmail\b|\bdraft\b", re.I)
_ATTACH = re.compile(r"\b(?:attach|insert|include|put|add|drop)\b", re.I)
_MAIL_TO = re.compile(r"\b(?:e-?mail|mail|draft|send (?:it|that|this|the \w+)|(?:it|that|video|file|this))\s+(?:it |that )?to\s+(?!(?:this|the|my|an?)\s+(?:e-?mail|mail|draft|message)\b)(?P<who>[^,.;]+?(?:\.[a-z]{2,}[^,.;]*?)*?)"
                      r"(?=\s*(?:[,;]|\.\s|\.$|$|\b(?:and|then|saying|say|says|with|that says|subject|click|press|hit|about)\b))", re.I)
_MAIL_WHO1 = re.compile(r"^(?:e-?mail|send)\s+(?P<who>[A-Za-z][\w'.@+-]*(?:\s(?!the\b|this\b|that\b|it\b|an?\b|my\b)[A-Za-z][\w'-]*)?)\s+(?:it|this|that|the\s+(?:\w+\s){0,2}?(?:file|video|export|clip|recording|picture|document))\b", re.I)
_THIS_MAIL = re.compile(r"\b(?:this|that|the|my)(?: open)? (?:e-?mail|mail|draft)\b", re.I)
_FILE = re.compile(r"\b(?:attach|insert|include|add)\s+(?:the |my |a )?(?:file |video |picture |document )?(?:called |named )?(?P<f>(?!(?:it|this|that|them|to|the (?:video|file))\b)[\w][\w .\-()]{1,80}?)\s+(?:to|on|onto|in|into)\s+(?:this|the|my|an?)\b", re.I)
_SEND_HERE = re.compile(r"^(?:(?:click|press|hit|tap)(?: on)?(?: the)? send(?: button)?|send(?: (?:it|this|that|(?:this|the|that|my) (?:message|e-?mail|mail|draft|text|reply)))?(?: off)?)[\s.!]*$", re.I)
_SAY = re.compile(r"^(?:remind me(?: to| that| about)?|(?:tell|alert|notify|ping) me(?: (?:to|that|when.*))?|let me know(?: that)?|say so|give me a shout)\b[\s,:]*(?P<text>.*)$", re.I | re.S)
_ASK_THINGS = re.compile(r"^tell me (?:about|what|how|why|who|where|when|if|the|a|an|my)\b", re.I)
AI_NAMES = re.compile(r"^(?:claude|chat ?gpt|gemini|copilot|cursor|codex|bubbl|bubble|google|alexa|siri|cortana)\b", re.I)
MESSAGEY = re.compile(r"\b(?:message|text|reply|respond|chat with|e-?mail|dm|attach|tell (?!me\b))\b", re.I)


def words_of(text):
    """The words of a message as they were said: quotes round them and a stray comma go, a capital starts them. Nothing else changes."""
    t = (text or "").strip().strip(" ,;:")
    t = re.sub(r'^"(.*)"$', r"\1", t, flags=re.S).strip()
    t = re.sub(r'^"|"$', "", t) if t.count('"') == 1 else t
    return t[:1].upper() + t[1:]


def plan(what):
    """The job in what was asked: {"do": "chat", who, app, text, send} | {"do": "mail", ...} | {"do": "here"} | {"do": "say", text} |
    {"do": "ask", text}. The last is any other request, kept in the person's own words."""
    w = what.strip()
    if _SEND_HERE.match(w):
        return {"do": "here"}
    if re.match(r"^(?:press|hit|tap|push) (?:the )?enter(?: key)?[\s.!]*$", w, re.I):
        return {"do": "here", "enter": True, "text": w}             # in a chat that is Send too
    m = _SAY.match(w)
    if m and not _ASK_THINGS.match(w):
        return {"do": "say", "text": m.group("text").strip(" .")}
    tail = _SENDTAIL.search(w); body = w[:tail.start()].strip(" ,.;") if tail and tail.start() > 3 else w
    mail = _mail(w, body, bool(tail and tail.start() > 3))
    if mail:
        return mail
    for rx in _CHAT + [_CHAT_BARE]:
        m = rx.match(body)
        if not m:
            continue
        who = re.sub(r"^(?:the |my )", "", m.group("who").strip(" ,.'"), flags=re.I)
        text = words_of(m.group("text")); verb = m.group("verb").lower()
        if not who or not text or AI_NAMES.match(who):
            break
        if re.search(r"\b(?:click|press|hit) send\b|\bthen (?:open|click|close|lock|send|message)\b", text, re.I):
            return {"do": "ask", "text": w, "tangled": True}       # more steps after the message: not something to guess the end of
        send = bool(tail and tail.start() > 3) or verb.split()[0] not in ("type", "write")
        return {"do": "chat", "who": who[:1].upper() + who[1:], "app": (m.group("app") or "").strip(), "text": text, "send": send}
    return {"do": "ask", "text": w}


def _mail(w, body, tail):
    named = _MAIL_WORD.search(w); at = re.search(r"\S@\S|\bat \w+ dot \w+", w)
    it = re.search(r"\b(?:it|this|that|the (?:\w+ ){0,2}?(?:file|video|export|clip|recording|picture|document))\b", w, re.I)
    if not named and not (at and re.match(r"^send\b", w, re.I)):
        return None
    if re.match(r"^(?:open|check|read|show|go to|close|search|find|refresh)\b", w, re.I) and not _ATTACH.search(w):
        return None
    attach = bool(_ATTACH.search(w)) or bool(re.match(r"^(?:e-?mail|send)\s+(?:it|the (?:\w+ ){0,2}?(?:file|video|export|clip|recording|picture|document))\b", w, re.I)) or bool(_MAIL_WHO1.match(w))
    whos = [m.group("who").strip(" .'") for m in _MAIL_TO.finditer(w)]
    whos = [x for x in whos if x and not re.match(r"^(?:it|this|that|an?|the|my|send|me)$", x, re.I)]
    m = _MAIL_WHO1.match(w)
    who = whos[-1] if whos else m.group("who") if m else ""
    mk = _MARK.search(body); text = words_of(body[mk.end():]) if mk and (not whos or mk.start() > body.lower().find(whos[-1].lower())) else ""
    f = _FILE.search(w)
    return {"do": "mail", "who": who, "draft": bool(_THIS_MAIL.search(w)) or not who, "attach": attach, "file": f.group("f").strip() if f else "", "text": text,
            "send": tail or bool(re.match(r"^(?:e-?mail|send)\b", w, re.I)), "it": bool(it)}


# ---------------------------------------------------------------- looking after what is set
LIST = re.compile(r"^(?:what(?:'s| is| do you have| have you got| are you)?|list|show(?: me)?|read(?: me)?|tell me|do you have|is there|are there)\s*(?:what(?:'s| is)?\s*)?(?:anything\s+|any\s+|all\s+)?(?:of\s+)?(?:the\s+|my\s+|your\s+)?"
                  r"(?:scheduled(?: (?:jobs?|tasks?|things?|messages?|stuff))?|schedule|jobs?(?: (?:set|waiting|scheduled|lined up))?|things? (?:scheduled|set|lined up)|(?:going to do|doing|planning(?: to do)?) (?:later|next|in a bit)|(?:set|lined up|planned|waiting)(?: (?:for )?later)?)"
                  r"(?: (?:for (?:later|today|tomorrow)|right now|now|up))?$", re.I)
CANCEL = re.compile(r"^(?:cancel|skip|call off|scrap|forget(?: about)?|drop|delete|remove|clear|don'?t (?:send|do)|stop|unschedule)\s+(?P<w>.+)$", re.I)
EXPLICIT = re.compile(r"\b(?:scheduled|schedule|jobs?|planned|(?:for|set) later)\b", re.I)
RETIME = re.compile(r"^(?:change|move|reschedule|switch|push|delay|postpone|bring|make|do|set)\s+(?P<w>.+?)(?:\s+(?:back|forward|up|out))?(?:\s+(?:to|for|by|until))?\s+(?P<t>" + re.sub(r"\?P<\w+>", "?:", WHEN) + r"|(?:another )?" + DUR + r"(?: later)?|\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?|noon|midnight)(?:\s+instead)?$", re.I)
REWORD = re.compile(r"^(?:change|make)\s+(?P<w>.+?)\s+(?:to\s+)?(?:say|saying|says|read)[\s,:]+(?P<text>.+)$", re.I | re.S)
NOW = re.compile(r"^(?:do|send|run|start|try)\s+(?P<w>.+?)(?:\s+(?:now|right now|early|right away|again|anyway))$|^(?:do|send|try) (?P<w2>it|that)$|^try again$", re.I)
YES = re.compile(r"^\W*(?:(?:yes|yeah|yep|yup|sure|ok|okay|confirm(?:ed)?|do it|go ahead|send it|do that|that'?s (?:great|right|fine|good|correct)|sounds good|perfect|correct|please(?: do)?|absolutely|of course|go for it|fine|now|anyway|with (?:it|that))[\s,.!]*)+$", re.I)
NO = re.compile(r"^\W*(?:(?:no|nope|nah|skip(?: it| that)?|cancel(?: it| that)?|don'?t(?: send it| do it| bother)?|never ?mind|forget (?:it|that)|leave it|drop it|not now|no thanks|cancel)[\s,.!]*)+$", re.I)
# Said with Bubbl's name well after a question: still plainly an answer to what is waiting.
GO_ON = re.compile(r"^(?:(?:yes|okay|ok),? )?(?:go ahead|try again|do it now|send it now|go on with it)(?: now| please)?$", re.I)
_STOPWORDS = {"the", "a", "an", "my", "to", "for", "with", "that", "this", "it", "one", "scheduled", "schedule", "job", "jobs", "of", "thing", "at", "in", "and", "o'clock", "oclock", "please", "on", "set", "later", "planned"}


def key_words(w):
    return [x for x in re.findall(r"[\w@.'\u00c0-\u024f-]+", (w or "").lower()) if x not in _STOPWORDS]

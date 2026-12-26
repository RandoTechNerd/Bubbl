"""What people say about the video they are making, worked out by rules: tags said out loud, magic words of their own, the
requests that start, stop and hand over the notes, and a line that was said twice. No AI, no files, no windows.

Two ways in. in_talk() is for everything heard while notes are on, on camera and with no "Hey Bubbl", so it is careful: a
built-in phrase counts only as a sentence of its own ("Cut that."), while a phrase the person taught counts wherever it is
said. request() is for what was said to Bubbl.
"""
import difflib
import re

_L = r"^(?:(?:ok|okay|please|now|and|then|also|so|alright|can you|could you|will you|would you|just|let'?s|go ahead and|hey bubbl|bubbl|bubble|um|uh)[,.!]?\s+)*"
_KIND = (r"(?P<kind>high ?lights?(?: reel)?|keepers?|good (?:bit|part|take|one)s?|best (?:bit|part)s?|clips?|keeps?|"
         r"cut ?outs?|cuts?|low ?lights?|bad (?:bit|part|take|one)s?|mistakes?|bloopers?|deletes?|"
         r"re-?takes?|re-?dos?|do ?overs?|redos?|chapters?|notes?|markers?)")


def kind_of(word):
    w = re.sub(r"[^a-z]", "", (word or "").lower())
    if re.match(r"high|keep|good|best|clip", w): return "keep"
    if re.match(r"retake|redo|doover", w): return "retake"
    if w.startswith("chapter"): return "chapter"
    if re.match(r"note|marker", w): return "note"
    return "cut" if w else ""


# ------------------------------------------------------------------ said on camera
_IT = r"(?:that|this|it)"
KEEP = re.compile(r"(?:(?:here'?s|that'?s|that is|this is|that was|there'?s) (?:a|the|our|your|my) (?:good )?(?:highlight|keeper)|(?:save|mark|tag|keep) (?:that|this|it)(?: as)?(?: an?| the)? (?:highlight|keeper)|"
                  r"(?:highlight|save|mark|tag) (?:a |the )?highlight|highlight (?:that|this|it)|(?:mark|save|tag|add) (?:a |the )?highlight(?: here)?|keep that (?:bit|part|one)|definitely keep that)", re.I)
CUT = re.compile(r"(?:cut (?:that|this|it)(?: (?:out|bit|part|last (?:bit|part)|last one))?(?: out)?|cut (?:the|that) last (?:bit|part|one|thing)(?: out)?|(?:mark|tag|save) (?:that|this|it)(?: as)? (?:a )?(?:cut|low ?light|mistake|blooper)|"
                 r"(?:mark|add) a cut(?: here)?|scratch that(?: last (?:bit|part))?|(?:take|edit|leave) (?:that|this|it) (?:bit |part )?out|(?:lose|delete|remove) that (?:last )?(?:bit|part))", re.I)
RETAKE = re.compile(r"(?:(?:let me |i'?ll |i'?m going to |i'?m gonna |let'?s |we'?ll |i want to |i need to )?(?:take|do|say|try|start|shoot|run) (?:that|this|it|that one|that line|that part|that bit|that last (?:line|part|bit)) (?:again|over(?: again)?|one more time|once more)|"
                    r"(?:let me |let'?s )?(?:re-?take|redo) (?:that|this|it)|re-?take|take (?:two|three|four|five|2|3|4|5)|(?:mark|tag) (?:that|this|it)? ?(?:as )?(?:a )?re-?take|from the top|start(?:ing)? (?:that )?over|one more time from the top)", re.I)
CHAPTER = re.compile(r"(?:(?:new|start(?: a)?(?: new)?|begin(?: a)?(?: new)?|add(?: a)?(?: new)?|mark(?: a)?(?: new)?|next) (?:video )?chapter|chapter (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten))(?:\s*[,.:;]\s*|\s+-\s+|\s+(?:called|named|titled|is|about)\s+|\s+|$)(?P<name>.*)", re.I | re.S)
NOTE = re.compile(r"(?:(?:edit(?:or|ing)?(?:'?s)? |video )?note(?: (?:to|for) (?:the )?(?:self|myself|me|editor|edit))?|take a note|make a note)(?:\s*[,.:;]\s*|\s+-\s+|\s+(?:that\s+|saying\s+)?)(?P<text>\S.*)", re.I | re.S)
_EDITS = re.compile(r"^(?:and |to |please )*(?:cut|zoom|add|put|show|insert|remove|fix|blur|bleep|speed|slow|use|replace|overlay|redo|re-?take|re-?record|edit|trim|crop|pop|play|drop|bring|include|make|take|lose|delete|keep|check|swap|cover|fade|title|text|caption|music|sound|b-?roll|picture|arrow|close-?up|freeze|link|mention|need)\b", re.I)
_NOTE_CUT = re.compile(r"^(?:and |to |please )*(?:cut|remove|delete|lose|trim|take|edit) (?:out )?(?:that|this|it|the last|that last|everything)\b(?!.*\bto\b)", re.I)
_NOT_ALONE = ("and", "but", "so", "well", "yeah", "yes", "no", "oh", "ok", "okay", "alright", "wait", "sorry", "um", "uh", "actually", "oops", "whoops", "hang on", "hold on", "bubbl", "bubble", "hey bubbl", "hey bubble", "please")
_NOT_ALONE_RX = re.compile(r"^(?:(?:" + "|".join(sorted(_NOT_ALONE, key=len, reverse=True)) + r")[\s,.!]+)+", re.I)
_TAIL_RX = re.compile(r"[\s,.!?]+(?:please|thanks|thank you|bubbl|bubble|ok|okay|sorry)?[\s,.!?]*$", re.I)


def _sentences(text):
    """[(from, to, words)] of a stretch of talk, cut at . ! ? and ; (character places kept, so each has a time)."""
    out = []; at = 0
    for m in re.finditer(r"[^.!?;]+(?:[.!?;]+|$)", text):
        a, b = m.start(), m.end(); s = m.group(0); lead = len(s) - len(s.lstrip())
        if s.strip(" .!?;"): out.append((a + lead, b, s.strip()))
        at = b
    return out


def _bare(s):
    """A sentence without the little words round it: "Oh wait, sorry, cut that please." -> "cut that". And how much came off the front."""
    m = _NOT_ALONE_RX.match(s); n = m.end() if m else 0
    return _TAIL_RX.sub("", s[n:]).strip(), n


def _letters(words): return re.sub(r"[^a-z0-9]", "", " ".join(words).lower())


def spot(text, phrase):
    """Where a taught phrase is said in some words: (from, to) in characters, or None. Forgiving of how it was written down:
    "high light" is "highlight", and a long phrase may be a letter or two off."""
    want = _letters([phrase]); n = len(phrase.split()); toks = [(m.start(), m.end(), re.sub(r"[^a-z0-9]", "", m.group(0).lower())) for m in re.finditer(r"\S+", text)]
    toks = [t for t in toks if t[2]]
    if not want: return None
    best = (0.0, None)
    for size in range(max(1, n - 1), n + 3):
        for i in range(0, len(toks) - size + 1):
            got = "".join(t[2] for t in toks[i:i + size])
            if got == want: return toks[i][0], toks[i + size - 1][1]
            if len(want) >= 7 and size == n and abs(len(got) - len(want)) <= 2 and got[0] == want[0]:
                r = difflib.SequenceMatcher(None, got, want).ratio()
                if r >= 0.87 and r > best[0]: best = (r, (toks[i][0], toks[i + size - 1][1]))
    return best[1]


def in_talk(text, taught=None):
    """The tags in something said while notes are on: [{"k", "from", "to" (characters), "text"}]. Most of what is said has none."""
    text = text or ""; out = []
    if not text.strip() or teach(text): return []
    for phrase, kind in (taught or {}).items():
        at = spot(text, phrase)
        if at:
            more = text[at[1]:].strip(" ,.:;-!?") if kind in ("chapter", "note") else ""
            out.append({"k": kind, "from": at[0], "to": len(text) if more else at[1], "text": _name(more) if kind == "chapter" else _tidy(more), "by": phrase})
    if out: return sorted(out, key=lambda t: t["from"])
    parts = _sentences(text)
    for i, (a, b, s) in enumerate(parts):
        bare, off = _bare(s); a += off
        if not bare: continue
        m = CHAPTER.fullmatch(bare)
        if m:
            name = m.group("name").strip(" ,.:;-!?"); end = b
            if not name and i + 1 < len(parts) and len(parts[i + 1][2].split()) <= 6: name, end = parts[i + 1][2].strip(" ,.:;-!?"), parts[i + 1][1]      # "New chapter. Unboxing."
            if len(name.split()) <= 8 and not re.match(r"(?:of|in|for|we|i|you|will|is|the book)\b", name, re.I):
                out.append({"k": "chapter", "from": a, "to": end, "text": _name(name)})
                if end != b: break                                           # the name was a sentence of its own: not another tag
                continue
        m = NOTE.match(bare)
        if m and i == 0 and (re.match(r"\S+(?: \S+){0,3}\s*[,.:;]", bare) or _EDITS.match(m.group("text"))) and not re.match(r"note (?:that|how|the|this|these|those|it)\b", bare, re.I):
            words = _tidy(text[a + bare.index(m.group("text")):] if bare.index(m.group("text")) else m.group("text"))
            return [{"k": "cut" if _NOTE_CUT.match(words) else "note", "from": a, "to": len(text), "text": words}]
        for kind, rx in (("retake", RETAKE), ("cut", CUT), ("keep", KEEP)):
            if rx.fullmatch(bare):
                out.append({"k": kind, "from": a, "to": b, "text": ""}); break
        else:
            # At the very end of a longer sentence, after a comma: "and that's the whole thing, cut that."
            last = re.split(r"[,:]\s+|\s+-\s+", bare)
            if len(last) > 1:
                tail = last[-1].strip()
                for kind, rx in (("retake", RETAKE), ("cut", CUT), ("keep", KEEP)):
                    if len(tail.split()) >= 2 and rx.fullmatch(tail): out.append({"k": kind, "from": a + bare.rindex(tail), "to": b, "text": ""}); break
    if len(out) == 0 and NOTE.fullmatch(" ".join(text.split())) and len(parts) >= 2 and re.fullmatch(r"(?:edit(?:or)?(?:'?s)? |video )?note", _bare(parts[0][2])[0], re.I):
        words = _tidy(text[parts[1][0]:]); return [{"k": "cut" if _NOTE_CUT.match(words) else "note", "from": parts[0][0], "to": len(text), "text": words}]       # "Note. Zoom in here."
    return out


def _tidy(words):
    w = " ".join((words or "").split()).strip(" ,.:;-"); return w[:1].upper() + w[1:300]


def _name(words):
    w = re.sub(r"^(?:called|named|titled|about|is)\s+", "", " ".join((words or "").split()).strip(" ,.:;-!?\"'"), flags=re.I); return (w[:1].upper() + w[1:])[:80]


# ------------------------------------------------------------------ magic words of their own
_Q = "\"'\u201c\u201d\u2018\u2019"
_MEANS = (r"(?:(?:i want (?:you )?to |you should |please |that means |it means |that'?s |then |just |can you |have it |go )*)"
          r"(?:(?:make|save|mark|tag|call|count|treat|add|do|drop|put|set|take|mean|start|begin|open|be|as|for|to|it|that|this|them|in|down|as|like|means?|an?|the|my|new|saved?|marked?|tagged?|out|part|bit|part as)\s+)*" + _KIND + r"(?: (?:tag|mark|marker|point|here|there|part|bit|it|that|this|out|last|in the (?:video|notes?)|for (?:me|the editor)))*")
TEACH = re.compile(_L + r"(?:when(?:ever)?|every time|any ?time|if) i say[,:]?\s+(?P<w>.+?)(?:\s*[,.;:]\s*|\s+)" + _MEANS + r"$", re.I)
TEACH2 = re.compile(_L + r"(?:(?:use|make|set|add|let)\s+(?P<w>.+?)\s+(?:as |be |to be |mean |for |my |the |a |an )+(?:magic |code |secret )?(?:words?|phrases?)\s+(?:for|to|that means?)\s+(?:an? |the |my |save |mark |make |saving |marking |making )*" + _KIND
                    + r"|(?:my |the )?(?:magic |code )(?:word|phrase)s? for (?:an? |the |my |saving |marking |making )*" + _KIND.replace("kind", "kind2") + r"s? (?:is|are|should be|will be)\s+(?P<w2>.+?))$", re.I)
WORDS_LIST = re.compile(_L + r"(?:(?:what are|what'?s|list|show(?: me)?|tell me|read(?: me)?|which are)\s+(?:all )?(?:my|the|your|our)\s+(?:magic|code|secret) (?:words?|phrases?)|what (?:magic|code) words (?:do i have|did i (?:set|teach you)|are there))$", re.I)
WORDS_DROP = re.compile(_L + r"(?:(?:forget|remove|delete|drop|clear|stop using|stop listening for)\s+(?:(?:my|the|our)\s+)?(?:(?:magic|code|secret) (?:word|phrase)s?\s+)(?P<w>.+?)"
                        r"|(?:forget|remove|delete|drop|stop using)\s+(?P<w2>.+?)\s+(?:as|from)\s+(?:a |an |my |the )*(?:magic|code|secret) (?:words?|phrases?)"
                        r"|(?P<all>(?:forget|remove|delete|clear)\s+(?:all )?(?:(?:of )?my|the)\s+(?:magic|code|secret) (?:words|phrases)))$", re.I)
# Said all the time by everybody: as a magic word it would tag the whole video.
COMMON = set("""a about actually after again all alright also am an and any are as at back be because been before but by can come could day did do does don't down even fine first for from get give go going good got great had has have he
hello here hey hi him his how i i'm if in into is it it's its just know last let let's like little look looks made make makes many me mean more most much my new next nice no not now of off oh ok okay on one only or other our out part people
please pretty put really right said same say see she should show so some stuff such sure take than thank thanks that that's the their them then there these they thing things think this those three time to today too two um up uh us use very video want
was way we well were what when where which who why will with work would wow yeah yes you you're your""".split())


def _phrase(words):
    w = re.sub(r"^(?:the (?:words?|phrase)|like|something like|just|either)\s+", "", " ".join(words.split()).strip(" ,.:;!?" + _Q), flags=re.I)
    return w.strip(" ,.:;!?" + _Q)


def teach(text):
    """"When I say banana split, save a highlight" -> ("banana split", "keep"). (phrase, why not) with a kind of "" when it can't be used."""
    t = " ".join((text or "").split()).strip(" .!?")
    m = TEACH.match(t); w = k = ""
    if m: w, k = m.group("w"), m.group("kind")
    else:
        m = TEACH2.match(t)
        if m: w, k = m.group("w") or m.group("w2"), m.group("kind") or m.group("kind2")
    if not m: return None
    return _phrase(w), kind_of(k)


def why_not(phrase):
    """Why a phrase can't be a magic word, said to the person, or ''."""
    words = [re.sub(r"[^a-z0-9']", "", w.lower()) for w in phrase.split()]; words = [w for w in words if w]
    if not words: return "I didn't catch the word. Say: when I say, then your word, save a highlight."
    if len(words) > 6: return "That's a bit long to say on camera. Pick up to six words."
    if all(w in COMMON for w in words) and len(words) < 3: return f"People say {phrase} all the time, so I'd tag half your video. Pick something you wouldn't normally say."
    if len("".join(words)) < 4: return f"{phrase} is too short for me to hear reliably. Pick a longer word."
    if re.match(r"^(?:hey |ok |okay )?(?:bubbl|bubble)\b", phrase, re.I): return "That's my name, so I'd think you were calling me. Pick another."
    return ""


# ------------------------------------------------------------------ said to Bubbl
_NOTES = r"(?:(?:my |the |some |these |those |all (?:of )?(?:my |the )?)?(?:video|edit(?:ing)?|editor'?s?|stream(?:ing)?|recording|footage|youtube) (?:notes?|tags?|markers?)|(?:my |the )?tags|(?:my |the )?(?:creator|video) (?:notes?|assistant))"
_VID = r"(?:(?:my|the|a|this|our) )?(?:new )?(?:video|stream|recording|footage|episode|take|shoot|live ?stream|broadcast|edit)"
START = re.compile(_L + r"(?:(?:start|begin|turn on|switch on|make|take|keep)(?: taking| making| keeping)? " + _NOTES + r"(?: (?:for|on|of) " + _VID + r")?(?: now)?|(?:start |begin )?(?:take|taking|make|making|keep|keeping) notes (?:for|on|of|while i(?:'m| am)?) (?:" + _VID + r"|film|record|stream|filming|recording|streaming)(?: now)?"
                   r"|(?:be|act as) my (?:video|edit(?:ing)?|recording|stream(?:ing)?|filming) (?:assistant|note ?taker|helper)|(?:start|turn on) (?:the |my )?(?:video|creator|recording|streamer) (?:assistant|mode)|start tagging (?:my |the |this )(?:video|recording|stream)"
                   r"|i(?:'m| am) (?:about to (?:start )?|starting (?:to )?|going to (?:start )?|gonna (?:start )?)?(?:film|filming|record|recording|stream|streaming|shoot|shooting|go live|going live)(?: (?:now|a video|my video|this video|this|a stream))?(?:,? (?:so )?(?:take|make|keep) (?:some )?notes(?: for me)?)?|we'?re (?:live|rolling|recording))$", re.I)
STOP = re.compile(_L + r"(?:(?:stop|end|finish|turn off|switch off|close)(?: taking| making| keeping)? " + _NOTES + r"|stop (?:taking |making )?notes(?: (?:for|on|of) " + _VID + r")?|stop tagging (?:for |on |of )?" + _VID + r"|(?:stop|turn off) (?:the |my )?(?:video|creator|recording|streamer) (?:assistant|mode)"
                  r"|(?:i'?m|we'?re|i am) (?:done|finished) (?:filming|recording|streaming|shooting|with (?:the |this |my )?(?:video|stream|recording|shoot))|(?:that'?s|and that'?s|it'?s) a wrap(?: on (?:this|the) (?:video|one))?)$", re.I)
UNDO = re.compile(_L + r"(?:(?:undo|remove|delete|take back|scrap|drop|forget) (?:that|the|my)(?: last)? (?:" + _KIND + r"|tag|mark)|untag that|(?:that|this) (?:wasn'?t|isn'?t|was not) an? (?:highlight|cut|retake|chapter))$", re.I)
READ = re.compile(_L + r"(?:(?:read|show|tell|list|what(?:'s| is| are)|what'?s in|go over)(?: me| back)? " + _NOTES + r"(?: (?:so far|back|to me))?|what (?:have i|did i|have you) (?:tagged|tag|marked|noted)(?: so far)?|how many (?P<what>highlights?|cuts?|tags?|notes?|chapters?|retakes?)(?: (?:do i have|have i got|are there|so far|did i (?:tag|get|mark)))*|am i (?:being )?(?:taking video notes|tagging)|are you (?:taking notes|noting|tagging)(?: (?:for|on) my video)?)$", re.I)
OPEN = re.compile(_L + r"(?:open|show me|pull up|bring up|where are|where did you put|find) " + _NOTES + r"(?: folder| file| files)?$|" + _L + r"open (?:my |the )?(?:last )?video(?:'s)? notes(?: folder)?$", re.I)
APPS = r"(?P<app>vid ?helm|premiere(?: pro)?|adobe premiere|da ?vinci(?: resolve)?|resolve|final cut(?: pro)?|cap ?cut|(?:my |the )?(?:video )?editor)"
EXPORT = re.compile(_L + r"(?:(?:export|make|write|save|prepare|get|redo|update|build|create) " + _NOTES + r"(?: (?:ready |again |over )?(?:for|to|into|in) " + APPS + r")?(?: again)?|(?:send|put|load|import|open|hand|give|pass)(?: over)? (?:" + _NOTES + r"|(?:my |the |this |that )?(?:last |latest )?(?:video|recording|footage|first cut)(?: and (?:its|the|my) (?:notes|tags))?|it|everything)(?: over)? (?:to|into|in|for|with) " + APPS.replace("app>", "app2>") + r")$", re.I)
CHAPTERS = re.compile(_L + r"(?:(?:copy|get|give me|show(?: me)?|read|make|what are|where are|list)(?: me)? (?:my |the )?(?:video |youtube )?chapters?(?: list)?(?: (?:for (?:youtube|the description|my video)|from (?:my |the )?(?:video )?notes))?|(?:copy|paste) (?:my |the )?chapters(?: to (?:the |my )?clipboard)?)$", re.I)
RENAME = re.compile(_L + r"(?:call|name|rename) (?:that|this|the|my) (?:last )?chapter(?: to| as)? (?P<name>.+)$", re.I)
LINE_UP = re.compile(_L + r"(?:my |the )?(?P<which>first|last) (?P<what>highlight|cut|retake|chapter|note|tag) (?:is|was|should be|happens|comes) (?:at |around )?(?P<time>.+?)(?: in(?:to)? (?:the |my )?(?:video|recording|footage))?$", re.I)
OBS = re.compile(_L + r"(?:(?:connect|link|hook up|talk)(?: yourself| bubbl)? (?:to|with) (?:my )?obs|(?:are you|is it|am i) (?:connected|linked) (?:to|with) obs(?: yet)?|is obs (?:connected|linked)(?: (?:to|with) (?:you|bubbl))?(?: yet)?|(?:is|do i have) obs (?:connected|running|open|installed)(?: yet)?)$", re.I)
SETUP = re.compile(_L + r"(?:(?:set|get) (?:me|bubbl|this|it|yourself) (?:up|ready) (?:for|to) (?:make |making |do |doing |record |recording |film |filming |shoot )?(?:videos?|recording|streaming|stream|filming|youtube|content|creating|creators?)(?: (?:videos?|content))?|(?:open|show me|start|run)?(?: the| my)? ?(?:video|creator|streamer|recording|streaming) (?:set ?up|settings)"
                   r"|set up (?:the |my )?(?:video|recording|streaming|creator|streamer) (?:assistant|notes?|tools|features|stuff)|(?:open|show)(?: me)? (?:the |my |your )?(?:creator|streamer|streaming|youtuber) (?:tools|features|stuff)|(?:show|open|change)(?: me)? (?:my |the )?(?:video|tag(?:ging)?|highlight|creator|streamer|recording) (?:keys|hot ?keys|shortcuts|keyboard (?:commands|shortcuts)))$", re.I)
HOW = re.compile(_L + r"(?:how (?:do|does|can|would) (?:i|you|the|this) (?:use |make |do |take |set up |tag |work |edit |record )*(?:video notes|(?:the )?video assistant|(?:the |a )?prompter|tele ?prompter|highlights?(?: and cuts?)?|magic words?|(?:it|you|bubbl) (?:for|with|when|while) (?:making |editing |recording |filming |my )?(?:videos?|streams?|streaming|filming|recording))(?: works?)?|what (?:creator|streamer|streaming|video|youtuber) (?:tools|features|stuff) (?:do you have|have you got|are there|can i use)|(?:teach|show) me (?:the |how to use the )?(?:video (?:assistant|notes)|prompter|creator (?:tools|features)))$", re.I)
PREP = re.compile(_L + r"(?:(?:set|get) (?:me|everything|it all|things) (?:up|ready) for (?:tonight'?s|today'?s|this|the|my|a) (?:stream|recording|video|shoot|show|live ?stream)|(?:open|bring up|put back) my (?:stream(?:ing)?|recording|filming|video) (?:setup|layout|apps|windows))$", re.I)
PREP_SAVE = re.compile(_L + r"(?:remember|save|keep) (?:this|these|my windows|these windows|this setup|this layout|where everything is)(?: windows?| setup| layout)? (?:as|for) my (?:stream(?:ing|s)?|recordings?|filming|videos?) ?(?:setup|layout|windows)?$", re.I)
SWITCH = re.compile(_L + r"(?:(?P<show>show|hide|keep)(?: the| your)? (?:bubble|yourself|bubbl)(?P<out> out of| off| from)?(?: in| on)? (?:my |the )?(?:videos?|recordings?|streams?))$", re.I)
TAG = re.compile(_L + r"(?:(?:mark|tag|save|make|call|flag|set)(?: a| the)? ?(?:that|this|it|here|that part|this part|this moment|that moment)?(?: down)?(?: as)?(?: an?| the| my)? " + _KIND + r"(?: here| there| now)?|(?:add|put|drop) (?:an? )" + _KIND.replace("kind", "kind2") + r"(?: here| there| now| in the video)?)$", re.I)

_N = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
      "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "a": 1, "an": 1, "half": 0.5}


def seconds(words):
    """"1:12", "one minute and twelve seconds", "42 seconds in" -> seconds, or None."""
    w = words.lower().strip(" ."); m = re.match(r"^(?:(\d+):)?(\d{1,2}):(\d{2})(?:\.(\d))?$", w)
    if m: return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4) or 0) / 10
    total = num = 0.0; any_ = False
    for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", w.replace("-", " ")):
        if re.match(r"\d", t): num += float(t)
        elif t in _N: num += _N[t]
        elif t.startswith("hour"): total += num * 3600; num = 0.0; any_ = True
        elif t.startswith("min"): total += num * 60; num = 0.0; any_ = True
        elif t.startswith("sec"): total += num; num = 0.0; any_ = True
        elif t not in ("and", "in", "at", "about", "around", "mark", "the"): return None
    return total + (num if any_ else 0) if any_ else None


def request(plain, on=False):
    """What was asked of Bubbl about video notes: (what, match), or (None, None). on: notes are running, so short phrases mean them."""
    p = " ".join((plain or "").split()).strip(" .!?,")
    if not p or len(p) > 240: return None, None
    if teach(p): return "teach", None
    for what, rx in (("words", WORDS_LIST), ("forget", WORDS_DROP), ("stop", STOP), ("start", START), ("undo", UNDO), ("chapters", CHAPTERS), ("rename", RENAME), ("lineup", LINE_UP), ("prep_save", PREP_SAVE), ("prep", PREP),
                     ("obs", OBS), ("setup", SETUP), ("how", HOW), ("open", OPEN), ("read", READ), ("export", EXPORT), ("switch", SWITCH)):
        m = rx.match(p)
        if not m: continue
        if what in ("undo", "rename") and not on and not re.search(r"\b(?:tag|highlight|chapter|retake)\b", p, re.I): continue
        if what == "export" and (m.group("app2") or "").lower().endswith("editor") and not on and not re.search(r"\b(?:video|notes?|tags?|footage|recording)\b", p, re.I): continue
        if what == "export" and re.search(r"\b(?:it|everything)\b", p, re.I) and not on and not re.search(r"vid ?helm|premiere|resolve|da ?vinci|final cut|cap ?cut", p, re.I): continue
        return what, m
    return None, None


# ------------------------------------------------------------------ the same line said twice
_FILL = set("um uh er like so okay ok and well right now alright yeah oh sorry wait no".split())


def _toks(text):
    return [t for t in (re.sub(r"[^a-z0-9']", "", w.lower()) for w in (text or "").split()) if t and t not in _FILL]


def _same(a, b):
    return a == b or (len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def _opening(a, b):
    """How many words two lines share from their start, allowing one word heard differently or left out along the way."""
    i = j = n = 0; slips = 1
    while i < len(a) and j < len(b):
        if _same(a[i], b[j]): i += 1; j += 1; n += 1; continue
        if not slips: break
        slips -= 1
        if i + 1 < len(a) and j + 1 < len(b) and _same(a[i + 1], b[j + 1]): i += 1; j += 1
        elif i + 1 < len(a) and _same(a[i + 1], b[j]): i += 1
        elif j + 1 < len(b) and _same(a[i], b[j + 1]): j += 1
        else: break
    return n, i


def again(was, now):
    """Is `now` another go at `was`? True for a false start ("So today we're going to look at the, uh" / "So today we're going to
    look at the new printer") and for the same line said over. Lines that only start alike ("now add the flour", "now add the
    sugar") are not. A few more shared words are asked for when they are all small ones."""
    a, b = _toks(was), _toks(now)
    if len(a) < 3 or len(b) < 4: return False
    n, reached = _opening(a, b); left = len(a) - reached; weight = sum(1 for w in b[:n] if w not in COMMON)
    if n < 4 or (weight == 0 and n < 7) or (n < 5 and weight < 2): return False
    if len(a) >= 7 and len(a) != len(b) and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.85: return True      # said over, with a word or two put in
    whole = left == 0 or n / len(a) >= 0.85                                    # all of the first go is in the second
    if whole:
        # the same length and one word different near the end: another item in a list, not another go
        swapped = [x for x, y in zip(a, b) if not _same(x, y)]
        return not (len(a) == len(b) and len(swapped) == 1 and swapped[0] not in COMMON and len(a) < 9)
    return left <= 3 and n >= 5 and n / len(a) >= 0.7 and not (was or "").rstrip().endswith((".", "!", "?"))      # it broke off

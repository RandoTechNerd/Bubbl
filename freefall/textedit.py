"""Writing and editing a document by voice, no mouse and no arrow keys: "write a paragraph about why a cactus planter needs
a drainage hole", "change the second sentence to say soggy soil rots the roots", "delete the last sentence", "replace the
word cactus with succulent", "make it shorter", "fix the grammar", "add a sentence about saucers".

The document's words are read straight from the app (Windows' accessibility text, textmove.uia_text), the edit is made
on those words here (or by the AI for rewrites), and the whole document is put back in one paste, then read back to
check. A wrong result is undone (Ctrl+Z). Before this, "write a paragraph about X" typed the words "a paragraph about X",
and a model told to "delete the last sentence" selected everything and deleted it (2026-12-18).
"""
import re

_LEAD = r"^(?:(?:ok|okay|great|alright|so|now|actually|please|can you|could you|will you|would you|and|then|now)[,.!]?\s+)*"
_ORDS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "last": -1, "final": -1,
         "second to last": -2, "next to last": -2, "penultimate": -2}
_ORD = "|".join(sorted((re.escape(k) for k in _ORDS), key=len, reverse=True))
UNIT = r"(?P<unit>sentence|paragraph|line)"

WRITE = re.compile(_LEAD + r"(?:write|compose|draft|type up|come up with|make up)(?: me| us)? (?:a |an |some |one |two |three |a few )?(?:short |quick |brief |long |longer |little |nice |friendly |formal )*"
                   r"(?P<kind>paragraph|paragraphs|sentence|sentences|note|email|e-mail|poem|story|summary|list|description|intro|introduction|bio|tweet|post|reply|caption|message|letter|haiku|limerick)"
                   r" (?:about|on|for|explaining|saying|that says|describing|telling|asking|to tell|why|how)(?P<topic>\b.+)$", re.I)
DELETE = re.compile(_LEAD + r"(?:delete|remove|take out|get rid of|erase) (?:the )?(?:(?P<ord>" + _ORD + r") " + UNIT + r"|" + r"(?P<unit2>sentence|paragraph|line) (?:about|with|that says|mentioning|that mentions|containing) (?P<has>.+?))$", re.I)
REPLACE = re.compile(_LEAD + r"(?:replace|swap|switch|change) (?:the word |the words |the phrase |every |all the )?[\"']?(?P<old>[^\"']+?)[\"']? (?:with|for|to|into) [\"']?(?P<new>[^\"']+?)[\"']?(?: everywhere| throughout| please)?$", re.I)
CHANGE = re.compile(_LEAD + r"(?:change|rewrite|make|edit|replace) (?:the )?(?P<ord>" + _ORD + r") " + UNIT + r" (?:to say|so (?:that )?it says|say|into|to read|so it reads|to|with)(?: that)? (?P<new>.+)$", re.I)
REWORK_ONE = re.compile(_LEAD + r"(?:make|rewrite|change) (?:the )?(?P<ord>" + _ORD + r") " + UNIT + r" (?P<how>shorter|longer|simpler|clearer|friendlier|more \w+|less \w+|sound \w+|.+)$", re.I)
REWORK = re.compile(_LEAD + r"(?:make (?:it|this|that|the (?:paragraph|text|note|email|whole thing)) (?P<how>shorter|longer|simpler|clearer|friendlier|funnier|more \w+(?: \w+)?|less \w+|sound \w+(?: \w+)?)"
                    r"|(?P<fix>fix|correct|check|clean up|tidy up|proofread) (?:the |my )?(?:grammar|spelling|punctuation|typos|writing|text|wording)(?: and (?:the )?(?:grammar|spelling|punctuation))?"
                    r"|rewrite (?:it|this|that|the (?:paragraph|text|note|whole thing))(?: (?:so (?:that )?|to be |as |to sound |in a )(?P<how2>.+))?)$", re.I)
ADD = re.compile(_LEAD + r"(?:add|append|put|write|tack on) (?:a |an |another |one more )?(?P<what>sentence|line|paragraph|bit|note)(?: at the end| to the end)? (?:about|on|explaining|asking)(?P<topic>\b.+)$"
                 r"|" + _LEAD + r"(?:add|append|put) [\"']?(?P<literal>.+?)[\"']? (?:at|to) the end$"
                 r"|" + _LEAD + r"(?:add|append|put|write|tack on) (?:a |an |another |one more )?(?:new )?(?P<unit>sentence|line|paragraph|bit|note)(?: at the end| to the end)? (?:saying|that says|that reads)[:,]? [\"']?(?P<words>.+?)[\"']?$", re.I)


def wants(plain):
    p = plain.strip(" .!?")
    for name, rx in (("write", WRITE), ("delete", DELETE), ("change", CHANGE), ("rework_one", REWORK_ONE), ("rework", REWORK), ("add", ADD), ("replace", REPLACE)):
        m = rx.match(p)
        if m:
            if name == "replace" and (len(m.group("old").split()) > 6 or re.match(r"^(?:the )?(?:" + _ORD + r") ", m.group("old"), re.I)):
                continue
            return name, m
    return None, None


def sentences(text):
    """(start, end) spans of the sentences, line breaks kept outside them."""
    spans = []
    for m in re.finditer(r"[^.!?\n]+(?:[.!?]+[\"')\]]*|(?=\n)|$)", text):
        if m.group().strip():
            a = m.start() + (len(m.group()) - len(m.group().lstrip())); spans.append((a, m.end()))
    return spans


def paragraphs(text):
    spans, pos = [], 0
    for block in re.split(r"(\n\s*\n)", text):
        if block.strip() and not re.fullmatch(r"\n\s*\n", block):
            a = pos + (len(block) - len(block.lstrip())); spans.append((a, pos + len(block.rstrip())))
        pos += len(block)
    return spans


def lines(text):
    spans, pos = [], 0
    for l in text.split("\n"):
        if l.strip():
            spans.append((pos, pos + len(l)))
        pos += len(l) + 1
    return spans


def _spans(text, unit):
    return {"sentence": sentences, "paragraph": paragraphs, "line": lines}[unit](text)


def _nth(spans, ordword):
    n = _ORDS.get(ordword.lower())
    if n is None or not spans:
        return None
    i = n - 1 if n > 0 else len(spans) + n
    return spans[i] if 0 <= i < len(spans) else None


def _tidy(text):
    t = re.sub(r"[ \t]+\n", "\n", text)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r" +([.,!?;:])", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip() + ("\n" if text.endswith("\n") else "")


def _sentence(words):
    s = words.strip().strip("\"'")
    s = re.sub(r"^(?:that|to say that|it says that)\s+", "", s, flags=re.I)
    s = s[:1].upper() + s[1:]
    return s if re.search(r"[.!?]$", s) else s + "."


def apply(text, kind, m, ask=None):
    """(new text, words for the person) or (None, why not). ask(prompt) -> text, for writing and rewrites."""
    if kind == "write":
        if ask is None:
            return None, "Writing needs the AI. Connect one in Settings."
        what = m.group("kind").lower(); topic = m.group("topic").strip()
        out = (ask(f"Write {('a ' + what) if not what.endswith('s') else what} about {topic}. Plain text only: no title, no markdown, no quotes around it, "
                   f"no lead-in like 'Here is'. One paragraph unless asked for more. Keep it natural and specific.") or "").strip()
        out = re.sub(r"^(?:here(?:'s| is)[^:\n]*:\s*)", "", out, flags=re.I).strip().strip('"')
        if not out:
            return None, "The AI didn't send any words back."
        new = (text.rstrip() + "\n\n" + out + "\n") if text.strip() else out + "\n"
        return new, f"Wrote {len(out.split())} words."
    if kind == "delete":
        unit = (m.group("unit") or m.group("unit2")).lower()
        spans = _spans(text, unit)
        if m.group("ord"):
            sp = _nth(spans, m.group("ord"))
        else:
            want = m.group("has").lower().strip()
            sp = next((s for s in spans if want in text[s[0]:s[1]].lower()), None)
        if not sp:
            return None, f"There's no such {unit} here."
        cut = text[sp[0]:sp[1]]
        new = _tidy(text[:sp[0]] + text[sp[1]:])
        return new, f"Deleted the {unit}: “{' '.join(cut.split()[:6])}...”"
    if kind == "replace":
        old, rep = m.group("old").strip(), m.group("new").strip()
        rx = re.compile(r"\b" + re.escape(old) + r"(?=s?\b)", re.I)
        n = len(rx.findall(text))
        if not n:
            return None, f"I can't find “{old}” in it."
        keep_case = lambda mm: (rep[:1].upper() + rep[1:]) if mm.group()[:1].isupper() else rep
        return rx.sub(keep_case, text), f"Replaced {old} with {rep}, {n} time{'s' if n != 1 else ''}."
    if kind == "change":
        unit = m.group("unit").lower(); sp = _nth(_spans(text, unit), m.group("ord"))
        if not sp:
            return None, f"There's no {m.group('ord')} {unit} here."
        new_part = _sentence(m.group("new")) if unit != "line" else m.group("new").strip()
        return text[:sp[0]] + new_part + text[sp[1]:], f"Changed the {m.group('ord')} {unit}."
    if kind in ("rework_one", "rework", "add"):
        if ask is None and not (kind == "add" and (m.group("literal") or m.group("words"))):
            return None, "That kind of change needs the AI. Connect one in Settings."
        if kind == "add":
            if m.group("literal") or m.group("words"):                 # their own words, put in as they are
                part = _sentence(m.group("literal") or m.group("words"))
            else:
                part = (ask(f"Write one {m.group('what') or 'sentence'} about {m.group('topic').strip()} that fits at the end of this text. Reply with only "
                            f"that {m.group('what') or 'sentence'}.\n\nText:\n{text}") or "").strip().strip('"')
            if not part:
                return None, "The AI didn't send any words back."
            unit = (m.group("what") or m.group("unit") or "").lower(); sep = "\n\n" if unit == "paragraph" else "\n" if unit in ("line", "note") else " "
            return text.rstrip() + sep + part + "\n", f"Added: “{' '.join(part.split()[:6])}...”"
        if kind == "rework_one":
            unit = m.group("unit").lower(); sp = _nth(_spans(text, unit), m.group("ord"))
            if not sp:
                return None, f"There's no {m.group('ord')} {unit} here."
            part = (ask(f"Rewrite this {unit} to be {m.group('how')}. Reply with only the rewritten {unit}.\n\n{text[sp[0]:sp[1]]}") or "").strip().strip('"')
            return (text[:sp[0]] + part + text[sp[1]:], f"Rewrote the {m.group('ord')} {unit}.") if part else (None, "The AI didn't send any words back.")
        how = m.group("how") or m.group("how2") or ("free of grammar and spelling mistakes, otherwise unchanged" if m.group("fix") else "better")
        out = (ask(f"Rewrite the text below so it is {how}. Keep its meaning and its paragraph breaks. Reply with only the rewritten text: no title, "
                   f"no markdown, no lead-in.\n\n{text}") or "").strip().strip('"')
        out = re.sub(r"^(?:here(?:'s| is)[^:\n]*:\s*)", "", out, flags=re.I).strip()
        return (out + "\n", "Fixed it." if m.group("fix") else f"Made it {how}.") if out else (None, "The AI didn't send any words back.")
    return None, "I'm not sure what to change."

"""Full web links: "open https://github.com/RandoTechNerd/Bubbl", said, typed, or asked for by a model.

A link is opened exactly as it was given. The part after the site's name is case sensitive (a video, a document, an invite), so its
capitals are kept, and the tidying that ordinary speech gets (misheard names, "um", a comma put right) never touches the inside of one.
Only http and https: never a file on this computer, never a program's own kind of link.
"""
import re
from urllib.parse import urlsplit

IN_TEXT = re.compile(r"\bhttps?://[^\s<>\"]*[^\s<>\".,!?;:')\]}]", re.I)          # a link inside a sentence, without the sentence's own full stop
_OPEN = re.compile(r"^(?:(?:hey|ok(?:ay)?|so|now|then|and|please|just|go ahead and|can you|could you|would you|will you|i (?:want|need) you to|i(?:'d| would) like you to)[\s,]+)*"
                   r"(?:open|launch|start|load|go to|browse to|visit|navigate to|pull up|bring up)(?: up)?(?:\s+(?:this|that|the|my))?(?:\s+(?:web ?)?(?:link|page|site|address|url))?\s*[:,]?\s+(?P<rest>\S.*)$", re.I | re.S)
_AFTER = re.compile(r"(?:[\s,]+(?:in (?:my |the |a )?(?:web )?browser|for me|please|now|thanks|thank you))+[\s.!?]*$", re.I)
_SAID = re.compile(r"\bh\W?t\W?t\W?p(?P<s>\W?s)?\s*(?:colon|:)\s*(?:(?:double|forward) slash(?:es)?\s*(?:(?:forward )?slash)?|slash\s*slash|//)\s*(?=\w)", re.I)
_SIGNS = (("forward slash", "/"), ("slash", "/"), ("dot", "."), ("underscore", "_"), ("dash", "-"), ("hyphen", "-"), ("question mark", "?"), ("equals", "="), ("ampersand", "&"), ("hashtag", "#"), ("colon", ":"))


def clean(url):
    """The link, ready to open, or None if it is not a whole http(s) address. Only its "https" and site name are lowercased."""
    url = str(url or "").strip().strip("<>\"'").rstrip(".,!;")
    while url.endswith((")", "]")) and url.count(url[-1]) > url.count({")": "(", "]": "["}[url[-1]]):
        url = url[:-1]                                             # the bracket round the link, not one in it
    if not re.match(r"^https?://", url, re.I) or re.search(r"[\s\\<>\"\x00-\x1f\x7f]", url):
        return None
    try:
        p = urlsplit(url); p.port                                  # .port raises on a port that is not a number
    except ValueError:
        return None
    if not p.hostname or "@" in p.netloc or not re.match(r"^(?:[^\W_]|\[)", p.netloc):      # "https://google.com@evil.example" is evil.example
        return None
    start = len(p.scheme) + 3
    return p.scheme.lower() + "://" + p.netloc.lower() + url[start + len(p.netloc):]


def spoken(text):
    """"https colon slash slash github dot com slash Bubbl" -> "https://github.com/Bubbl". Anything else comes back as it was."""
    m = _SAID.search(text)
    if not m:
        return text
    rest = text[m.end():]
    for word, sign in _SIGNS:
        rest = re.sub(r"\s*\b" + word + r"\b\s*", lambda _m, s=sign: s, rest, flags=re.I)
    return text[:m.start()] + ("https://" if m.group("s") else "http://") + rest


def wanted(command):
    """The link this request asks to open, or None. The whole request has to be that: "open LINK and click Sign in" is more than one step."""
    text = (command or "").strip()
    m = _OPEN.match(text)
    rest = _AFTER.sub("", m.group("rest") if m else text).strip()
    if not m and re.search(r"brepcode\.com/m/", rest, re.I):
        return None                                                # a shared BREPcode model with no "open": shown in a bubble, as ever
    said = _SAID.match(rest)
    if said:
        rest = spoken(rest)
        if re.search(r"\s(?:and|then)\s", rest):
            return None
        rest = re.sub(r"\s+", "", rest)                            # "rando tech nerd": spoken in pieces, one word in the address
    return clean(rest)


def whole(tidier):
    """For the functions that tidy what was said: links are lifted out first and put back untouched."""
    def tidied(text):
        kept = []
        out = tidier(IN_TEXT.sub(lambda m: (kept.append(m.group(0)), f"LINK{len(kept) - 1}KEPT")[1], text or ""))
        return re.sub(r"LINK(\d+)KEPT", lambda m: kept[int(m.group(1))] if int(m.group(1)) < len(kept) else m.group(0), out)
    tidied.__doc__, tidied.__name__ = tidier.__doc__, tidier.__name__
    return tidied

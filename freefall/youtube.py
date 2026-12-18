"""YouTube by voice, without a model guessing at clicks: "go to the RandoTechNerd YouTube channel", "go to the comments",
"copy the second comment", "copy the comment by Lisa Zheng", "read the comments", "sort the comments by newest".

The page's own words come from Chrome's accessibility tree (source.page), where every comment reads:
    @handle            (the author, often twice: the avatar link and the name)
    15 hours ago       (maybe "(edited)")
    the text, one or more lines
    Read more / … / Like this comment along with ...
so comments are read straight off the page instead of being found by clicking around (once a model clicked a name and
its action menu twenty times over, 2026-12-17). A long comment is cut at "Read more": its button is pressed first.
"""
import re
import time
import urllib.parse
import urllib.request

ORDS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "6th": 6,
        "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "last": -1, "latest": 1, "top": 1, "newest": 1}
_ORD = "|".join(sorted(ORDS, key=len, reverse=True))
_LEAD = r"^(?:(?:hey|ok|okay|great|alright|so|now|actually|can you|could you|will you|would you|please|and|then|bubbl|bubble|yes|yeah)[,.!]?\s+)*"

CHANNEL = re.compile(_LEAD + r"(?:go to|open|take me to|show me|pull up|bring up|find|get me to)\s+(?:the |my |our )?(?P<name>.+?)(?:'s)?\s+(?:youtube|you tube)\s+(?:channel|page)(?:\s+please)?$"
                     r"|" + _LEAD + r"(?:go to|open|take me to|show me|find)\s+(?:the )?(?:youtube|you tube) channel (?:of|for|called|named) (?P<name2>.+?)(?:\s+please)?$", re.I)
COMMENTS = re.compile(_LEAD + r"(?:go to|show(?: me)?|look at|find|scroll (?:down )?to|open|take me to|get to|jump to)(?: me)? (?:the )?comments?"
                      r"(?: (?:section|part))?(?: (?:on|of|for|under|below) (?:this|the) (?:youtube )?(?:video|youtube channel|page))?(?:\s+please)?$", re.I)
READ = re.compile(_LEAD + r"(?:read(?: me)?|what are|what do) (?:the )?(?:(?:first|top) (?:few |\d+ |three |five )?)?comments?(?: say)?$", re.I)
PICK = re.compile(_LEAD + r"(?P<verb>copy|grab|get|read|find|show me|select|highlight)(?: me)? (?:the )?(?:entire |whole |full |complete )?"
                  r"(?:(?P<ord>" + _ORD + r") comment|comment (?:number )?(?P<num>\d+)|comment (?:by|from|of|that|left by|written by) (?P<who>.+?)|(?P<who2>[\w@. -]+?)'s comment)"
                  r"(?:[,.]?\s+(?:and )?(?:then )?paste (?:it|that)? ?(?:in|into|to) (?:an? |the |my )?(?P<new>new |brand new |fresh )?(?P<target>[\w .]+?))?(?:\s+please)?$", re.I)
SORT = re.compile(_LEAD + r"(?:sort|order|show) (?:the )?comments (?:by |with )?(?:the )?(?P<how>newest|latest|new|top|best|most popular)(?: first)?$"
                  r"|" + _LEAD + r"(?:show|sort by) (?:the )?(?P<how2>newest|latest|top) comments(?: first)?$", re.I)

_WHEN = re.compile(r"^\d+ (?:second|minute|hour|day|week|month|year)s? ago(?: \(edited\))?$|^(?:just now|yesterday)$", re.I)
_STOP = re.compile(r"^(?:Read more|…|\.\.\.|Show less|Reply|Like this comment.*|Unlike|Like|Unlike this comment.*|Remove (?:like|dislike).*|Dislike this comment|tooltip|·|\d+ repl(?:y|ies)|Translate to .*|Pinned by .*)$", re.I)


def handle_of(name):
    return re.sub(r"[^a-z0-9._-]", "", name.lower())


def channel_url(name):
    """The channel's own page when "@name" exists, else YouTube's channel search for the name. (url, found_handle)."""
    h = handle_of(name)
    if h:
        try:
            req = urllib.request.Request(f"https://www.youtube.com/@{h}", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=6) as r:
                if r.status == 200:
                    return f"https://www.youtube.com/@{h}", True
        except Exception:
            pass
    return "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": name, "sp": "EgIQAg=="}), False


def is_youtube(where_or_title):
    return bool(re.search(r"youtube\.com|- YouTube\b", where_or_title or "", re.I))


def comments(text):
    """[{"author", "when", "text"}] in page order, from the page's text."""
    lines = [l.strip() for l in (text or "").replace("\r", "\n").split("\n")]
    try:
        start = next(i for i, l in enumerate(lines) if l in ("Comments", "Sort by") or re.match(r"^[\d,.]+[KM]? Comments$", l))
    except StopIteration:
        start = 0
    out, i = [], start
    while i < len(lines):
        l = lines[i]
        if l.startswith("@") and " " not in l:
            author = l; j = i + 1
            while j < len(lines) and (lines[j] == author or lines[j].startswith("Pinned by") or not lines[j]):
                j += 1
            if j < len(lines) and _WHEN.match(lines[j]):
                when = lines[j]; j += 1; words = []
                while j < len(lines) and not _STOP.match(lines[j]) and not (lines[j].startswith("@") and " " not in lines[j] and j + 1 < len(lines) and (lines[j + 1] == lines[j] or _WHEN.match(lines[j + 1]))):
                    if lines[j]:
                        words.append(lines[j])
                    j += 1
                if words:
                    out.append({"author": author, "when": when, "text": "\n".join(words).strip()})
                i = j; continue
        i += 1
    return out


def by_author(items, who):
    """The comment whose author matches a spoken name ("Lisa Zhang" finds @LisaZheng-c1b), or None."""
    import difflib
    want = re.sub(r"[^a-z0-9]", "", who.lower())
    if not want or not items:
        return None
    score = lambda c: difflib.SequenceMatcher(None, want, re.sub(r"[^a-z0-9]", "", c["author"].lower().split("-")[0])).ratio() + (0.5 if want in c["author"].lower().replace("-", "") else 0)
    best = max(items, key=score)
    return best if score(best) >= 0.6 else None


def pick(items, m):
    """The comment a PICK match asks for, or None."""
    if m.group("who") or m.group("who2"):
        return by_author(items, (m.group("who") or m.group("who2")).strip())
    n = ORDS.get((m.group("ord") or "").lower()) if m.group("ord") else int(m.group("num"))
    if not items or n is None:
        return None
    i = n - 1 if n > 0 else len(items) + n
    return items[i] if 0 <= i < len(items) else None

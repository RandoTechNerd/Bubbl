"""Which AI models there are, what each costs, and what to do when one stops working.

Every Claude request goes through create() here, so all of Bubbl gets the same care:
  - a setting the model refuses is left out, and that is remembered for a week;
  - a model that is retired, renamed or closed to this key is stood in for by one that costs no more, and Bubbl says so once;
  - it always ends: every retry leaves something out or moves to a model not tried yet, a handful of quick refusals at most.
A new model is found on the provider's own list, so it needs no new Bubbl. It is offered, never switched to unasked, and a
price that isn't known is said to be unknown, never guessed.

What is remembered is in models.json beside settings.json: the last lists, what refused what, what was offered. No keys.
Nothing here starts a window or imports the rest of Bubbl: the lens (mag/) reads it as well.
"""
import json
import os
import re
import sys
import threading
import time

# From Anthropic's own pages, platform.claude.com/docs (models overview and pricing), read 2026-12-21.
# id -> name, line, dollars per million tokens in, out, and what a cached token costs as a share of a fresh one.
KNOWN = {
    "claude-opus-5-6":   ("Opus 5.6",   "opus",   4.0,  20.0, 0.05),
    "claude-opus-5-5":   ("Opus 5.5",   "opus",   4.0,  20.0, 0.05),
    "claude-opus-5":     ("Opus 5",     "opus",   5.0,  25.0, 0.1),
    "claude-opus-4-8":   ("Opus 4.8",   "opus",   5.0,  25.0, 0.1),
    "claude-opus-4-7":   ("Opus 4.7",   "opus",   5.0,  25.0, 0.1),
    "claude-opus-4-6":   ("Opus 4.6",   "opus",   5.0,  25.0, 0.1),
    "claude-opus-4-5":   ("Opus 4.5",   "opus",   5.0,  25.0, 0.1),
    "claude-fable-5-2":  ("Fable 5.2",  "fable",  8.0,  40.0, 0.025),
    "claude-fable-5-1":  ("Fable 5.1",  "fable",  10.0, 50.0, 0.025),
    "claude-fable-5":    ("Fable 5",    "fable",  10.0, 50.0, 0.1),
    "claude-sonnet-5-6": ("Sonnet 5.6", "sonnet", 2.0,  10.0, 0.05),
    "claude-sonnet-5-5": ("Sonnet 5.5", "sonnet", 2.0,  10.0, 0.05),
    "claude-sonnet-5":   ("Sonnet 5",   "sonnet", 2.0,  10.0, 0.1),
    "claude-sonnet-4-6": ("Sonnet 4.6", "sonnet", 3.0,  15.0, 0.1),
    "claude-haiku-5-5":  ("Haiku 5.5",  "haiku",  0.10, 0.50, 0.1),
    "claude-haiku-4-5":  ("Haiku 4.5",  "haiku",  1.0,  5.0,  0.1),
}
LONG = {"claude-haiku-5-5": (100_000, 0.50, 2.50)}         # a request with more tokens than this going in costs more
WRITE = 1.25                                               # keeping words in the cache costs a quarter more than sending them
DEFAULT, FAST, TOP = "claude-opus-5-6", "claude-haiku-5-5", "claude-fable-5-2"
LINES = ("opus", "fable", "sonnet", "haiku")               # the order they are offered in
ABLE = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}    # which family is the more capable
GOOD_FOR = {"opus": "balanced", "fable": "most capable", "sonnet": "about half the cost of Opus", "haiku": "fastest"}
OPTIONAL = ("output_config", "cache_control", "fallbacks")  # what a request can do without, if a model refuses it
DAY = 86400.0


# ------------------------------------------------------------------ what is remembered
_LOCK = threading.RLock()
_MEM = {"at": None, "path": None, "data": {}}


def path():
    try:
        from platforms import P                            # the Mac port's door to the operating system, where there is one
        root = P.data_root()
    except ImportError:
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(root, "Bubbl", "models.json")


def _frozen():
    """A dry run (tests, the request batteries) changes nothing on disk."""
    return any(getattr(sys.modules.get(n), "SETTINGS_FROZEN", False) for n in ("freefall", "__main__"))


def state():
    """What is remembered, read again when the other process (Bubbl or its lens) has written it."""
    p = path()
    try:
        at = os.stat(p).st_mtime_ns
    except OSError:
        at = None
    with _LOCK:
        if p != _MEM["path"] or (at is not None and at != _MEM["at"]):
            data = {}
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                pass
            _MEM.update(at=at, path=p, data=data if isinstance(data, dict) else {})
        return _MEM["data"]


def _part(name):
    got = state().get(name)
    return got if isinstance(got, dict) else {}


def _keep(name, key, value):
    """Remember one thing (None forgets it). Written whole and swapped in, so a crash never leaves half a file."""
    with _LOCK:
        data = state(); part = dict(_part(name)); part.pop(key, None)
        if value is not None:
            part[key] = value
        data[name] = dict(list(part.items())[-40:])
        if _frozen():
            return
        p = path(); tmp = f"{p}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(tmp, p); _MEM["at"] = os.stat(p).st_mtime_ns
        except OSError:                                    # the other process has it open just now: kept in memory, written next time
            try: os.remove(tmp)
            except OSError: pass


def _settings():
    try:
        with open(os.path.join(os.path.dirname(path()), "settings.json"), encoding="utf-8") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ names, versions, prices
def bare_id(model):
    """An id without its date: claude-haiku-4-5-20251001 is claude-haiku-4-5."""
    return re.sub(r"-20\d{6}$", "", str(model or ""))


def line(model):
    """The family a Claude model belongs to ("opus"), as its maker lists it, else from its name. '' when it has none."""
    m = bare_id(model)
    if m in KNOWN:
        return KNOWN[m][1]
    listed = next((x for x in listed_models() if x["id"] == model), None)
    if listed and listed.get("line"):
        return str(listed["line"]).lower()
    got = re.match(r"claude-([a-z]+)", m)
    return got.group(1) if got else ""


def version(model):
    """(5, 6) for claude-opus-5-6, so two of one family can be compared."""
    return tuple(int(n) for n in re.findall(r"\d+", bare_id(model)))[:3]


def name(model):
    """What to call a model out loud: "Opus 5.6"."""
    m = bare_id(model)
    if m in KNOWN:
        return KNOWN[m][0]
    listed = next((x for x in listed_models() if x["id"] == model), None)
    if listed and listed.get("name"):
        return re.sub(r"^Claude ", "", str(listed["name"]))
    got = re.match(r"claude-([a-z]+)-([\d-]+)$", m)
    return f"{got.group(1).title()} {got.group(2).replace('-', '.')}" if got else str(model or "the model")


def price(model):
    """(dollars per million in, out, cached share), or None when it is not known. "model_prices" in settings.json
    ({"claude-opus-6": [4, 20]}) fills in a model newer than this Bubbl."""
    m = bare_id(model)
    if m in KNOWN:
        return KNOWN[m][2:5]
    own = _settings().get("model_prices")
    try:
        got = own.get(m) or own.get(str(model))
        return (float(got[0]), float(got[1]), 0.1) if got else None
    except (AttributeError, TypeError, ValueError, IndexError):
        return None


def cost(model, fresh=0, written=0, cached=0, out=0):
    """What one request cost in dollars, from list prices, or None when the price is not known."""
    p = price(model)
    if p is None:
        return None
    pin, pout, share = p
    top = LONG.get(bare_id(model))
    if top and fresh + written + cached > top[0]:
        pin, pout = top[1:]
    return (fresh * pin + written * pin * WRITE + cached * pin * share + out * pout) / 1e6


def price_words(model):
    p = price(model)
    if p is None:
        return "I don't know its price yet"
    return f"${p[0]:g} in and ${p[1]:g} out per million tokens"


def _dearer(a, b):
    """Does a cost more than b? None when either price is not known."""
    pa, pb = price(a), price(b)
    return None if pa is None or pb is None else (pa[0] > pb[0] or pa[1] > pb[1])


# ------------------------------------------------------------------ the provider's own list
def within(seconds, fn):
    """fn()'s answer, or None if it fails or takes longer than that. A service that trickles its answer can't hold anything up."""
    out = []
    def go():
        try:
            out.append(fn())
        except Exception:
            pass
    t = threading.Thread(target=go, daemon=True); t.start(); t.join(seconds)
    return out[0] if out else None


def listed_models():
    """The Claude models this key could use when last asked: [{"id", "name", "line", "made", "most"}]. [] before that."""
    got = _part("claude").get("models")
    return [m for m in got if isinstance(m, dict) and m.get("id")] if isinstance(got, list) else []


def due():
    """Is it a day since the list was last asked for?"""
    try:
        return time.time() - float(_part("claude").get("asked") or 0) > DAY
    except (TypeError, ValueError):
        return True


def refresh(client, seconds=12.0):
    """Ask Anthropic which models this key can use, and remember the answer. Free. True when a list came back; a missing, slow
    or broken one changes nothing."""
    def ask():
        rows = []
        for m in client.models.list(limit=100):
            made = getattr(m, "created_at", "") or ""
            rows.append({"id": str(m.id), "name": str(getattr(m, "display_name", "") or ""), "line": str(getattr(m, "line", "") or "").lower(),
                         "made": str(made)[:10], "most": int(getattr(m, "max_tokens", 0) or 0)})
            if len(rows) >= 300:
                break
        return rows
    rows = within(seconds, ask)
    rows = [r for r in rows or [] if re.fullmatch(r"claude-[a-z0-9.\-]{2,80}", r["id"])]
    _keep("claude", "asked", time.time())
    if not rows:
        return False
    _keep("claude", "models", rows)
    return True


def trouble(model):
    """Why a model could not be used in the last day, or ''. After a day it is tried again: access comes and goes."""
    got = _part("trouble").get(model)
    try:
        return str(got["why"]) if got and time.time() - float(got["at"]) < DAY else ""
    except (KeyError, TypeError, ValueError):
        return ""


def newest(family, known_price=False):
    """The newest model of a family that this key can use, or ''."""
    have = [m["id"] for m in listed_models()] or list(KNOWN)
    pool = [m for m in have if line(m) == family and not trouble(m) and (price(m) or not known_price)]
    return max(pool, key=version, default="")


def choices(cfg):
    """[(words, id)] for the pickers in Settings: the newest of each family, one whose price is known beside a newer one whose
    isn't, and always the one chosen now, whatever has become of it."""
    out, listed = [], [m["id"] for m in listed_models()]
    families = list(LINES) + sorted({line(m) for m in listed} - set(LINES) - {""})
    for fam in families:
        new, sure = newest(fam), newest(fam, known_price=True)
        if new and price(new) is None:
            out.append((f"{name(new)} (new, price not known yet)", new))
        if sure:
            out.append((f"{name(sure)} ({GOOD_FOR.get(fam, price_words(sure))})", sure))
    now = cfg.get("model") or DEFAULT
    if now not in [m for _, m in out]:
        gone = trouble(now) or (listed and bare_id(now) not in [bare_id(m) for m in listed] and "gone")
        out.append((f"{name(now)} ({'not available now' if gone else 'your choice'})", now))
    return out


def offer(cfg):
    """Words that offer a newer model of the family in use, once for each new model, or ''. Never switches anything."""
    now = cfg.get("model") or DEFAULT
    if not listed_models() or cfg.get("brain_url"):
        return ""
    new = newest(line(now))
    if not new or version(new) <= version(now) or _part("offered").get(line(now)) == new:
        return ""
    _keep("offered", line(now), new)
    more = _dearer(new, now)
    how = "I don't know its price yet" if more is None else "It costs more" if more else "It costs the same" if price(new)[:2] == price(now)[:2] else "It costs less"
    return f"{name(new)} is out. {how}. Say: use {name(new)}."


# ------------------------------------------------------------------ choosing one by voice
_NUM = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
_FAM = r"(?:opus|opis|opes|fable|sonnet|sonnets|haiku|high ku|hiku)"
_VER = r"(?:\s*(?:version )?(?:\d+|" + "|".join(_NUM) + r")(?:(?:\s*(?:\.|point|dot)\s*|\s+)(?:\d+|" + "|".join(_NUM) + r"))?)"
USE = re.compile(r"^(?:please )?(?:use|switch(?: over)? to|change to|go back to|try)(?: the)?(?: (?:newest|latest|new))?(?: ai| claude)?(?: model)?(?: called| named)?(?: claude)? "
                 rf"(?P<fam>{_FAM})(?P<ver>{_VER})?(?: model)?(?: from now on| for (?:everything|harder (?:requests|commands)))?(?: please)?$"
                 rf"|^(?:change|switch|set) (?:the|your|my) (?:ai |claude )?model to (?:claude )?(?P<fam2>{_FAM})(?P<ver2>{_VER})?$", re.I)
USE_NEWEST = re.compile(r"^(?:please )?(?:use|switch to|change to|try) the (?:newest|latest|new) (?:claude|ai) model$|^(?:please )?(?:use|switch to|change to|try) the (?:newest|latest) model$", re.I)
USE_NAMED = re.compile(r"^(?:please )?(?:use|switch to|change to|try) (?:the )?(?:ai )?model (?:called |named )?(?P<name>[\w ./:\-]{2,80})$|^(?:change|switch|set) (?:the|your|my) (?:ai )?model to (?P<name2>[\w ./:\-]{2,80})$", re.I)
LIST = re.compile(r"^(?:what|which) (?:ai|claude) models (?:can you use|do you have|are there|can i (?:use|pick|choose)|could you use)(?: now)?$"
                  r"|^(?:are there|do you have|check for|look for|see if there are)(?: any)? (?:new|newer) (?:ai |claude )?models(?: out| available)?$|^(?:is there|check for) a newer (?:ai |claude )?model$"
                  r"|^(?:list|show me) (?:the |your )?(?:ai|claude) models$", re.I)
_HEARD = {"opis": "opus", "opes": "opus", "sonnets": "sonnet", "high ku": "haiku", "hiku": "haiku"}


def wanted(plain):
    """What a sentence asks about models: ("use", family, version words), ("newest",), ("named", words), ("list",) or None."""
    p = (plain or "").strip(" .!?")
    m = USE.match(p)
    if m:
        fam = (m.group("fam") or m.group("fam2")).lower(); ver = (m.group("ver") or m.group("ver2") or "").lower()
        nums = [_NUM.get(w, w) for w in re.findall(r"\d+|" + "|".join(_NUM), ver)]
        return "use", _HEARD.get(fam, fam), tuple(int(n) for n in nums)
    if USE_NEWEST.match(p):
        return ("newest",)
    if LIST.match(p):
        return ("list",)
    m = USE_NAMED.match(p)
    return ("named", (m.group("name") or m.group("name2")).strip()) if m else None


def find(family, ver=()):
    """The model a person named: that version, or with none the newest of the family. '' when the key's list doesn't have it."""
    listed = [m["id"] for m in listed_models()]
    have = listed or list(KNOWN)
    if not ver:
        return newest(family)
    ver = tuple(int(d) for d in str(ver[0])) if len(ver) == 1 and ver[0] > 9 else tuple(ver)          # "5.6" heard as "56"
    return next((m for m in have if line(m) == family and version(m) == ver), "")


def _flat(words):
    words = re.sub(r"\b(" + "|".join(_NUM) + r")\b", lambda m: _NUM[m.group(1)], str(words).lower())
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"\bpoint\b|\bdot\b|\bdash\b", " ", words))


def closest(words, ids):
    """The name in a service's list that these words mean ("g p t 5 mini" -> "gpt-5-mini"), or ''."""
    w = _flat(words)
    if not w:
        return ""
    same = [i for i in ids if w in (_flat(i), _flat(i.split("/")[-1]), _flat(i.split(":")[0]))]
    part = same or ([i for i in ids if w in _flat(i)] if re.search(r"\d", w) and len(w) >= 3 else [])      # half a name counts only with its number
    return min(part, key=len) if part else ""


# ------------------------------------------------------------------ standing in
def stand_in(model, tried=()):
    """The model to use when this one can't be: never a dearer one, and never one whose price isn't known. The newest of its own
    family first, then the most capable that costs no more. '' when there is none, which is for the person to decide."""
    cap = price(model) or price(DEFAULT)
    pool = [m["id"] for m in listed_models()] or list(KNOWN)
    seen = {bare_id(t) for t in tried} | {bare_id(model)}
    fits = [m for m in pool if bare_id(m) not in seen and not trouble(m) and price(m) and price(m)[0] <= cap[0] and price(m)[1] <= cap[1]]
    return max(fits, key=lambda m: (line(m) == line(model), ABLE.get(line(m), 0), version(m)), default="")


def instead(model, tried=()):
    """stand_in(), and for the quick model of the fast lane, which nothing undercuts, the cheapest one that costs no more than the
    main model the person chose (with the fast lane switched off, these requests would go to that one). '' when neither will do."""
    got = stand_in(model, tried)
    if not got and bare_id(model) == FAST:
        main = _settings().get("model") or DEFAULT; cap = price(main) or price(DEFAULT); out = {bare_id(t) for t in (*tried, model)}
        fits = [m for m in ([m["id"] for m in listed_models()] or list(KNOWN)) if bare_id(m) not in out and not trouble(m)
                and price(m) and price(m)[0] <= cap[0] and price(m)[1] <= cap[1]] if bare_id(main) != FAST else []
        got = min(fits, key=lambda m: (price(m)[1], [-n for n in (*version(m), 0, 0)]), default="")
    return got


def usable(model):
    """The model to ask right now for this choice: itself, or its stand-in while it is known not to work. Always returns one."""
    return (instead(model) or model) if trouble(model) else model


_NOTICE = {"text": "", "at": 0.0}


def _stood_in(asked, got, why):
    """Say once a day that another model answered, and why."""
    text = f"{name(asked)} {why}, so I'm using {name(got)}." + (" That costs more a request." if _dearer(got, asked) else "")
    key = f"{asked}>{got}"
    print(f"   ({text})")
    try:
        if time.time() - float(_part("said").get(key) or 0) < DAY:
            return
    except (TypeError, ValueError):
        pass
    _keep("said", key, time.time()); _NOTICE.update(text=text, at=time.monotonic())


def notice(take=False):
    """What there is to tell the person about models, if it is fresh. take: it has now been told."""
    text = _NOTICE["text"] if time.monotonic() - _NOTICE["at"] < 90.0 else ""
    if take:
        _NOTICE["text"] = ""
    return text


# ------------------------------------------------------------------ asking Claude
def _left_out(model):
    """The settings this model refused in the last week."""
    got = _part("refuses").get(model)
    try:
        return set(got["what"]) & set(OPTIONAL) if got and time.time() - float(got["at"]) < 7 * DAY else set()
    except (KeyError, TypeError, ValueError):
        return set()


def _named_in(error):
    """The optional settings an error's words point at. Only a short cut: with no hint, all of them are left out."""
    t = str(error).lower()
    return {k for k, rx in (("output_config", r"output_config|effort"), ("cache_control", r"cache_control"), ("fallbacks", r"fallback|anthropic-beta")) if re.search(rx, t)}


def status_of(error):
    try:
        return int(getattr(error, "status_code", None) or 0)
    except (TypeError, ValueError):
        return 0


def _takes_fallbacks(model):
    """Can another model finish a request this one declines? Not on Haiku, nor before generation 5."""
    return line(model) != "haiku" and version(model)[:1] >= (5,)


def _send(client, model, left_out, safety_net, kw):
    kw = {k: v for k, v in kw.items() if k not in left_out}
    most = next((m.get("most") for m in listed_models() if m["id"] == model), 0)
    if most and kw.get("max_tokens", 0) > most:
        kw["max_tokens"] = most
    if safety_net and "fallbacks" not in left_out and _takes_fallbacks(model):
        # Opus and Fable can decline a request with stop_reason "refusal"; with this another model picks the turn up inside
        # the same call, instead of the command silently dying.
        return client.beta.messages.create(model=model, betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
    return client.messages.create(model=model, **kw)


def create(client, model, safety_net=False, **kw):
    """One request to Claude. Returns (the answer, the model that was asked). See the top of this file for what it puts right.

    What it can't put right is raised as it came: a wrong key, no credit, no internet, a busy service. The library has
    already tried those again by itself."""
    first, tried, doubt = None, [], ""
    now = usable(model)
    while now and len(tried) < 4:
        tried.append(now); left_out = _left_out(now); before = set(left_out)
        while True:
            try:
                resp = _send(client, now, left_out, safety_net, kw)
            except Exception as e:
                code = status_of(e); first = first or e
                if code in (400, 422) or isinstance(e, TypeError):              # (TypeError: a library too old to know a setting)
                    if re.search(r"credit balance|billing", str(e), re.I):
                        raise
                    here = {k for k in OPTIONAL if k in kw or (k == "fallbacks" and safety_net and _takes_fallbacks(now))} - left_out
                    if here:
                        left_out |= (_named_in(e) & here) or here
                        continue
                    if doubt:                                                    # two models refuse it bare: the request is at fault, not they
                        raise first
                    doubt = now
                elif code in (403, 404, 410):
                    if len(tried) == 1:
                        refresh(client, 6.0)                                     # what is there now, so a stand-in isn't guessed at
                    _keep("trouble", now, {"why": "isn't available with this key", "at": time.time()})
                else:
                    raise
                break
            if left_out != before:
                print(f"   ({name(now)} did not accept: {', '.join(sorted(left_out - before))}. Left out from now on)")
                _keep("refuses", now, {"what": sorted(left_out), "at": time.time()})
            if doubt:                                                            # another model took the same request, so it was that model
                _keep("trouble", doubt, {"why": "won't work with this key", "at": time.time()})
            if now != model:
                _stood_in(model, now, trouble(model))
            return resp, now
        now = instead(model, tried)
    raise first


def why(error, model=""):
    """An error in plain words, for the person."""
    kind, code = type(error).__name__, status_of(error)
    if code == 401 or kind == "AuthenticationError": return "Claude did not accept the key. Check it in my settings."
    if code == 402 or re.search(r"credit balance|billing", str(error), re.I): return "The Claude account is out of credit."
    if code in (403, 404, 410):
        up = next((m for m in ("claude-sonnet-5-6", DEFAULT) if not trouble(m) and _dearer(m, model)), "")
        return f"{name(model)} isn't available with this key" + (f", and nothing else costs as little. Say use {name(up)} to switch: {price_words(up)}." if up else ".")
    if code == 429: return "Claude says this key has reached its limit for now. Try again in a minute."
    if code == 529 or code >= 500: return "Claude is busy right now. Try again in a minute."
    if kind in ("APIConnectionError", "APITimeoutError"): return "I can't reach Claude. Check the internet connection, then say that again."
    return ""


# ------------------------------------------------------------------ other services and models on this computer
def is_local(url):
    host = str(url or "").lower().split("//")[-1].split("/")[0]
    host = host[1:].split("]")[0] if host.startswith("[") else host.split(":")[0]
    return host in ("localhost", "::1") or host.endswith(".local") or bool(re.match(r"^(?:127\.\d+|10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+$", host))


def read_list(raw):
    """(names, {name: (dollars in, out per million)}) from a service's "which models" answer. OpenRouter gives prices as well."""
    try:
        got = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        rows = (got.get("data") or got.get("models") or []) if isinstance(got, dict) else got
    except (ValueError, UnicodeDecodeError, AttributeError):
        return [], {}
    ids, prices = [], {}
    for m in rows if isinstance(rows, list) else []:
        i = str((m.get("id") or m.get("name") or "") if isinstance(m, dict) else "").split("models/", 1)[-1]
        if not i:
            continue
        ids.append(i)
        try:
            prices[i] = (float(m["pricing"]["prompt"]) * 1e6, float(m["pricing"]["completion"]) * 1e6)
        except (KeyError, TypeError, ValueError):
            pass
    return ids, prices


def in_list(model, ids):
    """Is it there? Ollama lists "llama3" as "llama3:latest"; OpenRouter takes a listed name with ":free" or ":online" after it."""
    return model in ids or model + ":latest" in ids or model.split(":")[0] in ids


NOT_CHAT = re.compile(r"embed|whisper|tts|speech|audio|guard|moderation|image|transcribe|rerank|dall|realtime|bge-|minilm", re.I)


def other_choice(model, ids, prices=None, local=False):
    """(a model that can take over at once or '', [the nearest names to offer]). At once only when it can't cost more: a model on this
    computer, or a price list that says so. Anything else is the person's to pick."""
    import difflib
    ids = [i for i in ids if i != model and not NOT_CHAT.search(i)]
    maker = model.split("/")[0] if "/" in model else ""
    fam = re.split(r"[\d:]", model.split("/")[-1])[0].strip("-. ")
    near = sorted(ids, key=lambda i: (bool(maker) and i.startswith(maker + "/"), bool(fam) and fam in i, difflib.SequenceMatcher(None, model, i).ratio()), reverse=True)
    if local:
        return (near[0] if near else ""), near[:3]
    was = (prices or {}).get(model)
    if was:
        for i in near[:20]:
            p = prices.get(i)
            if p and 0 <= p[0] <= was[0] and 0 <= p[1] <= was[1] and (not maker or i.startswith(maker + "/")):
                return i, near[:3]
    return "", near[:3]


def service_prices(url):
    got = _part("services").get(url)
    return {k: tuple(v) for k, v in got.items() if isinstance(v, (list, tuple)) and len(v) == 2} if isinstance(got, dict) else {}


def note_prices(url, prices, model):
    """Remember what the model in use costs, so a stand-in can be compared after it has gone from the list."""
    if model in prices:
        _keep("services", url, {model: list(prices[model])})


def service_model(url, model):
    """The model to ask at this service: the one chosen, or its stand-in while that one is known to be gone."""
    got = _part("gone").get(f"{url}|{model}")
    try:
        return str(got["use"]) if got and got.get("use") and time.time() - float(got["at"]) < DAY else model
    except (KeyError, TypeError, ValueError):
        return model


def service_gone(url, model, use=""):
    _keep("gone", f"{url}|{model}", {"use": use, "at": time.time()})
    if use:
        text = f"{model} isn't there any more, so I'm using {use}."; print(f"   ({text})"); _NOTICE.update(text=text, at=time.monotonic())


def service_back(url, model):
    """The chosen model answers again: forget its stand-in."""
    if f"{url}|{model}" in _part("gone"):
        _keep("gone", f"{url}|{model}", None)


class Gone(RuntimeError):
    """The service no longer has the model, and which one to use instead is the person's choice. str() is what to tell them."""


def fit(url, model, body):
    """The request with what this model refused before already put right."""
    got = _part("refuses").get(f"{url}|{model}")
    try:
        what = got["what"] if got and time.time() - float(got["at"]) < 7 * DAY else []
    except (KeyError, TypeError, ValueError):
        what = []
    for k in what:
        body = _without(body, k)
    return body


def _without(body, k):
    body = dict(body)
    if k == "max_tokens" and "max_tokens" in body:
        body["max_completion_tokens"] = body.pop("max_tokens")               # the newer name for the same limit
    else:
        body.pop(k, None)
    return body


def refused(body, status, text):
    """The one setting a service's error is about, if the request can do without it: "temperature", "max_tokens"... or ''."""
    if status not in (400, 422):
        return ""
    try:
        err = json.loads(text).get("error"); said = str((err or {}).get("param") or "") if isinstance(err, dict) else ""
    except (ValueError, AttributeError):
        said = ""
    for k in ("max_tokens", "max_completion_tokens", "temperature", "tool_choice", "usage"):
        if k in body and (said == k or (not said and re.search(rf"\b{k}\b", text) and re.search(r"support|unknown|unrecogni|unexpected|not permitted|not allowed|invalid|extra", text, re.I))):
            return k
    return ""


def remember_refusal(url, model, k):
    key = f"{url}|{model}"; got = _part("refuses").get(key) or {}
    print(f"   ({model} does not take {k}: left out from now on)")
    _keep("refuses", key, {"what": sorted(set(got.get("what") or []) | {k}), "at": time.time()})


def says_gone(status, text):
    """Is this error "no such model"?"""
    if status not in (400, 404, 410, 422):
        return False
    return bool(re.search(r"model_not_found|model_decommissioned|no longer (?:available|supported)|(?:invalid|unknown) model|not a valid model|"
                          r"model\b.{0,80}(?:not found|does not exist|doesn't exist|decommissioned|deprecated|retired|not available)|no such model|try pulling it|no endpoints found for", text, re.I | re.S))

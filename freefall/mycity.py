"""The person's city, for what needs one (the weather).

Told in ordinary words ("my city is Seattle", "default to Seattle", "you should default to Seattle being your city") it is kept
as home_city and used from then on. Not told, the city is guessed once from the internet address, and the first answer that
uses the guess says so and asks to be put right ("no, Tacoma").

The guess comes from GeoJS (geojs.io: free, no key, HTTPS, no access logs by its own privacy page). It is asked only when a
request needs a city and there is none, never at the start and never in practice mode. Nothing is sent but the request itself,
which carries the internet address as every request does. The answer (city, region, a rough latitude and longitude) stays in
the settings on this computer, is not passed to the AI, and is not looked up again. No answer: Bubbl asks for the city.
"Don't guess my city" (setting guess_city) turns it off."""
import re
import time

import common

URL = "https://get.geojs.io/v1/ip/geo.json"
SOURCE = "GeoJS"
FIX_FOR = 120.0         # seconds after "tell me the city you'd like" in which "no, Tacoma" is about the city

# What stands round the request and changes nothing: "remember that", "from now on", "you should", "actually".
_LEAD = re.compile(r"^(?:(?:hey|hi|ok|okay|so|um+|uh+|well|yeah|yes|no|nope|nah|and|but|also|actually|sorry|wait|please|just|again|always|instead|(?:can|could|will|would) you(?: please)?|"
                   r"you (?:should|can|could|need to|have to|must)(?: just)?|i (?:want|need|would like) you to|i'd like you to|i(?: just)? (?:said|meant|mean)|let's|"
                   r"(?:please )?remember(?: that)?|keep in mind(?: that)?|note(?: that)?|fyi|for (?:the )?weather(?: stuff| things)?|from now on|by default|in general|"
                   r"(?:that'?s|that is|it'?s|it is|this is) (?:wrong|incorrect|not (?:right|correct|it|true|my city))|(?:that'?s )?(?:the )?wrong (?:city|town|place|location)|incorrect|wrong)\b[ ,.;:!-]*)+")
_TAIL = re.compile(r"[ ,.;!]+(?:please|thanks|thank you|from now on|by default|as (?:my|the|your) default|for me|now|instead|okay|ok|though|actually|always|going forward|every time|(?:for|when it comes to) (?:(?:the )?weather(?: stuff| things)?|everything|anything|all of that|stuff like that|things like that)|"
                   r"(?:and )?not (?:in )?[a-z .'-]+)$")
_CITY = r"(?:(?:home |default |weather |usual |current )*(?:city|town|home ?town)|(?:home |weather |usual |current )*location)"
_MY = r"(?:my|our|your)"
_X = r"(?P<x>[a-z][a-z .,'-]*?)"
# About the person's city whatever the word is ("my city is Bothell"): it is looked up before it is kept.
_SAID = [re.compile(rf"^(?:{p})$") for p in (
    rf"{_MY} {_CITY} (?:is|was|should be|should always be|will be|would be)(?: always)?(?: in| at| near)? {_X}",
    rf"(?:default|defaults|set|switch|change|stick)(?: it| things| everything)? to {_X},? (?:being|as|for|to be|is) {_MY} {_CITY}",
    rf"(?:use|set|make|have|keep|put|save|store|treat|take|pick|add|assume|count) {_X} (?:as|for|to be|is|be|being) {_MY} {_CITY}",
    rf"(?:use|set|make|have|keep|put|save|treat) {_X} {_MY} {_CITY}",
    rf"(?:set|change|switch|make|update|default) {_MY} {_CITY} (?:to|as|be|is)(?: be)?(?: in)? {_X}",
    rf"(?:i|we)(?: actually| now| currently)? (?:live|reside)(?: now)? (?:in|near|at|just outside(?: of)?|outside(?: of)?) {_X}",
    rf"(?:i'm|i am|we're|we are)(?: actually| now| currently)? living (?:in|near) {_X}",
    rf"{_X}(?: is|'s| should(?: always)? be) {_MY} {_CITY}", rf"(?:set|make) {_MY} {_CITY} {_X}",
    rf"(?:the |my )?weather should(?: always)? be for {_X}",
)]
# About a city only when the word is one Bubbl knows ("default to dark mode", "I'm in a meeting", "change the location to Downloads").
_MAYBE = [re.compile(rf"^(?:{p})$") for p in (
    rf"(?:default|defaults)(?: it)? to {_X}", rf"(?:i'm|i am|we're|we are)(?: actually| now| currently)?(?: based| located)? (?:in|near|out of) {_X}",
    rf"assume (?:i'm |i am |we're |that i'm )?(?:in )?{_X}", rf"(?:i|we)(?: just|'ve|'ve just| have| have just)? (?:moved|relocated) to {_X}",
    rf"(?:default|set|switch|change)(?: it)? to {_X},? (?:being|as|for|to be) the {_CITY}", rf"(?:use|set|make|keep|put|save) {_X} (?:as|for|to be) (?:the )?(?:default )?(?:{_CITY}|default)",
    rf"(?:set|change|switch|make|update)(?: the)? {_CITY} (?:to|as|be) {_X}", rf"the {_CITY} (?:is|should be) {_X}",
    rf"{_X} (?:is|'s) where (?:i|we) (?:live|am|are|'m)", rf"my (?:default|home|home base) (?:is|should be) {_X}",
    rf"for (?:the )?weather(?: stuff| things| questions)?,? (?:always |just )?(?:use|assume|default to|go with) {_X}",
    rf"(?:use|assume|default to) {_X} for (?:the |my )?(?:weather|forecast|city|location)(?: stuff| things| questions)?",
    rf"(?:always )?(?:give|show|tell|use)(?: me)? the weather (?:for|in) {_X} (?:by default|from now on|as (?:my|the) default)")]
# Bubbl asked for the city, or told its guess, a moment ago: a short answer is about that.
_FIX = [re.compile(rf"^(?:{p})$") for p in (
    rf"(?:it's|it is|it should be|should be|i'm in|i am in|i'm from|i am from|i'm near|we're in|i meant|i said) (?:the city of )?{_X}",
    rf"(?:make it|try|use|change it to|set it to|switch to|i'd like|i want|i would like|go with|default to|put) (?:the city of )?{_X}", rf"{_X}")]
_CORRECTS = re.compile(r"^(?:no|nope|nah|actually|sorry|wrong|incorrect|(?:that'?s|that is|it'?s|it is) (?:wrong|incorrect|not (?:right|correct|it|true|my city))|(?:that'?s )?(?:the )?wrong (?:city|town|place|location))\b")
_NOT_ONE = re.compile(r"\b(?:it|that|this|these|those|one|here|there|my|your|our|me|you|i|he|she|they|we|mode|voice|windows?|tab|page|screen|app|browser|files?|folder|button|bigger|smaller|wrong|incorrect|"
                      r"off|on|not|set|saved|missing|a|an|what|where|which|who|how|why|when|is|are|do|does|did|can|should|same|different|weather|timer|now|later|stop|yes|no|yeah|okay|ok|cancel|nothing|never|"
                      r"unknown|somewhere|nowhere|minutes?|hours?|settings?|steer|steering|showing|answering|clicking|asking|scroll|press|tell|give|documents|downloads|desktop|drive|dropbox|onedrive|"
                      r"top|bottom|left|corner|middle|center|side|monitor|taskbar|default)\b")
_NOT_ALONE = re.compile(r"(?:the )?(?:right|correct|good|great|cool|nice|perfect|awesome|fine|thanks?|sure|private|home|work|city|town|location|time|show|answer|click|open|close|play|pause|type|turn|make|find|search|call|send|mute|unmute|hello|hi|hey|"
                        r"again|next|back|up|down|big|small|beautiful|boring|interesting|undo|redo|copy|paste|save|help|dark|light|english|spanish|french|german)")
_BARE_WRONG = re.compile(r"^(?:(?:no|nope|actually|sorry)[ ,.!]*)*(?:(?:that'?s|that is|it'?s|it is|this is|you'?re) (?:wrong|incorrect|not (?:right|correct|it|my city|where i (?:am|live)))|(?:that'?s )?(?:the )?wrong (?:city|town|place|location)|"
                         r"(?:my |the )?(?:city|location) is (?:wrong|incorrect|not right)|i(?:'m| am) not in [a-z .,'-]+|i don'?t live (?:there|in [a-z .,'-]+)|not (?:there|my city))$")
_WHICH = re.compile(r"^(?:(?:do you know )?(?:what(?:'s| is)|which is) (?:my|your|the) (?:(?:home |default |weather |current )*(?:city|town|location))(?: set to| for the weather)?|which (?:city|town|location) (?:are you using|do you use|do you have|is (?:it )?set)(?: for me| for the weather)?|"
                    r"what (?:city|town|location) (?:are you using|do you use|do you have|do you think i'm in|am i in|is (?:it )?set)(?: for me| for the weather)?|where do you think i (?:am|live)|(?:do you know )?where (?:do )?i live)$")
_FORGET = re.compile(r"^(?:forget|clear|delete|remove|erase|reset) (?:my|the) (?:(?:home |default |weather |saved )*(?:city|town|location))$")
_NO_GUESS = re.compile(r"^(?:(?:don'?t|do not|never|stop) (?:guess(?:ing)?|look(?:ing)? up|find(?:ing)?|us(?:e|ing)|track(?:ing)?|check(?:ing)?) (?:my (?:city|location|town|(?:ip|internet)(?: address)?)|where i (?:am|live))(?: (?:from|with|by|using) (?:my|the) (?:ip|internet)(?: address)?)?)$")
_GUESS = re.compile(r"^(?:(?:you can |go ahead and |start )?(?:guess(?:ing)?|find(?:ing)?|look(?:ing)? up|work out) (?:my (?:city|location|town)|where i (?:am|live))(?: again| yourself| by yourself)?(?: (?:from|with|by|using) (?:my|the) (?:ip|internet)(?: address)?)?|"
                    r"(?:use|go by) (?:my|the) (?:ip|internet)(?: address)?(?: (?:for|to find) (?:my )?(?:city|location|the weather|town))?)$")


def words(text):
    """The request as it is compared: lower case, plain apostrophes, no wake word or end mark."""
    s = (text or "").lower().replace("\u2019", "'").replace("\u2018", "'").replace("\x01", "")
    s = common._WAKE.sub("", re.sub(r"[\u201c\u201d\"]", "", s))
    return re.sub(r"\s+", " ", re.sub(r"[?!.\s]+$", "", s)).strip()


def _strip(s):
    return _LEAD.sub("", s, count=1).strip() or s


def known(x):
    """Is it a city Bubbl already knows by name (its table of time zones, or the zone database)? No look-up."""
    x = common.place(x).lower().strip(" ,.")
    if common.zone_for(x) and x not in common._SPREAD:
        return True
    return "," in x and bool(common.zone_for(x.split(",")[0])) or any(x.endswith(" " + st.lower()) and common.zone_for(x[: -len(st) - 1]) for st in common.STATES.values())


def _clean(x):
    x = (x or "").strip(" ,.")
    for _ in range(3):
        x = _TAIL.sub("", x).strip(" ,.")
    x = re.sub(r"^(?:in|at|near|the city of|downtown) ", "", common.place(x)).strip(" ,.")
    return x if 1 < len(x) <= 40 and len(x.split()) <= 5 and not _NOT_ONE.search(x) and not _NOT_ALONE.fullmatch(x) else ""


def said(text, fixing=False):
    """(the city someone just gave as theirs, how sure) or ("", ""). "sure": the words can mean nothing else. "maybe": only a short
    answer to a question or a guess of Bubbl's a moment ago (fixing), so it counts if there is such a place."""
    s = words(text)
    if not s or len(s.split()) > 24 or re.match(r"^(?:what|where|which|who|how|why|when|is|are|do|does|did)\b", s):
        return "", ""
    s0 = _strip(s)
    for t in dict.fromkeys((s, s0, _TAIL.sub("", s0).strip())):
        for rx in _SAID:
            m = rx.match(t)
            if m and _clean(m.group("x")): return _clean(m.group("x")), "sure"
        for rx in _MAYBE:
            m = rx.match(t); x = _clean(m.group("x")) if m else ""
            if x and known(x): return x, "sure"
    if fixing:
        # "no, Tacoma", "it's Tacoma", "not Seattle, Tacoma", "Tacoma, not Seattle"
        t = re.sub(r"^not (?:in )?[a-z .'-]+?,\s*(?:it's |but |i'm in |in )?", "", s0); no = bool(_CORRECTS.match(s)) or t != s0
        for n, rx in enumerate(_FIX):
            m = rx.match(t); x = _clean(m.group("x")) if m else ""
            if x and len(x.split()) <= 4: return x, "sure" if known(x) else "maybe" if not no and n else "likely"
    # Said some other way ("so for anything like that assume Seattle is where I'm at"): a city it knows by name, beside words
    # that can only be about where the person is. Anything else is left to the AI, which can set it too.
    if re.search(r"\b(?:my|your|our|default|home) (?:default |home |weather )?(?:city|town|location|home ?town|home base)\b|\bwhere (?:i|we)(?:'m| am|'re| are)?(?: live| living| based| at)?\b", s) \
            and re.search(r"\b(?:default|remember|set|use|assume|keep|save|treat|always|should|is|being|as|to)\b", s) \
            and not re.search(r"\b(?:time|flights?|hotels?|fly|email|message|text|type|write|open|search|near|from|distance|far|directions?|drive|map|trip|book|play|draw|picture|slide)\b", s):
        hits = [n for n in sorted(common.ZONES, key=len, reverse=True) if len(n) > 3 and n not in common._SPREAD and re.search(rf"\b{re.escape(n)}\b", s)]
        if hits and all(n in hits[0] for n in hits): return hits[0], "sure"
    return "", ""


def fixing(st):
    """Was the city asked for, or a guess told, a moment ago?"""
    return time.monotonic() < getattr(st, "_city_open", 0.0)


def is_fix(st, heard):
    """Words heard without the wake phrase that put a guess right: "yes" (they can mean nothing else), "maybe" (a word or two said
    straight after it: a town, if there is one of that name) or "". Other talk in the room is not taken."""
    if not fixing(st): return ""
    s = words(heard)
    if _BARE_WRONG.match(s): return "yes"
    x, how = said(heard, fixing=True)
    if not x or len(s.split()) > 9: return ""
    if known(x) or how == "likely" and len(x.split()) <= 3: return "yes"
    return "maybe" if how == "maybe" and len(s.split()) <= 3 and time.monotonic() < getattr(st, "_city_said", 0.0) + 30 and not common.match(heard) else ""


def look_up():
    """{"name", "lat", "lon"} for the city this computer's internet address is in, or None (no internet, blocked, no city known)."""
    try:
        d = common._get(URL, timeout=4.0)
        if not isinstance(d, dict): return None
        city, region, country = (re.sub(r"[^\w .,'()-]", "", str(d.get(k) or ""))[:60].strip() for k in ("city", "region", "country"))
        lat, lon = float(d.get("latitude")), float(d.get("longitude"))
        if not city or not (-90 <= lat <= 90 and -180 <= lon <= 180): return None
        more = region if str(d.get("country_code") or "").upper() == "US" else country
        return {"name": city + (f", {more}" if more and more != city else ""), "lat": round(lat, 2), "lon": round(lon, 2)}
    except Exception as e:                                    # whatever goes wrong here, Bubbl asks for the city as it always did
        print(f"   (the city look-up went wrong: {type(e).__name__})")
        return None


def guess(st, cfg):
    """The guessed city: the one kept, or looked up now. None: ask the person."""
    if cfg.get("guess_city") is False: return None
    kept = cfg.get("city_guess")
    if isinstance(kept, dict) and kept.get("name") and isinstance(kept.get("lat"), (int, float)) and isinstance(kept.get("lon"), (int, float)):
        return kept
    if time.monotonic() - getattr(st, "_city_failed", -1e9) < 60: return None          # it just failed: ask, rather than keep them waiting again
    common.zoomer.bubble("Finding your city", "thinking", ttl=8)
    found = look_up()
    if not found:
        st._city_failed = time.monotonic(); return None
    print(f"   (city from the internet address, by {SOURCE}: {found['name']})")
    st.save_settings({"city_guess": found})
    return found


def tell(st, found, out, when, asked):
    """The first answer that uses a guess says where the city came from, and listens for a correction."""
    if found.get("told") or not isinstance(out, dict) or "card" not in out: return out
    city = found["name"].split(",")[0]
    note = f"I got {city} from your internet address. If that's wrong, tell me the city you'd like."
    st.save_settings({"city_guess": {**found, "told": True}})
    st._weather_asked = (when, asked); st._city_said = time.monotonic(); st._city_open = st._city_said + FIX_FOR
    head, text, source = out["card"]
    return {**out, "say": f"{out['say']} {note}", "card": (head, f"{text} {note}", f"{source}, {SOURCE}")}


def keep(st, city):
    """Keep the city they gave. Returns what to say, or None when no such place is found (nothing is kept)."""
    name = city
    if not st.args.dry_run:
        common.zoomer.bubble(f"Setting your city to {common.title(city)}", "thinking", ttl=8)
        found = common.geocode(city)
        if found: name = found["name"]
        elif common.REACHED[0]: return None
    st.save_settings({"home_city": name, "city_guess": None})
    print(f"   (weather city: {name})")
    return f"Got it: I'll use {common.title(name) if name == city else name} for the weather."


def _plain(s):
    import unicodedata
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", s.lower()))


def handle(st, raw, command, save_settings, load_settings, is_command=lambda t: False):
    """True when it was about which city is the person's. Called before anything else can take the words for a window or a note."""
    s = words(raw); st0 = _strip(s)
    open_now = fixing(st)
    if open_now and _BARE_WRONG.match(s):
        print(f"\n> {command}   (the city is wrong)"); st._city_open = time.monotonic() + 45
        st.say("Which city should I use instead?", "heard"); return True
    if _WHICH.match(s):
        cfg = load_settings(); g = cfg.get("city_guess") or {}
        print(f"\n> {command}   (which city)")
        if cfg.get("home_city"): st.say(f"{_shown(cfg['home_city'])}. You told me that one.", "heard")
        elif g.get("name"): st._city_open = time.monotonic() + FIX_FOR; st.say(f"{g['name']}. I got it from your internet address. If that's wrong, tell me the city you'd like.", "heard")
        else: st.say("I don't have one yet. Say: my city is Seattle.", "heard")
        return True
    if _FORGET.match(st0):
        print(f"\n> {command}   (forget the city)"); save_settings({"home_city": "", "city_guess": None}); st.say("Forgotten.", "heard"); return True
    if _NO_GUESS.match(st0):
        print(f"\n> {command}   (no guessing the city)"); save_settings({"guess_city": False, "city_guess": None})
        st.say("Okay, I won't look it up. I'll ask when I need your city.", "heard"); return True
    if _GUESS.match(st0):
        print(f"\n> {command}   (guess the city again)"); save_settings({"guess_city": True, "home_city": "", "city_guess": None}); st._city_failed = -1e9
        st.say("Okay. Next time I need your city, I'll get it from your internet address.", "heard"); return True
    city, how = said(raw, fixing=open_now)
    if not city: return False
    if how != "sure":
        # A word or two after a guess: "Bothell" is a town, "minimize everything" is not. Only a real place of that very name counts.
        if how == "maybe" and (common.match(raw) or _strip(s) == city and is_command(raw)): return False
        if not st.args.dry_run:
            hit = common.geocode(city)
            if common.REACHED[0] and (not hit or how == "maybe" and _plain(hit["name"].split(",")[0]) != _plain(city.split(",")[0])): return False
    if getattr(st, "unsure", False) and not open_now and not known(city): return False       # heard without the name: only a city it knows
    print(f"\n> {command}   (my city: {city})")
    st.save_settings = save_settings; st.load_settings = load_settings
    told = keep(st, city); waiting = getattr(st, "_weather_asked", None) if fixing(st) or time.monotonic() < getattr(st, "asked_until", 0) else None
    if told is None:
        st._city_open = time.monotonic() + 45
        st.say(f"I couldn't find a place called {common.title(city)}. Which city should I use?", "heard"); return True
    st._city_open = 0.0; st._weather_asked = None
    if waiting:
        out = common.weather_answer(st, "", waiting[0], waiting[1])
        common.show(st, "weather", command, out); return True
    st.say(told, "happy"); return True


def _shown(name):
    return name if name != name.lower() else common.title(name)


def for_model(cfg):
    """A line for the AI: only a city the person gave themselves, never the guess."""
    return f"The city they told you is theirs: {_shown(str(cfg['home_city']))[:60]}.\n" if cfg.get("home_city") else ""


def from_model(st, city, turn, save_settings, load_settings):
    """The AI heard them say their city in words the rules here don't know. Kept only if they did say that name: not one off a page."""
    x = _clean(city.lower()); heard = _plain(turn[0]) if turn else ""
    if not x or _plain(x.split(",")[0]) not in heard: return "failed: the person did not say that city"
    st.save_settings = save_settings; st.load_settings = load_settings
    told = keep(st, city.strip()[:60])
    return "failed: there is no place of that name" if told is None else f"saved. Tell them: {told}"

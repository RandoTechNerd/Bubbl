"""The words for the webcam: what each hat is called and which one a phrase means, and below, every way of asking for anything else to be worn.
No Qt here, so Bubbl can read it cheaply."""
import re

import webcam_looks as looks

NAMES = {"wizard": "a wizard hat", "party": "a party hat", "crown": "a crown", "top": "a top hat", "propeller": "a propeller hat",
         "cowboy": "a cowboy hat", "santa": "a Santa hat", "duck": "a rubber duck"}
ORDER = list(NAMES)
GOOFY = ("wizard", "party", "propeller", "duck")
WORDS = {"wizard": "wizard", "wizards": "wizard", "witch": "wizard", "witches": "wizard", "magic": "wizard", "magical": "wizard", "party": "party", "birthday": "party",
         "crown": "crown", "king": "crown", "kings": "crown", "queen": "crown", "queens": "crown", "royal": "crown", "top": "top", "magician": "top", "magicians": "top", "fancy": "top",
         "propeller": "propeller", "beanie": "propeller", "helicopter": "propeller", "spinning": "propeller", "cowboy": "cowboy", "cowgirl": "cowboy", "western": "cowboy",
         "santa": "santa", "santas": "santa", "christmas": "santa", "xmas": "santa", "holiday": "santa", "duck": "duck", "ducky": "duck", "duckie": "duck"}
ANY = {"goofy", "silly", "funny", "random", "crazy", "ridiculous", "wacky", "weird", "fun", "dumb", "stupid", "goofball", "some", "any", "new", "different", "another", "other"}
PLAIN = {"big", "little", "small", "tiny", "huge", "giant", "nice", "cool", "cute", "red", "blue", "rubber", "gold", "golden", "tall", "pointy", "real", "really", "very", "super", "style", "type", "of", "a", "an", "the"}


def kind_of(words):
    """'a big wizard' -> 'wizard'; 'goofy' or nothing -> '' (any of them); a hat that isn't here -> None."""
    left = []
    for w in (words or "").lower().replace("'", "").split():
        if w in WORDS:
            return WORDS[w]
        if w not in ANY and w not in PLAIN:
            left.append(w)
    return None if left else ""


# ------------------------------------------------------------------ anything else worn on the webcam (webcam_looks.py): what was asked for


_C = r"(?:(?:bright|deep|really|very) )?(?:" + looks._COLOR_NAMES + r")"
_CAM = r"(?:web ?cam(?:era)?|camera|cam|video)"
_WHOEVER = r"(?:who ?ever|(?:(?:the|any|a|which ?ever) )?(?:person|one|guy|girl|man|woman|kid|player|people|body|somebody|someone|anyone|anybody)(?: who| that)?)"
_HAS = r"(?:'?s| is| has| have)?(?: currently| now)? ?(?:holding|holds|hold|carrying|carries|got|has|have|having|with|gets|grabs|catches|catching)(?: got)?"
HOLDER = _WHOEVER + r" ?" + _HAS + r" (?:the |a |an |my |that |this |our )?(?P<thing>[\w'-]+(?: [\w'-]+)?)"
_LEFT = r"(?:the )?(?:person|one|guy|face|woman|man|kid|girl) (?:on|to|at|in) the (?:far )?(?:left|right|middle|center|centre)"
_ME = r"(?:me|myself|us|everyone|everybody|all of us|them|him|her|(?:that|this) (?:person|guy|girl|one)|" + _LEFT + r")"
_ONE = _ME[:-1] + r"|(?-i:[A-Z])[\w'-]+)"
_PART = (r"(?:upper lip|head|face|forehead|chin|jaw|nose|eyes?|eyebrows?|brows?|ears?|mouth|lips?|cheeks?|hair|neck|shoulders?|back|chest|body|belly|stomach|tummy|waist|hips?|arms?|forearms?|elbows?|hands?|wrists?|fingers?|fingertips?|knuckles?|"
         r"thumbs?|legs?|knees?|thighs?|shins?|feet|foot|teeth|skin)")
_MY = r"(?:my|our|his|her|their|everyone'?s|everybody'?s|all our|(?-i:[A-Z])[\w-]*'s)"
_AT = r"(?:on(?: top of)?|onto|over|around|behind|in|under|above|next to|beside|between|across|to)"
_PUT = r"(?:put|stick|pop|add|place|slap|throw|plop|draw|paint|attach|hang|strap|glue|tape|set|have)"
_GIVE = r"(?:give|get|lend|hand|draw)"
# Worn by people and by nothing else on a computer: any way of asking for one is about the webcam.
SURE = (r"(?:(?!the )[\w'-]+ (?:hat|crown|tiara|beanie)|ear ?muffs?|(?:eye ?)?brows?|uni ?brow|beards?|goatees?|side ?burns?|stubble|mo?u?stach(?:e|es|io)|(?:clown|pig|dog|red|elf|witch|big|long|pinocchio) nose|snout|beak|(?:bunny|cat|dog|elf|mouse|rabbit|wolf|fox|bear|cow|pig|donkey|animal|pointy|"
        r"big|floppy|vulcan) ears|(?:big|bunny|cat|dog|googly|bug|cartoon|anime|laser|glowing|third|cyclops|snake|red|blue|green|purple|huge|giant) eyes?|horns?|antlers|antennae?|halo|(?:\w+ )?wings|capes?|cloak|(?:\w+ )?tail|(?:suit of |suits of )?armou?r|robot(?:ic)? (?:hands?|arms?|legs?|face|eyes?|head|body|suit)|hook hands?|"
        r"(?:\w+ )?claws|(?:boxing )?gloves|mittens|gauntlets?|wigs?|afros?|mo ?hawk|mullet|pony ?tail|pig ?tails|dread ?locks|dreads|(?:thought|speech|talk|talking|thinking|word) (?:bubble|balloon|cloud)s?|eye ?patch|monocle|(?:face|war) ?paint|clown (?:face|make ?up)|"
        r"freckles|whiskers|(?:\w+ )?fangs|vampire teeth|gold teeth|buck teeth|tentacles|tusks?|mane|jet ?pack|(?:sun ?|\d-?d |nerd |funny |groucho |steampunk |deal with it )glasses|shades|goggles|bow ?ties?|super ?hero (?:suit|mask|costume|cape)|space ?suit|astronaut (?:suit|helmet)|light ?saber|"
        r"knight'?s? helmet|viking helmet|pirate (?:costume|outfit|hook)|tiger stripes|(?:cat|dog|lion|tiger|bear|panda|zombie|vampire|skeleton|alien|robot|monkey|fox|clown|animal) (?:face|mask|head|costume))")
# These could be something else, so they count when a person or a body part is named with them, or the webcam is open.
MAYBE = (r"(?:masks?|glasses|spectacles|headphones|head ?set|helmets?|headband|veil|(?:neck ?)?ties?|scarf|scarves|necklace|chain|pearls|lei|medal|badge|sash|(?:t-?)?shirts?|jacket|suit|tuxedo|tux|dress|hoodie|sweater|vest|coat|uniform|costume|outfit|robe|tattoos?|make ?up|"
         r"lipstick|eye ?shadow|eye ?liner|eye ?lashes|blush|ears?|eyes?|nose|mouth|teeth|tongue|lips|chin|hair(?:cut|do|style)?|braids|bangs|curls|bald head|horn|earrings?|piercings?|rings?|bracelets?|watch|parrot|sword|shield|wand|staff|axe|crossbow|bow and arrow|back ?pack|muscles|abs|six ?pack|biceps|"
         r"aura|flames|fire|sparkles|glitter|stars|hearts|butterfl(?:y|ies)|flowers?|flower crown|leaves|scars?|bandages?|stitches|tears|sweat|drool|hats?|crowns?|caps?|tiara|turban|bandana|hood|hands?|arms?|legs?|feet|shoes|boots|socks|skin|scales|feathers|fur|bubble|sign|wing|cat|dog|bird|dragon|snake|spider|"
         r"unicorn horn|clown nose|face|head|body)")
_A = r"(?:an? |another |some |the |my |one |two |three |four |a pair of |a set of |a couple of |a bunch of )?"
_NOT = re.compile(r"\b(?:summar|remind|note\b|notes\b|timer|alarm|call\b|music|song|volume|tab\b|window|page\b|file|folder|e-?mail|message|list of|picture|photo|image|recap|link|appointment|meeting|event|document|slide|cell\b|row\b|column|mute|speaker|hold\b|spotlight|break\b|minute|second|hour|calendar|password|name ?tag|it$|that$|this$|them$|those$|these$|pdf|spreadsheet|powerpoint)", re.I)
_LEAD = re.compile(r"^(?:(?:oh|or|hey|ok|okay|yeah|yes|so|now|and|then|also|well|maybe|actually|alright|all right|please|can you|could you|will you|would you|can we|could we|can i|could i|let'?s|let us|let me|let|just|go ahead and|hey bubbl|bubbl|bubble|how about|what about|why don'?t (?:you|we)|i want you to|i'?d like you to|"
                   r"i want|i wanna|we should|it could(?: even)? be(?: like)?|try to|try and|try)(?:,\s*|\s+))+", re.I)
_ING = {"putting": "put", "giving": "give", "adding": "add", "sticking": "stick", "making": "make", "turning": "turn", "wearing": "wear", "changing": "change", "tagging": "tag", "drawing": "draw", "throwing": "throw", "placing": "place", "having": "have", "trying": "try", "doing": "do", "taking": "take", "getting": "get", "dressing": "dress"}


def lead(p):
    """The request without what people say on the way in: "hey, let's try putting earmuffs on me" -> "put earmuffs on me"."""
    m = _LEAD.match(p); q = p[m.end():] if m else p; w = q.split(" ", 1)[0].lower()
    if w in _ING: return _ING[w] + q[len(w):]
    said = (m.group(0).lower() if m else "")
    if re.search(r"\b(?:i want|i wanna)\s*$", said): return "i want " + re.sub(r"^to (?=have|wear|try)", "to ", q)
    if re.search(r"\b(?:how about|what about|try|be|like)\s*$", said) and re.match(r"(?:an?|some|the|my)\b", q, re.I): return "try " + q
    return q


def _r(rx): return re.compile("^(?:" + rx + r")(?:,? (?:on|in|over|to) (?:my |the |this )?" + _CAM + r"(?: (?:window|picture|view|feed))?)?(?: (?:please|now|instead|too|as well|for me))*$", re.I)


HAIR = _r(rf"(?:make|turn|change|colou?r|dye|paint|switch) (?:the colou?r of )?(?P<w1>{_MY}) hair(?: colou?r)?(?: to| into| look)? (?P<c1>{_C})|{_GIVE} (?P<w2>{_ME}) (?P<c2>{_C}) hair|make it so (?:that )?(?P<w3>{_MY}) hair(?:'?s| is| looks| turns)? (?P<c3>{_C})|make it so (?:that )?(?P<w4>i) (?:have|got|'ve got) (?P<c4>{_C}) hair|i(?:'d| would)? (?:want|like|need)(?: to have)? (?P<c5>{_C}) hair|put (?P<c6>{_C}) hair on (?P<w6>{_ME})")
_TOPS = r"(?:t-?shirt|shirt|tee|top|sweater|sweat ?shirt|hoodie|jacket|dress|blouse|clothes|clothing|outfit|coat|vest|jersey|polo|cardigan|suit)"
CLOTHES = _r(rf"(?:make|turn|change|colou?r|dye|paint|switch) (?:the colou?r of )?(?P<w1>{_MY}|the) (?:(?P<f1>{_C}) )?{_TOPS}(?: colou?r)?(?: from (?P<g1>{_C}))?(?: to| into| look| be)? (?P<c1>{_C})|(?:make it so |make it look like |have it so )(?:that )?(?P<w2>{_MY}|the) (?:(?P<f2>{_C}) )?{_TOPS}(?:'?s| is| looks| turns| be| becomes)? (?P<c2>{_C})|{_GIVE} (?P<w3>{_ME}) (?:an? )?(?P<c3>{_C}) (?:t-?)?shirt|turn (?:the )?(?P<f4>{_C}) (?P<c4>{_C}) on (?P<w4>{_MY}) {_TOPS}")
_AS = r"(?:,? (?:as|with|that says?|saying|says|called|named|with the words?)(?: the words?)?:? (?P<as>.+))?"
TAG_HOLDER = _r(rf"(?:(?:put|stick|add|place) )?(?:an? |the )?(?:tag|label|mark|name ?tag|point (?:at|to|out)|highlight|follow|find|show)(?: on| over| above)? {HOLDER}{_AS}")
PUT_HOLDER = _r(rf"{_PUT} {_A}(?P<x>.+?) {_AT} (?:the head of )?{HOLDER}|{_GIVE} {HOLDER.replace('<thing>', '<thing2>')} {_A}(?P<x2>.+)")
_BUB = r"(?P<sort>thought|thinking|think|speech|talk|talking|word|chat|text)? ?(?:bubble|balloon|cloud)"
BUBBLE = _r(rf"(?:{_GIVE} (?P<w1>{_ME})|{_PUT}|show|make(?: me)?|i want|i'd like|try) (?:an? |the |another )?{_BUB}(?: (?:over|above|next to|beside|on|by|for|with|to|near) (?P<w2>{_ME}|{_MY} head))?(?:,? (?:that |which |where it )?(?:says?|saying|reads?|reading|with(?: the)? (?:words?|text)|containing|that is|thinking|:):? ?(?P<words>.+)|,? (?:with|of|about|thinking (?:of|about)|showing) (?P<about>.+))?")
SAY = _r(rf"(?:make|have) (?:it|(?:the |my )?(?:{_BUB.replace('?P<sort>', '')})|me) (?:say|think|read) (?P<words>.+)|change (?:the |my )?(?:{_BUB.replace('?P<sort>', '')})(?: words?| text)? to (?P<words2>.+)")
ON_PART = _r(rf"{_PUT} (?P<a>{_A})(?P<x>.+?) (?P<at>{_AT}) (?P<w>{_MY}) (?P<part>{_PART})|{_GIVE} (?P<w2>{_ME}) (?P<a2>{_A})(?P<x2>.+?) (?P<at2>{_AT}) (?P<w3>{_MY}) (?P<part2>{_PART})|(?:make|turn|change) (?P<w4>{_MY}) (?P<part3>{_PART}|{_TOPS})(?: look)?(?: like| into| to| be)? (?P<x3>.+)")
ON_ME = _r(rf"{_PUT} (?P<a>{_A})(?P<x>.+?) (?P<at>{_AT.replace("|to)", ")")}) (?P<w>{_ONE})|put (?P<w2>{_ONE}) in (?P<a2>{_A})(?P<x2>.+)")
ON_CAM = re.compile(rf"^(?:{_PUT}|show|make|give me) (?P<a>{_A})(?P<x>.+?) (?:on|over|in|onto|to) (?:my |the |this )?web ?cam(?:era)?(?: (?:window|picture|view|feed))?$", re.I)
GIVE_ME = _r(rf"{_GIVE} (?P<w>{_ONE}) (?:to wear )?(?P<a>{_A})(?P<x>.+)")
WANT = _r(rf"(?:(?:i|we) (?:want|need|wanna|would like|'d like)|i'?d like|wear|do(?= an?\b| some\b| the\b)|try(?: on)?|have me (?:in|with|wear(?:ing)?))(?: to (?:have|wear|try(?: on)?))? (?P<a>{_A})(?P<x>.+)|(?:have|wear) (?P<a2>{_A})(?P<x2>.+)")
BE = _r(rf"(?:turn|change|transform|morph) (?P<w1>{_ME}) into (?P<x1>.+)|make (?P<w2>{_ME}) (?:look|appear) (?P<x2>(?:like )?.+)|dress (?P<w3>{_ME})(?: up)? (?:as|like|in) (?P<x3>.+)|make it (?:so|look like|seem like|look as if|look as though) (?:that )?i(?:'m| am| look like) (?P<x4>.+)")
HAVE = _r(rf"make it (?:so|look like) (?:that )?(?P<w>i|we|everyone|everybody)(?:'ve got| have| has| got| had| am wearing|'m wearing) (?P<a>{_A})(?P<x>.+)|make (?P<w2>{_ME}) (?:have|wear) (?P<a2>{_A})(?P<x2>.+)|let (?P<w3>{_ME}) have (?P<a3>{_A})(?P<x3>.+)")
ME = _r(rf"make (?P<w>{_ONE}) (?P<x>.+)")
_MADE = re.compile(r"(?:bald|balding|(?:look )?(?:older|old|younger|young)|ripped|furry|a (?:zombie|robot|cyborg|pirate|vampire|ghost|clown|skeleton|knight|super ?hero|ninja|wizard|witch|alien|cat|dog|lion|tiger|panda|bunny|unicorn|mermaid|viking|cowboy|astronaut|cartoon|werewolf|snowman|scarecrow|princess|prince|king|queen|fairy|elf))$", re.I)
ON_THING = _r(rf"{_PUT} (?P<a>{_A})(?P<x>.+?) (?:on|onto|on top of|over|around|above) (?:the |my |that |this |a )(?P<thing>[\w'-]+(?: [\w'-]+)?)")
TAG_THING = _r(r"(?:tag|label|name) (?:the |my |that |this )(?P<thing>[\w'-]+(?: [\w'-]+)?)(?:,? (?:as|with|called|named|that says|saying) (?P<as>.+))?")
BACK = _r(r"(?:put|send|teleport|take) (?P<w>me|us) (?P<x>(?:on|in|inside|under|at|to|into|underwater|among|on top of) .+)|(?:make it (?:look like )?|let it )(?P<x2>(?:snow|rain|storm|look like .+|night|sunset)\w*(?: .+)?)|(?:change|make|set|turn) (?:my |the )?(?:web ?cam )?background (?:to |into |look like |be )?(?P<x3>.+)")
OFF = _r(rf"(?:take|get|pull) (?:the |my |his |her |that |those |all the )?(?P<x1>.+?) (?:off|away)(?: (?:of )?(?:me|us|everyone|my \w+))?|(?:take|pull) off (?:the |my |that |those )?(?P<x2>.+?)(?: (?:from|of) (?:me|us|everyone|my \w+))?|(?:remove|lose|ditch|get rid of|clear|drop|delete) (?:the |my |that |those )(?P<x3>.+?)(?: from (?:me|us|my \w+))?|no more (?P<x4>.+)")
NORMAL = _r(rf"(?:make|turn|change|put) (?:my |the )(?P<x>hair|{_TOPS})(?: colou?r)? (?:back(?: to (?:normal|how it was|its? (?:real|normal|own) colou?r))?|normal(?: again)?|(?:its? )?(?:real|normal|own) colou?r)")
SIZE = _r(r"make (?:the |my |that |those )(?P<x>.+?) (?:a (?:bit|little|lot) |much )?(?P<how>bigger|larger|smaller|tinier|huge|tiny)")
_CHANGED = re.compile(r"(?:" + _C + r"$|(?:look |more |less |into |a bit |a little |much |much more |all )+\w|(?!loud|quiet|bright|dim|fast|slow|high|low|later|earlier|clear|over)\w+er$|glow|sparkl|shin|spin|wiggl|flash|bounc|rainbow|strip|spott?|polka|furr|fluff|scar|funn|goof|sill|sad$|happy|angry|cute|spook|fancy|fanci|metal|wood|gold|silver|"
                      r"transparent|see.through|on fire|(?:an? |some |two )?(?:\w+ )?(?:stripes|spots|dots|bows?|hearts|stars|flames|feathers|fur|eyes|teeth|ears|horns|wings|glitter|sparkles)\b)", re.I)
CHANGE = _r(rf"(?:make|turn|change|paint|colou?r) (?P<x>it|that|them|those|(?:the|my) .+?) (?:to |into |look |be )?(?P<y>.+)|(?:add|put) (?P<y2>.+?) (?:to|on|onto) (?P<x2>it|that|them|(?:the|my) .+)|give (?P<x3>it|them|(?:the|my) .+?) (?P<y3>.+)")


def _sort(x, a, b):
    """Is x something to wear? sure: whatever is open."""
    return bool(re.search(r"(?:^|\s)" + SURE + "$", x, re.I)) if a else bool(re.search(r"(?:^|\s)(?:" + SURE + "|" + MAYBE + ")$", x, re.I)) if b else False


def wearable(x, sure=False):
    """Something people wear, by its last word. " with ..." after it is only detail."""
    x = re.sub(r" (?:with|made of|made out of|like|that|covered in|on fire)\b.*$", "", x, flags=re.I)
    return len(x.split()) <= 7 and not _NOT.search(x) and (_sort(x, True, False) if sure else _sort(x, False, True))


def _look(who, **k): return {"op": "look", "who": who or "me", **k}


def _recolor(what, to, was=""):
    c = looks.color(to); name = {"hair": f"{to} hair"}.get(what, f"{to} clothes")
    part = {"recolor": what, "to": c}
    if was: part["from"] = was
    return {"name": name.lower(), "parts": [part]}


def _x(m, *names): return next((m.group(n) for n in names if m.groupdict().get(n)), "") or ""


def worn_like(words, worn):
    """The name of what is on that these words mean ("the beard" -> "purple beard"), or ''."""
    stem = lambda t: {re.sub(r"(?:es|s)$", "", w) for w in re.findall(r"[a-z]+", (t or "").lower())} - {"the", "my", "a", "of", "colour", "color"}
    want = stem(words)
    return next((n for n in worn if want and want <= stem(n)), "") or next((n for n in worn if want & stem(n)), "")


def asked(p, up=False, worn=(), fresh=False):
    """One request about anything worn, as {"op": ...}, or None. worn: the names of what is on. fresh: the webcam was talked about just now, so "make it purple"
    means what was put on. A look has "look" when it is known already, else "want": the words for the AI."""
    cam = bool(re.search(r"\b(?:on|in|over|to) (?:my |the |this )?web ?cam", p, re.I)); near = up or cam
    who = lambda w: (w or "me").strip().lower()
    m = HAIR.match(p)
    if m: return _look(_owner(_x(m, "w1", "w2", "w3", "w6")), look=_recolor("hair", _x(m, "c1", "c2", "c3", "c4", "c5", "c6")))
    m = CLOTHES.match(p)
    if m and (near or (_x(m, "w1", "w2", "w3", "w4") or "the").lower() != "the"):
        return _look(_owner(_x(m, "w1", "w2", "w3", "w4")), look=_recolor("clothes", _x(m, "c1", "c2", "c3", "c4"), _x(m, "f1", "g1", "f2", "f4")))
    if up:
        m = NORMAL.match(p)
        if m: return {"op": "off", "what": "hair" if m.group("x").lower() == "hair" else "shirt", "who": "me"}
    m = TAG_HOLDER.match(p)
    if m:
        t = looks.thing(m.group("thing"))
        if t or near: return {"op": "tag", "who": "has:" + t, "names": [m.group("as").strip(" .\"'")] if m.group("as") else [], "holding": m.group("thing")}
    m = PUT_HOLDER.match(p)
    if m:
        said = _x(m, "thing", "thing2"); t = looks.thing(said); x = _x(m, "x", "x2")
        if (t or near) and not _NOT.search(x): return _look("has:" + t, want=x, holding=said)
    m = BUBBLE.match(p)
    if m and not re.search(r"\bbubbl\b", p, re.I) and (m.group("sort") or near and (m.group("words") or m.group("about"))):
        thought = (m.group("sort") or "thought").lower().startswith("th"); w = _owner(_x(m, "w1", "w2"))
        if m.group("about") and not re.match(r"(?:the )?words?\b", m.group("about"), re.I): return _look(w, want=re.sub(r"(?: in it)+$", "", f"a {'thought' if thought else 'speech'} bubble with {m.group('about')}") + " in it", spare=looks.bubble(m.group("about"), thought))
        return _look(w, look=looks.bubble((m.group("words") or "Hmm...").strip(" \"'"), thought))
    if up and (fresh or any("bubble" in n for n in worn)):
        m = SAY.match(p)
        if m and any("bubble" in n for n in worn): return _look("me", look=looks.bubble(_x(m, "words", "words2").strip(" \"'"), not any("speech" in n for n in worn)))
    if up:
        m = OFF.match(p)
        if m:
            x = _x(m, "x1", "x2", "x3", "x4"); n = worn_like(x, worn)
            if n or wearable(x): return {"op": "off", "what": n or x, "who": "me"}
        m = SIZE.match(p) or re.match(r"^make (?P<x>it|that) (?:a (?:bit|little|lot) |much )?(?P<how>bigger|larger|smaller)$", p, re.I)
        if m and m.group("x").lower() in ("it", "that"): return {"op": "size", "what": worn[-1], "up": m.group("how").lower() != "smaller"} if fresh and worn else None
        if m and worn_like(m.group("x"), worn): return {"op": "size", "what": worn_like(m.group("x"), worn), "up": m.group("how").lower() in ("bigger", "larger", "huge")}
    m = ON_PART.match(p)
    if m:
        x = _x(m, "x", "x2", "x3"); part = _x(m, "part", "part2", "part3").lower()
        if not _NOT.search(x) and not re.match(r"(?:my |the )?(?:hands?|head|eyes?|face) *$", x, re.I):
            if m.group("x3"):
                plain = looks.color(x)
                if near or part in ("face", "nose", "hair", "beard", "eyebrows", "ears", "skin", "teeth", "chin", "forehead") and (plain or wearable(part) and len(x.split()) <= 6):
                    return _look(_owner(m.group("w4")), want=f"make my {part} {x}" if part != "hair" or not plain else x)
            else: return _look(_owner(_x(m, "w", "w3")), want=f"{_x(m, 'a', 'a2')}{x} {_x(m, 'at', 'at2')} my {part}".strip(), short=x)
    m = ON_ME.match(p)
    if m:
        x, w = _x(m, "x", "x2"), _x(m, "w", "w2"); named = not re.fullmatch(_ME, w, re.I)
        if not _NOT.search(x) and (wearable(x, sure=named and not near) or near and m.group("x")): return _look(w, want=_said(m, "a", "x") or _said(m, "a2", "x2"), short=x, where=(m.group("at") or "").lower())
    m = GIVE_ME.match(p)
    if m and wearable(m.group("x"), sure=not near): return _look(m.group("w"), want=_said(m, "a", "x"), short=m.group("x"))
    m = HAVE.match(p)
    if m and wearable(_x(m, "x", "x2", "x3")): return _look("all" if re.match(r"we|every|us", _x(m, "w", "w2", "w3"), re.I) else "me", want=_said(m, "a", "x") or _said(m, "a2", "x2") or _said(m, "a3", "x3"), short=_x(m, "x", "x2", "x3"))
    m = BE.match(p)
    if m and not _NOT.search(_x(m, "x1", "x2", "x3", "x4")):
        x = _x(m, "x1", "x2", "x3", "x4"); return _look(who(_x(m, "w1", "w2", "w3")), want="make me look like " + re.sub(r"^like ", "", x, flags=re.I), short=re.sub(r"^(?:like |an? )+", "", x, flags=re.I))
    m = ME.match(p)
    if m and _MADE.match(m.group("x")): return _look(m.group("w"), want=p, short=re.sub(r"^an? ", "", m.group("x"), flags=re.I))
    m = WANT.match(p)
    if m and wearable(_x(m, "x", "x2"), sure=not near): return _look("me", want=_said(m, "a", "x") or _said(m, "a2", "x2"), short=_x(m, "x", "x2"))
    m = ON_CAM.match(p)
    if m and (up or m.group("a")) and not _NOT.search(m.group("x")): return _look("me", want=_said(m, "a", "x"), short=m.group("x"))          # ("can you put hats on my webcam" is a question)
    if up:
        m = TAG_THING.match(p)
        if m and looks.thing(m.group("thing")) and not re.search(r"\b(?:screen|monitor|display)s?$", m.group("thing"), re.I): return _look("me", look=looks.label((m.group("as") or m.group("thing")).strip(" \"'"), looks.thing(m.group("thing"))))
        m = ON_THING.match(p)
        if m and looks.thing(m.group("thing")) and not re.search(r"\b(?:screen|monitor|display)s?$", m.group("thing"), re.I) and not _NOT.search(m.group("x")): return _look("me", want=f"{_said(m, 'a', 'x')} on the {m.group('thing')} (thing:{looks.thing(m.group('thing'))})", short=m.group("x"))
        m = BACK.match(p)
        if m and not _NOT.search(_x(m, "x", "x2", "x3")): return _look("me", want=(f"put me {m.group('x')}: a whole background behind me, on room, layer behind" if m.group("x") else f"the background behind me: {m.group('x3')} (on room, layer behind)" if m.group("x3") else f"{m.group('x2')}, over the whole picture (on room)"))
        m = CHANGE.match(p)
        if m:
            x, y = _x(m, "x", "x2", "x3"), _x(m, "y", "y2", "y3"); it = x.lower() in ("it", "that", "them", "those"); n = (worn[-1] if worn and fresh else "") if it else worn_like(x, worn)
            if n and not re.match(r"(?:off|on|up|down|bigger|smaller|larger|stop|go away|disappear)\b", y, re.I) and (not it or _CHANGED.match(y)): return _look("me", want=p, change=n, tint=y)
    return None


def _said(m, a, x): return ((m.group(a) or "") + (m.group(x) or "")).strip() if m.groupdict().get(x) else ""


def _owner(w):
    """"my hair" -> me; "Sam's hair" -> Sam; "everyone's hair" -> everyone."""
    w = (w or "me").strip(); low = w.lower()
    if low in ("my", "me", "i", "the", "his", "her", "their", "him") or low.startswith("my "): return "me"
    if re.match(r"our|us|every|all|them|we", low): return "everyone"
    return w[:-2] if w.endswith("'s") else w

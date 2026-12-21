"""Any shape for the OK Zoomer lens: "make the lens a heart", "heart-shaped zoom", "make the magnifier look like a cat",
"lens shape: the letter B", "make the lens a 7 pointed star", "make the lens round again".

A shape is a short spec string the lens understands (it draws them in magnifier.py, lens_unit_path):
    circle, square, rectangle            the classic three (also the Lens settings radio buttons)
    heart, oval, pill, moon, ...         named outlines drawn in code (NAMED below)
    star:N, polygon:N                    a star with N points, a regular polygon with N sides
    text:X                               any letter, number, word or emoji, as its glyph outline
    svg:M10 10 L90 10 ...                any outline at all, as SVG path data (Bubbl's AI writes these for "a cat", "Texas")
No Qt here: the steerer only works out the spec; the lens builds the outline.
"""
import re

LENS = r"(?:the |my |your |our |this |that )?(?:ok ?zoomer |zoom(?:er)? |magnif\w* )?(?:lens|zoom|zoomer|magnifier|magnifying glass|zoom (?:window|bubble|circle)|loupe)"
NAMED = {
    "circle": "circle", "round": "circle", "circular": "circle", "normal": "circle", "default": "circle", "bubble": "circle", "ball": "circle", "dot": "circle",
    "square": "square", "box": "square", "rectangle": "rectangle", "rectangular": "rectangle", "wide": "rectangle", "widescreen": "rectangle",
    "oval": "oval", "ellipse": "oval", "egg": "egg", "pill": "pill", "capsule": "pill", "stadium": "pill",
    "rounded square": "rounded", "rounded rectangle": "rounded", "squircle": "rounded", "rounded": "rounded",
    "triangle": "polygon:3", "diamond": "diamond", "rhombus": "diamond", "pentagon": "polygon:5", "hexagon": "polygon:6", "heptagon": "polygon:7",
    "octagon": "polygon:8", "nonagon": "polygon:9", "decagon": "polygon:10", "stop sign": "polygon:8",
    "star": "star:5", "heart": "heart", "love heart": "heart", "cross": "cross", "plus": "cross", "plus sign": "cross", "x": "x",
    "arrow": "arrow", "moon": "moon", "crescent": "moon", "crescent moon": "moon", "drop": "drop", "teardrop": "drop", "raindrop": "drop", "water drop": "drop",
    "speech bubble": "speech", "chat bubble": "speech", "speech balloon": "speech", "lightning": "lightning", "lightning bolt": "lightning", "bolt": "lightning",
    "shield": "shield", "ring": "ring", "donut": "ring", "doughnut": "ring", "flower": "flower", "gear": "gear", "cog": "gear",
    "semicircle": "semicircle", "half circle": "semicircle", "half moon": "semicircle", "parallelogram": "parallelogram", "trapezoid": "trapezoid", "trapezium": "trapezoid",
    "leaf": "leaf", "keyhole": "keyhole", "house": "house", "home": "house", "cloud": "cloud", "tv": "tv", "television": "tv", "screen": "tv", "monitor": "tv",
    "binoculars": "binoculars", "spade": "text:♠", "club": "text:♣", "music note": "text:♫", "note": "text:♪",
    "sun": "sun", "snowflake": "text:❄", "check mark": "text:✔", "checkmark": "text:✔", "tick": "text:✔", "infinity": "text:∞",
}
# Things with an emoji: the emoji's outline is the shape, with no AI needed.
EMOJI = {
    "cat": "\U0001F408", "kitty": "\U0001F408", "dog": "\U0001F415", "puppy": "\U0001F415", "fish": "\U0001F41F", "bird": "\U0001F426", "butterfly": "\U0001F98B",
    "rabbit": "\U0001F407", "bunny": "\U0001F407", "turtle": "\U0001F422", "elephant": "\U0001F418", "horse": "\U0001F40E", "snail": "\U0001F40C",
    "whale": "\U0001F40B", "dolphin": "\U0001F42C", "octopus": "\U0001F419", "owl": "\U0001F989", "duck": "\U0001F986", "dinosaur": "\U0001F996", "t rex": "\U0001F996",
    "apple": "\U0001F34E", "pear": "\U0001F350", "tree": "\U0001F332", "christmas tree": "\U0001F384", "car": "\U0001F697", "rocket": "\U0001F680", "plane": "✈", "airplane": "✈",
    "ghost": "\U0001F47B", "skull": "\U0001F480", "crown": "\U0001F451", "key": "\U0001F511", "lock": "\U0001F512", "padlock": "\U0001F512", "bell": "\U0001F514",
    "light bulb": "\U0001F4A1", "lightbulb": "\U0001F4A1", "phone": "\U0001F4F1", "umbrella": "☂", "trophy": "\U0001F3C6", "pumpkin": "\U0001F383",
    "snowman": "⛄", "paw": "\U0001F43E", "paw print": "\U0001F43E", "hand": "✋", "thumbs up": "\U0001F44D", "eye": "\U0001F441", "mushroom": "\U0001F344",
    "pizza": "\U0001F355", "rose": "\U0001F339", "tulip": "\U0001F337", "cactus": "\U0001F335", "palm tree": "\U0001F334", "bear": "\U0001F43B", "teddy bear": "\U0001F9F8",
    "penguin": "\U0001F427", "pig": "\U0001F416", "cow": "\U0001F404", "mouse": "\U0001F401", "spider": "\U0001F577", "bee": "\U0001F41D", "unicorn": "\U0001F984",
    "dragon": "\U0001F409", "fox": "\U0001F98A", "lion": "\U0001F981", "frog": "\U0001F438", "crab": "\U0001F980", "shark": "\U0001F988", "anchor": "⚓",
    "guitar": "\U0001F3B8", "headphones": "\U0001F3A7", "camera": "\U0001F4F7", "envelope": "✉", "mail": "✉", "scissors": "✂", "pencil": "✏",
    "magnifying glass": "\U0001F50D", "diamond ring": "\U0001F48D", "gem": "\U0001F48E", "bomb": "\U0001F4A3", "fire": "\U0001F525", "flame": "\U0001F525",
    "smiley": "\U0001F642", "smiley face": "\U0001F642", "smile": "\U0001F642", "alien": "\U0001F47D", "robot": "\U0001F916", "poop": "\U0001F4A9", "banana": "\U0001F34C",
    "strawberry": "\U0001F353", "cherry": "\U0001F352", "cherries": "\U0001F352", "lemon": "\U0001F34B", "carrot": "\U0001F955", "ice cream": "\U0001F366", "coffee": "☕",
    "cup": "☕", "hat": "\U0001F3A9", "top hat": "\U0001F3A9", "shoe": "\U0001F45F", "glasses": "\U0001F453", "bicycle": "\U0001F6B2", "bike": "\U0001F6B2",
    "train": "\U0001F682", "boat": "⛵", "sailboat": "⛵", "earth": "\U0001F30E", "globe": "\U0001F30E", "world": "\U0001F30E", "rainbow": "\U0001F308",
    "tooth": "\U0001F9B7", "brain": "\U0001F9E0", "dna": "\U0001F9EC", "puzzle piece": "\U0001F9E9", "puzzle": "\U0001F9E9", "flag": "⚑", "chess knight": "♞",
}
NUM = {"three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}

_VERB = r"(?:make|change|set|turn|switch|shape|give|put|use|reshape|morph)"
_LIKE = r"(?:to |into |like |look like |looks like |shaped like |in the shape of |the shape of |as )"
ASK = (re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*{_VERB} {LENS}(?: shape| outline)?(?: to be| be)? (?:{_LIKE})?(?:an? |the )?(?P<what>.+?)(?:[- ]shaped| shape)?$", re.I),
       re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:(?:make|give me|use|i want|let's have|switch to|try) )?(?:an? |the )?(?P<what>.+?)[- ]shaped {LENS}$", re.I),
       re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*{LENS} shape(?: to| is| should be|:)? (?:an? |the )?(?P<what>.+)$", re.I),
       re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:shape|cut) {LENS} (?:like|into|as) (?:an? |the )?(?P<what>.+)$", re.I),
       re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:(?:make it|use|i want|give me|switch to) )?(?:an? |the )?(?P<what>square|rectangle|oblong|round|circle|oval){{1}}(?:ular)? {LENS}$", re.I))
RESET = re.compile(rf"^(?:(?:can you|could you|please|now)\s+)*(?:reset|restore|undo) {LENS} shape$|^{_VERB} {LENS} (?:round|a circle|normal|back to (?:normal|a circle|round))(?: again)?$", re.I)
SHAPE_WORDS = re.compile(r"\b(?:shape|shaped|look like|looks like|like (?:a|an|the)|letter|word|number|emoji|outline|silhouette)\b", re.I)
_NOT = re.compile(r"^(?:bigger|smaller|larger|wider|taller|narrower|stronger|weaker|closer|further|more|less|in|out|on|off|follow\b|stop|go\b|away|\d+(?:\.\d+)?\s*(?:x|times)\b|\d+(?:\.\d+)?$|twice|double|half|faster|slower|clear|see.?through|darker|lighter)\b", re.I)


def asked(plain):
    """(what, explicit) for a lens-shape request, else None. explicit: the words say it is a shape, so an unknown thing goes to the AI."""
    p = plain.strip(" .!?")
    if RESET.match(p):
        return "circle", True
    for i, rx in enumerate(ASK):
        m = rx.match(p)
        if m:
            what = m.group("what").strip(" .!?\"'")
            if not what or _NOT.match(what):
                return None
            return what, bool(i or SHAPE_WORDS.search(p))
    return None


def resolve(what):
    """A spec the lens can draw without any AI, or ''."""
    raw = what.strip(" .!?")
    w = re.sub(r"\s+", " ", raw.lower())
    w = re.sub(r"^(?:an? |the |shape of (?:an? |the )?|like (?:an? |the )?)", "", w)
    m = re.match(r"^(?:the )?(?:letter|number|digit|character|symbol|word|words|text|emoji)s? (?P<t>.+)$", w, re.I)
    if m:
        t = raw[len(raw) - len(m.group("t")):].strip(" \"'") if raw.lower().endswith(m.group("t")) else m.group("t")
        return "text:" + (t.upper() if len(t) == 1 and t.isalpha() else t)[:24]
    if re.fullmatch(r"\W", w) or (len(raw) <= 2 and not raw.isascii()):          # a symbol or an emoji, typed
        return "text:" + raw
    w = re.sub(r"\s*(?:-?shaped|shape|outline|silhouette)$", "", w).strip()
    m = re.match(r"^(\d+|" + "|".join(NUM) + r")[- ](?:pointed|point|pointy) star$|^star with (\d+|" + "|".join(NUM) + r") points$", w)
    if m:
        n = m.group(1) or m.group(2); n = int(n) if n.isdigit() else NUM[n]
        return f"star:{max(3, min(24, n))}"
    m = re.match(r"^(\d+|" + "|".join(NUM) + r")[- ]sided (?:shape|polygon)$|^polygon with (\d+|" + "|".join(NUM) + r") sides$", w)
    if m:
        n = m.group(1) or m.group(2); n = int(n) if n.isdigit() else NUM[n]
        return f"polygon:{max(3, min(24, n))}"
    for table, pre in ((NAMED, ""), (EMOJI, "text:")):
        for cand in (w, w[:-1] if w.endswith("s") else w, w[:-2] if w.endswith("es") else w):
            if cand in table:
                return pre + table[cand]
    if re.fullmatch(r"[a-z0-9]", w):
        return "text:" + w.upper()
    return ""


def ai_prompt(thing):
    return ("Draw a simple, bold, recognisable silhouette of: " + thing + ". It will be the outline of a screen magnifier lens, so "
            "one solid filled shape, no thin lines, no text, few or no holes. Reply with ONLY the SVG path data (the d attribute) "
            "in a 100 by 100 box, absolute coordinates, using M, L, C, Q, A and Z. No other words, no quotes, no XML.")


def clean_svg(text):
    """SVG path data out of a model's reply, or '' if it is not usable."""
    t = (text or "").strip()
    m = re.search(r'\sd="([^"]+)"', t)
    if m:
        t = m.group(1)
    t = t.strip("`\"' \n")
    t = re.sub(r"^(?:svg|path)\s*", "", t, flags=re.I)
    if not re.fullmatch(r"[MmLlHhVvCcSsQqTtAaZz0-9eE.,+\-\s]+", t) or not re.match(r"\s*[Mm]", t) or len(re.findall(r"[-+]?\d*\.?\d+", t)) < 6:
        return ""
    return re.sub(r"\s+", " ", t)[:12000]


def describe(spec):
    """Words for what the lens is now."""
    if spec.startswith("star:"):
        n = spec.split(":")[1]; return "a star" if n == "5" else f"a {n}-pointed star"
    if spec.startswith("polygon:"):
        n = int(spec.split(":")[1]); return {3: "a triangle", 4: "a square", 5: "a pentagon", 6: "a hexagon", 7: "a heptagon", 8: "an octagon"}.get(n, f"a {n}-sided shape")
    if spec.startswith("text:"):
        t = spec[5:]; return f"the letter {t}" if len(t) == 1 and t.isalpha() else f"the number {t}" if t.isdigit() else f"“{t}”"
    if spec.startswith("svg:"):
        return "that shape"
    return {"rounded": "a rounded square", "speech": "a speech bubble", "x": "an X", "tv": "a TV screen", "moon": "a crescent moon"}.get(spec, ("an " if spec[:1] in "aeiou" else "a ") + spec)

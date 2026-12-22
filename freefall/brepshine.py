"""The Shine materials for BREPcode models in the bubble: which looks there are, the words people use to change one, and
the mesh the bubble draws. All of it works without AI and without Qt; mag/shine.py does the drawing.

A model's look is a small dict, the "mat" saved with it: see mag/shine.py for what each number does. Changing one thing
("make it red", "shinier", "add a hologram") changes that and leaves the rest as it was.
"""
import appdir
import json
import os
import re

# What each look is, beyond its colour. A name that is not here gets what its one-word finish means (brepbubble.LOOKS).
_R = {"rainbow": True}
MORE = {
    "iridescent film": {"irid": 1.0, "rough": 0.15, "coat": 0.6, "color": [70, 80, 130]}, "opal depth": {"irid": 0.55, "rough": 0.25, "coat": 0.5, "clear": 0.15},
    "clear coat": {"rough": 0.3, "coat": 1.0}, "silk layers": {"silk": 1.0, "rough": 0.3}, "silk film": {"silk": 0.8, "irid": 0.35, "rough": 0.25},
    "deep flake": {"rough": 0.3, "coat": 0.7, "color": [40, 50, 120], "flake": {"d": 2.8, "s": 0.2, "k": 2.6, "color": [150, 170, 255]}},
    "holo facets": {"holo": 1.0, "pattern": "shards", "rough": 0.2, "metal": 0.6}, "rainbow foil": {"holo": 1.0, "pattern": "foil", "rough": 0.2, "metal": 0.6},
    "hex mosaic": {"holo": 1.0, "pattern": "hex", "rough": 0.2, "metal": 0.6}, "shattered": {"holo": 1.0, "pattern": "shards", "rough": 0.1, "metal": 0.7, "coat": 0.4},
    "starburst": {"holo": 1.0, "pattern": "star", "rough": 0.2, "metal": 0.6}, "guilloche": {"holo": 0.9, "pattern": "guilloche", "rough": 0.25, "metal": 0.6},
    "inner hex mosaic": {"holo": 0.75, "pattern": "hex", "rough": 0.25, "coat": 0.9, "clear": 0.2}, "inner shards": {"holo": 0.75, "pattern": "shards", "rough": 0.25, "coat": 0.9, "clear": 0.2},
    "inner rainbow": {"holo": 0.7, "pattern": "foil", "rough": 0.25, "coat": 0.9, "clear": 0.2}, "holo shimmer": {"holo": 0.6, "pattern": "foil", "rough": 0.3, "metal": 0.3, "flake": {"d": 4.2, "s": 0.12, "k": 1.4, **_R}},
    "holo hex flake": {"holo": 0.9, "pattern": "flake", "rough": 0.2, "metal": 0.5}, "inner glow": {"glow": 0.55, "clear": 0.2, "coat": 0.5, "rough": 0.3},
    "clear sparkle": {"clear": 0.35, "rough": 0.3, "coat": 0.4, "flake": {"d": 3.4, "s": 0.17, "k": 2.4}}, "rainbow glitter": {"clear": 0.35, "rough": 0.3, "coat": 0.4, "color": [223, 231, 236], "flake": {"d": 3.4, "s": 0.19, "k": 2.6, **_R}},
    "fine shimmer": {"rough": 0.35, "coat": 0.4, "flake": {"d": 6.0, "s": 0.2, "k": 1.4}}, "chunky hex": {"rough": 0.3, "coat": 0.5, "flake": {"d": 1.6, "s": 0.3, "k": 2.2, **_R}},
    "gold dust": {"rough": 0.3, "coat": 0.5, "color": [120, 88, 30], "flake": {"d": 5.0, "s": 0.24, "k": 2.2, "color": [255, 214, 110]}}, "galaxy": {"rough": 0.3, "coat": 0.8, "color": [34, 26, 80], "flake": {"d": 3.0, "s": 0.16, "k": 2.8, "color": [190, 205, 255]}},
    "satin frost": {"rough": 0.55, "clear": 0.25},
    "pink blue gradient": {"grad": [[255, 111, 181], [155, 110, 243], [74, 168, 255]], "rough": 0.35, "coat": 0.4}, "ocean gradient": {"grad": [[20, 60, 140], [40, 140, 200], [120, 225, 215]], "rough": 0.35, "coat": 0.4},
    "pink ombre": {"grad": [[250, 215, 225], [240, 140, 180], [200, 50, 120]], "rough": 0.35, "coat": 0.4},
    "violet flake": {"clear": 0.12, "rough": 0.3, "coat": 0.5, "color": [83, 38, 184], "flake": {"d": 4.2, "s": 0.16, "k": 2.4, "color": [143, 232, 255]}},
    "teal violet glitter": {"grad": [[122, 79, 216], [90, 134, 226], [60, 200, 189]], "clear": 0.12, "rough": 0.4, "coat": 0.3, "flake": {"d": 3.1, "s": 0.13, "k": 1.8}},
    "midnight gold flake": {"rough": 0.3, "coat": 0.6, "color": [16, 16, 40], "flake": {"d": 3.6, "s": 0.18, "k": 2.6, "color": [255, 200, 90]}}, "smoky violet": {"clear": 0.3, "rough": 0.3, "coat": 0.5, "flake": {"d": 4.0, "s": 0.12, "k": 1.8, "color": [200, 170, 255]}},
    "pastel glitter": {"grad": [[255, 180, 215], [205, 170, 245], [160, 200, 255]], "clear": 0.15, "rough": 0.4, "coat": 0.3, "flake": {"d": 3.4, "s": 0.16, "k": 2.0, **_R}}, "gold flake": {"clear": 0.2, "rough": 0.3, "coat": 0.5, "color": [150, 110, 40], "flake": {"d": 3.6, "s": 0.2, "k": 2.6, "color": [255, 205, 95]}},
    "steel": {"metal": 1.0, "rough": 0.25}, "brushed steel": {"metal": 1.0, "rough": 0.35, "tex": "brushed", "color": [190, 195, 205]}, "aluminum": {"metal": 1.0, "rough": 0.4, "color": [205, 208, 216]}, "aluminium": {"metal": 1.0, "rough": 0.4, "color": [205, 208, 216]},
    "titanium": {"metal": 1.0, "rough": 0.45}, "chrome": {"metal": 1.0, "rough": 0.04, "color": [235, 238, 245]}, "gold": {"metal": 1.0, "rough": 0.18, "color": [255, 200, 90]}, "brass": {"metal": 1.0, "rough": 0.3, "color": [225, 185, 95]}, "copper": {"metal": 1.0, "rough": 0.25, "color": [235, 140, 100]},
    "oak": {"rough": 0.55, "tex": "wood"}, "wood": {"rough": 0.55, "tex": "wood"}, "stone": {"rough": 0.8, "tex": "stone"}, "concrete": {"rough": 0.9, "tex": "stone"},
    "carbon fiber": {"rough": 0.3, "coat": 0.8, "tex": "weave", "color": [50, 52, 58]}, "ceramic": {"rough": 0.2, "coat": 0.9}, "glass": {"clear": 0.85, "rough": 0.05, "coat": 1.0}, "acrylic": {"clear": 0.75, "rough": 0.08, "coat": 0.9},
    "glow in the dark": {"glow": 1.0, "rough": 0.6}, "ruby red": {"clear": 0.2, "rough": 0.2, "coat": 0.8},
}
_FINISH = {"matte": {"rough": 0.6}, "gloss": {"rough": 0.18, "coat": 0.8}, "metal": {"metal": 1.0, "rough": 0.28}, "clear": {"clear": 0.6, "rough": 0.12, "coat": 0.8}, "glow": {"glow": 0.8, "rough": 0.6},
           "silk": {"silk": 1.0, "rough": 0.3}, "irid": {"irid": 0.8, "rough": 0.2, "coat": 0.6}, "holo": {"holo": 0.8, "pattern": "foil", "rough": 0.2, "metal": 0.5}, "gradient": {"rough": 0.35, "coat": 0.3},
           "glitter": {"rough": 0.35, "coat": 0.4, "flake": {"d": 3.4, "s": 0.17, "k": 2.0}}, "rainbow": {"rough": 0.3, "coat": 0.5, "flake": {"d": 3.4, "s": 0.19, "k": 2.4, **_R}}}
# The swatches in the Shine panel, a taste of each kind. Every other look answers to its name.
PANEL = ("plain", "clear coat", "satin frost", "crystal clear", "brushed steel", "chrome", "gold", "copper", "carbon fiber", "wood", "stone", "glow in the dark",
         "silk layers", "iridescent film", "opal depth", "rainbow glitter", "gold flake", "galaxy", "chunky hex", "pink blue gradient", "rainbow foil", "hex mosaic", "shattered", "starburst", "guilloche")
PATTERN_WORDS = {"foil": r"foil|plain|smooth|rainbow", "hex": r"hex(?:agon)?s?(?: mosaic)?|honeycomb|mosaic", "shards": r"shards?|shattered|broken glass|cracked(?: ice)?|facets?",
                 "star": r"star(?:burst|s)?|rays?|sunburst", "guilloche": r"guilloche|banknote|swirls?|waves?|woven", "flake": r"flakes?|confetti"}
PATTERN_SAID = {"foil": "rainbow foil", "hex": "hexagon", "shards": "shattered", "star": "starburst", "guilloche": "banknote swirl", "flake": "flake"}

COLOURS = {"red": (214, 40, 48), "crimson": (170, 16, 50), "maroon": (110, 20, 36), "orange": (244, 128, 32), "coral": (255, 120, 95), "peach": (255, 190, 150), "yellow": (250, 208, 40), "cream": (250, 240, 212),
           "lime": (160, 220, 40), "lime green": (160, 220, 40), "green": (40, 160, 80), "forest green": (24, 90, 50), "olive": (115, 120, 45), "mint": (150, 235, 195), "mint green": (150, 235, 195), "teal": (20, 145, 145), "turquoise": (50, 205, 200), "cyan": (40, 205, 235),
           "aqua": (40, 205, 235), "sky blue": (125, 200, 250), "baby blue": (160, 210, 245), "blue": (40, 100, 225), "royal blue": (40, 70, 200), "navy": (22, 36, 90), "navy blue": (22, 36, 90), "indigo": (70, 50, 160), "purple": (130, 60, 190), "violet": (140, 80, 220), "lavender": (190, 170, 240),
           "lilac": (200, 165, 225), "magenta": (220, 40, 160), "pink": (245, 130, 175), "hot pink": (255, 60, 145), "rose": (230, 90, 120), "brown": (125, 80, 48), "tan": (205, 170, 125), "beige": (225, 208, 178), "white": (240, 242, 245), "black": (24, 25, 29),
           "grey": (130, 135, 142), "gray": (130, 135, 142), "silver": (192, 197, 205), "charcoal": (54, 58, 66), "bubbl blue": (125, 211, 252)}


def mat_for(look):
    """The material a named look stands for, colour included."""
    import brepbubble
    col, finish = brepbubble.LOOKS.get(look, brepbubble.LOOKS["plain"]); m = {"color": list(col), **json.loads(json.dumps(_FINISH.get(finish, {})))}
    if look in MORE:
        m = {"color": m["color"], **json.loads(json.dumps(MORE[look]))}
    if look == "plain": m["rough"] = 0.45
    return m


def colour_named(words):
    """A plain colour from words: "dark blue", "a light warm grey", "#ff8800". [r, g, b] or None; None too for words that say more than a colour."""
    w = re.sub(r"^(?:a|an|the|some|nice|really|very|bright|plain|solid)\s+", "", words.lower().strip(" .!?")); w = re.sub(r"\s+colou?r(?:ed)?$", "", w)
    m = re.match(r"^#?([0-9a-f]{6})$", w)
    if m: return [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)]
    k = 0.0; m = re.match(r"^(dark|deep|darker|light|pale|pastel|lighter|bright|vivid|neon)\s+(.+)$", w)
    if m and w not in COLOURS: k = {"d": -0.45, "l": 0.5, "p": 0.55}.get(m.group(1)[0], 0.0); w = m.group(2)
    if w.endswith("ish"): w = {"redd": "red"}.get(w[:-3], w[:-3])
    if w not in COLOURS: return None
    return [int(c * (1 + k)) if k < 0 else int(c + (255 - c) * k) for c in COLOURS[w]]


# ------------------------------------------------------------------ words to a change
_IT = r"(?:it|that|this|the (?:model|part|thing|colou?r)|its colou?r)"
OUR_COLOUR = re.compile(r"^(?:make|turn|paint|colou?r|dye|do|change|switch|set)(?: " + _IT + r")?(?:(?: colou?r)? (?:in|to|into|as))?(?: the colou?r)? (?P<c>.+?)$", re.I)
OUR_MORE = re.compile(r"^(?:(?:make|turn|get) " + _IT + r"(?: look)? |give " + _IT + r" |i want " + _IT + r" )?(?P<how>a (?:bit|little|touch|tad) |slightly |much |a lot |way |even )?(?P<dir>more|less)? ?(?P<what>shin(?:y|ier|e)|gloss(?:y|ier)?|polished|reflective|dull(?:er)?|matt?e?r?|flat(?:ter)?|rough(?:er)?|smooth(?:er)?|"
                      r"metal(?:lic)?|see[- ]through|transparen(?:t|cy)|translucent|clear(?:er)?|solid|opaque|holo(?:graphic|gram)?|rainbowy|sparkl(?:y|ier|e)|glitter(?:y|ier)?|glow(?:ing|y)?|iridescen(?:t|ce)|silky)(?: finish| look| effect)?$", re.I)
OUR_ADD = re.compile(r"^(?:add|put|give " + _IT + r"|turn on|use|try|with|show)(?: " + _IT + r")?(?: (?:a|an|some|the|more))* (?P<what>.*?\b(?:holo(?:gram|graphic)?|foil|glitter|sparkles?|flakes?|glow|shine|clear ?coat|film)\b.*?)(?: (?:on|to|over)(?: top of)? " + _IT + r")?$", re.I)
OUR_OFF = re.compile(r"^(?:no(?: more)?|remove|take (?:off|away)|turn off|lose|get rid of|without|drop|stop|kill)(?: the| its| any)? (?P<what>holo(?:gram|graphic)?(?: effect)?|foil|glitter|sparkles?|flakes?|glow(?:ing)?|shine|(?:clear ?)?coat|film|iridescence|gradient)(?: (?:from|on) " + _IT + r")?$", re.I)
OUR_SET = re.compile(r"^(?:set|turn|put|make)(?: the| its)? (?P<what>shin(?:e|iness)|gloss(?:iness)?|holo(?:gram)?|sparkle|glitter|transparency|glow|metal(?:ness)?|roughness)(?: (?:amount|level|strength))? (?:to |at |up to |down to )?(?P<n>\d{1,3}) ?(?:%|per ?cent)?$", re.I)


def _kind(word):
    w = word.lower()
    for k, rx in (("dull", r"^(?:dull|matt|flat|rough)"), ("shine", r"^(?:shin|gloss|polish|reflect|smooth|coat|clear ?coat)"), ("solid", r"^(?:solid|opaque)"), ("clear", r"^(?:see|transp|transl|clear)"), ("holo", r"^(?:holo|foil|rainbowy)"),
                  ("flake", r"^(?:spark|glitter|flake)"), ("glow", r"^glow"), ("irid", r"^(?:irid|film)"), ("silk", r"^silk"), ("metal", r"^metal")):
        if re.match(rx, w): return k
    return ""


def shininess(mat):
    """How shiny a material is, 0 to 1, as the panel's slider and "shinier" see it."""
    return round(max(0.0, min(1.0, 0.75 * (1 - float(mat.get("rough", 0.45))) + 0.25 * float(mat.get("coat", 0) or 0))), 3)


def set_shine(mat, s):
    s = max(0.0, min(1.0, float(s))); m = dict(mat); m["coat"] = round(max(0.0, (s - 0.45) / 0.55), 3); m["rough"] = round(max(0.03, min(1.0, 1 - (s - 0.25 * m["coat"]) / 0.75)), 3); return m


def nudge(mat, kind, by):
    """One kind of thing more or less (by: -1 to 1; 0 or less than nothing takes it away)."""
    m = json.loads(json.dumps(mat)); at = lambda k: float(m.get(k, 0) or 0); lim = lambda v: round(max(0.0, min(1.0, v)), 3)
    if kind == "shine": return set_shine(m, shininess(m) + by)
    if kind == "dull": return set_shine(m, shininess(m) - by)
    if kind == "solid": m["clear"] = lim(at("clear") - max(by, 0.0) * 4)
    elif kind == "flake":
        f = m.get("flake") or {"d": 3.4, "s": 0.0, "k": 2.2}; s = float(f.get("s", 0)) + by * 0.2; m["flake"] = {**f, "s": round(max(0.0, min(0.4, s)), 3), "k": max(1.6, float(f.get("k", 2)))}
        if m["flake"]["s"] < 0.02: m.pop("flake")
    elif kind: m[kind] = lim(at(kind) + by)
    if kind == "holo" and at("holo"): m.setdefault("pattern", "foil"); m["metal"] = max(at("metal"), 0.35); m["rough"] = min(float(m.get("rough", 0.45)), 0.3)
    if kind == "clear" and at("clear") > 0.3: m.pop("metal", None)                                       # metal is never see-through: it turns to tinted glass
    if kind == "clear" and at("clear"): m["coat"] = max(at("coat"), 0.5); m["rough"] = min(float(m.get("rough", 0.45)), 0.2)
    for k in ("holo", "clear", "glow", "irid", "silk", "metal"):
        if k in m and not m[k]: m.pop(k)
    return m


def change(said, mat):
    """What was said about how it looks, done to `mat`. (new mat, a few words for the reply, look name or None), or None when it was not about looks."""
    import brepbubble
    p = re.sub(r"\s+", " ", said.lower()).strip(" .?!"); p = re.sub(r"^(?:now |then |and |please |can you |could you )+", "", p); p = re.sub(r"(?:,? please| now| instead)$", "", p)
    m = OUR_SET.match(p)
    if m:
        k = _kind(m.group("what")); v = min(100, int(m.group("n"))) / 100.0; what = m.group("what")
        if what.startswith("rough"): return {**mat, "rough": max(0.03, v)}, f"Roughness {v:.0%}", None
        if k == "shine": return set_shine(mat, v), f"Shine at {v:.0%}", None
        if k == "clear" or what.startswith("transp"): return nudge({**mat, "clear": 0}, "clear", v), f"{v:.0%} see-through", None
        if k == "flake": m2 = dict(mat); m2["flake"] = {**(mat.get("flake") or {"d": 3.4, "k": 2.2}), "s": 0.0}; return nudge(m2, "flake", v * 2), f"Glitter at {v:.0%}", None
        if k: return nudge({**mat, k: 0}, k, v), f"{ {'holo': 'Hologram', 'glow': 'Glow', 'metal': 'Metal'}.get(k, k.title()) } at {v:.0%}", None
    m = OUR_OFF.match(p)
    if m:
        k = _kind(m.group("what")); new = {a: b for a, b in mat.items() if a != k}
        if k == "shine": new = set_shine(mat, 0.15)
        if m.group("what").startswith("gradient"): new.pop("grad", None)
        return new, f"No more {m.group('what')}", None
    m = OUR_MORE.match(p)
    if m and (m.group("dir") or m.group("what") not in ("clear", "solid", "flat", "metal") or p.startswith(("make", "turn"))):
        k = _kind(m.group("what")); how = (m.group("how") or "").strip(); step = 0.12 if how.startswith(("a bit", "a little", "a touch", "a tad", "slightly")) else 0.45 if how else 0.25
        less = m.group("dir") == "less"; more = m.group("dir") == "more" or m.group("what").endswith("er") or bool(how); by = step
        if not more and not less: by = {"shine": max(0.0, 0.9 - shininess(mat)), "dull": max(0.0, shininess(mat) - 0.15), "solid": 1.0, "clear": 0.7, "holo": 1.0, "flake": 0.9, "glow": 0.8, "irid": 0.9, "silk": 1.0, "metal": 1.0}.get(k, 0.5)
        new = nudge(mat, k, -by if less else by); w = m.group("what")
        return new, (f"{'Less' if less else 'More'} {w}" if m.group("dir") else w.capitalize()), None
    m = OUR_ADD.match(p)
    if m:
        what = m.group("what"); w = what.lower()
        if re.search(r"holo|foil", w):
            pat = next((k for k, rx in PATTERN_WORDS.items() if k != "foil" and re.search(r"\b(?:" + rx + r")\b", w)), mat.get("pattern", "foil") if mat.get("holo") else "foil")
            return {**nudge(mat, "holo", 1.0), "pattern": pat}, f"A {PATTERN_SAID[pat]} hologram", None
        if re.search(r"glitter|sparkle|flake", w):
            c = colour_named(re.sub(r"\s*\b(?:glitter|sparkles?|flakes?)\b.*$", "", w)) or ([255, 205, 95] if "gold" in w else None); new = nudge(mat, "flake", 0.9)
            if "flake" in new:
                new["flake"].pop("rainbow", None); new["flake"].pop("color", None)
                if "rainbow" in w: new["flake"]["rainbow"] = True
                elif c: new["flake"]["color"] = c
            return new, f"{what.capitalize()}", None
        k = _kind(w) or ("shine" if "coat" in w or "shine" in w else "")
        if k == "shine": return set_shine(mat, 0.95), "A glossy coat", None
        if k: return nudge(mat, k, 0.8), what.capitalize(), None
    if mat.get("holo") and re.search(r"\b(?:pattern|holo(?:gram)?|hexagons?|shattered|starburst|guilloche)\b", p):
        pat = next((k for k, rx in PATTERN_WORDS.items() if re.search(r"\b(?:" + rx + r")\b", p)), None)
        if pat: return {**mat, "pattern": pat}, f"The {PATTERN_SAID[pat]} pattern", None
    m = OUR_COLOUR.match(p)
    if m:
        c = colour_named(m.group("c"))
        if c: new = {**mat, "color": c}; new.pop("grad", None); return new, m.group("c").strip().capitalize(), None
    return None


# ------------------------------------------------------------------ the mesh the bubble draws
def shade_mesh(tris, most=9000):
    """Triangles ready to be lit: centred, in a unit ball, z up, with smooth curves and crisp edges. A heavy model is
    lightened to about `most` triangles first; the real model is untouched. {"v", "n", "mm", "solid"}."""
    import numpy as np
    import brepbubble
    t = np.asarray(tris, dtype="float64").reshape(-1, 3, 3); t = t[np.isfinite(t).all((1, 2))]
    if not len(t): return {"v": np.zeros((0, 3, 3), "float32"), "n": np.zeros((0, 3, 3), "float32"), "mm": 1.0, "solid": False}
    lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0); mid = (lo + hi) / 2; r = float(np.sqrt(((t - mid) ** 2).sum(-1)).max()) or 1.0
    heavy = len(t) > most
    v = (np.asarray(brepbubble.light_mesh(t, most), dtype="float64") if heavy else (t - mid) / r).reshape(-1, 3, 3)
    c = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); area = np.linalg.norm(c, axis=1); ok = area > 1e-12; v, c, area = v[ok], c[ok], area[ok]; f = c / area[:, None]
    _, vid = np.unique(np.round(v.reshape(-1, 3) * 20000).astype(np.int64), axis=0, return_inverse=True); vid = vid.reshape(-1); order = np.argsort(vid, kind="stable")
    cnt = np.bincount(vid); start = np.cumsum(cnt) - cnt; use = np.minimum(cnt, 400)                # corners that meet at a point, pair by pair (a cap on a huge fan)
    a = order; k = use[vid[a]]; pairs = int(k.sum()); one = np.repeat(np.arange(len(a)), k); off = np.arange(pairs) - np.repeat(np.cumsum(k) - k, k)
    A = a[one]; B = order[start[vid[A]] + off]; near = (f[A // 3] * f[B // 3]).sum(1) > 0.80                                # up to about 37 degrees apart is one curve; more is an edge
    n = np.zeros((len(v) * 3, 3)); w = f[B // 3] * _corner_angle(v)[B][:, None]
    for i in range(3): n[:, i] = np.bincount(A[near], weights=w[near, i], minlength=len(n))
    ln = np.linalg.norm(n, axis=1, keepdims=True); bad = ln[:, 0] < 1e-9; n = n / np.maximum(ln, 1e-9); n[bad] = np.repeat(f, 3, 0)[bad]
    return {"v": v.astype("float32"), "n": n.reshape(-1, 3, 3).astype("float32"), "mm": r, "solid": bool(not heavy and float((v[:, 0] * c).sum()) > 0)}


def _corner_angle(v):
    import numpy as np
    out = []
    for i in range(3):
        a, b = v[:, (i + 1) % 3] - v[:, i], v[:, (i + 2) % 3] - v[:, i]; d = np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12); out.append(np.arccos(np.clip((a * b).sum(1) / d, -1, 1)))
    return np.stack(out, 1).reshape(-1)


def bubble_file(stl):
    """The mesh the bubble draws, beside the STL (.shine.npz), made again when the STL is newer or the file is broken. Its path."""
    import numpy as np
    import brepbubble
    path = os.path.splitext(stl)[0] + ".shine.npz"
    try:
        if os.path.getmtime(path) >= os.path.getmtime(stl):
            with np.load(path, allow_pickle=False) as z:
                if len(z["v"]) and z["v"].shape == z["n"].shape: return path
    except Exception:
        pass
    got = shade_mesh(brepbubble.read_stl(stl))
    if not len(got["v"]): raise ValueError("the model has no surface to show")
    tmp = f"{path}.{os.getpid()}.tmp.npz"; np.savez(tmp, **got); appdir.swap_in(tmp, path)
    return path

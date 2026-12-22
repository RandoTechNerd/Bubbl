"""Anything at all, worn on the webcam: earmuffs, funny eyebrows, a beard, a suit of armor, a thought bubble, blue hair, a robot hand.

A LOOK is what gets worn: {"name": "earmuffs", "parts": [...]}. Each part is a drawing (SVG, the drawing part of HTML) and the PLACE
it is fixed to: the face, the chest, a forearm, a hand, the space beside someone, a mug on the desk. The drawing is made once on a flat
standard face (or arm, or hand) with known coordinates; mag/webcam_wear.py bends it onto the real one, frame by frame, so a beard goes with
the jaw and eyebrows go with the brows. A part can also change the color of hair or clothes instead of drawing anything.

Where a look comes from: Bubbl's AI, whichever one is set up, told how by HOW below (webcam.py asks it), or the few drawn here
(READY), which need no AI.

A drawing from an AI is treated as a stranger's: clean() lets through shapes, colors and words, and nothing that could run, or read a file,
or reach the internet. No Qt and no camera in this file.
"""
import json
import math
import re
import xml.etree.ElementTree as ET

# ------------------------------------------------------------------ the places, each a flat drawing area
FACE = (1000, 1200)
PLACES = {
    # place: (width, height, what it needs, what it is)
    "face": (1000, 1200, "face"), "beside": (1000, 800, "face"), "room": (1600, 900, ""),
    "torso": (1000, 1200, "body"),
    "left_upper_arm": (1000, 1000, "body"), "right_upper_arm": (1000, 1000, "body"), "left_forearm": (1000, 1000, "body"), "right_forearm": (1000, 1000, "body"),
    "left_thigh": (1000, 1000, "body"), "right_thigh": (1000, 1000, "body"), "left_shin": (1000, 1000, "body"), "right_shin": (1000, 1000, "body"),
    "left_shoulder": (1000, 1000, "body"), "right_shoulder": (1000, 1000, "body"), "left_elbow": (1000, 1000, "body"), "right_elbow": (1000, 1000, "body"),
    "left_knee": (1000, 1000, "body"), "right_knee": (1000, 1000, "body"),
    "left_hand": (1000, 1000, "hands"), "right_hand": (1000, 1000, "hands"), "left_wrist": (1000, 1000, "hands"), "right_wrist": (1000, 1000, "hands"),
    "left_fingers": (1000, 1000, "hands"), "right_fingers": (1000, 1000, "hands"), "left_knuckles": (1000, 1000, "hands"), "right_knuckles": (1000, 1000, "hands"),
    "left_fingertips": (1000, 1000, "hands"), "right_fingertips": (1000, 1000, "hands"),
}
BOTH = {"upper_arms": "upper_arm", "forearms": "forearm", "thighs": "thigh", "shins": "shin", "shoulders": "shoulder", "elbows": "elbow", "knees": "knee",
        "hands": "hand", "wrists": "wrist", "fingers": "fingers", "knuckles": "knuckles", "fingertips": "fingertips"}
# what the camera's object finder knows by name (COCO's everyday things), and other words for them
THINGS = ("person, bicycle, car, motorcycle, airplane, bus, train, truck, boat, traffic light, fire hydrant, stop sign, parking meter, bench, bird, cat, dog, horse, sheep, cow, elephant, bear, zebra, giraffe, "
          "backpack, umbrella, handbag, tie, suitcase, frisbee, skis, snowboard, sports ball, kite, baseball bat, baseball glove, skateboard, surfboard, tennis racket, bottle, wine glass, cup, fork, knife, spoon, bowl, "
          "banana, apple, sandwich, orange, broccoli, carrot, hot dog, pizza, donut, cake, chair, couch, potted plant, bed, dining table, toilet, tv, laptop, mouse, remote, keyboard, cell phone, microwave, oven, toaster, "
          "sink, refrigerator, book, clock, vase, scissors, teddy bear, hair drier, toothbrush").split(", ")
ALSO = {"ball": "sports ball", "basketball": "sports ball", "football": "sports ball", "soccer ball": "sports ball", "baseball": "sports ball", "tennis ball": "sports ball", "volleyball": "sports ball",
        "phone": "cell phone", "mobile": "cell phone", "iphone": "cell phone", "smartphone": "cell phone", "mug": "cup", "coffee": "cup", "coffee cup": "cup", "coffee mug": "cup", "drink": "cup", "glass": "wine glass",
        "water bottle": "bottle", "plant": "potted plant", "sofa": "couch", "television": "tv", "monitor": "tv", "screen": "tv", "computer": "laptop", "controller": "remote", "game controller": "remote", "bag": "handbag", "purse": "handbag",
        "doughnut": "donut", "teddy": "teddy bear", "racket": "tennis racket", "bat": "baseball bat", "glove": "baseball glove", "table": "dining table", "desk": "dining table", "bike": "bicycle", "kitty": "cat", "puppy": "dog", "fridge": "refrigerator"}
MOTIONS = ("spin", "sway", "bob", "pulse", "fall", "rise")
COLORS = {"red": "#d62839", "orange": "#f3722c", "yellow": "#f9c80e", "gold": "#e0aa1e", "green": "#2a9d4a", "lime": "#8bd646", "mint": "#7fe0b5", "teal": "#159a9c", "turquoise": "#2ec4b6", "cyan": "#22c7e8", "blue": "#2563eb",
          "light blue": "#6fb7ff", "sky blue": "#6fb7ff", "dark blue": "#1c3a8a", "navy": "#1b2a5e", "navy blue": "#1b2a5e", "purple": "#7c3aed", "violet": "#8b5cf6", "magenta": "#d9269c", "pink": "#ff5fa8", "hot pink": "#ff2e93", "light pink": "#ffa6cf", "maroon": "#7a1f2b", "burgundy": "#7a1f3b",
          "brown": "#7b4a2a", "tan": "#c9a27a", "beige": "#dcc9a8", "blonde": "#e3c16f", "blond": "#e3c16f", "ginger": "#c8562a", "black": "#1a1a1e", "white": "#f2f2f2", "gray": "#8a8f98", "grey": "#8a8f98", "silver": "#c3c9d1", "neon green": "#39ff14", "dark green": "#1c5e33", "light green": "#8fdc8f"}
_COLOR_NAMES = "|".join(sorted((re.escape(c) for c in COLORS), key=len, reverse=True))


def color(words):
    """'neon green' or '#39ff14' -> '#39ff14', else ''."""
    w = str(words or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", w): return w
    if re.fullmatch(r"#[0-9a-f]{3}", w): return "#" + "".join(c * 2 for c in w[1:])
    w = re.sub(r"^(?:bright|deep|really|very) ", "", w)
    return COLORS.get(w) or COLORS.get(re.sub(r"^(?:light|dark|neon|pale|hot) ", "", w), "")


def thing(words):
    """'the soccer ball' -> 'sports ball', or '' when the object finder has no name for it."""
    w = re.sub(r"^(?:a|an|the|my|that|this|his|her|their)\s+", "", str(words or "").strip().lower())
    for x in (w, w.rstrip("s"), w.split()[-1] if w else ""):
        if x in THINGS: return x
        if x in ALSO: return ALSO[x]
    return ""


# ------------------------------------------------------------------ what the AI is told
HOW = """You draw things for people to wear on their live webcam. Whatever they ask for, make it: a hat, earmuffs, a beard, armor, a robot hand, a cape, a thought bubble, or something nobody has thought of. Never say you can't. Draw it as SVG on flat standard places; Bubbl bends every drawing onto the real person, so it moves, tilts and stretches with them.

Reply with one JSON object and nothing else:
{"name": "two or three words", "parts": [ {"on": "PLACE", "svg": "<svg viewBox='0 0 W H'>...</svg>"} ]}

PLACES. Left and right are as seen on the screen, which is a mirror. x runs right, y runs down.
- "face", viewBox 0 0 1000 1200. A standard face looks straight at you: top of the head y 300; hairline y 440; eyebrows y 520, from x 363 to 467 and 533 to 637; eyes centered (424,575) and (576,575), 62 wide; bridge of the nose (500,560); tip of the nose (500,665); mouth y 742, from x 441 to 559, lips y 720 to 767; cheeks (400,680) and (600,680); jaw corners (357,787) and (643,787); chin (500,864); ears x 312 and 688, y 540 to 670. The head is 376 wide. Everything round it is free: hats and hair above, ears and earmuffs at the sides, long beards below. What you draw here goes with the brows, the lips and the jaw.
- "torso", 0 0 1000 1200: neck (500,130), shoulders (200,200) and (800,200), waist (270,800) and (730,800), hips (290,1000) and (710,1000). Shirts, armor, ties, necklaces, capes. Wings and capes may reach far past it: x -600 to 1600.
- "upper_arms", "forearms", "thighs", "shins", 0 0 1000 1000: a limb running straight down from its upper joint (500,100) to its lower joint (500,900), about 300 wide, x 350 to 650. Draw a little wider to cover it.
- "shoulders", "elbows", "knees", "wrists", 0 0 1000 1000: that joint at (500,500), about 300 across, always upright. Something sitting on a shoulder has its feet at about (500,380).
- "hands", 0 0 1000 1000: the palm or back of a hand, fingers up: wrist (500,900), base of the first finger (620,420), middle (530,390), ring (430,410), little finger (345,470), base of the thumb (660,780). Only the hand itself; fingers have their own places.
- "fingers", 0 0 1000 1000: one drawing repeated on every finger bone, from joint (500,100) to joint (500,900), about 400 wide. "knuckles" and "fingertips", 0 0 1000 1000: one drawing repeated on each, at (500,500), about 500 across, up toward the tip of the finger. A whole robot hand is hands, fingers, knuckles and fingertips together.
- Any of these with left_ or right_ in front (left_forearm, right_hand) is one side only.
- "beside", 0 0 1000 800: floats next to the head and never tilts. The head is off the lower left corner, so point tails there. Speech and thought bubbles, signs, pets, floating things.
- "room", 0 0 1600 900: the whole picture, fixed. Scenery, weather, frames.
- "thing:NAME", 0 0 1000 1000: an object the camera can see, filling 200 to 800 each way. NAME is one of: """ + ", ".join(t for t in THINGS if t != "person") + """.

Any drawing may go past its viewBox by half its size on every side (not "room"). Parts are laid from back to front: room, torso, legs, arms, face, hands, things, beside; on the same place, the later part is on top.

ALSO, in any part:
- "layer": "behind" puts it behind the person (wings, capes, halos, a whole background on "room").
- "motion": {"type": "spin" | "sway" | "bob" | "pulse" | "fall" | "rise", "at": [x, y], "speed": 1}. at is the point it turns or swings on, in the drawing's coordinates. Speed 1 is lively: a turn in 2.5 seconds, a sway every 2; 0.1 is slow. fall and rise make a drawing of many small things (snow, hearts) pass by for ever, down or up its own place; spread them over the whole area.
Instead of a drawing, a part can be {"recolor": "hair" or "clothes", "to": "#rrggbb", "from": "red"}; from only for clothes of that one color. Use this for "make my hair blue" or "make my red shirt green", never a drawing.

DRAW WELL: solid shapes with a darker outline (stroke-width 6 to 10), two or three shades and gradients for depth, details that make it recognisable, funny when they want funny. Cover what it covers: a beard fills the jaw from ear to ear and leaves the mouth open. Leave the eyes clear unless it is worn over them. Use only path, rect, circle, ellipse, line, polyline, polygon, text, g, defs, linearGradient, radialGradient and stop, with plain attributes (transform and opacity too). No scripts, images, filters, masks, fonts or links. Quotes inside svg are single quotes. At most 12 parts and about 20,000 characters.

A small example, a clown nose: {"name": "clown nose", "parts": [{"on": "face", "svg": "<svg viewBox='0 0 1000 1200'><defs><radialGradient id='g' cx='.35' cy='.3'><stop offset='0' stop-color='#ff8a8a'/><stop offset='1' stop-color='#d0021b'/></radialGradient></defs><circle cx='500' cy='665' r='52' fill='url(#g)' stroke='#8a0010' stroke-width='6'/></svg>"}]}"""


def prompt(wanted, before=None, wrong=""):
    """The whole question for the AI. before: a look to change. wrong: what was the matter with its last answer."""
    q = HOW + "\n\nTHEY ASKED: " + json.dumps(str(wanted)[:300])
    if before: q += "\nThey are wearing this now and want it changed; send the whole look again with the change made:\n" + json.dumps({"name": before["name"], "parts": before["parts"]})[:40000]
    if wrong: q += "\nYour last answer could not be used: " + wrong + ". Send the whole JSON again, put right."
    return q


# ------------------------------------------------------------------ is it safe, and does it make sense?
SVG_NS = "http://www.w3.org/2000/svg"
_TAGS = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "defs", "linearGradient", "radialGradient", "stop"}
_ATTRS = set("id x y x1 y1 x2 y2 cx cy r rx ry fx fy dx dy d points width height viewBox transform offset gradientUnits gradientTransform spreadMethod fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-linecap "
             "stroke-linejoin stroke-dasharray stroke-dashoffset stroke-miterlimit opacity stop-color stop-opacity font-size font-family font-weight font-style text-anchor style color letter-spacing".split())
MAX_SVG, MAX_SHAPES, MAX_PARTS = 60_000, 1500, 24


class Bad(ValueError):
    """Why a look can't be used, in words an AI can act on."""


def clean(svg, w, h):
    """The drawing with only shapes, colors and words left in it, in the place's own coordinates. Raises Bad."""
    if not isinstance(svg, str) or "<svg" not in svg: raise Bad("a part has no <svg>...</svg> in its svg")
    if len(svg) > MAX_SVG: raise Bad(f"one svg is longer than {MAX_SVG:,} characters")
    if re.search(r"<!(?:DOCTYPE|ENTITY)|<\?(?!xml )", svg, re.I): raise Bad("an svg may not declare a doctype or entities")
    svg = svg[svg.index("<svg"):]; svg = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", svg)
    svg = re.sub(r"\s(?:xmlns(?::\w+)?)=(\"[^\"]*\"|'[^']*')", "", svg); svg = re.sub(r"\b(?:xlink|xml|inkscape|sodipodi):(\w)", r"\1", svg)
    try: root = ET.fromstring(svg)
    except ET.ParseError as e: raise Bad(f"an svg is not well-formed XML ({str(e)[:80]})")
    count = [0]

    def ok_value(k, v):
        if re.search(r"url\s*\(\s*['\"]?\s*(?!#)", v, re.I) or re.search(r"(?:javascript|data|file|https?)\s*:|@import|expression", v, re.I): return False
        return len(v) < 30000 and not (k not in ("d", "points", "id", "font-family") and re.search(r"nan|infinity|\de\+?[2-9]\d", v, re.I))

    def walk(el, depth):
        if not isinstance(el.tag, str) or el.tag not in _TAGS or depth > 24: return None
        count[0] += 1
        if count[0] > MAX_SHAPES: raise Bad(f"an svg has more than {MAX_SHAPES} shapes")
        out = ET.Element(el.tag, {k: v for k, v in el.attrib.items() if k in _ATTRS and ok_value(k, v)})
        if el.tag in ("text", "tspan"): out.text = (el.text or "")[:300]; out.tail = (el.tail or "")[:300] if el.tag == "tspan" else None
        for c in el:
            k = walk(c, depth + 1)
            if k is not None: out.append(k)
        return out
    out = walk(root, 0); box = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", root.get("viewBox") or "")]
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0 or (min(box[:2]) < 0 and box[0] <= 0 and box[1] <= 0 and box[0] + box[2] >= w and box[1] + box[3] >= h): box = [0, 0, w, h]     # (a wider view of the same place)
    if not any(e.tag not in ("svg", "g", "defs", "linearGradient", "radialGradient", "stop") for e in out.iter()): raise Bad("an svg has no shapes in it")
    inner = ET.Element("g", {"transform": f"scale({w / box[2]:.6g} {h / box[3]:.6g}) translate({-box[0]:.6g} {-box[1]:.6g})"} if box != [0, 0, w, h] else {})
    for c in list(out): inner.append(c)
    for k in ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "font-family", "font-size", "font-weight", "text-anchor", "style"):
        if out.get(k): inner.set(k, out.get(k))
    top = ET.Element("svg", {"xmlns": SVG_NS, "viewBox": f"0 0 {w} {h}", "width": str(w), "height": str(h)}); top.append(inner)
    return ET.tostring(top, encoding="unicode")


def mirrored(svg, w):
    """The same drawing turned the other way round, with its words still readable (a thought bubble on the other side of a head)."""
    root = ET.fromstring(svg); ns = "{" + SVG_NS + "}"

    def words(el):
        for i, c in enumerate(list(el)):
            if c.tag == ns + "text":
                try: x = float((c.get("x") or "0").split()[0].rstrip("px"))
                except ValueError: x = 0.0
                g = ET.Element(ns + "g", {"transform": f"translate({2 * x:.6g} 0) scale(-1 1)"})
                if c.get("text-anchor") not in ("middle",) and not re.search(r"text-anchor:\s*middle", c.get("style") or ""): c.set("text-anchor", "start" if c.get("text-anchor") == "end" else "end")
                tail, c.tail = c.tail, None; g.append(c); g.tail = tail; el[i] = g
            else: words(c)
    words(root)
    g = ET.Element(ns + "g", {"transform": f"translate({w} 0) scale(-1 1)"})
    for c in list(root): root.remove(c); g.append(c)
    root.append(g); ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode")


def _number(v, lo, hi, other):
    return min(hi, max(lo, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else other


def check(look):
    """A look, checked and tidied, from an AI's answer (text or already JSON). Raises Bad with the reason."""
    if isinstance(look, str):
        t = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", look.strip()); a, b = t.find("{"), t.rfind("}")
        if a < 0 or b < a: raise Bad("there was no JSON object in it")
        try: look = json.loads(t[a:b + 1], strict=False)
        except ValueError as e: raise Bad(f"it is not valid JSON ({str(e)[:100]}); was it cut off? Keep it shorter")
    if not isinstance(look, dict) or not isinstance(look.get("parts"), list) or not look["parts"]: raise Bad('it needs "parts", a list with at least one part')
    if len(look["parts"]) > MAX_PARTS: raise Bad(f"it has more than {MAX_PARTS} parts")
    parts = []
    for p in look["parts"]:
        if not isinstance(p, dict): raise Bad("every part must be an object")
        if p.get("recolor"):
            what = {"hair": "hair", "clothes": "clothes", "clothing": "clothes", "shirt": "clothes", "top": "clothes"}.get(str(p["recolor"]).lower())
            to = color(p.get("to")); was = str(p.get("from") or "").strip().lower()
            if not what: raise Bad('recolor must be "hair" or "clothes"')
            if not to: raise Bad('a recolor part needs "to", a color such as "#2563eb"')
            parts.append({"recolor": what, "to": to, "from": color(was)}); continue
        on = re.sub(r"[\s-]+", "_", str(p.get("on") or "").strip().lower()) if not str(p.get("on") or "").lower().startswith("thing") else str(p["on"]).lower()
        on = {"head": "face", "body": "torso", "chest": "torso", "back": "torso", "background": "room", "screen": "room", "palm": "hands", "left_finger": "left_fingers", "right_finger": "right_fingers"}.get(on, on)
        if on.startswith("thing"):
            name = thing(on.partition(":")[2].replace("_", " "))
            if not name: raise Bad(f'"{on[:40]}" is not a thing the camera knows; use a name from the list')
            on, size = "thing:" + name, (1000, 1000)
        elif on in BOTH or (on + "s") in BOTH: on = on if on in BOTH else on + "s"; size = PLACES["left_" + BOTH[on]][:2]
        elif on in PLACES: size = PLACES[on][:2]
        else: raise Bad(f'"{on[:40]}" is not a place; use one from the list')
        q = {"on": on, "svg": clean(p.get("svg"), *size)}
        if str(p.get("layer") or "").lower() in ("behind", "back", "background"): q["layer"] = "behind"
        m = p.get("motion"); m = {"type": m} if isinstance(m, str) else m
        if isinstance(m, dict) and str(m.get("type")).lower() in MOTIONS:
            at = m.get("at") if isinstance(m.get("at"), list) and len(m["at"]) == 2 else [size[0] / 2, size[1] / 2]
            q["motion"] = {"type": str(m["type"]).lower(), "at": [_number(at[0], -size[0], 2 * size[0], size[0] / 2), _number(at[1], -size[1], 2 * size[1], size[1] / 2)], "speed": _number(m.get("speed"), 0.05, 5.0, 1.0)}
        parts.append(q)
    return {"name": re.sub(r"[^\w' -]", "", str(look.get("name") or "that")).strip()[:40].lower() or "that", "parts": parts}


def places(part):
    """Every single place a part goes to: "forearms" is two."""
    on = part.get("on", "")
    return ["left_" + BOTH[on], "right_" + BOTH[on]] if on in BOTH else [on]


def needs(look):
    """Which of the camera's finders a look calls for: any of face, body, hands, people (the outline, hair and clothes) and things."""
    out = set()
    for p in look["parts"]:
        if p.get("recolor") or p.get("layer") == "behind": out.add("people")
        if p.get("layer") == "behind": out.add("body")
        if p.get("on", "").startswith("thing:"): out.add("things")
        for q in places(p):
            if PLACES.get(q, (0, 0, ""))[2] in ("body", "hands"): out.add(PLACES[q][2])
    if "hands" in out: out.add("body")                       # whose hand it is
    return out


# ------------------------------------------------------------------ a few that need no AI
def _s(w, h, body): return f"<svg viewBox='0 0 {w} {h}'>{body}</svg>"


def _beard():
    fur = "".join(f"<path d='M{x} {y} q{4 if i % 2 else -4} 28 {-3 if i % 2 else 3} 52' stroke='{'#8a5a36' if i % 3 else '#4c2c17'}' stroke-width='5' fill='none' stroke-linecap='round'/>"
                  for i, (x, y) in enumerate([(372, 730), (392, 775), (415, 815), (440, 838), (468, 850), (500, 855), (532, 850), (560, 838), (585, 815), (608, 775), (628, 730), (430, 880), (465, 900), (500, 910), (535, 900), (570, 880), (404, 735), (596, 735), (450, 800), (550, 800), (500, 806)]))
    return {"name": "beard", "parts": [{"on": "face", "svg": _s(1000, 1200, "<defs><linearGradient id='b' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#7a4a2a'/><stop offset='1' stop-color='#54301a'/></linearGradient></defs>"
        "<path d='M322 640 L344 652 Q356 716 402 712 Q446 676 500 700 Q554 676 598 712 Q644 716 656 652 L678 640 Q684 730 668 800 Q650 900 588 952 Q560 990 540 966 Q520 1010 500 976 Q480 1010 460 966 Q440 990 412 952 Q350 900 332 800 Q316 730 322 640 Z "
        "M446 742 Q500 772 554 742 Q530 712 500 722 Q470 712 446 742 Z' fill='url(#b)' fill-rule='evenodd' stroke='#3a2010' stroke-width='7' stroke-linejoin='round'/>" + fur)}]}


def _brows():
    one = "<path d='M352 540 Q350 470 404 452 Q450 442 482 492 Q486 520 470 528 Q436 494 404 500 Q374 508 366 546 Z' fill='#33200f' stroke='#170d05' stroke-width='6' stroke-linejoin='round'/>" + \
          "".join(f"<path d='M{x} {y} l{dx} {dy}' stroke='#33200f' stroke-width='11' stroke-linecap='round'/>" for x, y, dx, dy in ((360, 505, -26, -20), (372, 480, -18, -32), (394, 462, -8, -38), (418, 456, 8, -36), (442, 466, 18, -30), (464, 484, 26, -18)))
    other = "<path d='M530 512 Q560 492 602 500 Q640 508 654 540 Q634 566 600 550 Q562 532 536 544 Q520 530 530 512 Z' fill='#33200f' stroke='#170d05' stroke-width='6' stroke-linejoin='round'/>" + \
            "".join(f"<path d='M{x} {y} l{dx} {dy}' stroke='#33200f' stroke-width='11' stroke-linecap='round'/>" for x, y, dx, dy in ((548, 508, -8, -24), (572, 502, 0, -26), (598, 504, 8, -24), (622, 512, 16, -20), (642, 526, 22, -12)))
    return {"name": "funny eyebrows", "parts": [{"on": "face", "svg": _s(1000, 1200, one + other)}]}


def _earmuffs():
    cup = lambda x: f"<ellipse cx='{x}' cy='610' rx='66' ry='88' fill='url(#m)' stroke='#9d174d' stroke-width='8'/>" + "".join(
        f"<circle cx='{x + 66 * math.cos(a):.0f}' cy='{610 + 88 * math.sin(a):.0f}' r='21' fill='#fbcfe8' stroke='#ec4899' stroke-width='4'/>" for a in (i * math.pi / 8 for i in range(16))) + f"<ellipse cx='{x}' cy='610' rx='46' ry='64' fill='#fbcfe8'/>"
    return {"name": "earmuffs", "parts": [{"on": "face", "svg": _s(1000, 1200, "<defs><radialGradient id='m'><stop offset='0' stop-color='#fbcfe8'/><stop offset='1' stop-color='#ec4899'/></radialGradient></defs>"
        "<path d='M300 590 C290 180 710 180 700 590' fill='none' stroke='#1f2937' stroke-width='38' stroke-linecap='round'/><path d='M300 580 C294 194 706 194 700 580' fill='none' stroke='#64748b' stroke-width='14' stroke-linecap='round'/>" + cup(296) + cup(704))}]}


def _mustache():
    half = "<path d='M500 704 C470 684 432 690 410 716 C390 738 362 738 350 716 C346 762 388 784 428 768 C462 756 486 738 500 726 Z' fill='#33200f' stroke='#170d05' stroke-width='5' stroke-linejoin='round'/>"
    return {"name": "mustache", "parts": [{"on": "face", "svg": _s(1000, 1200, half + f"<g transform='translate(1000 0) scale(-1 1)'>{half}</g>")}]}


def _shades():
    lens = "<path d='M352 540 L486 540 Q490 640 424 640 Q356 640 352 540 Z' fill='url(#l)' stroke='#0b0d12' stroke-width='12' stroke-linejoin='round'/><path d='M376 556 L408 556 L384 602 Z' fill='#ffffff' fill-opacity='.35'/>"
    return {"name": "sunglasses", "parts": [{"on": "face", "svg": _s(1000, 1200, "<defs><linearGradient id='l' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#0f172a'/><stop offset='1' stop-color='#334155'/></linearGradient></defs>"
        "<path d='M482 556 Q500 542 518 556' fill='none' stroke='#0b0d12' stroke-width='14'/><path d='M354 552 L314 566 M646 552 L686 566' stroke='#0b0d12' stroke-width='14' stroke-linecap='round'/>" + lens + f"<g transform='translate(1000 0) scale(-1 1)'>{lens}</g>")}]}


_STEEL = "<defs><linearGradient id='s' x1='0' x2='1'><stop offset='0' stop-color='#6b7785'/><stop offset='.35' stop-color='#e2e8ef'/><stop offset='.65' stop-color='#aab4c0'/><stop offset='1' stop-color='#4d5865'/></linearGradient></defs>"


def _armor():
    e = "stroke='#2b333d' stroke-width='10' stroke-linejoin='round'"; rivet = lambda x, y: f"<circle cx='{x}' cy='{y}' r='13' fill='#cbd5e1' stroke='#2b333d' stroke-width='5'/>"
    limb = _s(1000, 1000, _STEEL + f"<path d='M300 90 Q500 40 700 90 L670 900 Q500 950 330 900 Z' fill='url(#s)' {e}/><path d='M312 300 Q500 350 690 300 M322 560 Q500 610 682 560' fill='none' {e}/>" + rivet(360, 180) + rivet(640, 180))
    return {"name": "suit of armor", "parts": [
        {"on": "upper_arms", "svg": limb}, {"on": "forearms", "svg": limb}, {"on": "thighs", "svg": limb}, {"on": "shins", "svg": limb},
        {"on": "torso", "svg": _s(1000, 1200, _STEEL + f"<path d='M330 120 Q500 230 670 120 L850 190 Q820 420 770 560 L745 850 Q500 960 255 850 L230 560 Q180 420 150 190 Z' fill='url(#s)' {e}/>"
            f"<path d='M500 200 L500 900 M235 560 Q500 680 765 560' fill='none' {e}/><path d='M265 860 Q500 970 735 860 L790 1090 Q500 1180 210 1090 Z' fill='url(#s)' {e}/><path d='M250 960 Q500 1060 750 960' fill='none' {e}/>"
            f"<path d='M500 330 L560 390 L500 500 L440 390 Z' fill='#b91c1c' {e}/>" + "".join(rivet(x, y) for x, y in ((250, 260), (750, 260), (290, 640), (710, 640), (285, 800), (715, 800))))},
        {"on": "elbows", "svg": _s(1000, 1000, _STEEL + f"<circle cx='500' cy='500' r='210' fill='url(#s)' {e}/><circle cx='500' cy='500' r='70' fill='#94a3b8' {e}/>")}, {"on": "knees", "svg": _s(1000, 1000, _STEEL + f"<circle cx='500' cy='500' r='210' fill='url(#s)' {e}/>")},
        {"on": "shoulders", "svg": _s(1000, 1000, _STEEL + f"<path d='M180 640 Q150 220 500 200 Q850 220 820 640 Q500 760 180 640 Z' fill='url(#s)' {e}/><path d='M200 500 Q500 610 800 500' fill='none' {e}/>" + rivet(300, 380) + rivet(700, 380))},
        {"on": "hands", "svg": _s(1000, 1000, _STEEL + f"<path d='M330 400 Q480 320 690 380 L720 760 Q660 960 500 950 Q360 950 330 800 Z' fill='url(#s)' {e}/><path d='M330 560 Q520 500 700 540' fill='none' {e}/>")},
        {"on": "fingers", "svg": _s(1000, 1000, _STEEL + f"<path d='M270 60 Q500 0 730 60 L700 940 Q500 1000 300 940 Z' fill='url(#s)' stroke='#2b333d' stroke-width='40'/>")},
        {"on": "face", "svg": _s(1000, 1200, _STEEL + f"<path d='M500 200 Q590 60 760 130 Q650 160 610 250 Z' fill='#b91c1c' {e}/><path d='M286 760 Q262 230 500 226 Q738 230 714 760 L690 900 Q500 990 310 900 Z M352 520 L352 632 L470 632 L482 700 L482 880 L518 880 L518 700 L530 632 L648 632 L648 520 Q500 480 352 520 Z' "
            f"fill='url(#s)' fill-rule='evenodd' {e}/><path d='M500 230 L500 496' {e}/>" + "".join(f"<circle cx='{x}' cy='{y}' r='9' fill='#1f2937'/>" for x in (380, 415, 450, 550, 585, 620) for y in (740, 780, 820)))}]}


def bubble(words, thought=True):
    """A thought or speech bubble with these words in it."""
    words = re.sub(r"\s+", " ", words).strip()[:120] or "..."; lines = [""]
    wide = 14 if len(words) < 40 else 20 if len(words) < 80 else 26
    for w in words.split(" "):
        w = w[:wide]
        if lines[-1] and len(lines[-1]) + 1 + len(w) > wide: lines.append(w)
        else: lines[-1] = (lines[-1] + " " + w).strip()
    size = min(110, 1150 // max(6, max(len(x) for x in lines)), 380 // len(lines)); esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = "".join(f"<text x='560' y='{310 + (i - (len(lines) - 1) / 2) * size * 1.15 + size * 0.35:.0f}' font-size='{size}' font-weight='bold' text-anchor='middle' fill='#1f2937'>{esc(t)}</text>" for i, t in enumerate(lines))
    e = "fill='#ffffff' stroke='#1f2937' stroke-width='10' stroke-linejoin='round'"
    shape = (f"<path d='M250 520 C120 530 90 390 180 340 C110 220 230 110 350 150 C410 40 590 30 650 110 C780 50 930 130 900 260 C1000 330 960 490 830 500 C790 590 640 600 580 550 C500 620 330 610 250 520 Z' {e}/>"
             f"<circle cx='215' cy='620' r='42' {e}/><circle cx='130' cy='700' r='27' {e}/><circle cx='70' cy='760' r='16' {e}/>" if thought else
             f"<path d='M200 90 H900 Q960 90 960 150 V480 Q960 540 900 540 H380 L90 740 L230 540 H200 Q140 540 140 480 V150 Q140 90 200 90 Z' {e}/>")
    return {"name": "thought bubble" if thought else "speech bubble", "parts": [{"on": "beside", "svg": _s(1000, 800, shape + text), "motion": {"type": "bob", "at": [500, 400], "speed": 0.5}}]}


def label(words, name):
    """A little sign with an arrow on one of the things the camera can see."""
    words = re.sub(r"\s+", " ", words).strip()[:40] or name; size = min(120, 1250 // max(5, len(words))); half = max(130, 0.31 * size * len(words) + 60); esc = words.replace("&", "&amp;").replace("<", "&lt;")
    return {"name": f"{name.split()[-1]} label", "parts": [{"on": "thing:" + name, "svg": _s(1000, 1000, f"<path d='M{500 - half:.0f} 10 H{500 + half:.0f} V170 H550 L500 235 L450 170 H{500 - half:.0f} Z' fill='#0b1220' stroke='#7dd3fc' stroke-width='10' stroke-linejoin='round'/>"
                                                                                               f"<text x='500' y='{90 + size * 0.35:.0f}' font-size='{size}' font-weight='bold' text-anchor='middle' fill='#ffffff'>{esc}</text>")}]}


def tinted(look, to):
    """The same look in another color: every color in it turned to that one, light parts still light and dark lines still dark."""
    import colorsys
    c = color(to)
    if not c: return None
    rgb = lambda x: [int(x[i:i + 2], 16) / 255 for i in (1, 3, 5)]; h, l, s = colorsys.rgb_to_hls(*rgb(c)); seen = [rgb(x) for p in look["parts"] for x in re.findall(r"#[0-9a-fA-F]{6}\b", p.get("svg", ""))]
    if not seen: return None
    ls = sorted(colorsys.rgb_to_hls(*x)[1] for x in seen); mid = ls[len(ls) // 2]

    def one(m):
        y = colorsys.rgb_to_hls(*rgb(m.group(0)))[1]; new = l * y / mid if y <= mid else l + (1 - l) * (y - mid) / max(0.01, 1 - mid)
        return "#" + "".join(f"{round(255 * v):02x}" for v in colorsys.hls_to_rgb(h, min(1, max(0, new)), s))
    return {"name": re.sub(r"^(?:" + _COLOR_NAMES + r") ", "", look["name"]) and f"{str(to).lower().strip()[:20]} " + re.sub(r"^(?:" + _COLOR_NAMES + r") ", "", look["name"]), "parts": [dict(p, svg=re.sub(r"#[0-9a-fA-F]{6}\b", one, p["svg"])) if p.get("svg") else p for p in look["parts"]]}


def _robot_hand(side=""):
    e = "stroke='#1e293b' stroke-linejoin='round'"; g = "<defs><linearGradient id='r' x1='0' x2='1'><stop offset='0' stop-color='#64748b'/><stop offset='.4' stop-color='#e2e8f0'/><stop offset='1' stop-color='#475569'/></linearGradient></defs>"
    p = [("hands", f"<path d='M330 430 Q500 330 660 400 L740 740 Q690 930 600 940 L400 940 Q330 900 330 760 Z' fill='url(#r)' {e} stroke-width='14'/><rect x='420' y='520' width='190' height='150' rx='26' fill='#0f172a' {e} stroke-width='10'/><circle cx='515' cy='595' r='46' fill='#22d3ee'/>"
               f"<path d='M400 740 H630 M410 800 H620' {e} stroke-width='12'/>"), ("wrists", f"<rect x='320' y='400' width='360' height='200' rx='50' fill='#334155' {e} stroke-width='20'/><path d='M400 410 V590 M500 410 V590 M600 410 V590' {e} stroke-width='16'/>"),
         ("fingers", f"<rect x='310' y='90' width='380' height='820' rx='120' fill='url(#r)' {e} stroke-width='44'/><path d='M390 420 H610 M390 560 H610' stroke='#475569' stroke-width='40'/>"),
         ("knuckles", f"<circle cx='500' cy='500' r='250' fill='#334155' {e} stroke-width='40'/><circle cx='500' cy='500' r='95' fill='#22d3ee'/>"), ("fingertips", "<circle cx='500' cy='500' r='190' fill='#22d3ee' stroke='#0e7490' stroke-width='40'/>")]
    return {"name": "robot hand", "parts": [{"on": (f"{side}_{BOTH[on]}" if side else on), "svg": _s(1000, 1000, g + body)} for on, body in p]}


READY = {"beard": _beard, "funny eyebrows": _brows, "earmuffs": _earmuffs, "mustache": _mustache, "sunglasses": _shades, "suit of armor": _armor, "robot hand": _robot_hand}
# plain ways of asking for just these; anything more particular ("a purple beard") goes to the AI when there is one
_READY_WORDS = [(re.compile(rf"^(?:(?:a|an|some|the|my|big|bushy|fluffy|funny|silly|goofy|cool|nice|pair of|set of|really|full|suit of|knight'?s?|metal) )*{w}$", re.I), k) for w, k in (
    (r"beards?", "beard"), (r"(?:eye ?)?brows?", "funny eyebrows"), (r"ear ?muffs?", "earmuffs"), (r"mo?u?stach(?:e|es|io)", "mustache"), (r"(?:sun ?glasses|shades)", "sunglasses"), (r"armou?r", "suit of armor"), (r"robot(?:ic)? (?:hands?|arms?)", "robot hand"))]


def ready(words, loose=False):
    """One of the looks drawn here, when that is just what was asked for. loose: the nearest one, for when there is no AI to draw it."""
    w = re.sub(r"\s+", " ", (words or "").strip().lower()); side = re.match(r"^(?:my |the |a )?(left|right) ", w); plain = re.sub(r"\b(?:left|right) ", "", w)
    m = re.search(r"\b(" + _COLOR_NAMES + r")\b ", plain + " ")
    if m:                                                    # "a purple beard": the beard, turned purple
        got = ready(re.sub(r"\s+", " ", w.replace(m.group(1), "", 1)).strip())
        if got: return tinted(got, m.group(1))
    for rx, k in _READY_WORDS:
        if rx.match(plain): return check(_robot_hand(side.group(1)) if side and k == "robot hand" else READY[k]())
    if loose:
        for rx, k in ((r"beard|goatee|stubble", "beard"), (r"brow", "funny eyebrows"), (r"ear ?muff", "earmuffs"), (r"mo?u?stach", "mustache"), (r"glasses|shades|goggles", "sunglasses"), (r"armou?r|knight", "suit of armor"), (r"robot.* hand|hand.* robot", "robot hand")):
            if re.search(rx, w): return check(READY[k]())
    return None

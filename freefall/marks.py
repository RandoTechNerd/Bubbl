"""Marks on the screen, by voice, by rules: shapes ("draw a big red circle here"), pointing things out ("circle the Save
button", "point at the address bar", "underline the second paragraph"), words ("put text on the screen that says ..."),
and simple diagrams ("flowchart: idea, then sketch, then print"). Drawn on Bubbl's click-through layer (nothing underneath
stops working) and kept in a small file, so "make it bigger" or "erase that" act on the last mark even from a new request.
"""
import json
import math
import os
import re
import time

STORE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Bubbl", "marks.json")
_L = r"^(?:(?:ok|okay|please|now|and|then|can you|could you|will you|would you|just|hey bubbl|bubbl|bubble)[,]?\s+)*"

COLOURS = {"red": (239, 68, 68), "green": (34, 197, 94), "blue": (59, 130, 246), "yellow": (250, 204, 21), "orange": (249, 115, 22),
           "purple": (168, 85, 247), "pink": (236, 72, 153), "white": (248, 250, 252), "black": (15, 23, 42), "cyan": (34, 211, 238),
           "teal": (20, 184, 166), "gray": (148, 163, 184), "grey": (148, 163, 184)}
DEFAULT = (125, 211, 252)
SIZES = {"tiny": 0.5, "small": 0.7, "little": 0.7, "medium": 1.0, "big": 1.5, "large": 1.5, "huge": 2.2, "giant": 2.2}
WIDTHS = {"thin": 2.0, "fine": 2.0, "thick": 6.0, "bold": 6.0, "fat": 8.0}
SHAPE = r"(?P<shape>circle|ring|box|square|rectangle|arrow|line|star|check ?mark|tick|checkmark|x|cross|ex)"
_ADJ = r"(?P<adj>(?:(?:" + "|".join(list(SIZES) + list(WIDTHS) + list(COLOURS)) + r")\s+)*)"
_WHERE = (r"(?:\s+(?P<where>here|there|right here|in the middle|in the center|in the centre|at the (?:top|bottom)(?: (?:left|right))?(?: corner)?"
          r"|(?:at |in )?the (?:top|bottom) (?:left|right)(?: corner)?|on the (?:left|right)|(?:around|on|next to|by|over|under|below|above|pointing at|pointing to|at) (?P<target>.+?)))?")
DRAW = re.compile(_L + r"(?:draw|put|add|make|stick|place)(?: me)? (?:a |an |one |another )?" + _ADJ + SHAPE + _WHERE + r"(?: (?:that says|saying|labell?ed|with the words?) (?P<label>.+))?$", re.I)
POINT = re.compile(_L + r"(?P<verb>circle|ring|point (?:at|to)|show me|highlight|underline|box|draw a box around|draw a circle around|put a box around|put a circle around|mark)"
                   r" (?:the |my |this |that )?(?P<what>.+?)(?: (?:in|with) (?P<col>" + "|".join(COLOURS) + r"))?$", re.I)
NOT_POINT = re.compile(r"\b(?:back|out to|that out|it out|of my day|of the day|of friends|of life|of trust|reel|me in the right direction|the way)\b|^(?:circle|ring) (?:me|him|her|them|you)\b", re.I)
TEXT = re.compile(_L + r"(?:put|show|write|stick|place|add)(?: some| a)? (?:text|words|a note|note|label)?\s*(?:on|onto) (?:the|my) screen(?: that says| saying|:)?[,:]?\s+(?P<t>.+)$"
                  r"|" + _L + r"(?:put|write|show) (?:the words? )?[\"']?(?P<t2>.+?)[\"']? on (?:the|my) screen$", re.I)
LABEL = re.compile(_L + r"label (?:that|it|this|the last (?:one|mark))[,:]?\s+[\"']?(?P<t>.+?)[\"']?$", re.I)
CAPTION = re.compile(_L + r"(?:add|put|show|write)(?: a)? caption(?: at the (?P<pos>bottom|top))?(?: that says| saying|:)?[,:]?\s*(?P<t>.*)$", re.I)
MOVE = re.compile(_L + r"(?:move|nudge|shift|slide) (?:it|that|this|the last (?:one|mark)) (?P<d>left|right|up|down)(?P<amt> a (?:bit|little)| a lot| more)?$", re.I)
RESIZE = re.compile(_L + r"make (?:it|that|this) (?P<how>bigger|smaller|larger|thicker|thinner|wider|narrower)$", re.I)
RECOLOUR = re.compile(_L + r"(?:change|make|turn|colou?r) (?:it|that|this|the last (?:one|mark))(?: to)? (?P<col>" + "|".join(COLOURS) + r")$", re.I)
CLEAR = re.compile(_L + r"(?:clear|wipe|erase)(?: (?:the|my|all|all the|all of the))?(?: (?:screen|marks?|drawings?|shapes|everything|annotations|diagram|overlay|it all))?$", re.I)
ERASE_LAST = re.compile(_L + r"(?:erase|remove|delete|undo|take away|take off|get rid of) (?:that|the last (?:one|mark|thing)|it)$|" + _L + r"(?:undo|erase|remove) the (?P<kind>arrow|circle|box|line|star|text|label|caption|check|x|highlight|underline)$", re.I)

DIAGRAM = re.compile(_L + r"(?:(?:draw|make|create|show|build)(?: me)? (?:a |the )?(?:diagram|flow ?chart|flow|chart|process)(?: of| with| for|:)?|flow ?chart:?|diagram:?|draw boxes|boxes)[,:]?\s+(?P<body>.+)$", re.I)
ADD_NODE = re.compile(_L + r"add (?:a |another )?(?:box|step|node)(?: called| named)? (?P<new>.+?) (?P<rel>after|before) (?P<ref>.+)$", re.I)
RENAME = re.compile(_L + r"rename (?:the )?(?:box |step |node )?(?P<old>.+?) (?:to|as) (?P<new>.+)$", re.I)
REMOVE_NODE = re.compile(_L + r"(?:remove|delete|take out) (?:the )?(?:box|step|node) (?P<name>.+)$", re.I)
SAVE_PIC = re.compile(_L + r"save (?:the |this |that )?(?:diagram|chart|flow ?chart|drawing|marks)(?: as (?:a |an )?(?:picture|image|png|photo))?$|^save (?:it|that) as (?:a )?(?:picture|image|png)$", re.I)


# ---------------------------------------------------------------- the marks, kept between requests
def load():
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {"marks": [], "diagram": None}
    except Exception:
        return {"marks": [], "diagram": None}


def save(state):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STORE)


def colour_of(words, default=DEFAULT):
    for w in re.findall(r"[a-z]+", (words or "").lower()):
        if w in COLOURS:
            return list(COLOURS[w])
    return list(default)


def size_of(words):
    s = 1.0
    for w in re.findall(r"[a-z]+", (words or "").lower()):
        s = SIZES.get(w, s)
    return s


def width_of(words):
    w0 = 3.5
    for w in re.findall(r"[a-z]+", (words or "").lower()):
        w0 = WIDTHS.get(w, w0)
    return w0


def spot(where, cursor, screen_rect):
    """A named place on the screen ("here", "in the middle", "top left") as a point, or None when it names a thing."""
    l, t, r, b = screen_rect; w = (where or "here").lower().strip()
    if w in ("here", "there", "right here", ""):
        return cursor
    if re.search(r"middle|cent(?:er|re)", w):
        return ((l + r) // 2, (t + b) // 2)
    x = (l + r) // 2; y = (t + b) // 2
    if "left" in w: x = l + (r - l) // 6
    if "right" in w: x = r - (r - l) // 6
    if "top" in w: y = t + (b - t) // 6
    if "bottom" in w: y = b - (b - t) // 6
    return (x, y)


def shape_mark(kind, at, size, colour, width, rect=None):
    """One mark in screen pixels. at: (x, y) centre; rect: a target's box to go around."""
    k = {"ring": "circle", "square": "box", "rectangle": "box", "checkmark": "check", "check mark": "check", "tick": "check", "cross": "x", "ex": "x"}.get(kind, kind)
    base = 90 * size
    if rect:
        l, t, r, b = rect; pad = 14 + 6 * size
        if k == "circle":                                                   # an oval round a wide thing, a circle round a squarish one
            return {"kind": "circle", "x": (l + r) / 2, "y": (t + b) / 2, "r": (r - l) / 2 * 1.12 + pad, "ry": (b - t) / 2 * 1.35 + pad, "color": colour, "width": width}
        if k == "box":
            return {"kind": "box", "rect": [l - pad, t - pad, r + pad, b + pad], "color": colour, "width": width}
        at = ((l + r) / 2, (t + b) / 2)
    x, y = at
    if k == "circle":
        return {"kind": "circle", "x": x, "y": y, "r": base * 0.6, "color": colour, "width": width}
    if k == "box":
        return {"kind": "box", "rect": [x - base * 0.8, y - base * 0.55, x + base * 0.8, y + base * 0.55], "color": colour, "width": width}
    if k == "arrow":
        return {"kind": "arrow", "from": [x - base * 1.6, y + base * 1.1], "to": [x, y], "color": colour, "width": width}
    if k == "line":
        return {"kind": "line", "from": [x - base, y], "to": [x + base, y], "color": colour, "width": width}
    if k in ("star", "check", "x"):
        return {"kind": k, "x": x, "y": y, "r": base * 0.6, "color": colour, "width": width}
    return {"kind": "circle", "x": x, "y": y, "r": base * 0.6, "color": colour, "width": width}


def point_marks(verb, rect, colour):
    """Marks that point something out: circle, box, highlight, underline, or an arrow aimed at it (with a pulse)."""
    v = verb.lower(); l, t, r, b = rect
    if v in ("circle", "ring", "draw a circle around", "put a circle around"):
        return [shape_mark("circle", None, 1.0, colour, 3.5, rect)]
    if v in ("box", "draw a box around", "put a box around", "mark"):
        return [shape_mark("box", None, 1.0, colour, 3.5, rect)]
    if v == "highlight":
        return [{"kind": "highlight", "rect": [l - 4, t - 3, r + 4, b + 3], "color": colour if colour != list(DEFAULT) else list(COLOURS["yellow"])}]
    if v == "underline":
        return [{"kind": "line", "from": [l, b + 5], "to": [r, b + 5], "color": colour if colour != list(DEFAULT) else list(COLOURS["red"]), "width": 4}]
    # point at: an arrow coming up from below to the target's lower edge (near its start when it is wide), a small pulse there
    tx = l + min((r - l) / 2, 90); tip = (tx, b + 4)
    tail = (tip[0] + 150, tip[1] + 150)
    return [{"kind": "arrow", "from": list(tail), "to": list(tip), "color": colour, "width": 4},
            {"kind": "pulse", "x": tx, "y": (t + b) / 2, "r": min(60, max(24, (b - t) * 0.75)), "color": colour}]


def nudge(mark, dx, dy):
    m = dict(mark)
    for key in ("from", "to"):
        if key in m: m[key] = [m[key][0] + dx, m[key][1] + dy]
    if "rect" in m: m["rect"] = [m["rect"][0] + dx, m["rect"][1] + dy, m["rect"][2] + dx, m["rect"][3] + dy]
    if "x" in m: m["x"] += dx; m["y"] += dy
    return m


def scale(mark, f):
    m = dict(mark)
    if "r" in m: m["r"] = m["r"] * f
    if "rect" in m:
        l, t, r, b = m["rect"]; cx, cy = (l + r) / 2, (t + b) / 2
        m["rect"] = [cx - (cx - l) * f, cy - (cy - t) * f, cx + (r - cx) * f, cy + (b - cy) * f]
    if "from" in m and "to" in m:
        tx, ty = m["to"]; fx, fy = m["from"]; m["from"] = [tx + (fx - tx) * f, ty + (fy - ty) * f]
    return m


# ---------------------------------------------------------------- diagrams
def parse_diagram(body):
    """'idea, then sketch, then print' / 'A to B to C' / 'Start, then a decision, yes goes to Ship, no goes to Fix'
    -> {"nodes": [{"id", "label", "shape"}], "edges": [{"a", "b", "label"}]}."""
    body = body.strip(" .")
    branch = re.findall(r"\b(yes|no|true|false|ok|fail(?:s)?|pass(?:es)?)\s+(?:goes|go|leads|leads to|->|then)?\s*(?:to\s+)?([\w ][\w '-]*?)(?=,|;|$|\s+(?:and\s+)?(?:yes|no|true|false|ok|fails?|pass(?:es)?)\b)", body, re.I)
    main = re.split(r"\s*,?\s*\b(?:yes|no|true|false|ok|fails?|pass(?:es)?)\s+(?:goes|go|leads)\b", body, flags=re.I)[0]
    parts = [x for x in re.split(r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\s+then\s+|\s+to\s+|\s*->\s*|\s*>\s*|;\s*|\s+and then\s+|\s+next\s+)\s*", main, flags=re.I) if x and x.strip(" ,.")]
    nodes, edges = [], []
    def add(label):
        lab = re.sub(r"^(?:a|an|the|then|and)\s+", "", label.strip(" ,."), flags=re.I)
        shape = "diamond" if re.search(r"\b(?:decision|decide|choice|choose|check|question|\?)", lab, re.I) else "round"
        if re.fullmatch(r"(?:a )?decision|choice|question", lab, re.I): lab = "Decision?"
        lab = lab[:1].upper() + lab[1:]
        nid = f"n{len(nodes)}"; nodes.append({"id": nid, "label": lab[:40], "shape": shape}); return nid
    prev = None
    for p in parts:
        nid = add(p)
        if prev: edges.append({"a": prev, "b": nid, "label": ""})
        prev = nid
    dec = next((n for n in reversed(nodes) if n["shape"] == "diamond"), None)
    for word, target in branch:
        tid = next((n["id"] for n in nodes if n["label"].lower() == target.strip().lower()), None) or add(target)
        src = dec["id"] if dec else prev
        if src and src != tid: edges.append({"a": src, "b": tid, "label": word.capitalize()})
    return {"nodes": nodes, "edges": edges}


def layout(dg, screen_rect):
    """Places for the boxes: left to right for up to 4 in the main line, top to bottom for more. A decision's second
    branch goes below (or beside) the main line. Screen pixels."""
    l, t, r, b = screen_rect; W, H = r - l, b - t
    nodes = dg["nodes"]; edges = dg["edges"]
    if not nodes:
        return {}
    outs = {}
    for e in edges: outs.setdefault(e["a"], []).append(e)
    # the main line: from the first node, follow the first way out each time
    main, seen = [], set(); cur = nodes[0]["id"]
    while cur and cur not in seen:
        main.append(cur); seen.add(cur)
        nxt = [e["b"] for e in outs.get(cur, []) if e["b"] not in seen]
        cur = nxt[0] if nxt else None
    side = [n["id"] for n in nodes if n["id"] not in seen]
    vertical = len(main) > 4
    bw, bh = (min(360, W * 0.17), min(120, H * 0.09))
    gap = (H * 0.72 - bh * len(main)) / max(1, len(main) - 1) if vertical else (W * 0.78 - bw * len(main)) / max(1, len(main) - 1)
    gap = max(40, min(gap, 140 if vertical else 200))
    total = (bh if vertical else bw) * len(main) + gap * (len(main) - 1)
    pos = {}
    for i, nid in enumerate(main):
        if vertical:
            x0 = l + W * 0.38 - bw / 2; y0 = t + (H - total) / 2 + i * (bh + gap)
        else:
            x0 = l + (W - total) / 2 + i * (bw + gap); y0 = t + H * 0.40 - bh / 2
        pos[nid] = [x0, y0, x0 + bw, y0 + bh]
    for j, nid in enumerate(side):
        src = next((e["a"] for e in edges if e["b"] == nid and e["a"] in pos), main[-1])
        sx0, sy0, sx1, sy1 = pos[src]
        if vertical:
            pos[nid] = [sx1 + gap + 40, sy0 + j * (bh + 20), sx1 + gap + 40 + bw, sy0 + j * (bh + 20) + bh]
        else:
            pos[nid] = [sx0, sy1 + gap * 0.8 + j * (bh + 20), sx1, sy1 + gap * 0.8 + j * (bh + 20) + bh]
    return pos


def diagram_marks(dg, screen_rect, colour=DEFAULT):
    pos = layout(dg, screen_rect); out = []
    for e in dg["edges"]:
        if e["a"] in pos and e["b"] in pos:
            a, b = pos[e["a"]], pos[e["b"]]
            ac, bc = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2), ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            shapes = {n["id"]: n["shape"] for n in dg["nodes"]}
            def edge_pt(box, toward, diamond):
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2; dx, dy = toward[0] - cx, toward[1] - cy
                hw, hh = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
                if diamond:                                                  # the diamond's own outline (it reaches past the box)
                    hw, hh = hw + 14, hh + 12; s = 1.0 / ((abs(dx) / hw if hw else 0) + (abs(dy) / hh if hh else 0) or 1)
                else:
                    s = min(hw / abs(dx) if dx else 9e9, hh / abs(dy) if dy else 9e9)
                return [cx + dx * s, cy + dy * s]
            f0, t0 = edge_pt(a, bc, shapes.get(e["a"]) == "diamond"), edge_pt(b, ac, shapes.get(e["b"]) == "diamond")
            L = math.hypot(t0[0] - f0[0], t0[1] - f0[1]) or 1; ux, uy = (t0[0] - f0[0]) / L, (t0[1] - f0[1]) / L
            gap = 7 if shapes.get(e["b"]) != "diamond" else 4                       # the head (and its dark edge) stops on the outline, not in it
            out.append({"kind": "arrow", "from": [f0[0] + ux * 3, f0[1] + uy * 3], "to": [t0[0] - ux * gap, t0[1] - uy * gap],
                        "color": list(colour), "width": 3, "text": e.get("label", ""), "edge": True})
    for n in dg["nodes"]:
        if n["id"] in pos:
            out.append({"kind": "node", "rect": pos[n["id"]], "text": n["label"], "shape": n["shape"], "color": list(colour), "id": n["id"]})
    return out


def find_node(dg, said):
    s = said.strip(" .'\"").lower(); s = re.sub(r"^(?:the )?(?:box |step |node )?", "", s)
    return next((n for n in dg["nodes"] if n["label"].lower() == s), None) or next((n for n in dg["nodes"] if s and s in n["label"].lower()), None)


def add_node(dg, label, rel, ref):
    r = find_node(dg, ref)
    if not r:
        return False
    nid = f"n{max([int(n['id'][1:]) for n in dg['nodes']] + [0]) + 1}"
    dg["nodes"].append({"id": nid, "label": label.strip(" .")[:1].upper() + label.strip(" .")[1:40], "shape": "round"})
    if rel == "after":
        for e in dg["edges"]:
            if e["a"] == r["id"]: e["a"] = nid
        dg["edges"].append({"a": r["id"], "b": nid, "label": ""})
    else:
        for e in dg["edges"]:
            if e["b"] == r["id"]: e["b"] = nid
        dg["edges"].append({"a": nid, "b": r["id"], "label": ""})
    # keep the node list in walking order so the layout reads naturally
    return True


def remove_node(dg, name):
    n = find_node(dg, name)
    if not n:
        return False
    ins = [e["a"] for e in dg["edges"] if e["b"] == n["id"]]; outs = [e["b"] for e in dg["edges"] if e["a"] == n["id"]]
    dg["edges"] = [e for e in dg["edges"] if n["id"] not in (e["a"], e["b"])] + [{"a": a, "b": b, "label": ""} for a in ins[:1] for b in outs[:1]]
    dg["nodes"] = [x for x in dg["nodes"] if x is not n]
    return True


def save_png(marks, path, screen_rect):
    """The diagram (or all the marks) drawn on a white card, cropped to what is drawn, as a PNG."""
    from PIL import Image, ImageDraw, ImageFont
    xs, ys = [], []
    for m in marks:
        if "rect" in m: xs += [m["rect"][0], m["rect"][2]]; ys += [m["rect"][1], m["rect"][3]]
        for k in ("from", "to"):
            if k in m: xs.append(m[k][0]); ys.append(m[k][1])
        if "x" in m: xs += [m["x"] - m.get("r", 20), m["x"] + m.get("r", 20)]; ys += [m["y"] - m.get("r", 20), m["y"] + m.get("r", 20)]
    if not xs:
        return False
    pad = 60; ox, oy = min(xs) - pad, min(ys) - pad; W, H = int(max(xs) - ox + pad), int(max(ys) - oy + pad)
    img = Image.new("RGB", (max(200, W), max(120, H)), "white"); d = ImageDraw.Draw(img)
    font_path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf")
    def font(sz):
        try: return ImageFont.truetype(font_path, sz)
        except Exception: return ImageFont.load_default()
    ink = (15, 23, 42); P = lambda x, y: (x - ox, y - oy)
    for m in marks:
        c = tuple(m.get("color", DEFAULT)); c = tuple(int(v * 0.75) for v in c)           # a little darker on white
        k = m["kind"]
        if k in ("arrow", "line"):
            a, b = P(*m["from"]), P(*m["to"]); d.line([a, b], fill=c, width=int(m.get("width", 3)))
            if k == "arrow":
                ang = math.atan2(b[1] - a[1], b[0] - a[0]); L = 20
                d.polygon([b, (b[0] - L * math.cos(ang - 0.45), b[1] - L * math.sin(ang - 0.45)), (b[0] - L * math.cos(ang + 0.45), b[1] - L * math.sin(ang + 0.45))], fill=c)
            if m.get("text"):
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2; f = font(20); tw = d.textlength(m["text"], font=f)
                d.rounded_rectangle([mx - tw / 2 - 8, my - 16, mx + tw / 2 + 8, my + 14], 10, fill="white", outline=c); d.text((mx - tw / 2, my - 14), m["text"], fill=ink, font=f)
    for m in marks:
        c = tuple(int(v * 0.75) for v in m.get("color", DEFAULT)); k = m["kind"]
        if k == "node":
            l, t, r, b = m["rect"]; l, t = P(l, t); r, b = P(r, b)
            if m.get("shape") == "diamond":
                cx, cy = (l + r) / 2, (t + b) / 2; d.polygon([(cx, t - 10), (r + 10, cy), (cx, b + 10), (l - 10, cy)], fill=(240, 249, 255), outline=c, width=3)
            else:
                d.rounded_rectangle([l, t, r, b], 18, fill=(240, 249, 255), outline=c, width=3)
            sz = 30
            while sz > 12:
                f = font(sz); lines = _wrap(d, m["text"], f, (r - l) - 28)
                if len(lines) * (sz + 4) <= (b - t) - 14 and all(d.textlength(x, font=f) <= (r - l) - 28 for x in lines): break
                sz -= 2
            f = font(sz); lines = _wrap(d, m["text"], f, (r - l) - 28); y0 = (t + b) / 2 - len(lines) * (sz + 4) / 2
            for i, line in enumerate(lines):
                tw = d.textlength(line, font=f); d.text(((l + r) / 2 - tw / 2, y0 + i * (sz + 4)), line, fill=ink, font=f)
        elif k == "box":
            l, t, r, b = m["rect"]; d.rounded_rectangle([*P(l, t), *P(r, b)], 10, outline=c, width=int(m.get("width", 3)))
        elif k in ("circle", "pulse"):
            x, y = P(m["x"], m["y"]); rr = m["r"]; d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=c, width=int(m.get("width", 3)))
        elif k in ("text", "caption", "label"):
            x, y = P(m["x"], m["y"]); f = font(26); d.text((x, y), m.get("text", ""), fill=ink, font=f)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return True


def _wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in str(text).split():
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines or [""]

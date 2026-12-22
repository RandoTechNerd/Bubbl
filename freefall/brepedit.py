"""Changing a BREPcode model by voice, in the bubble. Sizes, holes, a base, looks, turning and undo need no AI: a model's
code starts with its sizes, one `const name = value;  // [min:max] what it is` a line, and changing one is changing that
number and building again. Anything else ("add a handle") is written by whichever AI is connected, from the code as it is.

Every build has a time limit and stops when the person says stop; a change that does not build leaves the model as it was.
"""
import math
import os
import re

import brepshelf as shelf
import brepshine as shine

# ------------------------------------------------------------------ the sizes in the code
_DIAL = re.compile(r"^(?P<a>[ \t]*(?:const|let|var)[ \t]+)(?P<name>[A-Za-z_$][\w$]*)(?P<b>[ \t]*=[ \t]*)(?P<v>-?\d+(?:\.\d+)?)(?P<c>[ \t]*;?[ \t]*//[ \t]*)(?P<note>[^\n]*)$", re.M)
_GROW = {"tall": ("tall", "height", "high"), "high": ("tall", "height", "high"), "low": ("tall", "height", "high"), "short": ("tall", "height", "high", "length", "long"), "wide": ("wide", "width", "across", "diameter"), "narrow": ("wide", "width", "across", "diameter"), "slim": ("wide", "width", "thick"),
         "long": ("long", "length", "reach", "sticks out"), "deep": ("deep", "depth", "front to back"), "shallow": ("deep", "depth"), "thick": ("thick", "thickness", "wall"), "thin": ("thick", "thickness", "wall"), "steep": ("angle", "lean", "tilt"), "strong": ("thick", "thickness", "wall")}
_LESS = {"low", "short", "narrow", "slim", "shallow", "thin", "small"}
_AXIS = {"tall": 2, "high": 2, "low": 2, "short": 2, "wide": 0, "narrow": 0, "long": 1, "deep": 1, "shallow": 1}
_STEM = {"taller": "tall", "higher": "high", "lower": "low", "shorter": "short", "wider": "wide", "narrower": "narrow", "slimmer": "slim", "longer": "long", "deeper": "deep", "shallower": "shallow", "thicker": "thick", "thinner": "thin", "steeper": "steep", "stronger": "strong", "sturdier": "strong", "bigger": "big", "larger": "big", "smaller": "small",
         "height": "tall", "width": "wide", "length": "long", "depth": "deep", "thickness": "thick", "tall": "tall", "high": "high", "wide": "wide", "long": "long", "deep": "deep", "thick": "thick", "across": "wide", "diameter": "wide", "size": "big", "big": "big"}
NUMBERS = {"half": 0.5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "a hundred": 100, "one hundred": 100}


def dials(code, known=()):
    """The sizes a model's code offers: [{"name", "value", "min", "max", "note", "say", "more", "less"}]. known: what the catalogue says of them."""
    extra = {d.get("name"): d for d in known if isinstance(d, dict)}; out = []
    for m in _DIAL.finditer(code):
        note = m.group("note"); r = re.match(r"\[\s*(-?[\d.]+)\s*:\s*(-?[\d.]+)\s*(?::\s*(-?[\d.]+)\s*)?\]\s*(.*)$", note); k = extra.get(m.group("name"), {})
        try: lo, hi = (float(r.group(1)), float(r.group(3) or r.group(2))) if r else (None, None)
        except ValueError: lo = hi = None
        out.append({"name": m.group("name"), "value": float(m.group("v")), "min": lo, "max": hi, "note": (r.group(4) if r else note).strip(), "say": k.get("say") or [], "more": k.get("more") or [], "less": k.get("less") or [], "ranged": bool(r)})
    return out


def _spoken(s): return re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(s)).lower())


def pick(words, code, known=()):
    """The size a person means by "width", "back", "hook thickness": its dial, or None."""
    want = [w for w in _spoken(words) if w not in ("the", "its", "my", "a", "of", "it", "size", "value", "that", "this", "part")]; best = (0.0, None)
    if not want: return None
    for d in dials(code, known):
        own, note = _spoken(d["name"]), _spoken(d["note"]); hay = set(own + note + [w for s in d["say"] + d["more"] + d["less"] for w in _spoken(s)]); score = 0.0
        for w in want:
            alike = {w} | {x for x in _GROW.get(_STEM.get(w, w), ())}
            score += 1.0 if w in hay else 0.85 if alike & hay else 0.5 if any(len(w) > 3 and len(h) > 3 and (h.startswith(w) or w.startswith(h)) for h in hay) else 0.0
        score /= len(want); score += 0.1 * (own == want or "".join(want) == d["name"].lower()) + 0.03 * bool(set(want) & set(d["more"] + d["less"])) + 0.02 * (want[0] in own + note[:3]) + 0.005 * d["ranged"]
        if score > best[0] + 1e-9: best = (score, d)
    return best[1] if best[0] >= 0.7 else None


def set_dial(code, name, value):
    """The code with that size changed, wherever its line is; None when there is no such line."""
    n = [0]
    def put(m):
        if m.group("name") != name or n[0]: return m.group(0)
        n[0] = 1; return f"{m.group('a')}{name}{m.group('b')}{value:g}{m.group('c')}{m.group('note')}"
    out = _DIAL.sub(put, code); return out if n[0] else None


def wrap(code, use):
    """The model as it is, with something done to it: use says what, with {it} for the model so far."""
    n = 1 + max([0] + [int(x) for x in re.findall(r"\bbubblPart(\d+)\b", code)]); body = code if re.search(r"\breturn\b", code) else f"return (\n{code.strip().rstrip(';')}\n);"
    return f"const bubblPart{n} = (() => {{\n{body.rstrip()}\n}})();\nreturn {use.replace('{it}', f'bubblPart{n}')};\n"


# ------------------------------------------------------------------ what was said
_N = r"(?P<n>\d+(?:\.\d+)?|half|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|(?:a|one) hundred)"
_U = r"(?: ?(?P<u>mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|inch(?:es)?|in|%|per ?cent|degrees?|times|x))?"
_IT = r"(?:it|that|this|the (?:whole )?(?:model|thing|part))"
OUR_BY = re.compile(r"^(?:make|get|turn|can you make) (?P<who>.+?) (?:(?P<how>a (?:little|tiny|wee)(?: bit)?|a bit|a touch|slightly|much|a lot|way|even|just) )?(?:" + _N + _U + r" )?(?P<dir>taller|higher|lower|shorter|wider|narrower|slimmer|longer|deeper|shallower|thicker|thinner|steeper|stronger|sturdier|bigger|larger|smaller)(?: by " + _N.replace("?P<n>", "?P<n2>") + _U.replace("?P<u>", "?P<u2>") + r")?$", re.I)
OUR_TO = re.compile(r"^(?:make|get|set|change|put|turn) (?P<who>.+?) (?:(?:to|at|be) )?(?:exactly )?" + _N + _U + r"(?: (?P<dim>tall|high|wide|long|deep|thick|across|in diameter))?$", re.I)
OUR_TIMES = re.compile(r"^(?:(?:make|scale|size) " + _IT + r" )?(?:(?P<k>twice|double|three times|triple|half|quadruple) (?:as (?P<dim>big|large|tall|high|wide|long|deep|thick)|the (?P<dim2>size|height|width|length|depth|thickness))|(?P<dir>up|down)? ?(?:by |to )?" + _N + r" ?(?P<u>%|per ?cent|times|x)(?: (?:bigger|as big|the size))?)$|^(?P<kk>double|triple|halve) (?:its|the|it'?s) (?P<dim3>size|height|width|length|depth|thickness)$", re.I)
OUR_HOLE = re.compile(r"^(?:add|put|cut|drill|make|punch|give " + _IT + r")(?: me)? (?:an? |the |another )?(?:" + _N + _U + r"(?: wide| diameter)? )?(?:(?P<sz>small|big|large|tiny) )?hole(?: (?:of|that is|that'?s) " + _N.replace("?P<n>", "?P<n2>") + _U.replace("?P<u>", "?P<u2>") + r"(?: wide| across)?)?(?: (?:in|into|through|down|at|on)(?: the)?(?: (?:middle|center|centre))?(?: of)?(?: (?:it|the))?(?: (?P<side>top|front|back|side|left|right|model|bottom|middle|center|centre))?)?$", re.I)
OUR_BASE = re.compile(r"^(?:add|put|give " + _IT + r")(?: (?:it )?(?:on|onto))? (?:an? )?(?P<k>flat |round |square |wide |thick )?(?:base|stand|foot|base ?plate)(?: (?:to|under|underneath|on) " + _IT + r")?$", re.I)
OUR_UNDO = re.compile(r"^(?:undo(?: (?:that|it|the (?:last )?change|the last one))?(?: (?:to|on) the model)?|(?:change it|put it|take it) back(?: (?:to )?(?:how|the way) it was)?|go back (?:(?:to )?(?:how|the way) it was|one(?: step)?|a step)|revert(?: it| that)?|that was better before|(?:the )?(?:previous|last) version)$", re.I)
OUR_ORIGINAL = re.compile(r"^(?:go back to|show(?: me)?|back to|restore|start over (?:with|from)|reset(?: it)? to) (?:the )?(?:original|first version|very beginning|start)$|^(?:undo (?:everything|all(?: of it)?))$", re.I)
OUR_RENAME = re.compile(r"^(?:call|name|rename|save)(?: " + _IT + r")?(?: (?:as|to))? (?:the |my )?(?P<t>[\w' -]{2,50})$", re.I)
OUR_CLOSE = re.compile(r"^(?:close|hide|clear|dismiss|put away|get rid of|take away|that'?s enough of|i'?m done with)(?: " + _IT + r"| the (?:bubble|preview|shape))?(?: away| down)?$", re.I)
OUR_LAB = re.compile(r"^(?:open|show(?: me)?|bring up|pull up|go to|give me)(?: the)? (?:shine|material|materials|shine and materials|look|looks)(?: ?(?:lab|panel|menu|settings|options|picker))?$|^(?:what|which) (?:materials|looks|finishes|shines)(?: (?:are there|do you have|can (?:i|you|it) (?:use|have|do|be)))?$|^(?:the )?(?:shine|materials?) lab$", re.I)
OUR_LAB_OFF = re.compile(r"^(?:close|hide|put away)(?: the)? (?:shine|materials?|looks?)(?: ?(?:lab|panel|menu|picker))?$", re.I)
OUR_ASK_SIZE = re.compile(r"^(?:how (?:big|tall|wide|long|deep|large)(?: is (?:it|that|this|the model))?|what(?: size is (?:it|that|this|the model)|(?:'s| is| are) (?:its|the) (?:size|sizes|dimensions)))$", re.I)
OUR_ASK_DIALS = re.compile(r"^(?:what (?:can i (?:change|adjust|edit)|sizes can i change|are (?:its|the) (?:parameters|sliders|settings|sizes)))(?: (?:on|about|in) (?:it|this|that|the model))?$", re.I)
# A change only an AI can write. Words that are only ever about a thing being made stand alone; everyday ones ("move", "take",
# "write") need to say it is the model, because people go on using the computer while one is up. And never these: other things to add to or change.
_CAD = re.compile(r"^(?:cut|drill|round|chamfer|bevel|fillet|hollow|engrave|emboss|carve|attach|extend|thicken|taper|mirror|add)\b", re.I)
_EVERYDAY = re.compile(r"^(?:put|remove|delete|take|smooth|write|connect|stretch|bend|move|shift|make|change|give|turn|replace|split|join|fill|twist|set|get rid of|lose)\b", re.I)
_PART = re.compile(r"\b(?:it|its|that|model|part|holes?|walls?|base|handle|edges?|corners?|sides?|top|bottom|lip|slots?|hooks?|legs?|arms?|back|front|rim|lid|ribs?|tip|plate|shelf|tray|ring|peg|foot|feet|neck|body)\b", re.I)
_NEW = re.compile(r"^(?:make|build|design|create|model|give|show|get)(?: me| us)? (?:an? |another |some |one more |\w+ more )", re.I)
_ELSE = re.compile(r"\b(?:text|font|window|tab|page|e?mails?|folder|files?|volume|brightness|timer|alarm|reminder|notes?|pictures?|photos?|slides?|cells?|rows?|columns?|calendar|events?|meetings?|contacts?|song|music|video|screenshot|messages?|reply|links?|website|paragraph|sentence|words?|list|comments?|cart|app|browser|chrome|mouse|"
                   r"cursor|screen|desktop|download|wallpaper|password|theme|voice|microphone|speed|temperature|directions|weather|bookmark|playlist|document|doc|spreadsheet|formula|bubbl|yourself|task)\b", re.I)


def needs_ai(p):
    """Is this a change to the model on screen that only an AI could write?"""
    if _ELSE.search(p) or (_NEW.match(p) and not re.search(r"\b(?:in|on|to|through|into|onto|from|under|across|along) (?:it|its|the|each|both|every)\b", p, re.I)): return False
    return bool(_CAD.match(p) or (_EVERYDAY.match(p) and _PART.search(p)))


_SAY_TURN = r"(?:turn|rotate|spin|swing|flip|tip|tilt|roll|twist)"
OUR_TURN = re.compile(r"^" + _SAY_TURN + r"(?: " + _IT + r")?(?: (?P<how>a (?:little|bit|little bit|quarter|half)|slightly|a lot|all the way))?(?: (?P<d>left|right|up|down|around|round|over|upside down|forwards?|backwards?|back|clockwise|counter ?clockwise|anti ?clockwise|to the left|to the right|toward me|away))?(?: (?:by )?(?P<n>\d{1,3})(?: ?degrees)?)?(?: (?P<d2>left|right|up|down|to the left|to the right))?(?: (?:a (?:little|bit|little bit|quarter|half)|more|again))?$", re.I)
OUR_VIEW = re.compile(r"^(?:(?:now )?(?:show|let)(?: me)?(?: see)?|look at|view|see|go to|turn (?:it )?to|flip (?:it )?to|from)(?: (?:it|the model))?(?: from)? (?:the |its )?(?P<v>front|back|rear|left|right|top|bottom|underneath|underside|side|other side|corner|above|below|behind)(?: (?:side|view|of it|of the model))?$|^(?P<v2>front|back|left|right|top|bottom|side|corner) view$", re.I)
OUR_SPIN = re.compile(r"^(?:spin(?: it| that| the model)?(?: (?:again|around|by itself))?|(?:keep|start) (?:it )?(?:spinning|turning|rotating)|let it (?:spin|turn)|(?:make|set) it (?:spin|turn|rotate|spinning|turning))$", re.I)
OUR_STILL = re.compile(r"^(?:(?:stop|quit) (?:it )?(?:spinning|turning|rotating|moving)(?: it)?|hold (?:it )?(?:still|there)|(?:keep|make) it still|freeze(?: it)?|stop (?:it )?(?:right )?there|stay)$", re.I)
OUR_ZOOM = re.compile(r"^(?:(?:(?:zoom|move|go|get|bring it|come|pull it) ?(?P<z>in|out|closer|nearer)|(?:zoom|move it|pull) (?P<z4>back))(?: (?:a (?:little|bit|lot)(?: bit)?|more|closer|on (?:it|that|the model)|to (?:it|the model)))*|(?P<z2>closer|further away|farther away|further out)|(?:make it )?(?P<z3>fill the (?:bubble|screen)|fit(?: it)?(?: (?:in|to) the bubble)?|reset (?:the )?(?:view|zoom)))$", re.I)

# About the shelf: these work whether or not a model is showing
OUR_LIST = re.compile(r"^(?:(?:show|list|tell)(?: me)?|what are|open|see|bring up)(?: all)?(?: of)? (?:my|the|our|your)(?: saved| old| recent| 3d| brepcode)* models(?: (?:you(?:'ve| have)? made|i(?:'ve| have)? made|we(?:'ve| have)? made|so far))?$|^(?:what|which)(?: 3d| brepcode)? models (?:have|did) (?:you|we|i) (?:made?|make|built?|build|saved?)(?: (?:so far|today|yesterday|for me))?$|^model (?:shelf|history|library)$", re.I)
OUR_RECALL = re.compile(r"^(?:(?:bring|pull|get|put|call)(?: me)?(?: (?P<w1>.+?))? (?:back(?: up)?|up again|again|back on(?: the)? screen)|(?:bring|pull|get|call) (?:back(?: up)?|up)(?: again)? (?P<w2>.+?)(?: again)?|(?:show|open|load|reopen|find|see|go back to|let me see|let'?s (?:see|go back to|work on))(?: me)? (?P<w3>.+?)(?: again)?|(?:where(?:'s| is)) (?P<w4>.+?))$", re.I)
_MINE = re.compile(r"\b(?:my|(?:you|we|i)(?:'ve| have)? (?:just )?(?:made|built|designed|created|did|had|were working on)|(?:last|previous|other|first|same|latest|recent) (?:3d )?models?|from (?:yesterday|today|earlier|before|last week|this morning)|saved|again|back)\b", re.I)
OUR_NTH = re.compile(r"^(?:show|open|pull up|bring up|load)?(?: me)? ?(?:the )?(?:number |model (?:number )?)(?P<n>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)$", re.I)
OUR_FORGET = re.compile(r"^(?:forget|delete|remove|throw away|trash)(?: (?:this|that|the|my))? (?:(?P<w>.+?) )?model$|^(?:forget|delete|throw away|trash) (?:the |my )(?P<w2>.+?) (?:you|we|i) made$", re.I)


def _num(s):
    s = (s or "").lower().strip()
    if not s: return None
    try: return float(s)
    except ValueError: return float(NUMBERS.get(s, 0)) or None


def _mm(n, unit):
    u = (unit or "").lower(); return n * 10 if u.startswith(("cm", "centi")) else n * 25.4 if u.startswith("in") else n


def size_change(said, code, known, size):
    """A spoken size change as new code: {"code", "words"}, {"say"} when it cannot be done as asked, or None when it was not one."""
    p = said.strip(" .?!"); m = OUR_TIMES.match(p)
    if m:
        k = (m.group("k") or m.group("kk") or "").lower(); f = {"twice": 2, "double": 2, "three times": 3, "triple": 3, "half": 0.5, "halve": 0.5, "quadruple": 4}.get(k); dim = m.group("dim") or m.group("dim2") or m.group("dim3") or "size"
        if f is None:
            n = _num(m.group("n")); pc = not re.match(r"times|x", m.group("u") or "", re.I)
            if not n: return None
            f = n / 100 if pc else n
            if pc and (re.search(r"bigger", p, re.I) or (m.group("dir") or "").lower() == "up") and " to " not in p: f = 1 + n / 100
            if pc and (m.group("dir") or "").lower() == "down" and " to " not in p: f = 1 - n / 100
        return _resize(code, known, size, _STEM.get(dim.lower(), "big"), factor=f)
    m = OUR_BY.match(p)
    if m:
        stem = _STEM[m.group("dir").lower()]; n = _num(m.group("n") or m.group("n2")); u = (m.group("u") or m.group("u2") or "").lower(); how = (m.group("how") or "").lower(); less = stem in _LESS
        who = re.sub(r"^(?:the|its|my) ", "", m.group("who").strip(), flags=re.I); whole = bool(re.fullmatch(_IT + r"|model|thing|whole thing|everything", who, re.I))
        step = 0.1 if re.search(r"little|bit|touch|slight", how) else 0.5 if how in ("much", "a lot", "way") else 0.2; f = 1 - step if less else 1 + step; add = None
        if n and re.match(r"%|per ?cent", u): f = 1 - n / 100 if less else 1 + n / 100
        elif n and u in ("times", "x"): f = 1 / n if less else n
        elif n: add = -_mm(n, u) if less else _mm(n, u)
        return _resize(code, known, size, stem, factor=f, add=add, who=None if whole else who)
    m = OUR_TO.match(p)
    if m:
        n = _num(m.group("n")); u = (m.group("u") or "").lower(); who = re.sub(r"^(?:the|its|my) ", "", m.group("who").strip(), flags=re.I); dim = (m.group("dim") or "").lower().replace("in diameter", "wide")
        if n is None: return None
        whole = bool(re.fullmatch(_IT + r"|model|thing|whole thing", who, re.I))
        if whole and not dim: return None
        if re.match(r"%|per ?cent|times|x$", u): return _resize(code, known, size, _STEM.get(dim or who.split()[-1].lower(), "big"), factor=n / 100 if not u.startswith(("t", "x")) else n, who=None if whole else who)
        return _resize(code, known, size, _STEM.get(dim, _STEM.get(who.split()[-1].lower(), "")), to=n if u.startswith("deg") else _mm(n, u), who=None if whole else who, named=dim)
    return None


def _resize(code, known, size, stem, factor=None, add=None, to=None, who=None, named=""):
    if who is None and stem in ("big", "small", ""):              # the whole thing
        f = factor if factor else None
        if add is not None and size: f = (max(size) + add) / max(size)
        if not f or not 0.02 <= f <= 50: return {"say": "That's too far. Try a size between a fiftieth and fifty times what it is."}
        return {"code": wrap(code, f"scale({f:.4g}, {{it}})"), "words": f"{f:.0%} of the size it was"}
    d = pick(f"{who} {stem}" if who and stem not in who else (who or stem), code, known) or (pick(who, code, known) if who else None)
    if d is None and who is None and stem not in ("thick", "thin", "strong", "steep", "slim") and len(size or []) == 3:         # no such size in its code: stretch it that way
        ax = _AXIS.get(stem)
        if ax is None or not size[ax]: return None
        f = factor if to is None and add is None else (to / size[ax] if to is not None else (size[ax] + add) / size[ax])
        if not 0.02 <= f <= 50: return {"say": "That's too far for this one."}
        v = [1, 1, 1]; v[ax] = float(f"{f:.4g}"); return {"code": wrap(code, f"scale([{v[0]:g}, {v[1]:g}, {v[2]:g}], {{it}})"), "words": f"{size[ax] * f:.4g} millimeters {'tall' if ax == 2 else 'wide' if ax == 0 else 'deep'}"}
    if d is None: return None
    grown = math.prod(float(x) for x in re.findall(r"^return scale\((\d[\d.]*), bubblPart", code, re.M))            # made bigger as a whole since: people mean millimeters as it is now
    if to is not None and not named.startswith("deg") and "degree" not in d["note"]: to = to / grown
    if add is not None: add = add / grown
    old = d["value"]; v = to if to is not None else old + add if add is not None else old * factor
    if to is None and add is None and v == old: v = old + (1 if factor > 1 else -1)
    step = 1 if (d["min"] is not None and float(d["min"]).is_integer() and abs(old) >= 20) else 0.1; v = round(v / step) * step if to is None else v; clamp = v
    if d["min"] is not None: clamp = max(d["min"], min(d["max"], v))
    label = re.sub(r",\s*(?:mm|degrees?)\b.*$|\s*\([^)]*\)", "", d["note"]) or " ".join(_spoken(d["name"])); unit = " degrees" if "degree" in d["note"] else "" if not re.search(r"\bmm\b", d["note"]) else " millimeters"
    if abs(clamp - old) < 1e-9: return {"say": f"The {label} is {old * grown:.4g}{unit}, and that's as far as this design goes."}
    new = set_dial(code, d["name"], round(clamp, 3)); return {"code": new, "words": f"{label}, {clamp * (1 if 'degree' in d['note'] else grown):.4g}{unit}" + (", as far as this design goes" if abs(clamp - v) > 0.05 else "")} if new else None


def simple_add(said, code, box):
    """A hole or a base, with no AI: {"code", "words"} or None. box: ((x0, y0, z0), (x1, y1, z1)) of the model."""
    p = said.strip(" .?!"); lo, hi = box; mid = [(a + b) / 2 for a, b in zip(lo, hi)]; ext = [b - a for a, b in zip(lo, hi)]; m = OUR_HOLE.match(p)
    if m:
        n = _num(m.group("n") or m.group("n2")); side = (m.group("side") or "top").lower(); axis = 1 if side in ("front", "back") else 0 if side in ("side", "left", "right") else 2; across = min(ext[i] for i in range(3) if i != axis)
        d = _mm(n, m.group("u") or m.group("u2")) if n else {"small": 3.0, "tiny": 2.0}.get((m.group("sz") or "").lower(), min(across * (0.5 if m.group("sz") else 0.25), 20.0)); d = float(f"{d:.3g}")
        if d <= 0 or d >= across: return {"say": f"A {d:g} millimeter hole is wider than the model there, which is {across:.3g}."}
        cut = f"translate([0, 0, {-ext[axis] / 2 - 1:.4g}], cylinder({{ r: {d / 2:.4g}, h: {ext[axis] + 2:.4g} }}))"; turn = {2: cut, 1: f"rotate([90, 0, 0], {cut})", 0: f"rotate([0, 90, 0], {cut})"}[axis]
        return {"code": wrap(code, f"difference({{it}}, translate([{mid[0]:.4g}, {mid[1]:.4g}, {mid[2]:.4g}], {turn}))"), "words": f"a {d:g} millimeter hole through the {'middle' if axis == 2 else 'front' if axis == 1 else 'side'}"}
    m = OUR_BASE.match(p)
    if m:
        t = max(2.0, min(6.0, max(ext) * 0.04)) * (2 if (m.group("k") or "").startswith("thick") else 1); pad = max(4.0, max(ext[:2]) * 0.12); t, pad = float(f"{t:.2g}"), float(f"{pad:.3g}")
        plate = (f"translate([{mid[0]:.4g}, {mid[1]:.4g}, {lo[2] - t:.4g}], cylinder({{ r: {math.hypot(ext[0], ext[1]) / 2 + pad / 2:.4g}, h: {t + 0.02:.4g} }}))" if (m.group("k") or "").startswith("round") else
                 f"translate([{lo[0] - pad:.4g}, {lo[1] - pad:.4g}, {lo[2] - t:.4g}], cube([{ext[0] + 2 * pad:.4g}, {ext[1] + 2 * pad:.4g}, {t + 0.02:.4g}]))")
        return {"code": wrap(code, f"translate([0, 0, {t:.4g}], union({{it}}, {plate}))"), "words": f"a base, {t:g} millimeters thick"}
    return None


def turn_said(p):
    """Turning and zooming, as the message the lens wants: {"yaw", "pitch", "view", "zoom", "spin"}, or None."""
    m = OUR_VIEW.match(p)
    if m:
        v = (m.group("v") or m.group("v2")).lower(); return {"view": {"rear": "back", "behind": "back", "underneath": "bottom", "underside": "bottom", "below": "bottom", "above": "top", "side": "right"}.get(v, v)} if v != "other side" else {"yaw": 180}
    if OUR_SPIN.match(p): return {"spin": True}
    if OUR_STILL.match(p): return {"spin": False}
    m = OUR_ZOOM.match(p)
    if m:
        z = (m.group("z") or m.group("z4") or m.group("z2") or m.group("z3") or "").lower()
        if m.group("z3"): return {"view": "start"}
        k = 1.7 if "lot" in p else 1.15 if re.search(r"little|bit", p) else 1.35; return {"zoom": k if z in ("in", "closer", "nearer") else 1 / k}
    m = OUR_TURN.match(p)
    if m:
        d = (m.group("d") or m.group("d2") or "").lower().replace("to the ", ""); how = m.group(0).lower(); n = float(m.group("n") or 0) or (90.0 if "quarter" in how else 180.0 if "half" in how else 20.0 if re.search(r"a (?:little|bit)|slightly", how) else 0.0)
        if d in ("left", "clockwise"): return {"yaw": -(n or 45.0)}
        if d in ("right", "counterclockwise", "counter clockwise", "anticlockwise", "anti clockwise"): return {"yaw": n or 45.0}
        if d == "up": return {"pitch": -(n or 30.0)}
        if d in ("down", "forward", "forwards", "toward me"): return {"pitch": n or 30.0}
        if d in ("over", "upside down"): return {"pitch": n or 180.0}
        if d in ("around", "round", "back", "backwards", "backward"): return {"yaw": n or 180.0}
        if n: return {"yaw": n}
        if re.match(r"^(?:rotate|turn|spin)(?: (?:it|the model))?$", how): return {"yaw": 45.0} if not how.startswith("spin") else {"spin": True}
    return None

"""Sums of the numbers on screen, without AI (2026-12-20: "add all numbers up or add the numbers in this line and divide by
20 or divide by the number of items").

    parse(plain)            the request: what to do ("sum", "average", "count", "max", "min"), which numbers ("selection",
                            "line", "column", "paragraph", "all"), and what to do after ("/ 20", "/ count", "* 2").
    numbers(text)           the numbers in some text, with what was skipped (dates, times, phone numbers) and why.
    work(request, values)   the answer and the working: "Added 6 numbers: 12 + 4.5 + ... = 87.5; ÷ 20 = 4.375".
    pick(text, caret, scope, selected)
                            which stretch of the text the request means: the selection, the caret's line, its paragraph,
                            the column under the caret in a table of text, or all of it.

No Windows in here, so it can be tested on its own. The screen side is in steer/numbers.py."""
import re

_WORDNUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}
_N = r"(-?\d+(?:[.,]\d+)*|" + "|".join(_WORDNUM) + r")"
_THESE = r"(?:the |all (?:of )?(?:the |these |those )?|these |those |this |my )?(?:numbers?|values?|figures?|amounts?|prices?|costs?|items?|line|row|column|paragraph|selection|them|it|these|those|this)?"
_WHERE = (r"(?:\s+(?:in|on|of|from)\s+(?:the\s+|this\s+|that\s+|my\s+)?(?P<where>line|row|column|col|paragraph|selection|selected text|"
          r"screen|page|document|text|box|note|list|table|here)|\s+(?P<here>here|on screen|selected))?")
_OP = (r"(?P<op>add(?:\s+up)?|sum(?:\s+up)?|total(?:\s+up)?|tally(?:\s+up)?|average|find the average of|count|how many numbers|"
       r"what(?:'s| is) the (?:total|sum|average|mean)(?: of)?|give me the (?:total|sum|average)(?: of)?|what do (?:these|they|the numbers) add up to|"
       r"the (?:biggest|largest|highest|smallest|lowest)(?: number)?(?: of)?)")
_THEN = (r"(?P<then>(?:,?\s*(?:and\s+)?(?:then\s+)?(?:divide(?:d)?|multiply|multiplied|times|plus|minus|add|subtract|take away|over)\s*(?:it\s+|that\s+|the total\s+|the sum\s+|the result\s+)?"
         r"(?:by\s+|to\s+|from\s+)?(?:the number of (?:items|numbers|things|rows|lines|entries|values)|how many there are|the count|" + _N + r"))*)")
REQUEST = re.compile(r"^(?:(?:please|can you|could you|now|okay|ok)\s+)*(?:" + _OP + r")\s*" + _THESE + r"(?:\s+up)?" + _WHERE + r"(?:\s+up)?"
                     + _THEN + r"[\s.!?]*$", re.I)
_SELECTED = re.compile(r"^(?:(?:please|can you|could you)\s+)*(?:add|sum|total|average)(?:\s+up)? (?:the |these )?selected (?:numbers|values|cells|text)" + _THEN + r"[\s.!?]*$", re.I)
_COUNT_ONLY = re.compile(r"^how many numbers (?:are there|is there|are on (?:the )?(?:screen|page|this line)|in this (?:line|paragraph|column))[\s.!?]*$", re.I)


def _val(w):
    w = w.lower().replace(",", "")
    return float(_WORDNUM[w]) if w in _WORDNUM else float(w)


def parse(plain):
    """The request, or None when it isn't one. {"op", "scope", "then": [("/", 20.0) or ("/", "count")...]}"""
    t = re.sub(r"\s+", " ", (plain or "").strip()).rstrip(".!?")
    if _COUNT_ONLY.match(t):
        sc = re.search(r"\b(line|paragraph|column)\b", t, re.I)
        return {"op": "count", "scope": sc.group(1).lower() if sc else "all", "then": []}
    m = _SELECTED.match(t)
    scope = "selection" if m else None
    m = m or REQUEST.match(t)
    if not m:
        return None
    op_said = (m.groupdict().get("op") or "add").lower()
    if not scope:
        # "add the numbers": needs some sign it is about numbers on screen, not "add a page" or "total war"
        if not re.search(r"\b(?:numbers?|values?|figures?|amounts?|prices?|costs?|items?|these|those|them|line|row|column|selected|total|sum|average|mean)\b", t, re.I):
            return None
        w = (m.groupdict().get("where") or m.groupdict().get("here") or "").lower()
        if not w:
            bare = re.search(r"\b(?:this|that|the) (line|row|column|col|paragraph|selection)\b", t, re.I)     # "sum this row"
            w = bare.group(1).lower() if bare else ""
        scope = {"row": "line", "col": "column", "selected text": "selection", "selected": "selection", "here": "all", "on screen": "all",
                 "screen": "all", "page": "all", "document": "all", "text": "all", "box": "all", "note": "all", "list": "all", "table": "all"}.get(w, w or "all")
    op = ("average" if re.search(r"average|mean", op_said) else "count" if op_said.startswith(("count", "how many")) else
          "max" if re.search(r"biggest|largest|highest", op_said) else "min" if re.search(r"smallest|lowest", op_said) else "sum")
    then = []
    for step in re.finditer(r"(divide(?:d)?|multiply|multiplied|times|plus|minus|add|subtract|take away|over)\s*(?:it\s+|that\s+|the total\s+|the sum\s+|the result\s+)?"
                            r"(?:by\s+|to\s+|from\s+)?(the number of (?:items|numbers|things|rows|lines|entries|values)|how many there are|the count|" + _N + r")",
                            m.groupdict().get("then") or "", re.I):
        verb, arg = step.group(1).lower(), step.group(2).lower()
        sym = "/" if verb.startswith(("divide", "over")) else "*" if verb.startswith(("multipl", "times")) else "-" if verb in ("minus", "subtract", "take away") else "+"
        then.append((sym, "count" if not re.match(r"-?\d|" + "|".join(_WORDNUM), arg) else _val(arg)))
    return {"op": op, "scope": scope, "then": then}


# ---- finding the numbers
_SKIPS = [
    ("date", re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|"
                        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?\b|"
                        r"\b\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*(?:,? \d{4})?\b", re.I)),
    ("time", re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.?m\.?)?\b|\b\d{1,2}\s?[ap]\.?m\.?\b", re.I)),
    ("phone number", re.compile(r"(?:\+\d{1,3}[\s.-]?)?\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")),
]
_NUMBER = re.compile(r"(?<![\w.])(?P<neg>-|−|\()?\s?(?P<cur>[$€£¥])?\s?(?P<neg2>-)?(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?P<close>\))?(?P<pct>\s?%)?(?![\w])")


def numbers(text):
    """([values], [(what was skipped, why)]) for some text. Currency signs, thousands separators, decimals, minus signs,
    accounting brackets (12.50) and percents are read; dates, times and phone numbers are left out and listed."""
    text = text or ""
    skipped = []
    for why, rx in _SKIPS:
        def drop(m, why=why):
            skipped.append((m.group(0).strip(), why)); return " " * len(m.group(0))
        text = rx.sub(drop, text)
    vals = []
    for m in _NUMBER.finditer(text):
        v = float(m.group("n").replace(",", ""))
        if (m.group("neg") in ("-", "−")) or m.group("neg2") or (m.group("neg") == "(" and m.group("close")):
            v = -v
        vals.append(v)
    return vals, skipped


def fmt(v):
    if v == int(v) and abs(v) < 1e15:
        return f"{int(v):,}" if abs(v) >= 10000 else str(int(v))
    s = f"{v:,.6f}".rstrip("0").rstrip(".") if abs(v) >= 10000 else f"{v:.6f}".rstrip("0").rstrip(".")
    return s


def work(req, vals, skipped=()):
    """(the answer, the working to show, what to say) or (None, why, why)."""
    if not vals:
        why = "I couldn't find any numbers there" + (f" (I left out {len(skipped)} date, time or phone number{'s' if len(skipped) != 1 else ''})" if skipped else "") + "."
        return None, why, why
    n = len(vals); shown = " + ".join(fmt(v) for v in vals[:8]) + (" + ..." if n > 8 else "")
    if req["op"] == "count":
        v = float(n); line = f"{n} number{'s' if n != 1 else ''}: " + ", ".join(fmt(x) for x in vals[:10]) + (", ..." if n > 10 else "")
    elif req["op"] == "average":
        v = sum(vals) / n; line = f"Average of {n} numbers: ({shown}) ÷ {n} = {fmt(v)}"
    elif req["op"] == "max":
        v = max(vals); line = f"Largest of {n} numbers: {fmt(v)}"
    elif req["op"] == "min":
        v = min(vals); line = f"Smallest of {n} numbers: {fmt(v)}"
    else:
        v = sum(vals); line = f"Added {n} number{'s' if n != 1 else ''}: {shown} = {fmt(v)}"
    for sym, arg in req.get("then") or []:
        a = float(n) if arg == "count" else float(arg)
        if sym == "/":
            if a == 0:
                return None, line + "; can't divide by zero.", "I can't divide by zero."
            v = v / a
        elif sym == "*": v = v * a
        elif sym == "-": v = v - a
        else: v = v + a
        line += f"; {'÷' if sym == '/' else '×' if sym == '*' else sym} {fmt(a)}" + (" (the number of items)" if arg == "count" else "") + f" = {fmt(v)}"
    if skipped:
        line += f". Left out {len(skipped)}: " + ", ".join(f"{s} ({why})" for s, why in skipped[:3]) + ("..." if len(skipped) > 3 else "")
    say = ("There are " + fmt(v) + " numbers." if req["op"] == "count" and not req.get("then") else
           ("The average is " if req["op"] == "average" and not req.get("then") else "That comes to ") + fmt(v) + ".")
    return v, line, say


# ---- which part of the text
def _bounds(text, caret, sep):
    a = text.rfind(sep, 0, caret); b = text.find(sep, caret)
    return (0 if a < 0 else a + len(sep)), (len(text) if b < 0 else b)


def pick(text, caret=None, scope="all", selected=""):
    """The stretch of text the request means, and a few words saying which: ("12 4.5 ...", "the selection")."""
    text = text or ""
    if scope == "selection" or (selected and selected.strip() and scope in ("all", "selection")):
        return (selected or ""), "the selection"
    if caret is None or caret < 0:
        caret = len(text)
    caret = min(caret, len(text))
    if scope == "line":
        a, b = _bounds(text.replace("\r\n", "\n").replace("\r", "\n"), caret, "\n")
        return text.replace("\r\n", "\n").replace("\r", "\n")[a:b], "this line"
    if scope == "paragraph":
        t = text.replace("\r\n", "\n").replace("\r", "\n")
        a = t.rfind("\n\n", 0, caret); a = 0 if a < 0 else a + 2; b = t.find("\n\n", caret)
        return t[a:(len(t) if b < 0 else b)], "this paragraph"
    if scope == "column":
        t = text.replace("\r\n", "\n").replace("\r", "\n")
        a, b = _bounds(t, caret, "\n"); here = t[a:b]; at = caret - a
        split = re.compile(r"\t|\s{2,}|\s*\|\s*")
        cells = [(m.start(), m.end()) for m in re.finditer(r"[^\t|]+?(?=\t|\s{2,}|\s*\|\s*|$)", here)]
        col = next((i for i, (s, e) in enumerate(cells) if s <= at <= e), None)
        if col is None:
            return here, "this line"
        out = []
        for line in t.split("\n"):
            parts = [p for p in split.split(line.strip()) if p != ""]
            if len(parts) > col:
                out.append(parts[col])
        return "\n".join(out), f"column {col + 1}"
    return text, "all the text"

"""Built-in answers for the everyday questions people ask most, with no AI at all.

The time here and anywhere in the world, dates, holidays and days until them, the weather (Open-Meteo: free, no key, only
the place is sent; whose place it is, is mycity.py's), sums, percentages, tips and unit conversions, coins, dice, random numbers and rock, paper, scissors,
spelling, questions about Bubbl itself, and a little small talk. Timers, reminders, alarms and the stopwatch belong to
timers.py; a request said another way ("remind me to stretch in 20 minutes") is put the way it understands and handed on.

It runs after every other local rule has had its turn and before a request goes to a model, so anything the rest of
Bubbl already does wins. The same rules answer the web demo (BubblSite intents.js); this is their port for the PC.
"""
import ast
import ctypes
import datetime
import json
import math
import operator
import os
import random
import sys
import re
import time
import urllib.parse

import brain
from platforms import P
import timers
import zoomer

# ------------------------------------------------------------------ words and numbers
NUM = {"zero": 0, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
       "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
       "a hundred": 100, "a couple of": 2, "a couple": 2, "a few": 3, "half a": 0.5, "half an": 0.5, "a thousand": 1000, "thousand": 1000}
_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_ONES = "one|two|three|four|five|six|seven|eight|nine"
N = (r"(-?\d+(?:[.,]\d+)*|zero|an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
     r"eighteen|nineteen|(?:" + _TENS + r")(?:[ -](?:" + _ONES + r"))?|a hundred|hundred|a thousand|thousand|a couple(?: of)?|a few|half an?)")


def num(w):
    """'12' -> 12.0, 'twenty-five' -> 25.0, 'a' -> 1.0; NaN when it is not a number."""
    if w is None:
        return math.nan
    w = str(w).strip().lower().replace(",", "")
    if re.fullmatch(r"-?\d+(?:\.\d+)?", w):
        return float(w)
    if w in NUM:
        return float(NUM[w])
    m = re.fullmatch(r"(" + _TENS + r")[ -](" + _ONES + r")", w)
    if m:
        return float(NUM[m.group(1)] + NUM[m.group(2)])
    return math.nan


def fmt(v):
    """A number the way it is said: 1,024 / 3.79 / 0.0353, with no trailing zeros."""
    a = abs(v)
    r = round(v, 1 if a >= 100 else 2 if a >= 1 else 4)
    if r == int(r):
        return f"{int(r):,}"
    return f"{r:,.4f}".rstrip("0").rstrip(".")


def cap(s):
    return s[:1].upper() + s[1:] if s else s


def money(v):
    return f"${v:,.2f}".replace(".00", "")


def a_an(word):
    return "an" if re.match(r"(?:8|11|18|8\d|11\d|18\d)(?:\D|$)|[aeiou]", str(word).lower()) else "a"


def pretty(s):
    """'new year's day' -> 'New Year's Day', 'fourth of july' -> 'Fourth of July', '1st of may' -> '1st of May'."""
    return " ".join(w if w in ("of", "the", "and", "de") and i else w[:1].upper() + w[1:] for i, w in enumerate(s.split()))


def title(s):
    """'new york' -> 'New York', 'utc' -> 'UTC'."""
    return " ".join(w.upper() if w in ("utc", "gmt", "uk", "usa", "nyc", "la", "dc", "est", "cst", "pst") else w.capitalize() for w in s.split())


def day_name(d, year=False):
    out = f"{d:%A}, {d:%B} {d.day}"
    return out + (f", {d.year}" if year else "")


def clock(dt):
    return f"{dt:%I:%M %p}".lstrip("0")


# What people say round a question that changes nothing: "can you tell me the time please".
_FILL = re.compile(r"^(?:um+|uh+|so|ok|okay|hey(?! there\b)|please|just|quick(?:ly)?|can you|could you|would you|will you|would you mind|do you know|"
                   r"i want to know|i'd like to know|i wanna know|tell me(?! about)|let me know|i need to know|show me)\b[ ,]*")
_WAKE = re.compile(r"^\s*(?:hey|hi|ok|okay|a|ah)?[ ,]*(?:bubbl|bubble|bobble)\b[ ,.!]*")
_TAIL = re.compile(r"(?:[ ,]+(?:please|for me|right now|now|thanks|thank you))+$")


def norm(text):
    s = (text or "").lower().replace("’", "'").replace("‘", "'")
    s = re.sub(r"[“”\"]", "", s).strip()
    s = re.sub(r"[?!.]+$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    for _ in range(4):
        new = _FILL.sub("", _WAKE.sub("", s)).strip()
        if new == s or not new:
            break
        s = new
    s = _TAIL.sub("", s).strip() or s
    s = re.sub(r"\bwhats\b", "what's", s)
    s = re.sub(r"\bhows\b", "how's", s)
    return s


# ------------------------------------------------------------------ places and time zones
ZONES = {"new york": "America/New_York", "nyc": "America/New_York", "boston": "America/New_York", "miami": "America/New_York", "atlanta": "America/New_York",
         "washington": "America/New_York", "washington dc": "America/New_York", "philadelphia": "America/New_York", "detroit": "America/Detroit",
         "toronto": "America/Toronto", "montreal": "America/Toronto", "ottawa": "America/Toronto", "chicago": "America/Chicago", "dallas": "America/Chicago",
         "houston": "America/Chicago", "austin": "America/Chicago", "mexico city": "America/Mexico_City", "minneapolis": "America/Chicago",
         "new orleans": "America/Chicago", "kansas city": "America/Chicago", "winnipeg": "America/Winnipeg", "denver": "America/Denver",
         "phoenix": "America/Phoenix", "salt lake city": "America/Denver", "calgary": "America/Edmonton", "edmonton": "America/Edmonton",
         "los angeles": "America/Los_Angeles", "la": "America/Los_Angeles", "san francisco": "America/Los_Angeles", "seattle": "America/Los_Angeles",
         "portland": "America/Los_Angeles", "las vegas": "America/Los_Angeles", "san diego": "America/Los_Angeles", "vancouver": "America/Vancouver",
         "san jose": "America/Los_Angeles", "sacramento": "America/Los_Angeles", "anchorage": "America/Anchorage", "alaska": "America/Anchorage",
         "honolulu": "Pacific/Honolulu", "hawaii": "Pacific/Honolulu", "london": "Europe/London", "uk": "Europe/London", "england": "Europe/London",
         "dublin": "Europe/Dublin", "ireland": "Europe/Dublin", "edinburgh": "Europe/London", "lisbon": "Europe/Lisbon", "portugal": "Europe/Lisbon",
         "paris": "Europe/Paris", "france": "Europe/Paris", "berlin": "Europe/Berlin", "germany": "Europe/Berlin", "munich": "Europe/Berlin",
         "madrid": "Europe/Madrid", "spain": "Europe/Madrid", "barcelona": "Europe/Madrid", "rome": "Europe/Rome", "italy": "Europe/Rome", "milan": "Europe/Rome",
         "amsterdam": "Europe/Amsterdam", "netherlands": "Europe/Amsterdam", "brussels": "Europe/Brussels", "vienna": "Europe/Vienna", "zurich": "Europe/Zurich",
         "geneva": "Europe/Zurich", "switzerland": "Europe/Zurich", "stockholm": "Europe/Stockholm", "sweden": "Europe/Stockholm", "oslo": "Europe/Oslo",
         "norway": "Europe/Oslo", "copenhagen": "Europe/Copenhagen", "denmark": "Europe/Copenhagen", "prague": "Europe/Prague", "warsaw": "Europe/Warsaw",
         "poland": "Europe/Warsaw", "budapest": "Europe/Budapest", "athens": "Europe/Athens", "greece": "Europe/Athens", "helsinki": "Europe/Helsinki",
         "finland": "Europe/Helsinki", "kyiv": "Europe/Kyiv", "kiev": "Europe/Kyiv", "ukraine": "Europe/Kyiv", "istanbul": "Europe/Istanbul",
         "turkey": "Europe/Istanbul", "moscow": "Europe/Moscow", "russia": "Europe/Moscow", "cairo": "Africa/Cairo", "egypt": "Africa/Cairo",
         "tel aviv": "Asia/Jerusalem", "jerusalem": "Asia/Jerusalem", "israel": "Asia/Jerusalem", "johannesburg": "Africa/Johannesburg",
         "cape town": "Africa/Johannesburg", "south africa": "Africa/Johannesburg", "lagos": "Africa/Lagos", "nigeria": "Africa/Lagos",
         "nairobi": "Africa/Nairobi", "kenya": "Africa/Nairobi", "dubai": "Asia/Dubai", "abu dhabi": "Asia/Dubai", "riyadh": "Asia/Riyadh",
         "saudi arabia": "Asia/Riyadh", "doha": "Asia/Qatar", "qatar": "Asia/Qatar", "tehran": "Asia/Tehran", "iran": "Asia/Tehran", "karachi": "Asia/Karachi",
         "pakistan": "Asia/Karachi", "mumbai": "Asia/Kolkata", "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "bangalore": "Asia/Kolkata",
         "bengaluru": "Asia/Kolkata", "india": "Asia/Kolkata", "kolkata": "Asia/Kolkata", "chennai": "Asia/Kolkata", "hyderabad": "Asia/Kolkata",
         "kathmandu": "Asia/Kathmandu", "nepal": "Asia/Kathmandu", "dhaka": "Asia/Dhaka", "bangladesh": "Asia/Dhaka", "bangkok": "Asia/Bangkok",
         "thailand": "Asia/Bangkok", "jakarta": "Asia/Jakarta", "indonesia": "Asia/Jakarta", "singapore": "Asia/Singapore", "kuala lumpur": "Asia/Kuala_Lumpur",
         "malaysia": "Asia/Kuala_Lumpur", "manila": "Asia/Manila", "philippines": "Asia/Manila", "hanoi": "Asia/Bangkok", "vietnam": "Asia/Ho_Chi_Minh",
         "ho chi minh city": "Asia/Ho_Chi_Minh", "hong kong": "Asia/Hong_Kong", "beijing": "Asia/Shanghai", "shanghai": "Asia/Shanghai",
         "china": "Asia/Shanghai", "taipei": "Asia/Taipei", "taiwan": "Asia/Taipei", "seoul": "Asia/Seoul", "korea": "Asia/Seoul",
         "south korea": "Asia/Seoul", "tokyo": "Asia/Tokyo", "japan": "Asia/Tokyo", "osaka": "Asia/Tokyo", "kyoto": "Asia/Tokyo", "perth": "Australia/Perth",
         "adelaide": "Australia/Adelaide", "sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne", "brisbane": "Australia/Brisbane",
         "australia": "Australia/Sydney", "auckland": "Pacific/Auckland", "new zealand": "Pacific/Auckland", "wellington": "Pacific/Auckland",
         "sao paulo": "America/Sao_Paulo", "rio de janeiro": "America/Sao_Paulo", "rio": "America/Sao_Paulo", "brazil": "America/Sao_Paulo",
         "buenos aires": "America/Argentina/Buenos_Aires", "argentina": "America/Argentina/Buenos_Aires", "santiago": "America/Santiago",
         "chile": "America/Santiago", "lima": "America/Lima", "peru": "America/Lima", "bogota": "America/Bogota", "colombia": "America/Bogota",
         "caracas": "America/Caracas", "venezuela": "America/Caracas", "mexico": "America/Mexico_City", "canada": "America/Toronto",
         "utc": "UTC", "gmt": "UTC", "eastern time": "America/New_York", "eastern": "America/New_York", "est": "America/New_York",
         "central time": "America/Chicago", "central": "America/Chicago", "cst": "America/Chicago", "mountain time": "America/Denver",
         "mountain": "America/Denver", "pacific time": "America/Los_Angeles", "pacific": "America/Los_Angeles", "pst": "America/Los_Angeles"}
_SPREAD = {"australia", "usa", "us", "america", "united states", "canada", "brazil", "russia", "mexico", "indonesia"}     # one clock does not cover them


_NOT_A_PLACE = re.compile(r"\b(?:this|that|the video|video|movie|film|meeting|game|song|episode|clip|show|recording|my|your|it)\b")


def place(s):
    return re.sub(r"[.,]+$", "", re.sub(r"^the\s+", "", (s or "").strip())).strip()


def zone_for(p):
    """An IANA zone name for a place, from the table or the zone database itself ('lisbon' -> Europe/Lisbon); None if unknown."""
    p = place(p).lower()
    if p in ZONES:
        return ZONES[p]
    try:
        import zoneinfo
        want = p.replace(" ", "_")
        for z in zoneinfo.available_timezones():
            if z.rsplit("/", 1)[-1].lower() == want:
                return z
    except Exception:
        pass
    return None


def now_in(zone):
    import zoneinfo
    return datetime.datetime.now(zoneinfo.ZoneInfo(zone))


# ------------------------------------------------------------------ dates and holidays
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_MON = "|".join(MONTHS) + r"|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec"
HOLIDAYS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1), "new year's": (1, 1),
            "new year's day": (1, 1), "new years day": (1, 1), "new year's eve": (12, 31), "new years eve": (12, 31), "halloween": (10, 31),
            "valentine's day": (2, 14), "valentines day": (2, 14), "valentines": (2, 14), "valentine's": (2, 14), "independence day": (7, 4),
            "fourth of july": (7, 4), "4th of july": (7, 4), "july 4th": (7, 4), "st patrick's day": (3, 17), "st patricks day": (3, 17),
            "saint patrick's day": (3, 17), "saint patricks day": (3, 17), "st. patrick's day": (3, 17), "earth day": (4, 22),
            "groundhog day": (2, 2), "april fools day": (4, 1), "april fools' day": (4, 1), "april fool's day": (4, 1), "veterans day": (11, 11),
            "boxing day": (12, 26), "juneteenth": (6, 19), "cinco de mayo": (5, 5)}


def _month(w):
    w = w.lower()[:3]
    return next(i + 1 for i, m in enumerate(MONTHS) if m.startswith(w))


def _nth(year, month, weekday, n):
    """The nth weekday (0 = Monday) of a month; n = -1 for the last one."""
    if n > 0:
        d = datetime.date(year, month, 1)
        return d + datetime.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    d = datetime.date(year + (month == 12), month % 12 + 1, 1) - datetime.timedelta(days=1)
    return d - datetime.timedelta(days=(d.weekday() - weekday) % 7)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25; g = (b - f + 1) // 3; h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4; l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31; day = (h + l - 7 * m + 114) % 31 + 1
    return datetime.date(y, month, day)


MOVING = {"thanksgiving": lambda y: _nth(y, 11, 3, 4), "easter": _easter, "mother's day": lambda y: _nth(y, 5, 6, 2), "mothers day": lambda y: _nth(y, 5, 6, 2),
          "father's day": lambda y: _nth(y, 6, 6, 3), "fathers day": lambda y: _nth(y, 6, 6, 3), "memorial day": lambda y: _nth(y, 5, 0, -1),
          "labor day": lambda y: _nth(y, 9, 0, 1), "labour day": lambda y: _nth(y, 9, 0, 1), "martin luther king day": lambda y: _nth(y, 1, 0, 3),
          "mlk day": lambda y: _nth(y, 1, 0, 3), "presidents day": lambda y: _nth(y, 2, 0, 3), "presidents' day": lambda y: _nth(y, 2, 0, 3)}


def next_date(month, day, today=None):
    today = today or datetime.date.today()
    try:
        t = datetime.date(today.year, month, day)
    except ValueError:
        return None
    if t < today:
        t = t.replace(year=today.year + 1)
    return t


def date_of(w, today=None):
    """The next date for 'christmas', 'thanksgiving', 'march 3rd', 'the 1st of may'; None if it is not one of those."""
    today = today or datetime.date.today()
    w = re.sub(r"^(?:it'?s |it is |the next )", "", w.strip())
    if w in HOLIDAYS:
        return next_date(*HOLIDAYS[w], today=today)
    if w in MOVING:
        t = MOVING[w](today.year)
        return t if t >= today else MOVING[w](today.year + 1)
    m = re.fullmatch(r"(" + _MON + r")\.? (\d{1,2})(?:st|nd|rd|th)?", w) or re.fullmatch(r"(?:the )?(\d{1,2})(?:st|nd|rd|th)? (?:of )?(" + _MON + r")", w)
    if m:
        mo, da = (m.group(1), m.group(2)) if not m.group(1).isdigit() else (m.group(2), m.group(1))
        return next_date(_month(mo), int(da), today=today)
    return None


# ------------------------------------------------------------------ units
U = {}


def _unit(kind, factor, names):
    for n in names:
        U[n] = (kind, factor)


_unit("len", 1, ["m", "meter", "meters", "metre", "metres"]); _unit("len", 1000, ["km", "kilometer", "kilometers", "kilometre", "kilometres", "k", "kms"])
_unit("len", 0.01, ["cm", "centimeter", "centimeters", "centimetre", "centimetres"]); _unit("len", 0.001, ["mm", "millimeter", "millimeters", "millimetre", "millimetres"])
_unit("len", 0.0254, ["in", "inch", "inches"]); _unit("len", 0.3048, ["ft", "foot", "feet"]); _unit("len", 0.9144, ["yd", "yard", "yards"])
_unit("len", 1609.344, ["mi", "mile", "miles"])
_unit("mass", 1, ["kg", "kilo", "kilos", "kilogram", "kilograms", "kgs"]); _unit("mass", 0.001, ["g", "gram", "grams"])
_unit("mass", 0.45359237, ["lb", "lbs", "pound", "pounds"]); _unit("mass", 0.028349523, ["oz", "ounce", "ounces"])
_unit("mass", 6.35029318, ["stone", "stones"]); _unit("mass", 1000, ["tonne", "tonnes", "metric ton", "metric tons"]); _unit("mass", 907.18474, ["ton", "tons"])
_unit("vol", 1, ["l", "liter", "liters", "litre", "litres"]); _unit("vol", 0.001, ["ml", "milliliter", "milliliters", "millilitre", "millilitres"])
_unit("vol", 3.785411784, ["gallon", "gallons", "gal"]); _unit("vol", 0.946352946, ["quart", "quarts", "qt"]); _unit("vol", 0.473176473, ["pint", "pints", "pt"])
_unit("vol", 0.2365882365, ["cup", "cups"]); _unit("vol", 0.0295735296, ["fluid ounce", "fluid ounces", "fl oz"])
_unit("vol", 0.0147867648, ["tablespoon", "tablespoons", "tbsp"]); _unit("vol", 0.00492892159, ["teaspoon", "teaspoons", "tsp"])
_unit("speed", 1, ["mph", "miles per hour", "miles an hour"]); _unit("speed", 0.621371192, ["kph", "km/h", "kmh", "kilometers per hour", "kilometres per hour", "kilometers an hour"])
_unit("speed", 2.23693629, ["m/s", "meters per second", "metres per second"]); _unit("speed", 1.15077945, ["knot", "knots"])
_unit("time", 1, ["second", "seconds", "sec", "secs"]); _unit("time", 60, ["minute", "minutes", "min", "mins"]); _unit("time", 3600, ["hour", "hours", "hr", "hrs"])
_unit("time", 86400, ["day", "days"]); _unit("time", 604800, ["week", "weeks"]); _unit("time", 31557600, ["year", "years"])
_unit("data", 1, ["byte", "bytes"]); _unit("data", 1e3, ["kb", "kilobyte", "kilobytes"]); _unit("data", 1e6, ["mb", "megabyte", "megabytes"])
_unit("data", 1e9, ["gb", "gigabyte", "gigabytes"]); _unit("data", 1e12, ["tb", "terabyte", "terabytes"])
_unit("area", 1, ["square meter", "square meters", "square metre", "square metres", "sq m"]); _unit("area", 0.09290304, ["square foot", "square feet", "sq ft"])
_unit("area", 4046.8564224, ["acre", "acres"]); _unit("area", 10000, ["hectare", "hectares"]); _unit("area", 2589988.110336, ["square mile", "square miles"])
TEMP = {"c": "C", "celsius": "C", "centigrade": "C", "f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K"}
UNAMES = "|".join(re.escape(u) for u in sorted(list(U) + list(TEMP), key=len, reverse=True))
_UN = r"((?:degrees? )?(?:" + UNAMES + r"))"


def convert(v, a, b):
    """(value, unit name) for v of unit a in unit b, or None when they do not go together."""
    a = re.sub(r"^degrees? ", "", a.lower()); b = re.sub(r"^degrees? ", "", b.lower())
    if a in TEMP and b in TEMP:
        c = v if TEMP[a] == "C" else (v - 32) * 5 / 9 if TEMP[a] == "F" else v - 273.15
        out = c if TEMP[b] == "C" else c * 9 / 5 + 32 if TEMP[b] == "F" else c + 273.15
        return out, {"C": "degrees Celsius", "F": "degrees Fahrenheit", "K": "kelvin"}[TEMP[b]]
    x, y = U.get(a), U.get(b)
    if not x or not y or x[0] != y[0]:
        return None
    return v * x[1] / y[1], b                            # each factor is the size of one of that unit in the kind's base unit


# ------------------------------------------------------------------ sums
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1e6):
            raise ValueError("too big")
        return _OPS[type(node.op)](a, b)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sqrt" and len(node.args) == 1:
        return math.sqrt(_eval(node.args[0]))
    raise ValueError("not a sum")


def calc(expr):
    """The value of a sum said in words ('twelve times eleven', '2 to the power of 10', '17 * 3'), or None."""
    e = calc_expr(expr)
    if e is None:
        return None
    try:
        v = _eval(ast.parse(e, mode="eval"))
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError):
        return None
    return v if math.isfinite(v) else None


LAST_CALC = [None, 0.0]       # the last answer worked out, and when: "and then times 2" goes on from it (2026-12-20)


def pretty(expr):
    """A sum said in words, written the way a calculator shows it: '3 + 3', '12 × 7', '100 ÷ 8'."""
    e = calc_expr(expr) or expr
    e = e.replace("**", "^")
    e = re.sub(r"\s*([+*/^])\s*", r" \1 ", e); e = re.sub(r"(?<=[\d)])\s*-\s*", " - ", e)
    e = re.sub(r"\s+", " ", e.replace("*", "×").replace("/", "÷")).strip()
    return re.sub(r"(^|[(×÷+^] )- (?=\d)", r"\1-", e)             # a minus sign on a number stays on it: "-5 + 12"


def calc_keys(expr):
    """What to type into Windows Calculator for a sum, or None when its standard view can't take it as typed (brackets,
    powers, roots, or + and × mixed, which it works out left to right)."""
    e = calc_expr(expr)
    if e is None or re.search(r"sqrt|\*\*|[()]", e):
        return None
    e = e.replace(" ", "")
    ops = set(re.findall(r"(?<=[\d.])[+\-*/]", e))
    if ops & {"+", "-"} and ops & {"*", "/"}:
        return None
    return e


def calc_expr(expr):
    """A sum said in words as a Python expression ('3+3', '12*7'), or None."""
    e = " " + expr.lower() + " "
    e = re.sub(r"\bnegative\s+", "-", e)
    e = re.sub(r",(?=\d{3})", "", e)
    e = re.sub(r"\bsquared\b", "^2", e); e = re.sub(r"\bcubed\b", "^3", e)
    e = re.sub(r"\b(?:the )?square root of\s*", "sqrt ", e)
    e = re.sub(r"\bto the power of\b|\bto the\b|\braised to(?: the power of)?\b", "^", e)
    e = re.sub(r"\bmultiplied by\b|\btimes\b|\bx\b|×", "*", e)
    e = re.sub(r"\bdivided by\b|\bover\b|÷", "/", e)
    e = re.sub(r"\bplus\b|\band\b|\badded to\b", "+", e)
    e = re.sub(r"\bminus\b|\btake away\b", "-", e)
    e = re.sub(r"\bpercent of\b|% of\b", "/100*", e); e = re.sub(r"\bpercent\b|%", "/100", e)
    e = re.sub(r"\bpoint\b", ".", e)
    e = re.sub(r"\b(" + _TENS + r")[ -](" + _ONES + r")\b", lambda m: str(NUM[m.group(1)] + NUM[m.group(2)]), e)
    for w in sorted((w for w in NUM if " " not in w and w not in ("a", "an")), key=len, reverse=True):
        e = re.sub(r"\b" + w + r"\b", str(NUM[w]), e)
    e = re.sub(r"(\d)\s+\.\s+(\d)", r"\1.\2", e)
    e = re.sub(r"sqrt\s*\(?\s*([\d.]+)\s*\)?", r"sqrt(\1)", e).replace("^", "**").strip()
    if not re.fullmatch(r"[\d\s.+\-*/()%sqrt]+", e) or not re.search(r"\d", e) or re.search(r"[a-z]", e.replace("sqrt", "")):
        return None
    return e


# ------------------------------------------------------------------ about Bubbl (the FAQ, as the app answers it)
FAQ = [
    (r"what can you do (?:in basic mode|without (?:ai|a model|the internet|a key))|what works (?:in basic mode|without (?:ai|a model|a key))|what is basic mode",
     "Without AI, in basic mode, I still open and arrange windows, click buttons by name, type and edit text, take notes and sticky notes, "
     "set timers, tell the time and weather, do sums and keep a clipboard of my own. Questions about a page and jobs of many steps need a model.", "faq-basic"),
    (r"(?:i want |is there |what'?s )?(?:an? )?(?:easy |quick |simple )?way to (?:mute|silence|quiet|pause) you(?:[ .,?].*)?|how (?:do|can|would) i (?:mute|silence|quiet|pause|turn off) you(?:[ .,?].*)?",
     "Double-click me to mute me, or say Hey {name}, mute. To bring me back, double-click me again or say Hey {name}, unmute.", "faq-mute"),
    (r"what (?:kinds?|sorts?|types?) of (?:things|stuff|jobs|tasks) can you do|what else can you do|what can you help (?:me )?with|what (?:things|stuff) can you do|"
     r"what can you do|what do you do|what are you able to do|what are you good at|help me|what can i (?:say|ask)|what commands (?:are there|do you know|can i use)"
     r"|how do i use you|how does this work|show me what you can do|what (?:all )?can (?:bubbl|bubble) do|what are your features|list (?:your )?(?:commands|features)",
     "I can open and arrange windows, click and type, answer quick questions, set timers and alarms, build you a clock, a counter or a little app in a window, check the weather and the time anywhere, do sums "
     "and conversions, look things up, and keep a clipboard of my own. Say open the FAQ for the full list.", "faq-what"),
    (r"(?:who|what) are you|what is (?:bubbl|bubble)|tell me about (?:yourself|bubbl|bubble)|introduce yourself|what'?s (?:bubbl|bubble)",
     "I'm Bubbl, a free, open-source voice helper. You say what you want, I float to the right button, show you what I'm about to do, and do it.", "faq-who"),
    (r"(?:what'?s|what is) your name|do you have a name|who am i talking to",
     "I'm {name}. You can give me a name of your own: say, call yourself, and the name.", "faq-name"),
    (r"who (?:made|built|created|designed|wrote|programmed|makes) (?:you|bubbl|bubble|this)|who'?s (?:your|the) (?:maker|creator|developer)|where do you come from",
     "RandoTechNerd made me, as a free, open-source project.", "faq-maker"),
    (r"is (?:it|bubbl|bubble|this) free|how much (?:does it|do you|does bubbl) cost|what does (?:it|bubbl) cost|do i have to pay|is there a (?:subscription|fee)|price|pricing",
     "Bubbl is free and open source. If you connect an AI model, that service may charge you for its use; the basics need no AI at all.", "faq-price"),
    (r"is (?:it|bubbl|this|your code) open source|where(?:'s| is) (?:the|your) (?:source|code|source code)|can i see the (?:source|code|source code)|is it on github",
     "Yes. The code is on GitHub, at github.com/RandoTechNerd/Bubbl, under the GPL-3.0 licence.", "faq-source"),
    (r"(?:how do i|where (?:do|can) i|can i) (?:get|download|install|try) (?:it|you|bubbl|bubble|the app|the real one)|where'?s the download|download bubbl|install bubbl",
     "You already have it: this is the real Bubbl, running on your PC. To put it on another PC, get the free installer from bubbl.my.", "faq-get"),
    (r"(?:does it|do you|does bubbl|can it|can you) (?:work|run) on (?:a )?(?:mac|macos|apple|iphone|ipad|android|linux|chromebook|my phone|phones?)"
     r"|is there an? (?:mac|phone|android|iphone|linux) version",
     "I run on Windows 10 and 11. A Mac version is being worked on, and phones are planned.", "faq-platform"),
    (r"what windows(?: does it (?:need|run on|work on))?|which windows(?: does it (?:need|run on|work on))?|does it work on windows (?:10|11|7|8)|what are the (?:system )?requirements|system requirements|what do i need to run it",
     "Windows 10 (version 2004 or newer) or Windows 11, a microphone, and about a gigabyte of space for the speech model.", "faq-req"),
    (r"is (?:it|bubbl|bubble) (?:safe|private|secure)|what about (?:my )?privacy|do you (?:record|listen to|store|save) (?:me|my voice|everything|audio)"
     r"|are you (?:always )?listening|where does my (?:voice|audio|data) go|do you send my (?:voice|data)",
     "Your voice is turned into text on your own computer. The sound stays there for an hour, then it's deleted, and it is never sent. Simple commands stay here too; look-ups and the weather send only "
     "the question. If I don't know your city, I look it up once from your internet address. Harder requests go to the AI you choose.", "faq-privacy"),
    (r"(?:what ai|which ai|which model|what model|what llm)(?: do you| does it| does (?:bubbl|bubble))?(?: use| run on)?|do you use (?:chat ?gpt|claude|gemini|openai)|is it chat ?gpt",
     "Whichever you pick: Claude, any OpenAI-style service such as OpenAI, Gemini or OpenRouter, or a local model with Ollama. With none, basic mode "
     "handles the everyday things.", "faq-ai"),
    (r"(?:do i need|does it need|do you need) (?:an? )?(?:api key|key|ai|internet|the internet|account|subscription|login)",
     "No. The basics work without an account, a key or the internet. A key only unlocks the harder requests, and the weather and look-ups need the internet.", "faq-need"),
    (r"(?:does it|can it|can you|do you) (?:work )?offline|(?:does it work )?without (?:the )?internet",
     "Yes: listening, clicking, typing, windows, timers and clips all work offline. Only AI requests, look-ups and the weather need the internet.", "faq-offline"),
    (r"(?:how do i|how can i) (?:wake|start talking to|talk to|activate|call) (?:you|bubbl|bubble|it)|what'?s the wake (?:word|phrase)|what is the wake (?:word|phrase)|what do i say first",
     "Say Hey Bubbl, then what you want. After that, for a minute, just keep talking.", "faq-wake"),
    (r"(?:can (?:you|it) |do you |does it )?(?:control|move|use|click) (?:my )?(?:mouse|keyboard|computer|pc)|how do you click (?:things|buttons)|can you click (?:things|buttons)",
     "Yes: I read the buttons on screen, glide to the right one, show you with a lens, and click. Move your mouse and I back off at once.", "faq-control"),
    (r"(?:how do i|how can i) (?:stop|cancel|interrupt|pause) (?:you|bubbl|bubble|it)|what if you click the wrong thing|can i stop you",
     "Say stop, or just move the mouse: I let go at once. Anything that sends, deletes, buys or publishes waits for your yes.", "faq-stop"),
    (r"(?:what|which) languages (?:do you (?:speak|understand|support)|can you speak)|(?:do you|can you) (?:speak|understand) (?:spanish|french|german|italian|portuguese|chinese|japanese|other languages)",
     "English for now. More languages are on the list.", "faq-lang"),
    (r"(?:what is|what'?s) (?:turbo|jev|jev mode|turbo mode)|what does (?:turbo|jev) do",
     "Turbo is an optional fast AI for quick requests; JEV mode is a fast decision model that picks the right button in a blink. Both are optional extras.", "faq-turbo"),
    (r"(?:can you|do you|does it) (?:make|create|generate|draw) (?:pictures|images|art|photos)",
     "Yes, with a Google Gemini key: say make me a picture of a red fox, and it lands in a card and in My clips.", "faq-images"),
    (r"(?:can you|do you|does it|could you) (?:make|create|build|show|do|code|write) (?:me )?(?:an? )?(?:clocks?|counters?|widgets?|apps?|little apps?|games?|html|web pages?|(?:my |your )?own windows?|animations? in html|things in html|different (?:clocks?|timers?))(?: windows?)?|(?:how do i|how can i|can i|can you) (?:change|edit|customi[sz]e) (?:how )?(?:the |my |a )?(?:clock|timer|counter)(?: looks?)?",
     "Yes. Say make my timer a sand timer, show it as number tubes, or make me a futuristic clock: those need no AI, and Edit in the window changes the color, size, style or the HTML itself. With an AI connected, describe anything and I'll build it in a window, at the size you say.", "faq-build"),
    (r"(?:what are|what is|what'?s) clips|how does (?:the |my )?clipboard work|how do (?:my )?clips work",
     "My clips is my own clipboard: everything you copy lands there, and a clip you click goes back on the clipboard, ready to paste. Say show my clips.", "faq-clips"),
    (r"is (?:it|bubbl|bubble) (?:an? )?(?:accessibility|assistive) (?:tool|app)|can (?:it|you) help (?:with|people with) (?:disabilities|rsi|wrist pain|accessibility|low vision)",
     "It can make a PC easier to use by voice, but it is in active development and not a certified assistive product. Windows Voice Access is the built-in option to compare.", "faq-access"),
    (r"(?:what'?s|what is) (?:the )?difference between (?:you|bubbl|bubble) and (?:windows )?voice access|(?:(?:bubbl|bubble) )?(?:vs\.?|versus) voice access",
     "Voice Access is built into Windows 11 and very precise. Bubbl also runs on Windows 10, understands plain requests with an AI, and shows each click first.", "faq-va"),
    (r"(?:is this|is it|am i using) (?:the real|a demo|real)(?: thing| one| app)?|is this a demo",
     "This is the real Bubbl, running on your own PC.", "faq-demo"),
    (r"what do(?:es)? (?:you|bubbl|bubble) (?:keep|save|store|send|record)|(?:do|are) you (?:record(?:ing)?|listening to) (?:me|everything|us)|what happens to (?:my|the) (?:audio|voice|recordings)|is (?:my|the) audio (?:kept|saved|sent)|privacy",
     "I listen for Hey Bubbl, or you can hold Ctrl and talk, then I stay awake for a few minutes. Room audio stays on this PC for 1 hour, then it's deleted. In AI mode, only what you say to me goes to your AI provider. Basic mode sends nothing to AI. Clear it any time in Settings, Microphone.", "faq-keep"),
    (r"(?:can you|how do i|how can i) (?:close|switch|manage|control) (?:my |browser |chrome )?tabs|(?:do|does|can) (?:you|bubbl|bubble) (?:do|handle|control) (?:browser )?tabs",
     "Yes, with no AI: say close the YouTube tab, close tab 3, go to the Gmail tab, close the other tabs, or which tabs do I have. If two tabs match, I number them and ask which. Closing several always asks first.", "faq-tabs"),
    (r"(?:can you|how do i|how can i) (?:mark|tag|note) (?:the )?(?:good (?:bits|parts)|highlights|mistakes) (?:in|while filming|of) (?:my )?(?:videos?|recordings?|streams?)|(?:do|does|can) (?:you|bubbl|bubble) (?:work with|connect to|support) obs(?: studio)?",
     "Yes, with no AI: say start video notes and film. Say cut that, take that again, that's a highlight, or new chapter and its name. With OBS, tick it in Settings, Recording, and the notes follow your recording.", "faq-video-notes"),
    (r"(?:how do i|how can i) (?:report a (?:bug|problem)|give feedback|contact you|suggest a feature)|where do i (?:report|send) (?:bugs|feedback)",
     "Say feedback, then what you wish I did. Bugs and ideas can also go to github.com/RandoTechNerd/Bubbl/issues.", "faq-feedback"),
    (r"why (?:is it|are you) called (?:bubbl|bubble)|why (?:bubbl|bubble)|where does (?:the|your) name come from|were you called free ?fall|what was your old name",
     "I was called FreeFall until December 2026. Bubbl is named after what you see: a little oil bubble that floats to where it is about to click.", "faq-nameorigin"),
    (r"can (?:you|it) (?:read|see) my screen|do you take screenshots|how do you see",
     "I read the names of buttons and text the way screen readers do, not by watching pictures. They only go to an AI when a request needs one.", "faq-see"),
    (r"does it (?:work|run) (?:with|in) (?:chrome|edge|firefox|office|word|excel|outlook|gmail|powerpoint|teams|zoom|slack)|which apps (?:do you|does it) (?:work with|support)",
     "Most well-labelled apps work: Office, browsers, Gmail, File Explorer, Settings, Teams and Slack. Apps that draw their own interface, like some games, are harder.", "faq-apps"),
    (r"(?:how (?:do|can) i) (?:change|turn up|turn down) (?:your|the) voice|can you (?:talk|speak) (?:in )?(?:a )?different voice|change your voice",
     "Right-click me and open Settings: there are five voices to choose from, or none at all.", "faq-voice"),
    (r"is (?:the )?(?:installer|download|it) (?:safe|a virus|malware)|why does windows (?:warn|say windows protected(?: your pc)?)|windows protected your pc",
     "The installer is not code-signed yet, so Windows may warn you. Choose More info, then Run anyway. The source is public on GitHub if you want to check it.", "faq-installer"),
]
if sys.platform == "darwin":                                        # the same answers, about a Mac
    FAQ = [(p, re.sub(r"\b(your own|your|this|another|the|a) PC\b", r"\1 Mac", text).replace("Windows Voice Access is", "The Mac's own Voice Control is"), name) for p, text, name in FAQ]
FAQ = [(re.compile(p), text, name) for p, text, name in FAQ]

# ------------------------------------------------------------------ small talk and fun
JOKES = ["I tried to make a bubble joke, but it popped before the punchline.", "Why did the computer go to the doctor? It had a byte.",
         "My keyboard and I broke up. It said I was just using it for my own ends. And my own starts.", "I would tell you a UDP joke, but you might not get it.",
         "Why did the mouse stay calm? It knew how to scroll with it.", "There are 10 kinds of people: those who understand binary and those who don't.",
         "I asked the printer how it felt. It said it was having a paper jam of emotions.", "Why don't bubbles ever win arguments? They always fold under pressure. Well, they pop."]
FACTS = ["Octopuses have three hearts.", "Honey found in ancient tombs can still be edible.", "A day on Venus is longer than its year.",
         "Bananas are berries, but strawberries are not.", "The Eiffel Tower can be about 15 centimetres taller in summer, because metal expands in the heat.",
         "Sharks are older than trees.", "A group of flamingos is called a flamboyance.", "Your brain uses about a fifth of your body's energy."]
EIGHT = ["It is certain.", "Without a doubt.", "Most likely.", "Signs point to yes.", "Ask again later.", "Better not tell you now.", "Don't count on it.",
         "My reply is no.", "Very doubtful.", "Outlook good."]
FEEL = {"bored": "Try asking me for a joke, or a fun fact.", "tired": "Maybe a short break? I can set a timer for 10 minutes.",
        "sad": "Sorry to hear that. I'm here if you need a hand with anything.", "happy": "That's great to hear!",
        "hungry": "Snack time, then. Want a timer for something in the oven?", "stressed": "Deep breath in, and out. I can set a 5 minute break timer."}


def _hello(m, s, st):
    h = datetime.datetime.now().hour
    return random.choice(["Hi! What can I do for you?", "Hello there.", ("Good morning!" if h < 12 else "Good afternoon!" if h < 18 else "Good evening!") + " What do you need?"])


TALK = [
    (r"(?:hi|hello|hello hello|hey|hiya|howdy|yo|good (?:morning|afternoon|evening|day)|greetings|sup|what'?s up)(?: there)?", _hello, "hello"),
    (r"how are you(?: doing)?(?: today)?|how'?s it going|how do you feel|are you ok(?:ay)?|how are things",
     lambda m, s, st: random.choice(["Floating nicely, thanks. You?", "All bubbly. What can I do?", "Good, and ready to help."]), "howareyou"),
    (r"thanks|thank you|thank you so much|thanks a lot|thanks so much|cheers|ta|much appreciated|nice|great|awesome|perfect|cool|good job|well done|nice work|"
     r"you'?re (?:great|awesome|the best|amazing)",
     lambda m, s, st: random.choice(["You're welcome.", "Any time.", "Happy to help.", "Glad that worked."]), "thanks"),
    (r"good ?bye|bye(?: bye)?|see you(?: later| soon)?|good night|night night|later|catch you later|see ya",
     lambda m, s, st: random.choice(["Bye for now!", "See you later.", "Good night!" if datetime.datetime.now().hour >= 18 else "Bye for now!"]), "bye"),
    (r"(?:tell me |say )?(?:a |another |a funny )?joke|make me laugh|say something funny|(?:do you know |know |got )?any (?:good )?jokes|tell me something funny",
     lambda m, s, st: random.choice(JOKES), "joke"),
    (r"are you (?:a robot|an ai|a bot|human|a human|a person|real|alive|smart|sentient|conscious)",
     lambda m, s, st: "I'm a computer program: a voice helper, not a person.", "areyou"),
    (r"do you love me|will you marry me|do you like me|i love you|i like you",
     lambda m, s, st: random.choice(["You're very kind. I'm quite attached to your cursor.", "I like you too. Strictly professionally, as a bubble."]), "love"),
    (r"(?:what'?s|what is) the meaning of life|what is the answer to (?:life,? the universe and )?everything",
     lambda m, s, st: "Forty-two, according to one well-known book. I would add: good naps.", "meaning"),
    (r"sing|sing (?:me )?a song|can you sing|sing something",
     lambda m, s, st: "La la la. That was my whole album.", "sing"),
    (r"i'?m (?:so |very |really |a bit |feeling )?(bored|tired|sad|happy|hungry|stressed)|i feel (bored|tired|sad|happy|hungry|stressed)",
     lambda m, s, st: FEEL[m.group(1) or m.group(2)], "feel"),
    (r"(?:tell me |give me )?(?:a |another )?(?:fun |random )?fact|(?:tell me )?something interesting",
     lambda m, s, st: random.choice(FACTS), "fact"),
]
TALK = [(re.compile(p), fn, name) for p, fn, name in TALK]

# ------------------------------------------------------------------ the rules
RULES = []


def rule(name, pattern, useful=True):
    """A rule: the function answers with a dict (say, and maybe a card) or True when it has already acted; None lets the next rule try.
    useful=False marks fun and chat, which is left alone when it was heard without the wake phrase."""
    def add(fn):
        RULES.append((name, re.compile(pattern), fn, useful)); return fn
    return add


def _today():
    return datetime.datetime.now()


@rule("time", r"(?:what(?:'s| is) )?(?:the )?(?:current |local |exact )?time(?: is it)?(?: here)?|what time is it(?: here| now)?|(?:do you have|got|have you got) the time"
              r"|(?:check|say) the time|what o'?clock is it|what is the time now|time check")
def _time(m, s, st):
    return {"say": f"It is {clock(_today())}."}


@rule("time-in", r"(?:what(?:'s| is) )?(?:the )?(?:current )?(?:local )?time (?:is it )?(?:right now )?in (.+)|what time is it (?:right now )?in (.+)|time (?:right now )?in (.+)")
def _time_in(m, s, st):
    p = place(m.group(1) or m.group(2) or m.group(3)).lower()
    if _NOT_A_PLACE.search(p):
        return None                                       # "what time is it in this video": not a place
    if p in ("here", "my area", "my city"):
        return _time(m, s, st)
    if p in _SPREAD - {"australia", "brazil", "canada", "mexico", "russia", "indonesia"} or p in ("america", "the us", "the usa", "united states", "the united states"):
        z = [("Eastern", "America/New_York"), ("Central", "America/Chicago"), ("Mountain", "America/Denver"), ("Pacific", "America/Los_Angeles")]
        return {"say": "Across the US: " + ", ".join(f"{n} {clock(now_in(zz))}" for n, zz in z) + "."}
    zone = zone_for(p)
    if not zone:
        found = geocode(p, st) if not st.args.dry_run else None
        if st.args.dry_run:
            print(f"   (time zone for {p}: from Open-Meteo, not fetched in a dry run)")
            return {"say": f"Looking up the time in {title(p)}."}
        if not found or not found.get("timezone"):
            return None                                   # no idea where that is: a model may know
        zone, p = found["timezone"], found["name"].lower()
    try:
        now = now_in(zone)
    except Exception:
        return None
    here = _today()
    gap = ""
    if p in _SPREAD:
        gap = " (in its biggest city; it has more than one time zone)"
    day = now.strftime("%A") if now.date() == here.date() else ("tomorrow, " + now.strftime("%A") if now.date() > here.date() else "yesterday, " + now.strftime("%A"))
    return {"say": f"In {title(p)} it is {clock(now)}, {day}{gap}."}


@rule("date", r"(?:what(?:'s| is) )?(?:the |today'?s )?date(?: today)?(?: is it)?|what day is (?:it|today)(?: today)?|what(?:'s| is) today(?:'s date)?|today'?s date"
              r"|what'?s the day|which day is (?:it|today)|what date is it(?: today)?")
def _date(m, s, st):
    return {"say": f"Today is {day_name(_today(), year=True)}."}


@rule("month", r"what month is it(?: now)?|which month is (?:it|this)|what(?:'s| is) the month")
def _month_now(m, s, st):
    return {"say": f"It is {_today():%B}."}


@rule("year", r"what year is it(?: now)?|which year is (?:it|this)|what(?:'s| is) the year")
def _year(m, s, st):
    return {"say": f"It is {_today().year}."}


@rule("tomorrow", r"what(?:'s| is) (?:the date )?tomorrow(?:'s date)?|what day is (?:it )?tomorrow|what(?:'s| is) the date tomorrow|what date is tomorrow")
def _tomorrow(m, s, st):
    d = _today() + datetime.timedelta(days=1)
    return {"say": f"Tomorrow is {day_name(d)}."}


@rule("days-until", r"how (?:many|long) (?:days |weeks |sleeps )?(?:is it |are there |left )?(?:until|till|til|to|before) (.+)|how long until (.+)|when(?:'s| is) (.+)")
def _days_until(m, s, st):
    w = place(m.group(1) or m.group(2) or m.group(3)).lower()
    w = re.sub(r"^(?:it'?s |it is )", "", w)
    today = _today().date()
    weekend = re.fullmatch(r"(?:the )?weekend", w)
    if weekend or w in DAYS:
        target = 5 if weekend else DAYS.index(w)
        dd = (target - today.weekday()) % 7 or 7
        if weekend and today.weekday() in (5, 6):
            return {"say": "It is the weekend already!"}
        name = "the weekend" if weekend else cap(w)
        return {"say": f"{cap(name)} is tomorrow." if dd == 1 else f"{dd} days until {name}."}
    t = date_of(w, today)
    if not t:
        return None                                       # "when is the next full moon": a look-up, not a date sum
    n = (t - today).days
    what = pretty(w)
    if n == 0:
        return {"say": f"{what} is today!"}
    if n == 1:
        return {"say": f"{what} is tomorrow."}
    return {"say": f"{what} is in {n} days, on {day_name(t)}."}


@rule("day-of-date", r"what day (?:of the week )?(?:is|was|will be|will) (" + _MON + r")\.? (\d{1,2})(?:st|nd|rd|th)?(?:,? (\d{4}))?(?: be| fall on)?"
                     r"|what day (?:of the week )?(?:is|was|will be|will) (?:the )?(\d{1,2})(?:st|nd|rd|th)? of (" + _MON + r")(?:,? (\d{4}))?(?: be)?")
def _day_of(m, s, st):
    mo = m.group(1) or m.group(5); da = int(m.group(2) or m.group(4)); yr = m.group(3) or m.group(6)
    today = _today().date()
    try:
        d = datetime.date(int(yr), _month(mo), da) if yr else next_date(_month(mo), da, today)
    except ValueError:
        return None
    if not d:
        return None
    verb = "was" if d < today else "is"
    return {"say": f"{MONTHS[d.month - 1].capitalize()} {d.day}, {d.year} {verb} a {d:%A}."}


# ---- the weather
_WHEN = (r"(?: (?:like )?(?:(?:for |over )?(?:today|tomorrow|tonight|this week|this weekend|the week|the weekend|the next few days)|now|outside|out there"
         r"|this morning|this afternoon|this evening|right now|later))?")
_AT = r"(?: (?:in|for|at|near) (?P<p{0}>[a-z][a-z .,'-]*?))?"


@rule("weather", r"(?:what(?:'s| is) |how(?:'s| is) )?(?:the )?(?:weather|forecast|temperature|temp|weather forecast)(?: like)?" + _WHEN + _AT.format(1) + _WHEN
                 + r"|(?:is it|will it|is it going to|it is going to|are we going to get|is there going to be) (?:be )?(?:rain(?:ing|y)?|snow(?:ing|y)?|sunny|cold|hot|warm|windy|cloudy|freezing|nice)(?: (?:today|tomorrow|tonight|outside|later|this week|this weekend))?"
                 + _AT.format(2) + _WHEN
                 + r"|do i need (?:an umbrella|a jacket|a coat|sunscreen)" + _WHEN + _AT.format(3)
                 + r"|how (?:hot|cold|warm) is it(?: outside| out| today| now)?" + _AT.format(4) + _WHEN
                 + r"|(?:weather|forecast|temperature|temp)(?: outside| today| tomorrow| now)?" + _AT.format(5) + _WHEN
                 + r"|(?:check|get|show)(?: me)? the (?:weather|forecast)" + _WHEN + _AT.format(6) + _WHEN)
def _weather(m, s, st):
    where = place(next((v for k, v in m.groupdict().items() if k.startswith("p") and v), "") or "")
    where = re.sub(r"\s+(?:today|tomorrow|tonight|this week|this weekend|right now|now|later)$", "", where)
    if where and _NOT_A_PLACE.search(where) and where not in ("my area", "my city", "my house"):
        return None
    if where in ("here", "outside", "my area", "my city", "home", "my house", "this week", "the week", "this weekend", "the weekend", "today", "tomorrow", "tonight"):
        where = ""
    when = "tomorrow" if "tomorrow" in s else "week" if "week" in s else "now"
    return weather_answer(st, where, when, s)


@rule("weather-city", r"(?:my (?:home |weather )?(?:city|town|location) is|i live in|(?:set|change) my (?:weather |home )?(?:city|location|town) to"
                      r"|(?:set|change) (?:the )?weather (?:city|location) to) ([a-z][a-z .,'-]*)|use ([a-z][a-z .,'-]*?) for (?:the )?weather")
def _weather_city(m, s, st):
    city = place(m.group(1) or m.group(2) or "")
    if not city or len(city.split()) > 5:
        return None
    st.save_settings({"home_city": city, "city_guess": None})
    print(f"   (weather city: {city})")
    asked = getattr(st, "_weather_asked", None); st._weather_asked = None
    if asked:
        return weather_answer(st, city, asked[0], asked[1], saved=True)
    return {"say": f"Got it: I'll use {title(city)} for the weather."}


# ---- timers said other ways (timers.py does the work)
_DUR = timers.DUR


@rule("countdown", r"(?:set|start|make|give me|run)(?: me)?(?: an?| the)? (?:countdown|count down)(?: timer)?(?: for| of)? (" + _DUR + r")|(?:countdown|count down) (?:for )?(" + _DUR + r")")
def _countdown(m, s, st):
    return True if timers.cmd(st, f"set a timer for {m.group(1) or m.group(2)}", st._command) else None


@rule("remind", r"(?:remind me|tell me|alert me|ping me) to (.+?) in (" + _DUR + r")|in (" + _DUR + r"),? remind me to (.+)")
def _remind(m, s, st):
    what, d = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
    return True if timers.cmd(st, f"remind me in {d} to {what}", st._command) else None


# ---- sums, percentages, tips, conversions
@rule("tip", r"(?:what(?:'s| is) )?(?:the |a |an )?" + N + r"(?: percent|%)? tip (?:on|for) (?:a |an )?\$?" + N + r"(?: dollars?| bucks)?(?: bill| check)?"
             r"|(?:calculate |work out |figure out )?(?:what(?:'s| is) )?(?:the |a )?tip (?:on|for) (?:a |an )?\$?" + N + r"(?: dollars?| bucks)?(?: bill| check)?(?: at " + N + r"(?: percent|%))?"
             r"|(?:how much (?:should i|do i) tip|what should i tip) (?:on|for) (?:a |an )?\$?" + N + r"(?: dollars?)?(?: bill| check)?")
def _tip(m, s, st):
    pct = num(m.group(1) or m.group(4) or 20); bill = num(m.group(2) or m.group(3) or m.group(5))
    if math.isnan(bill):
        return None
    if math.isnan(pct):
        pct = 20.0
    tip = bill * pct / 100
    return {"say": f"{a_an(fmt(pct)).capitalize()} {fmt(pct)} percent tip on {money(bill)} is {money(tip)}, making {money(bill + tip)} in all."}


@rule("percent", r"(?:what(?:'s| is) |calculate )?" + N + r" ?(?:percent|%) of " + N + r"|(?:what(?:'s| is) )?" + N + r" as a percent(?:age)? of " + N
                 + r"|what percent(?:age)? (?:of " + N + r" )?is " + N + r"(?: of " + N + r")?")
def _percent(m, s, st):
    g = m.groups()
    if g[0]:
        a, b = num(g[0]), num(g[1])
        if math.isnan(a) or math.isnan(b):
            return None
        return {"say": f"{fmt(a)} percent of {fmt(b)} is {fmt(a * b / 100)}."}
    a = num(g[2] or g[5]); b = num(g[3] or g[4] or g[6])
    if math.isnan(a) or math.isnan(b) or not b:
        return None
    return {"say": f"{fmt(a)} is {fmt(a / b * 100)} percent of {fmt(b)}."}


@rule("convert", r"(?:convert |change |turn )?(?:what(?:'s| is| are) )?" + N + r" ?" + _UN + r"(?: in| to| into| as| is how many| in how many| equals how many)(?: how many)? " + _UN
                 + r"|how many " + _UN + r" (?:are |is )?(?:there )?(?:in|is|make up|to|equal|in an?|per) (?:an? |one )?(?:" + N + r" )?" + _UN)
def _convert(m, s, st):
    g = m.groups()
    if g[0]:
        v, a, b = num(g[0]), g[1], g[2]
    else:
        v, a, b = (num(g[4]) if g[4] else 1.0), g[5], g[3]
    if math.isnan(v):
        return None
    a0, b0 = re.sub(r"^degrees? ", "", a), re.sub(r"^degrees? ", "", b)
    if v == 1 and a0 in ("year", "years") and b0 in ("day", "days"):
        return {"say": "A year has 365 days, or 366 in a leap year."}
    if v == 1 and a0 in ("year", "years") and b0 in ("week", "weeks"):
        return {"say": "A year has 52 weeks and a day or two."}
    r = convert(v, a, b)
    if not r:
        return None
    unit = r[1] if r[1].startswith("degrees") or r[1] in ("kelvin",) else b0
    return {"say": f"{fmt(v)} {a0} is {fmt(r[0])} {unit}."}


@rule("square-root", r"(?:what(?:'s| is) )?(?:the )?square root of " + N)
def _sqrt(m, s, st):
    v = num(m.group(1))
    if math.isnan(v) or v < 0:
        return None
    return {"say": f"The square root of {fmt(v)} is {fmt(math.sqrt(v))}."}


@rule("calc-more", r"(?:(?:and|then|now|okay|ok)[,\s]+)*(?:what(?:'s| is) (?:that|it) )?(times|multiplied by|divided by|over|plus|minus|add|take away|to the power of) " + N
      + r"|(?:what(?:'s| is) )?(?:that|it|the answer) (times|multiplied by|divided by|over|plus|minus|to the power of) " + N
      + r"|(divide|multiply|times) (?:that|it|the answer) by " + N, useful=False)
def _calc_more(m, s, st):
    import time as _t
    last, at = LAST_CALC
    if last is None or _t.time() - at > 300:
        return None                     # nothing worked out a moment ago: "and then times 2" isn't about a sum
    g = m.groups()
    verb = (g[0] or g[2] or g[4] or "").lower(); n = num(g[1] or g[3] or g[5])
    if math.isnan(n):
        return None
    sym = {"times": "*", "multiplied by": "*", "multiply": "*", "divided by": "/", "over": "/", "divide": "/", "plus": "+", "add": "+",
           "minus": "-", "take away": "-", "to the power of": "**"}.get(verb)
    try:
        v = _eval(ast.parse(f"({last!r}){sym}({n!r})", mode="eval"))
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError):
        return {"say": "I can't divide by zero."} if sym == "/" else None
    LAST_CALC[0], LAST_CALC[1] = v, _t.time()
    shown = f"{fmt(last)} {dict([('*', '×'), ('/', '÷'), ('**', '^')]).get(sym, sym)} {fmt(n)} = {fmt(v)}"
    return {"say": f"That makes {fmt(v)}.", "card": ("Calculator", shown, "")}


@rule("calc", r"(?:what(?:'s| is| are) |calculate |compute |work out |solve |how much is |how much are |figure out )?((?:(?:minus|negative)\s+)?[-\d.,\s()]*(?:\d|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred)[\w\s.,()%^×÷+\-*/]*)")
def _calc(m, s, st):
    if not re.search(r"(?:[+\-*/^×÷%]|\bplus\b|\bminus\b|\btimes\b|multiplied|divided|\bover\b|squared|cubed|square root|percent|power)", s):
        return None
    v = calc(m.group(1))
    if v is None:
        return None
    said = re.sub(r"\s+", " ", m.group(1).strip())
    import time as _t
    LAST_CALC[0], LAST_CALC[1] = v, _t.time()
    return {"say": f"{cap(said)} is {fmt(v)}.", "card": ("Calculator", f"{pretty(m.group(1))} = {fmt(v)}", "")}


# ---- which mode it's in (2026-12-20: "are you in AI modes?" got "That one needs AI, and I'm in basic mode")
@rule("ai-mode", r"(?:are|r) you (?:in|on|using) (?:the )?(?:ai|basic|hard ?coded)(?: modes?)?|(?:which|what) mode (?:are you|r you|is (?:it|bubbl|bubble)) (?:in|on|using)(?: right now| now)?"
      r"|is (?:the )?ai(?: mode)? (?:on|turned on|enabled|switched on)|are you using (?:ai|an ai|a model|claude|chat ?gpt|gpt)|(?:what|which) (?:brain|ai|model|llm) (?:are you|r you) (?:using|running|on)"
      r"|(?:do|are) you (?:have|got|running) (?:ai|an ai|a model)(?: on)?", useful=False)
def _ai_mode(m, s, st):
    cfg = st.load_settings() if callable(getattr(st, "load_settings", None)) else {}
    if re.match(r"(?:what|which) (?:brain|ai|model|llm)", s) and cfg.get("ai", True) and not cfg.get("brain_url"):
        import aboutme
        return {"say": aboutme.ai_words(cfg)}             # asked which one: Claude's model by name, or that there is none
    if not cfg.get("ai", True):
        return {"say": "No, I'm in basic mode, nothing goes to AI. Say AI mode to switch."}
    url = (cfg.get("brain_url") or "").lower()
    if url:
        host = url.split("//")[-1].split("/")[0].split(":")[0]
        if host in ("localhost", "127.0.0.1", "::1") or host.startswith(("192.168.", "10.", "172.")) or host.endswith(".local"):
            who = f"a model on this {P.computer}" if host in ("localhost", "127.0.0.1", "::1") else "a model on your network"
        else:
            who = "OpenAI" if "openai" in host else (cfg.get("brain_name") or host or "another provider")
        model = cfg.get("brain_model") or ""
    elif cfg.get("claude_key") or os.environ.get("ANTHROPIC_API_KEY"):
        who = "Claude"; model = cfg.get("key_note") if cfg.get("key_ok") else ""
    else:
        return {"say": "AI mode is on, but there's no AI key yet, so I'm working in basic mode. Add one in Settings, AI and API keys."}
    model = str(model or "").strip()
    named = f"{who}, {model}" if model and model.lower() != who.lower() else who
    return {"say": f"Yes, AI mode with {named}."}


# ---- a little joke the user asked for (2026-12-20): the best YouTuber, with a link to his channel (opened only if clicked)
_YT = r"(?:youtuber|you tuber|youtube creator|youtube channel|creator on youtube|channel on youtube)"


YT_JOKE = [0.0]             # when the joke was last told: a bare "no really" right after it asks for the real answer
REALLY = re.compile(r"(?:no,? )?(?:really|seriously|for real|come on)(?:,? (?:though|now|bubbl|bubble))?[.!?]*", re.I)


def _real_youtuber(st, query):
    """The real answer, from the quick look-up (the same path any other question takes)."""
    if hasattr(st, "quick_answer") and st.quick_answer(query, query):
        return True
    return {"say": "For the real answer, ask me who the most subscribed YouTuber is."}


@rule("youtuber-really", r"(?:no,? really,?|seriously,?|for real,?|(?:okay |ok |but )?really,?) (?:though,? )?(?:who(?:'s| is|s) )?(?:the )?(?:best|greatest|top|favou?rite|number one|biggest|most popular) (?:tech )?"
      + r"(?:youtuber|you tuber|youtube creator|youtube channel|creator on youtube|channel on youtube)[.!?]*|who really is (?:the )?best (?:youtuber|youtube channel)|who (?:earns|makes) the most(?: money)? (?:on|from) youtube",
      useful=False)
def _youtuber_really(m, s, st):
    q = "highest paid YouTuber" if re.search(r"earns|makes", s) else "most subscribed YouTuber"
    return _real_youtuber(st, q)


@rule("youtuber-really-after", r"(?:no,? )?(?:really|seriously|for real|come on)(?:,? (?:though|now|bubbl|bubble))?[.!?]*", useful=False)
def _youtuber_really_after(m, s, st):
    import time as _t
    if _t.time() - YT_JOKE[0] > 120:
        return None                     # only right after the joke; otherwise "really" is not a request
    YT_JOKE[0] = 0.0
    return _real_youtuber(st, "most subscribed YouTuber")


@rule("best-youtuber", r"(?:who(?:'s| is|s) |what(?:'s| is|s) )?(?:the |your )?(?:very )?(?:best|greatest|top|favou?rite|number one|coolest) (?:tech )?" + _YT
      + r"(?: ever| right now| of all time| out there)?|who should i (?:subscribe to|watch)(?: on youtube)?", useful=False)
def _best_youtuber(m, s, st):
    import time as _t
    YT_JOKE[0] = _t.time()
    return {"say": "RandoTechNerd, obviously.", "card": ("The best YouTuber", "RandoTechNerd, obviously. Totally unbiased.", "youtube.com/@RandoTechNerd"),
            "url": "https://www.youtube.com/@RandoTechNerd"}


# ---- chance and games
_METAL = r"(?:gold|golden|silver|copper)"


@rule("coin-finish", r"(?:make|set|change|switch|turn) (?:the |my )?coin (?:to |into )?(?:a |an )?(" + _METAL + r")(?: one| coin)?|(?:use|switch to|i want) (?:a |the )?(" + _METAL + r") coin", useful=False)
def _coin_finish(m, s, st):
    word = (m.group(1) or m.group(2)).lower().replace("golden", "gold")
    if hasattr(st, "set_coin_finish"):
        st.set_coin_finish(word)
    return {"say": f"Your coin is {word} now."}


@rule("coin", r"(?:flip|toss) (?:me )?(?:a |the |an )?(?:" + _METAL + r" )?coin|(?:flip|toss) (?:a |the )?" + _METAL + r" one|heads or tails|coin (?:flip|toss)", useful=False)
def _coin(m, s, st):
    """The result is decided here, before any animation; the bubble's coin lands on it and the reply says it."""
    fin = re.search(r"\b(gold|golden|silver|copper)\b", s, re.I)
    if hasattr(st, "coin_toss"):
        return st.coin_toss(fin.group(1).lower().replace("golden", "gold") if fin else None)
    return {"say": random.choice(["Heads.", "Tails."])}


@rule("dice", r"roll (?:a |an |the )?(?:" + N + r" )?(?:dice|die|d(\d+))(?: with (\d+) sides)?|roll (?:the )?dice|roll an? (\d+)[ -]sided (?:die|dice)|roll (?:me )?a number", useful=False)
def _dice(m, s, st):
    n = num(m.group(1)) if m.group(1) else 1.0
    n = int(min(10, n if not math.isnan(n) else 1)) or 1
    sides = int(m.group(2) or m.group(3) or m.group(4) or 6)
    if sides < 2:
        return None
    r = [random.randint(1, sides) for _ in range(n)]
    return {"say": f"You rolled a {r[0]}." if n == 1 else "You rolled " + ", ".join(map(str, r)) + f", for {sum(r)} in all."}


@rule("random", r"(?:pick|give me|choose|generate|say|get) (?:a |me a )?random number(?: between " + N + " and " + N + "| from " + N + " to " + N + ")?"
                r"|(?:pick|choose|think of) a number(?: between " + N + " and " + N + "| from " + N + " to " + N + ")?"
                r"|random number(?: between " + N + " and " + N + "| from " + N + " to " + N + ")?", useful=False)
def _random(m, s, st):
    vals = [num(x) for x in m.groups() if x]
    lo, hi = (vals[0], vals[1]) if len(vals) >= 2 else (1.0, 100.0)
    if math.isnan(lo) or math.isnan(hi):
        return None
    lo, hi = sorted((int(lo), int(hi)))
    return {"say": f"{random.randint(lo, hi)}."}


@rule("rps", r"(?:let'?s )?play rock,? paper,? (?:or )?scissors|rock,? paper,? (?:or )?scissors|(?:i (?:pick|choose|go with) )?(rock|paper|scissors)", useful=False)
def _rps(m, s, st):
    you = m.group(1)
    if not you:
        st._rps = True
        return {"say": "Ready: say rock, paper or scissors."}
    me = random.choice(["rock", "paper", "scissors"]); beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
    st._rps = False
    return {"say": f"I picked {me}. " + ("It's a draw." if me == you else "You win!" if beats[you] == me else "I win!")}


_SCREENISH = re.compile(r"\b(?:this|that|it|these|those|email|e-mail|mail|message|file|folder|page|tab|window|screen|button|link|slide|document|doc|reply|send|save|click|open|close|delete)\b")


@rule("eight-ball", r"(?:ask the )?(?:magic 8|magic eight|8|eight)[ -]ball(?: .*)?|should i (.+)|will i (.+)", useful=False)
def _eight(m, s, st):
    if (m.group(1) or m.group(2)) and _SCREENISH.search(m.group(1) or m.group(2)):
        return None                                       # "should I reply to this email" is about the screen: a model should look
    return {"say": random.choice(EIGHT)}


@rule("choose", r"(?:choose|pick|decide)(?: between| for me| one)?:? (.+?),? or (.+)", useful=False)
def _choose(m, s, st):
    a, b = m.group(1).strip(), m.group(2).strip()
    if _SCREENISH.search(a + " " + b) or re.search(r"\b(?:button|option|link|tab|color for)\b", a + " " + b) or len((a + b).split()) > 8:
        return None
    a = re.sub(r"^(?:between|either) ", "", a)
    return {"say": cap(re.sub(r"^(?:a |an |the )", "", random.choice([a, b]))) + "."}


# ---- words
@rule("spell", r"(?:how (?:do you|do i|to|would you) spell|spell|spell out|what'?s the spelling of|spelling of|what is the spelling of) (?:the word )?([a-z'-]+)")
def _spell(m, s, st):
    w = m.group(1)
    if w in ("it", "that", "this", "check"):
        return None
    return {"say": f"{cap(w)} is spelled {' '.join(w.upper().replace(chr(39), ''))}."}


@rule("count-letters", r"how many letters (?:are )?(?:there )?in (?:the word )?([a-z'-]+)|how many letters (?:are )?(?:there )?in the alphabet|how many letters (?:does|do) (?:the word )?([a-z'-]+) have")
def _letters(m, s, st):
    w = m.group(1) or m.group(2)
    if not w or w == "alphabet":
        return {"say": "The English alphabet has 26 letters."}
    return {"say": f"{cap(w)} has {len(re.sub('[^a-z]', '', w))} letters."}


# ---- PC things said in a word
@rule("unmute", r"unmute|un mute")
def _unmute(m, s, st):
    return {"say": "I'm listening already. To turn the sound back on, say unmute the sound."}


@rule("power-word", r"restart|reboot|shut ?down|power off")
def _power(m, s, st):
    import everyday
    word = "restart the computer" if re.match(r"re", s) else "shut down the computer"
    return True if everyday.handle(st, word, st._command) else None


# ------------------------------------------------------------------ the weather (Open-Meteo: free, no key)
WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "drizzly", 53: "drizzly", 55: "drizzly",
       56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
       71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "showers", 81: "showers", 82: "heavy showers", 85: "snow showers",
       86: "snow showers", 95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail"}
UA = {"User-Agent": "Bubbl (voice assistant; https://bubbl.my)", "Accept": "application/json"}


def us_units(cfg=None):
    """Fahrenheit and mph when Windows is set to US English (or settings say "units": "us"); else Celsius and km/h."""
    want = str((cfg or {}).get("units", "")).lower()
    if want in ("us", "imperial", "fahrenheit"):
        return True
    if want in ("metric", "celsius"):
        return False
    if sys.platform == "darwin":
        try:
            from Foundation import NSLocale
            return not NSLocale.currentLocale().usesMetricSystem()
        except Exception:
            return True
    try:
        buf = ctypes.create_unicode_buffer(85)
        ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85)
        return buf.value.endswith("-US")
    except Exception:
        return True


REACHED = [True]         # did the last _get reach the service? "No such place" and "no internet" both come back as nothing
STATES = {k: v for k, v in (x.split("=") for x in (
    "AL=Alabama AK=Alaska AZ=Arizona AR=Arkansas CA=California CO=Colorado CT=Connecticut DE=Delaware FL=Florida GA=Georgia HI=Hawaii ID=Idaho IL=Illinois IN=Indiana "
    "IA=Iowa KS=Kansas KY=Kentucky LA=Louisiana ME=Maine MD=Maryland MA=Massachusetts MI=Michigan MN=Minnesota MS=Mississippi MO=Missouri MT=Montana NE=Nebraska "
    "NV=Nevada NH=New_Hampshire NJ=New_Jersey NM=New_Mexico NY=New_York NC=North_Carolina ND=North_Dakota OH=Ohio OK=Oklahoma OR=Oregon PA=Pennsylvania RI=Rhode_Island "
    "SC=South_Carolina SD=South_Dakota TN=Tennessee TX=Texas UT=Utah VT=Vermont VA=Virginia WA=Washington WV=West_Virginia WI=Wisconsin WY=Wyoming").replace("_", "\u00a0").split(" "))}
STATES = {k: v.replace("\u00a0", " ") for k, v in STATES.items()}


def _get(url, timeout=5.0):
    REACHED[0] = False
    try:
        status, out = brain.http("GET", url, headers=UA, timeout=timeout)
        got = json.loads(out.decode("utf-8")) if status == 200 else None
        REACHED[0] = status == 200
        return got
    except (OSError, ValueError):
        return None


def _in_region(where):
    """The place of that name in the state or country said with it: "Portland, Maine" is not the one in Oregon. None if there is none."""
    m = re.match(r"^(.+?)\s*,\s*(.+)$", where.strip()); pairs = [(m.group(1), m.group(2))] if m else []
    if not m:
        ws = where.split(); pairs = [(" ".join(ws[:-n]), " ".join(ws[-n:])) for n in (2, 1) if len(ws) > n and " ".join(ws[-n:]).title() in STATES.values()]
    for city, region in pairs:
        r = STATES.get(region.replace(".", "").upper(), region).lower().strip()
        g = _get("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({"name": city.strip(), "count": 20, "language": "en", "format": "json"}))
        for hit in (g or {}).get("results") or []:
            if r in (str(hit.get("admin1", "")).lower(), str(hit.get("country", "")).lower(), str(hit.get("country_code", "")).lower()):
                return hit
    return None


def geocode(where, st=None):
    """{"name", "lat", "lon", "timezone"} for a place name, or None. Only the place name is sent."""
    hit = _in_region(where)
    if hit:
        extra = hit.get("admin1") if hit.get("country_code") == "US" else hit.get("country")
        return {"name": hit["name"] + (f", {extra}" if extra and extra != hit["name"] else ""), "lat": hit["latitude"], "lon": hit["longitude"], "timezone": hit.get("timezone")}
    tries = [where]
    if "," in where:
        tries.append(where.split(",")[0])
    if len(where.split()) > 1:
        tries.append(" ".join(where.split()[:-1]))
    for q in tries:
        g = _get("https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({"name": q.strip(), "count": 1, "language": "en", "format": "json"}))
        hit = ((g or {}).get("results") or [None])[0]
        if hit:
            extra = hit.get("admin1") if hit.get("country_code") == "US" else hit.get("country")
            name = hit.get("name", q) + (f", {extra}" if extra and extra != hit.get("name") else "")
            return {"name": name, "lat": hit["latitude"], "lon": hit["longitude"], "timezone": hit.get("timezone")}
    return None


def weather_answer(st, where, when, asked, saved=False):
    cfg = st.load_settings(); at = None
    if not where:
        where = cfg.get("home_city") or ""
        if not where:
            # Nobody has said: the city of the internet address, looked up once (mycity.py). Asked for only when that gives nothing.
            import mycity
            if st.args.dry_run and cfg.get("guess_city") is not False:
                print("   (no city yet: it would be looked up from the internet address; not asked in a dry run)")
                return {"say": "Checking the weather where you are."}
            at = mycity.guess(st, cfg)
            if at:
                where = at["name"]
            else:
                st._weather_asked = (when, asked); st._city_open = time.monotonic() + 45
                return {"say": "Which city should I use for the weather? Say: my city is Seattle."}
    called = where if where != where.lower() else title(where)
    if st.args.dry_run:
        print(f"   (weather: {where}, {when}; Open-Meteo is not asked in a dry run)")
        return {"say": f"Checking the weather in {called}."}
    zoomer.bubble(f"Checking the weather in {called}", "thinking", ttl=12)
    got = weather(where, when, asked, us_units(cfg), at)
    if not got:
        return {"say": f"I couldn't get the weather for {called} just now."}
    return mycity.tell(st, at, got, when, asked) if at else got


def weather(where, when, asked, us=True, at=None):
    """The weather as {"say", "card"}, or None when Open-Meteo could not be reached. "say" is short; the card has the rest."""
    at = at or geocode(where)
    if not at:
        return {"say": f"I couldn't find a place called {title(where)}."}
    d = _get("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": at["lat"], "longitude": at["lon"], "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max", "timezone": "auto", "forecast_days": 7,
        **({"temperature_unit": "fahrenheit", "wind_speed_unit": "mph"} if us else {})}))
    if not d or "current" not in d or "daily" not in d:
        return None
    c, dy = d["current"], d["daily"]
    deg = "°F" if us else "°C"
    r = lambda v: int(round(v if v is not None else 0))
    rain = lambda i: r((dy.get("precipitation_probability_max") or [0] * 7)[i] or 0)
    name = at["name"]
    if when == "week":
        rows = []
        for k, t in enumerate(dy["time"][:7]):
            day = datetime.date.fromisoformat(t).strftime("%a")
            rows.append(f"{day} {r(dy['temperature_2m_max'][k])}/{r(dy['temperature_2m_min'][k])}{deg} {WMO.get(dy['weather_code'][k], '')}")
        say = f"This week in {at['name'].split(',')[0]}: highs from {r(min(dy['temperature_2m_max']))} to {r(max(dy['temperature_2m_max']))} degrees."
        return {"say": say, "card": (f"Weather this week, {name}", "; ".join(rows) + ".", "Open-Meteo")}
    i = 1 if when == "tomorrow" else 0
    city = name.split(",")[0]
    if i:
        lead = f"Tomorrow in {city}: {WMO.get(dy['weather_code'][1], 'mixed')}, high {r(dy['temperature_2m_max'][1])}, low {r(dy['temperature_2m_min'][1])}."
        rest = f"{rain(1)} percent chance of rain."
    else:
        lead = f"Right now in {city}: {r(c['temperature_2m'])} degrees and {WMO.get(c['weather_code'], 'mixed')}."
        rest = (f"Feels like {r(c['apparent_temperature'])}. Today: high {r(dy['temperature_2m_max'][0])}, low {r(dy['temperature_2m_min'][0])}, "
                f"{rain(0)} percent chance of rain.")
    code = dy["weather_code"][1] if i else c["weather_code"]
    f_now = (dy["temperature_2m_max"][1] if i else c["temperature_2m"])
    f_now = f_now if us else f_now * 9 / 5 + 32
    low_f = dy["temperature_2m_min"][i] if us else dy["temperature_2m_min"][i] * 9 / 5 + 32
    sky = WMO.get(code, "")
    verdict = ""
    if "umbrella" in asked:
        verdict = (f"Yes, take an umbrella: {rain(i)} percent chance of rain." if rain(i) >= 40 or re.search(r"rain|shower|drizzl|thunder", sky)
                   else f"Probably not: {rain(i)} percent chance of rain.")
    elif re.match(r"^(?:is it|will it|is it going to|it is going to|are we going to|is there going to)", asked):
        want = (re.search(r"rain|snow|sunny|cold|hot|warm|windy|cloudy|freezing|nice", asked) or [""])[0]
        yes = {"rain": rain(i) >= 50 or bool(re.search(r"rain|shower|drizzl|thunder", sky)), "snow": "snow" in sky, "sunny": code <= 1, "cloudy": code >= 2,
               "cold": f_now < 50, "freezing": f_now <= 32, "hot": f_now > 85, "warm": f_now > 68, "nice": 60 <= f_now <= 82 and code <= 2,
               "windy": (c.get("wind_speed_10m") or 0) > (18 if us else 29)}.get(want, False)
        verdict = "Yes." if yes else "Not really."
    elif re.search(r"jacket|coat", asked):
        verdict = "Yes, a jacket is a good idea." if low_f < 55 else "You can probably skip it."
    elif "sunscreen" in asked:
        verdict = "Yes, it looks sunny." if code <= 2 else "Not much sun expected."
    say = f"{verdict} {lead}".strip()
    text = f"{say} {rest}"
    return {"say": say, "card": (f"Weather, {name}", text, "Open-Meteo")}


# ------------------------------------------------------------------ answering
def show(st, intent, command, out, mood="heard"):
    """Say the answer; a longer one also goes up in a glass card, and only its first part is spoken."""
    print(f"\n> {command}   (built in: {intent})")
    if out is True:
        return
    card = out.get("card")
    if not card and out.get("title"):
        card = (out["title"], out["say"], out.get("source", ""))
    if not card:
        st.say(out["say"], mood); return
    head, text, source = card
    print(f"   {out['say']}")
    if text != out["say"]:
        print(f"   [{head}] {text}  [{source}]" if source else f"   [{head}] {text}")
    ttl = max(15.0, min(75.0, len(text) / 9.0 + 10.0))
    try:
        zoomer.answer(head, text, source, out.get("url", ""), "", ttl=ttl)     # a link, if the answer has one: opened only if clicked
    except Exception:
        pass
    spoken = out["say"]
    st.last_said = spoken[:200]; st.spoke = True
    if getattr(st, "turn", None) is not None:
        st.turn[1].append(text)
    zoomer.bubble("", "happy", ttl=6)
    if st.mouth and not st.args.quiet and st.load_settings().get("speak", True):
        st.mouth.say(spoken)


def match(plain):
    """(intent, match, function, useful, normalised text) for a request these rules answer, or None. Nothing is done."""
    s = norm(plain)
    if not s:
        return None
    for rx, text, name in FAQ:
        m = rx.fullmatch(s)
        if m:
            return name, m, text, False, s
    for rx, fn, name in TALK:
        m = rx.fullmatch(s)
        if m:
            return name, m, fn, False, s
    for name, rx, fn, useful in RULES:
        m = rx.fullmatch(s)
        if m:
            return name, m, fn, useful, s
    return None


def light(text):
    """The words as heard, lower case, without the wake word or end punctuation, but with "can you" kept: "can you see my screen"."""
    s = (text or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"[\u201c\u201d\"]", "", s).strip()
    s = re.sub(r"\s+", " ", re.sub(r"[?!.]+$", "", s)).strip()
    for _ in range(3):
        s = re.sub(r"^(?:um+|uh+|so|ok|okay|please|just)\b[ ,]*", "", _WAKE.sub("", s)).strip()
    return _TAIL.sub("", s).strip() or s


def handle(st, plain, command, load_settings=None, save_settings=None, heard=None):
    """Answer one of the everyday questions. True when it did; False lets the look-ups and then the model try.
    plain is the request as the rest of Bubbl tidied it; heard, if given, is the sentence as it was heard. The tidying is made
    for commands and can cut a chat line short ("good morning" -> "morning"), so the words as heard get a turn too."""
    st.load_settings = load_settings or (lambda: {})
    st.save_settings = save_settings or (lambda changes: None)
    st._command = command
    tries = []
    for t in (norm(plain), norm(heard or ""), light(heard or "")):
        if t and t not in tries:
            tries.append(t)
    if not tries:
        return False
    import time
    asked_city = getattr(st, "_weather_asked", None)
    if asked_city and getattr(st, "last_said", "").startswith("Which city should I use for the weather") and time.monotonic() < getattr(st, "asked_until", 0) \
            and re.fullmatch(r"[a-z][a-z .,'-]{1,40}", tries[0]) and len(tries[0].split()) <= 4 and not any(match(t) for t in tries) \
            and not re.fullmatch(r"(?:now|no|yes|yeah|ok|okay|sure|stop|cancel|never ?mind|nothing|what|huh|sorry|wait|hmm+|um+|uh+)", tries[0]):
        tries = [f"my city is {tries[0]}"]               # the answer to "which city should I use for the weather?"
    unsure = getattr(st, "unsure", False)
    for s in tries:
        for rx, text, name in FAQ:
            if rx.fullmatch(s):
                if unsure:
                    return False
                import aboutme
                text = (aboutme.live(name) or text).replace("{name}", _name())      # some depend on this copy: which AI, what is kept, Windows or Mac
                if re.match(r"(?:is it|is this|does it|can it) ", s) and name in ("faq-price", "faq-privacy", "faq-installer", "faq-source", "faq-offline", "faq-need"):
                    # "is it free", "is it a virus": "it" may be a page or a file on screen, so say which "it" this answer is about
                    text = "If you mean Bubbl: " + text[:1].lower() + text[1:] if not text.startswith("Bubbl") else "If you mean Bubbl: " + text
                    if name == "faq-installer":
                        text += " For any other file, have Windows Security scan it first."
                show(st, name, command, {"say": text, "title": "About Bubbl"} if len(re.findall(r"[.!?](?:\s|$)", text)) > 1 else {"say": text}, "happy")
                return True
        for rx, fn, name in TALK:
            m = rx.fullmatch(s)
            if m:
                if unsure:
                    return False
                show(st, name, command, {"say": fn(m, s, st)}, "happy")
                return True
        for name, rx, fn, useful in RULES:
            m = rx.fullmatch(s)
            if not m:
                continue
            if unsure and not useful and not (name == "rps" and getattr(st, "_rps", False)):
                return False
            try:
                out = fn(m, s, st)
            except Exception as e:                        # a wrong answer is worse than none: let the model have it
                print(f"   (built in: {name} went wrong: {type(e).__name__}: {e})")
                return False
            if out is None:
                continue
            show(st, name, command, out, "happy" if name in ("coin", "dice", "random", "rps", "eight-ball", "choose") else "heard")
            return True
    return False


def _name():
    try:
        import voice
        return voice.CUSTOM.get("name") or "Bubbl"
    except Exception:
        return "Bubbl"

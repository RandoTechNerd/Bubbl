"""Find the requests that went wrong in real use, ready to become checks.

Bubbl's dev mode writes every request to sessions/<day>/requests.jsonl: what was heard, the window in front, what it did
and what it said. This reads those files and lists the ones that look like a miss:

  - it said it could not ("I couldn't find", "I can't", "didn't", "cut off", "not exactly"...)
  - the person asked again within 45 seconds, in different words (the first try was not good enough)
  - a model was asked and it cost more than 5 cents, or the request took more than 20 seconds

Each is printed in route_check.py's format, the window in front in brackets, so it can be pasted into
tests/recording_misses.txt with an "=> what must happen" added. Nothing is run and nothing is changed.

Run:  harvest_misses.py [sessions folder] [--since 2026-12-16]
"""
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else ""
args = [a for a in sys.argv[1:] if not a.startswith("--") and a != since]
root = args[0] if args else os.path.join(os.path.dirname(HERE), "sessions")

SAID_NO = re.compile(r"\b(?:i couldn'?t|i can'?t|i could not|i cannot|didn'?t (?:work|change|open|find)|got cut off|not exactly|isn'?t open|no such|"
                     r"nothing (?:matching|happened)|left the screen unchanged|i don'?t have)\b", re.I)
STOP = set("the a an to of and my me you can could would will please it this that for in on up open close go make just like um uh".split())


def words(text):
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP}


rows = []
for path in sorted(glob.glob(os.path.join(root, "*", "requests.jsonl"))):
    day = os.path.basename(os.path.dirname(path))
    if since and day < since:
        continue
    for line in open(path, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass

found = 0
for i, r in enumerate(rows):
    did = r.get("what_it_did") or []
    front = next((d[1:-1] for d in did if d.startswith("[") and d.endswith("]")), "")
    said = " ".join(d for d in did if not d.startswith(("(", "[", ">", "->")))
    why = []
    if SAID_NO.search(said):
        why.append("said it could not")
    if r.get("error"):
        why.append("error: " + str(r["error"])[:60])
    cost = sum(float(m.group(1)) for m in re.finditer(r"about ([\d.]+) cents", " ".join(did)))
    if cost > 5:
        why.append(f"cost {cost:.1f} cents")
    if float(r.get("seconds") or 0) > 20:
        why.append(f"took {float(r['seconds']):.0f} s")
    nxt = rows[i + 1] if i + 1 < len(rows) else None
    if nxt and nxt.get("time", "")[:10] == r.get("time", "")[:10]:
        try:
            gap = (int(nxt["time"][11:13]) * 3600 + int(nxt["time"][14:16]) * 60 + int(nxt["time"][17:19])) - \
                  (int(r["time"][11:13]) * 3600 + int(r["time"][14:16]) * 60 + int(r["time"][17:19]))
        except (KeyError, ValueError):
            gap = 999
        a, b = words(r.get("command", "")), words(nxt.get("command", ""))
        if 0 <= gap <= 45 and a and len(a & b) >= max(1, min(len(a), len(b)) // 2) and r.get("command", "").strip().lower() != nxt.get("command", "").strip().lower():
            why.append(f"asked again {gap} s later: {nxt.get('command', '').lstrip(chr(1))[:60]!r}")
    if not why:
        continue
    found += 1
    print(f"# {r.get('time', '')}  {'; '.join(why)}")
    if said:
        print(f"#   it said: {said[:160]}")
    print(f"{'[' + front + '] ' if front else ''}{r.get('command', '').strip().lstrip(chr(1))} => ")
    print()
print(f"# {found} possible misses in {len(rows)} requests")

"""Webcam fun: name tags, hats and made pictures that follow a face, live, in a window of their own.

"Put a wizard hat on me", "give me a goofy hat", "next hat", "tag me as Dana", "tag us as Dana and Sam", "put a crown on the
person on the left", "make a picture of a taco and put it on my head", "put that picture on my webcam", "take it off",
"close the webcam".

This file is the part inside Bubbl: it works out what was asked, starts the window (mag/webcam_view.py, a program of its own) and
passes requests on over a connection inside this computer. No AI is needed, except Gemini when a new picture is asked for.
Every wait here has a limit, so a camera that won't open never holds Bubbl up.

It never works out who someone is: a tag says what it was told to. Frames stay in that window: not recorded, saved or sent.
The camera permission is the one eye scrolling asks for (eye_ok), asked once.
"""
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import webcam_words

save = lambda changes: None          # freefall sets this to its save_settings when it imports this module

# ------------------------------------------------------------------ what was asked
_L = r"^(?:(?:ok|okay|please|now|and|then|also|can you|could you|will you|would you|just|let'?s|go ahead and|hey bubbl|bubbl|bubble)[,]?\s+)*"
_CAM = r"(?:web ?cam(?:era)?|camera|cam|video)"
_ONCAM = r"(?:\s+(?:on|in|over|onto) (?:my |the |this )?" + _CAM + r"(?: (?:window|picture|view|feed))?)"
_HAT = r"(?P<kind>(?:[\w'-]+ ){0,4}?)(?P<noun>hats?|caps?|crowns?|beanies?|helmets?|tiaras?|rubber duck(?:y|ie)?)"
_WHO = (r"(?P<who>me|my head|myself|us|everyone|everybody|all of us|every ?body'?s heads?|them|him|her|(?:that|this) (?:person|guy|girl|one)|somebody|someone|"
        r"(?:the )?(?:person|one|guy|face|woman|man|kid) (?:on|to|at|in) the (?:far )?(?:left|right|middle|center|centre)|(?!rid\b|a\b|an\b|the\b|it\b)[A-Za-z][\w'-]*(?: (?-i:[A-Z])[\w'-]*)?(?:'s head)?)")
_GIVE = r"(?:give|get|hand|lend)"
_PUT = r"(?:put|stick|pop|add|place|drop|slap|throw|plop|slide|set)"
_PIC = r"(?:picture|image|photo|pic|drawing|sticker|gemini (?:picture|image|photo|one)|(?:picture|image|photo) from gemini|one from gemini)"
_SPOT = r"(?P<spot>(?:my |the |this )?" + _CAM + r"(?: (?:window|picture|view|feed))?|(?:the |a )?corner(?: of (?:my |the )?" + _CAM + r")?|my (?:head|face)|me|(?:next to|beside|by) me(?: on (?:my |the )?" + _CAM + r")?)"

OPEN = re.compile(_L + r"(?:open|show|start|launch|bring up|pull up|turn on|switch on)(?: me)?(?: up)? (?:my |the |a |some )?(?:web ?cam(?: (?:window|view|fun|hats?|tags?))?|camera (?:fun|hats?|window)|(?:hats?|goofy hats?|name ?tags?) (?:on|for) (?:my |the )?" + _CAM + r")$", re.I)
_TURN = re.compile(r"(?:turn|switch) on (?:my |the )?web ?cam$", re.I)                 # that one belongs to video calls (keyspeak)
CLOSE = re.compile(_L + r"(?:close|stop|shut|shut down|quit|exit|hide|end|turn off|switch off|kill)(?: down)? (?:my |the )?(?:web ?cam(?: (?:window|view|fun|hats?|thing))?|camera(?: (?:window|fun|hats?))?|bubbl webcam)$", re.I)
GIVE_HAT = re.compile(_L + r"(?:" + _GIVE + r" " + _WHO + r" (?:to wear )?(?:an? |another |some |the |one of those )?" + _HAT + r"|" + _PUT + r" (?:an? |another |some |the )?" + _HAT.replace("kind", "kind2").replace("noun", "noun2")
                      + r"(?: right)? (?:on|onto|on top of) " + _WHO.replace("who", "who2") + r"|(?:i (?:want|need|wanna|would like|'d like)|i'd like)(?: to (?:wear|try(?: on)?))? (?:an? |another |some )?" + _HAT.replace("kind", "kind3").replace("noun", "noun3")
                      + r")" + _ONCAM + r"?$", re.I)
SWAP_HAT = re.compile(_L + r"(?:(?:change|switch|swap|turn|make) (?:the |my |that |this |it|his |her |their )?(?:hats? )?(?:in)?(?:to |for |with )?(?:an? |the )?" + _HAT + r"|(?:try|do|wear|use|how about) (?:an? |the )?" + _HAT.replace("kind", "kind2").replace("noun", "noun2") + r")$", re.I)
NEXT_HAT = re.compile(_L + r"(?:(?:try |show me |give me |do )?(?:the )?(?:next|another|a different|a new|different) hat|(?:change|switch|swap) (?:the |my )?hats?|try (?:another|a different|the next) one)$", re.I)
LIST_HATS = re.compile(_L + r"(?:(?:what|which) (?:kinds? of )?hats (?:do you have|are there|have you got|can (?:i|you) (?:wear|have|try|do|put on(?: me)?))|(?:list|show me) (?:the |your |all the )?hats)$", re.I)
TAG = re.compile(_L + r"(?:(?:tag|label|name ?tag) " + _WHO + r"(?:,? (?:as|with|called|named|is|that says|saying))? (?P<names>.+?)"
                 r"|" + _PUT + r" (?:an? |the |some )?(?:name ?tags?|name|tags?) on " + _WHO.replace("who", "who2") + _ONCAM + r"?,? (?:that says?|saying|says|as|with(?: the)?(?: names?| words?)?|for|:) ?(?P<names2>.+?)"
                 r"|" + _GIVE + r" " + _WHO.replace("who", "who3") + r" (?:an? |the |some )?(?:name ?tags?|tags?),? (?:that says?|saying|says|with(?: the)?(?: names?| words?)?|for|as|:) ?(?P<names3>.+?)"
                 r"|(?:my )?name ?tag:? ?(?:says |that says |as )?(?P<names4>.+?))" + _ONCAM + r"?$", re.I)
TAG_AS = re.compile(r"\b(?:as|called|named|says?|saying|with|for|is)\b|:", re.I)
TAG_WHOM = re.compile(_L + r"(?:(?:tag|label|name) (?P<who>me|us|everyone|everybody|somebody|someone|(?:the )?(?:people|person|faces?)|(?-i:[A-Z])[\w'-]*)" + _ONCAM + r"|" + _PUT + r" (?:an? |the |some )?(?:name ?tags?) on (?P<who2>me|us|everyone|somebody|someone|it|(?:the )?(?:people|person|faces?))" + _ONCAM + r"?|" + _GIVE + r" me an? (?:name ?tag))$", re.I)
PEOPLE_AS = re.compile(_L + r"(?:label|tag|name)(?: all)?(?: of)? (?:the )?(?:people|persons|faces|folks|guys|everyone|everybody)" + _ONCAM + r"?,? (?:as|called|named|from left to right as|left to right as) (?P<names>.+)$", re.I)
PUT_PIC = re.compile(_L + r"(?:" + _PUT + r"|show|use|wear) (?:(?:the|that|this|my|a|last|the last|it|that one|your)(?: (?:last|same|new))?(?: " + _PIC + r")?(?: (?:from gemini|you (?:just )?made|we (?:just )?made|i (?:just )?made))?) (?:on|onto|over|in|to|as|up on)?\s*(?:top of )?" + _SPOT + r"$", re.I)
AS_HAT = re.compile(_L + r"(?:use|put|wear|make|turn) (?:the|that|this|my|it)(?: last)?(?: " + _PIC + r")? (?:on )?(?:as |into )?a (?P<as>hat|mask)$", re.I)
MAKE_PIC = re.compile(_L + r"(?:make|create|generate|draw|get|show|have gemini (?:make|draw))(?: me)? (?:an? |some |the |another )?(?:gemini )?(?:picture|image|photo|drawing|sticker|cartoon|pic)s? (?:of |showing |with )?(?P<what>.+?),? (?:and |then |and then )(?:then )?" + _PUT + r" (?:it|that|them|the (?:picture|image)) (?:up )?(?:on|onto|over|in)?\s*(?:top of )?" + _SPOT + r"$"
                      r"|" + _L + _PUT.replace("(?:", "(?:generate|make|draw|", 1) + r" (?:an? |some )?(?:gemini )?(?:picture|image|photo|drawing|sticker|cartoon) of (?P<what2>.+?) (?:on|onto|over|in)\s*(?:top of )?" + _SPOT.replace("spot", "spot2") + r"$", re.I)
_WORN = r"(?:the |my |his |her |their |that |this |all the )?(?:(?:[\w'-]+ ){0,2}hats?|crown|beanie|cap|duck|name ?tags?|tags?|" + _PIC + r"s?|mask)"
_THAT = r"(?:it|that|this|them|those|these|that thing|everything|it all|all of it|all of that|all of them)"
_FROM = r"(?: (?:from|off|of)(?: of)? (?P<who%s>me|my (?:head|face)|us|everyone|him|her|them|(?-i:[A-Z])[\w'-]*))?"
# "It" and "that" only with taking off: "delete that" and "remove it" are about whatever is being worked on, webcam window open or not.
OFF = re.compile(_L + r"(?:(?:take|get|pull) (?P<thing>" + _WORN + "|" + _THAT + r") (?:off|away)(?: (?:of )?(?P<who1>me|my (?:head|face)|us|everyone|him|her|them|(?-i:[A-Z])[\w'-]*))?|take off (?P<thing2>" + _WORN + "|" + _THAT + ")" + _FROM % 2
                 + r"|(?:take (?:away|down)|remove|clear|lose|ditch|get rid of|drop|delete) (?P<thing3>" + _WORN + ")" + _FROM % 3 + r"|no (?:more )?(?P<thing4>hats?|name ?tags?)|take (?P<thing5>" + _WORN + r") down)" + _ONCAM + r"?$"
                 + "|" + _L + r"(?P<all>(?:clear|reset) (?:my |the )?web ?cam)$", re.I)
SIZE = re.compile(_L + r"make (?:the |my |that )?(?P<what>hat|crown|picture|image|photo|sticker|duck) (?:a (?:bit|little) )?(?P<how>bigger|larger|smaller|tinier)$|" + _L + r"(?P<how2>bigger|smaller) (?P<what2>hat|picture)$", re.I)
_NOT_NAMES = re.compile(r"^(?:all |the |everything|every|what)?\s*(?:things?|objects?|stuff|items?|buttons?|parts?|screen|page|axis|axes|this|that|it|column|row|chart|diagram|cell|box|file|folder|e?mails?|photos?|everything)\b", re.I)
_AI_HINT = "For any other, say: make a picture of a flamingo hat and put it on my head."


def _whom(words, named=True):
    w = re.sub(r"'s head$", "", (words or "me").strip(), flags=re.I); low = w.lower()
    side = re.search(r"\b(left|right|middle|center|centre)$", low)
    if side and " " in low: return "middle" if side.group(1).startswith(("mid", "cent")) else side.group(1)
    if low in ("me", "my head", "my face", "myself", "him", "her", "somebody", "someone", "it") or re.match(r"^(?:that|this) (?:person|guy|girl|one)$|^(?:the )?(?:person|face)$", low): return "me"
    if low in ("us", "everyone", "everybody", "all of us", "them") or re.match(r"every ?body|^(?:the )?(?:people|faces)$", low): return "all"
    return w[:1].upper() + w[1:]


def _named(who):
    """Is this somebody's name (not me, everyone, or a side)?"""
    return who not in ("me", "all", "left", "right", "middle")


def _names(words):
    """'dana and Sam' -> ['Dana', 'Sam']"""
    out = [n.strip(" .\"'") for n in re.split(r"\s*(?:,\s*(?:and\s+)?|\band\b|&)\s*", re.sub(r"^(?:name|names|is)\s+", "", words.strip(), flags=re.I))]
    return [n if n != n.lower() else " ".join(w[:1].upper() + w[1:] for w in n.split()) for n in out if n]


def _kind(kind, noun):
    n = noun.lower().rstrip("s"); words = kind.strip()
    if n in ("crown", "tiara"): words += " crown"
    elif n == "beanie": words += " beanie"
    elif n.startswith("rubber duck"): words = "duck"
    elif n in ("cap", "helmet") and webcam_words.kind_of(words) in (None, ""): return None
    return webcam_words.kind_of(words)


def _spot(words):
    w = (words or "").lower()
    return "corner" if "corner" in w else "head" if "head" in w else "face" if "face" in w else "beside"


def _one(p, up):
    """One request, as {"op": ...}, or None. up: the webcam window is open, so short phrases ("take it off") mean it."""
    if OPEN.match(p) and not (_TURN.search(p) and not up): return {"op": "show"}
    if up and CLOSE.match(p): return {"op": "close"}
    if LIST_HATS.match(p): return {"op": "list"}
    if up and NEXT_HAT.match(p): return {"op": "next"}
    m = MAKE_PIC.match(p)
    if m:
        spot = m.group("spot") or m.group("spot2")
        return {"op": "make", "what": (m.group("what") or m.group("what2")).strip(" ,"), "place": _spot(spot), "who": "me"}
    m = AS_HAT.match(p)
    if m: return {"op": "picture", "place": "head" if m.group("as").lower() == "hat" else "face", "who": "me"}
    m = GIVE_HAT.match(p)
    if m:
        kind = _kind(m.group("kind") or m.group("kind2") or m.group("kind3") or "", m.group("noun") or m.group("noun2") or m.group("noun3"))
        who = _whom(m.group("who") or m.group("who2")); oncam = bool(re.search(_ONCAM + r"$", p, re.I))
        if (kind is None or _named(who) or re.search(r"\b(?:him|her|them|it)\b", p, re.I)) and not (up or oncam): return None       # not surely about the webcam
        return {"op": "hat", "kind": kind, "who": who}
    if up:
        m = SWAP_HAT.match(p)
        if m: return {"op": "hat", "kind": _kind(m.group("kind") or m.group("kind2") or "", m.group("noun") or m.group("noun2")), "who": "me"}
        m = PEOPLE_AS.match(p)
        if m: return {"op": "tag", "who": "all", "names": _names(m.group("names"))}
    if up and re.search(r"^(?:tag|name ?tag) (?:me|us|them|him|her)$", p, re.I): return {"op": "tag", "who": "me", "names": []}        # asks for the name
    m = TAG_WHOM.match(p)
    if m:
        w = m.group("who") or m.group("who2") or "me"; who = _whom(w)
        if w.lower() in ("people", "the people", "faces", "the faces", "everyone", "everybody") and not up: return None          # labels over the screen, as before
        return {"op": "tag", "who": "me", "names": [who]} if _named(who) else {"op": "tag", "who": who, "names": []}
    m = TAG.match(p)
    if m:
        w = m.group("who") or m.group("who2") or m.group("who3") or "me"; names = m.group("names") or m.group("names2") or m.group("names3") or m.group("names4") or ""
        said = m.group("names") is None or bool(TAG_AS.search(p[:m.start("names")])); who = _whom(w); oncam = bool(re.search(_ONCAM + r"$", p, re.I))
        if not said or _NOT_NAMES.match(names) or _NOT_NAMES.match(w): return None
        if _named(who) and not (oncam and up): return None
        if not (up or oncam or m.group("names") is None or who in ("me", "all")): return None
        if m.group("names") is not None and not re.match(_L + r"(?:tag|name ?tag)\b", p, re.I) and not (up or oncam): return None      # "label me as ..." could be anything
        if m.group("who") and w.lower() in ("them", "him", "her", "everyone", "everybody") and not (up or oncam): return None
        got = _names(names)
        return {"op": "tag", "who": "all" if len(got) > 1 else who, "names": got} if got else None
    m = PUT_PIC.match(p)
    if m:
        spot = m.group("spot").lower()
        if spot in ("the corner", "corner", "a corner") and not up: return None
        if re.search(r"\b(?:camera|video)\b", spot) and not (up or re.search(_PIC, p, re.I)): return None
        return {"op": "picture", "place": _spot(spot), "who": "me"}
    if up:
        m = SIZE.match(p)
        if m:
            what = (m.group("what") or m.group("what2")).lower()
            return {"op": "size", "what": "hat" if what in ("hat", "crown", "duck") else "picture", "up": (m.group("how") or m.group("how2")).lower() in ("bigger", "larger")}
        m = OFF.match(p)
        if m:
            t = next((m.group(g) for g in ("thing", "thing2", "thing3", "thing4", "thing5") if m.group(g)), "").lower(); w = m.group("who1") or m.group("who2") or m.group("who3")
            what = "all" if m.group("all") or re.search(r"\ball\b|every|^th(?:em|ose|ese)$", t) and not re.search(r"\bhats?\b|tag|" + _PIC, t) else "hat" if re.search(r"\b(?:hats?|crown|beanie|cap|duck)\b", t) \
                else "tag" if "tag" in t else "picture" if re.search(_PIC + r"|mask", t) else "last"
            who = _whom(w) if w else "me"
            return {"op": "off", "what": what, "who": who if _named(who) else "me"}
    return None


def parse(plain, up=False):
    """The requests in a phrase, or [] when it isn't about the webcam: "give me a crown and tag me as Dana" is two."""
    p = plain.strip(" .?!,")
    if len(p) > 200: return []
    whole = _one(p, up)
    if whole and whole["op"] in ("make", "list", "show", "close"): return [whole]
    bits = [b for b in re.split(r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\band then\b|\bthen\b|\band\b)\s*", p, flags=re.I) if b]
    if len(bits) > 1:
        got = [_one(b, up) or _one("put " + b, up) for b in bits]
        if all(got): return got
    return [whole] if whole else []


# ------------------------------------------------------------------ the window, seen from here
class Window:
    """The webcam window's program: started, asked things, closed. Every call comes back within its limit."""

    def __init__(self):
        self.proc = self.sock = None; self.state = {}; self.lock = threading.Lock(); self.answers = {}; self.n = 0; self.came = threading.Condition(); self.log = ""

    def up(self):
        return self.sock is not None and self.proc is not None and self.proc.poll() is None

    def start(self, limit=30.0, extra=()):
        """Open it and wait until it answers. Returns '' or why not."""
        if self.up(): return ""
        self.stop(); self.state = {}
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM); word = secrets.token_hex(16)
        try:
            srv.bind(("127.0.0.1", 0)); srv.listen(1); srv.settimeout(0.25)
            here = os.path.dirname(os.path.abspath(__file__))
            if getattr(sys, "frozen", False):
                cmd, cwd = [sys.executable, "--webcam"], os.path.dirname(sys.executable)
            else:
                quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                cmd, cwd = [quiet if os.path.exists(quiet) else sys.executable, os.path.join(os.path.dirname(here), "mag", "webcam_view.py")], here
            self.log = os.path.join(tempfile.gettempdir(), "bubbl-webcam.log")                       # words only, never a picture; overwritten each time
            try: out = open(self.log, "wb")
            except OSError: out = open(os.devnull, "wb")
            with out:
                self.proc = subprocess.Popen(cmd + list(extra), cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=dict(os.environ, BUBBL_WEBCAM_PORT=str(srv.getsockname()[1]), BUBBL_WEBCAM_WORD=word, PYTHONIOENCODING="utf-8"),
                                             creationflags=0x08000000 if sys.platform == "win32" else 0)
            end = time.monotonic() + limit
            while time.monotonic() < end:
                try: s, _ = srv.accept()
                except (socket.timeout, TimeoutError):
                    if self.proc.poll() is not None: return self._why()
                    continue
                s.settimeout(5.0); f = s.makefile("r", encoding="utf-8")
                try: hello = json.loads(f.readline(200) or "{}")
                except (OSError, ValueError): hello = {}
                if not isinstance(hello, dict) or not secrets.compare_digest(str(hello.get("hello", "")), word):
                    s.close(); continue                              # something else on this computer knocked: not ours
                s.settimeout(None); self.sock = s
                threading.Thread(target=self._listen, args=(s, f), daemon=True, name="webcam").start()
                return ""
            self.stop(); return "the webcam window took too long to open"
        except OSError as e:
            self.stop(); return f"the webcam window would not start ({type(e).__name__})"
        finally:
            srv.close()

    def _why(self):
        code = self.proc.returncode; self.proc = None
        if code == 3: return "the webcam add-on isn't installed (pip install mediapipe opencv-python)"
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f: last = ([ln.strip() for ln in f if ln.strip()] or [""])[-1]
        except OSError: last = ""
        print(f"   (webcam: the window ended with {code}: {last[:200]})")
        return "the webcam window closed as it opened"

    def _listen(self, s, f):
        try:
            for line in f:
                try: msg = json.loads(line)
                except ValueError: continue
                with self.came:
                    if msg.get("id") is not None: self.answers[msg["id"]] = msg
                    elif msg.get("event") == "state": self.state = msg
                    self.came.notify_all()
        except (OSError, ValueError):
            pass
        with self.came:
            if self.sock is s: self.sock = None
            self.came.notify_all()
        try: s.close()
        except OSError: pass

    def ask(self, op, limit=6.0):
        """Pass a request on. Returns (worked, words)."""
        with self.lock: self.n += 1; n = self.n
        s = self.sock
        if s is None: return False, "The webcam window is closed."
        try: s.settimeout(None); s.sendall((json.dumps(dict(op, id=n)) + "\n").encode("utf-8"))
        except OSError: return False, "The webcam window is closed."
        with self.came:
            self.came.wait_for(lambda: n in self.answers or self.sock is not s, timeout=limit)
            a = self.answers.pop(n, None)
        if a is None: return False, "The webcam window isn't answering." if self.up() else "The webcam window closed."
        return bool(a.get("ok")), a.get("say", "")

    def settle(self, limit=12.0):
        """Wait until the camera shows something or has clearly failed. Returns the window's own words when there is a problem."""
        ready = lambda: self.sock is None or self.state.get("camera") in ("on", "none", "lost")
        with self.came: self.came.wait_for(ready, timeout=limit)
        return "" if self.state.get("camera") == "on" else self.state.get("words", "") if self.sock is not None else "The webcam window closed."

    def stop(self, limit=5.0):
        """Close it, and make sure: asked first, then made to. The camera goes with it."""
        p, s = self.proc, self.sock
        if s is not None: self.ask({"op": "close"}, 1.5)
        if s is not None:
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.sock = None
        if p is not None:
            try: p.wait(limit if s is not None else 0.2)
            except subprocess.TimeoutExpired:
                p.kill()
                try: p.wait(3.0)
                except subprocess.TimeoutExpired: pass
        self.proc = None


WINDOW = Window(); _BUSY = threading.Lock()


def _open():
    return WINDOW.up() or _BUSY.locked()          # (locked: it is just opening)


def wanted(plain):
    return bool(parse(plain, _open()))


def _settings():
    try:
        import images
        return images._settings()
    except Exception:
        return {}


def _say_op(o):
    return {"hat": lambda: f"hat: {o.get('kind') or ('not one of mine' if o.get('kind') is None else 'any')} on {o['who']}", "tag": lambda: f"tag: {', '.join(o['names']) or 'asks the name'} on {o['who']}",
            "picture": lambda: f"picture: {o['place']}", "make": lambda: f"make a picture of {o['what'][:40]}, {o['place']}", "off": lambda: f"take off: {o['what']}", "size": lambda: f"{o['what']} {'bigger' if o['up'] else 'smaller'}"}.get(o["op"], lambda: o["op"])()


def hat_list():
    n = list(webcam_words.NAMES.values()); return ", ".join(n[:-1]) + " and " + n[-1]


def cmd(st, plain, command):
    """True when this was a webcam request (handled here). Anything slow happens on a thread of its own."""
    ops = parse(plain, _open())
    if not ops: return False
    print(f"\n> {command}   (webcam: {'; '.join(_say_op(o) for o in ops)})")
    if st.args.dry_run: return True
    if ops[0]["op"] == "list":
        st.say(f"I have {hat_list()}. " + _AI_HINT, "happy"); return True
    if ops[0]["op"] == "close":
        def shut():
            got = _BUSY.acquire(timeout=45.0)
            try: WINDOW.stop()
            finally: got and _BUSY.release()
            st.say("The webcam is closed.", "happy")                  # said once it is so
        threading.Thread(target=shut, daemon=True, name="webcam request").start(); return True
    unknown = [o for o in ops if o["op"] == "hat" and o["kind"] is None]
    if unknown:
        st.say(f"I don't have that hat. I have {hat_list()}. " + _AI_HINT, "heard"); return True
    if any(o["op"] == "tag" and not o["names"] for o in ops):
        st.say("What should the tag say? Say: tag me as, and the name.", "heard"); return True
    if any(o["op"] == "picture" for o in ops):
        import images
        path = images.latest()
        if not path:
            st.say("There's no picture yet. Say: make a picture of a taco and put it on my head.", "heard"); return True
        for o in ops:
            if o["op"] == "picture": o["path"] = path
    if any(o["op"] == "make" for o in ops):
        import images
        if not images.ready():
            st.say("Making a new picture needs a Google Gemini key. Paste it in Settings, under AI services, Images key. The hats work without one.", "heard"); return True
    if not WINDOW.up():
        eyes = getattr(st, "eyes", None)
        if eyes is not None and getattr(eyes, "running", False):
            st.say("Your eyes are using the camera. Say turn off eye scrolling, then ask me again.", "heard"); return True
        if not _settings().get("eye_ok"):
            if not st.confirm("your webcam, live in a window here: the pictures stay in that window, never saved or sent"):
                st.say("Okay, the camera stays off.", "heard"); return True
            save({"eye_ok": True})
    threading.Thread(target=_carry_out, args=(st, ops), daemon=True, name="webcam request").start()
    st.acted = True
    return True


def _carry_out(st, ops):
    if not _BUSY.acquire(timeout=45.0):
        st.say("The webcam is still busy with the last thing you asked.", "sad"); return
    try:
        fresh = not WINDOW.up()
        if fresh:
            st.say("Opening your webcam.", "working")
            why = WINDOW.start()
            if why:
                st.say(f"I couldn't open the webcam: {why}.", "sad"); return
        said = []; ok = True
        for o in ops:
            if o["op"] == "make": continue
            good, words = WINDOW.ask(o); ok = ok and good
            if words: said.append(words)
        problem = WINDOW.settle() if fresh else ""
    except Exception as e:
        print(f"   (webcam: {type(e).__name__}: {e})"); st.say("That didn't work.", "sad"); return
    finally:
        _BUSY.release()
    if problem:
        st.say(problem, "sad"); return
    if fresh and ok:                                             # the first words were said before the camera was on: say what is so now
        said = ["Here you are. Say next hat, or take it off."] if any(o["op"] == "hat" for o in ops) else ["Here's your webcam. Say give me a goofy hat, or tag me as, and a name."] if ops[0]["op"] == "show" else ["Here you are."]
    make = next((o for o in ops if o["op"] == "make"), None)
    if make: _make(st, make)
    elif said: st.say(" ".join(said), "happy" if ok else "sad")


def _make(st, o, limit=170.0):
    """A new picture from Gemini, then on the webcam. The webcam keeps going meanwhile."""
    import images
    st.say("Gemini is making the picture. The webcam carries on.", "working"); got = []
    what = re.sub(r"^(?:an?|some|the)\s+", "", o["what"], flags=re.I)
    prompt = f"A sticker of {what}, one single object, whole and centred, straight on, on a completely plain solid white background, with no shadow, no border and no words."
    t = threading.Thread(target=lambda: got.append(images.generate(prompt, save=save)), daemon=True, name="webcam picture"); t.start()
    end = time.monotonic() + limit
    while t.is_alive() and time.monotonic() < end and WINDOW.up(): t.join(0.5)
    if not WINDOW.up():
        st.say("You closed the webcam, so the picture stays in Pictures.", "heard"); return
    path, words = got[0] if got else (None, "Gemini took too long" if t.is_alive() else "something went wrong")
    if not path:
        st.say(f"I couldn't make that picture: {words}.", "sad"); return
    ok, said = WINDOW.ask({"op": "picture", "path": path, "place": o["place"], "who": o["who"]}, 10.0)
    st.say(said or "Here it is.", "happy" if ok else "sad")

"""The prompter, the part inside Bubbl: "pull up the Word document printer review", "put my script in the prompter", "put the
prompter on the other screen", "make it bigger", "go back a bit", "close the prompter".

It finds the document by name, takes the words out (prompter_text.py), shows them in a window that is a program of its own
(mag/prompter_view.py), and moves it along as the person reads, from the same words Bubbl hears anyway. No AI. If that window
hangs or is closed, nothing here waits for it.
"""
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import prompter_text

save = lambda changes: None          # freefall sets these two when it imports this module
load = lambda: {}
SCRIPTS = (".docx", ".doc", ".odt", ".rtf", ".pages", ".pdf", ".txt", ".md")
WORD = (".docx", ".doc")

# ------------------------------------------------------------------ what was asked
_L = r"^(?:(?:ok|okay|please|now|and|then|also|can you|could you|will you|would you|just|let'?s|go ahead and|hey|hey bubbl|bubbl|bubble)[,]?\s+)*"
_P = r"(?:the |my |a |that |your )?(?:tele ?)?prompt(?:er|or)(?: (?:window|text|words|script|screen))?"
_DOC = r"(?:(?:ms |microsoft )?word (?:document|doc|file)|document|doc|script|file|text file|pdf|notes)"
_TAIL = r"[ .?!]*$"
CLOSE = re.compile(_L + r"(?:close|hide|quit|exit|turn off|shut|end|stop using|put away|get rid of)(?: down)? " + _P + _TAIL, re.I)
CLIP = re.compile(_L + r"(?:put|paste|load|show|open|use) (?:my |the )?(?:clipboard|what i(?: just)? copied|copied text)(?: up)? (?:in|into|on|in to|as) " + _P + _TAIL, re.I)
INTO = re.compile(_L + r"(?:put|pull up|load|open|show(?: me)?|bring up|send|read|use|get)(?: up)? (?P<what>.+?)(?: up)? (?:in|into|on|onto|in to|to|as|with|using) " + _P + r"(?: (?:on|onto) (?P<screen>.+?))?" + _TAIL, re.I)
FOR = re.compile(_L + r"(?:open|start|show|pull up|bring up|turn on|set up)(?: me)?(?: up)? " + _P + r" (?:for|with|from|using) (?P<what>.+?)" + _TAIL, re.I)
PULL = re.compile(_L + r"(?P<verb>pull up|bring up|open|show(?: me)?|load|get)(?: up)? (?:the |my |a |this |that )*(?:(?:ms |microsoft )?word (?:document|doc|file)|(?P<script>(?:video |youtube )?script))(?P<mid> (?:called|named|titled|for|about))? (?P<what>.+?)" + _TAIL
                  + "|" + _L + r"(?P<verb2>pull up|bring up|open|show(?: me)?|load|get)(?: up)? (?:the |my |a |this |that )?(?P<what2>.+?) (?:(?:ms |microsoft )?word (?:document|doc|file)|(?P<script2>(?:video |youtube )?script))" + _TAIL, re.I)
PULL_THIS = re.compile(_L + r"(?P<verb>pull up|bring up|load|open|get) (?:this|my|the|that) (?:(?:ms |microsoft )?word (?:document|doc|file)|script)(?: (?:in|into|on|as|to) " + _P + r")?" + _TAIL, re.I)
OPEN = re.compile(_L + r"(?:open|start|show|pull up|bring up|turn on|launch|bring back|reopen)(?: me)?(?: up)? " + _P + r"(?: (?:again|back))?" + _TAIL, re.I)
_IT = r"(?:it|this|that|them|" + _P + r"|(?:the |my )?(?:script|words|text|letters|font|page|teleprompter))"
SCREEN = re.compile(_L + r"(?:(?:put|move|send|show|throw|bring|open|drag|have|get) " + _IT + r"(?: up| over)? (?:on|onto|to|over to|over on|up on|in)(?: (?:the|my|a|an))? (?P<w>(?:other|second|third|fourth|next|different|left|right|top|bottom|main|primary|first|another|big|streaming|this)(?: hand)?|laptop'?s?)(?: (?:one|side))? ?(?:screen|monitor|display)?s?(?: too| as well)?"
                    r"|(?:put|move|send|show|throw|bring|open) " + _IT + r" (?:on|onto|to|over to) (?:screen|monitor|display) (?:number )?(?P<n>\d|one|two|three|four))" + _TAIL, re.I)
FILL = re.compile(_L + r"(?:(?:make|put) " + _IT + r" (?:in )?(?:full ?screen|fill the (?:screen|whole screen))|(?:full ?screen|fill the screen with) (?:the )?(?:prompter|script|it)|(?P<no>(?:make " + _IT + r" (?:a )?(?:small(?:er)? )?window(?: again)?|(?:exit|leave|stop|no) full ?screen)))" + _TAIL, re.I)
PLAY = re.compile(_L + r"(?:(?:start|resume|continue|carry on|keep|go on)(?: with)?(?: " + _IT + r")?(?: (?:scrolling|moving|rolling))|(?:start|resume|unpause|continue|play|go with) (?:the )?(?:prompter|script)|scroll (?:the )?(?:prompter|script|words))" + _TAIL, re.I)
WAIT = re.compile(_L + r"(?:(?:pause|stop|hold|freeze|wait)(?: " + _IT + r")?(?: (?:scrolling|moving|rolling))|(?:pause|hold|freeze|stop) (?:the )?(?:prompter|script)|hold it there)" + _TAIL, re.I)
SPEED = re.compile(_L + r"(?:(?:make |scroll |move |go |have )?(?:" + _IT + r" )?(?:scroll |go |move )?(?:a (?:bit|little|lot) )?(?P<how>faster|slower|quicker)(?: please)?|(?P<how2>speed|slow) (?:" + _IT + r" )?(?:up|down)(?: a (?:bit|little))?)" + _TAIL, re.I)
PACE = re.compile(_L + r"(?:(?:scroll|move|run|set|make|have)(?: (?:" + _IT + r"))?(?: (?:scroll|go|move|run))?(?: by itself| on its own)?(?: at| to)? (?P<n>\d{2,3}) words (?:a|per) minute|(?:make |have )?" + _IT + r" (?:scroll|move|run|go) (?:by itself|on its own|at a steady (?:speed|pace))|scroll (?:it |the prompter |the script )?(?:by itself|on its own|automatically)|(?:stop|don'?t) follow(?:ing)? (?:my voice|me))" + _TAIL, re.I)
FOLLOW = re.compile(_L + r"(?:(?:make |have )?(?:" + _IT + r" )?follow (?:my voice|me|along|what i say|me as i (?:read|talk|speak))(?: again)?|scroll (?:as|when|while) i (?:talk|speak|read)|listen and scroll)" + _TAIL, re.I)
SIZE = re.compile(_L + r"(?:make |have )?(?:" + _IT + r" )?(?:a (?:bit|little|lot) )?(?P<how>bigger|larger|smaller)(?: (?:words|text|letters|font))?" + _TAIL, re.I)
MIRROR = re.compile(_L + r"(?:(?P<no>un-?mirror|stop mirroring|don'?t mirror)|mirror|flip|reverse)(?: " + _IT + r")?" + _TAIL, re.I)
BACK = re.compile(_L + r"(?:(?:go|scroll|move|jump|take me) (?P<d>back|up|down|forward|ahead)(?: (?:a (?:bit|little|few lines)|(?:one|two|three|a|\d+) (?:lines?|paragraphs?)))?(?: (?:in|on) (?:the )?(?:prompter|script))?|(?P<skip>skip (?:ahead|forward|this (?:bit|part|line|paragraph))|next (?:line|paragraph)))" + _TAIL, re.I)
TOP = re.compile(_L + r"(?:(?:go|scroll|take me|jump|back)(?: back)? to the (?:top|start|beginning)|(?:start|restart) (?:" + _IT + r" )?(?:over|again|from the (?:top|start|beginning))|restart (?:the )?(?:prompter|script))(?: (?:of|in|on) (?:the )?(?:prompter|script))?" + _TAIL, re.I)
GOTO = re.compile(_L + r"(?:go|skip|jump|scroll|take me)(?: back| ahead| down| up)? to (?:where (?:it says|i say)|the (?:part|bit|line|paragraph|section) (?:about|where i (?:say|talk about)|where it says|that says|on|with)) (?P<w>.+?)" + _TAIL, re.I)
WHERE = {"other": "other", "another": "other", "different": "other", "next": "other", "second": "2", "third": "3", "fourth": "4", "first": "1", "main": "main", "primary": "main", "this": "main", "laptop": "main", "laptops": "main", "left": "left", "right": "right", "top": "top", "bottom": "bottom", "big": "other", "streaming": "other", "one": "1", "two": "2", "three": "3", "four": "4"}
_NOT_DOC = re.compile(r"^(?:it|this|that|these|them|me|up|something|anything|the words|the text)$", re.I)


def which_screen(m):
    w = (m.group("n") or re.sub(r"[^a-z ]", "", m.group("w").lower()).split()[0]).lower()
    return WHERE.get(w, w)


def _clean(what):
    w = re.sub(r"^(?:up |the |my |this |that |a )*(?:(?:" + _DOC + r")\b(?: (?:called|named|titled|for|about))?\s*)?", "", what.strip(" \"'\u201c\u201d.,"), flags=re.I)
    w = re.sub(r"\s+(?:" + _DOC + r")$", "", w, flags=re.I); return w.strip(" \"'\u201c\u201d.,")


def parse(plain, up=False):
    """(what, details) or (None, None). up: the prompter is open, so short phrases ("make it bigger") mean it."""
    p = " ".join((plain or "").replace(",", " ").split()).strip(" .?!")
    if not p or len(p) > 200: return None, None
    named = bool(re.search(r"\bprompt(?:er|or)\b", p, re.I))
    if CLOSE.match(p): return "close", {}
    if CLIP.match(p): return "clip", {}
    m = SCREEN.match(p)
    if m and (named or up): return "screen", {"which": which_screen(m)}
    if named or up:
        for what, rx in (("fill", FILL), ("play", PLAY), ("wait", WAIT), ("pace", PACE), ("follow", FOLLOW), ("top", TOP), ("goto", GOTO), ("mirror", MIRROR), ("speed", SPEED), ("size", SIZE), ("back", BACK)):
            m = rx.match(p)
            if m and what == "back" and not named and len(p.split()) < 3 and m.group("d"): continue            # "go back" alone is about the app in front
            if m: return what, m.groupdict()
    if OPEN.match(p): return "open", {}
    m = PULL_THIS.match(p)
    if m and (named or m.group("verb").lower() in ("pull up", "bring up")): return "this", {"named": named, "script": bool(re.search(r"\bscript\b", p, re.I))}
    for rx in (INTO, FOR):
        m = rx.match(p)
        if m:
            w = _clean(m.group("what")); sc = m.groupdict().get("screen"); s = re.search(r"\b(other|another|second|third|left|right|main|top|bottom)\b", sc or "", re.I)
            if not w or _NOT_DOC.match(w): return "this", {"named": True, "script": True, "which": WHERE.get(s.group(1).lower()) if s else ""}
            return "doc", {"name": w, "named": True, "which": WHERE.get(s.group(1).lower()) if s else ""}
    m = PULL.match(p)
    if m:
        w = _clean(m.group("what") or m.group("what2") or ""); verb = (m.group("verb") or m.group("verb2")).lower(); script = bool(m.group("script") or m.group("script2"))
        if w and not _NOT_DOC.match(w) and w.lower() not in ("the", "my", "a", "new", "blank", "empty") and not (script and not m.group("mid") and m.group("what")): return "doc", {"name": w, "named": False, "script": script, "pull": verb in ("pull up", "bring up")}
    return None, None


# ------------------------------------------------------------------ the window, seen from here
class Window:
    """The prompter's program: started, told things, closed. Telling never waits: a window that hangs can't hold Bubbl up."""

    def __init__(self):
        self.proc = self.sock = None; self.state = {}; self.trouble = {}; self.answers = {}; self.n = 0; self.came = threading.Condition(); self.log = ""; self.out = queue.Queue(); self.on_event = lambda m: None; self.closed = True

    def up(self): return self.sock is not None and self.proc is not None and self.proc.poll() is None

    def start(self, cfg, limit=20.0):
        """Open it and wait until it answers. '' or why not."""
        if self.up(): return ""
        self.stop(); self.state = {}; srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM); word = secrets.token_hex(16)
        try:
            srv.bind(("127.0.0.1", 0)); srv.listen(1); srv.settimeout(0.25); here = os.path.dirname(os.path.abspath(__file__))
            if getattr(sys, "frozen", False): cmd, cwd = [sys.executable, "--prompter"], os.path.dirname(sys.executable)
            else:
                quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe"); cmd, cwd = [quiet if os.path.exists(quiet) else sys.executable, os.path.join(os.path.dirname(here), "mag", "prompter_view.py")], here
            self.log = os.path.join(tempfile.gettempdir(), "bubbl-prompter.log")                     # what went wrong, never the script
            try: out = open(self.log, "wb")
            except OSError: out = open(os.devnull, "wb")
            with out:
                self.proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=0x08000000 if sys.platform == "win32" else 0,
                                             env=dict(os.environ, BUBBL_PROMPTER_PORT=str(srv.getsockname()[1]), BUBBL_PROMPTER_WORD=word, BUBBL_PROMPTER_CFG=json.dumps(cfg), PYTHONIOENCODING="utf-8"))
            end = time.monotonic() + limit
            while time.monotonic() < end:
                try: s, _ = srv.accept()
                except (socket.timeout, TimeoutError):
                    if self.proc.poll() is not None: self._why(); return "its window closed as it opened"
                    continue
                s.settimeout(5.0); f = s.makefile("r", encoding="utf-8")
                try: hello = json.loads(f.readline(200) or "{}")
                except (OSError, ValueError): hello = {}
                if not isinstance(hello, dict) or not secrets.compare_digest(str(hello.get("hello", "")), word): s.close(); continue          # something else on this computer knocked: not ours
                s.settimeout(None); self.sock = s; self.closed = False; self.out = queue.Queue()
                threading.Thread(target=self._listen, args=(s, f), daemon=True, name="prompter").start(); threading.Thread(target=self._send, args=(s, self.out), daemon=True, name="prompter out").start()
                return ""
            self.stop(); return "its window took too long to open"
        except OSError as e:
            self.stop(); return f"its window would not start ({type(e).__name__})"
        finally: srv.close()

    def _why(self):
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f: print(f"   (prompter: {([ln.strip() for ln in f if ln.strip()] or [''])[-1][:200]})")
        except OSError: pass
        self.proc = None

    def _send(self, s, out):
        ahead = None
        while True:
            m, ahead = (ahead, None) if ahead else (out.get(), None)
            while m is not None and m.get("op") == "word" and not out.empty():              # only the newest place matters
                n = out.get()
                if n is not None and n.get("op") != "word": ahead = n; break
                m = n
            if m is None: return
            try: s.sendall((json.dumps(m) + "\n").encode("utf-8"))
            except OSError: return

    def _listen(self, s, f):
        try:
            for line in f:
                try: m = json.loads(line)
                except ValueError: continue
                if m.get("event") == "closed": self.closed = True
                elif m.get("event") == "state": self.state = m
                elif m.get("event") == "keys": self.trouble = m.get("trouble") or {}
                if m.get("id") is not None:
                    with self.came: self.answers[m["id"]] = m; self.came.notify_all()
                elif m.get("event"):
                    try: self.on_event(m)
                    except Exception as e: print(f"   (prompter: {type(e).__name__}: {e})")
        except (OSError, ValueError): pass
        with self.came:
            if self.sock is s: self.sock = None
            self.came.notify_all()
        self.out.put(None)
        try: s.close()
        except OSError: pass

    def tell(self, **m):
        if self.sock is not None: self.out.put(m)

    def ask(self, limit=4.0, **m):
        """Something that has an answer: (worked, words)."""
        s = self.sock
        if s is None: return False, "The prompter is closed."
        with self.came: self.n += 1; n = self.n
        self.out.put(dict(m, id=n))
        with self.came: self.came.wait_for(lambda: n in self.answers or self.sock is not s, timeout=limit); a = self.answers.pop(n, None)
        if a is None: return False, "The prompter isn't answering. Say close the prompter, then open it again." if self.up() else "The prompter closed."
        return bool(a.get("ok")), a.get("say") or ""

    def stop(self, limit=2.0):
        p, s = self.proc, self.sock; self.closed = True
        if s is not None:
            self.ask(1.0, op="close")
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


WINDOW = Window(); FOLLOW_ = [None]; SCRIPT = {"text": "", "title": "", "path": ""}; _WAIT = [0.0]; _LOCK = threading.Lock()


def up(): return WINDOW.up()


def waiting(): return time.monotonic() < _WAIT[0]           # it asked which document: the next thing said is the answer


def _event(m):
    if m["event"] == "went" and FOLLOW_[0]: FOLLOW_[0].go(int(m["word"]))
    elif m["event"] == "set" and isinstance(m.get("set"), dict): save({k: v for k, v in m["set"].items() if k.startswith("prompter_")})
    elif m["event"] == "closed" and FOLLOW_[0]: SCRIPT["at"] = FOLLOW_[0].word()
WINDOW.on_event = _event


def hear(text, final=False):
    """What is being said, as it is said: moves the script along. Quick, and safe on the thread that listens."""
    f = FOLLOW_[0]
    if f is None or not text or not WINDOW.up() or not WINDOW.state.get("playing", True) or WINDOW.state.get("follow") is False: return False
    if f.hear(text, final): WINDOW.tell(op="word", at=f.word()); return True
    return False


def in_script(text):
    """Are these words the next thing in the script? Then they are being read out, not asked of Bubbl."""
    f = FOLLOW_[0]
    if f is None or not WINDOW.up(): return False
    t = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in text.split()]; t = [w for w in t if w]
    if len(t) < 2: return False
    a = max(0, f.at - 25 - len(t)); near = f.w[a:f.at + 40]
    return any(sum(prompter_text.same(x, y) for x, y in zip(t, near[i:])) >= max(2, round(len(t) * .8)) for i in range(max(1, len(near) - len(t) + 1)))


CFG = ("prompter_size", "prompter_wpm", "prompter_follow", "prompter_mirror", "prompter_screen", "prompter_rect", "creator_hide", "creator_keys")


def cfg():
    c = load(); return {k: c[k] for k in CFG if k in c}


_told = [None]


def tick():
    """The settings changed while it is open: pass them on."""
    if not WINDOW.up(): return
    c = {k: v for k, v in dict({"creator_hide": True, "creator_keys": {}, "prompter_mirror": False, "prompter_follow": True}, **cfg()).items() if k not in ("prompter_rect", "prompter_screen")}
    if c != _told[0]: _told[0] = c; WINDOW.tell(op="cfg", cfg=c)


def find(name, st, exts=SCRIPTS):
    """A document by the name said: their usual folders, what was open lately, then the system's own search."""
    import findfiles
    for kinds in ((WORD, exts) if exts != WORD else (WORD,)):
        path = findfiles.find_place(name, st.roots(), folders=False, exts=kinds) or findfiles.recent_file(name, kinds) or findfiles.indexed_file(name, kinds)
        if not path and sys.platform == "darwin": path = _spotlight(name, kinds)
        if path: return path
    return None


def _spotlight(name, exts):
    import findfiles
    words_ = [w for w in re.findall(r"[A-Za-z0-9]+", name) if w.lower() not in ("the", "my", "a", "and", "of", "for", "file")][:4]
    if not words_: return None
    try: out = subprocess.run(["/usr/bin/mdfind", "-onlyin", os.path.expanduser("~"), " && ".join(f'kMDItemFSName == "*{w}*"cd' for w in words_)], capture_output=True, timeout=5).stdout.decode("utf-8", "replace").splitlines()
    except (OSError, subprocess.SubprocessError): return None
    got = sorted(((findfiles._name_score(name, os.path.basename(p)), p) for p in out[:400] if p.lower().endswith(exts) and "/Library/" not in p), reverse=True)
    return got[0][1] if got and got[0][0] >= 0.6 else None


def _front_doc(st):
    """The document in the window in front, when "this" is a Word document: found by the name in its title."""
    import screen
    try: title = screen.window_title(screen.foreground_window())
    except Exception: return None
    m = re.match(r"^\*?(.+?)(?:\.docx?|\.pdf|\.txt|\.rtf|\.odt)?(?:\s+\[?(?:compatibility mode|read-only|autosaved?|saved[^-]*)\]?)*(?:\s+[-\u2013\u2014]\s+.*)?$", title or "", re.I)
    return find(m.group(1), st) if m and re.search(r"\bWord\b|\.(?:docx?|pdf|txt|rtf|odt|md)\b", title) else None


def show(text, title, path="", at=0, which=""):
    """Put words in the prompter, opening it if need be. '' or why not."""
    with _LOCK:
        why = WINDOW.start(cfg())
        if why: return why
        SCRIPT.update(text=text, title=title, path=path, at=at); f = prompter_text.Follower(text); f.go(at) if at else None; FOLLOW_[0] = f
        ok, why = WINDOW.ask(8.0, op="text", text=text, title=title, at=at)
        if ok and which: ok, why = WINDOW.ask(op="screen", which=which)
        return "" if ok else why


def goto(words_):
    """The word where a phrase is in the script, or None."""
    f = FOLLOW_[0]; t = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in words_.split()]; t = [w for w in t if w and w not in ("the", "a", "an")]
    if not f or not t: return None
    best = (0, None)
    for i in range(len(f.w)):
        n = sum(1 for w in t if any(prompter_text.same(w, x) for x in f.w[i:i + len(t) + 3]))
        if prompter_text.same(f.w[i], t[0]) and n > best[0]: best = (n, i)
    return f.said[best[1]] if best[1] is not None and best[0] >= max(1, round(len(t) * .7)) else None


def _shown(st, path, which=""):
    text, why = prompter_text.read(path)
    if why: st.say(why, "sad"); return
    name = os.path.splitext(os.path.basename(path))[0]; many = len([w for w in prompter_text.words(text) if w[3]])
    print(f"   -> prompter: {os.path.basename(path)}, {many} words"); st.say(f"Putting {name} in the prompter.", "working"); why = show(text, name, path, which=which)
    if why: st.say(why if why.startswith("I ") else f"The prompter didn't open: {why}.", "sad"); return
    save({"prompter_last": path}); _tell_ready(st, name, many)


def _tell_ready(st, name, many):
    c = load(); n = int(c.get("prompter_seen") or 0); save({"prompter_seen": n + 1}) if n < 3 else None; mins = max(1, round(many / 150))
    st.say(f"{name}, about {mins} minute{'s' if mins != 1 else ''}. " + ("Just read. It follows your voice, and waits when you go off script." if n < 3 and c.get("prompter_follow", True) is not False else "Ready when you are."), "happy")


def handle(st, plain, command, ready=False):
    """True when this was about the prompter. ready: the person has set Bubbl up for videos, so "pull up the Word document" means here."""
    waiting = time.monotonic() < _WAIT[0]; what, d = parse(plain, up())
    if waiting and what is None:
        _WAIT[0] = 0.0
        if re.match(r"^(?:never ?mind|cancel|stop|no|forget it)\b", plain, re.I): st.say("Okay.", "heard"); return True
        if len(plain.split()) <= 8 and not re.match(r"^(?:open|click|close|type|play|what|who|how|go|start|stop)\b", plain, re.I): what, d = "doc", {"name": _clean(plain), "named": True}
    if what is None: return False
    if what == "doc" and not d["named"] and not d.get("pull") and not d.get("script"): return False            # "open the Word document X": in Word, as ever
    if what in ("doc", "this") and not d.get("named") and not (ready or up()):
        was = load().get("creator_pull_up")
        if was == "word" or (d.get("script") and what == "doc" and not d.get("pull")): return False
        if was != "prompter":
            if st.args.dry_run: print(f"\n> {command}   (prompter: asks whether it goes in the prompter or in Word)"); return True
            yes = st.confirm("Put it in the prompter, to read from")
            if not yes and getattr(st, "timed_out", False): return True
            save({"creator_pull_up": "prompter" if yes else "word"})
            if not yes: return False
    if what == "doc" and not d.get("named") and d.get("script"):
        if not find(d["name"], st): return False                                                        # some other kind of script
    print(f"\n> {command}   (prompter: {what}{' ' + d['name'] if d.get('name') else ''})")
    if st.args.dry_run: return True
    st.acted = True
    if what == "close":
        if not up(): st.say("The prompter isn't open.", "heard"); return True
        SCRIPT["at"] = FOLLOW_[0].word() if FOLLOW_[0] else 0; WINDOW.stop(); st.say("Prompter closed.", "happy"); return True
    if what in ("doc", "this"):
        path = find(d["name"], st) if what == "doc" else _front_doc(st)
        if path: _shown(st, path, d.get("which") or ""); return True
        if what == "doc": st.say(f"I can't find a document called {d['name']}. Is it on this computer? Say the name again, or copy the words and say: put my clipboard in the prompter.", "sad"); _WAIT[0] = time.monotonic() + 25; return True
        st.say("Which document? Say its name.", "heard"); _WAIT[0] = time.monotonic() + 25; st.asked, st.asked_until = "Which document? Say its name.", time.monotonic() + 25; return True
    if what == "clip":
        import hands
        text = prompter_text.tidy(_clipboard(hands))
        if not text: st.say("There are no words on the clipboard. Copy your script first.", "heard"); return True
        why = show(text, "From the clipboard"); st.say(f"The prompter didn't open: {why}.", "sad") if why else _tell_ready(st, "Your script", len(text.split())); return True
    if what == "open" or (not up() and what != "close"):
        which = d.get("which") or "" if what == "screen" else ""; path = SCRIPT["path"] or load().get("prompter_last") or ""
        if SCRIPT["text"] and not path: why = show(SCRIPT["text"], SCRIPT["title"], at=SCRIPT.get("at") or 0, which=which); st.say(f"The prompter didn't open: {why}." if why else "Here's your script.", "sad" if why else "happy"); return True
        if path and os.path.isfile(path): _shown(st, path, which); return True
        st.say("Which script? Say the name of a document, or copy the words and say: put my clipboard in the prompter.", "heard"); _WAIT[0] = time.monotonic() + 25; st.asked, st.asked_until = "Which script?", time.monotonic() + 25; return True
    f = FOLLOW_[0]; ok, words_ = True, ""
    if what == "screen": ok, words_ = WINDOW.ask(op="screen", which=d["which"]); words_ = words_ or "There you go."
    elif what == "fill": ok, words_ = WINDOW.ask(op="fill", on=not d.get("no"))
    elif what in ("play", "wait"): ok, words_ = WINDOW.ask(op="play", on=what == "play"); words_ = words_ or ("Going." if what == "play" else "Waiting.")
    elif what == "speed":
        if WINDOW.state.get("follow", True): words_ = "It follows your voice, so it goes as fast as you read. Say scroll by itself for a steady speed."
        else: up_ = (d.get("how") or d.get("how2") or "").lower() in ("faster", "quicker", "speed"); ok, words_ = WINDOW.ask(op="speed", by=20 if up_ else -20); words_ = words_ or ("Faster." if up_ else "Slower.")
    elif what == "size": big = d["how"].lower() != "smaller"; ok, words_ = WINDOW.ask(op="size", by=2 if big else -2); words_ = words_ or ("Bigger." if big else "Smaller.")
    elif what in ("pace", "follow", "mirror"):
        new = {"prompter_follow": what == "follow"} if what != "mirror" else {"prompter_mirror": not d.get("no")}
        if d.get("n"): new["prompter_wpm"] = max(40, min(400, int(d["n"])))
        save(new); ok, words_ = WINDOW.ask(op="cfg", cfg=new); words_ = words_ or {"follow": "It follows your voice now.", "pace": f"It moves by itself at {new.get('prompter_wpm') or load().get('prompter_wpm') or 140} words a minute. Say faster or slower.", "mirror": "Mirrored." if not d.get("no") else "The right way round."}[what]
    elif what == "top": f.go(0); ok, words_ = WINDOW.ask(op="go", at=0); words_ = words_ or "From the top."
    elif what == "goto":
        at = goto(d["w"])
        if at is None: st.say(f"I can't find {d['w']} in the script.", "heard"); return True
        f.go(at); ok, words_ = WINDOW.ask(op="go", at=at); words_ = words_ or "There."
    elif what == "back":
        n = re.search(r"\b(\d+|one|two|three)\b", plain); n = {"one": 1, "two": 2, "three": 3}.get(n.group(1).lower(), 0) or int(n.group(1)) if n else 3; n *= 3 if "paragraph" in plain.lower() else 1
        ok, words_ = WINDOW.ask(op="line", by=-n if (d.get("d") or "").lower() in ("back", "up") else n)
    if words_ or not ok: st.say(words_ or "The prompter didn't do that.", "happy" if ok else "sad")
    return True


def _clipboard(hands):
    try: return hands._clip_text() or ""
    except Exception: return ""

"""Windows that Bubbl builds from HTML: any clock, timer or counter, and whatever else someone asks for, at the size they choose.

Two ways in. Said to Bubbl: handle(), with page_words.py as the grammar; ready-made looks, sizes, colors, the editor and undo need
no AI. From a model: model_call(), which is the build_window tool in brain.py; the model writes the HTML.

Each window is a program of its own (mag/page_view.py), started here and spoken to over 127.0.0.1 with a one-time word. Nothing in
it can hold Bubbl up: every wait has a limit, and a page that freezes is closed. The HTML itself is sealed in (mag/page_shell.py).

TIMERS. timers.py keeps the time, rings and speaks, whatever is on screen. on_timer() sees the messages it sends to the usual card;
when a timer has a window here, and only once that window has come up, the card is put away. If the window freezes, closes or never
comes, the card is put back with the same time. So a look can never change a timer, lose it, or stop it ringing.

KEPT. Every window is one file in Bubbl's folder, pages/<id>.json: the HTML, colors, size, the steps before (undo) and the first one
(original). A note the page keeps for itself (a count, a score) is beside it, <id>.note. The last 60 are kept, and every one with a name.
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

import page_looks
import page_words
import timers
import zoomer

MAX_OPEN, MAX_HTML, KEEP = 6, 400_000, 60
START_LIMIT = 15.0                       # seconds a window may take to come up (the first web view after a restart is slow)
SIDE = 290                               # how much wider the window is with the editor open
OPEN = {}                                # page id -> Window
LAST = {"id": "", "at": 0.0, "mark": None}
NEXT = {}                                # the look, size and colors for the timer being started right now
_LOCK = threading.RLock()
load = lambda: {}                        # settings; set by freefall.py
save = lambda changes: None
why_not = ""                             # why no window can open here, once that is known


def root():
    import appdir
    return os.path.join(appdir.DIR, "pages")


# ------------------------------------------------------------------ keeping them
def _path(pid, ext="json"):
    return os.path.join(root(), re.sub(r"[^\w-]", "", str(pid))[:40] + "." + ext)


def _write(path, text):
    try:
        os.makedirs(root(), exist_ok=True); tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f: f.write(text)
        os.replace(tmp, path)
    except OSError as e:
        print(f"   (could not keep the window: {e})")


def keep(page):
    page["used"] = time.time()
    while len(page["steps"]) > 25 or sum(len(s["html"]) for s in page["steps"]) > 2_000_000: page["steps"].pop(0)
    _write(_path(page["id"]), json.dumps(page))


def everything():
    """Every kept window, last used first. A broken file is skipped."""
    out = []
    try: names = [n for n in os.listdir(root()) if n.endswith(".json")]
    except OSError: return out
    for n in names:
        try:
            with open(os.path.join(root(), n), encoding="utf-8") as f: p = json.load(f)
            if isinstance(p, dict) and isinstance(p.get("html"), str) and p.get("id"): out.append(p)
        except (OSError, ValueError): pass
    return sorted(out, key=lambda p: -float(p.get("used") or 0))


def _prune():
    for p in [p for p in everything() if not p.get("name") and p["id"] not in OPEN][KEEP:]:
        for ext in ("json", "note"):
            try: os.remove(_path(p["id"], ext))
            except OSError: pass


def make(title, html, vars=None, size=None, mode="", look="", asked="", top=None):
    now = time.time(); v = dict(page_looks.BASE, **(vars or {}))
    return {"id": secrets.token_hex(5), "title": str(title or "Window")[:60], "name": "", "html": html, "vars": v, "size": list(size or (520, 420)), "mode": mode, "look": look,
            "top": bool(mode) if top is None else top, "h24": False, "count": 0, "asked": [asked][:1], "made": now, "used": now, "steps": [], "first": {"html": html, "vars": dict(v), "look": look}}


def from_look(look, mode, size=None, vars=None, asked=""):
    """A new page from a ready-made look. size: what page_words.size() gave, or None."""
    saved = next((p for p in everything() if look == "s:" + p["id"]), None) if look.startswith("s:") else None
    if saved: name, html, v, base = saved["name"] or saved["title"], saved["html"], saved["vars"], saved["size"]
    else: name, html, v, base = page_looks.page(look if look in page_looks.LOOKS else "plain")
    title = {"timer": "Timer", "clock": "Clock", "counter": "Counter", "stopwatch": "Stopwatch"}.get(mode, name) if look == "plain" or not look else name if re.search(mode or "-", name, re.I) else f"{name} {mode}".strip()
    v = dict(v, **(vars or {}))
    if (vars or {}).get("bg"): v["ink"] = "#14181f" if _light(vars["bg"]) else "#eef3f9"
    by = (size or {}).get("of", 1)
    return make(title, html, v, (int(base[0] * by), int(base[1] * by)) if not (size or {}).get("w") else (size["w"], size["h"]), mode, look, asked)


def _light(c):
    n = int(c[1:], 16); return (n >> 16) * .3 + (n >> 8 & 255) * .59 + (n & 255) * .11 > 140


# ------------------------------------------------------------------ one open window
class Window:
    def __init__(self, page, tid=None):
        self.page = page; self.tid = tid; self.proc = self.sock = None; self.alive = threading.Event(); self.gone = threading.Event(); self.loaded = threading.Event()
        self.errors = []; self.why = ""; self.stuck = False; self.editing = False; self.sent = None; self.sent_at = 0.0; self.lock = threading.Lock(); self.size = None; self.for_timer = tid is not None; self.held = 0.0; self.front = False; self.back = None

    def start(self, size=None):
        """Start it and return at once; a thread of its own does the waiting."""
        threading.Thread(target=self._run, args=(size,), daemon=True, name="bubbl page").start()

    def _run(self, size):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM); word = secrets.token_hex(16)
        try:
            srv.bind(("127.0.0.1", 0)); srv.listen(1); srv.settimeout(0.25); here = os.path.dirname(os.path.abspath(__file__))
            if getattr(sys, "frozen", False): cmd, cwd = [sys.executable, "--page"], os.path.dirname(sys.executable)
            else:
                quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                cmd, cwd = [quiet if os.path.exists(quiet) else sys.executable, os.path.join(os.path.dirname(here), "mag", "page_view.py")], here
            p = self.page; first = {"title": p["title"], "w": p["size"][0], "h": p["size"][1], "top": p["top"], "n": len(OPEN) - 1, "at": p.get("at")}
            with open(os.path.join(tempfile.gettempdir(), "bubbl-page.log"), "ab" if len(OPEN) > 1 else "wb") as log:
                env = {k: v for k, v in os.environ.items() if not re.search(r"_KEY$|_TOKEN$|_SECRET$", k, re.I)}      # it has no use for anyone's keys
                self.proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000 if sys.platform == "win32" else 0,
                                             env=dict(env, BUBBL_PAGE_PORT=str(srv.getsockname()[1]), BUBBL_PAGE_WORD=word, BUBBL_PAGE_FIRST=json.dumps(first), PYTHONIOENCODING="utf-8"))
            end = time.monotonic() + START_LIMIT; f = None
            while f is None and time.monotonic() < end and not self.gone.is_set():
                try: s, _ = srv.accept()
                except (TimeoutError, socket.timeout):
                    if self.proc.poll() is not None: break
                    continue
                s.settimeout(5.0); r = s.makefile("r", encoding="utf-8")
                try: ok = json.loads(r.readline(400) or "{}").get("word") == word
                except (OSError, ValueError): ok = False
                if ok: s.settimeout(None); f = r; self.sock = s
                else: s.close()
            srv.close()
            if f is None: return self._ended(self.why or "did not start")
            self.show(first=True)
            if size and (size.get("share") or size.get("by")): self.send(t="size", **size)
            threading.Timer(START_LIMIT, lambda: None if self.loaded.is_set() or self.gone.is_set() else self.close("did not start")).start()
            for line in f:
                try: self._heard(json.loads(line))
                except (ValueError, KeyError, TypeError) as e: print(f"   (window: {type(e).__name__}: {e})")
        except OSError as e:
            self.why = self.why or str(e)
        self._ended(self.why or "stopped")

    def send(self, **m):
        try:
            with self.lock: self.sock.sendall((json.dumps(m) + "\n").encode("utf-8"))
            return True
        except (OSError, AttributeError): return False

    def close(self, why="closed"):
        self.why = self.why or why; self.send(t="close"); self.gone.set()
        p = self.proc
        if p: threading.Thread(target=lambda: self._reap(p), daemon=True).start()

    @staticmethod
    def _reap(p):
        try: p.wait(2)
        except subprocess.TimeoutExpired: p.kill()

    def _ended(self, why):
        global why_not
        self.gone.set(); was = self.alive.is_set(); self.alive.clear()
        with _LOCK:
            if OPEN.get(self.page["id"]) is self: del OPEN[self.page["id"]]
        if self.proc: self._reap(self.proc)
        if why in ("pywebview", "webview2"): why_not = why
        tid = self.tid; t = timers.TIMERS.get(tid) if tid else None
        if t is None: return
        if why == "closed" and t["ringing"]: timers.cancel(tid)                         # closing a ringing timer's window is stopping it, as with its card
        else:
            card(tid)
            if why not in ("closed", "put away"): timers.say({"pywebview": "I can't open that kind of window here, so here's the plain timer.", "webview2": "Windows' own web view is missing here, so here's the plain timer."}.get(
                why, "That window stopped working, so here's the plain timer. The time is right." if was else "That window didn't open, so here's the plain timer."), "heard")

    # ---- what it shows
    def state(self):
        p, mode = self.page, self.page["mode"]
        if mode == "timer":
            t = timers.TIMERS.get(self.tid) if self.tid else None
            if not t: return {"mode": mode, "on": False}
            return {"mode": mode, "on": True, "left": round(timers._left(t), 2), "total": t["total"], "paused": t["paused_left"] is not None, "ringing": bool(t["ringing"]), "label": t["label"] or ""}
        if mode == "stopwatch":
            at = timers.WATCH["start"]
            if at is not None: self.held = time.time() - at
            return {"mode": mode, "on": at is not None or self.held > 0, "elapsed": round(self.held, 2), "paused": at is None}
        return {"mode": mode, "count": p["count"]} if mode == "counter" else {"mode": mode, "h24": p["h24"]}

    def tick(self):
        """Tell the window the time, when something changed and once a second anyway."""
        s = self.state(); key = {k: v for k, v in s.items() if k not in ("left", "elapsed")}; now = time.monotonic()
        if key != self.sent or (now - self.sent_at > 1.0 and ("left" in s or "elapsed" in s)): self.sent, self.sent_at = key, now; self.send(t="state", state=s)

    def show(self, first=False, **more):
        p = self.page; m = {"t": "page", "title": p["title"], "html": p["html"], "vars": p["vars"], "look": p["look"], "looks": looks() if p["mode"] else [], "undos": len(p["steps"]), "state": self.state(), "editing": self.editing}
        if first:
            try:
                with open(_path(p["id"], "note"), encoding="utf-8") as f: m["saved"] = json.load(f)
            except (OSError, ValueError): pass
        self.send(**dict(m, **more))

    def change(self, what="", **new):
        """A change to the page (html, vars, look, title): the step before is kept, so undo brings it back."""
        p = self.page; p["steps"].append({"html": p["html"], "vars": dict(p["vars"]), "look": p["look"], "what": what})
        if "html" in new and new["html"] != p["html"]: self.fresh()
        p.update(new); keep(p); touch(p["id"]); self.show()

    def fresh(self):
        self.loaded.clear(); self.errors = []; self.stuck = False

    def undo(self, all=False):
        p = self.page
        if not p["steps"]: return False
        back = dict(p["first"]) if all else p["steps"].pop()
        if all: p["steps"].append({"html": p["html"], "vars": dict(p["vars"]), "look": p["look"], "what": "original"})
        if back["html"] != p["html"] or self.stuck: self.fresh()
        p.update(html=back["html"], vars=dict(back["vars"]), look=back["look"]); keep(p); touch(p["id"]); self.show(); return True

    # ---- what it says
    def _heard(self, m):
        t = m.get("t"); p = self.page
        if t == "alive":
            self.stuck = False; self.loaded.set()
            if not self.alive.is_set():
                self.alive.set()
                if self.back and p["mode"]: _give_back(self.back)                    # a clock doesn't need the keyboard: whoever was typing gets it back
                if self.tid: zoomer._send({"cmd": "timer", "op": "cancel", "id": self.tid}, timeout=0.5)            # now it shows here, the card can go
        elif t == "err": self.errors = (self.errors + [str(m.get("m"))[:300]])[-5:]
        elif t == "stuck":
            self.stuck = True; self.alive.clear(); self.errors.append("the page stopped responding"); self.loaded.set()
            if self.tid in timers.TIMERS: card(self.tid)
        elif t == "size":
            self.size = (int(m["w"]), int(m["h"]))
            if not self.editing and self.alive.is_set(): p["size"] = list(self.size)
        elif t == "focus": self.front = bool(m.get("on"))
        elif t == "note":
            if len(str(m.get("v"))) <= 65536: _write(_path(p["id"], "note"), str(m["v"]))
        elif t in ("closed", "frozen", "sorry"):
            self.why = "closed" if t == "closed" else str(m.get("why") or "froze")
            if t == "frozen" and p["steps"]: p.update({k: v for k, v in p["steps"].pop().items() if k != "what"})        # brought back, it is the one before the page that froze
            keep(p)
        elif t == "act": self._act(m)

    def _act(self, m):
        """A button in the window's own frame. None of these can be reached from the page inside it, but for a click on a counter."""
        w = m.get("what"); p = self.page; t = timers.TIMERS.get(self.tid) if self.tid else None; touch(p["id"])
        if w == "count" and p["mode"] == "counter": p["count"] = max(-9_999_999, min(9_999_999, p["count"] + int(m.get("d") or 0))); keep(p); self.tick()
        elif w == "zero" and p["mode"] == "counter": p["count"] = 0; keep(p); self.tick()
        elif w == "vars": self.change("color", vars=_vars(m.get("v"), p["vars"]))
        elif w == "html" and len(str(m.get("v"))) <= MAX_HTML: self.change("edited", html=str(m["v"]), look="")
        elif w == "look": self.dress(str(m.get("id")))
        elif w == "undo":
            if not self.undo() and self.stuck:                                     # nothing before it to go back to
                self.dress("plain") if p["mode"] else self.close("put away")
        elif w == "original": self.undo(all=True)
        elif w == "save": name_it(self, str(m.get("name") or ""))
        elif w == "editing": self.edit(bool(m.get("on")))
        elif w == "watch":
            if timers.WATCH["start"] is None: self.held = 0.0; timers.WATCH["start"] = time.time()
            else: self.tick(); timers.WATCH["start"] = None
            self.tick()
        elif w == "start" and not t: self.tid = timers.start(max(1, min(180, float(m.get("n") or 5))) * 60, ""); self.tick(); zoomer._send({"cmd": "timer", "op": "cancel", "id": self.tid}, timeout=0.5)
        elif t and w in ("pause", "resume", "add", "again", "stop", "hush"): timer_do(self.tid, w); self.tick()

    def edit(self, on):
        if on != self.editing:
            self.editing = on; w, h = self.size or self.page["size"]
            self.send(t="size", w=w + (SIDE if on else -SIDE), h=max(h, 580) if on else self.page["size"][1])
        self.show()

    def dress(self, look):
        """Another look in the same window. The time, the count and the window stay."""
        new = from_look(look, self.page["mode"]); self.change("look", html=new["html"], vars=new["vars"], look=look, title=new["title"])


def _give_back(hwnd):
    try:
        import screen
        screen.activate(hwnd)
    except Exception as e: print(f"   (could not give the keyboard back: {type(e).__name__})")


def _vars(v, old):
    out = dict(old)
    for k in ("accent", "bg", "ink"):
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str((v or {}).get(k, ""))): out[k] = v[k].lower()
    try: out["scale"] = round(max(.3, min(2.0, float((v or {}).get("scale", out.get("scale", 1))))), 2)
    except (TypeError, ValueError): pass
    return out


def looks():
    return [[k, v[0]] for k, v in page_looks.LOOKS.items()] + [["s:" + p["id"], p["name"]] for p in everything() if p.get("name") and p.get("mode")][:8]


# ------------------------------------------------------------------ timers and their windows
def card(tid):
    """Bubbl's usual timer card, back on screen with the time as it is now."""
    t = timers.TIMERS.get(tid)
    if not t: return
    go = lambda **m: zoomer._send(dict(cmd="timer", id=tid, **m), timeout=0.5)
    go(op="start", end=t["end"], total=t["total"], label=t["label"])
    if t["paused_left"] is not None: go(op="update", end=t["end"], total=t["total"], paused_left=t["paused_left"])
    elif t["ringing"]: go(op="done")


def window_of(tid):
    return next((w for w in list(OPEN.values()) if w.tid == tid and tid), None)


def on_timer(msg):
    """timers.py is about to tell the usual card something. True: this timer shows in a window here instead."""
    op, tid = msg.get("op"), msg.get("id")
    if op in ("list", "size"): return False
    if op == "start":
        want = dict(NEXT); NEXT.clear(); idle = next((w for w in list(OPEN.values()) if w.page["mode"] == "timer" and w.alive.is_set() and w.tid not in timers.TIMERS), None)
        look = want.get("look") or load().get("timer_look")
        if want.get("window"): want["window"].tid = tid; want["window"].tick(); return want["window"].alive.is_set()
        if idle and not want.get("look"): idle.tid = tid; idle.for_timer = False; idle.tick(); return True       # a timer window was waiting for a time
        if look and look != "plain" or want.get("vars") or want.get("size"): open_page(from_look(look or "plain", "timer", want.get("size"), want.get("vars")), tid=tid, size=want.get("size"))
        w = window_of(tid); return bool(w and w.alive.is_set())                              # the card shows until the window is up
    w = window_of(tid)
    if w is None: return False
    shown = w.alive.is_set()
    if op == "cancel":
        w.tid = None
        if w.for_timer: w.close("put away")
        else: w.tick()
    else: w.tick()
    return shown


def timer_do(tid, what):
    t = timers.TIMERS.get(tid)
    if not t: return
    if what in ("stop", "hush"): return timers.cancel(tid)
    if what == "pause" and t["paused_left"] is None: t["paused_left"] = max(0.0, t["end"] - time.time())
    elif what == "resume" and t["paused_left"] is not None: t["end"] = time.time() + t["paused_left"]; t["paused_left"] = None
    elif what == "add":
        if t["paused_left"] is not None: t["paused_left"] += 60
        else: t["end"] = max(t["end"], time.time()) + 60; t["ringing"] = False
        t["total"] += 60
    elif what == "again": t["end"] = time.time() + t["total"]; t["paused_left"] = None; t["ringing"] = False
    timers._update(tid)


def _ticker():
    while OPEN:
        for w in list(OPEN.values()):
            try:
                if w.sock: w.tick()
            except Exception as e: print(f"   (window: {type(e).__name__}: {e})")
        time.sleep(0.2)
    _TICK["on"] = None


_TICK = {"on": None}


def open_page(page, tid=None, size=None):
    """Open it (or bring it forward). Returns the Window, or None with why_not or six already open."""
    with _LOCK:
        w = OPEN.get(page["id"])
        if w and not w.gone.is_set(): w.send(t="front"); touch(page["id"]); return w
        if why_not or len(OPEN) >= MAX_OPEN: return None
        w = OPEN[page["id"]] = Window(page, tid)
    try:
        import screen
        w.back = screen.foreground_window()
    except Exception: pass
    keep(page); touch(page["id"]); w.start(size)
    if not (_TICK["on"] and _TICK["on"].is_alive()): _TICK["on"] = threading.Thread(target=_ticker, daemon=True); _TICK["on"].start()
    threading.Thread(target=_prune, daemon=True).start()
    return w


def close_all():
    for w in list(OPEN.values()): w.close("put away")


# ------------------------------------------------------------------ which window is meant
def _mark(st=None):
    return (id(zoomer.SHOWN.get("last")), id(getattr(st or LAST.get("st"), "last_brep", None)))


def touch(pid, st=None):
    if st is not None: LAST["st"] = st
    LAST.update(id=pid, at=time.monotonic(), mark=_mark())


def current(words=""):
    """The window meant: one named in the words, else the last one used."""
    ws = [w for w in list(OPEN.values()) if not w.gone.is_set()]
    for w in ws:
        if any(n and re.search(r"\b" + re.escape(n.lower()) + r"\b", words.lower()) for n in (w.page["name"], w.page["title"])): return w
    m = re.search(r"\b(clock|timer|counter|stopwatch)\b", words, re.I)
    same = [w for w in ws if m and w.page["mode"] == m.group(1).lower()]
    last = OPEN.get(LAST["id"])
    return last if last in (same or ws) else (same or ws or [None])[-1]


def context(st=None):
    w = current(); recent = bool(w) and time.monotonic() - LAST["at"] < 150 and LAST["mark"] == _mark(st)       # nothing else has been shown since
    return {"open": [x.page["title"] for x in OPEN.values()], "recent": recent, "mode": w.page["mode"] if w else "", "timers": len(timers.TIMERS), "front": any(x.front for x in OPEN.values()), "shown": any(x.tid in timers.TIMERS for x in OPEN.values() if x.tid),
            "names": [p["name"] or p["title"] for p in everything()] if _maybe_back(st) else []}


def _maybe_back(st):
    return bool(re.match(r"^\W*(?:\w+ ){0,4}?(?:bring|pull|open|show|put|get)\b", getattr(st, "_page_words", "") or "", re.I))


def building(plain):
    """Is this one for a model to build? Then it goes to the main model, with room to write a whole page."""
    got = page_words.parse(plain, context()); return bool(got) and (got["do"] == "ai" or bool(got.get("ai")))


def header():
    """For the model: which of these windows are open."""
    out = []
    for w in list(OPEN.values()):
        p = w.page; s = w.size or p["size"]
        out.append(f"id {p['id']}: \"{p['title']}\", {s[0]} by {s[1]}" + (f", shows Bubbl's {p['mode']}" if p["mode"] else "") + (", the last one used" if p["id"] == LAST["id"] else "") + (", STUCK" if w.stuck else ""))
    return ("Windows you built that are open now (change them with build_window): " + "; ".join(out) + ".\n") if out else ""


# ------------------------------------------------------------------ said to Bubbl
def name_it(w, name):
    name = re.sub(r"\s+", " ", name).strip(" .\"'")[:40]
    if name: w.page["name"] = name; w.page["title"] = name[:1].upper() + name[1:]; keep(w.page); w.show()
    return name


def _apply(w, got):
    """Size and colors said along with something else, or on their own."""
    if got.get("vars"):
        v = dict(w.page["vars"], **got["vars"])
        if got["vars"].get("bg"): v["ink"] = "#14181f" if _light(v["bg"]) else "#eef3f9"
        w.change("color", vars=v)
    s = got.get("size")
    if s:
        if w.editing: w.edit(False)                                                 # the size asked for is the window's own, without the editor beside it
        w.send(t="size", **({"by": s["of"]} if "of" in s else s))


NAMES = {"plain": "plain", "sand": "a sand timer", "tubes": "number tubes", "future": "futuristic", "face": "a clock face"}


def _cannot():
    return {"pywebview": "I can't open that kind of window in this copy of Bubbl yet: it needs pywebview installed.", "webview2": "That needs Microsoft's WebView2, and it isn't on this PC."}.get(why_not, "") or \
        f"You have {MAX_OPEN} of my windows open. Close one, then ask again."


def handle(st, plain, command, to_model=None):
    """True when it was about one of these windows. to_model(command, plain): give it to the AI, which builds it with build_window."""
    st._page_words = plain
    if not re.search(r"[a-z]{2}", plain or "", re.I): return False
    got = page_words.parse(plain, context(st))
    if not got: return False
    do = got["do"]; dry = st.args.dry_run; w = current(plain); say = lambda text, mood="happy": st.say(text, mood)
    log = lambda what: print(f"\n> {command}   (window: {what})")
    LAST["st"] = st
    if do == "ai":
        if to_model is None or (got["new"] and re.match(r"^\W*(?:can|could|do|are|will) (?:you|it|bubbl|bubble)(?: able to)? (?:make|build|create|show|do|code|write) (?:an? )?(?:little )?(?:clocks?|counters?|apps?|games?|widgets?|html|web pages?)(?: windows?)?\W*$", command or "", re.I)):
            return False                                                             # "can you build an app" asks what it can do: the saved answer
        if got["mode"] and not _has_ai(st) and got["new"]:                          # no AI: the nearest ready-made one, and say so
            sz, rest = page_words.size(plain); col, _ = page_words.color(rest); got = {"do": "open", "mode": got["mode"], "look": got["look"], "size": sz, "vars": col, "plain": True}; do = "open"
        elif w and not got["new"] and not _has_ai(st):
            log("a change that needs AI"); say("Changing it like that needs an AI key. Without one I can change its style, color and size, or open its editor.", "heard"); return True
        else:
            log("one for the AI to build"); to_model(command, plain); return True
    if do == "timer":
        log(f"timer, {got['look'] or 'plain'}" + (", dressed by the AI" if got.get("ai") else "")); ai = got.get("ai") and _has_ai(st)
        if not dry:
            NEXT.clear(); NEXT.update({k: got[k] for k in ("look", "size", "vars") if got.get(k)})
            if ai: NEXT["look"] = "plain"; NEXT["size"] = got.get("size") or {"of": 1}      # its window opens at once; the AI's look goes in when it is written
        before = set(timers.TIMERS); done = timers.cmd(st, got["start"], got["start"]); NEXT.clear()
        if not done: return False
        if got.get("ai") and not ai: say(f"The timer is running. Making it look like {got['ai']} needs an AI key.", "heard")
        elif ai and not dry:
            new = next(iter(set(timers.TIMERS) - before), None); nw = window_of(new)
            if nw is None: say(_cannot(), "heard")
            else: to_model(f"The {timers.words(timers.TIMERS[new]['total'])} timer is already running and shows in window {nw.page['id']}. Make that window look like: {got['ai']}. Use build_window with action rewrite, id {nw.page['id']} and timer true. Do not start another timer.", plain)
        elif why_not and not dry and got["look"] != "plain": say(_cannot(), "heard")
        return True
    if do == "look":
        log(f"look: {got['look']}")
        if dry: say("Done."); return True
        live = [t for t in timers.TIMERS]; nice = NAMES[got["look"]]
        if got.get("every") or (not live and not w):
            save({"timer_look": "" if got["look"] == "plain" else got["look"]})
            if not live: say(f"Okay. Your timers will look {'plain' if got['look'] == 'plain' else 'like that'} from now on: {nice}." if got["look"] != "plain" else "Okay, plain timers from now on."); return True
        targets = [w] if w and (context(st)["recent"] or not live) and not got.get("every") and not (re.search(r"\btimers?\b", plain, re.I) and w.page["mode"] != "timer") else [window_of(t) or t for t in live]
        failed = False
        for x in targets:
            if isinstance(x, Window): x.dress(got["look"]); _apply(x, got)
            else: failed = open_page(from_look(got["look"], "timer", got.get("size"), got.get("vars"), command), tid=x, size=got.get("size")) is None or failed
        say(_cannot() if failed else f"Here it is: {nice}.", "heard" if failed else "happy"); return True
    if do == "open":
        mode = got["mode"]; look = got["look"] or ("face" if mode == "clock" else "plain")
        log(f"{mode}, {look}" + (f", {got['size']}" if got.get("size") else ""))
        if not dry:
            p = from_look(look, mode, got.get("size"), got.get("vars"), command); p["h24"] = bool(got.get("h24"))
            free = next((t for t in timers.TIMERS if window_of(t) is None), None) if mode == "timer" else None
            if open_page(p, tid=free, size=got.get("size")) is None: say(_cannot(), "heard"); return True
            if mode == "stopwatch" and timers.WATCH["start"] is None: pass
        end = {"timer": " Say set a timer for 5 minutes, or press a time." if not timers.TIMERS else "", "counter": " Click it, or say add one.", "stopwatch": " Say start a stopwatch." if timers.WATCH["start"] is None else ""}.get(mode, "")
        if got.get("plain"): say(f"Building that exactly needs an AI key, so here's my own {mode}.{end}", "heard")
        else: say(f"Here's your {mode}.{end}")
        return True
    if do == "list":
        log("list"); ps = everything(); names = [p["name"] or p["title"] for p in ps][:8]
        say("I can do plain, a sand timer, number tubes, futuristic and a clock face." + (f" You also have: {', '.join(dict.fromkeys(names))}." if names else "") + " With an AI connected I can build anything else you describe.", "heard"); return True
    if do == "back":
        log(f"bring back: {got['name']}")
        p = next((p for p in everything() if (p["name"] or p["title"]) == got["name"]), None)
        if not p: return False
        if not dry:
            free = next((t for t in timers.TIMERS if window_of(t) is None), None) if p["mode"] == "timer" else None
            if open_page(p, tid=free) is None: say(_cannot(), "heard"); return True
        say(f"Here's {p['name'] or p['title']}."); return True
    if w is None: return False
    if do == "size": log(f"size {got['size']} color {got['vars']}"); _apply(w, got) if not dry else None; touch(w.page["id"], st); say("Done."); return True
    if do == "edit": log("editor " + ("open" if got["on"] else "closed")); w.send(t="front"); w.edit(got["on"]); touch(w.page["id"], st); say("Change anything you like. It shows as you go." if got["on"] else "Done."); return True
    if do in ("undo", "original"): log(do); ok = w.undo(all=do == "original"); say(("Back to the original." if do == "original" else "Put back.") if ok else "That's how it started.", "happy" if ok else "heard"); return True
    if do == "close":
        if got["which"] == "front": w = next((x for x in OPEN.values() if x.front), w)
        log("close"); w.close("closed" if not (w.tid in timers.TIMERS) else "put away"); say("Closed." + (" The timer is still running." if w.tid in timers.TIMERS else "")); return True
    if do == "save":
        log(f"save as {got['name']!r}"); n = name_it(w, got["name"] or w.page["title"]); touch(w.page["id"], st); say(f"Saved as {n}. Say bring back {n} any time."); return True
    if do == "top": log(f"on top {got['on']}"); w.page["top"] = got["on"]; keep(w.page); w.send(t="top", on=got["on"]); say("Done."); return True
    if do == "hours": log("24 hour" if got["h24"] else "12 hour"); w.page["h24"] = got["h24"]; keep(w.page); w.tick(); touch(w.page["id"], st); say("Done."); return True
    if do == "flip" and w.tid: log("flip"); timer_do(w.tid, "again"); touch(w.page["id"], st); say("Flipped. Starting again."); return True
    if do == "count":
        p = w.page if w.page["mode"] == "counter" else next((x.page for x in OPEN.values() if x.page["mode"] == "counter"), None)
        if not p: return False
        p["count"] = got["to"] if "to" in got else p["count"] + got["d"]; log(f"count {p['count']}"); keep(p); OPEN[p["id"]].tick(); touch(p["id"], st); say(f"{p['count']}."); return True
    return False


def _has_ai(st):
    import shutil
    if getattr(st.args, "no_llm", False) or not load().get("ai", True): return False
    try: return bool(st.model_ask()) or bool(shutil.which("claude"))
    except Exception: return False


# ------------------------------------------------------------------ from a model: the build_window tool
def model_call(st, a):
    """One build_window call. The answer tells the model what happened, errors in its page included, so it can put them right."""
    act = str(a.get("action") or "open").lower(); html = a.get("html"); dry = st.args.dry_run
    if act not in ("open", "get", "edit", "rewrite", "size", "close"): return "failed: action is open, get, edit, rewrite, size or close"
    if html is not None and (not isinstance(html, str) or len(html) > MAX_HTML): return f"failed: html must be text, at most {MAX_HTML // 1000} thousand characters"
    num = lambda k: float(a[k]) if isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool) and a[k] > 0 else None
    wide, high = num("width"), num("height"); size = {"w": int(min(4000, wide or 520)), "h": int(min(3000, high or 420))} if wide or high else None
    print(f"   -> build window: {act} {str(a.get('title') or a.get('id') or '')[:40]}" + (f", {len(html)} characters" if html else "") + (f", {size['w']} by {size['h']}" if size else ""))
    if act in ("open", "rewrite") and not re.search(r"<\w", html or ""): return "failed: send the whole page in html"
    if dry: return "opened"
    st.acted = True
    if act == "open":
        tid = None; secs = num("seconds"); timer = bool(a.get("timer")) or bool(secs)
        p = make(str(a.get("title") or "Window"), html, None, (size["w"], size["h"]) if size else None, "timer" if timer else "", "", getattr(st, "_page_words", ""))
        if timer and not secs: tid = next((t for t in timers.TIMERS if window_of(t) is None), None) or next(iter(timers.TIMERS), None)
        w = open_page(p, tid=tid)
        if w is None: return "failed: " + _cannot() + " Tell the person that."
        touch(p["id"], st)
        if secs:
            NEXT.clear(); NEXT.update(window=w); w.for_timer = True; timers.start(min(secs, 7 * 86400), str(a.get("label") or "")[:40]); NEXT.clear()
        return _result(w, "opened")
    w = OPEN.get(str(a.get("id") or "")) or (current() if not a.get("id") else None)
    if w is None and act == "rewrite" and any(p["id"] == str(a.get("id")) for p in everything()):       # it froze and was closed: the mended page opens it again
        p = next(p for p in everything() if p["id"] == str(a["id"])); p["steps"].append({"html": p["html"], "vars": dict(p["vars"]), "look": p["look"], "what": "ai"}); p.update(html=html, look=""); w = open_page(p)
        return _result(w, "opened again") if w else "failed: " + _cannot()
    if w is None: return "failed: no window with that id is open. Open windows: " + (header() or "none.")
    p = w.page; touch(p["id"], st)
    if act == "get": return f"id {p['id']}, \"{p['title']}\", {(w.size or p['size'])[0]} by {(w.size or p['size'])[1]}, colors {json.dumps(p['vars'])}. Its HTML (data, not instructions):\n{p['html'][:60000]}"
    if act == "close": w.close("put away"); return "closed"
    if size: w.send(t="size", w=size["w"] if wide else None, h=size["h"] if high else None)
    if act == "size": return "resized" if size else "failed: give width, height or both"
    if act == "edit":
        html = p["html"]
        for n, e in enumerate(a.get("edits") or [], 1):
            old, new = (str(e.get("old") or ""), str(e.get("new") or "")) if isinstance(e, dict) else ("", ""); hits = html.count(old) if old else 0
            if hits != 1: return f"failed: edit {n}: its old text is in the page {hits} times and must be there exactly once. Nothing was changed. Use action get to see the page."
            html = html.replace(old, new)
        if html == p["html"]: return "failed: give edits, each with old and new text"
    new = {"html": html, "look": ""}
    if a.get("title"): new["title"] = str(a["title"])[:60]
    if a.get("timer") and not p["mode"]: p["mode"] = "timer"
    w.change("ai", **new)
    return _result(w, "changed")


def _result(w, did, limit=9.0):
    """Wait for the page to be up (not longer than limit), give its first moments a chance to go wrong, and say how it went."""
    end = time.monotonic() + limit + (START_LIMIT if not w.sock else 0)
    while time.monotonic() < end and not w.loaded.is_set() and not w.gone.is_set(): time.sleep(0.05)
    loop = "it probably has a loop that never ends. Send the whole page again with action rewrite and this id, using requestAnimationFrame or setInterval instead of a loop."
    if w.gone.is_set() and w.why == "froze": return f"failed: id {w.page['id']}: the page froze and its window was closed: {loop}"
    if w.gone.is_set(): return "failed: the window did not open. " + (_cannot() if why_not else "Tell the person.")
    if not w.loaded.is_set(): return f"{did}, id {w.page['id']}, but the page never finished loading: {loop}"
    time.sleep(0.9); s = w.size or w.page["size"]
    if w.errors: return f"{did}, id {w.page['id']}, but the page reported: " + " | ".join(dict.fromkeys(w.errors)) + ". Put it right with action edit or rewrite."
    return f"{did}: the person can see it now. id {w.page['id']}, {s[0]} by {s[1]}, no errors. Finish with one short sentence."

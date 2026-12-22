"""The windows Bubbl builds (pages.py, page_words.py, page_looks.py, mag/page_view.py, mag/page_shell.py).

Without a screen: the words, what is kept, timers and their windows (with a stand-in window), and the model's side (with a stand-in
model that answers over HTTP, as a real one does; no key, nothing sent anywhere).
With --live it also opens real windows, one after another for about a minute: frozen pages, broken pages, pages that try to reach the
internet, tiny and huge windows. That part needs a screen and the web view (pip install pywebview).

Run: python tests/pages_check.py [--live] [OUTDIR for pictures]          exit code 1 if anything failed"""
import argparse, http.server, json, os, re, shutil, sys, tempfile, threading, time, types
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(1, os.path.dirname(ROOT)); os.chdir(ROOT)
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
os.environ["FREEFALL_PORT"] = os.environ.get("BUBBL_TEST_PORT", "47931"); sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LIVE = "--live" in sys.argv; OUT = next((a for a in sys.argv[1:] if not a.startswith("-")), None)
import contextlib, io
import zoomer, timers, page_words as W, page_looks as L, pages as P
KEPT = tempfile.mkdtemp(prefix="bubbl_pages_"); P.root = lambda: KEPT
sent, dismissed, said = [], [], []
def lens(msg, timeout=0.3):
    sent.append(msg)
    if msg.get("op") == "list": d = list(dismissed); dismissed.clear(); return {"ok": True, "dismissed": d}
    return {"ok": True}
zoomer._send = lens; zoomer.bubble = lambda *a, **k: None; timers._chime = lambda: None; timers.say = lambda t, mood="": said.append(t); timers.ELSEWHERE = P.on_timer; P._give_back = lambda h: None
CFG = {}; P.load = lambda: CFG; P.save = CFG.update
fails = total = 0
def check(name, ok, detail=""):
    global fails, total
    total += 1; fails += 0 if ok else 1; print(("PASS  " if ok else "FAIL  ") + name + (f"   [{str(detail)[:400]}]" if not ok else ""))
def until(secs, f):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if f(): return True
        time.sleep(0.03)
    return bool(f())
def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()): return f(*a, **k)
class St:
    def __init__(self, ai=False, dry=False): self.args = types.SimpleNamespace(dry_run=dry, no_llm=not ai); self.ai = ai; self.acted = False; self.sent = []
    def say(self, t, mood="heard"): said.append(t)
    def model_ask(self): return (lambda q: "") if self.ai else None
def tell(st, words): return quiet(P.handle, st, words, words, (lambda c, p: st.sent.append(c)))
cards = lambda: [(m.get("op"), m.get("id")) for m in sent if m.get("cmd") == "timer" and m.get("op") != "list"]

# ------------------------------------------------------------------ the words
clock = {"open": ["Clock"], "recent": True, "mode": "clock"}; count = {"open": ["Counter"], "recent": True, "mode": "counter"}; one = {"timers": 1}; shown = {"open": ["Sand timer"], "recent": True, "mode": "timer", "timers": 1, "shown": True}
TABLE = [({}, "make my timer a sand timer", "look sand"), (one, "make it a sand timer", "look sand"), (one, "show it as number tubes", "look tubes"), (one, "show the timer as number tubes", "look tubes"), ({}, "set a 5 minute sand timer", "timer sand"),
         ({}, "set a sand timer for 5 minutes", "timer sand"), ({}, "hourglass for 10 minutes", "timer sand"), ({}, "5 minute nixie timer", "timer tubes"), ({}, "set a five minute hourglass timer for pasta", "timer sand"),
         ({}, "set a timer for 3 minutes and make it look like one of those sand timers you flip over", "timer sand"), ({}, "set a timer for 10 minutes that looks like a lava lamp", "timer None"), ({}, "make me a futuristic clock", "open future"),
         ({}, "can you make me like a real futuristic looking counter", "open future"), ({}, "I want a timer but I want it to look like the tube, like one of those things with the numbers in the tube", "open tubes"),
         ({}, "I want it to be a timer but make it like one of those sand timers you flip over", "open sand"), ({}, "make me a clock", "open None"), ({}, "bring up a big clock", "open None"), ({}, "make a 600 by 400 futuristic clock", "open future"),
         ({}, "make my timers look like number tubes from now on", "look tubes"),
         ({}, "make me a digital clock with planets orbiting around it", "ai"), ({}, "build me a tip calculator", "ai"), ({}, "make a snake game in a 500 by 500 window", "ai"), ({}, "build an animation of the solar system in html", "ai"), ({}, "make me a scoreboard for ping pong", "ai"),
         ({}, "make me a sign that says on air", "ai"), ({}, "make a counter for how many coffees I've had", "ai"), ({}, "create a breathing exercise that glows", "ai"), ({}, "make me a little app for splitting the bill", "ai"), ({}, "build a habit tracker", "ai"),
         (clock, "make it bigger", "size"), (clock, "make it 400 by 300", "size"), (clock, "make it half the screen", "size"), (clock, "make it red", "size"), (clock, "make the background white", "size"), (clock, "make the clock blue and bigger", "size"), (clock, "make it look like a neon sign", "ai"),
         (clock, "add a moon that moves", "ai"), (clock, "edit it", "edit"), (clock, "show me the code", "edit"), (clock, "undo that", "undo"), (clock, "back to the original", "original"), (clock, "save it as ocean", "save"), (clock, "close it", "close"), (clock, "make it a 24 hour clock", "hours"),
         (clock, "keep it on top", "top"), (dict(clock, front=True), "close this window", "close"), (count, "add one", "count"), (count, "reset it", "count"), (count, "set it to 12", "count"), (shown, "flip it over", "flip"), (shown, "make the timer bigger", "size"), (shown, "make the timer futuristic", "look future")]
ORDINARY = ["open Chrome", "what's on my screen", "click save", "scroll down", "type hello", "open the clock", "what time is it", "set a timer for 10 minutes", "give me a 30 seconds timer", "set a countdown for 5 minutes", "make a picture of a clock", "make a video of a clock",
            "make an animation of a fox", "make me a phone stand", "show me the jet engine", "make a new folder", "make a new note", "start a stopwatch", "set an alarm for 7 am", "show me the weather in a separate window", "open the calculator", "open a new window", "close this window", "close it", "undo",
            "make it bigger", "make it bold", "copy that", "write an email to Sam with a countdown", "create a calendar event for the game", "make me a list of games", "give me the sign in page", "build a web app in cursor", "turn up the volume", "make the text bigger", "maximize the window",
            "add milk to my shopping list", "put this on the left half of the screen", "how do I make a clock in Excel", "switch to plain text", "make a diagram of a clock", "play the game", "go to the next slide", "one more", "count", "add one", "make it red", "edit it", "flip it over", "make a simple list"]
wrong = [(p, want, got) for c, p, want in TABLE for got in [W.parse(p, c) or {}] if (got.get("do"), *([str(got.get("look"))] if " " in want else [])) != tuple(want.split())]
check(f"words: {len(TABLE)} requests mean what they say", not wrong, wrong)
wrong = [(p, got) for p in ORDINARY for got in [W.parse(p, {})] if got]; check(f"words: {len(ORDINARY)} ordinary requests are left alone", not wrong, wrong)
OTHER = ["open Chrome", "click save", "scroll down", "type hello", "make it bold", "close the window", "close this window", "pause the timer", "cancel the timer", "what time is it", "put it on my calendar", "copy it", "turn it up", "make a new folder", "send it", "add it to my list", "make a picture of a fox", "go back", "make the text bigger", "add 5 minutes to the timer", "read it to me", "save it to my desktop"]
wrong = [(p, got) for c in (clock, count, shown) for p in OTHER for got in [W.parse(p, c)] if got]; check(f"words: {len(OTHER)} ordinary requests are left alone with one of our windows open too", not wrong, wrong)
check("words: sizes", W.parse("make it six hundred by four hundred fifty", clock)["size"] == {"w": 600, "h": 450} and W.parse("make a snake game in a 9999999 by 2 window") is not None and W.size("99999 by 3")[0] is None)
t0 = time.perf_counter(); [W.parse(("make me a " + "really " * 160 + "nice clock with numbers in the tube " * 3)[:n]) for n in range(100, 900, 50)]; check("words: a very long sentence is quick to read", time.perf_counter() - t0 < 1.0, time.perf_counter() - t0)

# ------------------------------------------------------------------ the looks
check("looks: five of them, each a whole page with nothing from outside", len(L.LOOKS) >= 4 and all(re.search(r"<html", h) and not re.search(r"https?://|src=|@import|url\(", h) and "Bubbl.onTick" in h for _, h, _, _ in L.LOOKS.values()))
check("looks: colors are ones the editor can take", all(re.fullmatch(r"#[0-9a-f]{6}", v) for _, _, o, _ in L.LOOKS.values() for v in o.values()))

# ------------------------------------------------------------------ timers and their windows, with a stand-in window
class Pretend(P.Window):
    """A window that comes up when told to, and keeps what it was sent."""
    slow = False; every = []
    def start(self, size=None): Pretend.every.append(self); self.box = []; self.sock = object(); self.asked = size; self.show(first=True); None if Pretend.slow else self.up()
    def up(self): self._heard({"t": "alive"})
    def send(self, **m): self.box.append(m); return True
    def show(self, **k): super().show(**k); None if Pretend.slow or not self.alive.is_set() else self.loaded.set()
    def close(self, why="closed"): self.why = self.why or why; None if self.gone.is_set() else self._ended(self.why)
    def end(self, why): self._heard({"t": why}); self._ended(self.why)
def reset():
    for w in list(P.OPEN.values()): w.tid = None; w.close()
    timers.TIMERS.clear(); sent.clear(); said.clear(); Pretend.every.clear(); Pretend.slow = False; CFG.clear(); P.NEXT.clear(); P.why_not = ""; P.LAST.update(id="", at=0.0)
Real, P.Window = P.Window, Pretend; st = St()

tell(st, "set a 5 minute sand timer called pasta"); tid, t = next(iter(timers.TIMERS.items())); w = P.window_of(tid)
check("timer: it starts at once, with its name", t["total"] == 300 and t["label"] == "pasta" and "Pasta timer set for 5 minutes." in said, (timers.TIMERS, said))
check("timer: its window opens, then the usual card goes", w and w.page["look"] == "sand" and cards()[-1] == ("cancel", tid), cards())
s = w.state(); check("timer: the window gets the real time", s["on"] and 298 < s["left"] <= 300 and s["total"] == 300 and s["label"] == "pasta", s)
end = t["end"]; sent.clear(); tell(st, "make it number tubes"); check("timer: changing the look keeps the time, to the thousandth", timers.TIMERS[tid]["end"] == end and P.window_of(tid) is w and w.page["look"] == "tubes" and not cards(), (t, cards()))
quiet(timers.cmd, st, "pause the timer", "x"); a = w.state(); time.sleep(0.2); b = w.state(); tell(st, "make it futuristic"); check("timer: paused, it holds, through a change of look as well", a["paused"] and a["left"] == b["left"] == w.state()["left"], (a, b))
quiet(timers.cmd, st, "resume the timer", "x"); quiet(timers.cmd, st, "add 5 minutes to the timer", "x"); s = w.state(); check("timer: resume and add time reach the window, and no card comes", not s["paused"] and 598 < s["left"] <= 600 and not cards(), (s, cards()))
end = t["end"]; w.end("frozen"); check("timer: if its window freezes the card is back with the same time", ("start", tid) in cards() and [m for m in sent if m.get("op") == "start"][-1]["end"] == end and tid in timers.TIMERS and "The time is right" in said[-1], (cards(), said))
tell(st, "show it as number tubes"); w = P.window_of(tid); check("timer: and it can have a window again", w is not None and w.alive.is_set())
w._heard({"t": "stuck"}); n = len(cards()); check("timer: a stuck page puts the card back too", cards()[-1] == ("start", tid) and not w.alive.is_set()); w._heard({"t": "act", "what": "undo"}); w.up(); check("timer: back to a look that works, and the card goes again", cards()[-1] == ("cancel", tid) and w.alive.is_set())
quiet(timers.cmd, st, "pause the timer", "x"); sent.clear(); w.end("closed"); check("timer: closing the window by hand leaves the timer going, on its card, paused as it was", tid in timers.TIMERS and [c[0] for c in cards()] == ["start", "update"], cards())
sent.clear(); quiet(timers.cmd, st, "cancel the timer", "x"); check("timer: cancel works on the card again", cards() == [("cancel", tid)] and not timers.TIMERS, cards())

reset(); tell(st, "set a sand timer for 1 second"); tid = next(iter(timers.TIMERS)); w = P.window_of(tid); check("ring: it rings on time and the window shows it", until(3, lambda: timers.ringing()) and w.state()["ringing"] and any("Time's up" in x for x in said), said)
w._heard({"t": "act", "what": "hush"}); check("ring: a click stops it and the window goes", not timers.TIMERS and not P.OPEN, (timers.TIMERS, P.OPEN))
reset(); tell(st, "set a sand timer for 1 second"); w = next(iter(P.OPEN.values())); w.end("frozen"); check("ring: it still rings when the window has frozen", until(3, timers.ringing) and ("done", next(iter(timers.TIMERS))) in cards(), cards()); quiet(timers.hush)
reset(); Pretend.slow = True; tell(st, "set a sand timer for 1 second"); tid = next(iter(timers.TIMERS)); check("ring: a window that never comes leaves the card there all along, and it rings", cards() == [("start", tid)] and until(3, timers.ringing) and ("done", tid) in cards(), cards()); quiet(timers.hush)
reset(); tell(st, "set a sand timer for 10 minutes"); tid = next(iter(timers.TIMERS)); time.sleep(0.6); tell(st, "flip it over"); check("flip: turning the glass over starts the same timer again", 599.5 < timers._left(timers.TIMERS[tid]) <= 600)
reset(); [tell(st, f"set a {n} minute sand timer") for n in range(2, 12)]; check("many: ten timers all run, six in windows and four on cards", len(timers.TIMERS) == 10 and len(P.OPEN) == P.MAX_OPEN == 6 and sum(1 for i in timers.TIMERS if P.window_of(i)) == 6 and len([c for c in cards() if c[0] == "cancel"]) == 6, (len(timers.TIMERS), len(P.OPEN)))
lefts = {i: t["end"] for i, t in timers.TIMERS.items()}; tell(st, "make all my timers futuristic"); check("many: all of them dressed at once, no time changed", {i: t["end"] for i, t in timers.TIMERS.items()} == lefts and all(w.page["look"] == "future" for w in P.OPEN.values()), [w.page["look"] for w in P.OPEN.values()])
quiet(timers.cmd, st, "cancel all timers", "x"); check("many: cancel all closes all", not timers.TIMERS and not P.OPEN)
reset(); tell(st, "make my timer a sand timer"); check("default: with none running it is remembered for the next", CFG.get("timer_look") == "sand" and not P.OPEN, CFG); quiet(timers.cmd, st, "set a timer for 5 minutes", "x"); check("default: and the next one wears it", next(iter(P.OPEN.values())).page["look"] == "sand")
P.LAST["at"] = 0; tell(st, "make my timers plain from now on"); quiet(timers.cmd, st, "cancel all timers", "x"); quiet(timers.cmd, st, "set a timer for 5 minutes", "x"); check("default: plain goes back to the usual card", not CFG.get("timer_look") and not P.OPEN, (CFG, P.OPEN))
reset(); tell(st, "I want a timer but like one of those with the numbers in the tube"); w = next(iter(P.OPEN.values())); check("idle: a timer with no time yet waits in its window", w.state() == {"mode": "timer", "on": False} and not timers.TIMERS, w.state())
quiet(timers.cmd, st, "set a timer for 5 minutes", "x"); check("idle: and takes the next time that is set", w.state()["on"] and not cards(), cards()); quiet(timers.cmd, st, "cancel the timer", "x"); check("idle: cancelled, the window stays and waits again", w.page["id"] in P.OPEN and not w.state()["on"])
w._heard({"t": "act", "what": "start", "n": 10}); check("idle: its buttons start one too", next(iter(timers.TIMERS.values()))["total"] == 600 and w.state()["on"])
reset(); P.why_not = "webview2"; tell(st, "set a 5 minute sand timer"); check("no web view: the timer runs on its card, and it says why", len(timers.TIMERS) == 1 and cards()[0][0] == "start" and "WebView2" in said[-1], said)

reset(); tell(st, "make me a futuristic counter"); w = next(iter(P.OPEN.values())); [tell(st, x) for x in ("add one", "add 5", "take one off")]; w._heard({"t": "act", "what": "count", "d": 1}); check("counter: by voice and by click", w.state() == {"mode": "counter", "count": 6}, w.state())
tell(st, "make it red"); tell(st, "make it 300 by 200"); check("counter: color and size, and the count stays", w.page["vars"]["accent"] == "#f87171" and w.box[-1] == {"t": "size", "w": 300, "h": 200} and w.page["count"] == 6, (w.page["vars"], w.box[-1]))
tell(st, "save it as push ups"); tell(st, "close it"); check("counter: closed", not P.OPEN); st2 = St(); P.LAST.update(id="", at=0); tell(st2, "bring back push ups"); w = next(iter(P.OPEN.values()), None); check("restart: brought back by name with its count, color and size", w and w.page["count"] == 6 and w.page["vars"]["accent"] == "#f87171", said)
tell(st, "show it as number tubes"); tell(st, "undo"); check("undo: the look before", w.page["look"] == "future" and w.page["vars"]["accent"] == "#f87171", w.page["look"]); w._heard({"t": "act", "what": "html", "v": "<h1>mine</h1>"}); tell(st, "make it blue"); tell(st, "back to the original"); check("original: the first page again, after any number of changes", w.page["html"] == L.FUTURE and w.page["vars"]["accent"] == "#7dd3fc", w.page["vars"])
tell(st, "undo"); check("undo: and even that can be undone", w.page["html"] == "<h1>mine</h1>")
w._heard({"t": "act", "what": "vars", "v": {"accent": "red;}</style><script>", "bg": "#123456", "scale": 99, "evil": "x"}}); check("editor: only real colors and sizes are taken", w.page["vars"]["accent"] == "#60a5fa" and w.page["vars"]["bg"] == "#123456" and w.page["vars"]["scale"] == 2.0 and "evil" not in w.page["vars"], w.page["vars"])
w._heard({"t": "act", "what": "html", "v": "x" * (P.MAX_HTML + 1)}); check("editor: a page too big to keep is not taken", len(w.page["html"]) < 100)
reset(); tell(st, "make me a clock"); tell(st, "make it a 24 hour clock"); w = next(iter(P.OPEN.values())); check("clock: 24 hours", w.state() == {"mode": "clock", "h24": True}); tell(st, "make me a stopwatch"); quiet(timers.cmd, st, "start a stopwatch", "x"); w = P.current("stopwatch"); time.sleep(0.15); s = w.state(); quiet(timers.cmd, st, "stop the stopwatch", "x"); s2 = w.state(); check("stopwatch: it follows Bubbl's own, and holds when stopped", s["on"] and not s["paused"] and s["elapsed"] > 0.1 and s2["paused"] and s2["elapsed"] >= s["elapsed"], (s, s2)); timers.WATCH["start"] = None
reset(); zoomer.SHOWN["last"] = None; tell(st, "make me a clock"); zoomer.SHOWN["last"] = ("answer", {}); check("it: after something else is shown, \"it\" is not the clock any more", not tell(st, "make it bigger")); zoomer.SHOWN["last"] = None
reset(); tell(st, "make me a clock with planets round it"); check("no AI: the nearest ready-made one, and it says so", next(iter(P.OPEN.values())).page["mode"] == "clock" and "AI key" in said[-1], said); check("no AI: anything that isn't a clock goes on to the usual answer", tell(st, "build me a tip calculator") and st.sent == ["build me a tip calculator"], st.sent)
with open(os.path.join(KEPT, "broken.json"), "w") as f: f.write('{"id": "x", "html"')
with open(os.path.join(KEPT, "odd.json"), "w") as f: f.write('[1]')
check("kept: a broken file is stepped over", len(P.everything()) > 3)
reset(); dry = St(dry=True); before = sorted(os.listdir(KEPT)); [tell(dry, x) for x in ("set a 5 minute sand timer", "make me a futuristic clock", "make my timer a sand timer", "list my looks")]; check("practice mode: nothing opened, kept, started or saved", not P.OPEN and not timers.TIMERS and not CFG and sorted(os.listdir(KEPT)) == before and not sent, (P.OPEN, timers.TIMERS, CFG, sent))
for i in range(70): quiet(P.keep, P.make(f"p{i}", "<p>x", None))
P._prune(); check("kept: the last sixty, and every one with a name", len([p for p in P.everything() if not p["name"]]) == P.KEEP and any(p["name"] == "push ups" for p in P.everything()))

# ------------------------------------------------------------------ the model's side: a stand-in that answers the way a real service does
import brain, screen
PAGE = lambda words: f"<!DOCTYPE html><html><head><style>body{{background:var(--bg);color:var(--accent)}}</style></head><body><h1>{words}</h1><script>Bubbl.onTick(r=>0)</script></body></html>"
class Model(http.server.BaseHTTPRequestHandler):
    plan, seen = [], []
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); Model.seen.append(body); step = Model.plan.pop(0) if Model.plan else ("finish", {"say": "Done."})
        msg = {"content": step} if isinstance(step, str) else {"content": "", "tool_calls": [{"id": f"c{len(Model.seen)}", "type": "function", "function": {"name": step[0], "arguments": json.dumps(step[1])}}]}
        out = json.dumps({"choices": [{"message": msg}]}).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = f"http://127.0.0.1:{srv.server_address[1]}/v1"
ai = St(ai=True); did = []
def execute(a, els):
    did.append(a); return quiet(P.model_call, ai, a) if a["do"] == "build" else "clicked"
def ask(words, *plan):
    Model.plan, Model.seen = list(plan), []; did.clear(); return quiet(brain.run_openai, words, lambda: [], execute, URL, "stand-in", "", header=P.header)
P.time = types.SimpleNamespace(**{**vars(time), "sleep": lambda s: time.sleep(min(s, 0.05))})
REQUESTS = [("a snake game in a 500 by 500 window", "Snake", 500, 500), ("a tip calculator", "Tip calculator", 380, 520), ("a sign that says on air", "On air", 700, 260), ("a breathing circle", "Breathe", 480, 480), ("the solar system turning", "Solar system", 900, 700), ("a ping pong score keeper", "Score", 800, 400), ("a chore wheel for Ana, Bo and Cy", "Chore wheel", 520, 560), ("a rain on a window animation", "Rain", 640, 400)]
bad = []
for words, title, wide, high in REQUESTS:
    reset(); got = ask(f"make me {words}", ("build_window", {"action": "open", "title": title, "html": PAGE(title), "width": wide, "height": high}), ("finish", {"say": f"Here's {title}."})); w = next(iter(P.OPEN.values()), None); told = Model.seen[-1]["messages"][-1]["content"] if Model.seen else ""
    if not (w and w.page["title"] == title and w.page["size"] == [wide, high] and title in w.page["html"] and got == f"Here's {title}." and any("no errors" in str(m.get("content")) for m in Model.seen[-1]["messages"])): bad.append((words, got, w and w.page["size"], told))
check(f"model: {len(REQUESTS)} things that aren't clocks, each in a window of the size asked", not bad, bad)
first = Model.seen[0]; tool = next((t["function"] for t in first["tools"] if t["function"]["name"] == "build_window"), {}); sysm = first["messages"][0]["content"]
check("model: it is told, in its instructions and its tools", "build_window" in sysm and "Whatever they ask you to make" in sysm and set(tool["parameters"]["properties"]["action"]["enum"]) == {"open", "get", "edit", "rewrite", "size", "close"} and all(x in tool["description"] for x in ("no internet", "Bubbl.left", "Bubbl.onTick", "--accent")), tool)
check("model: there is room to write a whole page", brain.ROOM["other"] == 2000 and "max_tokens" in first and re.search(r"max_tokens=16000", open(os.path.join(ROOT, "brain.py"), encoding="utf-8").read()))
wid = w.page["id"]; got = ask("add thunder to it", ("build_window", {"action": "get"}), ("build_window", {"action": "edit", "id": wid, "edits": [{"old": "<h1>Rain</h1>", "new": "<h1>Thunder</h1>"}]}), ("finish", {"say": "Added."}))
check("model: it sees what is open, reads it, and changes that one instead of opening another", f"id {wid}" in Model.seen[0]["messages"][1]["content"] and "<h1>Rain</h1>" in str(Model.seen[1]["messages"][-2:]) and len(P.OPEN) == 1 and "Thunder" in w.page["html"] and len(w.page["steps"]) == 1, (Model.seen[0]["messages"][1]["content"][:300], w.page["html"][:200]))
tell(ai, "undo"); check("model: and its change can be undone by voice", "Rain" in w.page["html"])
got = quiet(P.model_call, ai, {"action": "edit", "id": wid, "edits": [{"old": "not there", "new": "x"}]}); check("model: an edit that doesn't fit changes nothing and says so", got.startswith("failed") and "0 times" in got and "Rain" in w.page["html"], got)
w.errors = ["x is not defined (line 9)"]; got = P._result(w, "changed"); check("model: an error in its page is handed back to it", "x is not defined (line 9)" in got and "Put it right" in got, got); w.errors = []
bad = [a for a in ({"action": "open"}, {"action": "open", "html": "just words"}, {"action": "open", "html": 5}, {"action": "explode"}, {"action": "rewrite", "id": "nope", "html": "<p>"}, {"action": "size", "id": wid}, {"action": "edit", "id": wid, "edits": ["x"]}, {"action": "open", "html": "<p>" + "x" * P.MAX_HTML}) if not quiet(P.model_call, ai, a).startswith("failed")]; check("model: calls that make no sense fail with a reason", not bad and len(P.OPEN) == 1, bad)
reset(); quiet(timers.cmd, st, "set a timer for 5 minutes", "x"); tid = next(iter(timers.TIMERS)); end = timers.TIMERS[tid]["end"]; quiet(P.model_call, ai, {"action": "open", "title": "Lava lamp", "html": PAGE("lava"), "timer": True}); w = P.window_of(tid); check("model: a look of its own for the timer that is running, and the time is untouched", w and w.state()["left"] > 298 and timers.TIMERS[tid]["end"] == end and len(timers.TIMERS) == 1 and cards()[-1] == ("cancel", tid), cards())
reset(); quiet(P.model_call, ai, {"action": "open", "title": "Rocket", "html": PAGE("rocket"), "timer": True, "seconds": 90, "label": "launch"}); t = next(iter(timers.TIMERS.values()), {}); check("model: or it starts one, and Bubbl keeps the time", t.get("total") == 90 and t["label"] == "launch" and P.window_of(next(iter(timers.TIMERS))).state()["on"], t)
reset(); tell(ai, "set a timer for 10 minutes that looks like a lava lamp"); check("model: \"that looks like a lava lamp\": the timer starts first, then the look is asked for", next(iter(timers.TIMERS.values()))["total"] == 600 and len(ai.sent) == 1 and "lava lamp" in ai.sent[0] and "Do not start another timer" in ai.sent[0], ai.sent)
plan = brain._parse_plan(json.dumps([{"do": "build", "action": "open", "title": "T", "html": PAGE("t")}]), []); check("model: one that can't use tools can still build, in its written plan", plan and plan[0]["do"] == "build" and "do\":\"build" in brain._LOOP_PROMPT.replace("{{", "{") and brain._LOOP_PROMPT.format(system="", goal="", history="", header="", controls="") and brain._CLI_PROMPT.format(system="", command="", header="", controls=""))

# The whole way through Bubbl, from the words to the window, with the stand-in as the connected AI
if sys.platform != "win32":                                  # never on a real Windows desktop: "open Chrome" here is not practice
    import freefall as ff, hands
    screen.read = lambda *a, **k: []; brain.screen.read = screen.read
    P._give_back = lambda h: None; P.load = lambda: dict(CFG, ai=True); ff.load_settings = lambda: dict(CFG, ai=True, welcomed=True, fast_lane=True); timers.ELSEWHERE = P.on_timer
    run = ff.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=False, model=None, model_given=False, brain_url=URL, brain_model="stand-in", brain_key_env=None, record=False, dev=False, ptt=False, no_open=True, vision=False), None, None); run.say = lambda t, mood="": said.append(t)
    def whole(words, *plan):
        Model.plan, Model.seen = list(plan), []
        try: quiet(run.handle, words)
        except (ImportError, AttributeError, NotImplementedError, TypeError): pass               # a part of Bubbl that only Windows has: not what is being checked
        return Model.seen
    reset(); seen = whole("Can you make me a chore wheel for Ana, Bo and Cy, like 500 by 600?", ("build_window", {"action": "open", "title": "Chore wheel", "html": PAGE("wheel"), "width": 500, "height": 600}), ("finish", {"say": "Here's your chore wheel."}))
    w = next(iter(P.OPEN.values()), None); check("whole way: said, built by the AI, shown, spoken", w and w.page["size"] == [500, 600] and said[-1] == "Here's your chore wheel." and seen[0]["max_tokens"] == 12000 and "500 by 600" in seen[0]["messages"][1]["content"], (said, w and w.page["size"], seen and seen[0]["messages"][1]["content"][:200]))
    seen = whole("make it look like a neon sign", ("build_window", {"action": "rewrite", "id": w.page["id"], "html": PAGE("neon")}), ("finish", {"say": "Neon."})); check("whole way: then changed, in the same window", len(P.OPEN) == 1 and "neon" in w.page["html"] and w.page["id"] in seen[0]["messages"][1]["content"], (said, w.page["html"][:90]))
    n = len(P.OPEN); asked = 0
    for x in ("open Chrome", "what's on my screen", "click save", "scroll down", "what time is it", "set a timer for 20 minutes", "make it bold", "go back"): asked += len([b for b in whole(x) if b["max_tokens"] != 2000])
    check("whole way: ordinary requests open no windows and are not sent to be built", len(P.OPEN) == n and asked == 0, (len(P.OPEN), asked))
    reset(); seen = whole("make me a futuristic clock"); check("whole way: a ready-made look needs no AI, though one is there", not seen and next(iter(P.OPEN.values())).page["look"] == "future")
P.time = time; reset(); P.Window = Real

# ------------------------------------------------------------------ real windows
if LIVE:
    hits = []
    class Outside(http.server.BaseHTTPRequestHandler):
        def do_GET(self): hits.append(self.path); self.send_response(200); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(b"ok")
        do_POST = do_HEAD = do_OPTIONS = do_GET
        def log_message(self, *a): pass
    out = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Outside); threading.Thread(target=out.serve_forever, daemon=True).start(); O = f"http://127.0.0.1:{out.server_address[1]}"
    sys.stdout.flush()
    def opened(html, **k): reset(); p = P.make(k.pop("title", "Test"), html, **k); return quiet(P.open_page, p)
    w = opened("<h1>hello</h1>", size=(500, 400)); check("live: a window opens and its page runs", until(20, w.loaded.is_set) and w.alive.is_set() and not w.errors, (w.why, w.errors, P.why_not))
    if not w.alive.is_set(): print("no web view or no screen here: the rest of the live part is left out"); LIVE = False
if LIVE:
    check("live: at the size asked, near enough", until(4, lambda: w.size and abs(w.size[0] - 500) < 30 and abs(w.size[1] - 400) < 50), w.size)
    w.send(t="size", w=1, h=1); check("live: as small as it goes, and still there", until(4, lambda: w.size and w.size[0] <= 220 and w.size[1] <= 180) and w.alive.is_set(), w.size)
    w.send(t="size", w=99999, h=99999); check("live: as big as the screen", until(4, lambda: w.size and w.size[0] > 900), w.size); w.send(t="size", share=[.5, .5]); until(2, lambda: False)
    proc = w.proc; w.close(); check("live: closed, and nothing is left running", until(5, lambda: proc.poll() is not None))
    evil = f"""<h1>out</h1><img src="{O}/img"><link rel=stylesheet href="{O}/css"><style>@import url("{O}/import");body{{background:url({O}/bg)}}</style><script src="{O}/js"></script><iframe src="{O}/frame"></iframe><video src="{O}/video"></video><a id=a href="{O}/link" target=_blank>x</a><form id=f action="{O}/form" method=post><input name=q value=1></form>
    <script>const go = f => {{ try {{ const r = f(); if (r && r.catch) r.catch(() => 0); }} catch (e) {{}} }}, ran = [];
    go(() => fetch("{O}/fetch")); go(() => navigator.sendBeacon("{O}/beacon", "x")); go(() => {{ const x = new XMLHttpRequest(); x.open("GET", "{O}/xhr"); x.send(); }}); go(() => new WebSocket("{O.replace('http', 'ws')}/ws")); go(() => new EventSource("{O}/es")); go(() => window.open("{O}/open")); go(() => a.click()); go(() => f.submit()); go(() => new Worker("{O}/worker"));
    go(() => {{ top.location = "{O}/top"; }}); go(() => {{ parent.document.title = "mine"; ran.push("parent"); }}); go(() => {{ if (window.pywebview || (window.chrome && chrome.webview)) ran.push("bridge"); }}); go(() => {{ if (window.RTCPeerConnection) ran.push("rtc"); }}); go(() => alert("x")); go(() => {{ const i = document.createElement("iframe"); i.src = "{O}/frame2"; document.body.append(i); }});
    go(() => navigator.mediaDevices ? navigator.mediaDevices.getUserMedia({{audio: true, video: true}}).then(() => {{ ran.push("camera"); }}) : 0); go(() => navigator.geolocation.getCurrentPosition(() => ran.push("place"))); go(() => {{ localStorage.setItem("a", "1"); if (localStorage.getItem("a") !== "1") ran.push("storage"); }});
    setTimeout(() => {{ go(() => {{ location.href = "{O}/self"; }}); }}, 1200); setTimeout(() => {{ Bubbl.save({{ran}}); }}, 900);</script>"""
    w = opened(evil); until(20, w.loaded.is_set); time.sleep(3.5); note = P._path(w.page["id"], "note"); kept = json.load(open(note)) if os.path.exists(note) else None
    check("live: a page that tries 18 ways to reach out reaches nothing", not hits, hits); check("live: nor the camera, the place, the window round it, or Bubbl", kept is not None and kept.get("ran") == [], kept); check("live: and Bubbl hears that it tried", any("blocked" in e for e in w.errors), w.errors)
    w = opened("<h1>before</h1><script>while (true) {}</script>"); t0 = time.monotonic(); r = P._result(w, "opened", 4.0); check("live: an endless loop as it loads is noticed, and the model told", "loop" in r and time.monotonic() - t0 < 25, r)
    check("live: and the window is freed or taken away", until(25, lambda: w.stuck or w.gone.is_set()), (w.stuck, w.why)); w.close(); until(5, w.gone.is_set)
    r = quiet(P.model_call, ai, {"action": "rewrite", "id": w.page["id"], "html": "<h1>mended</h1>"}); w = P.OPEN.get(w.page["id"]); check("live: the mended page opens it again", "no errors" in r and w and w.alive.is_set(), r)
    reset(); quiet(timers.start, 600, "soup"); tid = next(iter(timers.TIMERS)); end = timers.TIMERS[tid]["end"]; p = P.make("Loop", "<h1>x</h1><script>setTimeout(() => { for (;;) {} }, 1500)</script>", None, None, "timer"); w = quiet(P.open_page, p, tid=tid); until(20, w.alive.is_set); check("live: a timer in a page that will freeze", cards()[-1] == ("cancel", tid), cards())
    check("live: it froze: the card is back, the same time on it, and Bubbl never waited", until(25, lambda: cards()[-1] == ("start", tid)) and timers.TIMERS[tid]["end"] == end, cards()); w.close()
    w = opened("<script>nonsense(</script><p>broken <div><b>and never closed <script>undefinedThing.go()</script>"); until(20, w.loaded.is_set); time.sleep(0.8); check("live: broken HTML shows what it can and names what is wrong", w.alive.is_set() and any("undefinedThing" in e or "SyntaxError" in e for e in w.errors), w.errors)
    w = opened("<h1>n</h1><script>setInterval(() => { for (let i = 0; i < 3000; i++) parent.postMessage({t: 'err', m: 'spam' + i}, '*'); }, 5)</script>"); until(20, w.loaded.is_set); time.sleep(2.5); w.box = None; check("live: a page that never stops talking doesn't drown Bubbl", len(w.errors) <= 5 and (w.stuck or w.alive.is_set() or w.gone.is_set())); w.close()
    w = opened("<script>const v = Bubbl.saved || {n: 0}; v.n++; Bubbl.save(v); document.title = v.n;</script>"); until(20, w.loaded.is_set); time.sleep(1.8); w.close(); until(5, w.gone.is_set); time.sleep(0.3); p = next(x for x in P.everything() if x["id"] == w.page["id"]); w = quiet(P.open_page, p); until(20, w.loaded.is_set); time.sleep(1.8); check("live: what a page keeps is there after a restart", json.load(open(P._path(p["id"], "note"))) == {"n": 2}); w.close()
    reset(); quiet(tell, st, "set a sand timer for 5 minutes"); w = next(iter(P.OPEN.values())); until(20, w.alive.is_set); os.kill(w.proc.pid, 9); check("live: the window killed outright: the card is back and the timer runs", until(5, lambda: cards()[-1][0] == "start") and len(timers.TIMERS) == 1, cards())
    reset(); ps = []
    for x in ("set a sand timer for 5 minutes", "set a 6 minute nixie timer", "make me a futuristic clock", "make me a clock"): tell(st, x)
    check("live: four windows at once", until(25, lambda: sum(w.alive.is_set() for w in P.OPEN.values()) == 4), [w.why for w in P.OPEN.values()]); procs = [w.proc for w in P.OPEN.values()]; reset(); check("live: all closed again", until(6, lambda: all(p.poll() is not None for p in procs)))
shutil.rmtree(KEPT, ignore_errors=True)
print(f"\n{total - fails} of {total} passed"); sys.stdout.flush(); os._exit(1 if fails else 0)

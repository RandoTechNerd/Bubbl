"""With no window open (every one minimized), what needs no window still works: the coin, the time, sums, opening things, the
sound. What does need one says so. With a window open, everything goes where it went before: a button called "Flip"
is still clicked. Heard by voice (a listener), since typing leaves a terminal open. Practice mode on the pretend computer,
once as each system. Run: python tests/no_window_check.py"""
import argparse, contextlib, io, os, sys, tempfile, threading
os.environ["BUBBL_PLATFORM"] = "fake"; os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_nowin_"); os.environ.setdefault("FREEFALL_PORT", "47843")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
import freefall, zoomer, lookup

for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
class Listener:
    stop = threading.Event(); busy = threading.Event()
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)
def steerer(dry=True):
    return freefall.Steerer(argparse.Namespace(window=None, dry_run=dry, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                               brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), Listener(), None)
st = steerer()
def ask(words, s=None):
    s = s or st; s.forced = None; buf = io.StringIO()
    with contextlib.redirect_stdout(buf): s.handle(words)
    return " | ".join(l.strip() for l in buf.getvalue().splitlines() if l.strip())
NO = "I can't find that window"
ANSWERS = {"flip a coin": "built in: coin", "heads or tails": "built in: coin", "flip a gold coin": "built in: coin", "roll a die": "built in: dice", "what's 5 miles in km": "8.05",
           "what time is it in Tokyo": "Tokyo", "is Bubbl free": "built in: faq", "tell me a joke": "built in:", "thank you": "built in:", "good morning": "built in:", "how many days until Christmas": "built in:",
           "open YouTube": "would open https://", "go to github.com": "would open https://github.com", "open Calculator": "alculator", "turn the volume up": "volumeup", "how tall is Mount Everest": "quick look-up"}
NEEDS = ["click Save", "type hello", "new tab", "click the second one"]
for system in ("fake", "mac", "win"):
    P.name = system
    for scene in ("nothing open", "all minimized"):
        P.reset(empty=True)
        if scene == "all minimized":
            for t in ("Desktop", "Desktop", "General"): P.show_window(P.add_window(t, klass="com.apple.finder"), "minimize")
        got = {w: ask(w) for w in ANSWERS}
        wrong = {w: o[:120] for w, o in got.items() if NO in o or ANSWERS[w].lower() not in o.lower()}
        check(f"{system}, {scene}: {len(ANSWERS)} requests that need no window are answered", not wrong, wrong)
        kept = {w: ask(w) for w in NEEDS}
        check(f"{system}, {scene}: what needs a window says so", all(NO in o for o in kept.values()), kept)
P.name = "fake"
import screen
P.reset(empty=True); P.add_window("Shop - Notepad", klass="Notepad", controls=[{"role": "button", "name": "Save", "rect": (10, 10, 60, 30), "value": ""}])
out = ask("flip a coin"); check("one window open: the coin as before", "built in: coin" in out and "[Shop - Notepad]" in out, out)
out = ask("click Save"); check("one window open: a click as before", 'click button "Save"' in out, out)
P.reset(empty=True); screen._WARM.clear(); P.add_window("Game", klass="Game", controls=[{"role": "button", "name": "Flip", "rect": (10, 10, 90, 30), "value": ""}])
out = ask("click Flip"); check("a button called Flip on screen still wins", "built in" not in out and 'click button "Flip"' in out, out)
P.reset(empty=True); s = steerer(dry=False); s.said = []; s.say = lambda t, mood="heard": s.said.append(t)
import time; ask("flip a coin", s); time.sleep(3)
check("really tossed, with nothing open: the bubble's coin, then the word", s.last_coin[0].capitalize() + "." in s.said and s.last_coin[1] == "silver", (s.said, getattr(s, "last_coin", None)))
s.unsure = True; out = ask(freefall.UNSURE + "so anyway I told him about it", s); check("room chatter with nothing open is not looked up", "quick look-up" not in out, out)

# Anything else goes to the AI, as it does with a window open (2026-12-22: it got "I can't find that window"). A stand-in service on
# this computer, through the real loop: it looks (nothing is open), starts an app, and answers.
import http.server, json
got = []; steps = [[("open_app", {"name": "Calculator"})], [("finish", {"say": "Here is your haiku."})]]
class AI(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); got.append(body); n = min(len(got), len(steps)) - 1
        calls = [{"id": f"c{len(got)}{i}", "type": "function", "function": {"name": k, "arguments": json.dumps(v)}} for i, (k, v) in enumerate(steps[n])]
        out = json.dumps({"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": calls}, "finish_reason": "tool_calls"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), AI); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.makedirs(os.path.dirname(freefall.SETTINGS_FILE), exist_ok=True); freefall.SETTINGS_FROZEN = False
def config(**c): json.dump({"brain_url": f"http://127.0.0.1:{srv.server_port}/v1", "brain_model": "stand-in", "key_ok": True, "ai": True, **c}, open(freefall.SETTINGS_FILE, "w"))
for system in ("mac", "win"):
    P.name = system; P.reset(empty=True); got.clear(); config()
    s = steerer(dry=False); s.args.no_llm = False; s.better = lambda *a: None; s.open_app = lambda name: f"now in {name}"
    out = ask("write me a haiku about rain", s)
    check(f"{system}, nothing open: the AI gets it, is told nothing is open, and answers", "Here is your haiku." in out and NO not in out and len(got) == 2 and "Nothing is open or in front" in json.dumps(got[0]), (out, len(got)))
    got.clear(); out = ask("click Save", s); check(f"{system}, nothing open: a click still says so, and costs no AI request", NO in out and not got, out)
    s.unsure = True; out = ask(freefall.UNSURE + "so anyway I told him about it", s); check(f"{system}, nothing open: talk in the room is left alone, not answered", NO not in out and not got, out)
    config(ai=False); out = ask("write me a haiku about rain", s); check(f"{system}, nothing open, basic mode: it says what that needs", "needs AI" in out and not got, out)
P.name = "fake"
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}"); sys.exit(1 if bad else 0)

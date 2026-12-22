""""Should I do it, show you how, or just answer?": asked only when a request could mean any of them, answered by voice or a click,
done that way and no other, and made a default after three in a row or in the person's own words. A stand-in AI on this computer,
through the real loop; the pretend computer, once as each system, with a window open and with none. Run: python tests/help_kind_check.py"""
import argparse, contextlib, glob, http.server, io, json, os, re, sys, tempfile, threading, time
os.environ["BUBBL_PLATFORM"] = "fake"; os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_kind_"); os.environ.setdefault("FREEFALL_PORT", "47857")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
import freefall, zoomer, brain, helpkind, mycity, pages
rows = []
for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})
zoomer.picks = lambda items, ttl=0: rows.append(list(items))
class Listener: stop = threading.Event(); busy = threading.Event()
bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else "")); ok or bad.append(name)

got = []; script = []
class AI(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); name, args = script.pop(0) if script else ("finish", {"say": "Done now."})
        out = json.dumps({"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [{"id": f"c{len(got)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}, "finish_reason": "tool_calls"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), AI); threading.Thread(target=srv.serve_forever, daemon=True).start()
def settings(): return json.load(open(freefall.SETTINGS_FILE, encoding="utf-8"))
def fresh(ai=True, **cfg):
    freefall.SETTINGS_FROZEN = False; os.makedirs(os.path.dirname(freefall.SETTINGS_FILE), exist_ok=True); got.clear(); script.clear(); rows.clear()
    json.dump({"brain_url": f"http://127.0.0.1:{srv.server_port}/v1", "brain_model": "stand-in", "key_ok": True, "ai": ai, **cfg}, open(freefall.SETTINGS_FILE, "w", encoding="utf-8"))
    s = freefall.Steerer(argparse.Namespace(window=None, dry_run=False, yes=False, quiet=True, no_llm=False, model=None, model_given=False, brain_url=None, brain_model=None,
                                            brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), Listener(), None)
    s.better = lambda *a: None; s.did = []; real = s.execute
    def execute(a, els):
        out = real(a, els) if helpkind.refused(s, a["do"]) or a["do"] in ("say", "read", "find", "point") else "done"; s.did.append((a["do"], out)); return out
    s.execute = execute; return s
def told(i): return json.dumps([m for m in got[i]["messages"] if m["role"] == "user"])      # what the AI was given for this request, without its standing rules
def ask(s, words):
    s.forced = None; buf = io.StringIO()
    with contextlib.redirect_stdout(buf): s.handle(words)
    return buf.getvalue()
Q = "Should I do it, show you how, or just answer?"
def desk(window=True):
    P.reset(empty=True)
    if window: P.add_window("Report - Notepad", klass="Notepad", controls=[{"role": "button", "name": "Bigger", "rect": (10, 10, 60, 30), "value": ""}])

for system in ("mac", "win"):
    P.name = system
    for scene in ("a window open", "nothing open"):
        desk(scene == "a window open"); at = f"{system}, {scene}: "; W = "is there a way to make this text bigger"
        s = fresh(); out = ask(s, W); check(at + "it asks, and nothing is done or sent to the AI", Q in out and not got and not s.did and rows[-1] == [("Do it", "do it"), ("Show me how", "show me how"), ("Just answer", "just answer")], out)
        script[:] = [("press_keys", {"combo": "ctrl+plus", "risky": False})]; out = ask(s, "do it")
        check(at + "'do it': the request goes on, marked as picked, and acts", ("key", "done") in s.did and "Done now." in out and W in told(0) and "do it for them now" in told(0) and rows[-1] == [], (out, s.did))
        s = fresh(); ask(s, W); script[:] = [("press_keys", {"combo": "ctrl+plus", "risky": False}), ("type_text", {"text": "x"}), ("open_app", {"name": "Word"})]; out = ask(s, "show me how")
        check(at + "'show me how': pressing, typing and opening are refused, whatever the AI tries", len(s.did) == 3 and all(r.startswith("refused") for _, r in s.did) and "SHOW ONLY" in told(0), s.did)
        s = fresh(); ask(s, W); script[:] = [("press_keys", {"combo": "ctrl+plus", "risky": False}), ("finish", {"say": "Yes, with control plus."})]; out = ask(s, "just answer")
        check(at + "'just answer': words only", "Yes, with control plus." in out and s.did and all(r.startswith("refused") for _, r in s.did), (out, s.did))
        s = fresh(); ask(s, W); out = ask(s, "never mind"); check(at + "'never mind': nothing", "Okay." in out and not got, out)
        s = fresh(); ask(s, W); out = ask(s, "flip a coin"); check(at + "another request instead is done, and the old one dropped", "built in: coin" in out and not got, out)
        ask(s, "do it"); check(at + "so a late 'do it' doesn't bring it back", not any("bigger" in json.dumps(g["messages"][-1]) for g in got), got[-1:] and got[-1]["messages"][-1])
        s = fresh(); ask(s, W); s._kind_asked["until"] = 0; out = ask(s, freefall.UNSURE + "do it"); check(at + "no answer in time: nothing", not s.did, s.did)
        s = fresh(); out = ask(s, "I need a budget tracker"); two = "do it in this app, " if scene == "a window open" else ""
        check(at + "something to make: a window is offered", f"Should I make that in a window, {two}or just answer?" in out and rows[-1][0] == ("Make a window", "make a window"), out)
        made = []; real = pages.model_call; pages.model_call = lambda st, a: made.append(a) or "open"
        script[:] = [("build_window", {"action": "open", "title": "Budget", "html": "<p>x</p>"})]; s.execute = type(s).execute.__get__(s); out = ask(s, "window, window, window"); pages.model_call = real
        check(at + "'window, window, window' makes it, and three in one breath gets the offer", len(made) == 1 and 'You keep picking "make a window". Want me to always do that?' in out, out)

P.name = "fake"; desk()
W = "is there a way to make this text bigger"
s = fresh(); outs = []
for n in range(3): ask(s, W); outs.append(ask(s, "do it"))
OFFER = 'You keep picking "do it". Want me to always do that?'
check("the offer comes with the third in a row, not before, after the answer", OFFER not in outs[0] + outs[1] and "Done now. " + OFFER in outs[2] and rows[-1] == [("Yes, always", "yes"), ("Keep asking", "no")], outs)
out = ask(s, "yes"); check("yes: kept", settings()["unclear_help"] == "do" and "From now on I'll just do it" in out, out)
got.clear(); s.did.clear(); script[:] = [("press_keys", {"combo": "ctrl+plus", "risky": False})]; out = ask(s, W); check("then it no longer asks, and does it", Q not in out and ("key", "done") in s.did, out)
out = ask(s, "ask me again"); check("'ask me again' brings the question back", settings()["unclear_help"] == "" and Q in ask(s, W), out)
s = fresh()
for n in range(3): ask(s, W); ask(s, "just answer")
out = ask(s, "no thanks"); more = ""
for n in range(4): ask(s, W); more += ask(s, "just answer")
check("no: it keeps asking, and never offers again", "I'll keep asking" in out and "You keep picking" not in more and not settings().get("unclear_help"), (out, more))
s = fresh(); more = ""
for a in ("do it", "do it", "show me how", "do it", "do it"): ask(s, W); more += ask(s, a)
check("three, but not in a row: no offer", "You keep picking" not in more, more)

DEFAULTS = {"default to steering": "do", "I just want you to click things": "do", "I just want to use you to click things. I don't use it to show me things.": "do", "default to showing me": "show", "always show me how": "show", "always make a window": "window",
            "default to a window": "window", "always just answer": "answer", "when you're not sure, default to steering": "do", "stop asking me and just do it": "do"}
wrong = {}
for w, k in DEFAULTS.items():
    s = fresh(); out = ask(s, w)
    if settings().get("unclear_help") != k or "home_city" in settings() or got: wrong[w] = (settings().get("unclear_help"), out[-120:])
check(f"{len(DEFAULTS)} ways to set a default", not wrong, wrong)
s = fresh(); mycity.common._get = lambda *a, **k: None; mycity.common.REACHED[0] = False; ask(s, "default to steering"); ask(s, "default to Seattle"); check("'default to steering' and 'default to Seattle' each go to their own", settings()["unclear_help"] == "do" and settings()["home_city"].lower().startswith("seattle"), settings())
s = fresh(); ask(s, W); script[:] = [("press_keys", {"combo": "ctrl+plus", "risky": False})]; ask(s, "default to steering"); check("said in answer to the question: kept, and this one done", settings()["unclear_help"] == "do" and ("key", "done") in s.did, s.did)
s = fresh(); out = ask(s, freefall.UNSURE + "I just want you to click things"); check("said in the room, without the name or 'default': not a setting", "unclear_help" not in settings(), out)

s = fresh(unclear_help="show"); ask(s, "make this text bigger"); out = told(-1); check("a clear request wins over a default", got and "They chose" not in out and "SHOW ONLY" not in out, out[:200])
s = fresh(unclear_help="do"); s.asked_yes = []; s.confirm = lambda what: s.asked_yes.append(what) or False
s.execute = type(s).execute.__get__(s); desk(); P.add_window("Trash - Files", klass="Files", controls=[{"role": "button", "name": "Delete", "rect": (10, 10, 90, 30), "value": ""}])
s.user_busy = lambda: False; import hands; hands.glide_to = lambda *a, **k: None; hands.cursor = lambda: (50, 20); pressed = []; hands.click = lambda *a, **k: pressed.append(1)
script[:] = [("click", {"id": 0, "risky": False})]; ask(s, "is there a way to delete these files"); check("a risky click still waits for a yes, default or not", s.asked_yes and not pressed, (s.asked_yes, pressed))
desk()
s = fresh(ai=False); out = ask(s, W); check("basic mode: no question, it says what that needs", Q not in out and "needs AI" in out, out)
s = fresh(); out = ask(s, freefall.UNSURE + W); check("heard without the name: it never asks", Q not in out, out)

# ordinary requests
seen = set()
for f in glob.glob(os.path.join(ROOT, "tests", "*.txt")):
    if re.search(r"page_sample|speech_model", f): continue
    for l in open(f, encoding="utf-8"):
        l = re.sub(r"^\[[^\]]*\]\s*", "", l.split(" => ")[0].strip())
        if l and l[0] != "#": seen.add(l)
hit = [l for l in seen if helpkind.unclear(l)]; check(f"none of the {len(seen)} ordinary requests in the phrase files is asked about", len(seen) > 2000 and not hit, hit)
CLEAR = ["click Save", "export this as a PDF", "can you export this as a PDF", "how do I export this", "show me how to export this", "what does this page say", "make me a budget tracker", "can I take ibuprofen with coffee",
         "is there a way to get to Portland without the highway", "is it possible to see the northern lights from Seattle", "can I add butter instead of oil", "is there a pharmacy near me", "could I get a refund on this", "I need a break",
         "a haiku about rain", "Ada Lovelace", "turn on dark mode", "dark mode", "full screen", "help me export this", "is there an app for tracking water", "can I ask you something", "write an email to Dana"]
hit = [w for w in CLEAR if helpkind.unclear(w)]; check(f"{len(CLEAR)} more clear ones go straight through", not hit, hit)
UNCLEAR = ["is there a way to make this text bigger", "can I export this as a PDF", "is it possible to merge two PDFs", "what about exporting this", "page numbers", "the export settings", "a budget tracker", "I need something to track my water", "can I freeze the top row", "any way to turn on dark mode"]
hit = [w for w in UNCLEAR if not helpkind.unclear(w)]; check(f"{len(UNCLEAR)} unclear ones are asked about", not hit, hit)
print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}"); sys.exit(1 if bad else 0)

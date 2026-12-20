"""'Bubbl auto improve: <feedback>' (2026-12-20): routed by its own words, with the request just before attached for the coding
agent, never room audio or keys. The agent, the snapshot and the screen are stand-ins: nothing is changed and no model is asked."""
import argparse, contextlib, glob, io, os, sys, tempfile
TMP = tempfile.mkdtemp(prefix="bubbl-autoimprove-"); os.makedirs(os.path.join(TMP, "Bubbl")); os.environ["APPDATA"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, screen, zoomer, selfedit, subprocess
bubbles = []
for name in dir(hands):
    if not name.startswith("_") and name not in ("cursor",) and callable(getattr(hands, name)): setattr(hands, name, lambda *a, **k: None)
hands._clip_set = lambda *a, **k: (_ for _ in ()).throw(AssertionError("the clipboard was touched"))
for name in dir(zoomer):
    if not name.startswith("_") and callable(getattr(zoomer, name)): setattr(zoomer, name, lambda *a, **k: {"ok": True})
zoomer.bubble = lambda text="", *a, **k: (bubbles.append(text), {"ok": True})[1]
subprocess.Popen = lambda *a, **k: (_ for _ in ()).throw(OSError("not run in this check"))
screen.foreground_window = lambda *a, **k: 55; screen.window_title = lambda h=None: "Untitled - Notepad"; screen.read = lambda *a, **k: []
assert selfedit.FEEDBACK.startswith(TMP), selfedit.FEEDBACK          # feedback files go to this check's own folder only

st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                         brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.practice_selfedit = True     # this check stands in for the agent itself, so it goes past the practice stop
said = []; st.say = lambda text, *a, **k: said.append(text); st.confirm = lambda what: False
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
def run(line):
    said.clear(); bubbles.clear()
    with contextlib.redirect_stdout(io.StringIO()) as b: st.forced = None; st.handle(line)
    return b.getvalue()

R = freefall.OUR_AUTOIMPROVE
for q, fb in [("auto improve that took too long", "that took too long"), ("Bubbl auto improve: you should have clicked Save not Save As", "you should have clicked Save not Save As"),
              ("Hey Bubbl, auto-improve, that was slow", "that was slow"), ("bubble auto improvement the bubble is too big", "the bubble is too big"),
              ("auto improve yourself, read slower", "read slower"), ("Auto improve.", "")]:
    m = R.match(q); check(f"'{q}' is auto improve", bool(m) and m.group("fb").strip(" ,:;-") == fb, m and m.group("fb"))
for q in ["bubble fix the font size", "fix the font", "improve the photo", "auto rotate the picture", "auto save the file", "improve yourself so the bubble is bigger"]:
    check(f"'{q}' is not", not R.match(q))

# The request just before: what it did, slow, with a key printed by accident
st._remember_request("Hey Bubbl, click save", "click save",
                     ["> click save   (click: Save As)\n", "   (slow: 3 s and no reply yet, waiting in timing.py:25 timed < models.py:537 _run)\n",
                      "   Saved it.\n", "   key: " + "sk-" + "ant-" + "x" * 24 + "\n"], 4.21, "hear 0.4 s, read 2.9 s, click 0.2 s", None,
                     [os.path.join(TMP, "x_1_before.jpg"), os.path.join(TMP, "x_2_after.jpg"), os.path.join(TMP, "x_3_filmstrip.jpg")])
st._remember_request("auto improve something", "auto improve something", ["x\n"], 0.1)
check("an auto improve request is not itself 'the last request'", st.last_req["command"] == "click save")
st.history.append(("open the weather", ["It's sunny. " + "AI" + "za" + "y" * 30]))

got = {}
selfedit.available = lambda: ""; selfedit.agent = lambda cfg: True
selfedit.snapshot = lambda: "backup"; selfedit.changed_since = lambda b: ([], []); selfedit.restore = lambda b: None
selfedit.remember = lambda *a, **k: None; selfedit.log = lambda *a, **k: None
selfedit.run_agent = lambda request, cfg, tick, prompt: (got.update(request=request, prompt=prompt), (True, "Nothing to change."))[1]
out = run("Bubbl auto improve: that took too long")
p = got.get("prompt", "")
check("the feedback reached the agent", got.get("request") == "that took too long", got.get("request"))
check("the bubble says Working on it: <feedback>", "Working on it: that took too long" in bubbles, bubbles[:3])
for piece, name in [("Heard: \"Hey Bubbl, click save\"", "what was heard"), ("Ran as: \"click save\"", "the command"), ("(click: Save As)", "the route"),
                    ("Saved it.", "what it said"), ("Took 4.21 s", "how long"), ("Time by stage: hear 0.4 s, read 2.9 s", "the timing line"),
                    ("Stall: (slow: 3 s", "the stall report"), ("Window in front: Untitled - Notepad", "the window"), ("x_3_filmstrip.jpg", "the pictures"),
                    ("start from the stage that took longest", "where to look when it was slow")]:
    check(f"prompt has {name}", piece in p, piece)
check("prompt has no key, from the request or the history", "sk-ant" not in p and "AIza" not in p and "[removed]" in p)
check("prompt has no room audio", "heard in the room" not in p.lower() and "recent audio" not in p.lower())

# Grey pictures: none offered
st._remember_request("click save", "click save", ["> click save\n"], 1.0, "", None, [])
check("no pictures when they were grey for privacy", "Screen pictures" not in "\n".join(selfedit.context_lines(st.last_req)))

# No agent: saved with its context, a short reply, nothing asked, clipboard untouched
selfedit.agent = lambda cfg: False; st.args.dry_run = False
st._remember_request("Hey Bubbl, click save", "click save", ["> click save   (click: Save As)\n"], 2.0, "read 1.8 s")
out = run("auto improve you should have clicked Save not Save As")
st.args.dry_run = True
files = [f for f in glob.glob(os.path.join(selfedit.FEEDBACK, "*.md"))]
body = open(files[-1], encoding="utf-8").read() if files else ""
check("no agent: saved to the feedback folder with the context", files and "you should have clicked Save not Save As" in body and "Ran as: \"click save\"" in body and "read 1.8 s" in body, files)
check("no agent: says Saved your feedback, asks nothing", said == ["Saved your feedback."], said)

out = run("auto improve")
check("nothing after it: asks what to improve", any("Tell me what to improve" in s for s in said), said)
calls = []; real = st.improve; st.improve = lambda *a, **k: calls.append(a)
run("bubble fix the font size"); st.improve = real
check("'Bubbl fix the font size' never starts a self-edit", not calls, calls)
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

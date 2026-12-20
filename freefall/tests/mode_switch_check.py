"""Switching AI or basic mode, and wake phrase or push to talk, by voice, in its own settings folder (2026-12-20).
Nothing is carried out and no model is asked: the model check, the yes/no question and the re-run are stand-ins."""
import argparse, contextlib, io, json, os, sys, tempfile
TMP = tempfile.mkdtemp(prefix="bubbl-modes-"); os.makedirs(os.path.join(TMP, "Bubbl"))
os.environ["APPDATA"] = TMP; os.environ.pop("ANTHROPIC_API_KEY", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, screen, zoomer, subprocess, webbrowser
opened = []
for name in dir(hands):
    if not name.startswith("_") and callable(getattr(hands, name)): setattr(hands, name, lambda *a, **k: None)
for name in dir(zoomer):
    if not name.startswith("_") and callable(getattr(zoomer, name)): setattr(zoomer, name, lambda *a, _n=name, **k: (opened.append((_n, a, k)), {"ok": True})[1])
screen.activate = lambda *a, **k: True; screen.read = lambda *a, **k: []; freefall.window_words = lambda hwnd: []
os.startfile = lambda *a: None; webbrowser.open = lambda *a, **k: None
subprocess.Popen = lambda *a, **k: (_ for _ in ()).throw(OSError("not run in this check"))

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
def cfg(): return freefall.load_settings()            # Bubbl's own view (its writes are buffered)
def put(d): freefall.save_settings({"ai": True, "mode": "wake", "claude_key": "", "ptt_key": "either", **d})

st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=False, model=None, model_given=False, brain_url=None, brain_model=None,
                                         brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
assert os.path.dirname(os.path.dirname(freefall.SETTINGS_FILE)) == TMP, freefall.SETTINGS_FILE      # only ever this check's own folder
freefall.SETTINGS_FROZEN = False      # a dry run keeps settings as they are; here switching them is the point, in TMP only
said = []; st.say = lambda text, *a, **k: said.append(text)
asked = []; answer = [True]; st.confirm = lambda what: (asked.append(what), answer[0])[1]
def run(line):
    said.clear(); asked.clear(); opened.clear(); buf = io.StringIO()
    with contextlib.redirect_stdout(buf): st.forced = None; st.handle(line)
    return buf.getvalue() + " | " + " | ".join(said)

# No key: "AI mode" never switches into a mode that can't work, it opens Settings at AI services.
for q in ["AI mode", "switch to AI mode", "turn on AI", "use AI", "go to AI mode", "enable AI"]:
    put({"setup_done": True, "ai": False}); out = run(q)
    check(f"no key, '{q}': says it needs a key and opens Settings", "AI mode needs a key, I'll open Settings." in said and cfg().get("ai") is False
          and any(n == "panel" and k.get("section") == "ai" for n, a, k in opened), out[-160:])
for q in ["basic mode", "switch to basic mode", "turn off AI", "no AI", "stop using AI", "disable AI"]:
    put({"setup_done": True, "ai": True}); out = run(q)
    check(f"'{q}': basic mode", cfg().get("ai") is False and any("Basic mode" in s for s in said), out[-120:])

# With a key: switches, and after "that one needs AI" offers to try the request again.
freefall.announce_brain = lambda: (True, "Test Model")
put({"setup_done": True, "ai": False, "claude_key": "stand-in"})
out = run("write me a poem about cactus")
check("basic mode: a request for AI says how to switch", any("Say \"AI mode\" or right-click the bubble" in s for s in said), out[-160:])
again = []; real_run = st.run; st.run = lambda command, *a, **k: again.append(command)
out = run("AI mode")
check("then 'AI mode': switches and says the model", cfg().get("ai") is True and "AI mode, using Test Model." in said, out[-160:])
check("and offers to try that again, and does", asked == ["Want me to try that again"] and again == ["write me a poem about cactus"], f"{asked} {again}")
again.clear(); out = run("basic mode"); out = run("AI mode")
check("no 'needs AI' just before: no offer", not asked and not again, f"{asked} {again}")
st.run = real_run

# How it listens.
put({"setup_done": True, "mode": "ptt"}); out = run("switch to wake phrase")
check("'switch to wake phrase'", cfg().get("mode") == "wake" and any("Wake phrase" in s for s in said), out[-120:])
out = run("push to talk mode")
check("'push to talk mode' (says which key)", cfg().get("mode") == "ptt" and any("hold Ctrl " in s for s in said), out[-120:])
put({"setup_done": True, "mode": "wake", "ptt_key": "rshift"}); out = run("use push to talk")
check("push to talk names the key chosen", any("hold Right Shift" in s for s in said), out[-120:])
put({"setup_done": True, "mode": "wake"}); out = run("both mode")
check("'both mode': Hey Bubbl or hold Ctrl", cfg().get("mode") == "both" and any("Hey Bubbl or hold Ctrl" in s for s in said), out[-120:])
for q in ["wake phrase mode", "go back to the wake word", "hands free mode", "switch to push to talk", "walkie talkie mode"]:
    m = freefall.OUR_WAKEMODE.match(q) or freefall.OUR_PTTMODE.match(q); check(f"'{q}' is a listening switch", bool(m))
for q in ["push the button", "talk to me", "wake me up at 7"]:
    check(f"'{q}' is not", not (freefall.OUR_WAKEMODE.match(q) or freefall.OUR_PTTMODE.match(q)))
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

"""Send phrases at the end of chat dictation (2026-12-20): "send message", "end of message", "prompt now", "Bubbl enter",
"Bubbl send", "Bubbl click send". A stand-in dictation session: no window is opened, no key is really pressed."""
import argparse, contextlib, io, os, sys, tempfile, time
TMP = tempfile.mkdtemp(prefix="bubbl-send-"); os.makedirs(os.path.join(TMP, "Bubbl")); os.environ["APPDATA"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, hands, screen, zoomer, subprocess
keys = []; shown = []
for name in dir(hands):
    if not name.startswith("_") and callable(getattr(hands, name)): setattr(hands, name, lambda *a, _n=name, **k: keys.append((_n,) + a))
for name in dir(zoomer):
    if not name.startswith("_") and callable(getattr(zoomer, name)): setattr(zoomer, name, lambda *a, **k: {"ok": True})
subprocess.Popen = lambda *a, **k: (_ for _ in ()).throw(OSError("not run in this check"))
HW = 777
box = []
screen.foreground_window = lambda *a, **k: HW
screen.focused_text = lambda *a, **k: " ".join(box)
screen.read = lambda *a, **k: [{"role": "button", "name": "Send message", "rect": (100, 100, 140, 120)}]
time.sleep = lambda s: None
st = freefall.Steerer(argparse.Namespace(window=None, dry_run=True, yes=False, quiet=True, no_llm=True, model=None, model_given=False, brain_url=None, brain_model=None,
                                         brain_key_env=None, record=False, dev=False, ptt=False, no_open=False, vision=False), None, None)
st.listener = None
def live_type(text, final=False):
    if final and text.strip(): box.append(text.strip()); st.dictating["chunks"].append(text.strip())
st.live_type = live_type
st.show_dictation = lambda text, mood="heard": shown.append(text)
asked = []; st.confirm = lambda what: (asked.append(what), False)[1]
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

def session(app="Claude", chatty=True, careful=False):
    box.clear(); keys.clear(); shown.clear(); asked.clear()
    st.dictating = {"box": {"name": "prompt"}, "orig": "", "pending": 0, "new": False, "hwnd": HW, "app": app, "at": (0, 0), "rect": (0, 0, 10, 10), "chunks": [],
                    "live": "", "last": time.monotonic(), "shown": "", "careful": careful, "hold": False, "warned": False, "chatty": chatty, "terms": ""}

def say(*lines):
    with contextlib.redirect_stdout(io.StringIO()):
        for line in lines: st.dictate(line)
enter = lambda: ("press", "enter") in keys

for phrase in ["send message", "end of message", "prompt now", "Bubbl enter", "bubble enter", "Bubbl send", "bubble send", "Bubbl click send", "bubble click send"]:
    session(); say(f"what is the tallest cactus {phrase}")
    check(f"'{phrase}' at the end: sent, phrase not typed", enter() and box == ["what is the tallest cactus"], f"{box} {keys[-2:]}")
    check(f"'{phrase}': the whole message shown first", any(s.startswith("Sending: what is the tallest cactus") for s in shown), shown[-2:])
for phrase in ["send message", "end of message", "prompt now", "Bubbl, enter", "bubble send", "Bubbl click send"]:
    session(); say("what is the tallest cactus", phrase)
    check(f"'{phrase}' on its own right after: sent", enter() and box == ["what is the tallest cactus"], f"{box}")
for line in ["I want to send message templates to Bob", "the end of message boards was sad", "write a prompt now and then", "my friend Bubbl sent a card"]:
    session(); say(line)
    check(f"mid-sentence, not sent: '{line}'", not enter() and box == [line], f"{box}")
session(); say("send message")
check("nothing typed yet: not sent", not enter() and "Nothing typed yet." in shown)

session(app="Inbox - Gmail", chatty=True, careful=True); say("see you at three send message")
check("email: never sent, the phrase not typed, a hint", not enter() and box == ["see you at three"] and any("only send after a yes" in s for s in shown), f"{box} {shown}")
session(app="Inbox - Gmail", chatty=True, careful=True); say("see you at three", "Bubbl enter")
check("email, on its own: never sent", not enter() and not asked)
session(app="Untitled - Notepad", chatty=False); say("shopping list eggs prompt now")
check("not a chat box (Notepad): not sent, hint", not enter() and box == ["shopping list eggs"] and any("only sends in a chat box" in s for s in shown), f"{box} {shown}")

session(); say("hello there. send it")
check("the old 'send it' still sends", enter() and box == ["hello there."], f"{box}")

# Enter only makes a new line (the text is still in the box after it): taken back, and the app's Send button is clicked
session(); st.args.dry_run = False
say("make it shorter send message")
st.args.dry_run = True
check("Enter makes a new line here: Backspace, then the Send button", ("press", "backspace") in keys and ("click",) in keys, keys)
print("ALL PASS" if not fails else f"{len(fails)} FAILED"); sys.exit(1 if fails else 0)

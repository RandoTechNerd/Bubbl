"""Ready check: the real listening loop with a stand-in listener (no microphone), speaking on but silent, its own lens
off screen on a test port, its own settings folder. Nothing shows on the screen and nothing is heard.

  - the wake phrase, in every spelling the recogniser really writes, with "what time is it": the answer is in the bubble
    within a second of the words ending, while the reply is still being "spoken" (the voice is a stand-in that takes
    as long as real speech, so a reply that waited for it would show up late)
  - paused and muted come back by voice; anything else said then is left alone
  - the weather question gets an answer (or the one-time "which city")
Routing of the rest (test pad, notes, edits, click by name, bubble size, reset) is in tests\\ready_phrases.txt for
route_check.py.
"""
import json, os, queue, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
APPDATA = tempfile.mkdtemp(prefix="bubbl_ready_"); os.makedirs(os.path.join(APPDATA, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=APPDATA, FREEFALL_PORT=os.environ.get("READY_CHECK_PORT", "47943"), FREEFALL_INSTANCE=".readycheck",
                  QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1")
SETTINGS = os.path.join(APPDATA, "Bubbl", "settings.json")
json.dump({"setup_done": True, "welcomed": True, "speak": True, "ai": False, "paused": False, "muted": False, "effects": os.environ.get("READY_EFFECTS", "1") != "0"}, open(SETTINGS, "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, voice, zoomer

shown = []; _bubble = zoomer.bubble
zoomer.bubble = lambda text="", state="idle", *a, **k: (shown.append((time.monotonic(), text or "", state)), _bubble(text, state, *a, **k))[1]
spoken = []


def fake_say_now(self, text):                     # as long as the words would take, with the microphone closed, but silent
    spoken.append((time.monotonic(), text))
    if self.listener: self.listener.muted.set()
    try: time.sleep(0.35 * len(text.split()))
    finally:
        if self.listener: self.listener.muted.clear()


voice.Mouth._say_now = fake_say_now
_init = voice.Mouth.__init__
def _mouth_init(self, *a, **k):
    _init(self, *a, **k); self.voice = self.voice or True          # "a voice is ready", even where SAPI is not
voice.Mouth.__init__ = _mouth_init


def put(**kv):
    d = json.load(open(SETTINGS, encoding="utf-8")); d.update(kv); json.dump(d, open(SETTINGS, "w"))


def setting(name):
    try: return json.load(open(SETTINGS, encoding="utf-8")).get(name)
    except Exception: return None


WAKES = ["Hey Bubbl, ", "Hey Bubble, ", "Hey bubbles, ", "He bubbles. ", "OK bubble, ", "Okay, bubble. ", "Okay Bubble, "]
results = []


def reply_after(n, t_said, test, within):
    while time.monotonic() - t_said < within:
        hit = next((t for t, text, _ in shown[n:] if test(text)), None)
        if hit: return hit - t_said
        time.sleep(0.02)
    return None


class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
        self.timing = None; self.early_last = True
    def start(self):
        def feed():
            time.sleep(2.5)
            for w in WAKES:
                n = len(shown); t = time.monotonic(); self.heard.put(w + "what time is it?")
                lat = reply_after(n, t, lambda x: x.startswith("It is"), 4.0)
                results.append((f"{w.strip()!r} what time is it: the answer shows within 1 s, speaking on", lat is not None and lat < 1.0, f"{lat:.2f}s" if lat is not None else "no answer"))
                time.sleep(2.0)
            n = len(shown); t = time.monotonic(); self.heard.put("Hey Bubbl, what's the weather?")
            lat = reply_after(n, t, lambda x: "weather" in x.lower() or "°" in x or "degrees" in x.lower(), 8.0)
            results.append(("Hey Bubbl, what's the weather: an answer (or which city)", lat is not None, f"{lat:.2f}s" if lat is not None else "no answer"))
            time.sleep(2.0)
            for state, back in (({"paused": True}, "He bubbles. Unpause."), ({"muted": True}, "Hey Bubble unmute.")):
                put(**state); time.sleep(1.5)
                n = len(shown); self.heard.put("Hey Bubbl, what time is it?"); time.sleep(1.5)
                ignored = not any(x.startswith("It is") for _, x, _ in shown[n:])
                self.heard.put(back); time.sleep(1.6)
                results.append((f"{list(state)[0]}: other requests left alone, then {back!r} brings it back", ignored and not setting("paused") and not setting("muted"),
                                f"ignored={ignored} paused={setting('paused')} muted={setting('muted')}"))
            self.heard.put("Hey Bubbl, goodbye")
        threading.Thread(target=feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None


voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
sys.argv = ["freefall.py", "--no-llm", "--no-open", "--no-setup"]            # not --quiet: replies are "spoken" (silently)
try:
    freefall.main()
except SystemExit:
    pass
results.append(("replies were spoken (in the background, silently)", len(spoken) >= 5, str(len(spoken))))
for name, ok, extra in results:
    print(("PASS " if ok else "FAIL ") + f"{name}  [{extra}]")
bad = [r for r in results if not r[1]]
print(f"{len(results) - len(bad)} of {len(results)} passed")
os._exit(1 if bad or not results else 0)

"""Paused and muted, by voice, through the real listening loop (a stand-in listener "hears" a script; no microphone).
Paused still listens, for "come back" only; muted too (unless "stop listening completely" is chosen). Every other
request is left alone. Each spelling of the name the recogniser really writes is tried. (2026-12-18: paused could
only be clicked back, "it's not unmuting".)

Runs its own lens off screen (Qt offscreen) on a test port, with its own settings folder. Nothing shows on the screen.
"""
import json, os, queue, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
APPDATA = tempfile.mkdtemp(prefix="bubbl_pause_"); os.makedirs(os.path.join(APPDATA, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=APPDATA, FREEFALL_PORT=os.environ.get("PAUSE_CHECK_PORT", "47935"), FREEFALL_INSTANCE=".pausecheck",
                  QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1")
SETTINGS = os.path.join(APPDATA, "Bubbl", "settings.json")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False, "paused": True}, open(SETTINGS, "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, voice, zoomer

shown = []; _bubble = zoomer.bubble
zoomer.bubble = lambda text="", state="idle", *a, **k: (shown.append((time.monotonic(), text, state)), _bubble(text, state, *a, **k))[1]


def setting(name):
    try: return json.load(open(SETTINGS, encoding="utf-8")).get(name)
    except Exception: return None


def put(**kv):
    d = json.load(open(SETTINGS, encoding="utf-8")); d.update(kv); json.dump(d, open(SETTINGS, "w"))


WAKES = ["Hey Bubbl, ", "Hey Bubble ", "Hey bubbles, ", "He bubbles. ", "OK bubble, ", "Okay bubble, ", ""]
UNPAUSE = ["unpause", "un pause", "resume", "carry on", "keep going", "wake up", "start again", "you can go"]
UNMUTE = ["unmute", "un mute", "I'm mute", "turn the mic back on", "start listening"]
IGNORED = ["Hey Bubbl, what time is it?", "Hey Bubbl, open the test pad.", "Yeah."]
steps = []                       # (what to set first, what is heard, paused afterwards, muted afterwards, name)
for i, word in enumerate(UNPAUSE):
    for w in (WAKES if i < 2 else WAKES[:1] + WAKES[3:4] + WAKES[-1:]):
        steps += [({"paused": True}, IGNORED[i % 3], True, False, "paused: other requests left alone"), (None, w + word + ".", False, False, f"paused -> {w + word!r}")]
for i, word in enumerate(UNMUTE):
    for w in (WAKES if i < 2 else WAKES[:1] + WAKES[3:4] + WAKES[-1:]):
        steps += [({"muted": True, "paused": False}, IGNORED[i % 3], False, True, "muted: other requests left alone"), (None, w + word + ".", False, False, f"muted -> {w + word!r}")]

results = []; offs = []


class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
    def start(self):
        def feed():
            time.sleep(2.0)
            for first, text, want_p, want_m, name in steps:
                if first: put(**first); time.sleep(1.4)                      # the loop reads the settings about once a second
                offs.append(self.off.is_set() and bool(setting("paused")))
                n = len(shown); self.heard.put(text); time.sleep(1.6)
                p, m = bool(setting("paused")), bool(setting("muted"))
                answered = [t for _, t, _ in shown[n:] if t and t not in ("Paused", "Muted", "Listening")]
                results.append((name, text, p == want_p and m == want_m and not (want_p or want_m) or (p == want_p and m == want_m and not answered),
                                f"paused={p} muted={m} said={answered[:1]}"))
            self.heard.put("Hey Bubbl, goodbye")
        threading.Thread(target=feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None


voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
sys.argv = ["freefall.py", "--quiet", "--no-llm", "--no-open", "--no-setup"]
try:
    freefall.main()
except SystemExit:
    pass
bad = [r for r in results if not r[2]]
for name, text, ok, extra in results:
    if not ok or "-v" in sys.argv: print(("PASS " if ok else "FAIL ") + f"{name}: {text!r}  [{extra}]")
print(f"paused kept listening: {not any(offs)}")
print(f"{len(results) - len(bad)} of {len(results)} passed" + ("" if not any(offs) else " (but paused turned the microphone off)"))
os._exit(1 if bad or any(offs) else 0)

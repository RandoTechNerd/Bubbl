"""Awake and asleep, through the real listening loop (a stand-in listener "hears" a script; requests are recorded, not
carried out; its own lens off screen on a test port; nothing shows on the screen).

  asleep: only the wake phrase wakes it; awake: a real request needs no name, chatter is left alone; "go to sleep";
  "Hey Bubbl" and then nothing: "Still here, what do you need?" within about 6 s, and it stays awake;
  "stay awake for 20 minutes" saves 20; awake time 0: every request needs the name; the bubble is told (its ring).
"""
import json, os, queue, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
APPDATA = tempfile.mkdtemp(prefix="bubbl_awake_"); os.makedirs(os.path.join(APPDATA, "Bubbl"), exist_ok=True)
os.environ.update(APPDATA=APPDATA, FREEFALL_PORT=os.environ.get("AWAKE_CHECK_PORT", "47947"), FREEFALL_INSTANCE=".awakecheck",
                  QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1")
SETTINGS = os.path.join(APPDATA, "Bubbl", "settings.json")
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False, "awake_minutes": 5}, open(SETTINGS, "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import freefall, voice, zoomer

handled = []; shown = []; awake_msgs = []
freefall.Steerer.handle = lambda self, command, keep_app=False: handled.append(command.lstrip(freefall.UNSURE))
_b = zoomer.bubble
zoomer.bubble = lambda text="", state="idle", *a, **k: (shown.append((time.monotonic(), text or "")), _b(text, state, *a, **k))[1]
_aw = zoomer.awake
zoomer.awake = lambda left, total=300.0: (awake_msgs.append((time.monotonic(), left)), _aw(left, total))[1]


def put(**kv):
    d = json.load(open(SETTINGS, encoding="utf-8")); d.update(kv); json.dump(d, open(SETTINGS, "w"))


results = []


def check(name, ok, extra=""):
    results.append((name, ok, extra))


class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
        self.timing = None; self.early_last = True
    def say(self, text, wait=1.6):
        n = len(handled); self.heard.put(text); time.sleep(wait); return [h for h in handled[n:]]
    def start(self):
        def feed():
            time.sleep(2.5)
            check("asleep: a request without the name is left alone", self.say("scroll down.") == [])
            got = self.say("Hey Bubbl, what time is it?"); time.sleep(1.2)
            check("the wake phrase: the request is taken, and the bubble shows it awake", any("time" in g for g in got) and any(l > 0 for _, l in awake_msgs), str(got))
            check("awake: a real request needs no name", any("scroll" in g for g in self.say("scroll down.")))
            check("awake: chatter in the room is left alone", self.say("I think the game was great last night honestly.") == [])
            n_aw = len(awake_msgs); self.say("Hey Bubbl, go to sleep.")
            check("\"go to sleep\": asleep (the bubble is told)", any(l == 0 for _, l in awake_msgs[n_aw:]))
            check("asleep again: no name, nothing taken", self.say("scroll down.") == [])
            n = len(shown); self.heard.put("Hey Bubbl."); t0 = time.monotonic(); still = None
            while time.monotonic() - t0 < 9 and still is None:
                still = next((t for t, x in shown[n:] if x.startswith("Still here")), None); time.sleep(0.1)
            check("\"Hey Bubbl\" and then nothing: \"Still here, what do you need?\" within about 6 s", still is not None and still - t0 < 7.5, f"{(still - t0) if still else 'never'}")
            check("and it stays awake: the next request needs no name", any("scroll" in g for g in self.say("scroll down.")))
            # 2026-12-20, filming a Short in basic mode: "wake up" needed AI, "Hey hey Bubbl" was not the wake phrase, and after
            # "unpause" the next request still needed the name.
            self.say("Hey Bubbl, go to sleep."); n_aw = len(awake_msgs); n = len(shown)
            got = self.say("Hey Bubbl, wake up.")
            check("\"wake up\" in basic mode: awake, no AI needed", got == [] and any(l > 0 for _, l in awake_msgs[n_aw:])
                  and not any("needs AI" in x for _, x in shown[n:]), str([x for _, x in shown[n:]][:3]))
            check("and after \"wake up\" the next request needs no name", any("scroll" in g for g in self.say("scroll down.")))
            self.say("Hey Bubbl, go to sleep.")
            check("\"Hey hey Bubbl\" is the wake phrase", any("time" in g for g in self.say("Hey hey Bubbl, what time is it?")))
            self.say("Hey Bubbl, go to sleep."); put(paused=True); time.sleep(1.5)       # paused, as the bubble's click does
            check("paused: a request without the name is left alone", self.say("scroll down.") == [])
            self.say("Hey Bubbl, unpause.")
            check("back from pause by the wake phrase: the next request needs no name", any("scroll" in g for g in self.say("scroll down.")))
            self.say("Hey Bubbl, stay awake for 20 minutes.")
            check("\"stay awake for 20 minutes\" saves 20", json.load(open(SETTINGS, encoding="utf-8")).get("awake_minutes") == 20)
            self.say("Hey Bubbl, go to sleep."); put(awake_minutes=0); time.sleep(1.2)
            self.say("Hey Bubbl, what time is it?")
            check("awake time off: straight after a request, the next one still needs the name", self.say("scroll down.") == [])
            self.heard.put("Hey Bubbl, goodbye")
        threading.Thread(target=feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None


voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
sys.argv = ["freefall.py", "--quiet", "--no-llm", "--no-setup"]
try:
    freefall.main()
except SystemExit:
    pass
for name, ok, extra in results:
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
bad = [r for r in results if not r[1]]
print(f"{len(results) - len(bad)} of {len(results)} passed")
sys.stdout.flush(); os._exit(1 if bad or not results else 0)      # os._exit skips the flush: piped, the results were lost

"""Things to do later, through the real listening loop, the real clock thread and the real worker, in real time (about 45 s). A
stand-in listener "hears" a script and a stand-in chat app gets the messages; nothing real is clicked or sent.

  the yes up front goes to the question, not into a new request; the message goes at its time by itself; "stop" in the warning
  holds it, and Bubbl still answers other requests while its question is open; "go ahead" without the name; "cancel the message
  to Miriam" and "cancel the timer" are not swallowed as "stop"; heard without the name while awake.
"""
import json, os, queue, sys, tempfile, threading, time
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(1, HERE); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_laterloop_"); os.makedirs(os.path.join(A, "Bubbl"))
os.environ.update(APPDATA=A, FREEFALL_PORT=os.environ.get("LATER_PORT", "47978"), FREEFALL_INSTANCE=".laterloop", QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1"); os.environ.pop("ANTHROPIC_API_KEY", None)
json.dump({"setup_done": True, "welcomed": True, "speak": False, "ai": False, "awake_minutes": 5}, open(os.path.join(A, "Bubbl", "settings.json"), "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import appdir, freefall, timers, voice                                                   # noqa: E402
import schedule as S, schedule_do as D                                           # noqa: E402
from later_desk import desk, install, Chat, Notes                                # noqa: E402
freefall.Steerer.marks_screen = lambda self: (0, 0, 1920, 1040)
install(fast=False); D.locked = lambda: False; D.hands_off = lambda quiet=1.5: True
said = []; freefall.Steerer.say = lambda self, text, mood="heard": (said.append(text), setattr(self, "last_said", text), text.rstrip().endswith("?") and self.__dict__.update(asked=text, asked_until=time.monotonic() + 45))[0]
results = []


def put(**kv):
    p = os.path.join(A, "Bubbl", "settings.json"); d = json.load(open(p, encoding="utf-8")); d.update(kv); f = open(p + ".n", "w"); json.dump(d, f); f.close(); appdir.swap_in(p + ".n", p)


def check(name, ok, extra=""): results.append((name, bool(ok), extra))


def until(ok, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not ok(): time.sleep(0.05)
    return bool(ok())


class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
        self.timing = None; self.early_last = True
    def start(self): threading.Thread(target=self.feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None
    def feed(self):
        try: self.script()
        except Exception as e: check(f"the script ran ({type(e).__name__}: {e})", False)
        self.heard.put("Hey Bubbl, goodbye")
    def script(self):
        chat = desk.add(Chat(["Dana Reed", "Miriam Lopez"])); desk.add(Notes()); hear = self.heard.put
        time.sleep(1.5); hear("Hey Bubbl, in 3 seconds, message Miriam on WhatsApp saying I'll be right there, and click send.")
        check("the question comes at once, read back whole", until(lambda: any("Miriam Lopez" in x and "right there" in x and x.endswith("?") for x in said), 6), said[-2:]); hear("Yes.")
        check("the yes is taken as the answer", until(lambda: any("it's set" in x for x in said), 4), said[-2:])
        check("it goes at its time, by itself, once", until(lambda: chat.sent == [("Miriam Lopez", "I'll be right there")], 22), (chat.sent, said[-2:])); until(lambda: any(x.startswith("Sent to") for x in said), 4)
        n = len(said); hear("in 2 seconds, message Miriam saying second one")               # no name: Bubbl is still awake
        check("heard without the name while awake", until(lambda: any("Second one" in x for x in said[n:]), 6), said[n:]); hear("Yes.")
        until(lambda: any("it's set" in x for x in said[n:]), 4); put(awake_minutes=0)       # always say the name: "stop" still needs none here
        until(lambda: any("taking the mouse" in x for x in said[n:]), 14); time.sleep(0.6); hear("Stop.")
        check("'stop' in the warning holds it, with no name in front", until(lambda: any("Stopped" in x for x in said[n:]), 6) and len(chat.sent) == 1, (chat.sent, said[n:]))
        n = len(said); hear("Hey Bubbl, set a timer for 10 minutes")
        check("other requests still work while its question is open", until(lambda: any("Timer set" in x for x in said[n:]), 5), said[n:])
        n = len(said); hear("Hey Bubbl, cancel the timer"); check("'cancel the timer' reaches the timer", until(lambda: not timers.TIMERS, 4), said[n:])
        hear("Hey Bubbl, go ahead."); check("'go ahead' sends the one it held", until(lambda: len(chat.sent) == 2, 14), (chat.sent, said[-3:])); until(lambda: said[-1].startswith("Sent to"), 4)
        n = len(said); hear("Hey Bubbl, in 20 minutes message Miriam saying third one"); until(lambda: any("Third one" in x for x in said[n:]), 6); hear("Yes."); until(lambda: any("it's set" in x for x in said[n:]), 4)
        hear("Hey Bubbl, cancel the message to Miriam."); check("'cancel the message to Miriam' cancels it", until(lambda: S.live() == [], 5), said[-2:])
        check("nothing else was sent", len(chat.sent) == 2, chat.sent)


voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
sys.argv = ["freefall.py", "--quiet", "--no-llm", "--no-setup"]
real_sleep = D.SLEEP[0]; D.SLEEP[0] = lambda s: real_sleep(0.2 if s == 6.0 else s)      # no wait for start-up talk that isn't there
try:
    freefall.main()
except SystemExit:
    pass
except ModuleNotFoundError as e:
    print(f"SKIPPED: the listening loop does not run on this computer yet ({e})"); os._exit(0)
for name, ok, extra in results:
    print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:300]}]" if extra and not ok else ""))
bad = [r for r in results if not r[1]]
print(f"{len(results) - len(bad)} of {len(results)} passed"); os._exit(1 if bad or not results else 0)

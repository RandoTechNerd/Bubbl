"""Filming with Bubbl on, through the real listening loop and the real worker (about 25 s). A stand-in listener "hears" someone
make a video; nothing real is clicked.

  what is said to the audience is never answered, shown or acted on, even when it sounds like a request; tags work with no name
  in front and "Hey Bubbl" still works; Bubbl keeps its voice out of the video; push to talk still hears tags; muted, it hears none.
"""
import json, os, queue, sys, tempfile, threading, time
if sys.platform != "win32": os.environ.setdefault("BUBBL_PLATFORM", "fake")
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); sys.path.insert(1, HERE); os.chdir(ROOT)
A = tempfile.mkdtemp(prefix="bubbl_creatorloop_"); os.makedirs(os.path.join(A, "Bubbl")); VID = os.path.join(A, "Videos"); os.makedirs(VID)
os.environ.update(APPDATA=A, HOME=A, USERPROFILE=A, BUBBL_NOTES_DIR=os.path.join(A, "notes"), BUBBL_VIDEO_DIR=VID, BUBBL_OBS_DIR=os.path.join(A, "no obs"), FREEFALL_PORT=os.environ.get("LATER_PORT", "47979"), FREEFALL_INSTANCE=".creatorloop", QT_QPA_PLATFORM="offscreen", BUBBL_TEST_SYSTEM_OFF="1"); os.environ.pop("ANTHROPIC_API_KEY", None)
SET = os.path.join(A, "Bubbl", "settings.json"); json.dump({"setup_done": True, "welcomed": True, "speak": True, "ai": False, "awake_minutes": 5}, open(SET, "w"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import appdir                                                                    # noqa: E402
appdir.DIR = os.path.join(A, "Bubbl")
import freefall, voice, zoomer                                                   # noqa: E402
import creator, videonotes as V                                                  # noqa: E402
freefall.Steerer.marks_screen = lambda self: (0, 0, 1920, 1040)
said = []; ran = []; shown = []; spoken = []; results = []
freefall.Steerer.say = lambda self, text, mood="heard": (said.append(text), setattr(self, "last_said", text), text.rstrip().endswith("?") and self.__dict__.update(asked=text, asked_until=time.monotonic() + 45))[0]
real_handle = freefall.Steerer.handle
freefall.Steerer.handle = lambda self, command, keep_app=False: (ran.append(command.lstrip(freefall.UNSURE)), real_handle(self, command, keep_app))[1]
real_bubble = zoomer.bubble; zoomer.bubble = lambda text="", mood="", **k: (shown.append((text, k.get("heard") or "")), True)[1]
zoomer.ping = lambda *a, **k: {}


def put(**kv):
    d = json.load(open(SET, encoding="utf-8")); d.update(kv); f = open(SET + ".n", "w"); json.dump(d, f); f.close(); appdir.swap_in(SET + ".n", SET)
def check(name, ok, extra=""): results.append((name, bool(ok), extra))
def until(ok, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not ok(): time.sleep(0.05)
    return bool(ok())


class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event(); self.off = threading.Event()
        self.timing = None; self.early_last = True; self.on_utterance = self.on_partial = None; self.span = (0, 0, 0); self.ptt_vk = None; self.both = False; self._keyed = False
    def start(self): threading.Thread(target=self.feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None
    def feed(self):
        try: self.script()
        except Exception as e: check(f"the script ran ({type(e).__name__}: {e})", False)
        put(muted=False); time.sleep(1.2); self.heard.put("Hey Bubbl, goodbye")
    def speak(self, text, secs=1.0):
        """As the real one does it: words so far, then the whole, then the queue."""
        now = time.monotonic(); self.span = (now - secs, now, now - secs - .6); self.on_partial(text[:len(text) // 2 + 1]); self.on_utterance(text, None, {}); self.heard.put(text)
    def script(self):
        time.sleep(1.5); hear = self.speak; hear("Hey Bubbl, when I say banana split, save a highlight"); check("a magic word taught", until(lambda: any("banana split" in x for x in said), 5), said)
        hear("Hey Bubbl, start video notes"); check("notes start by voice", until(V.on, 5), said); until(lambda: any("Taking notes" in x for x in said), 3); time.sleep(.5); n, r = len(said), len(ran); del shown[:]
        for x in ("So hello everybody and welcome back.", "Open Notepad.", "What time is it?", "Close the window.", "Scroll down.", "Stop.", "Yes."): hear(x); time.sleep(.15)
        time.sleep(2.0); check("what is said to the audience is never a request, though Bubbl was still awake", ran[r:] == [] and said[n:] == [], (ran[r:], said[n:])); check("and none of it shows in the bubble", not any("Notepad" in h or "hello" in h for _, h in shown), shown)
        hear("Cut that."); hear("And there it is, banana split."); hear("New chapter, unboxing."); tags = lambda: [e["k"] for e in V.live_tags(V.read(V.folder()))]
        check("tags with no name in front", until(lambda: sorted(tags()) == ["chapter", "cut", "keep"], 3), tags()); check("each shows for a moment", any(t.startswith("Cut at") for t, _ in shown) and any("Unboxing" in t for t, _ in shown), shown[-6:])
        hear("Hey Bubbl, mark that as a highlight."); check("asked by name works too", until(lambda: tags().count("keep") == 2, 5), (tags(), said[-2:]))
        m = voice.Mouth.__new__(voice.Mouth); m.voice = object(); m.speaking = False; m.stopped = False; m._q = queue.Queue(); m.say("out loud?"); check("Bubbl's voice stays out of the video", m._q.empty()); put(headphones=True); m.say("in their ears"); check("but not in headphone mode, where they need it", not m._q.empty()); put(headphones=False)
        n = len(said); hear("Hey Bubbl, what time is it?"); check("Hey Bubbl still works while filming, and marks the moment", until(lambda: len(said) > n, 6) and "did" in tags(), (said[n:], tags()))
        put(mode="ptt"); time.sleep(2.2); check("push to talk only: it listens for tags while filming", self.both is True, (self.both, self.ptt_vk)); hear("Take that again."); check("and hears them", until(lambda: "retake" in tags(), 3), tags()); put(mode="wake")
        put(muted=True); time.sleep(2.5); k = len(tags()); hear("That's a highlight."); time.sleep(.6); check("muted: nothing is written down", len(tags()) == k, tags()); put(muted=False); time.sleep(2.0)
        n = len(said); where = V.folder(); hear("Hey Bubbl, stop video notes"); check("stopped by voice, with what there is", until(lambda: any(x.startswith("Done:") for x in said[n:]), 5) and not V.on(), said[n:])
        n, r = len(said), len(ran); hear("Cut that."); time.sleep(.8); hear("Hey Bubbl, what time is it?"); check("after that, back to normal", until(lambda: len(said) > n, 6), said[n:])
        check("and written up, with no video there to match", until(lambda: os.path.isfile(os.path.join(where, "Notes.md")), 32), os.listdir(where))


voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None; creator.FILE_WAIT = 3.0; creator.finish.__defaults__ = (True, 3.0)
sys.argv = ["freefall.py", "--no-llm", "--no-setup"]
try: freefall.main()
except SystemExit: pass
except ModuleNotFoundError as e:
    print(f"SKIPPED: the listening loop does not run on this computer yet ({e})"); os._exit(0)
for name, ok, extra in results: print(("PASS " if ok else "FAIL ") + name + (f"  [{str(extra)[:400]}]" if extra and not ok else ""))
bad = [r for r in results if not r[1]]
print(f"{len(results) - len(bad)} of {len(results)} passed"); os._exit(1 if bad or not results else 0)

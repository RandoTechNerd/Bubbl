"""Screen recordings (screenrec.py), with nothing real recorded: the pretend computer's screen, its own settings and
videos folders. Checks the words, that "stop recording" is not taken for "stop", one recording at a time, Bubbl's own
recorder (Windows) writing a real video file, and the ways it can refuse. Run: python tests/screenrec_check.py"""
import os, sys, tempfile, time, types
os.environ["BUBBL_PLATFORM"] = "fake"                  # on Windows too: this never records the real screen
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="bubbl_screenrec_")
os.environ["BUBBL_NOTES_DIR"] = os.path.join(os.environ["APPDATA"], "notes")        # the video notes made below, never the person's own
os.environ.setdefault("FREEFALL_PORT", "47838")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platforms import P
import screenrec, everyday, voice, zoomer
for _n in dir(zoomer):
    if not _n.startswith("_") and callable(getattr(zoomer, _n)): setattr(zoomer, _n, lambda *a, **k: {"ok": True})

bad = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"   ({extra})" if extra and not ok else ""))
    ok or bad.append(name)

rule = lambda t: (lambda h: h and h[0].__name__)(everyday.match(t))
starts = ["start a screen recording", "record my screen", "start recording my screen", "screen record", "record a video of my screen",
          "make a recording of my screen", "take a screen recording", "record the whole screen", "start recording the desktop"]
stops = ["stop recording", "stop the screen recording", "end the recording", "finish screen recording", "stop recording the screen", "i'm done recording"]
check("words: asking for a screen recording starts one", all(rule(t) == "record_screen" for t in starts), [t for t in starts if rule(t) != "record_screen"])
check("words: saying stop saves it", all(rule(t) == "stop_recording" for t in stops), [t for t in stops if rule(t) != "stop_recording"])
check("words: is it recording, and opening the last one", rule("am i recording the screen") == "recording_now" and rule("show my last screen recording") == "open_recording")
check("words: the camera and other recordings are not the screen", not any(rule(t) for t in ("take a video with my camera", "record me", "record a video", "start recording", "record my voice")))
check("voice: 'stop recording' reaches the recorder, 'stop' still stops",
      not any(voice.STOP.match(t) for t in stops[:5] + ["cancel the recording"]) and all(voice.STOP.match(t) for t in ("stop", "Stop.", "stop that", "cancel", "wait")))

have_cv2 = True
try:
    import cv2  # noqa: F401
except ImportError:
    have_cv2 = False
if have_cv2:
    state, words = screenrec.start()
    check("Bubbl's own recorder starts at once", state == "started" and screenrec.current() is not None, words)
    check("one recording at a time", screenrec.start()[0] == "already")
    time.sleep(1.5)
    ok, words, path = screenrec.stop()
    size = os.path.getsize(path) if path and os.path.exists(path) else 0
    check("stopping saves a video in the videos folder", ok and size > 0 and path.endswith(".mp4") and os.path.dirname(path) == P.home_folder("videos"), words)
    c = cv2.VideoCapture(path); frames = int(c.get(cv2.CAP_PROP_FRAME_COUNT)); c.release()
    check("the video lasts as long as the recording", frames >= int(1.5 * screenrec.FPS) - 2, f"{frames} frames")
    check("nothing running after the stop", screenrec.current() is None and screenrec.stop()[0] is False)
    check("the last one can be opened", screenrec.last_path() == path)
    screenrec.start(); time.sleep(0.5)
    check("a dev-mode reload saves Bubbl's own recording first", "Saved" in screenrec.before_exit(reloading=True) and screenrec.current() is None)

    # ---- the video notes (creator.py) follow the recorder, for someone who uses them
    import creator, creator_files, videonotes as V
    screenrec.LISTENERS[:] = [creator.screen_recorder]
    creator.flash = lambda *a, **k: None
    CFG = {}; creator.load = lambda: dict(CFG); creator.save = lambda c: CFG.update(c)
    screenrec.start(); time.sleep(0.4)
    check("video tools never turned on: a recording starts no notes", not V.on()); screenrec.stop()
    creator.save({"creator_ready": True})
    screenrec.start(); time.sleep(0.6); on = V.on(); V.add("keep", by="key"); time.sleep(0.6)
    ok, words, path = screenrec.stop()
    check("video tools on: notes start with the recording and end with it", on and not V.on() and V.state().get("due"), V.state())
    creator.tick(); beside = creator_files.beside(path)
    import json
    n = json.load(open(os.path.join(beside, "notes.json"), encoding="utf-8")) if os.path.isdir(beside) else {}
    h = (n.get("items") or [{}])[0]
    check("the notes land next to the video, at the right moment", ok and 0.2 < h.get("at", -1) < 1.2, n.get("items"))
    def breaks(*a): raise RuntimeError("no")
    screenrec.LISTENERS[:] = [breaks]
    ok = screenrec.start()[0] == "started"; time.sleep(0.3)
    check("trouble in the notes never stops a recording", ok and screenrec.stop()[0]); screenrec.LISTENERS[:] = []
else:
    print("SKIP Bubbl's own recorder: OpenCV is not installed here")

# ---- refusals
real_perm = P.permissions
P.permissions = lambda: [{"key": "screen", "name": "Screen Recording", "why": "", "ok": False, "app": "Terminal"}]
state, words = screenrec.start()
check("no Screen Recording permission: it says so and starts nothing", state == "permission" and "Terminal" in words and screenrec.current() is None, words)
P.permissions = real_perm

real_rec = P.record_screen
def refuses(*a, **k): raise RuntimeError("could not create the file")
P.record_screen = refuses
state, words = screenrec.start()
check("the system's recorder refusing: it says why", state == "failed" and "could not create the file" in words and screenrec.current() is None, words)
P.record_screen = real_rec

saved = sys.modules.get("cv2"); sys.modules["cv2"] = None
state, words = screenrec.start()
check("no OpenCV: Snipping Tool's recorder, and it says the area is picked by hand", state == "snip" and "Start" in words, words)
if saved is not None: sys.modules["cv2"] = saved
else: sys.modules.pop("cv2", None)

said = []
s = types.SimpleNamespace(args=types.SimpleNamespace(dry_run=False), acted=False, say=lambda t, mood="heard": said.append(t))
check("a bare 'stop recording' with no screen recording is left for the app in front", everyday.stop_recording(s, everyday.match("stop recording")[1]) is False and not said)

print(f"\n{'all passed' if not bad else 'FAILED: ' + ', '.join(bad)}")
sys.exit(1 if bad else 0)

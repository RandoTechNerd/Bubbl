"""Checks the listening loop without a microphone: a stand-in listener "hears" a scripted conversation.
Covers: a sentence that trails off is waited for, a follow-up needs no wake phrase, room chatter is
ignored, a second instruction given while it is busy is queued, and goodbye ends it.

Needs OK Zoomer reachable and drives the test pad, like the live part of run_tests.py."""
import os, queue, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); os.chdir(ROOT)
os.environ["FREEFALL_INSTANCE"] = ".test"      # so it can run beside an installed FreeFall
import freefall, voice

SCRIPT = [  # (seconds to wait first, what is "heard")
    (1.0, "did you see the game last night"),                 # no wake phrase: ignored
    (0.5, "Hey FreeFall, click save as in the"),              # trails off...
    (1.5, "test pad"),                                        # ...and is finished here
    (0.3, "and then click export in the test pad"),           # said while it is still working: queued
    (7.0, "click dark mode in the test pad"),                 # follow-up window: no wake phrase needed
    (4.0, "what a nice day"),                                 # chatter in the follow-up window: ignored
    (0.5, "is that the time"),
    (1.0, "Hey FreeFall, I want to type something into the test pad"),            # dictation: from here every phrase is typed, no wake phrase
    (3.5, "hello from dictation"),
    (1.5, "this part is wrong"),
    (1.5, "scratch that"),                                    # takes the last phrase back out
    (2.5, "And one more line. Send it."),                      # the last sentence is an instruction: the words go in, then it sends
    (1.5, "click cancel in the test pad"),                    # and commands work again
    (5.0, "Hey FreeFall, goodbye"),
]

class FakeListener:
    def __init__(self, *a, **k):
        self.heard = queue.Queue(); self.busy = threading.Event(); self.stop = threading.Event(); self.muted = threading.Event()
    def start(self):
        def feed():
            for wait, text in SCRIPT:
                time.sleep(wait)
                if self.busy.is_set() and voice.STOP.match(text): self.stop.set()
                else: self.heard.put(text)
        threading.Thread(target=feed, daemon=True).start()
    def next(self, timeout=None):
        try: return self.heard.get(timeout=timeout)
        except queue.Empty: return None

voice.Listener = FakeListener; voice.Whisper = lambda *a, **k: None
log = os.path.join(tempfile.mkdtemp(prefix="freefall_loop_"), "pad.log")
pad = subprocess.Popen([sys.executable, os.path.join(HERE, "test_pad.py"), log]); time.sleep(2.5)
sys.argv = ["freefall.py", "--quiet", "--no-llm", "--no-open", "--no-setup"]
try:
    freefall.main()
finally:
    pad.terminate()
lines = [l.split(" ", 1)[1] for l in open(log, encoding="utf-8").read().splitlines() if not l.endswith("READY")]
got = [l for l in lines if not l.startswith("TEXT")]; typed = [l[5:] for l in lines if l.startswith("TEXT")]
want = ["CLICK Save As", "CLICK Export", "CHECK Dark mode True", "CLICK Cancel"]
print("pad saw:", got, "| notes box ended as:", repr(typed[-1] if typed else ""), "| longest:", repr(max(typed, key=len) if typed else ""))
ok = got == want and bool(typed) and typed[-1] == "hello from dictation And one more line." and any("this part is wrong" in t for t in typed) and not any("Send" in t for t in typed)
print("PASS" if ok else f"FAIL (wanted {want}, then 'hello from dictation And one more line.' in the box, with 'Send it' obeyed rather than typed)")
sys.exit(0 if ok else 1)

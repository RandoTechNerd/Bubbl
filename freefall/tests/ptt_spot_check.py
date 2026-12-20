"""Push to talk (2026-12-20): what is said with the key held is a request; said without it, it is only checked for
"Hey Bubbl" (for a reminder to hold the key) and is never shown, kept or handed on. A stand-in sound card and recogniser."""
import io, os, sys, threading, time, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np
import sounddevice as sd
import voice


class Room:
    """1 s of quiet, 1.2 s of a voice, then quiet."""
    def __init__(self, samplerate=16000, channels=1, dtype="float32", blocksize=480, callback=None, device=None):
        self.cb = callback; self.alive = True
    def __enter__(self):
        def run():
            t0 = time.monotonic(); rng = np.random.default_rng(1)
            while self.alive:
                el = time.monotonic() - t0
                amp = 0.05 if 1.0 < el < 2.2 else 0.0004
                self.cb((rng.standard_normal((480, 1)) * amp).astype("float32"), 480, None, None); time.sleep(0.03)
        threading.Thread(target=run, daemon=True).start(); return self
    def __exit__(self, *a):
        self.alive = False


class Ears:
    def transcribe(self, audio): return "Hey Bubbl, what time is it?"
    def quick(self, audio, exact=False): return "Hey Bubbl, what time is it?"


sd.InputStream = Room
sd._terminate = lambda: None; sd._initialize = lambda: None
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)


def listen(held, spot=True, both=False):
    ear = voice.Listener(Ears(), ptt_vk=0xA3, patience=0.6); ear.both = both
    ear._held = (lambda: time.monotonic() - t0 > 0.9 and time.monotonic() - t0 < 2.4) if held else (lambda: False)
    spotted, shown = [], []
    ear.ptt_spot = spotted.append if spot else None
    ear.on_partial = lambda t: shown.append(("words", t)); ear.on_voice = lambda v: shown.append(("voice", v))
    ear.on_utterance = lambda *a: shown.append(("kept", a[0]))
    with contextlib.redirect_stdout(io.StringIO()):
        t0 = time.monotonic(); ear.start(); time.sleep(4.5)
    heard = []
    while True:
        x = ear.next(timeout=0.05)
        if x is None: break
        heard.append(x)
    return spotted, shown, [h for h in heard if h]


s, sh, h = listen(held=False)
check("no key held: checked for Hey Bubbl, once", s == ["Hey Bubbl, what time is it?"], s)
check("and nothing shown, kept or handed on", not sh and not h, f"{sh} {h}")
s, sh, h = listen(held=True)
check("key held: a request, as before", h == ["Hey Bubbl, what time is it?"] and not s, f"{h} {s}")
s, sh, h = listen(held=False, spot=False)
check("no reminder wired: without the key nothing at all, as before", not s and not sh and not h, f"{s} {sh} {h}")
# "Hey Bubbl or hold Ctrl": without the key it listens as with the wake phrase (handed on, not keyed); with it, keyed
s, sh, h = listen(held=False, both=True)
check("both: no key held, handed on as ordinary speech (the wake phrase decides)", h == ["Hey Bubbl, what time is it?"] and not getattr(h[0], "keyed", False) and not s, f"{h} {s}")
s, sh, h = listen(held=True, both=True)
check("both: key held, handed on marked as said to Bubbl", h == ["Hey Bubbl, what time is it?"] and getattr(h[0], "keyed", False), f"{h}")
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)

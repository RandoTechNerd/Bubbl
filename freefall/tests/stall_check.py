"""The microphone stream stalls (sends nothing, with no error): the listener notices within a few seconds, says so in
its log, opens the microphone again, and hears again. A stand-in sound card; no microphone needed. (2026-12-19:
"hears Hey Bubble then freezes".)"""
import io, os, sys, threading, time, contextlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np
import sounddevice as sd
import voice

opens = []


class StallingStream:
    """The first stream sends 1.5 s of quiet room sound, then nothing at all (stalled); later ones keep sending."""
    def __init__(self, samplerate=16000, channels=1, dtype="float32", blocksize=480, callback=None, device=None):
        self.cb = callback; self.n = len(opens); opens.append(time.monotonic()); self.alive = True
    def __enter__(self):
        def run():
            t0 = time.monotonic()
            while self.alive:
                if self.n == 0 and time.monotonic() - t0 > 1.5:
                    time.sleep(0.03); continue                         # stalled: no frames, no error
                self.cb((np.random.default_rng().standard_normal((480, 1)) * 0.0004).astype("float32"), 480, None, None)
                time.sleep(0.03)
        threading.Thread(target=run, daemon=True).start(); return self
    def __exit__(self, *a):
        self.alive = False


sd.InputStream = StallingStream
sd._terminate = lambda: None; sd._initialize = lambda: None
log = io.StringIO()
ear = voice.Listener(None, patience=1.2)
with contextlib.redirect_stdout(log):
    ear.start(); time.sleep(9.0)
got = log.getvalue()
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
check("a stalled stream is noticed and the microphone opened again", len(opens) >= 2 and opens[1] - opens[0] < 4.5, f"opens at {[round(t - opens[0], 1) for t in opens]}")
check("and it is logged", "microphone lost" in got and "stopped sending sound" in got, got.strip()[:120])
check("and sound is coming in again after", time.monotonic() - getattr(ear, "frames_at", 0) < 1.0)
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
os._exit(1 if fails else 0)

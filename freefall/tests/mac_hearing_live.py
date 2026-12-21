"""Hearing on a Mac, end to end but silent: the Mac's own voice (`say`) speaks requests into a file, and those sounds are
played into Bubbl's real listener (voice.Listener, the real Whisper model, the real loudness gate) through a stand-in for
the microphone stream, at a quiet, a normal and a loud level over a little room noise. Nothing is played out loud and the
real microphone is not opened. Checks that each request comes out as words with the wake phrase found.
Skipped on anything but a Mac. Run: python tests/mac_hearing_live.py"""
import os, subprocess, sys, tempfile, time, wave
if sys.platform != "darwin":
    print("skipped: not a Mac"); sys.exit(0)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
os.environ.setdefault("APPDATA", tempfile.mkdtemp(prefix="bubbl_hear_"))
import numpy as np
import sounddevice as sd
import voice

fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)

def spoken(text):
    """The Mac's voice saying text, as 16 kHz float samples."""
    path = os.path.join(tempfile.mkdtemp(), "s.wav")
    subprocess.run(["say", "-o", path, "--data-format=LEI16@16000", text], check=True)
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768.0

FEED = []          # what the stand-in microphone will send, frame by frame

class FakeStream:
    def __init__(self, samplerate, channels, dtype, blocksize, callback, device=None):
        self.cb, self.block = callback, blocksize
    def __enter__(self):
        import threading
        def run():
            rng = np.random.default_rng(1)
            while True:
                chunk = FEED.pop(0) if FEED else rng.normal(0, 0.0002, self.block).astype("float32")   # a quiet room in between
                self.cb(chunk.reshape(-1, 1), self.block, None, None); time.sleep(self.block / 16000 / 4)    # four times real speed
        threading.Thread(target=run, daemon=True).start(); return self
    def __exit__(self, *a):
        return False

sd.InputStream = FakeStream
print("loading the speech model...")
whisper = voice.Whisper("base.en")
lis = voice.Listener(whisper); lis.start()
time.sleep(1.0)
rng = np.random.default_rng(2)

def say_into(text, rms):
    s = spoken(text); s = s / max(1e-6, float(np.sqrt(np.mean(s[np.abs(s) > 0.01] ** 2)))) * rms   # speech at this loudness
    s = s + rng.normal(0, 0.0002, len(s)).astype("float32")
    for _ in range(40): FEED.append(rng.normal(0, 0.0002, voice.FRAME).astype("float32"))   # room noise first, for the floor
    for i in range(0, len(s) - voice.FRAME, voice.FRAME): FEED.append(s[i:i + voice.FRAME])
    got = None; end = time.monotonic() + 40
    while time.monotonic() < end:
        got = lis.next(timeout=0.5)
        if got: break
    return got or ""

for level, rms in (("quiet", 0.004), ("normal", 0.015), ("loud", 0.08)):
    for text in ("Hey Bubbl, what time is it?", "Hey Bubbl, click save."):
        heard = say_into(text, rms)
        check(f"{level} ({rms}): {text!r}", bool(voice.WAKE.match(heard)), repr(heard))
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.stdout.flush(); os._exit(1 if fails else 0)
